"""Document extraction: promoter's raw documents -> Issuer Data Model fragments.

Each extractor pairs an LLM structured-output call with a rule-based post-check
(totals must tie). Every extracted value carries provenance so the reviewer can
trace it. Works with any provider via llm.LLM; a deterministic mock keeps the
demo runnable with no API key.
"""
from __future__ import annotations

from .llm import LLM

# ----------------------------------------------------------- financials

FINANCIALS_SCHEMA = {
    "type": "object",
    "properties": {
        "basis": {"enum": ["standalone", "consolidated"]},
        "gaap": {"enum": ["IndAS", "AS"]},
        "periods": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "periodId": {"type": "string"},
                    "label": {"type": "string"},
                    "endDate": {"type": "string"},
                    "kind": {"enum": ["fiscal", "stub"]},
                    "equityShareCapitalMn": {"type": ["number", "null"]},
                    "netWorthMn": {"type": ["number", "null"]},
                    "revenueFromOperationsMn": {"type": ["number", "null"]},
                    "otherIncomeMn": {"type": ["number", "null"]},
                    "pbtMn": {"type": ["number", "null"]},
                    "patMn": {"type": ["number", "null"]},
                    "financeCostsMn": {"type": ["number", "null"]},
                    "depreciationAmortisationMn": {"type": ["number", "null"]},
                    "totalBorrowingsMn": {"type": ["number", "null"]},
                    "cashFlowOperatingMn": {"type": ["number", "null"]},
                    "cashFlowInvestingMn": {"type": ["number", "null"]},
                    "cashFlowFinancingMn": {"type": ["number", "null"]},
                },
                "required": ["periodId", "kind"],
            },
        },
    },
    "required": ["basis", "periods"],
}

_FIN_SYSTEM = (
    "You are a financial-data extraction engine for Indian SME IPO offer documents. "
    "You read restated financial statements and emit structured data. All monetary values "
    "must be normalised to ₹ MILLION with two decimals (convert from lakhs: ÷10; from crore: ×10; "
    "from rupees: ÷1,000,000). Never invent numbers — use null for anything not present. "
    "Return the three most recent full financial years (kind='fiscal') plus any stub/interim period "
    "(kind='stub'), most recent first."
)


def extract_financials(raw_text: str, llm: LLM | None = None) -> dict:
    """Extract restated-financials periods from pasted statement text. Returns
    {periods, basis, gaap, provenance, checks}."""
    llm = llm or LLM()
    prompt = (
        "Extract the restated financial information from the following document text. "
        "Emit ₹ million values.\n\n---DOCUMENT---\n" + raw_text[:60000] + "\n---END---"
    )
    data = llm.complete_json(_FIN_SYSTEM, prompt, FINANCIALS_SCHEMA, mock_fn=_mock_financials)
    checks = _check_financials(data)
    return {
        **data,
        "provenance": {"source": "upload:financials", "extractedBy": llm.info()},
        "checks": checks,
    }


def _check_financials(data: dict) -> list[dict]:
    """Rule-based post-validation of the extracted numbers (totals tie, signs sane)."""
    out = []
    for p in data.get("periods", []):
        pid = p.get("periodId", "?")
        rev, oi, ti = p.get("revenueFromOperationsMn"), p.get("otherIncomeMn"), p.get("totalIncomeMn")
        if rev is not None and oi is not None and ti is not None:
            ok = abs((rev + oi) - ti) <= 0.011
            out.append({"period": pid, "check": "total income = revenue + other income",
                        "ok": ok})
        nw, pat = p.get("netWorthMn"), p.get("patMn")
        if nw is not None and pat is not None and nw <= 0:
            out.append({"period": pid, "check": "net worth positive", "ok": False})
    return out


def _mock_financials(system: str, prompt: str, schema: dict) -> dict:
    """Deterministic stub used when no LLM key is configured (keeps the demo runnable).
    Returns a small, obviously-synthetic dataset so it's never mistaken for real extraction."""
    return {
        "basis": "standalone",
        "gaap": "IndAS",
        "periods": [
            {"periodId": "FY-DEMO-3", "kind": "fiscal", "label": "[MOCK] latest FY",
             "revenueFromOperationsMn": 1000.0, "otherIncomeMn": 10.0, "patMn": 80.0,
             "netWorthMn": 300.0, "equityShareCapitalMn": 150.0, "totalBorrowingsMn": 200.0},
            {"periodId": "FY-DEMO-2", "kind": "fiscal", "label": "[MOCK] prior FY",
             "revenueFromOperationsMn": 800.0, "otherIncomeMn": 8.0, "patMn": 60.0,
             "netWorthMn": 220.0, "equityShareCapitalMn": 150.0, "totalBorrowingsMn": 180.0},
            {"periodId": "FY-DEMO-1", "kind": "fiscal", "label": "[MOCK] earliest FY",
             "revenueFromOperationsMn": 650.0, "otherIncomeMn": 6.0, "patMn": 45.0,
             "netWorthMn": 160.0, "equityShareCapitalMn": 150.0, "totalBorrowingsMn": 160.0},
        ],
    }


# ----------------------------------------------------------- identity (MOA / COI)

IDENTITY_SCHEMA = {
    "type": "object",
    "properties": {
        "legalName": {"type": "string"},
        "cin": {"type": ["string", "null"]},
        "incorporationDate": {"type": ["string", "null"]},
        "rocOffice": {"type": ["string", "null"]},
        "registeredOffice": {
            "type": "object",
            "properties": {
                "line1": {"type": "string"}, "city": {"type": "string"},
                "state": {"type": "string"}, "pincode": {"type": "string"},
            },
            "required": ["line1"],
        },
        "objectsSummary": {"type": ["string", "null"]},
    },
    "required": ["legalName"],
}

_ID_SYSTEM = (
    "You extract company identity fields from an Indian Certificate of Incorporation / "
    "Memorandum of Association. Return exact values; use null where not present. Do not guess a CIN.")


def extract_identity(raw_text: str, llm: LLM | None = None) -> dict:
    llm = llm or LLM()
    prompt = "Extract identity fields from:\n\n---DOCUMENT---\n" + raw_text[:40000] + "\n---END---"
    data = llm.complete_json(_ID_SYSTEM, prompt, IDENTITY_SCHEMA, mock_fn=_mock_identity)
    return {**data, "provenance": {"source": "upload:moa_coi", "extractedBy": llm.info()}}


def _mock_identity(system: str, prompt: str, schema: dict) -> dict:
    return {"legalName": "[MOCK] Sample Private Limited", "cin": None,
            "registeredOffice": {"line1": "[MOCK] provide MOA/COI to extract"}}
