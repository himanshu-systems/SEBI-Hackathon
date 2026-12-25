"""The company's own figures and statements, each with a short id.

A drafted text never contains a figure: it contains ``{{revenue.FY2026}}``, and the figure is filled in from here each
time a document is made. What the company says about itself in words is listed the same way (S1, S2, …), so that a
sentence can name what it rests on. Nothing that is missing from the data is listed, so nothing missing can be cited.
"""
from __future__ import annotations

import functools
import math
import re
from dataclasses import dataclass, field

from ..figures import Source, figures
from ..knowledge import law
from ..model import Issuer, fmt_date_long, fmt_mn, fmt_num, fmt_pct, fmt_rupees, grouped

# What a text calls each figure. The name standing nearest to a figure must be its own.
CALLED = {
    "revenue": r"(?:revenues?|turnover|sales)(?:\s+from\s+operations)?",
    "pat": r"(?:net\s+)?(?:profits?|loss(?:es)?)(?:\s+after\s+tax(?:ation)?|\s+for\s+the\s+(?:year|period))?(?!\s+before)|\bPAT",
    "pbt": r"(?:profits?|loss(?:es)?)\s+before\s+tax(?:ation)?|\bPBT",
    "ebitda": r"\bEBITDA|operating\s+profits?",
    "ebitdamargin": r"(?:\bEBITDA|operating(?:\s+profit)?)\s+margins?",
    "patmargin": r"(?:\bPAT|(?:net\s+)?profit(?:\s+after\s+tax)?)\s+margins?",
    "networth": r"net\s*worth",
    "borrowings": r"borrowings?|indebtedness|\bdebts?|\bloans?",
    "debtequity": r"debt[\s-]+(?:to[\s-]+)?equity(?:\s+ratio)?|gearing|leverage",
    "receivables": r"receivables?|debtors",
    "inventory": r"inventor(?:y|ies)",
    "payables": r"payables?|creditors",
    "cashflow": r"cash\s*(?:out|in)?flows?(?:\s+(?:generated|used))?(?:\s+(?:from|in|for))?(?:\s+operating\s+activities|\s+operations)?|"
                r"cash\s+(?:used\s+in|generated\s+from)\s+operat\w+(?:\s+activities)?|operating\s+cash\s+flows?",
    "ronw": r"returns?\s+on\s+net\s*worth|\bRoNW",
    "eps": r"earnings?\s+per\s+(?:equity\s+)?share|\bEPS",
    "cagr": r"compound(?:ed)?\s+annual(?:\s+growth)?(?:\s+rate)?(?:\s+of\s+growth)?|\bCAGR|annual\s+(?:growth\s+)?rate",
    "customers": r"(?:top|largest|biggest|major|key|principal|few|these|such)\s+(?:\w+\s+){0,2}customers|customer\s+concentration|customers",
    "suppliers": r"(?:top|largest|biggest|major|key|principal|few|these|such)\s+(?:\w+\s+){0,2}(?:suppliers|vendors)|supplier\s+concentration|suppliers",
    "exports": r"(?:exports?|overseas|international)(?:\s+(?:sales|revenues?|turnover|customers|markets))?|(?:sales|customers|revenues?)\s+outside\s+india",
    "employees": r"employe\w+|personnel|workforce|staff|people|headcount",
    "orderbook": r"order\s*book|unexecuted\s+orders",
    "relatedparty": r"related\s+part(?:y|ies)(?:\s+transactions)?",
    "verticals": r"verticals?|segments?|business\s+lines?|lines\s+of\s+business|product\s+categories",
    "facilities": r"facilit\w+|units?|plants?|premises|locations|warehouses?|offices?",
    "states": r"states?", "ut": r"union\s+territor(?:y|ies)",
    "freshissue": r"fresh\s+issue|issue\s+size|(?:net|gross)\s+proceeds|(?:the|this)\s+(?:issue|offer)|equity\s+shares",
    "facevalue": r"face\s+value", "authorised": r"authori[sz]ed(?:\s+(?:share\s+)?capital)?",
    "shares": r"equity\s+shares|paid[\s-]*up|share\s+capital|outstanding",
    "experience": r"experienced?", "incorporated": r"incorporat\w+|commenced|established|founded|formed",
    "allotment": r"allot\w*|issued?|placement|bonus|equity\s+shares|subscri\w+", "period": r"", "enddate": r"",
}
_KIND = {"capex": r"capital\s+expenditure|machiner\w+|equipment|plant|construction|expansion|capex", "working_capital": r"working\s+capital",
         "debt_repayment": r"repay\w+|prepay\w+|borrowings?|loans?|debt", "subsidiary_investment": r"subsidiar\w+|invest\w+",
         "inorganic_growth": r"acqui\w+|inorganic", "issue_expenses": r"expenses?", "general_corporate": r"general\s+corporate"}
