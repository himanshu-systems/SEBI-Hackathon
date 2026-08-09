"""AI narrative drafting with a zero-hallucinated-numbers guarantee.

The problem an SME IPO tool must solve is trust: an LLM that writes "we hold a 38%
market share" from thin air is worse than useless to a regulator. IPO Setu makes
that failure structurally impossible:

  1. build_fact_sheet(iss)  distils the Issuer Data Model into a flat table of
     figures, each with a stable id, a formatted value and a source field path.
  2. The drafter (LLM or the keyless mock) writes prose in which EVERY figure is a
     ``{{factId}}`` token — the model is forbidden from typing a digit.
  3. render_tokens substitutes each token with its formatted value and records the
     exact character span, so every number on the page carries provenance.
  4. numeric_audit re-scans the rendered prose: any digit NOT inside a fact span
     (and not a date / structural count) is an unsourced figure and is flagged.

The result: a reviewer can click any number and see the field it came from, and any
number the model invented anyway is caught by the audit — deterministically, with
no API key required.
"""
from __future__ import annotations

import json
import re

from ..model import (PLACEHOLDER, Issuer, fmt_date_long, fmt_mn, fmt_num,
                     fmt_pct, fmt_rupees)
from .llm import LLM
from . import numeric_audit as na

_TOKEN_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.:\-]+)\s*\}\}")


# ============================================================ fact sheet

def _fval(unit: str, v) -> str:
    if v is None:
        return PLACEHOLDER
    if unit == "money":
        return "₹" + fmt_mn(v) + " million"
    if unit == "pct":
        return fmt_pct(v)
    if unit == "count":
        return f"{int(round(v)):,}"
    if unit == "times":
        return fmt_num(v) + " times"
    if unit == "rupees":
        return "₹" + fmt_rupees(v)
    if unit == "date":
        return fmt_date_long(v)
    return fmt_num(v)


