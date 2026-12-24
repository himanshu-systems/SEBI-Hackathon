"""The numeric audit: no figure stands in a drafted text without a source.

A draft carries ``{{factId}}`` where a figure belongs. ``fill`` puts the figures in and notes the exact place of each,
so that every number on the page can be clicked and traced. ``audit`` then reads the finished text once more, as a
stranger would, and reports every figure that is in none of those places: 38%, but also "thirty-eight per cent." and
"two-fifths of the market". It needs no AI and no key.
"""
from __future__ import annotations

import bisect
import datetime as dt
import re

from ..figures import Figure, figures, supported
from ..model import PLACEHOLDER
from .facts import Fact, Sheet, Statement

TOKEN = re.compile(r"\{\{\s*([A-Za-z0-9_.:\-]+)\s*\}\}")
# Numbers that name a law and measure nothing: Regulation 229(2), Section 26, Companies Act, 2013
_LAW = re.compile(r"\b(?:Regulations?|Reg\.|Sections?|Sec\.|Schedules?|Rules?|Clauses?|Articles?|Chapters?|Ind\s+AS|Form|Item)\s+\d+[A-Z]{0,3}(?:\s*\([\w.]+\))*(?:\s*(?:,|and|to|or)\s*\d+[A-Z]{0,3}(?:\s*\([\w.]+\))*)*"
                  r"|\b(?:Act|Regulations|Rules|Code|Ordinance|Scheme)\s*,?\s+(?:19|20)\d\d\b")
_MONTHS = "January February March April May June July August September October November December".split()
_MONTH = "|".join(f"{m[:3]}(?:{m[3:]})?" if len(m) > 3 else m for m in _MONTHS)
_DATE = re.compile(rf"\b(?:(?P<m1>{_MONTH})\.?\s+(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s+(?P<y1>(?:19|20)\d\d)"
                   rf"|(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m2>{_MONTH})\.?\s*,?\s+(?P<y2>(?:19|20)\d\d)"
                   r"|(?P<d3>\d{1,2})[./-](?P<m3>\d{1,2})[./-](?P<y3>(?:19|20)\d\d))\b", re.I)
_YEARS = re.compile(r"\b(?:Fiscals?|FYs?|Financial\s+Years?)\s*'?\s*(?P<years>(?:20)?\d\d(?:\s*-\s*\d\d)?(?:(?:\s*,\s*|\s*,?\s+and\s+)(?:20)?\d\d(?:\s*-\s*\d\d)?(?!\d))*)(?!\d)", re.I)


def bare(text: str) -> str:
    """The words without the ids, every character where it was: "FY2026" inside an id is not a word of the text."""
    return TOKEN.sub(lambda m: "\x00" * len(m[0]), text)


# ------------------------------------------------------------------ periods named in a text

def mentions(text: str, sheet: Sheet) -> list[tuple[int, int, str]]:
    """Every place where the text names a period, as a token or in words. A period the company has no figures for is "?"."""
    ends = {f.value: f.period for f in sheet.facts.values() if f.measure == "enddate"}
    names = {f.value: f.period for f in sheet.facts.values() if f.measure == "period"}
    out = [(m.start(), m.end(), f.period) for m in TOKEN.finditer(text) if (f := sheet.facts.get(m[1])) and f.measure in ("period", "enddate")]
    text = bare(text)
    for name, pid in sorted(names.items(), key=lambda x: -len(x[0])):
        out += [(m.start(), m.end(), pid) for m in re.finditer(re.escape(name), text)]
    for m in _DATE.finditer(text):
        day = _day(m)
        if day and (pid := ends.get(day)):
            out.append((m.start(), m.end(), pid))
    year_of = {e[-4:]: p for e, p in ends.items() if p in sheet.fiscals}
    for m in _YEARS.finditer(text):
        for y in re.finditer(r"(\d\d(?:\d\d)?)(?:\s*-\s*(\d\d))?", m["years"]):
            year = (y[1][:2] if len(y[1]) == 4 else "20") + y[2] if y[2] else y[1].rjust(4, "0") if len(y[1]) == 4 else "20" + y[1]
            out.append((m.start("years") + y.start(), m.start("years") + y.end(), year_of.get(year, "?")))
    kept: list[tuple[int, int, str]] = []
    for a, b, pid in sorted(out, key=lambda x: (x[0], -x[1], x[2] == "?")):
        if not kept or a >= kept[-1][1]:
            kept.append((a, b, pid))
    return kept