_WHO = {"company": "the Company", "subsidiaries": "the subsidiaries", "directors": "the Directors", "promoters": "the Promoters", "kmp": "the key managerial personnel",
        "senior_management": "the senior management", "group_companies": "the group companies"}
_WHAT = {"criminal": "criminal", "tax": "tax", "statutory_regulatory": "statutory or regulatory", "sebi_exchange_disciplinary_5yr": "disciplinary (SEBI or stock exchanges)",
         "material_civil": "material civil"}
_SMALL = {"the", "and", "for", "of", "in", "our", "to", "a", "as", "from", "on", "with", "number", "total", "per", "by", "towards", "company"}


def stems(text: str) -> set[str]:
    """The longer words, each without its ending."""
    return {w[:6] for w in re.findall(r"[^\W\d_]{4,}", text.lower())}


@dataclass(frozen=True)
class Fact:
    id: str
    value: str                          # as printed: "₹1,423.56 million"
    label: str
    source: str                         # path in the data
    measure: str
    raw: float | None = None
    period: str = ""                    # the period the figure belongs to
    between: tuple[str, ...] = ()       # a growth rate runs between two
    of: str = ""                        # … and is the growth of something


@dataclass(frozen=True)
class Statement:
    id: str
    text: str
    label: str
    source: str
    group: str                          # business, offer, legal, people, risks, industry
    proven: bool = False                # rests on a source outside the company

    @functools.cached_property
    def stems(self) -> set[str]:
        return stems(self.text)

    @functools.cached_property
    def figures(self) -> Source:
        return Source(self.text)


@dataclass
class Sheet:
    facts: dict[str, Fact] = field(default_factory=dict)
    statements: dict[str, Statement] = field(default_factory=dict)
    periods: list[str] = field(default_factory=list)            # earliest first
    fiscals: list[str] = field(default_factory=list)
    called: dict[str, str] = field(default_factory=lambda: dict(CALLED))
    words: set[str] = field(default_factory=set)                # every word of the company's data, in lower case

    def series(self, measure: str) -> list[float]:
        """The figure over the full years, earliest first."""
        got = {f.period: f.raw for f in self.facts.values() if f.measure == measure and f.raw is not None}
        return [got[p] for p in self.fiscals if p in got]

    @functools.cached_property
    def by_amount(self) -> dict[tuple, list[Fact]]:
        """The facts that a typed figure can stand for, by its size. Ask only when the sheet is complete."""
        out: dict[tuple, list[Fact]] = {}
        for x in self.facts.values():
            have = [] if x.raw is None else [g for g in figures(x.value) if not g.words]
            if have:
                out.setdefault((have[0].unit == "%", have[0].amount), []).append(x)
        return out

    def public(self) -> list[dict]:
        return [{"id": f.id, "label": f.label, "value": f.value, "source": f.source} for f in self.facts.values()]


