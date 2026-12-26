"""The draft against the documents.

A merchant banker checks every figure of an offer document against its source by hand. This does the
same: each value in the draft either matches a page, differs from one, or has no source; and each value
the documents hold that the draft does not is offered with its page. Where two documents disagree, both
are shown and a person decides.
"""
from __future__ import annotations

import copy
import re
from collections import defaultdict
from datetime import datetime, timezone

from ..knowledge.facts import say
from . import periods
from .facts import _EMPTY, Fact, _plain, alike, from_dict, same_name
from .reading import KINDS

_STATEMENTS = {"balanceSheet": "Restated balance sheet", "profitAndLoss": "Restated statement of profit and loss", "cashFlow": "Restated cash flow statement"}
_SCALARS = {"identity": ("legalName", "cin", "incorporationDate", "conversionToPublicDate", "rocOffice", "website", "email", "telephone", "registeredOffice", "complianceOfficer"),
            "capital": ("authorizedCapitalMn", "sharesOutstanding"), "legal": ("materialityPolicy",)}
_FIGURES = ("revenueFromOperationsMn", "otherIncomeMn", "totalIncomeMn", "ebitdaMn", "financeCostsMn", "depreciationAmortisationMn", "pbtMn", "patMn", "basicEps", "dilutedEps",
            "equityShareCapitalMn", "netWorthMn", "totalBorrowingsMn", "tradeReceivablesMn", "inventoryMn", "tradePayablesMn", "cashFlowOperatingMn", "cashFlowInvestingMn",
            "cashFlowFinancingMn", "navPerShare", "ronwPct", "weightedAvgShares", "sharesOutstandingEnd", "netTangibleAssetsMn", "operatingProfitMn", "netWorkingCapitalMn")
#: a list in the form: (kind, field) -> what an entry is called by, and what it is called on screen
_LISTS = {("capital", "holders"): (lambda v: v.get("name"), "Shareholder"),
          ("capital", "shareCapitalHistory"): (lambda v: f"{v.get('date')} {v.get('shares')}", "Allotment"),
          ("people", "directors"): (lambda v: v.get("din") or v.get("name"), "Director"),
          ("people", "kmp"): (lambda v: f"{_office(v)} {v.get('name')}", "Key person"),
          ("objects", "items"): (lambda v: f"{v.get('kind')}{same_name(v.get('particulars') or '')[:90]}", "Object of the issue"),
          ("legal", "litigation"): (lambda v: f"{v.get('entityClass')} {v.get('direction')} {v.get('category')}", "Cases"),
          ("legal", "litigationDetails"): (lambda v: v.get("caseNumber") or v.get("parties"), "Case"),
          ("legal", "governmentApprovals"): (lambda v: f"{v.get('category')} {v.get('registrationNumber') or same_name(v.get('approval') or '')}", "Approval")}
_SUITS = {"financials": ("financials", "doc.audited-financials"), "identity": ("identity", "doc.moa-aoa"), "capital": ("capital", "doc.shareholder-register"),
          "people": ("people", "doc.board-resolution"), "objects": ("objects", "doc.board-resolution"), "legal": ("legal",)}


def _office(v: dict) -> str:
    from .particulars import _office_of
    return _office_of(v.get("designation") or "")


# ------------------------------------------------------------------ all documents together

