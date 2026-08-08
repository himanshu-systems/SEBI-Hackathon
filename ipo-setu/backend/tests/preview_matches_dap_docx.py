"""The DAP preview must say exactly what the DAP .docx says — same guarantee, same
method, as tests/preview_matches_docx.py, for the Draft Abridged Prospectus.

Run: python tests/preview_matches_dap_docx.py
"""
from __future__ import annotations

import glob
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph

from ipo_setu.docgen import preview
from ipo_setu.docgen.dap import build_dap
from ipo_setu.model import Issuer

from preview_matches_docx import docx_stream, preview_stream  # reuse, don't redefine


def main() -> int:
    fixture = glob.glob(
        str(Path(__file__).resolve().parents[1] / "**" / "demo-meridian.json"),
        recursive=True)[0]
    iss = Issuer(json.loads(Path(fixture).read_text(encoding="utf-8")))

    want = list(preview_stream(preview.render_dap(iss)["blocks"]))

    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "dap.docx")
        build_dap(iss, out)
        got = list(docx_stream(docx.Document(out)))

    if want == got:
        print(f"OK — DAP preview and .docx agree on all {len(got)} strings, in order")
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
