"""Build data/law/*.jsonl from the regulator's own PDFs.

    python scripts/build_law_corpus.py --pdfs <folder>        parse, write passages and manifest
    python scripts/build_law_corpus.py --vectors              (re)compute the embedding vectors

One JSON line per passage, one file per source, so that a change in the law shows up in
`git diff` as a changed line. The PDFs themselves are not committed; the manifest records
where each came from, its SHA-256 and the date it speaks to.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipo_setu.clock import today                                      # noqa: E402
from ipo_setu.knowledge.corpus import SOURCES, read_source          # noqa: E402

OUT = ROOT / "data" / "law"

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdfs", type=Path, help="folder holding the downloaded PDFs")
    ap.add_argument("--only", help="comma-separated source ids")
    ap.add_argument("--vectors", action="store_true", help="recompute the embedding vectors")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    man_path = OUT / "manifest.json"
    manifest = json.loads(man_path.read_text("utf-8")) if man_path.exists() else {"sources": []}
    if a.pdfs:
        known = {s["id"]: s for s in manifest["sources"]}
        for src in SOURCES:
            if a.only and src["id"] not in a.only.split(","):
                continue
            path = (ROOT / src["file"]).resolve() if src.get("repo") else a.pdfs / src["file"]
            info, rows = read_source(src, path)
            with open(OUT / f"{src['id']}.jsonl", "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            known[src["id"]] = info
            print(f"{src['id']:24} {len(rows):5} passages   as of {info['as_of']}")
        manifest = {"built": today().isoformat(),
                    "sources": [known[s["id"]] for s in SOURCES if s["id"] in known]}
        man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", "utf-8")
    if a.vectors:
        from ipo_setu.knowledge import law
        law.build_vectors()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