def together(readings: list[dict]) -> list[dict]:
    """One line for each question the documents answer: the best answer with its pages, and any other answer
    with its own. ``readings``: [{doc, name, category, created, facts, statements}]."""
    groups: dict[tuple, list[tuple[dict, Fact]]] = defaultdict(list)
    for r in readings:
        for d in r["facts"]:
            f = from_dict(d)
            groups[_group(f, groups)].append((r, f))
    out = []
    for (kind, field, period, of), found in groups.items():
        answers: list[list[tuple[dict, Fact]]] = []
        for r, f in found:
            same = next((a for a in answers if alike(a[0][1].value, f.value, a[0][1].shown, f.shown)), None)
            if same is None:
                answers.append(same := [])
            same.append((r, f))
        answers.sort(key=lambda a: (any(r.get("category") in _SUITS[kind] for r, _ in a), any(not f.unsure for _, f in a), any(f.how != "ai" for _, f in a), len({r["doc"] for r, _ in a}),
                                    max(f.weight for _, f in a), max(r.get("created") or 0 for r, _ in a)), reverse=True)
        best = _answer(answers[0])
        others = [_answer(a) for a in answers[1:]]
        inside = [{"value": x.get("value"), "shown": x["shown"], "places": [_place(r, x)]} for r, f in answers[0] for x in f.differs]
        f = answers[0][0][1]
        out.append({"id": "/".join((kind, field, period, same_name(of))), "kind": kind, "field": field, "period": period, "of": f.of, **best,
                    "others": others + inside, "ai": all(x.how == "ai" for _, x in answers[0]), "unsure": len({(r["doc"], x.page) for r, x in answers[0]}) == 1 and answers[0][0][1].unsure, "periodEnd": _plain(f.period_end), "months": f.months})
    out += _statements(readings)
    return out


def _group(f: Fact, groups: dict) -> tuple:
    """The question a fact answers. Objects are worded differently in every document, so they are paired by what they are for."""
    key = (f.kind, f.field, f.period, same_name(f.of))
    if key in groups or not isinstance(f.value, dict):
        return key
    near = [(k, g[0][1].value) for k, g in groups.items() if k[:3] == key[:3]]
    twin = _twin(f.field, f.value, [v for _, v in near])
    return near[twin][0] if twin is not None else key


#: the licences a company holds one of (GST: one in each State), so two numbers for one of them cannot both be right
_ONE_OF = [(k, re.compile(rx, re.I)) for k, rx in {
    "pan": r"permanent account|\bpan\b", "tan": r"deduction\b.*account|\btan\b", "gst": r"goods and services? tax|\bgst", "iec": r"import(?:er)?\W+export", "epf": r"provident fund",
    "esi": r"state insurance", "udyam": r"\budyam\b|\bmsme\b", "lei": r"legal entity identifier"}.items()]


def _sole(field: str, v: dict) -> str | None:
    """What there is only one of, so two readings of it with different numbers contradict each other."""
    if field == "directors":
        return same_name(re.sub(r"^(?:mr|mrs|ms|dr|shri|smt)\b\.?", "", v.get("name") or "", flags=re.I)) or None
    if field != "governmentApprovals":
        return None
    kind = next((k for k, rx in _ONE_OF if rx.search(v.get("approval") or "")), None)
    number = v.get("registrationNumber") or ""
    return kind and kind + (number[:2] if kind == "gst" else "")


def _twin(field: str, value: dict, others: list[dict]) -> int | None:
    """The entry of a list that is the same thing under another key: a director without a DIN, an object in other words."""
    if field == "items":
        same = [i for i, o in enumerate(others) if o.get("kind") == value.get("kind")]
        words = [len(_words(value) & _words(others[i])) / (min(len(_words(value)), len(_words(others[i]))) or 1) for i in same]
        if not same or max(words) < 0.3 and (value.get("kind") == "capex" or len(same) > 1):
            return None
        return same[max(range(len(same)), key=lambda j: words[j])]
    if field in ("directors", "holders", "kmp"):
        def bare(v: dict) -> str:
            return same_name(re.sub(r"\([^)]*\)", " ", v.get("name") or ""))      # "Other public shareholders (72 folios)"
        me = bare(value)
        return next((i for i, o in enumerate(others) if bare(o) == me and (field != "directors" or not (o.get("din") and value.get("din")))
                     and (field != "kmp" or _office(o) == _office(value))), None)
    if field == "governmentApprovals":
        mine, near = _words(value), []
        for i, o in enumerate(others):
            theirs = _words(o)
            both = len(mine & theirs)
            if both >= max(2, 0.75 * min(len(mine), len(theirs))) and not (o.get("registrationNumber") and value.get("registrationNumber")):
                near.append((bool(o.get("issuedOn")) and o.get("issuedOn") == value.get("issuedOn"), both, -i))
        return -max(near)[2] if near else None
    return None


