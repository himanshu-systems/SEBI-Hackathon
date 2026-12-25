"""One document read into facts, and facts put into the shape of the form.

No model is called here. What the rules cannot find stays missing: it is asked for, never made up.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Iterable

from ..knowledge.readers import Page
from ..model import grouped, is_independent_director
from . import particulars, periods, statements, tables
from .facts import VERSION, Fact, from_dict, settle

#: kind of fact -> the group of the data model it fills
KINDS = {"financials": "financials", "identity": "identity", "capital": "capitalStructure", "people": "people", "objects": "objects", "legal": "legal"}


def read(pages: Iterable[Page]) -> dict:
    """Everything the rules can find in one document. Plain JSON, so it can be kept and sent as it is."""
    pages = list(pages)
    found = list(tables.tables(pages))
    ts = particulars.texts(pages)
    figures, whole = statements.read(found)
    identity = particulars.identity(ts)
    settled = settle(identity)
    name = next((f.value for f in settled if f.field == "legalName"), "")
    born = next((f.value for f in settled if f.field == "incorporationDate"), None)
    capital = particulars.capital(ts, found)
    for f in capital:
        if f.field == "shareCapitalHistory" and not f.value.get("date") and born:
            f.value["date"], f.of = born, f"{born} {f.value['shares']}"         # "On incorporation"
    every = [*figures, *_basis(ts, bool(figures)), *identity, *capital, *particulars.people(ts, found, name), *particulars.objects(ts, found), *particulars.legal(ts, found)]
    _unclear(every, {p.number: p.unsure for p in pages if p.unsure})
    return {"version": VERSION, "facts": [f.as_dict() for f in settle(every)], "statements": whole}


def _unclear(facts: list[Fact], pages: dict[int, dict[str, list[str]]]) -> None:
    """Marks what was read from a figure that two readings of the scan did not agree on."""
    for f in facts:
        for figure, others in pages.get(f.page, {}).items():
            if tables.holds(f.quote if isinstance(f.value, dict) else f.shown, figure):
                f.unsure = True
                f.problem = f"The scan is unclear here: {figure}" + (f" was also read as {' and '.join(others)}." if others else ".") + " Compare it with the page."


def _basis(ts: list[particulars.Text], wanted: bool) -> list[Fact]:
    """Whether the figures are of the company alone or of its group, and under which standards."""
    if not wanted:
        return []
    out = []
    for field, options in (("basis", (("consolidated", r"\bconsolidated (?:restated |audited |summary )*(?:financial|statement|balance|summary)|restated consolidated"),
                                      ("standalone", r"\bstandalone (?:restated |audited |summary )*(?:financial|statement|balance|summary)|restated standalone"))),
                           ("gaap", (("IndAS", r"\bind\s?as\b|indian accounting standards?"), ("AS", r"companies \(accounting standards?\) (?:amendment )?rules|\baccounting standards? \(?AS\)?[- ]?\d")))):
        seen: dict[str, list] = {}
        for value, rx in options:
            seen[value] = [(t, m) for t in ts if (m := re.search(rx, t.text, re.I))]
        best = max(seen, key=lambda v: len(seen[v]))
        if len(seen[best]) > 2 * min(len(x) for x in seen.values()):          # both talked about equally: not ours to decide
            t, m = seen[best][0]
            out.append(Fact("financials", field, best, m.group(0), t.page, particulars._quote(t, *m.span()), weight=2))
    return out


# ------------------------------------------------------------------ into the form

def fragment(kind: str, reading: dict) -> dict:
    """The part of the data model these facts fill. Only what was found is present."""
    facts = [from_dict(f) for f in reading["facts"] if f["kind"] == kind and not f.get("unsure")]
    return {k: v for k, v in _SHAPE[kind](facts, reading).items() if v not in (None, [], {})}


def _one(facts: list[Fact], field: str):
    return next((f.value for f in facts if f.field == field), None)


def _all(facts: list[Fact], field: str) -> list[dict]:
    return [{k: v for k, v in f.value.items() if v is not None or k in ("amountMn", "issuePrice")} for f in facts if f.field == field]


def _financials(facts: list[Fact], reading: dict) -> dict:
    by: dict[str, dict] = {}
    for f in sorted((f for f in facts if f.period), key=lambda f: f.period_end, reverse=True):
        by.setdefault(f.period, periods.Period(f.period_end, f.months or 12).names())[f.field] = f.value
    whole = {k: {x: s[x] for x in ("title", "unit", "rows")} for k, s in (reading.get("statements") or {}).items() if not s.get("unsure")}
    return {"basis": _one(facts, "basis"), "gaap": _one(facts, "gaap"), "periods": list(by.values()), "statements": whole}


def _identity(facts: list[Fact], reading: dict) -> dict:
    out = {f.field: f.value for f in facts if f.field not in ("formerName",)}
    former = [f.value for f in facts if f.field == "formerName"]
    if former:
        out["formerNames"] = [{"name": n} | ({"changedOn": out["conversionToPublicDate"], "reason": "Conversion from a private to a public limited company"}
                                             if "conversionToPublicDate" in out and re.search(r"private|\bpvt\b", n, re.I) else {}) for n in former]
    return out


def _capital(facts: list[Fact], reading: dict) -> dict:
    return {"authorizedCapitalMn": _one(facts, "authorizedCapitalMn"), "sharesOutstanding": _one(facts, "sharesOutstanding"),
            "holders": [h | {"category": h.get("category") or "public"} for h in _all(facts, "holders")],
            "shareCapitalHistory": [h for h in sorted(_all(facts, "shareCapitalHistory"), key=lambda h: h.get("date", "")) if h.get("date")]}


def _people(facts: list[Fact], reading: dict) -> dict:
    return {"directors": _all(facts, "directors"), "kmp": _all(facts, "kmp")}


def _objects(facts: list[Fact], reading: dict) -> dict:
    return {"items": _all(facts, "items")}


def _legal(facts: list[Fact], reading: dict) -> dict:
    return {"materialityPolicy": _one(facts, "materialityPolicy"), "litigation": _all(facts, "litigation"),
            "litigationDetails": _all(facts, "litigationDetails"), "governmentApprovals": _all(facts, "governmentApprovals")}


_SHAPE = {"financials": _financials, "identity": _identity, "capital": _capital, "people": _people, "objects": _objects, "legal": _legal}


# ------------------------------------------------------------------ does it add up

def checks(kind: str, got: dict, reading: dict) -> list[dict]:
    """Sums and counts that must hold if the document was read right, and that an examiner will redo."""
    return {"financials": _check_financials, "capital": _check_capital, "people": _check_people, "objects": _check_objects,
            "legal": _check_legal}.get(kind, lambda g, r: [])(got, reading)


def _check_financials(got: dict, reading: dict) -> list[dict]:
    out = [{"check": t["check"], "period": t["period"], "ok": t["ok"], "detail": f"{t['left']:,.2f} and {t['right']:,.2f}"}
           for s in (reading.get("statements") or {}).values() for t in s.get("ties", [])]
    done = {c["period"] for c in out if "total income" in c["check"]}
    for p in got.get("periods", []):
        rev, other, total = (p.get(k) for k in ("revenueFromOperationsMn", "otherIncomeMn", "totalIncomeMn"))
        if None not in (rev, other, total) and p["periodId"] not in done:
            out.append({"check": "revenue + other income = total income", "period": p["periodId"], "ok": abs(rev + other - total) <= 0.011,
                        "detail": f"{rev + other:,.2f} and {total:,.2f} (₹ million)"})
        if (p.get("netWorthMn") or 0) < 0:
            out.append({"check": "net worth is positive", "period": p["periodId"], "ok": False, "detail": f"{p['netWorthMn']:,.2f} (₹ million)"})
    return out


def _check_capital(got: dict, reading: dict) -> list[dict]:
    held = got.get("holders") or []
    total, listed = got.get("sharesOutstanding"), sum(h.get("shares") or 0 for h in held)
    out = []
    if held and total:
        out.append({"check": "shareholders add up to the shares in issue", "ok": listed == total,
                    "detail": f"{grouped(listed)} listed, {grouped(total)} in issue"
                              + (f": {grouped(total - listed)} are held by shareholders this document does not name" if listed < total else "")})
    unsaid = [f for f in reading["facts"] if f["field"] == "holders" and not f["value"].get("category")]
    if unsaid:
        out.append({"check": "every shareholder is marked promoter, promoter group or public", "ok": False,
                    "detail": f"{len(unsaid)} are not, and were taken as public"})
    allotted = sum(h.get("shares") or 0 for h in got.get("shareCapitalHistory") or [])
    if allotted and total:
        out.append({"check": "allotments since incorporation add up to the shares in issue", "ok": allotted == total, "detail": f"{grouped(allotted)} allotted, {grouped(total)} in issue"})
    return out


def _check_people(got: dict, reading: dict) -> list[dict]:
    board = got.get("directors") or []
    if not board:
        return []
    independent = sum(is_independent_director(str(d.get("designation", ""))) for d in board)
    no_din = [d["name"] for d in board if not d.get("din")]
    out = [{"check": "at least two independent directors", "ok": independent >= 2, "detail": f"{independent} of {len(board)} directors"}]
    if no_din:
        out.append({"check": "every director has a DIN", "ok": False, "detail": "not stated for " + ", ".join(no_din)})
    return out


def _check_objects(got: dict, reading: dict) -> list[dict]:
    items = got.get("items") or []
    if not items:
        return []
    amounts = [o for o in items if o.get("amountMn") is not None]
    out = [{"check": "objects have amounts", "ok": bool(amounts), "detail": f"{len(amounts)} of {len(items)}"}]
    vague = [o for o in items if len(f"{o.get('briefDescription') or ''}{o.get('particulars') or ''}") < 80 and o.get("kind") not in ("general_corporate", "issue_expenses")]
    if vague:
        out.append({"check": "each object says what exactly the money is for", "ok": False, "detail": f"{len(vague)} need a fuller description"})
    return out


def _check_legal(got: dict, reading: dict) -> list[dict]:
    out = []
    cases, detail = got.get("litigation") or [], Counter((d["entityClass"], d["direction"], d["category"]) for d in got.get("litigationDetails") or [])
    unquantified = [c for c in cases if c.get("amountMn") is None]
    if cases:
        out.append({"check": "every kind of case has an amount", "ok": not unquantified, "detail": f"{len(cases) - len(unquantified)} of {len(cases)} do"})
    for c in cases:
        n = detail.get((c["entityClass"], c["direction"], c["category"]))
        if n and isinstance(c.get("count"), int) and n != c["count"]:
            out.append({"check": f"cases described = cases counted ({c['category'].replace('_', ' ')}, {c['direction']} the {c['entityClass'].replace('_', ' ')})", "ok": False,
                        "detail": f"{c['count']} counted, {n} described"})
    waiting = [a for a in got.get("governmentApprovals") or [] if a.get("status") in ("applied", "not_yet_applied")]
    if got.get("governmentApprovals"):
        out.append({"check": "all approvals obtained", "ok": not waiting, "detail": f"{len(waiting)} still awaited" if waiting else f"{len(got['governmentApprovals'])} obtained"})
    return out


def report(kind: str, reading: dict) -> dict:
    """The fragment for one kind with its checks and, for each value, where it was read."""
    got = fragment(kind, reading)
    return {"kind": kind, "group": KINDS[kind], **got, "checks": checks(kind, got, reading), "facts": [f for f in reading["facts"] if f["kind"] == kind]}
