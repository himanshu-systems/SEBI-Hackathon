"""Uploads of any size, their pages, and questions about them."""
from __future__ import annotations

import re
import secrets
import shutil
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response

from .. import cache
from ..intake import draft, kept
from ..intake.reading import KINDS, report
from ..knowledge import apart, embedder, ocr
from ..knowledge.answer import LONGEST, answer
from ..knowledge.store import NotFound
from ..machine import storage_warning
from .common import (KEEP_DAYS, MAX_UPLOAD, MAX_WORKSPACE, MB, AiLimit, MaybeWorkspace, Text, Workspace, ai_limit, attachment, incoming, issuer,
                     library, worker)

router = APIRouter(prefix="/api", tags=["documents"])


# ------------------------------------------------------------------ the workspace

@router.post("/workspace", status_code=201)
def open_workspace():
    """A private place for one company's files. The key is shown once and stored only as a hash: whoever
    has it can read the files, and nobody else can, including us."""
    return {"key": library().open_workspace(), "keptDays": KEEP_DAYS or None}


@router.delete("/workspace")
def erase_workspace(wid: str = Workspace):
    """Erase every file, page, passage and review in this workspace. It cannot be undone."""
    begun = library().records(wid, "upload")
    erased = library().erase_workspace(wid)
    for up in begun:                    # what arrived of files that were never finished
        (incoming() / up["id"]).unlink(missing_ok=True)
    cache.forget("ask")                 # answers quote the files
    return {"erasedDocuments": erased}


