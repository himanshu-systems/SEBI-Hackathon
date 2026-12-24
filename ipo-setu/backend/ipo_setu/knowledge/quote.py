"""Pick the words that answer, and check words somebody else picked.

Showing a whole regulation for a one-clause question is no answer, and showing one clause without
"Provided that…" is a wrong one. So an excerpt always brings along the line that introduces it and
the provisos that limit it. Excerpts are positions in the source text, never copies, so what is
shown as quoted cannot drift from the source.
"""
from __future__ import annotations

import re

from .. import figures
from . import claims
from . import query as Q
from .chunker import _SENTENCE
from .rank import is_column_word
from .textnorm import fold

SHORT = 1000                    # a provision up to this long is quoted whole
_LIMITS = re.compile(r"^\W*(?:Provided\b|Explanation\b|Note\b)")
_OPENS = re.compile(r"(?:[:–—-]|\bthat|\bhereunder)\s*$")
_STEP = re.compile(r"^\(?([a-z]{1,2}|[ivxl]{1,5}|\d{1,2})\)")
Spans = list[list[int]]


def lines(text: str) -> list[tuple[int, int]]:
    out, at = [], 0
    for line in text.split("\n"):
        if line.strip():
            out.append((at, at + len(line)))
        at += len(line) + 1
    return out


def excerpt(text: str, spans: Spans) -> str:
    return " … ".join(text[a:b].strip() for a, b in spans)


def from_provision(text: str, ref: str, q: Q.Query) -> Spans:
    """The clause that ``ref`` names, or the lines that answer the question."""
    rows = lines(text)
    if len(rows) == 1:
        return _sentences(text, rows[0], q)
    keep = _clause(text, rows, ref)
    if not keep:
        if len(text) <= SHORT:
            return [[0, len(text)]]
        keep = set(_best([text[a:b] for a, b in rows], q))
    said = [text[a:b] for a, b in rows]
    first = min(keep)
    for i in range(first - 1, -1, -1):                  # "(1) An issuer … shall ensure that:", not the clause before
        if _OPENS.search(said[i]) and _level(said[i]) != _level(said[first]):
            keep.add(i)
            break
    i = max(keep) + 1
    while i < len(rows) and _LIMITS.match(said[i]):
        keep.add(i)
        i += 1
    for i in sorted(keep):                              # a line that opens a list brings the list
        if _OPENS.search(said[i]) and i >= first:
            j = i + 1
            while j < len(rows) and _level(said[j]) and _level(said[j]) != _level(said[i]):
                keep.add(j)
                j += 1
    return _merge([rows[i] for i in sorted(keep)], text)


def _level(line: str) -> str:
    """The kind of marker a line starts with: (1), (a) or (i). An unmarked line has none."""
    m = _STEP.match(line)
    if not m:
        return ""
    return "digit" if m.group(1).isdigit() else "roman" if re.fullmatch(r"[ivx]+", m.group(1)) else "letter"


def _clause(text: str, rows, ref: str) -> set[int]:
    m = re.search(r"\(([a-z]{1,2})\)$", ref or "")
    if not m:
        return set()
    this, after = m.group(1), m.group(1)[:-1] + chr(ord(m.group(1)[-1]) + 1)

    def starts(i: int, letter: str) -> bool:
        return re.match(rf"\(?{letter}\)", text[slice(*rows[i])]) is not None
    at = next((i for i in range(len(rows)) if starts(i, this)), None)
    if at is None:
        return set()
    end = next((i for i in range(at + 1, len(rows)) if starts(i, after)), len(rows))
    return set(range(at, end))


def from_document(text: str, kind: str, q: Q.Query) -> Spans:
    """The rows of a table that answer, under their headings, or the sentences that do."""
    rows = lines(text)
    if kind != "table" or not any(" | " in text[a:b] for a, b in rows):
        if len(text) <= 350:
            return [[0, len(text)]]
        parts = [s for r in rows for s in _split(text, r)]
        return _merge([parts[i] for i in _best([text[a:b] for a, b in parts], q)[:4]], text)
    data = next((i for i, r in enumerate(rows) if _is_data(text[slice(*r)])), 0)
    head = rows[:min(data, 6)]
    body = rows[len(head):] or rows
    best = _best([text[a:b] for a, b in body], q, by_label=True)[:3]
    return _merge(sorted({*head, *(body[i] for i in best)}), text)


def _is_data(line: str) -> bool:
    cells = line.split(" | ")
    return len(cells) > 1 and re.search(r"[^\W\d_]{3}", cells[0]) is not None and any(
        re.match(r"^\W*\d[\d,]*(?:\.\d+)?\s*%?\W*$", c) and not re.fullmatch(r"\W*20\d\d\W*", c) for c in cells[1:])


def _sentences(text: str, row, q: Q.Query) -> Spans:
    if len(text) <= 700:
        return [[0, len(text)]]
    parts = _split(text, row)
    return _merge([parts[i] for i in _best([text[a:b] for a, b in parts], q)], text)


