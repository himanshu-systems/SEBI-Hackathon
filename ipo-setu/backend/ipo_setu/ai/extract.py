"""One document sent with the request, read into one part of the form.

For a file that is kept, searched and compared, upload it to /api/documents instead. This is the short
way: paste a text or send a small file and get back what it says about one subject. The rules read it
first. The AI is asked only for what they missed, and only what it can prove is used, so without a key
this returns less, never something invented.
"""
from __future__ import annotations

import base64
import binascii
import tempfile
from pathlib import Path

from ..intake import reading, written
from ..knowledge import apart
from ..knowledge.readers import Page, UnreadableFile, open_document
from .llm import LLM

#: What a promoter can upload, and which part of the form each fills
EXTRACTORS = {
    "financials": {"group": "financials", "label": "Restated or audited financial statements", "evidenceId": "doc.audited-financials"},
    "identity": {"group": "identity", "label": "Certificate of Incorporation / Memorandum of Association", "evidenceId": "doc.moa-aoa"},
    "capital": {"group": "capitalStructure", "label": "Register of members / share transfer history", "evidenceId": "doc.shareholder-register"},
    "people": {"group": "people", "label": "MGT-7 annual return / DIR-12 / board resolution", "evidenceId": "doc.board-resolution"},
    "objects": {"group": "objects", "label": "Board resolution, project report or quotation pack", "evidenceId": "doc.board-resolution"},
    "legal": {"group": "legal", "label": "Legal due-diligence report / litigation schedule / licence file", "evidenceId": None},
}


def pages_of(payload: dict) -> list[Page]:
    """The pages of the pasted ``text`` or of the file in ``fileBase64`` (``pdfBase64`` for older callers).
    Raises UnreadableFile with a message for the person who sent it."""
    coded = payload.get("fileBase64") or payload.get("pdfBase64")
    text = payload.get("text")
    if coded:
        try:
            data = base64.b64decode(str(coded).split(",")[-1], validate=True)
        except (binascii.Error, ValueError):
            raise UnreadableFile("The file did not arrive whole. Please send it again.") from None
        name = str(payload.get("name") or ("upload.pdf" if payload.get("pdfBase64") else "upload"))[:240]
    elif isinstance(text, str) and text.strip():
        data, name = text.encode("utf-8", "replace"), "pasted.txt"
    else:
        raise UnreadableFile("Paste the text of the document or choose a file.")
    if not data:
        raise UnreadableFile("That file is empty.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "upload"
        path.write_bytes(data)
        pages = apart.pages(path, name) if coded else _text(path, name)
    if not any(p.text.strip() for p in pages):
        raise UnreadableFile("No text could be read from this file. If it is a scan, check that the pages are sharp and upright.")
    return pages


def _text(path: Path, name: str) -> list[Page]:
    with open_document(path, name) as r:
        return list(r.pages())


def run(kind: str, pages: list[Page], llm: LLM | None = None) -> dict:
    """The part of the form this document fills, where each value was read, and whether it adds up. KeyError for an unknown kind."""
    EXTRACTORS[kind]
    llm = llm or LLM()
    got, account = written.fill(reading.read(pages), pages, [kind], llm)
    told = account[kind]
    by = llm.info() if told["found"] else {"provider": "rules", "model": "", "live": False}
    if told["asked"] and told["problem"] and llm.live:
        by |= {"degradedFrom": llm.provider, "degradedReason": told["problem"]}
    return {**reading.report(kind, got), "provenance": {"source": f"upload:{kind}", "extractedBy": by}, "ai": told}