def _words(v: dict) -> set[str]:
    return {re.sub(r"(?:ies|s|ing|ed)$", "", w) for w in re.findall(r"[a-z]{4,}", (v.get("particulars") or v.get("approval") or "").lower())} - {
        "capital", "expenditure", "toward", "company", "located", "fund", "requirement", "certain", "avail", "cost", "issue", "propos", "with", "from", "same"}


def _answer(same: list[tuple[dict, Fact]]) -> dict:
    """What these readings say together. A list entry collects the details each of them adds."""
    first = max(same, key=lambda x: (not x[1].unsure, x[1].how != "ai", x[1].weight))[1]
    value = first.value
    if isinstance(value, dict):
        for _, f in same:
            value = value | {k: v for k, v in f.value.items() if value.get(k) in _EMPTY and v not in _EMPTY}
    places = [_place(r, {"page": f.page, "quote": f.quote, "shown": f.shown}) for r, f in same]
    places += [_place(r, x) for r, f in same for x in f.also]
    return {"value": _plain(value), "shown": first.shown, "places": places[:12], "problem": first.problem}


def _place(r: dict, x: dict) -> dict:
    return {"doc": r["doc"], "name": r["name"], "page": x["page"], "quote": x["quote"], "shown": x["shown"]}


def _statements(readings: list[dict]) -> list[dict]:
    """The three restated statements, line by line, from the document that prints most of them."""
    out = []
    for name, title in _STATEMENTS.items():
        have = [(r, r["statements"][name]) for r in readings if name in (r.get("statements") or {})]
        if not have:
            continue
        r, s = max(have, key=lambda x: (sum(bool(t["ok"]) for t in x[1].get("ties", [])), len(x[1]["rows"])))
        bad = [t for t in s.get("ties", []) if not t["ok"]]
        out.append({"id": f"financials/statements/{name}", "kind": "financials", "field": f"statements.{name}", "period": "", "of": "", "value": {k: s[k] for k in ("title", "unit", "rows")},
                    "shown": f"{len(s['rows'])} lines, {', '.join(s['periods'])}", "others": [], "ai": False, "unsure": bool(s.get("unsure")), "periodEnd": None, "months": 0,
                    "problem": f"The scan is unclear in {len(s['unsure'])} places, such as {s['unsure'][0]}." if s.get("unsure") else f"{bad[0]['check']} does not hold for {bad[0]['period']}: {bad[0]['left']:,.2f} and {bad[0]['right']:,.2f}." if bad else "",
                    "places": [{"doc": r["doc"], "name": r["name"], "page": p, "quote": q, "shown": title} for p, q in zip(s["pages"], s["quotes"])]})
    return out


# ------------------------------------------------------------------ the draft

def _period(p: dict) -> str:
    """FY2025 for any period that ends on 31 March 2025 and lasts a year, whatever the draft calls it."""
    if p.get("endDate"):
        try:
            end = datetime.strptime(p["endDate"][:10], "%Y-%m-%d").date()
            return f"{'STUB' if p.get('kind') == 'stub' else 'FY'}{end.year}"
        except ValueError:
            pass
    return p.get("periodId") or ""


def said(issuer: dict) -> list[dict]:
    """Every value of the draft that a document could prove, in the same terms as the facts."""
    out: list[dict] = []

    def add(kind: str, field: str, value, path: str, period: str = "", of: str = "", at: int | None = None, label: str = "") -> None:
        if value not in _EMPTY:
            out.append({"kind": kind, "field": field, "period": period, "of": of, "value": value, "path": path, "at": at, "label": label or _label(field)})
    for p in (issuer.get("financials") or {}).get("periods") or []:
        when = _period(p)
        for f in _FIGURES:
            add("financials", f, p.get(f), f"financials.periods[{p.get('periodId') or when}].{f}", when)
    for f in ("basis", "gaap"):
        add("financials", f, (issuer.get("financials") or {}).get(f), f"financials.{f}")
    for name in _STATEMENTS:
        add("financials", f"statements.{name}", ((issuer.get("financials") or {}).get("statements") or {}).get(name), f"financials.statements.{name}", label=_STATEMENTS[name])
    for kind, fields in _SCALARS.items():
        for f in fields:
            v = (issuer.get(KINDS[kind]) or {}).get(f)
            add(kind, f, {k: x for k, x in v.items() if x not in _EMPTY} if isinstance(v, dict) else v, f"{KINDS[kind]}.{f}")
    for n in (issuer.get("identity") or {}).get("formerNames") or []:
        add("identity", "formerName", n.get("name"), "identity.formerNames", of=n.get("name") or "")
    add("capital", "faceValue", (issuer.get("offer") or {}).get("faceValue"), "offer.faceValue")
    for (kind, field), (key, label) in _LISTS.items():
        for i, v in enumerate((issuer.get(KINDS[kind]) or {}).get(field) or []):
            add(kind, field, v, f"{KINDS[kind]}.{field}[{i}]", of=key(v) or str(i), at=i, label=f"{label}: {_called(v)}")
    return out


