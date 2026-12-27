"""Pick the words that answer, and check words somebody else picked.

Showing a whole regulation for a one-clause question is no answer, and showing one clause without
"Provided that…" is a wrong one. So an excerpt always brings along the line that introduces it and
the provisos that limit it. Excerpts are positions in the source text, never copies, so what is
shown as quoted cannot drift from the source.
"""
from __future__ import annotations

import re

from .. import figures
from . import cells, claims
from . import query as Q
from .chunker import _SENTENCE, letters
from .rank import is_column_word, label_cells
from .refs import PROVISIONS, QUANTITY
from .textnorm import BEGINS, INDIAN, fold, is_row

SHORT = 1000                    # a provision up to this long is quoted whole
_LIMITS = re.compile(r"^\W*(?:Provided\b|Explanation\b|Note\b)")
_OPENS = re.compile(r"(?:[:–—-]|\bthat|\bhereunder)\s*$")
_STEP = re.compile(r"^\(?([a-z]{1,2}|[ivxl]{1,5}|\d{1,2})\)")
_NON = re.compile(r"\bnon[- ](?=\w)")
_SAYS = re.compile(r"\w")
Spans = list[list[int]]


def lines(text: str) -> list[tuple[int, int]]:
    """Where the lines are that say something: a row of dashes does not."""
    out, at = [], 0
    for line in text.split("\n"):
        if _SAYS.search(line):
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
        keep = set(best([text[a:b] for a, b in rows], q))
    said = [text[a:b] for a, b in rows]
    kinds = ["letter" if found else _level(line) for found, line in zip(letters(said), said)]
    chosen, look = sorted(keep), sorted(keep)
    while look:                                         # "(i)" goes with its "b) … shall be locked-in as follows:"
        i = _introduces(said, kinds, look.pop())
        if i >= 0 and i not in keep:
            keep.add(i)
            look.append(i)
    i = max(keep) + 1
    while i < len(rows) and _LIMITS.match(said[i]):
        chosen.append(i)
        i += 1
    keep |= set(chosen)
    for i in chosen:                                    # a line that opens a list brings the list
        if _OPENS.search(said[i]):
            j = i + 1
            while j < len(rows) and kinds[j] and kinds[j] != kinds[i]:
                keep.add(j)
                j += 1
    return _merge([rows[i] for i in sorted(keep)], text)


def _introduces(said: list[str], kinds: list[str], item: int) -> int:
    """The line that opens the list in which this item stands, or -1. For "(2)" that is not "(1)(b) … as follows:"."""
    for i in range(item - 1, -1, -1):
        if _OPENS.search(said[i]) and kinds[i] != kinds[item] and next(filter(None, kinds[i + 1:item + 1]), "") == kinds[item]:
            return i
    return 0 if not kinds[item] and _OPENS.search(said[0]) else -1       # "Explanation: …" after a list is about all of it


def _level(line: str) -> str:
    """The kind of marker a line starts with: (1), (a) or (i). An unmarked line has none."""
    m = _STEP.match(line)
    if not m:
        return ""
    return "digit" if m.group(1).isdigit() else "roman" if re.fullmatch(r"[ivx]+", m.group(1)) else "letter"


def _clause(text: str, rows, ref: str) -> set[int]:
    m = re.search(r"\(([a-z]{1,4})\)$", ref or "")
    if not m:
        return set()
    found = letters([text[a:b] for a, b in rows])
    if m.group(1) not in found:
        return set()
    at = found.index(m.group(1))
    return set(range(at, next((i for i in range(at + 1, len(rows)) if found[i]), len(rows))))


def holding(text: str, words: list[str]) -> Spans:
    """The lines in which these words stand."""
    at = [p for w in words for p in find(w, text)]
    return _merge([[a, b] for a, b in lines(text) if any(x < b and y > a for x, y in at)], text)


def from_document(text: str, kind: str, q: Q.Query) -> Spans:
    """The rows of a table that answer, under their headings, or the sentences that do."""
    rows = lines(text)
    if kind != "table" or not any(is_row(text[a:b]) for a, b in rows):
        if len(text) <= 350:
            return [[0, len(text)]]
        parts = [s for r in rows for s in _split(text, r)]
        return _merge([parts[i] for i in best([text[a:b] for a, b in parts], q)[:4]], text)
    said = [text[a:b] for a, b in rows]
    data = next((i for i, line in enumerate(said) if _is_data(line)), 0)
    body = rows[data:]
    return _merge(sorted({*(rows[i] for i in _above(said, data)), *(body[i] for i in best(said[data:], q, by_label=True)[:3])}), text)


def _above(said: list[str], data: int) -> list[int]:
    """Of the lines above the first figures, those that say what the figures are: the heads of the columns, what the figures are
    counted in, and the title. The company's name and number may stand there too, and say nothing about them."""
    top = next((i for i in range(data) if is_row(said[i])), max(0, data - 1))
    keep = list(range(top, data))
    while top and _COUNTED_IN.search(said[top - 1]):
        top -= 1
        keep.append(top)
    if top and not _COMPANY_NUMBER.search(said[top - 1]):
        keep.append(top - 1)
    return sorted(keep)[-12:]


_COUNTED_IN = re.compile(r"\b(?:in|rs\.?|inr|rupees)\b.*\b(?:lakhs?|lacs?|crores?|millions?|thousands?)\b|₹", re.I)
_COMPANY_NUMBER = re.compile(r"\bCIN\b|\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b")


def _is_data(line: str) -> bool:
    cells = label_cells(line)
    return len(cells) > 1 and re.search(r"[^\W\d_]{3}", cells[0]) is not None and any(
        re.match(r"^\W*\d[\d,]*(?:\.\d+)?\s*%?\W*$", c) and not re.fullmatch(r"\W*20\d\d\W*", c) for c in cells[1:])