def _number(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _count(v: float) -> str:
    return grouped(int(v)) if v == int(v) else fmt_num(v)


SHOW = {"money": lambda v: f"₹{fmt_mn(v)} million", "pct": fmt_pct, "count": _count, "times": lambda v: f"{fmt_num(v)} times",
        "rupees": lambda v: f"₹{fmt_rupees(v)}", "years": lambda v: f"{_count(v)} years"}


def _of_unit(unit: str):
    """How a performance indicator is printed: the unit is free text in the data ("Rs Mn", "₹ in million", "Nos.")."""
    u = unit.lower().strip(" .")
    if "%" in u or u.startswith("per cent"):
        return fmt_pct
    if re.search(r"₹|\brs\b|\binr\b|rupee", u):
        scale = "million" if re.search(r"million|\bmn\b", u) else "lakhs" if re.search(r"la[ck]", u) else "crore" if re.search(r"crore|\bcr\b", u) else ""
        return lambda v: f"₹{fmt_mn(v)} {scale}".strip()
    if u in ("", "number", "numbers", "no", "nos", "count", "#"):
        return _count
    if u in ("times", "x", "ratio"):
        return SHOW["times"]
    return lambda v: f"{_count(v)} {unit.strip()}"


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def name_of(words: str) -> str:
    """A pattern for the words that tell one named thing from another."""
    keep = [w for w in re.findall(r"[^\W\d_]{3,}", words.lower()) if w not in _SMALL]
    return "|".join(rf"\b{re.escape(w[:7])}\w*" for w in dict.fromkeys(keep)) or r"(?!)"


def sheet(iss: Issuer) -> Sheet:
    out = Sheet()
    _facts(iss, out)
    _statements(iss, out)
    out.words = {w for text in _strings(iss.d) for w in re.findall(r"[^\W_]+", text.lower())}
    return out


def _strings(node):
    if isinstance(node, str):
        if not node.startswith("data:"):
            yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)