def _called(v: dict) -> str:
    if "entityClass" in v and not v.get("caseNumber"):
        return f"{str(v.get('category')).replace('_', ' ')}, {v.get('direction')} the {v['entityClass'].replace('_', ' ')}"
    if v.get("date") and "shares" in v:
        return f"{v['date']}, {v.get('nature') or ''}".strip(" ,")
    return str(v.get("name") or v.get("particulars") or v.get("approval") or v.get("caseNumber") or v.get("parties") or "")[:120]


def _label(field: str) -> str:
    own = {"legalName": "Company name", "formerName": "Former name", "rocOffice": "Registrar of Companies", "incorporationDate": "Date of incorporation", "pbtMn": "Profit before tax",
           "conversionToPublicDate": "Date of conversion to a public company", "patMn": "Profit after tax", "ronwPct": "Return on net worth", "basicEps": "Basic earnings per share",
           "dilutedEps": "Diluted earnings per share", "navPerShare": "Net asset value per share", "gaap": "Accounting standards", "basis": "Standalone or consolidated",
           "sharesOutstanding": "Shares in issue", "materialityPolicy": "What counts as a material case", "ebitdaMn": "EBITDA", "cin": "CIN", "din": "DIN",
           "depreciationAmortisationMn": "Depreciation and amortisation", "cashFlowOperatingMn": "Cash flow from operating activities", "cashFlowInvestingMn": "Cash flow from investing activities",
           "cashFlowFinancingMn": "Cash flow from financing activities", "weightedAvgShares": "Weighted average number of shares", "sharesOutstandingEnd": "Shares in issue at the end of the period",
           "registrationNumber": "Number", "issuedOn": "Date of issue", "amountMn": "Amount", "issuePrice": "Issue price", "caseNumber": "Case number"}
    text = own.get(field) or say(field)
    return text[:1].upper() + text[1:]


# ------------------------------------------------------------------ side by side

