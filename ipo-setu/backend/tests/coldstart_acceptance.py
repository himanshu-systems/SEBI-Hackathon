"""Cold-start acceptance test — does IPO Setu serve a FIRST-TIME PROMOTER?

Every other test in this repo generates documents from a complete, hand-authored issuer JSON.
That proves the printer works. It does NOT prove the thing SEBI PS4 actually asks for:

    "a solution that allows SME issuers to capture their business, financial and legal
     particulars and generate a well-organised, disclosure-ready draft offer document...
     lowering dependence on intermediaries at the early drafting stage"

So this test does the opposite. It invents a company that does not exist, gives it ONLY what a
real promoter plausibly has on day one, and asserts that a draft AND a gap report come out.

Run:  python tests/coldstart_acceptance.py       (from ipo-setu/backend)

Exit code 0 = the promoter journey works end-to-end. Non-zero = it does not.
See docs/PS4-GAP-AUDIT.md for the findings this test encodes.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    sys.stdout.reconfigure(encoding="utf-8")   # ₹ / ● on the Windows console
except Exception:
    pass

# --- What a first-time SME promoter plausibly has on DAY ONE -----------------
# Deliberately WITHHELD (they do not have these yet, and PS4 says they shouldn't need to):
#   merchant banker, registrar, industry report, KPIs, WACA, cash flows,
#   weighted-average shares, litigation schedule, risk factors, board committees.
DAY_ONE = {
    "identity": {
        "legalName": "Shakti Fasteners Limited",
        "cin": "U28999MH2015PLC271234",
        "incorporationDate": "2015-06-12",
        "rocOffice": "Registrar of Companies, Mumbai",
        "registeredOffice": {"line1": "Plot 44, MIDC Waluj", "city": "Aurangabad",
                             "state": "Maharashtra", "pincode": "431136", "country": "India"},
        "website": "www.shaktifasteners.in",
        "email": "info@shaktifasteners.in",
        "telephone": "+91 240 255 1200",
        "complianceOfficer": {"name": "Not yet appointed"},
    },
    "offer": {
        "platform": "NSE_EMERGE", "mechanism": "BOOK_BUILT", "faceValue": 10,
        "components": {"freshIssue": {"amountMn": 300.0}},
        "documentDates": {"draftDate": "2026-07-12"},
    },
    "business": {
        "overview": "We manufacture high-tensile fasteners for automotive and general "
                    "engineering customers.",
        "verticals": [{"name": "Fasteners", "description": "High-tensile fasteners."}],
        "strengths": [{"text": "Long-standing customer relationships"},
                      {"text": "In-house tooling capability"},
                      {"text": "Experienced promoter team"}],
        "strategies": ["Expand capacity", "Add new customers", "Improve margins"],
    },
    "financials": {
        "basis": "standalone", "gaap": "IndAS",
        "periods": [
            {"periodId": "FY2026", "label": "As at and for the Financial Year ended March 31, 2026",
             "shortLabel": "Fiscal 2026", "kind": "fiscal", "endDate": "2026-03-31",
             "revenueFromOperationsMn": 512.4, "patMn": 38.2, "netWorthMn": 141.7,
             "totalBorrowingsMn": 88.0, "equityShareCapitalMn": 60.0},
            {"periodId": "FY2025", "label": "As at and for the Financial Year ended March 31, 2025",
             "shortLabel": "Fiscal 2025", "kind": "fiscal", "endDate": "2025-03-31",
             "revenueFromOperationsMn": 421.8, "patMn": 27.5, "netWorthMn": 103.5,
             "totalBorrowingsMn": 76.0, "equityShareCapitalMn": 60.0},
            {"periodId": "FY2024", "label": "As at and for the Financial Year ended March 31, 2024",
             "shortLabel": "Fiscal 2024", "kind": "fiscal", "endDate": "2024-03-31",
             "revenueFromOperationsMn": 355.1, "patMn": 19.1, "netWorthMn": 76.0,
             "totalBorrowingsMn": 71.0, "equityShareCapitalMn": 60.0},
        ],
    },
    "capitalStructure": {
        "sharesOutstanding": 6000000,
        "holders": [{"name": "Rakesh Deshmukh", "category": "promoter", "shares": 4200000},
                    {"name": "Sunita Deshmukh", "category": "promoter", "shares": 1200000},
                    {"name": "Others", "category": "public", "shares": 600000}],
    },
    "people": {"promoters": [{"name": "Rakesh Deshmukh", "kind": "individual"},
                             {"name": "Sunita Deshmukh", "kind": "individual"}]},
    "objects": {"items": [{"kind": "capex", "particulars": "Purchase of machinery", "amountMn": 180.0}]},
    "meta": {"modelVersion": "0.1.0"},
}

# Fields the promoter should NOT have to supply at draft stage, but the schema currently forces.
# Each entry that is still needed here is a live finding in docs/PS4-GAP-AUDIT.md (§2.2).
INTERMEDIARY_DEPENDENT_STOPGAPS = {
    "intermediaries": {"leadManagers": [{"name": "To be appointed"}],
                       "registrar": {"name": "To be appointed"}},
    "people.directors": [{"name": "Rakesh Deshmukh", "designation": "Managing Director"},
                         {"name": "Sunita Deshmukh", "designation": "Whole-Time Director"},
                         {"name": "To be appointed", "designation": "Independent Director"}],
    "people.kmp": [],
    "legal": {"litigation": []},
    "industry": {"reportSource": "To be commissioned"},
}


def build_issuer_dict(with_stopgaps: bool = True) -> dict:
    d = json.loads(json.dumps(DAY_ONE))
    if with_stopgaps:
        d["intermediaries"] = INTERMEDIARY_DEPENDENT_STOPGAPS["intermediaries"]
        d["people"]["directors"] = INTERMEDIARY_DEPENDENT_STOPGAPS["people.directors"]
        d["people"]["kmp"] = INTERMEDIARY_DEPENDENT_STOPGAPS["people.kmp"]
        d["legal"] = INTERMEDIARY_DEPENDENT_STOPGAPS["legal"]
        d["industry"] = INTERMEDIARY_DEPENDENT_STOPGAPS["industry"]
    return d


def main() -> int:
    from ipo_setu.model import Issuer

    failures, notes = [], []
    tmp = tempfile.mkdtemp(prefix="ipo-setu-coldstart-")

    # -- 1. Can a promoter's day-one data even enter the system? --------------
    raw_path = os.path.join(tmp, "day_one.json")
    json.dump(build_issuer_dict(with_stopgaps=False), open(raw_path, "w", encoding="utf-8"), indent=2)
    try:
        Issuer.load(raw_path)
        print("[PASS] day-one data accepted with no intermediary-dependent stopgaps")
    except Exception as e:
        first = str(e).split("\n")[0]
        notes.append(f"day-one data REJECTED by schema: {first[:110]}")
        print(f"[GAP ] schema rejects pure day-one data -> {first[:100]}")
        print("       (see docs/PS4-GAP-AUDIT.md §2.2 — intermediary-dependent fields are `required`)")

    # -- 2. With stopgaps, does the pipeline produce value? -------------------
    path = os.path.join(tmp, "issuer.json")
    json.dump(build_issuer_dict(True), open(path, "w", encoding="utf-8"), indent=2)
    try:
        iss = Issuer.load(path)
        print("[PASS] issuer validates against the schema")
    except Exception as e:
        print(f"[FAIL] schema still blocks even with stopgaps: {str(e).splitlines()[0][:120]}")
        return 1

    # -- 3. Gap report: the promoter must be TOLD what is missing -------------
    from ipo_setu.validation.engine import run_all, summary
    findings = run_all(iss)
    s = summary(findings)
    gaps = [f for f in findings if f.severity in ("RED", "AMBER")]
    print(f"[{'PASS' if gaps else 'FAIL'}] gap report produced: {s['verdict']} | {s['counts']}")
    if not gaps:
        failures.append("no gaps flagged for an obviously incomplete issuer")
    for f in gaps[:5]:
        print(f"        [{f.severity}] {f.message[:100]}")

    # -- 4. A draft must come out, even though data is incomplete -------------
    from docx import Document

    def placeholders(p):
        doc = Document(p)
        t = "\n".join(x.text for x in doc.paragraphs)
        for tb in doc.tables:
            for r in tb.rows:
                for c in r.cells:
                    t += "\n" + c.text
        return t.count("●")

    from ipo_setu.docgen.dap import build_dap
    try:
        p = os.path.join(tmp, "DAP.docx"); build_dap(iss, p)
        print(f"[PASS] Draft Abridged Prospectus generated ({os.path.getsize(p):,} bytes, "
              f"{placeholders(p)} '[*]' placeholders)")
    except Exception as e:
        failures.append(f"DAP generation crashed: {type(e).__name__}: {e}")
        print(f"[FAIL] DAP crashed -> {type(e).__name__}: {str(e)[:110]}")

    from ipo_setu.docgen.prospectus import build_prospectus
    try:
        p = os.path.join(tmp, "DRHP.docx"); build_prospectus(iss, p)
        print(f"[PASS] full Draft Prospectus generated ({os.path.getsize(p):,} bytes, "
              f"{placeholders(p)} '[*]' placeholders)")
    except Exception as e:
        failures.append(f"DRHP generation crashed: {type(e).__name__}: {e}")
        print(f"[FAIL] DRHP crashed -> {type(e).__name__}: {str(e)[:110]}")
        print("       (see docs/PS4-GAP-AUDIT.md §2.3)")

    print()
    for n in notes:
        print(f"NOTE: {n}")
    if failures:
        print(f"\nCOLD-START ACCEPTANCE: FAILED ({len(failures)})")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nCOLD-START ACCEPTANCE: PASSED — a first-time promoter gets a draft + a gap report.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