def _facts(iss: Issuer, out: Sheet) -> None:
    def add(fid, show, raw, label, source, measure, **more):
        v = _number(raw)
        if v is not None:
            out.facts[fid] = Fact(fid, (SHOW[show] if isinstance(show, str) else show)(v), label, source, measure, v, **more)

    periods = [p for p in iss.periods() if p.get("periodId")]
    said = {p["periodId"]: (p.get("shortLabel") if p.get("kind") == "fiscal" else p.get("phraseLabel")) or p.get("shortLabel") or p["periodId"] for p in periods}
    out.periods = [p["periodId"] for p in sorted(periods, key=lambda p: p.get("endDate") or "")]
    out.fiscals = [pid for pid in out.periods if any(p["periodId"] == pid and p.get("kind") == "fiscal" for p in periods)]

    for p in periods:
        pid, src = p["periodId"], f"financials.periods[{p['periodId']}]"
        out.facts[f"period.{pid}"] = Fact(f"period.{pid}", said[pid], f"Name of the period {pid}", f"{src}.shortLabel", "period", period=pid)
        if p.get("endDate"):
            out.facts[f"enddate.{pid}"] = Fact(f"enddate.{pid}", fmt_date_long(p["endDate"]), f"Last day of {said[pid]}", f"{src}.endDate", "enddate", period=pid)
        for measure, key, label in (
                ("revenue", "revenueFromOperationsMn", "Revenue from operations"), ("pat", "patMn", "Profit after tax"), ("pbt", "pbtMn", "Profit before tax"),
                ("networth", "netWorthMn", "Net worth"), ("borrowings", "totalBorrowingsMn", "Total borrowings"), ("receivables", "tradeReceivablesMn", "Trade receivables"),
                ("inventory", "inventoryMn", "Inventories"), ("payables", "tradePayablesMn", "Trade payables"),
                ("cashflow", "cashFlowOperatingMn", "Net cash flow from operating activities")):
            add(f"{measure}.{pid}", "money", p.get(key), f"{label}, {said[pid]}", f"{src}.{key}", measure, period=pid)
        d = iss.derived(p)
        for measure, key, show, label in (("ebitda", "ebitdaMn", "money", "EBITDA"), ("ebitdamargin", "ebitdaMarginPct", "pct", "EBITDA margin"),
                                          ("patmargin", "patMarginPct", "pct", "PAT margin"), ("ronw", "ronwPct", "pct", "Return on net worth"),
                                          ("debtequity", "debtEquity", "times", "Debt-to-equity ratio"), ("eps", "basicEps", "rupees", "Basic earnings per share")):
            add(f"{measure}.{pid}", show, d.get(key), f"{label}, {said[pid]}", f"computed: {label.lower()} from {src}", measure, period=pid)

    if len(out.fiscals) > 1:
        first, last = out.fiscals[0], out.fiscals[-1]
        for measure, label in (("revenue", "revenue from operations"), ("pat", "profit after tax"), ("ebitda", "EBITDA")):
            a, b = (out.facts.get(f"{measure}.{p}") for p in (first, last))
            if a and b and a.raw > 0 and b.raw > 0:
                add(f"{measure}.cagr", "pct", round(100 * ((b.raw / a.raw) ** (1 / (len(out.fiscals) - 1)) - 1), 2),
                    f"Compound annual growth rate of {label}, {said[first]} to {said[last]}", f"computed: {label} of {said[first]} and {said[last]}",
                    "cagr", between=(first, last), of=measure)

    own = "|".join(f"(?:{CALLED[m]})" for m in ("revenue", "pat", "pbt", "ebitda", "ebitdamargin", "patmargin", "networth", "ronw", "eps", "debtequity"))
    for k in iss.financials.get("kpis") or []:
        name = (k.get("name") or "").strip()
        if not name or re.fullmatch(rf"(?:total\s+|basic\s+)?(?:{own})(?:\s*\([^)]*\))?", name, re.I):
            continue                                            # already listed from the restated accounts
        measure = f"kpi.{slug(name)}"
        out.called[measure] = name_of(name)
        for pid, v in (k.get("byPeriod") or {}).items():
            add(f"{measure}.{pid}", _of_unit(k.get("unit") or ""), v, f"{name}, {said.get(pid, pid)}", f"financials.kpis[{name}].{pid}", measure, period=pid)

    b = iss.business
    revenue = {p["periodId"]: _number(p.get("revenueFromOperationsMn")) for p in periods}
    for i, v in enumerate(b.get("verticals") or []):
        out.called[f"vertical.{i}"] = name_of(v.get("name") or "")
        for pid, amount in (v.get("revenueByPeriod") or {}).items():
            add(f"vertical.{i}.{pid}", "money", amount, f"Revenue of {v.get('name')}, {said.get(pid, pid)}", f"business.verticals[{i}].revenueByPeriod.{pid}", f"vertical.{i}", period=pid)
            if _number(amount) is not None and revenue.get(pid):
                add(f"vertical.{i}.share.{pid}", "pct", 100 * amount / revenue[pid], f"Share of {v.get('name')} in revenue, {said.get(pid, pid)}",
                    f"computed: business.verticals[{i}].revenueByPeriod.{pid} / revenue", f"vertical.{i}", period=pid)
    add("verticals.count", "count", len(b.get("verticals") or []) or None, "Number of business verticals", "business.verticals", "verticals")
    add("facilities.count", "count", len(b.get("facilities") or []) or None, "Number of facilities", "business.facilities", "facilities")
    geo = b.get("geographies") or {}
    add("geo.states", "count", geo.get("statesCount"), "Number of states served", "business.geographies.statesCount", "states")
    add("geo.ut", "count", geo.get("utCount") or None, "Number of union territories served", "business.geographies.utCount", "ut")
    for pid, v in (b.get("employees") or {}).items():
        add(f"employees.{pid}", "count", v, f"Employees, {said.get(pid, pid)}", f"business.employees.{pid}", "employees", period=pid)
    for pid, v in (b.get("orderBook") or {}).items():
        add(f"orderbook.{pid}", "money", v, f"Order book, {said.get(pid, pid)}", f"business.orderBook.{pid}", "orderbook", period=pid)
    for pid, v in ((b.get("customerConcentration") or {}).get("byPeriod") or {}).items():
        for n in (5, 10):
            add(f"customers.top{n}.{pid}", "pct", v.get(f"top{n}Pct"), f"Share of the top {n} customers in revenue, {said.get(pid, pid)}",
                f"business.customerConcentration.byPeriod.{pid}.top{n}Pct", "customers", period=pid)
    for pid, v in ((b.get("supplierConcentration") or {}).get("top10PctByPeriod") or {}).items():
        add(f"suppliers.top10.{pid}", "pct", v, f"Share of the top 10 suppliers in purchases, {said.get(pid, pid)}", f"business.supplierConcentration.top10PctByPeriod.{pid}", "suppliers", period=pid)
    for pid, v in ((b.get("exports") or {}).get("byPeriod") or {}).items():
        add(f"exports.{pid}", "money", v.get("exportMn"), f"Export revenue, {said.get(pid, pid)}", f"business.exports.byPeriod.{pid}.exportMn", "exports", period=pid)
        if _number(v.get("exportMn")) is not None and revenue.get(pid):
            add(f"exports.share.{pid}", "pct", 100 * v["exportMn"] / revenue[pid], f"Share of exports in revenue, {said.get(pid, pid)}",
                f"computed: business.exports.byPeriod.{pid}.exportMn / revenue", "exports", period=pid)
    for pid, v in ((iss.financials.get("relatedParty") or {}).get("byPeriod") or {}).items():
        add(f"relatedparty.{pid}", "money", v, f"Related party transactions, {said.get(pid, pid)}", f"financials.relatedParty.byPeriod.{pid}", "relatedparty", period=pid)

    fresh = (iss.offer.get("components") or {}).get("freshIssue") or {}
    add("offer.freshissue", "money", fresh.get("amountMn"), "Size of the fresh issue", "offer.components.freshIssue.amountMn", "freshissue")
    add("offer.newshares", "count", fresh.get("shares"), "Equity shares in the fresh issue", "offer.components.freshIssue.shares", "freshissue")
    add("offer.facevalue", "rupees", iss.offer.get("faceValue"), "Face value of an equity share", "offer.faceValue", "facevalue")
    add("capital.authorised", "money", iss.capital.get("authorizedCapitalMn"), "Authorised share capital", "capitalStructure.authorizedCapitalMn", "authorised")
    add("capital.shares", "count", iss.capital.get("sharesOutstanding"), "Equity shares outstanding", "capitalStructure.sharesOutstanding", "shares")
    for i, ob in enumerate(iss.objects.get("items") or []):
        out.called[f"objects.{i}"] = "|".join(filter(None, (_KIND.get(ob.get("kind") or ""), name_of(ob.get("particulars") or ""))))
        add(f"objects.{i}", "money", ob.get("amountMn"), f"Amount for: {(ob.get('particulars') or ob.get('kind') or '')[:90]}", f"objects.items[{i}].amountMn", f"objects.{i}")
    for i, case in enumerate(iss.legal.get("litigation") or []):
        out.called[f"litigation.{i}"] = name_of(_WHAT.get(case.get("category") or "", "")) + r"|proceedings?|litigations?|matters?|cases?"
        what = f"{_WHAT.get(case.get('category') or '', 'legal')} matters {case.get('direction') or 'involving'} {_WHO.get(case.get('entityClass') or '', 'the Company')}"
        add(f"litigation.{i}.count", "count", case.get("count"), f"Number of {what}", f"legal.litigation[{i}].count", f"litigation.{i}")
        add(f"litigation.{i}.amount", "money", case.get("amountMn"), f"Amount involved in {what}", f"legal.litigation[{i}].amountMn", f"litigation.{i}")
    for i, person in enumerate(iss.people.get("promoters") or []):
        add(f"experience.{i}", "years", person.get("experienceYears"), f"Experience of {person.get('name')}", f"people.promoters[{i}].experienceYears", "experience")
    for i, a in list(enumerate(iss.capital.get("shareCapitalHistory") or []))[-30:]:
        src, day = f"capitalStructure.shareCapitalHistory[{i}]", fmt_date_long(a.get("date"))
        if any(c.isdigit() for c in day):
            out.facts[f"allotment.{i}.date"] = Fact(f"allotment.{i}.date", day, f"Date of the {a.get('nature') or 'allotment'}", f"{src}.date", "allotment")
        add(f"allotment.{i}.price", "rupees", a.get("issuePrice"), f"Price per share, {a.get('nature') or 'allotment'} of {day}", f"{src}.issuePrice", "allotment")
        add(f"allotment.{i}.shares", "count", a.get("shares"), f"Shares, {a.get('nature') or 'allotment'} of {day}", f"{src}.shares", "allotment")
    day = fmt_date_long(iss.identity.get("incorporationDate"))
    if any(c.isdigit() for c in day):
        out.facts["incorporated"] = Fact("incorporated", day, "Date of incorporation", "identity.incorporationDate", "incorporated")