def compare(issuer: dict, readings: list[dict]) -> dict:
    """{"rows": [...], "counts": {...}}. A row's ``status``: matches | differs | nosource (only in the draft) | missing (only in the documents)."""
    found = together(readings)
    draft = said(issuer)
    when = _periods_in_words(issuer, found)
    taken: dict[int, dict] = {}
    by_key = {(d["kind"], d["field"], d["period"], same_name(d["of"])): i for i, d in reversed(list(enumerate(draft)))}
    for g in found:
        i = by_key.get((g["kind"], g["field"], g["period"], same_name(g["of"])))
        if i is None and isinstance(g["value"], dict) and (g["kind"], g["field"]) in _LISTS:
            rest = [j for j, d in enumerate(draft) if (d["kind"], d["field"]) == (g["kind"], g["field"]) and j not in taken]
            twin = _twin(g["field"], g["value"], [draft[j]["value"] for j in rest])
            i = rest[twin] if twin is not None else None
        if i is not None and i not in taken:
            taken[i] = g
    paired = {id(g) for g in taken.values()}
    alone: dict[tuple, list[dict]] = defaultdict(list)          # a director or a licence under another number
    for g in found:
        if id(g) not in paired and isinstance(g["value"], dict) and (k := _sole(g["field"], g["value"])):
            alone[g["field"], k].append(g)
    for i, d in enumerate(draft):
        if i not in taken and isinstance(d["value"], dict) and len(alone[key := (d["field"], _sole(d["field"], d["value"]))]) == 1:
            taken[i] = alone.pop(key)[0]
    rows = []
    for i, d in enumerate(draft):
        g = taken.get(i)
        row = {"id": g["id"] if g else "/".join((d["kind"], d["field"], d["period"], same_name(d["of"]))), "kind": d["kind"], "field": d["field"], "period": d["period"],
               "when": when.get(d["period"], d["period"]), "path": d["path"], "label": d["label"], "draft": _in_words(d["field"], d["value"])}
        if g is None:
            rows.append(row | {"status": "nosource"})
            continue
        ok = _agrees(d, g)
        rest = [o for o in g["others"] if not (not ok and _agrees(d, o))]
        rows.append(row | {"status": "matches" if ok else "differs", "found": _in_words(d["field"], g["value"]), "places": g["places"], "ai": g["ai"], "unsure": g["unsure"], "problem": g["problem"],
                           "others": [{"found": _in_words(d["field"], o["value"]), "places": o["places"]} for o in g["others"]],
                           "backedBy": next((o["places"] for o in g["others"] if not ok and _agrees(d, o)), []), "parts": [] if ok else _parts(_comparable(d["field"], d["value"]), _comparable(d["field"], g["value"])),
                           "adds": _adds(d["value"], g["value"]) if ok else [], "disputed": bool(rest)})
    used = {id(g) for g in taken.values()}
    for g in found:
        if id(g) not in used:
            label = _STATEMENTS.get(g["field"].split(".")[-1]) or (f"{_LISTS[g['kind'], g['field']][1]}: {_called(g['value'])}" if (g["kind"], g["field"]) in _LISTS else _label(g["field"]))
            rows.append({"id": g["id"], "kind": g["kind"], "field": g["field"], "period": g["period"], "when": when.get(g["period"], g["period"]), "path": "", "label": label, "status": "missing", "found": _in_words(g["field"], g["value"]),
                         "places": g["places"], "ai": g["ai"], "unsure": g["unsure"], "problem": g["problem"], "disputed": bool(g["others"]),
                         "others": [{"found": _in_words(g["field"], o["value"]), "places": o["places"]} for o in g["others"]]})
    order = list(KINDS)
    fields = {f: i for i, f in enumerate((*_FIGURES, *(f for x in _SCALARS.values() for f in x), *(f for _, f in _LISTS)))}
    rows.sort(key=lambda r: (order.index(r["kind"]), fields.get(r["field"], -1), "" if not r["period"] else str(9999 - int(r["period"][-4:]))))
    counts = {s: sum(r["status"] == s for r in rows) for s in ("matches", "differs", "nosource", "missing")}
    return {"rows": rows, "counts": counts | {"disputed": sum(bool(r.get("disputed")) for r in rows)}}


def named(report: dict) -> dict:
    """One file's facts (``reading.report``) with the name, the value and the period of each in a reader's words."""
    def words(f: dict) -> dict:
        entry = (f["kind"], f["field"]) in _LISTS and isinstance(f["value"], dict)
        return {"label": f"{_LISTS[f['kind'], f['field']][1]}: {_called(f['value'])}" if entry else _label(f["field"]), "said": _in_words(f["field"], f["value"]),
                "when": _in_full(f["period_end"], f.get("months")) if f.get("period_end") else ""}
    facts = [f | words(f) for f in report["facts"]]
    called = {f["period"]: f["when"] for f in facts if f.get("period")}
    return report | {"facts": facts, "checks": [c | {"when": called.get(c.get("period"), c.get("period") or "")} for c in report["checks"]]}


def _in_full(end: str, months: int | None) -> str:
    return periods.Period(datetime.strptime(end, "%Y-%m-%d").date(), months or 12).names()["shortLabel"]


