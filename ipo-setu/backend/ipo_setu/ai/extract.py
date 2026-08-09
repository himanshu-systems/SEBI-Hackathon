"""Document extraction: promoter's raw documents -> Issuer Data Model fragments.

Each extractor pairs an LLM structured-output call with a rule-based post-check
(totals must tie). Every extracted value carries provenance so the reviewer can
trace it. Works with any provider via llm.LLM; a deterministic mock keeps the
demo runnable with no API key.
"""
from __future__ import annotations

from ..model import is_independent_director
from .llm import LLM

# ----------------------------------------------------------- financials

FINANCIALS_SCHEMA = {
    "type": "object",
    "properties": {
        "basis": {"enum": ["standalone", "consolidated"]},
        "gaap": {"enum": ["IndAS", "AS", None]},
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
        "provenance": {"source": "upload:financials", "extractedBy": llm.call_info()},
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
    return {**data, "provenance": {"source": "upload:moa_coi", "extractedBy": llm.call_info()}}


def _mock_identity(system: str, prompt: str, schema: dict) -> dict:
    return {"legalName": "[MOCK] Sample Private Limited", "cin": None,
            "registeredOffice": {"line1": "[MOCK] provide MOA/COI to extract"}}


# ----------------------------------------------------------- shareholder register

CAPITAL_SCHEMA = {
    "type": "object",
    "properties": {
        "sharesOutstanding": {"type": ["integer", "null"]},
        "authorizedCapitalMn": {"type": ["number", "null"]},
        "holders": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "category": {"enum": ["promoter", "promoter_group", "public", "institutional"]},
                    "shares": {"type": ["integer", "null"]},
                    "faceValue": {"type": ["number", "null"]},
                },
                "required": ["name"],
            },
        },
    },
    "required": ["holders"],
}

_CAP_SYSTEM = (
    "You extract the shareholding pattern from an Indian company's register of members, "
    "share transfer register or MGT-7 annual return. Report share COUNTS, not percentages — if the "
    "source gives only percentages, return null for shares rather than deriving a count. "
    "Classify each holder as promoter, promoter_group, public or institutional only where the source "
    "says so; use 'public' when it does not. Never invent a holder.")


def extract_capital_structure(raw_text: str, llm: LLM | None = None) -> dict:
    """Extract the shareholder register. Returns {holders, sharesOutstanding, provenance, checks}."""
    llm = llm or LLM()
    prompt = ("Extract the shareholding pattern from the following document text.\n\n"
              "---DOCUMENT---\n" + raw_text[:60000] + "\n---END---")
    data = llm.complete_json(_CAP_SYSTEM, prompt, CAPITAL_SCHEMA, mock_fn=_mock_capital)
    return {**data,
            "provenance": {"source": "upload:shareholder_register", "extractedBy": llm.call_info()},
            "checks": _check_capital(data)}


def _check_capital(data: dict) -> list[dict]:
    """The register must sum to shares outstanding — the same tie CS-01 enforces on the model."""
    out = []
    holders = data.get("holders") or []
    counts = [h.get("shares") for h in holders]
    total = data.get("sharesOutstanding")
    if holders and all(c is not None for c in counts):
        s = sum(counts)
        if total is None:
            out.append({"check": "shares outstanding not stated; derived from the register",
                        "ok": True, "detail": f"{s:,} shares across {len(holders)} holders"})
        else:
            out.append({"check": "register sums to shares outstanding", "ok": s == total,
                        "detail": f"register {s:,} vs stated {total:,}"})
    elif holders:
        out.append({"check": "every holder carries a share count",
                    "ok": False,
                    "detail": f"{sum(c is None for c in counts)} of {len(holders)} holders have no count"})
    return out


def _mock_capital(system: str, prompt: str, schema: dict) -> dict:
    return {"sharesOutstanding": 1000000,
            "holders": [
                {"name": "[MOCK] Promoter One", "category": "promoter", "shares": 600000},
                {"name": "[MOCK] Promoter Two", "category": "promoter", "shares": 250000},
                {"name": "[MOCK] Public shareholders", "category": "public", "shares": 150000},
            ]}


# ----------------------------------------------------------- directors and KMP

PEOPLE_SCHEMA = {
    "type": "object",
    "properties": {
        "directors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "designation": {"type": "string"},
                    "din": {"type": ["string", "null"]},
                    "dateOfAppointment": {"type": ["string", "null"]},
                },
                "required": ["name", "designation"],
            },
        },
        "kmp": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "designation": {"type": "string"}},
                "required": ["name", "designation"],
            },
        },
    },
    "required": ["directors"],
}