def _day(m: re.Match) -> str:
    n = 1 if m["d1"] else 2 if m["d2"] else 3
    month = m[f"m{n}"]
    number = int(month) if month.isdigit() else next(i for i, name in enumerate(_MONTHS, 1) if name[:3].lower() == month[:3].lower())
    try:
        day = dt.date(int(m[f"y{n}"]), number, int(m[f"d{n}"]))
    except ValueError:
        return ""
    return f"{_MONTHS[day.month - 1]} {day.day}, {day.year}"


# ------------------------------------------------------------------ filling in

_AGAIN = {"million": re.compile(r"\s*(?:million|mn)\b", re.I), "%": re.compile(r"\s*(?:per\s*cent(?:age)?\b(?:\.(?=\s+[a-z]))?|%)", re.I), "times": re.compile(r"\s*times\b", re.I),
          "years": re.compile(r"\s*years?\b(?:\s+of\s+age)?", re.I)}


def fill(text: str, facts: dict[str, Fact]) -> tuple[str, list[dict], list[str]]:
    """The text with its figures, where each figure stands, and the ids nobody knows. A sign or unit the writer put
    around a figure that has its own ("₹{{revenue}} million") is dropped, so that nothing is printed twice."""
    parts, spans, missing, at, last = [], [], [], 0, 0
    for m in TOKEN.finditer(text):
        before, fact = text[last:m.start()], facts.get(m[1])
        last = m.end()
        if fact is None:
            missing.append(m[1])
            value = PLACEHOLDER
        else:
            value = fact.value
            if value.startswith("₹"):
                before = re.sub(r"(?:₹|\b(?:Rs\.?|INR))\s*\Z", "", before)
            for unit, again in _AGAIN.items():
                if value.endswith(unit) and (twice := again.match(text, last)):
                    last = twice.end()
        parts.append(before)
        at += len(before)
        if fact:
            spans.append({"start": at, "end": at + len(value), "factId": fact.id, "source": fact.source, "value": value, "label": fact.label})
        parts.append(value)
        at += len(value)
    parts.append(text[last:])
    return "".join(parts), spans, missing


# ------------------------------------------------------------------ reading it as a stranger

def audit(rendered: str, spans: list[dict], sheet: Sheet, basis: list[Statement] | None = None) -> dict:
    """Every figure in the text, each traced or reported. ``basis`` are the statements it may take figures from in words
    of its own; by default all of them. Figures found there are added to ``spans``."""
    taken = sorted((s["start"], s["end"]) for s in spans)
    known = [(a, b, p) for a, b, p in mentions(rendered, sheet) if not _inside(taken, a, b)]
    for a, b, pid in known:
        if pid != "?":
            f = sheet.facts[f"period.{pid}"]
            spans.append({"start": a, "end": b, "factId": f.id, "source": f.source, "value": rendered[a:b], "label": f.label})
    benign = [m.span() for m in _LAW.finditer(rendered)]
    dates = [m for m in _DATE.finditer(rendered)]
    findings, skip = [], sorted((s["start"], s["end"]) for s in spans)
    figs = [f for f in figures(rendered) if not _inside(skip, f.start, f.end)]
    for m in dates:                                     # a date is one thing, not a day and a year
        if not _inside(skip, *m.span()):
            figs = [f for f in figs if not (m.start() <= f.start and f.end <= m.end())]
            figs.append(Figure(m.start(), m.end(), m.group(), 0, "date"))
    n_benign = 0
    for f in sorted(figs, key=lambda f: f.start):
        if any(a <= f.start and f.end <= b for a, b in benign):
            n_benign += 1
        elif _counted(rendered, f, spans, sheet):
            n_benign += 1
        elif s := _stated(rendered, f, sheet.statements.values() if basis is None else basis):
            spans.append({"start": f.start, "end": f.end, "factId": s.id, "source": s.source, "value": f.text, "label": f"{s.label}, as given in your data"})
        else:
            findings.append({"literal": f.text, "start": f.start, "end": f.end, "context": _context(rendered, f.start, f.end)})
    spans.sort(key=lambda s: s["start"])
    n = len(findings)
    return {"sourced": sum(any(c.isdigit() for c in s["value"]) or not s["factId"].startswith("period.") for s in spans), "unsourced": n, "benign": n_benign, "clean": not n,
            "verdict": verdict(n), "findings": findings}