def _periods_in_words(issuer: dict, found: list[dict]) -> dict[str, str]:
    """FY2025 -> "Fiscal 2025", the way the draft calls it if the draft has the period."""
    out = {g["period"]: _in_full(g["periodEnd"], g["months"]) for g in found if g["period"] and g["periodEnd"]}
    return out | {_period(p): p["shortLabel"] for p in (issuer.get("financials") or {}).get("periods") or [] if p.get("shortLabel")}


def _comparable(field: str, v):
    """An entry without what is our own wording: the group an approval is filed under, "(72 folios)" after a name."""
    if not isinstance(v, dict):
        return v
    v = {k: x for k, x in v.items() if not (field == "governmentApprovals" and k == "category")}
    return v | {"name": re.sub(r"\s*\([^)]*\)", "", v["name"])} if isinstance(v.get("name"), str) else v


def _agrees(d: dict, g: dict) -> bool:
    a, b = _comparable(d["field"], d["value"]), _comparable(d["field"], g["value"])
    if d["field"].startswith("statements."):
        return _same_statement(a, b)
    if isinstance(a, (int, float)) and not isinstance(a, bool):         # a draft prints two decimals
        return alike(a, b, f"{a:.2f}" if isinstance(a, float) else str(a) + ".00" * d["field"].endswith("Mn"), g["shown"])
    return alike(a, b)


def _same_statement(a: dict, b: dict) -> bool:
    """Same lines and same figures, whatever the unit they are printed in."""
    from .statements import label_of
    from .tables import IN_MILLION, unit_in

    def lines(s: dict) -> dict:
        per = float(IN_MILLION.get(unit_in(s.get("unit") or "₹ mn") or "million", 1))
        return {(same_name(label_of(str(r.get("particulars") or ""))), p): round(v * per, 2) for r in s.get("rows", []) for p, v in (r.get("values") or {}).items() if isinstance(v, (int, float))}
    x, y = lines(a), lines(b)
    common = x.keys() & y.keys()
    return len(common) >= 0.6 * max(1, min(len(x), len(y))) and all(abs(x[k] - y[k]) <= 0.011 for k in common)


def _parts(a, b) -> list[dict]:
    """Which details of an entry differ."""
    if not isinstance(a, dict) or not isinstance(b, dict) or "rows" in b:
        return []
    return [{"what": _label(k), "draft": _in_words(k, a[k]), "found": _in_words(k, b[k])} for k in b
            if a.get(k) not in _EMPTY and b[k] not in _EMPTY and not alike({k: a[k]}, {k: b[k]})]


def _adds(a, b) -> list[str]:
    return [_label(k) for k in b if a.get(k) in _EMPTY and b[k] not in _EMPTY] if isinstance(a, dict) and isinstance(b, dict) and "rows" not in b else []


