"""CLI: generate a full Draft (Red Herring) Prospectus from an issuer JSON.

Usage: python generate_prospectus.py data/demo-meridian.json [out/name.docx] [--ai]

  --ai   draft the Risk Factors and Our Business chapters with the AI narrative
         engine (numeric-audit guaranteed; uses the mock drafter with no API key).
"""
import sys
from pathlib import Path

from ipo_setu.model import Issuer
from ipo_setu.docgen.prospectus import build_prospectus


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    use_ai = "--ai" in sys.argv
    src = Path(args[0] if args else "data/demo-meridian.json")
    iss = Issuer.load(src)
    name = iss.identity["legalName"].replace(" ", "-")
    suffix = "DRHP" if iss.is_book_built else "Draft-Prospectus"
    out = Path(args[1] if len(args) > 1 else f"out/{name}-{suffix}.docx")
    out.parent.mkdir(parents=True, exist_ok=True)
    path = build_prospectus(iss, str(out), use_ai_narrative=use_ai)
    print(f"OK: {path}{' (AI narrative)' if use_ai else ''}")


if __name__ == "__main__":
    main()