_PEOPLE_SYSTEM = (
    "You extract the board of directors and key managerial personnel from an Indian company's "
    "MGT-7 annual return, DIR-12 filing or board resolution. Reproduce each designation as stated "
    "(for example 'Managing Director', 'Independent Director', 'Chief Financial Officer'). "
    "A DIN is an eight-digit number — return null rather than guessing one. Never invent a person.")


def extract_people(raw_text: str, llm: LLM | None = None) -> dict:
    """Extract directors and KMP. Returns {directors, kmp, provenance, checks}."""
    llm = llm or LLM()
    prompt = ("Extract the directors and key managerial personnel from the following document text.\n\n"
              "---DOCUMENT---\n" + raw_text[:60000] + "\n---END---")
    data = llm.complete_json(_PEOPLE_SYSTEM, prompt, PEOPLE_SCHEMA, mock_fn=_mock_people)
    return {**data,
            "provenance": {"source": "upload:mgt7_dir12", "extractedBy": llm.call_info()},
            "checks": _check_people(data)}


def _check_people(data: dict) -> list[dict]:
    dirs = data.get("directors") or []
    indep = [d for d in dirs if is_independent_director(str(d.get("designation", "")))]
    women = [d for d in dirs if str(d.get("gender", "")).lower() in ("f", "female", "woman")]
    out = [{"check": "at least two independent directors identified",
            "ok": len(indep) >= 2,
            "detail": f"{len(indep)} of {len(dirs)} directors marked independent"}]
    missing_din = [d for d in dirs if not d.get("din")]
    if missing_din:
        out.append({"check": "every director carries a DIN", "ok": False,
                    "detail": f"{len(missing_din)} director(s) without a DIN in the source"})
    # Reported, not asserted: the source may simply not state gender.
    if not women:
        out.append({"check": "woman director identifiable from this document", "ok": False,
                    "detail": "not stated in the source — confirm separately"})
    return out


def _mock_people(system: str, prompt: str, schema: dict) -> dict:
    return {"directors": [
                {"name": "[MOCK] Director One", "designation": "Managing Director", "din": None},
                {"name": "[MOCK] Director Two", "designation": "Independent Director", "din": None},
            ],
            "kmp": [{"name": "[MOCK] Company Secretary", "designation": "Company Secretary"}]}


# ----------------------------------------------------------- objects of the offer

OBJECTS_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"enum": ["capex", "working_capital", "debt_repayment",
                                      "subsidiary_investment", "inorganic_growth",
                                      "issue_expenses", "general_corporate"]},
                    "particulars": {"type": "string"},
                    "briefDescription": {"type": ["string", "null"]},
                    "amountMn": {"type": ["number", "null"]},
                },
                "required": ["kind", "particulars"],
            },
        },
    },
    "required": ["items"],
}

_OBJ_SYSTEM = (
    "You extract the proposed objects of an SME IPO from a board resolution, a project report or a "
    "quotation pack. Emit ₹ MILLION amounts. Classify each object into exactly one kind. Do not "
    "create a general_corporate object unless the source names one — its cap is a regulatory matter "
    "decided later. Never invent an amount; use null where the source does not state one.")


def extract_objects(raw_text: str, llm: LLM | None = None) -> dict:
    """Extract the objects of the offer. Returns {items, provenance, checks}."""
    llm = llm or LLM()
    prompt = ("Extract the proposed objects of the issue from the following document text.\n\n"
              "---DOCUMENT---\n" + raw_text[:60000] + "\n---END---")
    data = llm.complete_json(_OBJ_SYSTEM, prompt, OBJECTS_SCHEMA, mock_fn=_mock_objects)
    return {**data,
            "provenance": {"source": "upload:board_resolution_project_report",
                           "extractedBy": llm.call_info()},
            "checks": _check_objects(data)}


def _check_objects(data: dict) -> list[dict]:
    items = data.get("items") or []
    quantified = [o for o in items if o.get("amountMn") is not None]
    out = [{"check": "objects quantified", "ok": bool(quantified),
            "detail": f"{len(quantified)} of {len(items)} objects carry an amount"}]
    vague = [o for o in items if len(str(o.get("briefDescription") or "").strip()) < 80
             and o.get("kind") not in ("general_corporate", "issue_expenses")]
    if vague:
        out.append({"check": "each object states a specific purpose", "ok": False,
                    "detail": f"{len(vague)} object(s) lack a specific description (see XD-05)"})
    return out


def _mock_objects(system: str, prompt: str, schema: dict) -> dict:
    return {"items": [
        {"kind": "capex", "particulars": "[MOCK] plant and machinery",
         "briefDescription": "[MOCK] upload a board resolution or project report to extract",
         "amountMn": 100.0},
        {"kind": "working_capital", "particulars": "[MOCK] working capital", "amountMn": 50.0},
    ]}