def _in_words(field: str, v) -> str:
    """A value as a person would write it."""
    from ..model import fmt_date_long, grouped, money
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, (int, float)):
        if field.endswith("Mn"):
            return f"{money(v)} ({grouped(v, 2)} million)"
        return grouped(v, 0 if isinstance(v, int) else 2) + "%" * field.endswith("Pct")
    if isinstance(v, dict):
        if "rows" in v:
            return f"{len(v.get('rows') or [])} lines"
        amount = {k: money(x) for k, x in v.items() if k.endswith("Mn") and isinstance(x, (int, float))}
        count = {"shares": f"{grouped(v['shares'])} shares"} if isinstance(v.get("shares"), int) else {"count": f"{v['count']} case{'s' * (v['count'] != 1)}"} if isinstance(v.get("count"), int) else {}
        words = v | amount | count | {k: fmt_date_long(x) for k, x in v.items() if isinstance(x, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", x)}
        keep = ("name", "particulars", "approval", "caseNumber", "designation", "din", "category", "date", "nature", "shares", "count", "amountMn", "registrationNumber", "status",
                "line1", "line2", "city", "state", "pincode", "civilThresholdDescription")
        return ", ".join(str(words[k]).replace("_", " ") for k in keep if words.get(k) not in _EMPTY)
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", v):
        return fmt_date_long(v)
    return str(v)


# ------------------------------------------------------------------ taking a value into the draft

def use(issuer: dict, readings: list[dict], ids: list[str], choice: dict[str, int] | None = None) -> tuple[dict, list[dict]]:
    """The draft with these values taken from the documents, and what changed. ``choice`` takes one of a
    row's other answers instead of the first: {row id: its place among ``others``}."""
    out = copy.deepcopy(issuer)
    found = {g["id"]: g for g in together(readings)}
    changed = []
    for i in ids:
        g = found.get(i)
        if g is None:
            continue
        n = (choice or {}).get(i)
        answer = g["others"][n] if n is not None and 0 <= n < len(g["others"]) else g
        path = _put(out, g, answer["value"])
        where = answer["places"][0]
        out.setdefault("meta", {}).setdefault("fieldProvenance", {})[path] = {
            "source": "upload", "documentRef": where["name"], "document": where["doc"], "page": where["page"], "quote": where["quote"][:600], "shown": where["shown"],
            "approvedAt": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        changed.append({"id": i, "path": path, "label": _label(g["field"]) if not isinstance(answer["value"], dict) else _called(answer["value"]) or _label(g["field"]),
                        "value": _in_words(g["field"], answer["value"])})
    return out, changed


def _put(issuer: dict, g: dict, value) -> str:
    kind, field = g["kind"], g["field"]
    group = issuer.setdefault(KINDS[kind], {})
    if field.startswith("statements."):
        name = field.split(".")[1]
        group.setdefault("statements", {})[name] = value
        return f"financials.{field}"
    if g["period"]:
        rows = group.setdefault("periods", [])
        p = next((p for p in rows if _period(p) == g["period"]), None)
        if p is None:
            end = datetime.strptime(g["periodEnd"], "%Y-%m-%d").date()
            rows.append(p := periods.Period(end, g["months"] or 12).names())
            rows.sort(key=lambda x: x.get("endDate") or "", reverse=True)
        p[field] = value
        return f"financials.periods[{p.get('periodId')}].{field}"
    if field == "faceValue":
        issuer.setdefault("offer", {})["faceValue"] = value
        return "offer.faceValue"
    if field == "formerName":
        names = group.setdefault("formerNames", [])
        if not any(same_name(n.get("name") or "") == same_name(value) for n in names):
            names.append({"name": value})
        return "identity.formerNames"
    if (kind, field) not in _LISTS:
        group[field] = (group.get(field) or {}) | {k: v for k, v in value.items() if v not in _EMPTY} if isinstance(value, dict) else value
        return f"{KINDS[kind]}.{field}"
    key, _ = _LISTS[kind, field]
    entries = group.setdefault(field, [])
    at = next((i for i, v in enumerate(entries) if same_name(key(v) or "") == same_name(g["of"])), None)
    if at is None:
        at = _twin(field, value, entries)
    new = {k: v for k, v in value.items() if v not in _EMPTY or k in ("amountMn", "issuePrice")}
    if field == "holders":
        new["category"] = new.get("category") or (entries[at].get("category") if at is not None else None) or "public"
    if at is None:
        entries.append(new)
        if field == "shareCapitalHistory":
            before = list(entries)
            entries.sort(key=lambda h: h.get("date") or "")
            _moved(issuer, f"{KINDS[kind]}.{field}", {i: next(j for j, x in enumerate(entries) if x is e) for i, e in enumerate(before)})
        at = next(j for j, x in enumerate(entries) if x is new)
    else:
        entries[at] = entries[at] | {k: v for k, v in new.items() if v not in _EMPTY}
    return f"{KINDS[kind]}.{field}[{at}]"


def _moved(issuer: dict, path: str, now: dict[int, int]) -> None:
    """The entries of a list have new places: what is noted about where each came from goes along."""
    noted = (issuer.get("meta") or {}).get("fieldProvenance") or {}
    entry = re.compile(re.escape(path) + r"\[(\d+)\]")
    goes = {k: entry.sub(lambda m: f"{path}[{now[int(m[1])]}]", k) for k in noted if (m := entry.match(k)) and int(m[1]) in now}
    was = {k: noted.pop(k) for k in goes}
    noted.update({goes[k]: v for k, v in was.items()})
