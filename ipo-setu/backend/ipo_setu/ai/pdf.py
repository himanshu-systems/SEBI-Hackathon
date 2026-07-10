"""PDF → text for the extraction pipeline.

The promoter uploads what they already have (audited financials, MOA/COI) as PDFs;
this pulls the text layer so the LLM extractor (or the mock) can populate the Issuer
Data Model. Text-layer only — scanned PDFs would need OCR, which is out of scope here.
"""
from __future__ import annotations

import base64
import io


def extract_text(data: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages).strip()


def text_from_payload(payload: dict) -> str:
    """Resolve extractor input from a request body: prefer an uploaded PDF (base64,
    optionally a data: URL) over pasted text."""
    payload = payload or {}
    b64 = payload.get("pdfBase64")
    if b64:
        raw = base64.b64decode(b64.split(",")[-1])
        return extract_text(raw)
    return payload.get("text", "")
