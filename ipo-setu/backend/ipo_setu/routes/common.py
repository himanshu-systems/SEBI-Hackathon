"""What every route shares: the library, the workspace key, a checked issuer, limits and downloads."""
from __future__ import annotations

import collections
import functools
import json
import logging
import os
import re
import threading
import time
import unicodedata
from urllib.parse import quote as url_quote

import jsonschema
from fastapi import Depends, Header, HTTPException, Request
from fastapi.responses import Response

from ..knowledge.jobs import Worker
from ..knowledge.store import NotFound, Store
from ..model import SCHEMA_PATH, Issuer

log = logging.getLogger("ipo_setu")
MB = 1024 * 1024
MAX_UPLOAD = int(float(os.environ.get("MAX_UPLOAD_MB") or 500) * MB)          # one file
MAX_WORKSPACE = int(float(os.environ.get("MAX_WORKSPACE_MB") or 3000) * MB)   # everything one company keeps here
MAX_JSON = int(float(os.environ.get("MAX_JSON_MB") or 60) * MB)               # an issuer with its photographs
KEEP_DAYS = float(os.environ.get("KEEP_DAYS") or 365)                         # erase a workspace nobody has opened for this long; 0 never
AI_PER_MINUTE = int(os.environ.get("AI_CALLS_PER_MINUTE") or 20)              # per workspace or address


# ------------------------------------------------------------------ the library

@functools.lru_cache(maxsize=1)
def library() -> Store:
    return Store()


@functools.lru_cache(maxsize=1)
def worker() -> Worker:
    return Worker(library(), separate=True)


def workspace(x_workspace: str = Header("", description="The key POST /api/workspace returned")) -> str:
    try:
        return library().workspace(x_workspace)
    except NotFound as e:
        raise HTTPException(401, detail=str(e))


def maybe_workspace(x_workspace: str = Header("")) -> str:
    return workspace(x_workspace) if x_workspace else ""


def start() -> None:
    """Finish what a previous run left half-read, warm the search up, and tidy once a day.
    All of it in the background: the server answers its health check straight away."""
    from ..knowledge import embedder
    from ..knowledge.law import library as law
    from ..policy import watch

    def run() -> None:
        try:
            embedder.get()
            law().search("lock-in of promoters", k=1)
            worker().start()
        except Exception:
            log.exception("warming up failed")
        while True:
            tidy()
            try:
                watch.every_day()
            except Exception:
                log.exception("checking SEBI's site failed")
            time.sleep(6 * 3600)
    threading.Thread(target=run, name="housekeeping", daemon=True).start()


def stop() -> None:
    if worker.cache_info().currsize:
        worker().stop()


def tidy() -> None:
    try:
        if KEEP_DAYS:
            gone = library().expire(KEEP_DAYS)
            if gone:
                log.info("erased %d workspaces unused for %g days", gone, KEEP_DAYS)
        for part in incoming().iterdir():               # uploads somebody gave up on
            if time.time() - part.stat().st_mtime > 86400:
                part.unlink(missing_ok=True)
    except Exception:
        log.exception("tidying failed")


def incoming():
    where = library().where / "incoming"
    where.mkdir(exist_ok=True)
    return where


# ------------------------------------------------------------------ the issuer

@functools.lru_cache(maxsize=1)
def _validator():
    schema = json.loads(SCHEMA_PATH.read_text("utf-8"))
    return jsonschema.validators.validator_for(schema)(schema)


def issuer(payload: dict) -> Issuer:
    """The posted data model, checked against the schema, with a clear message when it does not fit."""
    error = jsonschema.exceptions.best_match(_validator().iter_errors(payload))
    if error is not None:
        raise HTTPException(422, detail={"schemaError": error.message[:500], "path": list(error.absolute_path)})
    try:
        return Issuer(payload)
    except KeyError as e:
        raise HTTPException(422, detail={"schemaError": f"missing key {e}"})


# ------------------------------------------------------------------ limits

_calls: dict[str, collections.deque] = {}
_calls_lock = threading.Lock()


def ai_limit(request: Request) -> None:
    """Calls that may reach a paid AI service are counted, so one visitor cannot spend the whole budget."""
    who = request.headers.get("x-workspace") or (request.client.host if request.client else "")
    now = time.monotonic()
    with _calls_lock:
        if len(_calls) > 10_000:
            _calls.clear()
        times = _calls.setdefault(who, collections.deque())
        while times and now - times[0] > 60:
            times.popleft()
        if len(times) >= AI_PER_MINUTE:
            raise HTTPException(429, detail=f"That is more than {AI_PER_MINUTE} AI requests in a minute. Try again shortly.",
                                headers={"Retry-After": str(int(61 - (now - times[0])))})
        times.append(now)


class BodyLimit:
    """Refuse an oversized request while it arrives, not after it has filled the memory."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH"):
            return await self.app(scope, receive, send)
        top = MAX_UPLOAD if scope["path"].startswith(("/api/uploads", "/api/documents")) else MAX_JSON
        length = dict(scope["headers"]).get(b"content-length", b"0")
        if length.isdigit() and int(length) > top:
            return await self.app(scope, self._refuse(top), send)
        got = 0

        async def counted():
            nonlocal got
            message = await receive()
            got += len(message.get("body", b""))
            if got > top:
                raise HTTPException(413, detail=f"That is larger than the {top // MB} MB this accepts.")
            return message
        await self.app(scope, counted, send)

    @staticmethod
    def _refuse(top: int):
        async def receive():
            raise HTTPException(413, detail=f"That is larger than the {top // MB} MB this accepts.")
        return receive


# ------------------------------------------------------------------ downloads

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def attachment(name: str) -> dict[str, str]:
    """Headers for a download. A header holds only Latin letters, so a Hindi name travels encoded."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", name).strip(" .-")[:150] or "document"
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().strip(" .-_") or "document"
    return {"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{url_quote(name)}",
            "X-Content-Type-Options": "nosniff", "Access-Control-Expose-Headers": "Content-Disposition"}


def download(data: bytes, name: str, media_type: str = DOCX) -> Response:
    return Response(data, media_type=media_type, headers=attachment(name))


Workspace = Depends(workspace)
MaybeWorkspace = Depends(maybe_workspace)
AiLimit = Depends(ai_limit)
