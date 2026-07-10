"""CLI: run the compliance/consistency validation engine on an issuer JSON.

Usage: python validate.py data/demo-meridian.json
Writes out/<Company>-validation.html and .json; prints a console summary.
"""
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from ipo_setu.model import Issuer, fmt_date_long
from ipo_setu.validation.engine import run_all
from ipo_setu.validation import report


def main():
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "data/demo-meridian.json")
    iss = Issuer.load(src)
    findings = run_all(iss)
    name = iss.identity["legalName"]
    stem = name.replace(" ", "-")
    out = Path("out")
    out.mkdir(exist_ok=True)
    (out / f"{stem}-validation.json").write_text(report.to_json(findings), encoding="utf-8")
    draft = fmt_date_long((iss.offer.get("documentDates") or {}).get("draftDate"))
    (out / f"{stem}-validation.html").write_text(report.to_html(findings, name, draft), encoding="utf-8")
    print(report.to_console(findings))
    print(f"\nReports: out/{stem}-validation.html | out/{stem}-validation.json")


if __name__ == "__main__":
    main()
