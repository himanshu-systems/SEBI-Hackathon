"""Printed tables: which figure belongs to which row, column, period and unit.

Where a table has drawn borders, or comes from Word or Excel, its cells are known (``knowledge.grid``)
and only their meaning is left to find: which rows are headings, which column is the note number,
where the table goes on over the page. A table without borders, or a scan, is put back together from
where its words stand. There the heading of one column is spread over four lines and labels wrap under
their own figures, and reading it line by line would give numbers without a period or a unit.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from statistics import median, pstdev
from typing import Iterable, Iterator

from ..figures import indian_unit
from ..knowledge.readers import Page
from ..knowledge.textnorm import INDIAN, any_spelling, ascii_digits, cells_of
from . import periods

_MONEY = r"(?:₹|rs\.?|inr|`)?"
_NUM = re.compile(rf"^[*#^†@]*{_MONEY}\s*[(\-–−]?\s*{_MONEY}\s*(?:\d{{1,3}}(?:,\d{{2,3}})+|\d+)?(?:\.\d+)?\s*%?\s*\)?\s*%?\s*(?:/-)?\s*[*#^†@]*$", re.I)
_NIL = re.compile(r"^(?:[-–—−]{1,3}|nil|n\.?\s?a\.?|\[?\s?●\s?\]?)$", re.I)
_YEAR = re.compile(r"^(?:19|20)\d\d$")
_SPECK = re.compile(r"(?<=,\d{3}\.\d\d)[.,]$")            # "5,121.35.": a spot on the paper, not a second point
_NOTE = re.compile(r"^(?:[A-Z]{1,4}[-. ]?)?\d{1,2}(?:[.\-]\d{1,2})?(?:\([a-z]\)|[A-Za-z])?(?:\s*[&,]\s*\d{1,2}(?:\.\d{1,2})?)*$|^[A-Z]{1,2}$")
_NOTE_HEAD = re.compile(r"\b(?:notes?|ann(?:ex(?:ure)?)?s?|sch(?:edule)?|ref)\b", re.I)
_RULE = re.compile(r"^[\s\-–—_=.*|]{6,}$")
_ENUM = re.compile(r"^(?:\(?(?:\d{1,2}|[a-zA-Z]|[ivxlIVX]{1,5})[.)]|[IVXl]{1,5}\s|[-•●▪➢]\s|less\b|add\b|total\b|net\b)", re.I)
_OPEN = re.compile(r"(?:[&/,(\-–]|\b(?:and|or|of|the|in|for|to|by|from|on|with|as|per|at|before|after|other|than|net|non|under|"
                   r"used|short|long|year|period|trade|share|equity))$", re.I)

_MARK = re.compile(r"^\(?\d{1,2}\)?[*#^]?$|^[*#^]+$")

_UNITS = {"lakh": "lakh", "lac": "lakh", "crore": "crore", "cr": "crore", "million": "million", "mn": "million",
          "thousand": "thousand", "000": "thousand", "hundred": "hundred"}
_POWERS = {"1e3": "thousand", "1e5": "lakh", "1e6": "million", "1e7": "crore"}
#: the units and the rupee as Indian languages write them, with their endings
ELSEWHERE = {name: indian_unit(power) for power, name in _POWERS.items()} | {"rupee": rf"(?:{any_spelling('रुपये|रुपए|रुपय|रु|રૂપિય|રૂ|রুপি|টাকা|ரூபாய்|ரூ|రూపాయ|రూ|ರೂಪಾಯಿ|ರೂ|രൂപ|രൂ|ਰੁਪਏ|ਰੁਪਈ|ਰੁ|ଟଙ୍କା')})[{INDIAN}]{{0,5}}"}
_AMOUNT = rf"(?:{any_spelling('राशि|रक्कम|રકમ|পরিমাণ|தொகை|మొత్తం|ಮೊತ್ತ|തുക|ਰਕਮ|ପରିମାଣ')})[{INDIAN}]{{0,6}}"
IN_MILLION = {"lakh": Decimal("0.1"), "crore": Decimal(10), "million": Decimal(1), "thousand": Decimal("0.001"),
              "hundred": Decimal("0.0001"), "rupee": Decimal("0.000001")}
_UNIT = re.compile(r"(?:\bin\b|₹|\brs\b\.?|\binr\b|\bamounts?\b|\brupees\b|रु\.?)[\s().,:–-]*(?:in\s+)?(?:₹|rs\.?|inr|rupees|indian rupees)?"
                   r"[\s().,:–-]*(?:in\s+)?['’]?(lakh|lac|crore|cr|million|mn|thousand|000|hundred)s?\b", re.I)
_UNIT_ELSEWHERE = re.compile(rf"(?:₹|\brs\b\.?|\binr\b|\bin\b|{ELSEWHERE['rupee']}\.?|{_AMOUNT})(?:[\s().,:–-]|₹|{ELSEWHERE['rupee']})*(?P<said>{'|'.join(ELSEWHERE[u] for u in _POWERS.values())})|"
                             rf"\(\s*(?P<first>{'|'.join(ELSEWHERE[u] for u in _POWERS.values())})\s+{ELSEWHERE['rupee']}", re.I)      # (लाख रुपये में)
_RUPEES_ELSEWHERE = re.compile(rf"\(\s*(?:{_AMOUNT}\s*)?(?:₹\s*(?=[{INDIAN}])|{ELSEWHERE['rupee']})\.?\s*[{INDIAN}]{{0,6}}\s*\)")       # (रुपये में)
_STATED = re.compile(r"\b(lakh|lac|crore|million|thousand|hundred)s?\)?\s*,?\s*(?:unless|except|if not)\b.{0,20}\b(?:otherwise|stated|specified)", re.I)     # on a scan "Rs. in" may be unreadable
_RUPEES = re.compile(r"\b(?:amounts?|figures?|values?)\b[^a-z]{0,4}(?:are\s+)?(?:in\s+)?\(?\s*(?:₹|rs\.?|inr|rupees)(?!\w)|\bin\s+(?:₹|rs\.?|inr|rupees)\s*[).]", re.I)

Cell = tuple[float, float, str]


@dataclass
class Row:
    label: str
    cells: list[str | None]             # one for each column; all None on a heading inside the table
    quote: str                          # the printed lines, for finding the row on the page again
    parts: list[str] = field(default_factory=list)      # the label's own cells: name, category
    indent: float = 0.0

    @property
    def heading(self) -> bool:
        return not any(self.cells)


@dataclass
class Table:
    page: int
    title: str
    lead: str                           # what stands over the labels: "Particulars", "Name of shareholder"
    heads: list[str]
    unit: str | None
    rows: list[Row]
    leads: list[str] = field(default_factory=list)       # headings of the label columns, in step with ``Row.parts``
    apart: list[str] = field(default_factory=list)       # headings again, with words printed across two columns shared out
    caption: str = ""                   # this page's own title, when the headings are the page before's
    continued: bool = False             # headings taken over from the page before
    reaches_end: bool = False           # nothing but a footer after it, so it may go on over the page
    scan: bool = False
    unsure: tuple[str, ...] = ()        # figures of a scan whose digits are not certain


@dataclass
class _Line:
    y: float
    cells: list[Cell]
    nums: list[int]

    @property
    def text(self) -> str:
        return " | ".join(c[2] for c in self.cells)


def tables(pages: Iterable[Page]) -> Iterator[Table]:
    before: Table | None = None
    for page in pages:
        got = _on_page(page, before)
        for t in got:
            t.unit = t.unit or (before.unit if t.continued and before else None)
        for t in got:
            t.scan, t.unsure = page.method == "ocr", tuple(page.unsure or ())
        yield from got
        before = got[-1] if got and got[-1].reaches_end else None


def amount(cell: str | None) -> Decimal | None:
    """The figure in a cell. A dash or "Nil" is a stated nought; [●] and "N.A." say nothing."""
    if cell is None:
        return None
    t = _SPECK.sub("", ascii_digits(cell).strip())
    if _NIL.match(t):
        return Decimal(0) if not re.match(r"n\.?\s?a|\[?\s?●", t, re.I) else None
    m = re.search(r"\d[\d,]*(?:\.\d+)?|\.\d+", t)
    if not m or not _NUM.match(t):
        return None
    v = Decimal(m.group(0).replace(",", ""))
    return -v if re.match(rf"^{_MONEY}\s*[(\-–−]", t, re.I) else v


def printed(cell: str | None) -> Decimal | None:
    """``amount``, also for "Upto 4,000.00"."""
    return amount(re.sub(r"^\s*up\s?to\s*", "", cell, flags=re.I) if cell else None)


def holds(text: str, figure: str) -> bool:
    """Whether this very figure is in the text: 31 is not in 311.46."""
    return bool(re.search(rf"(?<![\d.,]){re.escape(figure)}(?![.,]?\d)", text))


def doubt(t: Table, j: int, cell: str) -> str:
    """Why a figure of a scan cannot be relied on, or ""."""
    if not t.scan:
        return ""
    if any(holds(cell, u) for u in t.unsure):
        return "The scan is unclear here. Compare the figure with the page."
    column = [c for r in t.rows if (c := r.cells[j]) and re.search(r"\d\d", c)]
    if len(column) >= 4 and not re.search(r"\.\d", cell) and re.search(r"\d\d", cell) and sum(bool(re.search(r"\.\d\d\D*$", c)) for c in column) >= 0.7 * len(column):
        return "The other figures in this column have decimals and this one has none. The scan may have lost the point."
    return ""


def is_percent(cell: str) -> bool:
    return "%" in cell


def unit_in(text: str) -> str | None:
    m = _UNIT.search(text) or _STATED.search(text)
    if m:
        return _UNITS[m.group(1).lower()]
    if m := None if text.isascii() else _UNIT_ELSEWHERE.search(text):
        said = m["said"] or m["first"]
        return next(unit for unit in _POWERS.values() if re.match(ELSEWHERE[unit], said))
    return "rupee" if _RUPEES.search(text) or not text.isascii() and _RUPEES_ELSEWHERE.search(text) else None


# ------------------------------------------------------------------ one page

def _items(page: Page) -> list["_Line | dict"]:
    """The page from top to bottom: loose lines, and tables whose cells are known."""
    layout = page.layout
    if layout is None:              # a sheet, a text or an HTML file: a row is a row
        layout = []
        for i, b in enumerate(page.blocks):
            if b.kind == "row":
                if not (layout and isinstance(layout[-1][1], dict)):
                    layout.append([float(i), {"rows": 0, "cols": 0, "cells": []}])
                g, cells = layout[-1][1], cells_of(b.text)
                g["cells"] += [[g["rows"], j, g["rows"] + 1, j + 1, c] for j, c in enumerate(cells) if c.strip()]
                g["rows"], g["cols"] = g["rows"] + 1, max(g["cols"], len(cells))
            else:
                layout.append([float(i), [[0.0, 90.0 if len(b.text) < 60 else 900.0, b.text]]])
    out: list[_Line | dict] = []
    for y, cells in layout:
        if isinstance(cells, dict):
            out.append(cells)
            continue
        cells = [p for c in cells for p in _unglue(tuple(c))]
        if cells and not all(_RULE.match(c[2]) for c in cells):
            out.append(_Line(y, cells, [i for i, c in enumerate(cells) if _is_num(c[2])]))
    return out


def _is_num(t: str) -> bool:
    t = _SPECK.sub("", ascii_digits(t).strip())
    return bool(re.fullmatch(r"up\s?to(?:\s+[\d,.]+)?", t, re.I) or _NIL.match(t) or (_NUM.match(t) and any(c.isdigit() for c in t) and not _YEAR.match(t)))


def _unglue(c: Cell) -> list[Cell]:
    """"16.82 0.19%" is two cells printed close together."""
    words = c[2].split(" ")
    if len(words) < 2 or not all(_is_num(w) and any(k.isdigit() for k in w) for w in words) or re.search(r"[₹(]", c[2]):
        return [c]
    wide, at, out = (c[1] - c[0]) / max(1, len(c[2])), c[0], []
    for w in words:
        out.append((round(at, 1), round(at + wide * len(w), 1), w))
        at += wide * (len(w) + 1)
    return out


def _on_page(page: Page, before: Table | None) -> list[Table]:
    out: list[Table] = []
    loose: list[_Line] = []
    items = _items(page)
    for i, item in enumerate(items + [{}]):
        if isinstance(item, _Line):
            loose.append(item)
            continue
        out += _loose(page, loose, out[-1] if out else before)
        if item:
            above, previous = [l for l in loose if l.cells], out[-1] if out else before
            got = _known(page.number, item, above, previous if not out else None)
            if got and (len(items) - i > 7 or any(not isinstance(l, _Line) or len(l.text) >= 90 for l in items[i + 1:])):
                got[-1].reaches_end = False
            if got:
                for t in out:
                    t.reaches_end = False
            out += got
        loose = []
    return out


# ------------------------------------------------------------------ a table whose cells are known

_SERIAL = re.compile(r"^\W*(?:s|sr|sl)\W*(?:no|n)\b|^\W*(?:sr|s\.?\s?no|no|#)\W*$|^serial", re.I)
_COUNTER = re.compile(r"^\(?(?:\d{1,3}|[a-zA-Z]|[ivxIVX]{1,5})[.)]*$")
_DATEISH = re.compile(r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}$")


def _known(page: int, g: dict, above: list[_Line], before: Table | None) -> list[Table]:
    rows, cols = g["rows"], g["cols"]
    at: list[list[str]] = [[""] * cols for _ in range(rows)]        # a merged cell counts for every place it covers
    joined = [[False] * cols for _ in range(rows)]                  # the cell to the left is the same cell
    begins: list[list[str]] = [[] for _ in range(rows)]
    wide = [0] * rows
    for r0, c0, r1, c1, text in sorted(g["cells"], key=lambda c: (c[0], c[1])):
        begins[r0].append(text)
        for r in range(r0, min(r1, rows)):
            for c in range(c0, min(c1, cols)):
                at[r][c], joined[r][c] = text, c > c0
        if len(begins[r0]) == 1:
            wide[r0] = c1 - c0
    filled = [r for r in range(rows) if begins[r]]
    if not filled or cols < 2:
        return []

    def alone(r: int) -> bool:
        """One cell with words over the whole width, or only the label: a title or a section."""
        return len(begins[r]) == 1 and not _solid(begins[r][0]) and (wide[r] > 1 or len(filled) > 1)

    marks = [r for r in filled if len(begins[r]) > 2 and all(_MARK.match(t) or re.fullmatch(r"\(?[A-Za-z]\)?(?:\s*=.*)?", t) for t in begins[r])]
    keep = [r for r in filled if r not in marks]
    if not keep:
        return []
    figures = {r: {c for c in range(cols) if _solid(at[r][c]) and not _COUNTER.match(at[r][c])} for r in keep}
    serial = next((c for c in range(min(2, cols)) if _serial_column([at[r][c] for r in keep if at[r][c] and not (c + 1 < cols and joined[r][c + 1])], c)), None)
    name = 0 if serial is None else min(serial + 1, cols - 1)

    def says(r: int) -> bool:
        """A row of values: figures, or a label with dashes after it."""
        got = figures[r] - {serial}
        return len(got) >= (1 if cols < 4 else 2) or bool(got and at[r][name]) or \
            bool(at[r][name]) and not _is_num(at[r][name]) and sum(_is_num(at[r][c]) for c in range(name + 1, cols)) >= max(2, 0.6 * (cols - name - 1))
    first = next((r for r in keep if says(r)), None)
    if first is None:           # no figures at all: the first full row holds the headings, unless it reads like an entry
        first = next((r for r in keep if not alone(r)), keep[0])
        if not _entry(begins[first]):
            first = next((r for r in keep if r > first), None)
        if first is None:
            return []
    top = [r for r in keep if r < first]
    while top and alone(top[-1]) and any(not alone(r) for r in top):     # "Promoters" right over the first row of figures
        top.pop()
    entries = next((i for i, r in enumerate(top) if _entry(begins[r])), len(top))
    top = top[:entries]
    body = keep[len(top):]
    head_rows = [r for r in top if not alone(r)]
    titles = [begins[r][0] for r in top if alone(r)]
    around = [l.text for l in above[-6:]] + titles

    def head(c: int) -> str:
        said: list[str] = []
        for r in head_rows:
            if at[r][c] and (not said or said[-1] != at[r][c]):
                said.append(at[r][c])
        return " ".join(said)
    heads = [head(c) for c in range(cols)]
    solid = [c for c in range(cols) if c != serial and _figure_column([at[r][c] for r in body])]
    note = next((c for c in solid[:1] if _note_col(heads[c], [at[r][c] for r in body if at[r][c]], len(solid))), None)
    used = [c for c in range(cols) if any(at[r][c] for r in body) or heads[c]]
    solid = [c for c in solid if c != note]
    start = solid[0] if solid and solid[0] > min((c for c in used if c != serial), default=0) else None
    if start is None:           # words only, or figures from the very first column: the first column names the row
        start = next((c for c in used if c != serial), 0) + 1
    names = [c for c in used if c < start and c not in (serial, note)]
    # a scan gives the note numbers II.1, II.2 as "W.1", "lee": no figures any more, but no part of the row's name either
    marked = [c for c in names if _NOTE_HEAD.search(heads[c]) and all(len(at[r][c]) <= 8 for r in body if not joined[r][c])]
    names = [c for c in names if c not in marked] or names
    values = [c for c in used if c >= start and c != note]
    if not names or not values:
        return []

    out: list[Table] = []
    t = Table(page, " ".join(around), " ".join(filter(None, (heads[c] for c in names))), [heads[c] for c in values], None, [],
              [heads[c] for c in names], [], " ".join(around))
    t.unit = next((u for text in [*reversed(around), *(l.text for l in reversed(above[-40:]) if len(l.text) < 130)] if (u := unit_in(text))), None) \
        or _agreed([heads[c] for c in values])
    if before and len(before.heads) == len(values) and (not head_rows or t.heads == before.heads and t.lead == before.lead):
        t.continued = True
        t.unit = t.unit or before.unit
        if not head_rows:
            t.heads, t.leads, t.lead, t.title = before.heads, before.leads, before.lead, before.title
    for r in body:
        parts = ["" if joined[r][c] and c != names[0] else at[r][c] for c in names]
        cells = [None if joined[r][c] and c != values[0] else at[r][c] or None for c in values]
        named = [c for c in cells if c and periods.is_heading(c)]
        if t.rows and len(named) >= 2 and len(named) == sum(bool(c) for c in cells):        # new headings half-way down
            out.append(t)
            t = Table(page, t.title, t.lead, [c or "" for c in cells], t.unit, [], t.leads, [], t.caption)
        elif alone(r) or not any(cells):
            text = begins[r][0] if begins[r] else ""
            if text and not _MARK.match(text):
                t.rows.append(Row(text, [None] * len(values), text, [text]))
        else:
            t.rows.append(Row(" ".join(p for p in parts if p), cells, " | ".join(begins[r]), parts))
    out = [t for t in (*out, t) if any(not r.heading for r in t.rows)]
    if out:
        out[-1].reaches_end = True
    return out


def _entry(cells: list[str]) -> bool:
    """A row that is an entry, not a heading: it holds a registration number, or a date beside a sentence or a "Nil"."""
    if any(re.fullmatch(r"(?=(?:.*\d){5})(?=.*[A-Z/])[A-Z0-9/ .-]{7,30}", c) and not periods.is_heading(c) for c in cells):
        return True
    dated = any(re.fullmatch(r"[\d./-]{8,10}|(?:\d{1,2}(?:st|nd|rd|th)? )?[A-Z][a-z]{2,8}\.? \d{1,2},? \d{4}|\d{1,2} [A-Z][a-z]{2,8},? \d{4}", c) for c in cells)
    return dated and any(c.lower() in ("nil", "na", "n.a.", "-") or len(c) > 30 and not periods.is_heading(c) for c in cells[1:])


def _agreed(heads: list[str]) -> str | None:
    said = {u for h in heads if (u := unit_in(h))}
    return said.pop() if len(said) == 1 else None


def unit_of(t: Table, j: int) -> str | None:
    """A column that states its own unit keeps it: "Face value (₹)" beside "Paid-up capital (₹ in lakhs)"."""
    return unit_in(t.heads[j]) or t.unit


def _solid(text: str) -> bool:
    """A figure in a cell of its own; a year or a date is not one."""
    return bool(text) and _is_num(text) and any(ch.isdigit() for ch in text) and not _DATEISH.search(text)


def _serial_column(col: list[str], c: int) -> bool:
    if not col:
        return False
    counted = [t for t in col if _COUNTER.match(t)]
    return bool(_SERIAL.match(col[0])) and len(counted) >= 0.4 * (len(col) - 1) or c == 0 and len(counted) >= 2 and len(counted) >= 0.6 * len(col)


def _figure_column(cells: list[str]) -> bool:
    said = [t for t in cells if t]
    return bool(said) and any(_solid(t) for t in said) and sum(_is_num(t) for t in said) >= 0.5 * len(said)


def _note_col(head: str, cells: list[str], columns: int) -> bool:
    return columns > 1 and bool(cells) and all(_NOTE.match(t) for t in cells) and bool(_NOTE_HEAD.search(head) or not head and all(len(t) < 6 and "," not in t for t in cells))


# ------------------------------------------------------------------ a table put together from its lines

def _loose(page: Page, lines: list[_Line], before: Table | None) -> list[Table]:
    out: list[Table] = []
    head: list[_Line] = []
    body: list[_Line] = []

    def close(end: int, tail: list[_Line]) -> None:
        nonlocal body, head
        while body and not body[-1].nums:       # lines after the last figures belong to what comes next
            tail.insert(0, body.pop())
        if body:
            t = _assemble(page, head, body, lines, out[-1] if out else before)
            if t:
                left = lines[end + 1:] + tail
                t.reaches_end = len(left) <= 6 and all(len(l.text) < 90 for l in left)
                out.append(t)
        head, body = tail, []

    for i, l in enumerate(lines):
        if _figures(l) and not (body and _new_heading(l)) or body and _tail_of(l, body[-1]):
            body.append(l)
            continue
        if body:
            zone = min(b.cells[b.nums[0]][0] for b in body if b.nums)
            if all(c[1] <= zone + 4 for c in l.cells) and not _new_heading(l):
                body.append(_Line(l.y, l.cells, []))
                continue
            close(i, [l])
            continue
        if len(l.text) > 110 and not unit_in(l.text):
            head = []
            continue
        head.append(l)
    close(len(lines), [])
    return out


def _figures(l: _Line) -> bool:
    solid = [i for i in l.nums if any(ch.isdigit() for ch in l.cells[i][2])]
    if not l.nums or (not solid and len(l.nums) < 2):
        return False
    first = l.nums[0]
    return len(l.nums) >= 2 or first > 0 and any(ch.isalpha() for c in l.cells[:first] for ch in c[2])


def _tail_of(l: _Line, above: _Line) -> bool:
    """"***676.9" with its last digit on the next line."""
    return len(l.cells) == 1 == len(l.nums) and bool(re.fullmatch(r"\d{1,2}", l.cells[0][2])) and any(
        re.search(r"\.\d?$|,\d{0,2}$", above.cells[i][2]) and abs(above.cells[i][0] - l.cells[0][0]) < 0.6 * (above.cells[i][1] - above.cells[i][0]) for i in above.nums)


def _new_heading(l: _Line) -> bool:
    """A row of column headings: it names periods and holds no amounts."""
    named = sum(periods.is_heading(c[2]) for c in l.cells if not _is_num(c[2]))
    return named >= 2 and not any("," in l.cells[i][2] or "." in l.cells[i][2] for i in l.nums)


# ------------------------------------------------------------------ rows and columns

def _assemble(page: Page, head: list[_Line], body: list[_Line], lines: list[_Line], before: Table | None) -> Table | None:
    figs = [l for l in body if l.nums]
    counts = Counter(len(l.nums) for l in figs)
    n = max(counts, key=lambda k: (counts[k], k))
    full = [l for l in figs if len(l.nums) == n]
    drop = _note_column(full, head, n)
    use = [[l.nums[j] for j in range(n) if j != drop] for l in full]
    n -= drop is not None
    if n < 1:
        return None
    column = [[l.cells[idx[j]] for l, idx in zip(full, use)] for j in range(n)]
    lefts, rights = [min(c[0] for c in col) for col in column], [median(c[1] for c in col) for col in column]
    centres = [median((c[0] + c[1]) / 2 for c in col) for col in column]
    notes_x = min((l.cells[l.nums[drop]][0] for l in full), default=None) if drop is not None else None
    over_notes = [c for l in head[-10:] for c in l.cells if len(c[2]) <= 16 and _NOTE_HEAD.search(c[2])]

    rows: list[tuple[_Line, list[Cell], list[str | None]]] = []
    for l in body:
        cells: list[str | None] = [None] * n
        taken: set[int] = set()
        if l.nums:
            mine = [i for i in l.nums if notes_x is None or l.cells[i][0] > notes_x + 1 or not _NOTE.match(l.cells[i][2])]
            if len(mine) == n:
                pairs = list(zip(range(n), mine))
            else:
                pairs = []
                for i in mine:
                    c = l.cells[i]
                    j = min(range(n), key=lambda j: min(abs(c[1] - rights[j]), abs((c[0] + c[1]) / 2 - centres[j])))
                    near = min(abs(c[1] - rights[j]), abs((c[0] + c[1]) / 2 - centres[j]))
                    if near < 0.6 * (rights[j] - lefts[j] + 12) and j not in {p[0] for p in pairs}:
                        pairs.append((j, i))
            for j, i in pairs:
                cells[j] = l.cells[i][2]
                taken.add(i)
            for i, c in enumerate(l.cells):                 # "Bonus" where the others have a price
                if i not in l.nums and c[0] >= lefts[0]:
                    j = min(range(n), key=lambda j: abs((c[0] + c[1]) / 2 - centres[j]))
                    if cells[j] is None:
                        cells[j] = c[2]
                        taken.add(i)
            first = min((l.cells[i][0] for _, i in pairs), default=lefts[0])
        else:
            first = lefts[0]
        label = [c for i, c in enumerate(l.cells) if i not in taken and c[0] < first
                 and not (len(l.cells) > 1 and i > 0 and _NOTE.match(c[2]) and (drop is not None or i == len(l.cells) - len(taken) - 1))
                 and not (i > 0 and len(c[2]) <= 8 and any(h[0] - 12 < (c[0] + c[1]) / 2 < h[1] + 12 for h in over_notes))]
        rows.append((l, label, cells))
    if not any(label for _, label, cells in rows if any(cells)):
        return None

    title, lead, heads, apart, unit = _headings(head, _zones(column, rows), lefts, rows)
    t = Table(page.number, title, lead, heads, unit or _unit_above(lines, body[0]), _join(rows), [], apart, title)
    if before and len(before.heads) == n and not any(period_of(t)) and (not any(heads) or before.page != t.page and any(period_of(before))):
        t.heads, t.apart, t.title, t.lead, t.continued = before.heads, before.apart, before.title, before.lead, True
        t.unit = unit or before.unit
    return t


def period_of(t: Table) -> list[periods.Period | None]:
    """The period of each column. A column whose heading could mean two periods has none: an amount
    put against the wrong year is worse than one left out."""
    found = [periods.parse(h, t.title) or periods.parse(a, t.title) for h, a in zip(t.heads, t.apart or t.heads)]
    if len(t.heads) == 1 and not found[0]:
        found = [periods.parse(t.title)]
    amounts = [j for j in range(len(t.heads)) if not _percent_column(t, j)]
    named = [found[j] for j in amounts if found[j]]
    ends = [p.end for p in named]
    if len(set(named)) != len(named) or ends not in (sorted(ends), sorted(ends, reverse=True)) or 2 * len(named) < len(amounts):
        return [None] * len(found)
    return [p if j in amounts else None for j, p in enumerate(found)]


def _percent_column(t: Table, j: int) -> bool:
    cells = [r.cells[j] for r in t.rows if r.cells[j] and any(c.isdigit() for c in r.cells[j])]
    return bool(cells) and sum("%" in c for c in cells) > 0.6 * len(cells) or "%" in t.heads[j] and not unit_in(t.heads[j])


def _note_column(full: list[_Line], head: list[_Line], n: int) -> int | None:
    """The first column of figures when it holds note numbers: 3, 2.14, 26(b)."""
    if n < 2:
        return None
    col = [l.cells[l.nums[0]] for l in full]
    solid = [c for c in col if any(ch.isdigit() for ch in c[2])]
    if not solid or not all(_NOTE.match(c[2]) for c in solid):
        return None
    left, right = min(c[0] for c in col), max(c[1] for c in col)
    named = any(_NOTE_HEAD.search(c[2]) and c[0] < right + 12 and c[1] > left - 12 for l in head[-10:] for c in l.cells)
    rest = [l.cells[i][2] for l in full for i in l.nums[1:]]
    return 0 if named or (len(solid) > 2 and sum("," in r or "." in r for r in rest) > 0.6 * len(rest)
                          and not any("." in c[2] and len(c[2].split(".")[1]) == 2 and len(c[2]) > 4 for c in solid)) else None


def _zones(column: list[list[Cell]], rows) -> list[tuple[float, float]]:
    """The strip of the page that belongs to each column, seen from how its figures are lined up."""
    n = len(column)
    lefts, rights = [[c[0] for c in col] for col in column], [[c[1] for c in col] for col in column]
    by_left, by_right = sum(map(pstdev, lefts)), sum(map(pstdev, rights))
    label_right = max((c[1] for _, label, cells in rows if any(cells) for c in label), default=0)
    start = min(min(lefts[0]), label_right + 2) if label_right else min(lefts[0])
    if by_left < 0.5 * by_right:
        cuts = [median(lefts[j]) - 4 for j in range(1, n)]
        start = min(start, median(lefts[0]) - 4)
    elif by_right < 0.5 * by_left:
        cuts = [median(rights[j]) + 3 for j in range(n - 1)]
    else:
        cuts = [(max(rights[j]) + min(lefts[j + 1])) / 2 for j in range(n - 1)]
        if any(b <= a for a, b in zip(cuts, cuts[1:])):
            cuts = [median(rights[j]) + 3 for j in range(n - 1)]
    return list(zip([start, *cuts], [*cuts, max(max(r) for r in rights) + 40]))


def _headings(head, zones, lefts, rows) -> tuple[str, str, list[str], list[str], str | None]:
    n, start = len(zones), zones[0][0]
    label_left = min((label[0][0] for _, label, _ in rows if label), default=0)
    heads: list[list[str]] = [[] for _ in range(n)]
    apart: list[list[str]] = [[] for _ in range(n)]
    title: list[str] = []
    lead: list[str] = []
    unit = None
    for l in head[-22:]:
        unit = unit_in(l.text) or unit
        cells = [c for c in l.cells if not (unit_in(c[2]) not in (None, "rupee") and len(c[2]) < 32 and not periods.is_heading(c[2]))]
        if len(l.cells) == 1 and (l.cells[0][0] < min(start, label_left + 60) and l.cells[0][1] > lefts[0] or len(l.cells[0][2]) > 60):
            title.append(l.cells[0][2])
            continue
        over = [c for c in cells if (c[0] + c[1]) / 2 > start or c[1] > lefts[0] and c[0] > label_left + 60]
        if len(over) == n and all(_overlap(c, z) > 0 for c, z in zip(over, zones)):
            for j, c in enumerate(over):
                heads[j].append(c[2])
                apart[j].append(c[2])
        else:
            for c in over:
                under = [j for j, z in enumerate(zones) if _overlap(c, z) > 0.45 * (z[1] - z[0])]
                if not under:
                    under = [max(range(n), key=lambda j: _overlap(c, zones[j]) if _overlap(c, zones[j]) > 0 else -abs((c[0] + c[1]) / 2 - zones[j][1]))]
                each = _one_each(c[2], len(under))
                for k, j in enumerate(under):
                    heads[j].append(each[k] if each else c[2])
                for j, words in _share(c, zones, under, each):
                    apart[j].append(words)
        left = [c[2] for c in cells if c not in over]
        (lead if over else title).extend(left)
    texts = [" ".join(h) for h in heads]
    for h in texts:
        unit = unit or unit_in(h)
    return " ".join(title), " ".join(lead), texts, [" ".join(h) for h in apart], unit


def _overlap(c: Cell, z: tuple[float, float]) -> float:
    return min(c[1], z[1]) - max(c[0], z[0])


def _share(c: Cell, zones, under: list[int], each: list[str] | None) -> list[tuple[int, str]]:
    """"Actions by Disciplinary" printed over two columns: cut at the space nearest to the line between them."""
    if len(under) < 2 or each:
        return [(j, each[k] if each else c[2]) for k, j in enumerate(under)]
    wide = (c[1] - c[0]) / max(1, len(c[2]))
    out, at = [], 0
    for j in under[:-1]:
        want = (zones[j][1] - c[0]) / wide
        spaces = [i for i, ch in enumerate(c[2]) if ch == " " and i > at]
        cut = min(spaces, key=lambda i: abs(i - want), default=len(c[2]))
        out.append((j, c[2][at:cut].strip()))
        at = cut
    return [(j, w) for j, w in [*out, (under[-1], c[2][at:].strip())] if w]


def _one_each(text: str, n: int) -> list[str] | None:
    """"31/01/2026 31/03/2025 31/03/2024", printed as one piece over three columns."""
    for found in ([text[a:b] for a, b, _ in periods.dates(text)], re.findall(r"\b20\d\d\b", text), periods.MONTH_DAY.findall(text)):
        if len(found) == n > 1:
            return found
    words = text.split()                                    # "For the FY For the FY For the FY"
    starts = [i for i, w in enumerate(words) if w.lower() == words[0].lower()]
    return [" ".join(words[a:b]) for a, b in zip(starts, starts[1:] + [None])] if len(starts) == n > 1 else None


def _unit_above(lines: list[_Line], first: _Line) -> str | None:
    """Stated once at the top of the statement: "(All amounts in Rs. Lakhs unless otherwise stated)"."""
    for l in reversed([l for l in lines if l.y < first.y][-40:]):
        if len(l.text) < 130 and not _figures(l) and (u := unit_in(l.text)):
            return u
    return None


def _rest_of(above: list[str | None], below: list[str | None]) -> list[str | None] | None:
    """The rest of cells that broke over two lines, or None when the lower line is a row of its own."""
    out = list(above)
    for j, (a, b) in enumerate(zip(above, below)):
        if b is None:
            continue
        if a and re.fullmatch(r"up\s?to", a, re.I):
            out[j] = f"{a} {b}"
        elif a and re.fullmatch(r"\d{1,2}", b) and re.search(r"\.\d?$|,\d{0,2}$", a):
            out[j] = a + b
        else:
            return None
    return out if out != above else None


def _join(rows) -> list[Row]:
    """Labels that wrap over two or three lines, put back into one."""
    ends = [label[-1][1] for _, label, _ in rows if label]
    limit = max(ends) if ends else 0
    ys = [l.y for l, _, cells in rows if any(cells)]
    steps = sorted(b - a for a, b in zip(ys, ys[1:]) if b > a)
    normal = steps[len(steps) // 4] if steps else 0
    lined = [l.y for l, label, _ in rows if label]
    gaps = sorted(b - a for a, b in zip(lined, lined[1:]) if b > a)
    tight = gaps[len(gaps) // 5] if gaps else 0             # from one line of a wrapped label to the next
    out: list[dict] = []
    for l, label, cells in rows:
        text, fig = " ".join(c[2] for c in label), any(cells)
        if not fig and _MARK.match(text):
            continue
        prev = out[-1] if out else None
        near = prev is not None and l.y - prev["y"] <= 1.15 * tight
        if near and not label and fig and not prev["fig"] and prev["text"]:
            prev.update(cells=cells, fig=True, quote=prev["quote"] + "\n" + l.text, y=l.y)
            continue
        if near and fig and prev["fig"] and (more := _rest_of(prev["cells"], cells)):
            prev.update(cells=more, quote=prev["quote"] + "\n" + l.text, y=l.y, text=f"{prev['text']} {text}".strip(), x1=label[-1][1] if label else prev["x1"])
            continue
        if prev and label and prev["text"] and not (fig and prev["fig"]) and not _ENUM.match(text) and not prev["text"].endswith(":"):
            word = (label[0][1] - label[0][0]) * len(label[0][2].split(" ")[0]) / max(1, len(label[0][2]))
            full = prev["x1"] + word + 2 > limit
            closer = l.y - prev["y"] < 0.95 * normal and l.y - prev["y"] < 1.12 * tight
            lower, open_ = text[0].islower() or text[0] in "/&(", bool(_OPEN.search(prev["text"])) or prev["text"].count("(") > prev["text"].count(")")
            if (lower or open_) and (full or closer) or full and closer or lower and near:
                prev["text"] += ("" if prev["text"].endswith("-") and lower else " ") + text
                prev["quote"] += "\n" + l.text
                prev["y"], prev["x1"] = l.y, label[-1][1]
                if fig:
                    prev["cells"], prev["fig"] = cells, True
                continue
        out.append({"text": text, "cells": cells, "fig": fig, "quote": l.text, "y": l.y, "x1": label[-1][1] if label else 0,
                    "x0": label[0][0] if label else 0, "parts": [c[2] for c in label]})
    return [Row(r["text"], r["cells"], r["quote"], r["parts"], round(r["x0"], 1)) for r in out if r["text"]]
