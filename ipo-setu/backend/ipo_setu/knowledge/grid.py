"""Tables drawn with borders, read cell by cell.

Most tables in an offer document are ruled: Word draws a hairline round every cell. Those lines
say exactly which words belong together. Without them a label that wraps over three lines, a
heading printed one word above the other in a narrow column, or "676.9" with its last digit on
the next line can only be guessed at.
"""
from __future__ import annotations

import json
import re
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

Rule = tuple[float, float, float]           # across: (y, x0, x1); down: (x, y0, y1)
NEAR = 3.0                                  # points between lines that are meant to meet


@dataclass
class GridCell:
    row: int
    col: int
    row_end: int                            # one past the last row it covers
    col_end: int
    text: str = ""
    bold: bool = False


@dataclass
class Grid:
    top: float
    bottom: float
    rows: int
    cols: int
    cells: list[GridCell] = field(default_factory=list)
    ys: list[float] = field(default_factory=list)       # where its lines are
    xs: list[float] = field(default_factory=list)

    def box(self, c: GridCell) -> tuple[float, float, float, float]:
        return self.xs[c.col], self.ys[c.row], self.xs[c.col_end], self.ys[c.row_end]

    def lines(self) -> list[list[GridCell]]:
        """The cells that begin on each row, left to right."""
        out: list[list[GridCell]] = [[] for _ in range(self.rows)]
        for c in self.cells:
            out[c.row].append(c)
        return [sorted(r, key=lambda c: c.col) for r in out]

    def as_dict(self) -> dict:
        return {"rows": self.rows, "cols": self.cols,
                "cells": [[c.row, c.col, c.row_end, c.col_end, c.text] for c in self.cells if c.text]}


def find(chars: list, across: list[Rule], down: list[Rule], line) -> tuple[list[Grid], set[int]]:
    """The ruled tables of a page and the ids of the characters inside them.

    ``chars`` are ``pdftext.Char``; ``line`` turns the characters of one baseline into a text line."""
    grids: list[Grid] = []
    used: set[int] = set()
    for hs, vs in _groups(_merged(across), _merged(down)):
        ys, xs = _edges([h[0] for h in hs]), _edges([v[0] for v in vs])
        ys = _edges([*ys, *_stops(ys, vs)])
        if len(ys) < 3 or len(xs) < 3 or len(ys) * len(xs) > 9000:
            continue
        inside = [c for c in chars if xs[0] - 1 < (c.x0 + c.x1) / 2 < xs[-1] + 1 and ys[0] - 1 < c.y - 0.3 * c.size < ys[-1] + 1]
        g = _fill(hs, vs, ys, xs, inside, line) if inside else None
        if g:
            grids.append(g)
            used.update(id(c) for c in inside)
    return sorted(grids, key=lambda g: g.top), used


def _edges(at: list[float]) -> list[float]:
    out: list[float] = []
    for v in sorted(at):
        if not out or v - out[-1] > 2.5:
            out.append(v)
    return out


def _stops(ys: list[float], down: list[Rule]) -> list[float]:
    """Where two upright lines or more stop inside the table and none across is seen: a scan has lost it."""
    ends = sorted(end for _, y0, y1 in down for end in (y0, y1) if ys and ys[0] < end < ys[-1] and all(abs(end - y) > 2 * NEAR for y in ys))
    return [a for a, b in zip(ends, ends[1:]) if b - a <= 1.5]


def _merged(rules: list[Rule]) -> list[Rule]:
    """Word draws a border cell by cell: join the pieces that lie on one line."""
    lanes: dict[float, list[list[float]]] = {}
    keys: list[float] = []
    for at, a, b in sorted(rules):
        if not keys or at - keys[-1] > 1.6:
            keys.append(at)
            lanes[at] = []
        lanes[keys[-1]].append([a, b])
    out = []
    for at, spans in lanes.items():
        spans.sort()
        joined = [spans[0]]
        for a, b in spans[1:]:
            if a - joined[-1][1] <= NEAR:
                joined[-1][1] = max(joined[-1][1], b)
            else:
                joined.append([a, b])
        out += [(at, a, b) for a, b in joined]
    return out