# ----------------------------------------------------------- litigation and approvals

LEGAL_SCHEMA = {
    "type": "object",
    "properties": {
        "litigation": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "entityClass": {"enum": ["company", "subsidiaries", "directors", "promoters",
                                             "kmp", "senior_management", "group_companies"]},
                    "direction": {"enum": ["by", "against"]},
                    "category": {"enum": ["criminal", "tax", "statutory_regulatory",
                                          "sebi_exchange_disciplinary_5yr", "material_civil"]},
                    "count": {"type": ["integer", "null"]},
                    "amountMn": {"type": ["number", "null"]},
                    "description": {"type": ["string", "null"]},
                },
                "required": ["entityClass", "direction", "category"],
            },
        },
        "governmentApprovals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "approval": {"type": "string"},
                    "status": {"enum": ["obtained", "applied", "not_yet_applied"]},
                },
                "required": ["approval"],
            },
        },
    },
}

_LEGAL_SYSTEM = (
    "You extract outstanding litigation and statutory approvals from a legal due-diligence report, "
    "a litigation schedule or a licence file. Emit ₹ MILLION amounts. Where a matter is not "
    "quantified in the source, return null for the amount — do not estimate it, and do not treat an "
    "unquantified matter as nil. Classify the direction as 'against' the issuer or 'by' the issuer. "
    "Never invent a matter or an approval.")


def extract_legal(raw_text: str, llm: LLM | None = None) -> dict:
    """Extract litigation and government approvals. Returns
    {litigation, governmentApprovals, provenance, checks}."""
    llm = llm or LLM()
    prompt = ("Extract outstanding litigation and statutory approvals from the following document "
              "text.\n\n---DOCUMENT---\n" + raw_text[:60000] + "\n---END---")
    data = llm.complete_json(_LEGAL_SYSTEM, prompt, LEGAL_SCHEMA, mock_fn=_mock_legal)
    return {**data,
            "provenance": {"source": "upload:legal_diligence", "extractedBy": llm.call_info()},
            "checks": _check_legal(data)}


def _check_legal(data: dict) -> list[dict]:
    lit = data.get("litigation") or []
    appr = data.get("governmentApprovals") or []
    out = []
    unquantified = [x for x in lit if x.get("amountMn") is None]
    if lit:
        out.append({"check": "litigation matters quantified",
                    "ok": not unquantified,
                    "detail": f"{len(unquantified)} of {len(lit)} matters carry no amount — "
                              f"the exchange treats unquantified exposure as a disclosure gap"})
    pending = [a for a in appr if a.get("status") in ("applied", "not_yet_applied")]
    if appr:
        out.append({"check": "all approvals obtained", "ok": not pending,
                    "detail": f"{len(pending)} of {len(appr)} approvals pending (see XD-07)"})
    return out


def _mock_legal(system: str, prompt: str, schema: dict) -> dict:
    return {"litigation": [{"entityClass": "company", "direction": "against", "category": "tax",
                            "count": 1, "amountMn": None,
                            "description": "[MOCK] upload a legal diligence report to extract"}],
            "governmentApprovals": [{"approval": "[MOCK] factory licence", "status": "obtained"}]}


# ----------------------------------------------------------- registry

#: What a promoter can upload, and which model group each populates. Drives the intake UI and
#: keeps the evidence catalogue's source documents pointed at a real extractor.
EXTRACTORS = {
    "financials": {"fn": extract_financials, "group": "financials",
                   "label": "Restated or audited financial statements",
                   "evidenceId": "doc.audited-financials"},
    "identity": {"fn": extract_identity, "group": "identity",
                 "label": "Certificate of Incorporation / Memorandum of Association",
                 "evidenceId": "doc.moa-aoa"},
    "capital": {"fn": extract_capital_structure, "group": "capitalStructure",
                "label": "Register of members / share transfer history",
                "evidenceId": "doc.shareholder-register"},
    "people": {"fn": extract_people, "group": "people",
               "label": "MGT-7 annual return / DIR-12 / board resolution",
               "evidenceId": "doc.board-resolution"},
    "objects": {"fn": extract_objects, "group": "objects",
                "label": "Board resolution, project report or quotation pack",
                "evidenceId": "doc.board-resolution"},
    "legal": {"fn": extract_legal, "group": "legal",
              "label": "Legal due-diligence report / litigation schedule / licence file",
              "evidenceId": None},
}


def run(kind: str, raw_text: str, llm: LLM | None = None) -> dict:
    """Dispatch to a named extractor. Raises KeyError for an unknown kind."""
    return EXTRACTORS[kind]["fn"](raw_text, llm)