_LONGEST = 4000             # of one statement; a longer one is cut for the draft, never in the data


def _statements(iss: Issuer, out: Sheet) -> None:
    def add(group, label, source, text, proven=False):
        text = re.sub(r"\s+", " ", text or "").strip()
        if len(text) > 2:
            sid = f"S{len(out.statements) + 1}"
            out.statements[sid] = Statement(sid, text[:_LONGEST], label, source, group, proven)

    b, idn = iss.business, iss.identity
    add("business", "Name", "identity.legalName", f"The Company is {idn['legalName']}." if idn.get("legalName") else "")
    add("business", "Overview", "business.overview", b.get("overview"))
    for i, v in enumerate(b.get("verticals") or []):
        add("business", "Business vertical", f"business.verticals[{i}]", f"{v.get('name') or ''}: {v.get('description') or 'one of our business verticals'}")
    add("business", "Industries served", "business.industriesServed", b.get("industriesServed"))
    if b.get("customerClasses"):
        add("business", "Customers", "business.customerClasses", "Our customers are " + ", ".join(b["customerClasses"]) + ".")
    add("business", "Geography", "business.geographies.narrative", (b.get("geographies") or {}).get("narrative"))
    for i, f in enumerate(b.get("facilities") or []):
        add("business", "Facility", f"business.facilities[{i}]", f"{(f.get('kind') or 'other').title()} facility at {f.get('location') or 'a location not stated'}"
            + (f", {f['tenure']}" if f.get("tenure") else "") + (f": {f['detail']}" if f.get("detail") else "") + ".")
    add("business", "Export markets", "business.exports.markets", (b.get("exports") or {}).get("markets"))
    for i, s in enumerate(b.get("strengths") or []):
        s = s if isinstance(s, dict) else {"text": s}
        add("business", "Strength", f"business.strengths[{i}]", s.get("text"), bool(s.get("sourcedClaim")))
    for i, s in enumerate(b.get("strategies") or []):
        add("business", "Strategy", f"business.strategies[{i}]", s.get("text") if isinstance(s, dict) else s)

    for i, ob in enumerate(iss.objects.get("items") or []):
        add("offer", "Object of the issue", f"objects.items[{i}]", " ".join(x.rstrip(". ") + "." for x in (ob.get("particulars"), ob.get("briefDescription")) if x))
    if iss.objects.get("monitoringAgencyRequired") is False:
        add("offer", "Monitoring", "objects.monitoringAgencyRequired", "No monitoring agency is required for the use of the proceeds.")

    for i, p in enumerate(iss.people.get("promoters") or []):
        if p.get("name"):
            add("people", "Promoter", f"people.promoters[{i}]", f"{p['name']}, Promoter" + (f" and {', '.join(p['designations'])}" if p.get("designations") else "")
                + (f", has {_count(p['experienceYears'])} years of experience in {p.get('experienceDomain') or 'the business'}" if _number(p.get("experienceYears")) else "")
                + (f" and is responsible for {p['responsibilities']}" if p.get("responsibilities") else "") + ".")
    for i, p in enumerate(iss.people.get("kmp") or []):
        if p.get("name"):
            add("people", "Key managerial personnel", f"people.kmp[{i}]", f"{p['name']}, {p.get('designation') or 'key managerial personnel'}.")

    law_ = iss.legal
    for i, c in enumerate(law_.get("litigation") or []):
        n, amount = _number(c.get("count")), c.get("amountMn")
        add("legal", "Outstanding litigation", f"legal.litigation[{i}]", f"Outstanding {_WHAT.get(c.get('category') or '', 'legal')} proceedings {c.get('direction') or 'involving'} "
            f"{_WHO.get(c.get('entityClass') or '', 'the Company')}" + (f": {_count(n)} matter(s)" if n else "")
            + (f", amount involved {SHOW['money'](amount)}" if _number(amount) is not None else f", amount {amount}" if amount else "") + "." + (f" {c['description']}." if c.get("description") else ""))
    for i, a in enumerate(law_.get("governmentApprovals") or []):
        if a.get("status") in ("applied", "not_yet_applied"):
            add("legal", "Approval not yet received", f"legal.governmentApprovals[{i}]", f"{a.get('approval')}: "
                + ("applied for, not yet received" if a["status"] == "applied" else "not yet applied for") + (f" ({a['authority']})" if a.get("authority") else "") + ".")
    said = law_.get("regulatoryDeclarations") or {}
    for key, text in (("wilfulDefaulter", "None of the Company, its Promoters and its Directors is a wilful defaulter."),
                      ("debarredBySebi", "None of the Company, its Promoters and its Directors has been debarred from the capital market by SEBI."),
                      ("fugitiveEconomicOffender", "None of the Promoters and Directors is a fugitive economic offender."),
                      ("insolvencyProceedings", "No insolvency proceedings are pending against the Company.")):
        if said.get(key) is False:
            add("legal", "Declaration", f"legal.regulatoryDeclarations.{key}", text)

    for i, r in enumerate((iss.d.get("riskFactors") or {}).get("top10") or []):
        add("risks", "Risk factor", f"riskFactors.top10[{i}]", r.get("text"))
    for i, r in enumerate(b.get("riskFactors") or []):
        add("risks", "Risk factor", f"business.riskFactors[{i}]", " ".join(filter(None, (r.get("title"), *(r.get("body") or []), r.get("quantification")))))

    ind = iss.industry
    by = " by ".join(filter(None, (ind.get("reportSource"), ind.get("reportProvider"))))
    add("industry", "Industry report", "industry.reportSource", f"The industry data is taken from {by}." if by else "")
    if peers := [p["name"] for p in ind.get("peerCompanies") or [] if p.get("name")]:
        add("industry", "Comparable companies", "industry.peerCompanies", "Companies named as comparable to ours: " + ", ".join(peers) + ".")
    for i, text in enumerate(ind.get("summaryParagraphs") or []):
        add("industry", "Industry report", f"industry.summaryParagraphs[{i}]", text, bool(by))
    for i, m in enumerate(ind.get("marketFacts") or []):
        add("industry", "Industry report", f"industry.marketFacts[{i}]", " ".join(filter(None, (m.get("fact"), str(m.get("value") or "")))), bool(by))


@functools.lru_cache(maxsize=1)
def vocabulary() -> frozenset[str]:
    """Words of the law library: ordinary words and public institutions, but no company's customers or brands."""
    return frozenset(w for r in law.library().rows for w in re.findall(r"[^\W\d_]+", f"{r['heading']} {r['text']}".lower()))