def _groups(hs: list[Rule], vs: list[Rule]) -> list[tuple[list[Rule], list[Rule]]]:
    """Lines that touch belong to one table."""
    parent = list(range(len(hs) + len(vs)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, (y, x0, x1) in enumerate(hs):
        for j, (x, y0, y1) in enumerate(vs):
            if x0 - NEAR <= x <= x1 + NEAR and y0 - NEAR <= y <= y1 + NEAR:
                parent[root(i)] = root(len(hs) + j)
    out: dict[int, tuple[list, list]] = defaultdict(lambda: ([], []))
    for i, h in enumerate(hs):
        out[root(i)][0].append(h)
    for j, v in enumerate(vs):
        out[root(len(hs) + j)][1].append(v)
    return [g for g in out.values() if len(g[0]) > 1 and len(g[1]) > 1]


def _covers(rules: list[Rule], at: float, a: float, b: float) -> bool:
    """Whether a line runs along ``at`` for the whole stretch from a to b, give or take a corner."""
    slack = min(NEAR, 0.2 * (b - a))
    return any(abs(r[0] - at) <= 2.5 and r[1] <= a + slack and r[2] >= b - slack for r in rules)


Spot = tuple[int, int]                      # row, column


def _shapes(rows: int, cols: int, right: set[Spot], below: set[Spot]) -> dict[Spot, list[Spot]]:
    """The squares that form one cell because no line parts them, by the last of them. ``right`` and ``below``
    hold the squares with a line on that side."""
    parent = {(r, c): (r, c) for r in range(rows) for c in range(cols)}

    def root(s: Spot) -> Spot:
        while parent[s] != s:
            parent[s] = parent[parent[s]]
            s = parent[s]
        return s
    for r, c in list(parent):
        if c + 1 < cols and (r, c) not in right:
            parent[root((r, c))] = root((r, c + 1))
        if r + 1 < rows and (r, c) not in below:
            parent[root((r, c))] = root((r + 1, c))
    out: dict[Spot, list[Spot]] = defaultdict(list)
    for s in parent:
        out[root(s)].append(s)
    return out


def _mended(rows: int, cols: int, right: set[Spot], below: set[Spot]) -> dict[Spot, list[Spot]]:
    """``_shapes``, with the lines a scan has lost put back. A cell is a rectangle with no line inside it. If a faint
    line under the last row of figures is missing, that row runs into the note below it, and the lines between its
    figures end up inside one "cell": so where those lines stop, a line must have been."""
    for _ in range(6):
        shapes = _shapes(rows, cols, right, below)
        lost = False
        for at in shapes.values():
            if len(at) < 3:
                continue
            here = set(at)
            upright = {s for s in here & right if (s[0], s[1] + 1) in here}
            level = {s for s in here & below if (s[0] + 1, s[1]) in here}
            if upright:
                inside = {r: {c for q, c in upright if q == r} for r, _ in here}
                add = {s for s in here - below if (s[0] + 1, s[1]) in here and inside[s[0]] != inside[s[0] + 1]}
                below |= add
                lost = lost or bool(add)
            elif level:
                inside = {c: {r for r, q in level if q == c} for _, c in here}
                add = {s for s in here - right if (s[0], s[1] + 1) in here and inside[s[1]] != inside[s[1] + 1]}
                right |= add
                lost = lost or bool(add)
        if not lost:
            break
    return shapes


def _fill(hs, vs, ys, xs, chars, line) -> Grid | None:
    rows, cols = len(ys) - 1, len(xs) - 1
    right = {(r, c) for r in range(rows) for c in range(cols - 1) if _covers(vs, xs[c + 1], ys[r], ys[r + 1])}
    below = {(r, c) for r in range(rows - 1) for c in range(cols) if _covers(hs, ys[r + 1], xs[c], xs[c + 1])}
    spots = _mended(rows, cols, right, below)
    owner = {s: k for k, at in spots.items() for s in at}
    held: dict[Spot, list] = defaultdict(list)
    for ch in chars:
        r = min(rows - 1, max(0, bisect_right(ys, ch.y - 0.3 * ch.size) - 1))
        c = min(cols - 1, max(0, bisect_right(xs, (ch.x0 + ch.x1) / 2) - 1))
        held[owner[r, c]].append(ch)

    out, broken, counted = [], 0, 0
    printed = {k: [line(r) for r in _baselines(cs)] for k, cs in held.items()}
    nearby: set[str] = set()                # whole words only: the ends of a line may be broken ones
    for lines in printed.values():
        for l in lines:
            words = re.findall(r"[^\W\d_]+", l.text.lower())
            nearby.update(words if len(lines) == 1 else words[1:-1])
    for k, at in spots.items():
        r0, c0 = min(r for r, _ in at), min(c for _, c in at)
        cell = GridCell(r0, c0, max(r for r, _ in at) + 1, max(c for _, c in at) + 1)
        if lines := printed.get(k):
            texts = [" ".join(t for _, _, t in l.cells) for l in lines]
            room = xs[cell.col_end] - max(1.0, min(l.x0 for l in lines) - xs[c0])
            cell.text = _wrapped(texts, [l.x1 + 0.6 * l.size > room for l in lines], nearby)
            cell.bold = all(l.bold for l in lines)
            figures = [t for t in texts if re.fullmatch(r"\(?[₹\s]*\d[\d,]*(?:\.\d+)?\)?%?", t)]
            counted += bool(figures)
            broken += len(figures) > 1 and " " in cell.text
        out.append(cell)
    if not any(c.text for c in out) or counted and broken > 0.2 * counted or max(c.col_end - c.col for c in out if c.text) == cols and rows < 3:
        return None         # columns ruled but rows not: several rows would be read as one
    filled = sum(bool(c.text) for c in out)
    if filled < 4 or max(len(c.text) for c in out) > 0.8 * sum(len(c.text) for c in out):
        return None         # a box drawn round ordinary text
    return Grid(ys[0], ys[-1], rows, cols, out, ys, xs)


def _baselines(chars: list) -> list[list]:
    rows: list[list] = []
    for c in sorted(chars, key=lambda c: c.y):
        if rows and abs(c.y - rows[-1][0].y) <= max(1.6, 0.18 * c.size):
            rows[-1].append(c)
        else:
            rows.append([c])
    # a raised footnote number or the "st" of "31st" is not a line of its own
    out: list[list] = []
    for r in rows:
        if out and r[0].y - out[-1][0].y < 0.55 * max(r[0].size, out[-1][0].size):
            out[-1] += r
        else:
            out.append(r)
    return out


def _wrapped(texts: list[str], full: list[bool], nearby: set[str]) -> str:
    """The lines of a cell as one text. A column too narrow for its words breaks them anywhere:
    "Proceedin / gs", "1,00,72,58 / 1". Such a break is mended when the line had no room for one more letter."""
    out = texts[0]
    for t, no_room in zip(texts[1:], full):
        a, b = re.search(r"[^\W\d_]+$", out), re.match(r"[^\W\d_]+", t)
        glue = False
        if no_room and a and b and b.group(0).islower():
            whole = (a.group(0) + b.group(0)).lower()
            glue = whole in nearby or whole in _words() or not (_known(a.group(0), nearby) or _known(b.group(0), nearby))
        elif no_room and re.search(r"\d[\d,]*(?:\.\d*)?$|\d,$", out) and re.match(r"[\d,.]+[)%]?$", t):
            glue = bool(re.fullmatch(r"\D{0,5}(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?\D{0,2}", out + t))
        elif no_room and re.search(r"[\w.-]*[@/][\w./-]*$", out) and re.match(r"[\w.-]+$", t):
            glue = True                     # an e-mail address or a case number
        out += ("" if glue or out.endswith("-") and b else " ") + t
    return out


def _known(word: str, nearby: set[str]) -> bool:
    return word.lower() in nearby or word.lower() in _words()


@lru_cache(maxsize=1)
def _words() -> frozenset[str]:
    """Words of the regulations, as a small dictionary of the language offer documents are written in."""
    found: set[str] = set()
    for p in (Path(__file__).resolve().parents[2] / "data" / "law").glob("*.jsonl"):
        with open(p, encoding="utf-8") as f:
            for row in f:
                found.update(re.findall(r"[a-z]{3,}", json.loads(row).get("text", "").lower()))
    return frozenset(found)