@router.get("/library/status")
def status():
    """What this server can read and how it searches."""
    return {"meaning": embedder.status(), "ocr": {"available": ocr.available(), "languages": ocr.languages()},
            "maxUploadMb": MAX_UPLOAD // MB, "keptDays": KEEP_DAYS or None, "warning": storage_warning()}


# ------------------------------------------------------------------ uploading

def _check_room(wid: str, size: int) -> None:
    if size > MAX_UPLOAD:
        raise HTTPException(413, detail=f"This file is {size / MB:,.0f} MB and the limit is {MAX_UPLOAD // MB} MB. Split it and upload the parts.")
    used = sum(d["bytes"] or 0 for d in library().documents(wid))
    if used + size > MAX_WORKSPACE:
        raise HTTPException(413, detail=f"This workspace holds {used / MB:,.0f} MB and the limit is {MAX_WORKSPACE // MB} MB. Delete files you no longer need.")
    if shutil.disk_usage(library().where).free < 2 * size + 200 * MB:
        raise HTTPException(507, detail="The server is short of storage, so the file was not accepted. Nothing was lost.")


_ENDED = "This upload has finished or expired. Start again."


def _accept(wid: str, path: Path, name: str, category: str) -> dict:
    if not path.exists():
        raise HTTPException(404, detail=_ENDED)
    if not path.stat().st_size:
        path.unlink()
        raise HTTPException(422, detail="That file is empty.")
    doc, new = library().add(wid, name, path, category)
    if new:
        worker().submit(doc["id"])
    return {"document": doc, "new": new}


@router.post("/documents", status_code=201)
async def upload(request: Request, name: Text = Query(..., min_length=1, max_length=240), category: Text = "", wid: str = Workspace):
    """Upload a file as the request body: `curl --data-binary @file.pdf '…/api/documents?name=file.pdf'`.
    It is written to disk as it arrives and read in the background."""
    size = request.headers.get("content-length", "")
    await run_in_threadpool(_check_room, wid, int(size) if size.isdigit() else 0)
    path = incoming() / secrets.token_hex(8)
    try:
        with open(path, "wb") as f:          # noqa: ASYNC230  (small pieces, onto a local disk)
            async for chunk in request.stream():
                f.write(chunk)
        return await run_in_threadpool(_accept, wid, path, name, category)
    finally:
        path.unlink(missing_ok=True)


@router.post("/uploads", status_code=201)
def begin_upload(name: Text = Query(..., min_length=1, max_length=240), size: int = Query(..., ge=1), category: Text = "",
                 wid: str = Workspace):
    """Start a large upload that can continue after the connection drops. Send the parts with PATCH."""
    _check_room(wid, size)
    uid = secrets.token_hex(8)
    (incoming() / uid).touch()
    library().change(wid, "upload", uid, lambda _: {"id": uid, "name": name, "size": size, "category": category})
    return {"id": uid, "have": 0}


def _part(wid: str, uid: str) -> tuple[dict, Path]:
    got = library().record(wid, "upload", uid) if re.fullmatch(r"[0-9a-f]{16}", uid) else None
    path = incoming() / uid
    if not got or not path.exists():
        raise HTTPException(404, detail=_ENDED)
    return got, path


@router.get("/uploads/{uid}")
def upload_progress(uid: str, wid: str = Workspace):
    """How much arrived. After a dropped connection, continue from `have`."""
    got, path = _part(wid, uid)
    return {"id": uid, "have": path.stat().st_size, "size": got["size"]}


_sending: dict[str, object] = {}       # upload -> the one request allowed to write to it


@router.patch("/uploads/{uid}")
async def continue_upload(uid: str, request: Request, at: int = Query(..., ge=0), wid: str = Workspace):
    """Append bytes starting at `at`. Returns the document once all of it is here."""
    got, path = await run_in_threadpool(_part, wid, uid)
    have = path.stat().st_size
    if at != have:
        raise HTTPException(409, detail={"message": f"{have} bytes have arrived, so continue from there.", "have": have})
    # A phone that lost its signal comes back while the server still waits on the old connection. The newest
    # attempt wins: two of them appending in turn would leave a file of the right size with the wrong bytes.
    mine = _sending[uid] = object()
    try:
        with open(path, "ab") as f:          # noqa: ASYNC230
            async for chunk in request.stream():
                if _sending.get(uid) is not mine:
                    raise HTTPException(409, detail={"message": "This upload was continued from somewhere else.", "have": path.stat().st_size})
                have += len(chunk)
                if have > got["size"]:
                    break
                f.write(chunk)
                f.flush()
    finally:
        if _sending.get(uid) is mine:
            del _sending[uid]
    if have > got["size"]:
        path.unlink(missing_ok=True)
        raise HTTPException(422, detail="More arrived than was announced. The file may have changed while uploading. Start again.")
    if have < got["size"]:
        return {"id": uid, "have": have, "size": got["size"]}
    done = await run_in_threadpool(_accept, wid, path, got["name"], got["category"])
    await run_in_threadpool(library().forget, wid, "upload", uid)
    return done


# ------------------------------------------------------------------ reading

@router.get("/documents")
def documents(wid: str = Workspace):
    """Every file, how much of it was read, the pages that could not be, and how many facts were found in it. `facts` is
    null until they have been looked for, which is a moment after the last page was read."""
    found = kept.counts(library(), wid)
    return {"documents": [d | {"facts": found.get(d["id"])} for d in library().documents(wid)]}


def _found(fn, *args):
    try:
        return fn(*args)
    except NotFound as e:
        raise HTTPException(404, detail=str(e))
    except kept.NotReadYet as e:
        raise HTTPException(409, detail=str(e), headers={"Retry-After": "2"})


@router.get("/documents/{doc}")
def document(doc: str, wid: str = Workspace):
    return _found(library().document, wid, doc)


@router.delete("/documents/{doc}")
def delete_document(doc: str, wid: str = Workspace):
    """Erase one file and everything read from it."""
    _found(library().delete, wid, doc)
    cache.forget("ask")
    return {"erased": doc}


class _Original(FileResponse):
    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        except RuntimeError:
            if Path(self.path).exists():        # noqa: ASYNC240  (only after something went wrong)
                raise
            await JSONResponse({"detail": "This file has just been erased."}, 404)(scope, receive, send)


@router.get("/documents/{doc}/file")
def original(doc: str, wid: str = Workspace):
    """The file exactly as it was uploaded."""
    about = _found(library().document, wid, doc)
    return _Original(library().path(doc), media_type="application/octet-stream", headers=attachment(about["name"]))


@router.get("/documents/{doc}/pages/{number}")
def page(doc: str, number: int, wid: str = Workspace):
    """The text read from one page, and how it was read."""
    p = _found(library().page, wid, doc, number)
    return {"number": p.number, "label": p.label, "method": p.method, "language": p.language, "confidence": p.confidence,
            "problem": p.problem, "blocks": [{"kind": b.kind, "text": b.text, "bold": b.bold} for b in p.blocks]}


@router.get("/documents/{doc}/pages/{number}/image")
def page_image(doc: str, number: int, quote: Text = Query("", max_length=1500), scale: float = Query(1.6, ge=0.4, le=3),
               wid: str = Workspace):
    """A picture of the page with the quoted words marked, so a source can be checked against the original."""
    kind = _found(library().document, wid, doc)["kind"]
    page = _found(library().page, wid, doc, number)
    if kind not in ("pdf", "image"):
        raise HTTPException(404, detail="Only PDFs and images have a picture of the page. The text is available.")
    try:
        if apart.was_left_out(page):
            raise apart.Lost
        picture, at = apart.draw(library().path(doc), kind, number, quote, scale)
    except apart.Lost:
        _found(library().document, wid, doc)            # or was it erased meanwhile?
        raise HTTPException(422, detail="There is no picture of this page: drawing it fails. Open the file itself to see it.") from None
    # Where the first mark is, as a share of the page's height, so a reader can be taken to it.
    return Response(picture, media_type="image/webp", headers={
        "Cache-Control": "private, max-age=86400", "X-Marked": str(int(at is not None)), "X-Mark-At": "" if at is None else f"{at:.3f}",
        "Access-Control-Expose-Headers": "X-Marked, X-Mark-At"})


# ------------------------------------------------------------------ facts: what a file says, and what the draft says

_Kind = Literal["financials", "identity", "capital", "people", "objects", "legal"]


@router.get("/documents/{doc}/facts")
def facts(doc: str, wid: str = Workspace):
    """Figures, names, dates, cases and licences read from one file, each with its page and the printed words."""
    got = _found(kept.facts, library(), wid, doc)
    return {"document": doc, "problem": got.get("problem", ""), "kinds": {k: draft.named(report(k, got)) for k in KINDS}}


@router.post("/documents/{doc}/facts/ai", dependencies=[AiLimit])
def facts_by_ai(doc: str, kinds: list[_Kind] = Body(..., embed=True, min_length=1, max_length=6), wid: str = Workspace):
    """Ask the AI for what the rules did not find in this file. Each value it returns is checked against the page before it is
    kept, and `account` says what was asked, found and dropped."""
    got, account = _found(kept.with_ai, library(), wid, doc, list(dict.fromkeys(kinds)))
    return {"document": doc, "kinds": {k: draft.named(report(k, got)) for k in kinds}, "account": account}


@router.post("/facts/compare")
def compare(company: dict = Body(..., alias="issuer"), docs: list[Text] | None = Body(None), wid: str = Workspace):
    """The draft against the files: which values match a page, differ from one or have no source, and what the files hold that
    the draft does not."""
    return draft.compare(issuer(company).d, kept.readings(library(), wid, docs))


@router.post("/facts/use")
def use(company: dict = Body(..., alias="issuer"), ids: list[Text] = Body(..., min_length=1, max_length=5000),
        choice: dict[Text, int] | None = Body(None), docs: list[Text] | None = Body(None), wid: str = Workspace):
    """The draft with these values taken from the files, each with its page recorded. `choice` picks another of a row's answers.
    Nothing is stored: the caller keeps the draft."""
    new, changed = draft.use(issuer(company).d, kept.readings(library(), wid, docs), ids, choice)
    return {"issuer": issuer(new).d, "changed": changed}


# ------------------------------------------------------------------ finding and asking

@router.post("/search")
def search(question: Text = Body(..., min_length=1, max_length=LONGEST), docs: list[Text] | None = Body(None),
           k: int = Body(10, ge=1, le=40), wid: str = Workspace):
    """Passages of this company's own files, best first."""
    return {name: v for name, v in library().search(wid, question, k, docs=docs).items() if name != "query"}


@router.post("/ask")
def ask(request: Request, question: Text = Body(..., min_length=1, max_length=LONGEST), write: bool = Body(True), where: Text = Body("all", pattern="^(all|law|documents)$"),
        reply_in: Text = Body("", alias="replyIn", max_length=12), docs: list[Text] | None = Body(None),
        company: dict | None = Body(None, alias="issuer"), wid: str = MaybeWorkspace):
    """Answer from the regulations, this company's files and its own data, in the asker's language.

    With `write: false` the sources are quoted and no model is called, in about 50 ms. Ask that way first and
    show it, then ask again with `write: true` for a written answer whose every sentence is checked."""
    if write:
        ai_limit(request)
    iss = issuer(company).d if company else None
    scope = {"question": question, "write": write, "where": where, "replyIn": reply_in, "docs": docs, "issuer": iss,
             "wid": wid, "files": [(d["id"], d["passages"], d["vectors"]) for d in library().documents(wid)] if wid else []}
    return cache.memo("ask", scope, lambda: answer(question, store=library() if wid else None, workspace=wid, docs=docs, issuer=iss,
                                                   write=write, reply_in=reply_in, where=where),
                      keep=lambda a: not a["writtenProblem"])
