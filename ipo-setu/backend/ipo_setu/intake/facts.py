"""One value read from one place, and what happens when two places disagree.

A fact never travels without its source: the document, the page, the printed words and how it was
read. Everything built on facts (filling the form, the source register, the comparison with the
draft) can therefore take a person back to the page.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal

VERSION = 1                 # raised when reading improves, so stored results are read again


@dataclass
class Fact:
    kind: str               # financials | identity | capital | people | objects | legal
    field: str              # a field of the data model: patMn, cin, authorizedCapitalMn, directors
    value: object           # in the data model's own unit and form
    shown: str              # as printed: "10,064.84 lakh"
    page: int
    quote: str              # the printed words the value stands in
    period: str = ""        # FY2025
    period_end: date | None = None
    months: int = 0         # 12 for a year, 10 for "ten months ended January 31, 2026"
    of: str = ""            # whose value it is, inside a list: a director, a shareholder
    how: str = "read"       # read (by rule) | added (sum of printed rows) | ai
    weight: int = 1         # how good a place this is to read it from: a statement beats a summary
    also: list[dict] = field(default_factory=list)          # other pages saying the same
    differs: list[dict] = field(default_factory=list)       # other pages saying something else
    problem: str = ""
    unsure: bool = False    # read from a scan that is unclear just here: shown to a person, never filled in

    @property
    def key(self) -> tuple[str, str, str]:
        return self.field, self.period, _name(self.of)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["value"], d["period_end"] = _plain(self.value), _plain(self.period_end)
        return {k: v for k, v in d.items() if v not in ("", [], None) and (k not in ("months", "unsure") or v) or k in ("value", "shown", "quote")}


def from_dict(d: dict) -> Fact:
    return Fact(**d | {"period_end": date.fromisoformat(d["period_end"]) if d.get("period_end") else None})


def settle(facts: list[Fact]) -> list[Fact]:
    """One fact for each question, from the best place, with every other place listed under it.
    A reading with weight 0 is about something else (a former director, another party's address)."""
    groups: dict[tuple, list[Fact]] = defaultdict(list)
    for f in facts:
        if f.weight > 0:
            groups[f.key].append(f)
    out = []
    for same in groups.values():
        said = [sum(alike(f.value, g.value, f.shown, g.shown) for g in same) for f in same]
        full = [sum(v not in _EMPTY for v in f.value.values()) if isinstance(f.value, dict) else 0 for f in same]
        best = max(range(len(same)), key=lambda i: (not same[i].unsure, same[i].weight, said[i], full[i], -same[i].page))
        f = same[best]
        for g in same:
            if g is f or (g.page == f.page and g.quote == f.quote):
                continue
            place = {"page": g.page, "shown": g.shown, "quote": g.quote}
            if alike(f.value, g.value, f.shown, g.shown):
                f.also.append(place)
                if f.unsure and g.page != f.page:       # two pages read apart say the same
                    f.unsure, f.problem = False, ""
                if isinstance(f.value, dict):           # one table has the shares, another the category
                    f.value = f.value | {k: v for k, v in g.value.items() if f.value.get(k) in _EMPTY and v not in _EMPTY}
            else:
                f.differs.append(place | {"value": _plain(g.value)})
        out.append(f)
    return out


_EMPTY = (None, "", [], {})
#: Wording, which no two pages share: "Repayment of loans" and "Repayment/pre-payment of certain borrowings"
_WORDING = {"particulars", "briefDescription", "brief", "description", "nature", "authority", "parties", "forum", "status", "approval", "address",
            "civilThresholdDescription", "line1", "city", "qualification", "experience", "occupation", "otherDirectorships", "validUntil", "considerationKind"}


def alike(a, b, shown_a: str = "", shown_b: str = "") -> bool:
    """Whether two readings say the same thing. Figures may differ by the rounding of the shorter one."""
    if isinstance(a, (int, float, Decimal)) and isinstance(b, (int, float, Decimal)) and not isinstance(a, bool):
        a, b = Decimal(str(a)), Decimal(str(b))
        return abs(a - b) <= max(_step(a, shown_a), _step(b, shown_b)) * Decimal("0.51")
    if isinstance(a, str) and isinstance(b, str):
        return _name(a) == _name(b)
    if isinstance(a, dict) and isinstance(b, dict):
        return all(same_office(a[k], b[k]) if k == "designation" else alike(a[k], b[k])
                   for k in (a.keys() & b.keys()) - _WORDING if a[k] not in _EMPTY and b[k] not in _EMPTY)
    return a == b


def same_office(a: str, b: str) -> bool:
    """"Independent Director" and "Non-Executive Independent Director" are one office. A "Non-Executive
    Director" and an independent one are not: the Companies Act counts them differently."""
    def office(r: str) -> str:
        r = re.sub(r"[-\s]+", " ", r.lower())
        for name, rx in (("company secretary", r"company secretary"), ("cfo", r"financial officer|\bcfo\b"), ("ceo", r"executive officer|\bceo\b"),
                         ("independent", r"(?<!non )independent"), ("managing", r"managing director"), ("whole time", r"whole ?time"),
                         ("non executive", r"non executive|nominee|non independent"), ("executive", r"executive")):
            if re.search(rx, r):
                return name
        return r
    return office(a) == office(b)


def _step(value: Decimal, shown: str) -> Decimal:
    """What the last printed digit is worth: 0.01 lakh in "10,064.84 lakh" is 0.001 million."""
    m = re.search(r"\d[\d,]*(?:\.(\d+))?", shown)
    if not m or not value:
        return Decimal("0.0001")
    printed = Decimal(m.group(0).replace(",", ""))
    return abs(value / printed) * Decimal(1).scaleb(-len(m.group(1) or "")) if printed else Decimal("0.0001")


_TITLES = re.compile(r"\b(?:mr|mrs|ms|miss|dr|shri|smt|kum|ca|cs|adv|m/s)\b\.?", re.I)


def _name(t: str) -> str:
    return re.sub(r"[^\w]+", "", _TITLES.sub(" ", str(t)).lower()).replace("limited", "ltd").replace("private", "pvt")


same_name = _name


def _plain(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral() and abs(v) < 10 ** 15 and v.as_tuple().exponent >= 0 else float(v)
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v