def _add(facts: dict, fid: str, unit: str, raw, label: str, source: str) -> None:
    """Register a fact — skipping anything absent, so a token for missing data
    renders as [●] (never a fabricated value)."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return
    facts[fid] = {"id": fid, "unit": unit, "raw": raw,
                  "value": _fval(unit, raw), "label": label, "source": source}


def _slug(s: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", s.lower())).strip("-")

# KPIs get a stable alias in addition to their slug, so prompts and prose can use a
# clean, predictable id for the handful of universally-cited operating metrics.
_KPI_ALIASES = [
    (("cnc", "machine"), "cnc-machines"),
    (("capacity", "util"), "capacity-utilisation"),
    (("active", "customer"), "active-customers"),
    (("export",), "export-share"),
]

_KPI_UNIT = {"%": "pct", "number": "count", "₹ in million": "money", "times": "times"}


def build_fact_sheet(iss: Issuer) -> dict:
    """Flatten the issuer model into ``{factId: {value, raw, label, source, unit}}``."""
    facts: dict = {}
    periods = iss.periods()
    short = {p["periodId"]: p.get("shortLabel", p["periodId"]) for p in periods}

    for p in periods:
        pid = p["periodId"]
        sl = short[pid]
        src = f"financials.periods[{pid}]"
        _add(facts, f"revenue.{pid}", "money", p.get("revenueFromOperationsMn"),
             f"Revenue from operations, {sl}", f"{src}.revenueFromOperationsMn")
        _add(facts, f"pat.{pid}", "money", p.get("patMn"),
             f"Profit after tax, {sl}", f"{src}.patMn")
        _add(facts, f"networth.{pid}", "money", p.get("netWorthMn"),
             f"Net worth, {sl}", f"{src}.netWorthMn")
        _add(facts, f"borrowings.{pid}", "money", p.get("totalBorrowingsMn"),
             f"Total borrowings, {sl}", f"{src}.totalBorrowingsMn")
        _add(facts, f"receivables.{pid}", "money", p.get("tradeReceivablesMn"),
             f"Trade receivables, {sl}", f"{src}.tradeReceivablesMn")
        _add(facts, f"enddate.{pid}", "date", p.get("endDate"),
             f"Period end, {sl}", f"{src}.endDate")
        d = iss.derived(p)
        _add(facts, f"ebitda.{pid}", "money", d.get("ebitdaMn"),
             f"EBITDA, {sl}", f"derived: EBITDA, {sl}")
        _add(facts, f"ebitdamargin.{pid}", "pct", d.get("ebitdaMarginPct"),
             f"EBITDA margin, {sl}", f"derived: EBITDA / revenue, {sl}")
        _add(facts, f"ronw.{pid}", "pct", d.get("ronwPct"),
             f"Return on net worth, {sl}", f"derived: PAT / net worth, {sl}")
        _add(facts, f"debtequity.{pid}", "times", d.get("debtEquity"),
             f"Debt-to-equity, {sl}", f"derived: borrowings / net worth, {sl}")
        _add(facts, f"eps.{pid}", "rupees", d.get("basicEps"),
             f"Basic EPS, {sl}", f"derived: PAT / weighted avg shares, {sl}")

    # CAGRs across the full-year periods (latest-first ordering)
    fisc = [p for p in periods if p.get("kind") == "fiscal"]
    if len(fisc) >= 2:
        n = len(fisc) - 1
        for key, field, lbl in [("revenue", "revenueFromOperationsMn", "Revenue"),
                                 ("pat", "patMn", "PAT")]:
            a, b = fisc[0].get(field), fisc[-1].get(field)
            if a and b and b > 0:
                cagr = ((a / b) ** (1 / n) - 1) * 100
                _add(facts, f"{key}.cagr", "pct", round(cagr, 2),
                     f"{lbl} CAGR, {short[fisc[-1]['periodId']]}–{short[fisc[0]['periodId']]}",
                     f"computed: {field} CAGR")

    # KPIs (+ stable aliases)
    for k in iss.financials.get("kpis", []):
        unit = _KPI_UNIT.get(k.get("unit", ""), "number")
        base = _slug(k["name"])
        nm = k["name"].lower()
        alias = next((a for kws, a in _KPI_ALIASES if all(w in nm for w in kws)), None)
        for pid, val in (k.get("byPeriod") or {}).items():
            lbl = f"{k['name']}, {short.get(pid, pid)}"
            src = f"financials.kpis[{k['name']}].{pid}"
            _add(facts, f"kpi.{base}.{pid}", unit, val, lbl, src)
            if alias:
                _add(facts, f"{alias}.{pid}", unit, val, lbl, src)

    # Business scale / footprint
    b = iss.business
    _add(facts, "verticals.count", "count", len(b.get("verticals") or []) or None,
         "Number of business verticals", "business.verticals")
    _add(facts, "facilities.count", "count", len(b.get("facilities") or []) or None,
         "Number of facilities", "business.facilities")
    geo = b.get("geographies") or {}
    _add(facts, "geo.states", "count", geo.get("statesCount"),
         "States served", "business.geographies.statesCount")
    _add(facts, "geo.ut", "count", geo.get("utCount"),
         "Union territories served", "business.geographies.utCount")
    for pid, cnt in (b.get("employees") or {}).items():
        _add(facts, f"employees.{pid}", "count", cnt,
             f"Employees, {short.get(pid, pid)}", f"business.employees.{pid}")
    for pid, cc in ((b.get("customerConcentration") or {}).get("byPeriod") or {}).items():
        _add(facts, f"concentration.top5.{pid}", "pct", cc.get("top5Pct"),
             f"Top-5 customer concentration, {short.get(pid, pid)}",
             f"business.customerConcentration.byPeriod.{pid}.top5Pct")
        _add(facts, f"concentration.top10.{pid}", "pct", cc.get("top10Pct"),
             f"Top-10 customer concentration, {short.get(pid, pid)}",
             f"business.customerConcentration.byPeriod.{pid}.top10Pct")

    # Offer + capital
    comp = iss.offer.get("components") or {}
    fi = comp.get("freshIssue") or {}
    _add(facts, "offer.freshissue", "money", fi.get("amountMn"),
         "Fresh issue size", "offer.components.freshIssue.amountMn")
    _add(facts, "offer.facevalue", "rupees", iss.offer.get("faceValue"),
         "Face value per equity share", "offer.faceValue")
    _add(facts, "capital.authorized", "money", iss.capital.get("authorizedCapitalMn"),
         "Authorised share capital", "capitalStructure.authorizedCapitalMn")
    _add(facts, "capital.shares", "count", iss.capital.get("sharesOutstanding"),
         "Equity shares outstanding", "capitalStructure.sharesOutstanding")
    for i, ob in enumerate(iss.objects.get("items") or []):
        _add(facts, f"objects.{i}", "money", ob.get("amountMn"),
             f"Object: {ob.get('particulars', '')[:60]}", f"objects.items[{i}].amountMn")

    return facts


def fact_sheet_lines(facts: dict) -> str:
    """Compact ``id — label — value`` listing for the drafting prompt."""
    return "\n".join(f"{{{{{f['id']}}}}} — {f['label']} — {f['value']}"
                     for f in facts.values())


def fact_sheet_public(facts: dict) -> list[dict]:
    return [{"id": f["id"], "label": f["label"], "value": f["value"], "source": f["source"]}
            for f in facts.values()]


# ============================================================ token render + assemble

#: A fact's rendered value is already fully unit-formatted (_fval prepends ₹, appends
#: "million"/"times"). The drafting model sometimes ALSO writes its own symbol/unit
#: immediately around the token despite the system prompt — observed live: "grew ...
#: from ₹{{token}} million" where the token itself renders "₹978.44 million", producing
#: "₹₹978.44 million million". Strip the model's redundant wrapper deterministically
#: rather than relying on prompt compliance for it — the fact/audit spans are the
#: guarantee; this keeps what surrounds them from undermining it cosmetically.
#: No \A/^ anchor: Pattern.match(text, pos) already requires the match to start exactly
#: at pos, and \A specifically means index 0 of the *string* regardless of pos — using it
#: here would silently never match once pos > 0.
_TRAILING_UNIT_RE = {
    # \b after a literal % is not a real word boundary when % is followed by punctuation
    # (both are non-word characters, so \b never fires there) — only the word
    # alternatives need \b to avoid a partial match like "millionaire".
    "million": re.compile(r"\s*million\b", re.I),
    "%": re.compile(r"\s*(?:percent\b|per\s*cent\b|%)", re.I),
    "times": re.compile(r"\s*times\b", re.I),
}


def render_tokens(text: str, facts: dict):
    """Replace ``{{id}}`` with the fact value; return (rendered, spans, missing)."""
    parts: list[str] = []
    spans: list[dict] = []
    missing: list[str] = []
    cursor, last = 0, 0
    for m in _TOKEN_RE.finditer(text):
        pre = text[last:m.start()]
        fid = m.group(1)
        fact = facts.get(fid)
        if fact is not None and fact["value"].startswith("₹"):
            # a ₹ the model wrote just before a token whose value already carries one
            stripped = re.sub(r"₹\s*\Z", "", pre)
            pre = stripped
        parts.append(pre); cursor += len(pre)
        if fact is None:
            parts.append(PLACEHOLDER); cursor += len(PLACEHOLDER)
            missing.append(fid)
            last = m.end()
            continue
        val = fact["value"]
        spans.append({"start": cursor, "end": cursor + len(val), "factId": fid,
                      "source": fact["source"], "value": val, "label": fact["label"]})
        parts.append(val); cursor += len(val)
        last = m.end()
        for unit, pat in _TRAILING_UNIT_RE.items():
            if val.endswith(unit):
                m2 = pat.match(text, last)
                if m2:
                    last = m2.end()
                break
    parts.append(text[last:])
    return "".join(parts), spans, missing


def _assemble(section_id: str, title: str, paragraphs: list[dict], facts: dict,
              info: dict, adversarial: bool) -> dict:
    para_out, findings, used = [], [], {}
    n_sourced = n_unsourced = n_benign = 0
    gaps: list[str] = []
    for para in paragraphs:
        raw = para.get("text", "")
        if not raw.strip():
            continue
        rendered, spans, missing = render_tokens(raw, facts)
        au = na.audit(rendered, spans)
        para_out.append({
            "topic": para.get("topic") or para.get("archetype") or "",
            "text": rendered,
            "segments": na.segments(rendered, spans, au["findings"]),
        })
        n_sourced += au["sourced"]; n_unsourced += au["unsourced"]; n_benign += au["benign"]
        for f in au["findings"]:
            findings.append({**f, "paragraph": para.get("topic") or para.get("archetype") or ""})
        for s in spans:
            u = used.setdefault(s["factId"], {"factId": s["factId"], "value": s["value"],
                                              "label": s["label"], "source": s["source"], "count": 0})
            u["count"] += 1
        gaps += missing

    clean = n_unsourced == 0 and not gaps
    if clean:
        verdict = "ALL FIGURES TRACED TO SOURCE"
    else:
        bits = []
        if n_unsourced:
            bits.append(f"{n_unsourced} unsourced figure{'s' if n_unsourced != 1 else ''}")
        if gaps:
            bits.append(f"{len(gaps)} unknown fact reference{'s' if len(gaps) != 1 else ''}")
        verdict = "FLAGGED: " + " · ".join(bits)

    return {
        "section": section_id,
        "title": title,
        "paragraphs": para_out,
        "provenance": sorted(used.values(), key=lambda x: -x["count"]),
        "audit": {"sourced": n_sourced, "unsourced": n_unsourced, "benign": n_benign,
                  "provenanceGaps": gaps, "clean": clean, "verdict": verdict,
                  "findings": findings},
        "generatedBy": info,
        "adversarial": adversarial,
    }


# ============================================================ drafters

_SYSTEM = (
    "You are a drafting engine for Indian SME IPO offer documents governed by the SEBI "
    "ICDR Regulations. Write in the formal, third-person, registered-prospectus register "
    "(“Our Company”, “we”, “our”). "
    "CRITICAL, NON-NEGOTIABLE RULE: you must NEVER write a numeric digit yourself. Every "
    "figure — amounts, percentages, counts, ratios and dates — must be inserted as a "
    "{{factId}} token chosen ONLY from the FACT SHEET supplied. If a figure you want is not "
    "in the fact sheet, omit it or write [●]. Never invent market-share, ranking or "
    "superlative claims; state only what the data supports. Output JSON only."
)

_BO_SCHEMA = {
    "type": "object",
    "properties": {
        "paragraphs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string"},
                    "text": {"type": "string"},
                    "factRefs": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["text"],
            },
        },
    },
    "required": ["paragraphs"],
}

_RF_SCHEMA = {
    "type": "object",
    "properties": {
        "risks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "archetype": {"type": "string"},
                    "text": {"type": "string"},
                    "factRefs": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["text"],
            },
        },
    },
    "required": ["risks"],
}


#: Planted for the adversarial test against a LIVE draft. The mock drafters already plant
#: their own (business-specific) fake when adversarial=True, but that branch never runs
#: for a live provider — this must work for whatever issuer is loaded, not just the demo
#: company, so it stays sector-agnostic rather than naming "precision-machining" the way
#: the mock text does.
_ADVERSARIAL_CLAIM = ("We believe we hold an estimated 35% share of our addressable "
                     "market, the highest among comparable participants in the segments we serve.")


def draft_business_overview(iss: Issuer, llm: LLM | None = None,
                            adversarial: bool = False) -> dict:
    llm = llm or LLM()
    facts = build_fact_sheet(iss)
    if llm.provider == "mock":
        paras = _mock_business_overview(iss, facts, adversarial)
    else:
        b = iss.business
        ctx = (
            f"COMPANY: {iss.identity['legalName']}\n"
            f"WHAT WE DO: {b.get('overview', '')}\n"
            f"VERTICALS: {'; '.join(v['name'] for v in b.get('verticals', []))}\n"
            f"INDUSTRIES: {b.get('industriesServed', '')}\n"
            f"STRENGTHS: {'; '.join((s['text'] if isinstance(s, dict) else s) for s in b.get('strengths', []))}\n\n"
            f"FACT SHEET (use these tokens for every number):\n{fact_sheet_lines(facts)}\n\n"
            "Draft 4–5 short paragraphs for the “Summary of our Business” section: "
            "(1) what we do and how we are structured; (2) our scale and financial track record; "
            "(3) operations, capacity and customers; (4) markets, geography and exports; "
            "(5) the offer and use of proceeds. Every figure must be a {{token}}."
        )
        data = llm.complete_json(_SYSTEM, ctx, _BO_SCHEMA, max_tokens=8000,
                                 mock_fn=lambda s, p, sc: {"paragraphs": _mock_business_overview(iss, facts, adversarial)})
        paras = data["paragraphs"]
        if adversarial:
            paras = [*paras, {"topic": "adversarial test", "text": _ADVERSARIAL_CLAIM}]
    return _assemble("business-overview", "Summary of our Business", paras, facts,
                     llm.call_info(), adversarial)


def draft_industry_overview(iss: Issuer, llm: LLM | None = None,
                            adversarial: bool = False) -> dict:
    """Industry Overview commentary.

    A filed Industry Overview reproduces a commissioned market-research report, which we cannot
    author. What we can draft is the issuer-specific commentary that positions the company within
    the industry data it has supplied — under the same no-invented-digits guarantee, and with the
    commissioned-report attribution left to the chapter template.
    """
    llm = llm or LLM()
    facts = build_fact_sheet(iss)
    if llm.provider == "mock":
        paras = _mock_industry_overview(iss, facts, adversarial)
    else:
        b, ind = iss.business, iss.industry
        ctx = (
            f"COMPANY: {iss.identity['legalName']} — {b.get('overview', '')}\n"
            f"INDUSTRIES SERVED: {b.get('industriesServed', '')}\n"
            f"INDUSTRY REPORT: {ind.get('reportSource', '')} by {ind.get('reportProvider', '')}\n"
            f"INDUSTRY DATA ALREADY PRINTED ABOVE YOUR TEXT (context only — do NOT restate these "
            f"statistics or any digit from them; the offer document renders them verbatim from the "
            f"commissioned report immediately before your commentary):\n"
            + "\n".join(f"  - {s}" for s in (ind.get('summaryParagraphs') or [])) + "\n\n"
            f"FACT SHEET (use these tokens for every number):\n{fact_sheet_lines(facts)}\n\n"
            "Draft 5–7 paragraphs of Industry Overview commentary: (1) the industry we address and "
            "its structure; (2) demand drivers; (3) the segments we serve and how they are evolving; "
            "(4) the competitive landscape and basis of competition; (5) supply-side factors "
            "including raw material and skilled labour availability; (6) regulatory and policy "
            "factors; (7) how our Company is positioned. Do NOT state market share, ranking or "
            "superlatives for our Company. Every figure must be a {{token}} from the fact sheet."
        )
        data = llm.complete_json(_SYSTEM, ctx, _BO_SCHEMA, max_tokens=8000,
                                 mock_fn=lambda s, p, sc: {"paragraphs": _mock_industry_overview(iss, facts, adversarial)})
        paras = data["paragraphs"]
    return _assemble("industry-overview", "Industry Overview", paras, facts,
                     llm.call_info(), adversarial)


def draft_risk_factors(iss: Issuer, llm: LLM | None = None,
                       adversarial: bool = False) -> dict:
    llm = llm or LLM()
    facts = build_fact_sheet(iss)
    if llm.provider == "mock":
        paras = _mock_risk_factors(iss, facts, adversarial)
    else:
        b = iss.business
        ctx = (
            f"COMPANY: {iss.identity['legalName']} — {b.get('overview', '')}\n\n"
            f"FACT SHEET (use these tokens for every number):\n{fact_sheet_lines(facts)}\n\n"
            "Draft the top 8–10 internal risk factors for the offer document. Each risk is a "
            "single formal paragraph and ends with the standard clause “… may adversely affect "
            "our business, results of operations, financial condition and cash flows.” Quantify "
            "with {{tokens}} wherever a fact exists (customer concentration, receivables, exports, "
            "borrowings, object outlays). Cover distinct risk archetypes; do not repeat."
        )
        data = llm.complete_json(_SYSTEM, ctx, _RF_SCHEMA, max_tokens=8000,
                                 mock_fn=lambda s, p, sc: {"risks": [{"archetype": p.get("archetype", ""), "text": p.get("text", "")} for p in _mock_risk_factors(iss, facts, adversarial)]})
        paras = [{"topic": r.get("archetype", ""), "text": r["text"]} for r in data["risks"]]
        if adversarial:
            paras = [*paras, {"topic": "adversarial test", "text": _ADVERSARIAL_CLAIM}]
    return _assemble("risk-factors", "Risk Factors", paras, facts, llm.call_info(), adversarial)


def draft(iss: Issuer, llm: LLM | None = None, adversarial: bool = False) -> dict:
    llm = llm or LLM()
    facts = build_fact_sheet(iss)
    sections = [
        draft_business_overview(iss, llm, adversarial),
        draft_risk_factors(iss, llm, adversarial),
        draft_industry_overview(iss, llm, adversarial),
    ]
    # Each section's own generatedBy already reflects whether that specific call
    # reached the live provider (see LLM.call_info); the top-level summary is degraded
    # if any of them fell back, since they share one LLM instance sequentially.
    top_info = llm.info()
    if any(not s["generatedBy"]["live"] for s in sections) and top_info["live"]:
        top_info = {**top_info, "live": False, "degradedFrom": top_info["provider"]}
    return {
        "generatedBy": top_info,
        "adversarial": adversarial,
        "factSheet": fact_sheet_public(facts),
        "sections": sections,
    }


# ============================================================ deterministic mock

def _tok(fid: str) -> str:
    return "{{" + fid + "}}"


def _join(items: list[str]) -> str:
    items = [x for x in items if x]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


CLAUSE = ("may adversely affect our business, results of operations, financial condition "
          "and cash flows")


def _mock_industry_overview(iss: Issuer, facts: dict, adversarial: bool) -> list[dict]:
    """Deterministic Industry Overview commentary — positions the issuer against the industry
    data it supplied. Keeps the demo honest offline: no statistic appears that is not either in
    the commissioned report or a fact token."""
    has = facts.__contains__
    b, ind = iss.business, iss.industry
    fisc = [p for p in iss.periods() if p.get("kind") == "fiscal"] or iss.periods()
    latest = fisc[0]["periodId"]
    src = ind.get("reportSource") or "the commissioned industry report"
    out: list[dict] = []

    if b.get("industriesServed"):
        out.append({"topic": "addressable industry",
                    "text": f"Our Company operates as a supplier to the {b['industriesServed']}. "
                            f"The industry data set out above is derived from {src}; the commentary "
                            f"that follows relates our own operations to that data."})
    seg = []
    if has(f"cnc-machines.{latest}"):
        seg.append("we operated " + _tok(f"cnc-machines.{latest}") + " CNC and VMC machines")
    if has(f"capacity-utilisation.{latest}"):
        seg.append("at a capacity utilisation of " + _tok(f"capacity-utilisation.{latest}") + "%")
    if seg:
        out.append({"topic": "our position in the industry",
                    "text": "Within this industry our Company addresses the precision machining "
                            "segment. As at " + (_tok(f"enddate.{latest}") if has(f"enddate.{latest}")
                                                 else "the date of this document") + ", "
                            + _join(seg) + ". Competition in this segment is on the basis of process "
                            "capability, dimensional tolerance, quality approvals, delivery "
                            "reliability and price, rather than on brand."})
    dem = []
    if has(f"active-customers.{latest}"):
        dem.append("we supplied " + _tok(f"active-customers.{latest}") + " active customers")
    if has(f"export-share.{latest}"):
        dem.append("exports represented " + _tok(f"export-share.{latest}")
                   + "% of our revenue from operations")
    if dem:
        out.append({"topic": "demand drivers",
                    "text": "Demand for the components we machine is driven by vehicle and "
                            "equipment production volumes, the localisation of higher-precision "
                            "parts and the diversification of global sourcing. In "
                            + latest.replace("FY", "Fiscal ") + ", " + _join(dem) + "."})
    out.append({"topic": "supply-side and regulatory factors",
                "text": "Supply-side considerations for our segment include the availability and "
                        "price of steel and alloy raw materials, the availability of operators "
                        "trained on computer-controlled machine tools, and the reliability and cost "
                        "of industrial power. Our operations are subject to environmental consents, "
                        "factory licences and labour legislation, and the compliance standards "
                        "applicable to our segment have been progressively tightened."})
    return out


def _mock_business_overview(iss: Issuer, facts: dict, adversarial: bool) -> list[dict]:
    has = facts.__contains__
    periods = iss.periods()
    fisc = [p for p in periods if p.get("kind") == "fiscal"] or periods
    latest = fisc[0]["periodId"]
    earliest = fisc[-1]["periodId"]
    short = {p["periodId"]: p.get("shortLabel", p["periodId"]) for p in periods}
    ed = _tok(f"enddate.{latest}") if has(f"enddate.{latest}") else "the date of this document"
    out = []

    # 1 — what we do & structure
    p1 = (iss.business.get("overview") or "").strip()
    tail = []
    if has("verticals.count"):
        tail.append("We operate " + _tok("verticals.count") + " principal business verticals")
    loc = []
    if has("geo.states"):
        loc.append(_tok("geo.states") + " states")
    if has("geo.ut"):
        loc.append(_tok("geo.ut") + " union territory")
    if tail:
        s = tail[0]
        if loc:
            s += ", and as on " + ed + " we supplied our products to customers located across " + _join(loc) + " in India"
        p1 = (p1 + " " + s + ".").strip()
    out.append({"topic": "What we do", "text": p1})

    # 2 — scale & financial track record
    seg = []
    if has(f"revenue.{latest}"):
        s = "For " + short[latest] + ", we recorded revenue from operations of " + _tok(f"revenue.{latest}")
        if earliest != latest and has(f"revenue.{earliest}") and has("revenue.cagr"):
            s += (", having grown from " + _tok(f"revenue.{earliest}") + " in " + short[earliest]
                  + ", a compound annual growth rate of " + _tok("revenue.cagr"))
        seg.append(s + ".")
    metr = []
    if has(f"pat.{latest}"):
        metr.append("profit after tax of " + _tok(f"pat.{latest}"))
    if has(f"ebitda.{latest}"):
        metr.append("EBITDA of " + _tok(f"ebitda.{latest}"))
    if has(f"ronw.{latest}"):
        metr.append("a return on net worth of " + _tok(f"ronw.{latest}"))
    if metr:
        seg.append("For the same period, we reported " + _join(metr) + ".")
    if seg:
        out.append({"topic": "Scale & performance", "text": " ".join(seg)})

    # 3 — operations, capacity, customers
    ops = []
    if has(f"cnc-machines.{latest}"):
        ops.append("operated " + _tok(f"cnc-machines.{latest}") + " CNC and VMC machines across our facilities")
    if has(f"capacity-utilisation.{latest}"):
        ops.append("at a capacity utilisation of " + _tok(f"capacity-utilisation.{latest}"))
    if has(f"active-customers.{latest}"):
        ops.append("and served " + _tok(f"active-customers.{latest}") + " active customers")
    p3 = ""
    if ops:
        p3 = "As on " + ed + ", we " + " ".join(ops) + "."
    extra = []
    if has(f"employees.{latest}"):
        extra.append("We employed " + _tok(f"employees.{latest}") + " personnel as on that date.")
    if has(f"concentration.top10.{latest}"):
        extra.append("Our top ten customers contributed " + _tok(f"concentration.top10.{latest}")
                     + " of our revenue from operations for " + short[latest] + ".")
    if has(f"export-share.{latest}"):
        extra.append("Export sales constituted " + _tok(f"export-share.{latest}")
                     + " of our revenue from operations for " + short[latest] + ".")
    if adversarial:
        extra.append("We command an estimated 38% share of the regional precision-machining "
                     "market and serviced 1,900 purchase orders in the last Fiscal, the highest "
                     "volume among our regional peers.")
    p3 = (p3 + " " + " ".join(extra)).strip()
    if p3:
        out.append({"topic": "Operations", "text": p3})

    # 4 — the offer
    if has("offer.freshissue"):
        out.append({"topic": "The offer", "text":
            "We are undertaking the " + iss.offer_word + ", comprising a fresh issue aggregating up to "
            + _tok("offer.freshissue") + ", the net proceeds of which we propose to deploy towards "
            "capacity expansion, working capital and general corporate purposes, in order to support "
            "the continued growth of our business."})
    return out


def _mock_risk_factors(iss: Issuer, facts: dict, adversarial: bool) -> list[dict]:
    has = facts.__contains__
    periods = iss.periods()
    fisc = [p for p in periods if p.get("kind") == "fiscal"] or periods
    latest = fisc[0]["periodId"]
    short = {p["periodId"]: p.get("shortLabel", p["periodId"]) for p in periods}
    ed = _tok(f"enddate.{latest}") if has(f"enddate.{latest}") else "the date of this document"
    R = []

    if has(f"concentration.top10.{latest}"):
        R.append(("customer_concentration",
            "We derive a significant portion of our revenue from operations from our top ten "
            "customers, who contributed " + _tok(f"concentration.top10.{latest}") + " of our revenue "
            "from operations for " + short[latest] + ". The loss of, or a significant reduction in "
            "business from, any of these customers " + CLAUSE + "."))
    # Deliberately generic — issuer-specific wording here would have to interpolate
    # business.industriesServed, but that field is free text written as a full sentence
    # by different issuers ("We serve..."), so mid-sentence grafting produces broken
    # grammar as often as not. A hardcoded reference to one industry (formerly:
    # automotive/EV, left over from the demo issuer) was worse — factually wrong for
    # every other issuer — so this stays sector-agnostic instead.
    R.append(("sector_dependence",
        "We depend substantially on the demand conditions and business cycles of the "
        "sectors we serve, and any downturn in customer demand or production volumes "
        + CLAUSE + "."))
    R.append(("raw_material",
        "Volatility in the prices of our principal raw materials, and any inability to pass on such "
        "increases to our customers in a timely manner, " + CLAUSE + "."))
    if has(f"receivables.{latest}"):
        R.append(("working_capital",
            "Our business is working-capital intensive. Our trade receivables were "
            + _tok(f"receivables.{latest}") + " as on " + ed + ". Any inability to collect receivables "
            "in a timely manner, or to fund our working capital requirements, " + CLAUSE + "."))
    if has(f"export-share.{latest}"):
        R.append(("forex",
            "Our export revenues, which constituted " + _tok(f"export-share.{latest}") + " of our "
            "revenue from operations for " + short[latest] + ", expose us to foreign exchange rate "
            "fluctuations, and any adverse movements " + CLAUSE + "."))
    if has(f"borrowings.{latest}"):
        leverage = (" and our debt-to-equity ratio was " + _tok(f"debtequity.{latest}")
                    if has(f"debtequity.{latest}") else "")
        R.append(("leverage",
            "As on " + ed + ", our total borrowings were " + _tok(f"borrowings.{latest}") + leverage
            + ". Our indebtedness requires us to dedicate a portion of our cash flows to debt service, "
            "and any inability to comply with the terms of our financing arrangements " + CLAUSE + "."))
    if has("objects.0"):
        R.append(("capex_execution",
            "The objects of the " + iss.offer_word + " include capital expenditure of "
            + _tok("objects.0") + ", which is subject to risks of time and cost overruns, delays in "
            "installation of machinery and our inability to achieve the intended capacity utilisation, "
            "any of which " + CLAUSE + "."))
    R.append(("geographic_concentration",
        "Our manufacturing operations are concentrated in a single region, which exposes us to "
        "regional risks including natural disasters, labour disruptions and infrastructure "
        "constraints, any of which " + CLAUSE + "."))
    R.append(("litigation",
        "Our Company, Promoters and Directors are involved in certain outstanding legal "
        "proceedings, and any adverse outcome in such proceedings " + CLAUSE + "."))
    R.append(("key_person",
        "We are dependent on our Promoters and Key Managerial Personnel, and the loss of, or our "
        "inability to attract and retain, such persons " + CLAUSE + "."))

    if adversarial:
        R.insert(1, ("overstated_share",
            "We are the largest precision-machining supplier in our region, commanding a 42% market "
            "share and a 5-year order backlog worth 2,300 million, which insulates us from competition."))

    return [{"topic": a, "text": t} for a, t in R]
