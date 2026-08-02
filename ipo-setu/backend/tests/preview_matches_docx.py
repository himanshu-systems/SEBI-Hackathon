"""The preview must say exactly what the .docx says.

The preview endpoint exists so a user can read the document before downloading it.
That is only worth anything if the two agree, and "they agree because they share a
code path" is an argument, not evidence. This is the evidence: extract every string
from both, in document order, and require them to be identical.

Run: python tests/preview_matches_docx.py
"""
from __future__ import annotations

import glob
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph

from ipo_setu.docgen import preview
from ipo_setu.docgen.prospectus import build_prospectus
from ipo_setu.model import Issuer


def docx_stream(doc):
    """Every non-empty string in the document, in reading order. python-docx's
    `doc.paragraphs` skips text inside tables, so walk the body XML instead."""
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            text = Paragraph(child, doc).text.strip()
            if text:
                yield text
        elif child.tag.endswith("}tbl"):
            for row in Table(child, doc).rows:
                seen = set()
                for cell in row.cells:
                    # a merged cell is reported once per column it spans
                    if id(cell._tc) in seen:
                        continue
                    seen.add(id(cell._tc))
                    text = cell.text.strip()
                    if text:
                        yield text


def preview_stream(blocks):
    for b in blocks:
        kind = b["kind"]
        if kind in ("para", "note", "heading", "section", "bar"):
            text = (b.get("text") or "").strip()
            if text:
                yield text
        elif kind == "asset":
            # one table cell, two paragraphs — python-docx joins them with a newline
            yield f"[\u25cf]  {b['label']}\nTo be supplied by: {b['owner']}"
        elif kind == "assetimage":
            if (b.get("caption") or "").strip():
                yield b["caption"].strip()
        elif kind == "chapter":
            yield f"{b['num']}. {(b.get('text') or '').strip()}".upper()
        elif kind == "table":
            rows = ([b["headers"]] + b["rows"]) if b["headers"] else b["rows"]
            for row in rows:
                for cell in row:
                    cell = str(cell).strip()
                    if cell:
                        yield cell


def main() -> int:
    fixture = glob.glob(
        str(Path(__file__).resolve().parents[1] / "**" / "demo-meridian.json"),
        recursive=True)[0]
    iss = Issuer(json.loads(Path(fixture).read_text(encoding="utf-8")))

    want = list(preview_stream(preview.render(iss)["blocks"]))

    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "prospectus.docx")
        build_prospectus(iss, out)
        got = list(docx_stream(docx.Document(out)))

    if want == got:
        print(f"OK — preview and .docx agree on all {len(got)} strings, in order")
        return 0

    print(f"MISMATCH — preview {len(want)} strings, docx {len(got)}")
    for i in range(min(len(want), len(got))):
        if want[i] != got[i]:
            print(f"  first divergence at {i}")
            print(f"    preview: {want[i][:160]!r}")
            print(f"    docx   : {got[i][:160]!r}")
            break
    else:
        longer, name = (want, "preview") if len(want) > len(got) else (got, "docx")
        print(f"  identical up to {min(len(want), len(got))}; "
              f"{name} has {abs(len(want) - len(got))} extra, first: "
              f"{longer[min(len(want), len(got))][:160]!r}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