def verdict(unsourced: int, gaps: int = 0, flags: int = 0) -> str:
    said = [f"{unsourced} figure{'s' * (unsourced != 1)} not from your data"] * bool(unsourced)
    said += [f"{gaps} figure{'s' * (gaps != 1)} missing in your data"] * bool(gaps)
    said += [f"{flags} sentence{'s' * (flags != 1)} to look at"] * bool(flags)
    return " · ".join(said) if said else "Every figure comes from your data"


def _inside(spans: list[tuple[int, int]], a: int, b: int) -> bool:
    i = bisect.bisect_right(spans, (a, 10 ** 9)) - 1
    return i >= 0 and spans[i][0] <= a and b <= spans[i][1]


def _counted(text: str, f: Figure, spans: list[dict], sheet: Sheet) -> bool:
    """ "top ten" beside a figure for the top ten, and "the last three Fiscals" where there are three."""
    n, before, after = f.value, text[max(0, f.start - 12):f.start], text[f.end:f.end + 30]
    if re.search(r"\b(?:top|largest|biggest)\s+$", before, re.I) or re.match(r"\s+(?:largest|biggest|top)\b", after, re.I):
        return any(f".top{n}." in s["factId"] for s in spans)
    return bool(re.match(r"\s+(?:full\s+)?(?:fiscals?|financial\s+(?:years|periods)|years|periods)\b", after, re.I)) and n in (len(sheet.fiscals), len(sheet.periods)) and n > 1


def _stated(text: str, f: Figure, statements) -> Statement | None:
    """The statement this figure was taken from: it has the same figure and speaks of the same thing."""
    if f.unit == "date":
        day = _DATE.fullmatch(f.text)
        return next((s for s in statements if any(_day(m) == _day(day) for m in _DATE.finditer(s.text))), None)
    near = {w[:6] for w in re.findall(r"[^\W\d_]{4,}", text[max(0, f.start - 90):f.end + 60].lower())}
    best, most = None, 0
    for s in statements:
        have = figures(s.text)
        if supported(f, have, s.text):
            shared = len(near & {w[:6] for w in re.findall(r"[^\W\d_]{4,}", s.text.lower())})
            if shared > most:
                best, most = s, shared
    return best


def _context(text: str, a: int, b: int, pad: int = 34) -> str:
    lo, hi = max(0, a - pad), min(len(text), b + pad)
    return f"{'…' if lo else ''}{text[lo:a]}«{text[a:b]}»{text[b:hi]}{'…' if hi < len(text) else ''}"


def segments(rendered: str, spans: list[dict], findings: list[dict]) -> list[dict]:
    """The text cut into plain, sourced and unsourced pieces, for the screen."""
    marks = sorted([(s["start"], s["end"], "sourced", s) for s in spans] + [(f["start"], f["end"], "unsourced", f) for f in findings], key=lambda m: (m[0], -m[1]))
    out, at = [], 0
    for a, b, kind, about in marks:
        if a < at:
            continue
        if a > at:
            out.append({"kind": "plain", "text": rendered[at:a]})
        piece = {"kind": kind, "text": rendered[a:b]}
        if kind == "sourced":
            piece.update(factId=about["factId"], source=about["source"], label=about["label"])
        out.append(piece)
        at = b
    if at < len(rendered):
        out.append({"kind": "plain", "text": rendered[at:]})
    return out