def _sentences(text: str, row, q: Q.Query) -> Spans:
    if len(text) <= 700:
        return [[0, len(text)]]
    parts = _split(text, row)
    return _merge([parts[i] for i in best([text[a:b] for a, b in parts], q)], text)


def _split(text: str, row) -> list[tuple[int, int]]:
    a, end = row
    out = []
    for m in _SENTENCE.finditer(text, a, end):
        if m.start() - a >= 40 and not re.search(r"\b(?:Rs|No|Nos|Mr|Ms|Mrs|Dr|Ltd|Pvt|cent|viz|i\.e|e\.g|M/s|St)\.$", text[a:m.start()]):
            out.append((a, m.start()))
            a = m.end()
    return out + [(a, end)]


def best(items: list[str], q: Q.Query, by_label: bool = False) -> list[int]:
    """Which lines say most about what was asked. A word found on every line tells them apart least."""
    folded = [_NON.sub("non", fold(x)) for x in items]          # a non-independent director is no independent one
    units = [u for u in q.units if not is_column_word(u)] or q.units
    has = [[q.present(u, f) for u in units] for f in folded]
    rarity = [1 / (1 + sum(h[j] for h in has)) for j in range(len(units))]
    wants = {"duration": Q.HAS_DURATION, "amount": Q.HAS_AMOUNT}.get(q.expects)
    told = [bool(wants and wants.search(f)) for f in folded]
    scores = []
    for f, item, h, fits in zip(folded, items, has, told):
        s = sum(r for r, x in zip(rarity, h) if x)
        if by_label and s:
            label = _NON.sub("non", fold(label_cells(item)[0]))         # the row named after the thing, not one that mentions it
            s += 0.5 * sum(r for r, u in zip(rarity, units) if q.present(u, label)) / (1 + 0.1 * len(label.split()))
        if fits:
            s += 0.5 * max(rarity, default=0)
        elif any(told) and not Q.HAS_DURATION.search(f) and not Q.HAS_AMOUNT.search(f):
            s *= 0.5                                    # "how long" is not answered by "they take most of the time"
        scores.append(s)
    top = max(scores, default=0)
    if not top:
        return [0] if items else []
    return sorted((i for i, s in enumerate(scores) if s >= 0.7 * top), key=lambda i: -scores[i])


def covers(q: Q.Query, words: str) -> float:
    """How much of what was asked these words speak of, from 0 to 1."""
    said = fold(words)
    return sum(q.present(u, said) for u in q.units) / max(1, len(q.units))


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


def standing_on(line: str, page: str) -> str:
    """What of a quoted line a page holds, given its text ``flat``: all of it, or its beginning or its end where the
    sentence runs over the end of a page. "" when that is only a word or two."""
    if flat(line) in page:
        return line
    words = line.split()

    def most(part) -> int:                              # the largest n for which that many words are there
        low, high = 0, len(words)
        while low < high:
            n = (low + high + 1) // 2
            low, high = (n, high) if (said := flat(" ".join(part(n)))) and said in page else (low, n - 1)
        return low
    a, b = most(lambda n: words[:n]), most(lambda n: words[len(words) - n:])
    held = words[:a] if a >= b else words[len(words) - b:]
    return " ".join(held) if len(held) >= 4 or len(held) > 1 and 2 * len(held) >= len(words) else ""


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


# "नियम 20%" names no provision: the figure in it still has to be proved
_REFERENCE = re.compile(rf"(?:\b(?:reg(?:ulation)?s?|rules?|schedules?|sections?|clauses?|forms?|parts?|items?|chapters?|pages?)\.?|{BEGINS}(?:{PROVISIONS})[{INDIAN}]{{0,3}})"
                        rf"\s*(?:\d+(?![\d,.]*\d)[A-Z]{{0,2}}|[IVXL]+)(?!{QUANTITY})(?:\s*\(\s*\w{{1,4}}\s*\))*", re.I)


_BOTH = re.compile(r"\b(?:the|these|those)\s+two\b(?=\s+(?:dates?|amounts?|limits?|figures?|values?|numbers?|events?|conditions?|options?)\b)", re.I)


def why_not(text: str, quotation: str, source: str, asked: str = "") -> str:
    """Why a written sentence may not be shown, or "". It must rest on real words and state no figure of its own."""
    if not is_verbatim(quotation, source):
        return "the quotation is not in the source"
    said = _BOTH.sub(" ", _REFERENCE.sub(" ", text))
    at = find(quotation, source)
    wrong, over = cells.check(said, quotation, at, source)          # the year and the unit of a table stand over its rows
    if wrong:
        return wrong
    extra = figures.unsupported(said, f"{quotation}\n{over}" if over else quotation)
    if extra:
        # "Your issue of ₹60 crore is above ₹50 crore": the first figure is the reader's own. But a figure that
        # only the question states proves nothing by itself ("yes, the limit is 20%").
        backed = len(figures.figures(said)) > len(extra)
        extra = [f for f in extra if not backed or not figures.Source(asked).has(f)]
    if extra:
        return f"it states {extra[0].text.strip()}, which its quotation does not"
    if lost := figures.without_unit(said, quotation, source):
        return f"it says ₹{lost[0][0].text.strip()}, and its source gives that in {figures.NAMES.get(lost[0][1], 'a larger unit')}"
    refs, known = ({n.ref.split("(")[0] for n in Q.named(t)} for t in (text, source))
    if refs - known:
        return f"it cites {sorted(refs - known)[0]}, which is not the source it names"
    return claims.differs(said, quotation, " ".join(source[a:b] for a, b in lines(source) if any(a < y and x < b for x, y in at)))
