"""CLI: generate a Draft Abridged Prospectus from an issuer JSON.

Usage: python generate.py data/demo-meridian.json [out/name.docx] [--ai]
  --ai   draft the Business Overview and Risk Factors with the AI narrative engine.
"""
import sys
from pathlib import Path

from ipo_setu.model import Issuer
from ipo_setu.docgen.dap import build_dap


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    use_ai = "--ai" in sys.argv
    src = Path(args[0] if args else "data/demo-meridian.json")
    iss = Issuer.load(src)
    name = iss.identity["legalName"].replace(" ", "-")
    out = Path(args[1] if len(args) > 1 else f"out/{name}-DAP.docx")
    out.parent.mkdir(parents=True, exist_ok=True)
    path = build_dap(iss, str(out), use_ai_narrative=use_ai)
    print(f"OK: {path}{' (AI narrative)' if use_ai else ''}")


if __name__ == "__main__":
    main()
