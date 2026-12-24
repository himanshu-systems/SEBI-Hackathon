"""Tables in plain text: pasted out of a PDF or a mail, or printed to a file by accounting software.

Cells are told apart by tabs, by wide gaps, or, when both were lost in pasting, by the run of figures at
the end of each line. Each cell gets a place on an imaginary page, so ``intake.tables`` reads it the way
it reads a printed table. A line with fewer figures than there are columns is left as text: which
period its figure belongs to can no longer be known.
"""
from __future__ import annotations

import re
from collections import Counter

from .textnorm import ascii_digits, clean

_PIECE = re.compile(r"\S+(?: \S+)*")
_FIGURE = re.compile(r"^[*#^]?(?:₹|rs\.?)?[(\-–−]?(?:₹|rs\.?)?(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?%?\)?%?[*#^]?$|^(?:[-–—−]{1,2}|nil|n\.?a\.?|\[?●\]?)$", re.I)
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_WHEN = re.compile(rf"(?:(?:as\s+(?:at|on)|(?:for\s+(?:the\s+)?)?(?:financial\s+|fiscal\s+)?(?:year|period|quarter|half[- ]year|(?:\w+\s+)?months?)\s+ended(?:\s+on)?|f\.?y\.?|fiscal)\s*)?"
                   rf"(?:(?:\d{{1,2}}(?:st|nd|rd|th)?\s+)?{_MONTH},?\s*(?:\d{{1,2}}(?:st|nd|rd|th)?\s*,?\s*)?20\d\d|\d{{1,2}}[./-]\d{{1,2}}[./-](?:20)?\d\d|20\d\d\s?[-–]\s?(?:20)?\d\d|(?<!\d)20\d\d(?!\d))", re.I)
_WIDE, _SLOT, _EDGE = 6.0, 90.0, 1000.0             # points for a character and for a column, and the right margin

Cells = list[list]                                  # [left, right, text]


def figure(t: str) -> bool:
    return bool(_FIGURE.match(ascii_digits(t).strip()))


def _pieces(line: str) -> Cells:
    line = line.replace("\u00a0", " ").rstrip()
    return [[m.start() * _WIDE, m.end() * _WIDE, clean(m.group())] for m in _PIECE.finditer(line)]


def _tail(line: str) -> tuple[str, list[str]]:
    """"Revenue from operations 21 10,064.84 6,070.89" -> its label, and the figures it ends with."""
    words = clean(line).split(" ")
    k = len(words)
    while k and figure(words[k - 1]):
        k -= 1
    return " ".join(words[:k]), words[k:]


def tabular(line: str) -> bool:
    """A line with a label and figures set apart from it."""
    if "\t" in line.strip():
        return any(figure(c) for c in line.split("\t")[1:])
    if any(figure(c[2]) for c in _pieces(line)[1:]):
        return True
    label, tail = _tail(line)
    return bool(label) and len(tail) >= 2 and any(re.search(r"[,.]\d", t) for t in tail)


def together(above: str, below: str) -> bool:
    """Two lines of one table with an empty line between them, as Word and PDF viewers paste them."""
    table = [tabular(l) or len(_WHEN.findall(l)) >= 2 and len(l) < 200 for l in (above, below)]
    return all(t or len(l.strip()) < 60 and not l.rstrip().endswith((".", ":")) for t, l in zip(table, (above, below))) and any(table)


def columns(lines: list[str]) -> list[Cells | dict] | None:
    """What stands on each line, or None when these lines are prose. Lines cut by tabs come as one table with known cells."""
    figures = sum(map(tabular, lines))
    if figures and sum("\t" in l.strip() for l in lines) >= 2:
        return _by_tab(lines)
    if figures < 2:
        return None
    if sum(any(figure(c[2]) for c in _pieces(l)[1:]) for l in lines) >= 2:
        return [_pieces(l) for l in lines]
    return _by_count(lines)


def _by_tab(lines: list[str]) -> list[Cells | dict]:
    out: list[Cells | dict] = []
    for l in lines:
        cells = [clean(c).replace(" | ", " / ") for c in l.strip("\r\n").split("\t")]
        if sum(map(bool, cells)) < 2 and not (out and isinstance(out[-1], dict)):
            out.append([[0.0, _WIDE * len(l), clean(l)]])
            continue
        if not (out and isinstance(out[-1], dict)):
            out.append({"rows": 0, "cols": 0, "cells": []})
        g = out[-1]
        g["cells"] += [[g["rows"], j, g["rows"] + 1, j + 1, c] for j, c in enumerate(cells) if c]
        g["rows"], g["cols"] = g["rows"] + 1, max(g["cols"], len(cells))
    return out


def _by_count(lines: list[str]) -> list[Cells]:
    tails = [_tail(l) for l in lines]
    heads = [[m.group() for m in _WHEN.finditer(clean(l))] if not (label and len(t) >= 2 and any("," in x or "." in x for x in t)) else [] for l, (label, t) in zip(lines, tails)]
    named = next((len(h) for h in heads if len(h) >= 2), 0)
    counts = Counter(len(t) for label, t in tails if label and len(t) >= 2)
    n = named or max(counts, key=lambda k: (counts[k], -k), default=0)
    out = []
    for l, (label, figs), head in zip(lines, tails, heads):
        whole = clean(l)
        cells = head if len(head) == n else figs if label and (len(figs) == n or len(figs) == n + 1 and re.fullmatch(r"\d{1,2}", figs[0])) else []
        if not cells:
            out.append([[0.0, _WIDE * len(whole), whole]])
            continue
        lead = whole[:whole.find(head[0])].strip() if cells is head else label
        first = _EDGE - _SLOT * len(cells)
        row = [[0.0, min(_WIDE * len(lead), first - 20), lead]] if lead else []
        for j, c in enumerate(cells):
            right = _EDGE - _SLOT * (len(cells) - 1 - j)
            row.append([right - min(_WIDE * len(c), _SLOT - 14), right, c])
        out.append(row)
    return out
