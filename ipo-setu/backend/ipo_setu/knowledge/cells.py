"""What stands over a figure in a table: the year of its column and the unit of the table.

"Revenue in fiscal 2025 was ₹10,064.84 lakh" rests on the row

    Revenue from operations | 8,717.08 | 10,064.84 | 6,070.89

and neither the year nor the lakh is in those words. They stand in the heading of the column and over the table.
Without them a right sentence would be refused, and one that takes last year's figure for this year's would pass.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .. import figures
from .rank import fiscal_years
from .textnorm import cells_of, fold

_AMOUNT = re.compile(r"[^\w]*\d[\d,]*(?:\.\d+)?[^\w]*")
_ONLY_YEAR = re.compile(r"\W*(?:19|20)\d\d(?:\s*[-–]\s*\d\d(?:\d\d)?)?\W*")
_IN_ORDER = re.compile(r"(?<![\w,.])(?:fy\s?'?(\d\d)|(20\d\d)(?:-(?:20)?(\d\d))?)(?![\w,])")
_WORDS = re.compile(r"(?!\W*(?:nil|not|none|n\.? ?a)\b)\D*[^\W\d_]{3}\D*$", re.I)       # "Loans from directors", but not "Nil"
_PART_OF_YEAR = re.compile(r"\b(?:april|may|june|july|august|september|october|november|december|january|february)\b|\bmonths?\b|\bperiod\b")


@dataclass(frozen=True)
class Row:
    cells: tuple[str, ...]
    heads: tuple[str, ...]          # what stands over each cell, "" where that is not certain
    unit: frozenset[str]            # what the lines over the table say its amounts are in: "1e5"

    def years(self, j: int, *, loose: bool = True) -> set[int]:
        return fiscal_years(fold(self.heads[j]), loose=loose)

    def units(self, j: int) -> frozenset[str]:
        return frozenset(figures.units_over(self.heads[j])) or self.unit


def _cells(line: str) -> list[str]:
    return [c.strip() for c in cells_of(line)]


def _is_data(cells: list[str]) -> bool:
    return any(_AMOUNT.fullmatch(c) and not _ONLY_YEAR.fullmatch(c) for c in cells[1:])


def rows(spans: list[list[int]], source: str) -> list[Row]:
    """The rows of tables that these places of the text touch."""
    out, at, lines = [], 0, source.split("\n")
    for i, line in enumerate(lines):
        cells = _cells(line)
        if len(cells) > 1 and _is_data(cells) and any(a < at + len(line) and at < b for a, b in spans):
            out.append(_under(lines, i, cells))
        at += len(line) + 1
    return out


def _under(lines: list[str], i: int, cells: list[str]) -> Row:
    n, heads, units, seen, plain = len(cells), [""] * len(cells), set(), False, 0
    for line in reversed(lines[:i]):
        over = _cells(line)
        if len(over) > 1:
            if _is_data(over):
                if seen:
                    break                                   # another table
                continue
            seen = True
            for j, k in _aligned(cells, over):
                heads[j] = f"{over[k]} {heads[j]}".strip()
        else:
            plain += seen
            if plain > 4:
                break
        units |= figures.units_over(line)
    return Row(tuple(cells), tuple(heads[:n]), frozenset(units))


def _aligned(cells: list[str], over: list[str]) -> list[tuple[int, int]]:
    """Which heading stands over which cell. In a table with borders and in a spreadsheet an empty cell keeps its place.
    Where columns are only told by their distance it leaves no trace, and a doubtful row is not matched at all."""
    n, m = len(cells), len(over)
    dated = [k for k, c in enumerate(over) if fiscal_years(fold(c), loose=True)]
    if "" in cells or "" in over:
        return [(k, k) for k in range(min(n, m)) if over[k]]
    if n < m:                                                   # a figure for every period, and the periods come last
        amounts = [j for j, c in enumerate(cells) if j and _AMOUNT.fullmatch(c)]
        return list(zip(amounts, dated)) if len(dated) == len(amounts) and dated == list(range(m - len(dated), m)) else []

    def fits(shift: int) -> bool:
        """No words stand under a year, and no figure under the head of the labels."""
        return not any(_WORDS.match(cells[k + shift]) for k in dated) and not (shift and 0 not in dated and _AMOUNT.fullmatch(cells[1]))
    if not dated:
        shifts = [n - m] if n - m < 2 else []
    else:                                                       # the label in two parts, or a last column without a head
        shifts = [s for s in {0, n - m} if n - m < 2 and fits(s)]
    return [(k + shifts[0], k) for k in range(m)] if len(shifts) == 1 else []


def check(said: str, quotation: str, spans: list[list[int]], source: str) -> tuple[str, str]:
    """(what the sentence says otherwise than the table, or "", what stands over the figures it uses)"""
    mine = [f for f in figures.figures(said)]
    asked, there = (fiscal_years(fold(t), loose=True) for t in (said, quotation))
    over: list[str] = []
    for row in rows(spans, source):
        used = [(f, js) for f in mine if (js := [j for j, c in enumerate(row.cells) if j and any(g.value == f.value for g in figures.figures(c))])]
        used = [(f, js) for f, js in used if not (f.value in asked and not f.unit)]
        if not used:
            continue
        columns = {j for _, js in used for j in js}
        under = set().union(*(row.years(j) for j in columns))
        others = set().union(*(row.years(j) for j in range(1, len(row.cells)) if j not in columns))
        for year in sorted(asked - there - under):
            if year in others and under:
                return f"it says {year}, and the figure it quotes stands under {_shown(under)}", ""
        for year in sorted(fiscal_years(fold(said)) & under):
            heads = [row.heads[j] for j in columns if year in row.years(j)]
            if heads and all(year not in fiscal_years(fold(h)) and _PART_OF_YEAR.search(fold(h)) for h in heads) and not _PART_OF_YEAR.search(fold(said)):
                return f"it says fiscal {year}, and the figure it quotes is for “{heads[0]}”", ""
        order = [int(m[1] or m[3] or m[2]) % 100 + 2000 for m in _IN_ORDER.finditer(fold(said))]
        if len(used) == len(order) > 1 and len(set(order)) == len(order):
            for (f, js), year in zip(used, order):
                if (own := set().union(*(row.years(j) for j in js))) and year not in own and year in under:
                    return f"it gives {f.text.strip()} for {year}, and that figure stands under {_shown(own)}", ""
        for f, js in used:
            units = set().union(*(row.units(j) for j in js))
            if f.unit.startswith("1e") and units and f.unit not in units and not any(g.unit for j in js for g in figures.figures(row.cells[j])):
                return f"it says {f.text.strip()}, and the table is in {_named(units)}", ""
            over += [row.heads[j] for j in js] + [f"(₹ in {_named({u})})" for u in units]
    return "", "\n".join(dict.fromkeys(over))


def _shown(years: set[int]) -> str:
    return " and ".join(map(str, sorted(years)))


def _named(units: set[str]) -> str:
    return " or ".join(figures.NAMES.get(u, u) for u in sorted(units))