def _split(text: str, row) -> list[tuple[int, int]]:
    a, end = row
    out = []
    for m in _SENTENCE.finditer(text, a, end):
        if m.start() - a >= 40 and not re.search(r"\b(?:Rs|No|Nos|Mr|Ms|Mrs|Dr|Ltd|Pvt|cent|viz|i\.e|e\.g|M/s|St)\.$", text[a:m.start()]):
            out.append((a, m.start()))
            a = m.end()
    return out + [(a, end)]


def _best(items: list[str], q: Q.Query, by_label: bool = False) -> list[int]:
    """Which lines say most about what was asked. A word found on every line tells them apart least."""
    folded = [fold(x) for x in items]
    units = [u for u in q.units if not is_column_word(u)] or q.units
    has = [[Q.present(u, f) for u in units] for f in folded]
    rarity = [1 / (1 + sum(h[j] for h in has)) for j in range(len(units))]
    wants = {"duration": Q.HAS_DURATION, "amount": Q.HAS_AMOUNT}.get(q.expects)
    scores = []
    for f, item, h in zip(folded, items, has):
        s = sum(r for r, x in zip(rarity, h) if x)
        if by_label and s:
            label = item.split(" | ")[0]                    # the row named after the thing, not one that mentions it
            s += 0.5 * sum(r for r, u in zip(rarity, units) if Q.present(u, fold(label))) / (1 + 0.1 * len(label.split()))
        if wants and s and wants.search(f):
            s += 0.5 * max(rarity, default=0)
        scores.append(s)
    top = max(scores, default=0)
    if not top:
        return [0] if items else []
    return sorted((i for i, s in enumerate(scores) if s >= 0.7 * top), key=lambda i: -scores[i])


def _merge(spans, text: str) -> Spans:
    out: Spans = []
    for a, b in sorted(spans):
        if out and not text[out[-1][1]:a].strip():
            out[-1][1] = b
        else:
            out.append([a, b])
    return out


# ------------------------------------------------------------------ checking a quotation

_DOTS = re.compile(r"\s*(?:\[\s*(?:\.\.\.|…)\s*\]|\.\.\.|…)\s*")


def flat(text: str) -> str:
    """Compare what is said, not how it was laid out: table bars, line ends, quote styles."""
    return re.sub(r"[\s|<>‹›]+", " ", fold(text)).strip()


def parts(quotation: str) -> list[str]:
    return [p.strip(" \n\"'“”‘’") for p in _DOTS.split(quotation) if p.strip(" \n\"'“”‘’.")]


def is_verbatim(quotation: str, source: str) -> bool:
    """Every part of the quotation is in the source, word for word and in order."""
    hay, at = flat(source), 0
    got = [flat(p) for p in parts(quotation)]
    if not got or sum(map(len, got)) < 8:
        return False
    for p in got:
        found = hay.find(p, at)
        if found < 0:
            return False
        at = found + len(p)
    return True


def find(quotation: str, source: str) -> Spans:
    """Where the quotation is in the source text, for highlighting."""
    out: Spans = []
    for p in parts(quotation):
        words = [re.escape(w) for w in re.findall(r"\w+", p)]
        m = re.search(r"[\W_]*".join(words), source, re.I) if words else None
        if m:
            out.append([m.start(), m.end()])
    return _merge(out, source)


_REFERENCE = re.compile(r"\b(?:reg(?:ulation)?s?|rules?|schedules?|sections?|clauses?|forms?|parts?|items?|chapters?|pages?|"
                        r"विनियम|नियम|अनुसूची|धारा|નિયમ|વિનિયમ)\.?\s*(?:\d+[A-Z]{0,2}|[IVXL]+)(?:\s*\(\s*\w{1,4}\s*\))*", re.I)


_BOTH = re.compile(r"\b(?:the|these|those)\s+two\b(?=\s+(?:dates?|amounts?|limits?|figures?|values?|numbers?|events?|conditions?|options?)\b)", re.I)


def why_not(text: str, quotation: str, source: str, asked: str = "") -> str:
    """Why a written sentence may not be shown, or "". It must rest on real words and state no figure of its own."""
    if not is_verbatim(quotation, source):
        return "the quotation is not in the source"
    said = _BOTH.sub(" ", _REFERENCE.sub(" ", text))
    extra = figures.unsupported(said, quotation)
    if extra:
        # "Your issue of ₹60 crore is above ₹50 crore": the first figure is the reader's own. But a figure that
        # only the question states proves nothing by itself ("yes, the limit is 20%").
        backed = len(figures.figures(said)) > len(extra)
        extra = [f for f in extra if not backed or not figures.supported(f, figures.figures(asked), asked)]
    if extra:
        return f"it states {extra[0].text.strip()}, which its quotation does not"
    refs = {r.split("(")[0] for _, r in Q.references(text)}
    known = {r.split("(")[0] for _, r in Q.references(source)}
    if refs - known:
        return f"it cites {sorted(refs - known)[0]}, which is not the source it names"
    at = find(quotation, source)
    return claims.differs(said, quotation, " ".join(source[a:b] for a, b in lines(source) if any(a < y and x < b for x, y in at)))
