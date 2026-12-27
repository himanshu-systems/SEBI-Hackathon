"""Cut documents into passages small enough to retrieve and complete enough to understand.

A passage is what gets searched and what gets quoted, so it must stand on its own. Three
things make that hard in this domain, and each has a rule here:

* A clause means nothing without its lead-in. "(h) … repayment of loan taken from promoter"
  is only a prohibition because of "(1) An issuer … shall ensure that". Split clauses carry it.
* A table row means nothing without its column headings, so every slice of a table repeats them.
* A paragraph means less without its section, so each passage keeps its heading path.

And no word may get lost: whatever is in no passage can never be found.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import zip_longest
from typing import Iterable, Iterator, NamedTuple

from . import numbering
from .readers import Block, Page
from .textnorm import cells_of, is_row, language

VERSION = 5             # of how documents are cut. Raise it with every change here: stored files are then cut again
TARGET = 1100           # characters; about 250 tokens of English, 350 of Hindi
LIMIT = 1700
MIN_ALONE = 180         # shorter than this joins its neighbour
WHOLE = 2000            # a clause stays in one piece up to here, which is as much as the search model reads
HEADING = 140           # what is longer is a sentence in bold type
_ANNOUNCES = re.compile(r"(?::|\b(?:below|as follows|as under|given (?:here)?under|(?:the )?following(?: \w+){0,3}|set (?:out|forth)[^.]{0,40}))\W*$", re.I)


@dataclass
class Passage:
    text: str
    page_from: int
    page_to: int
    kind: str = "text"                  # text | table | provision
    ref: str = ""                       # "Reg 230(1)(d)"
    refs: list[str] = field(default_factory=list)
    heading: str = ""                   # "Chapter IX > Part I > General conditions"
    language: str = "en"
    label: str = ""                     # "page 12", "Sheet1 rows 1-60"
    meta: dict = field(default_factory=dict)


# ------------------------------------------------------------------ ordinary documents

_CUT = re.compile(r"p(?:age|\.) \d")         # a printed page ends where the paper ends; a part of a sheet ends after a row
_LETTERS = re.compile(r"[^\W\d_]{2}")
_FOOTNOTE = re.compile(r"\d{1,3} [^\d\s.)]")       # "26 SEBI/HO/MIRSD2/DOR/CIR/P/2020/221 dated November 03, 2020"


class _Line(NamedTuple):
    text: str
    page: int
    label: str
    to: int = 0                     # where it ends, if that is another page
    to_label: str = ""

    @property
    def end(self) -> tuple[int, str]:
        return (self.to, self.to_label) if self.to else (self.page, self.label)


def _goes_on(before: str, after: str) -> bool:
    """Whether a page ends in the middle of a sentence."""
    return after[:1].islower() and not re.search(r"[.;:?!।][”\"’)]*\s*$", before)


def _row_goes_on(before: str, after: str) -> bool:
    """Whether a row of a table was cut in two by the end of a page. A row with a figure of its own is another row."""
    cells = list(zip_longest(cells_of(before), cells_of(after), fillvalue=""))
    return any(len(a) >= 60 and _goes_on(a, b) for a, b in cells) and not any(a and b and not (_LETTERS.search(a) and _LETTERS.search(b)) for a, b in cells)


def _row(parts: list[_Line]) -> _Line:
    if len(parts) == 1:
        return parts[0]
    cells = zip_longest(*(cells_of(x.text) for x in parts), fillvalue="")
    return _Line(" | ".join(" ".join(filter(None, c)) for c in cells), *parts[0][1:3], *parts[-1].end)


_AMOUNT = re.compile(r"\d\.\d|\d,\d{2,3}(?!\d)")
_NUMBER_CELL = re.compile(r"[(₹\s-]*(?!(?:19|20)\d\d\s*$)\d[\d,.]*[)%\s]*")
_UNITS = re.compile(r"₹|\b(?:rs|rupees|lakhs?|lacs?|crores?|millions?|thousands|numbers?|nos|per cent|audited|unaudited|restated)\b|%", re.I)


def _begins_head(row: Block) -> bool:
    """Whether the first row of a table says what its columns are. One with a number in a cell is a row like the others."""
    return row.bold or not any(_NUMBER_CELL.fullmatch(c) for c in cells_of(row.text))


def _more_head(first: Block, row: Block, so_far: list[str]) -> bool:
    """Whether the next row belongs to the head too: "| Audited | Audited", "(₹ in lakhs)", "| 2025 | 2024". Taken for a part
    of the head, a row like the others would be repeated above every part of the table."""
    if len(so_far) >= 5 or sum(map(len, so_far[1:])) + len(row.text) > 400:
        return False
    if first.bold and row.bold:
        return not _AMOUNT.search(row.text)
    return not any(c.isdigit() for c in row.text) and (not cells_of(row.text)[0] or len(row.text) <= 80 and bool(_UNITS.search(row.text)))


def _pages_long(row: str) -> bool:
    return len(row) > LIMIT and any(len(c) > LIMIT / 3 for c in cells_of(row)[:60])


def _over_pages(parts: list[_Line]) -> Iterator[_Line]:
    """A text that may run over the end of a page, in pieces of which each knows its pages."""
    def size(t: str) -> int:
        return len("".join(t.split()))
    begins, at = [], 0
    for x in parts:
        begins.append((at, x))
        at += size(x.text)
    at = 0
    for piece in _split(" ".join(x.text for x in parts)):
        end = at + size(piece)
        first = [x for start, x in begins if start <= at][-1]
        last = [x for start, x in begins if start < end or start == 0][-1]
        yield _Line(piece, first.page, first.label, *(last.end if last.end[0] != first.page else (0, "")))
        at = end


def passages(pages: Iterable[Page]) -> Iterator[Passage]:
    """Stream passages from pages. Holds one passage in memory at a time."""
    trail: list[list] = []                  # [level, heading, page, label, whether a passage carries it yet, what came before it in buf]
    buf: list[_Line] = []
    table: list[list[_Line]] = []           # rows; one that runs over a page end has several parts
    header: list[str] = []
    top = Block("row", "")                  # the first row of the table
    again, on = 0, 0                        # how many rows of a table's head came once more on a new page, and which page that is
    begun = False                           # the beginning of the table was given out already, with its head
    flowing = False                         # the last thing seen is the paragraph at the end of buf
    caption = ""
    last_para = ""
    bare = False                            # a heading came, and nothing under it yet

    def path() -> str:
        return " > ".join(h[1] for h in trail)

    def leave(level: float) -> None:
        """Go back up to this level. A heading with nothing under it ("100% Book Built Issue"), or with so little that this
        goes with what follows, is a line of its own."""
        at = next((i for i, h in enumerate(trail) if h[0] >= level), len(trail))
        for _, text, number, label, carried, before in reversed(trail[at:]):
            if not carried:
                buf.insert(before, _Line(text, number, label))
        del trail[at:]

    def emit(items: list[_Line], kind, prefix="", under="") -> Iterator[Passage]:
        if not items:
            return
        for h in trail:
            h[4] = True
        body = "\n".join(x.text for x in items)
        text = f"{prefix}\n{body}".strip("\n") if prefix else body
        (page, label), (to, to_label) = items[0][1:3], items[-1].end
        yield Passage(text, page, to, kind, heading=" > ".join(filter(None, (path(), under))), language=language(body),
                      label=label if page == to else f"{label} to {to_label}")

    def close_text() -> Iterator[Passage]:
        nonlocal buf
        yield from emit(buf, "text")
        buf = []

    def close_table(ended: bool = True) -> Iterator[Passage]:
        """Give out the rows of a table; of one that goes on, all but the last, which may run over the end of the page."""
        nonlocal table, header, caption, begun
        said, first = [_row(parts) for parts in (table if ended else table[:-1])], not begun
        at = 0
        while at < len(said):
            if _pages_long(said[at].text):
                yield from by_column(table[at], caption if first else "")
                first, at = False, at + 1
                continue
            take, size = [], 0
            while at < len(said) and (size < TARGET or not take) and not _pages_long(said[at].text):
                take.append(said[at])
                size += len(said[at].text)
                at += 1
            if at == len(said) - 1 and not _pages_long(said[at].text):      # do not strand a single row
                take.append(said[at])
                at += 1
            if first and at < len(said) and len(take) <= len(header) and _pages_long(said[at].text):
                continue                                                    # the head alone: it goes with each column
            lead = [caption if first else _opening(caption)] if caption else []
            if not first:
                lead += header
            yield from emit(take, "table", "\n".join(lead))
            first = False
        if ended:
            table, header, caption, begun = [], [], "", False
        else:
            table, begun = table[-1:], True

    def by_column(parts: list[_Line], lead: str) -> Iterator[Passage]:
        """A row with whole pages in its cells, "Existing provision | Proposed provision", one column after the other. Its
        short cells ("S. No.: 4") go with each of them."""
        columns = list(zip_longest(*(cells_of(x.text) for x in parts), fillvalue=""))
        heads = cells_of(header[0]) if header else []
        heads += [""] * (len(columns) - len(heads))
        whole = [" ".join(filter(None, c)) for c in columns]
        beside = " | ".join(f"{h}: {c}" if h else c for h, c in zip(heads, whole) if c and len(c) <= HEADING)
        for head, column, text in zip(heads, columns, whole):
            if len(text) > HEADING:
                for piece in _over_pages([_Line(c, *x[1:3]) for c, x in zip(column, parts) if c]):
                    yield from emit([piece], "text", "\n".join(filter(None, (lead, beside))), head)
                    lead = ""

    for page in pages:
        for nth, b in enumerate(page.blocks):
            if b.kind == "heading" and (len(b.text) <= HEADING or _next_letter(b.text, trail)):
                yield from close_table()
                if sum(len(x.text) for x in buf) >= MIN_ALONE:
                    yield from close_text()
                # what is too small to stand alone stays with what follows
                lvl = 1 if trail and _ANNEXED.match(b.text) and _CHAPTERS.match(trail[0][1]) else _level(b.text)
                if lvl == 3 and not _ANNEXED.match(b.text) and any(4 < h[0] < 5 for h in trail):
                    lvl = 4.9                   # "Rationale" between 5.5.1.6 and 5.5.1.7 belongs to the first of them
                leave(lvl)
                trail.append([lvl, b.text, page.number, page.label, False, len(buf)])
                last_para, bare, flowing = b.text, True, False
                continue
            goes_on, bare, flowing = flowing, False, False
            if b.kind == "row":
                if not table:
                    # the line above a table is its caption ("Amount in ₹ lakhs") and changes what it means
                    caption = last_para if len(last_para) < 200 or len(last_para) < 700 and _ANNOUNCES.search(last_para) else ""
                    if buf and buf[-1].text == caption:
                        buf.pop()               # it travels with the table instead
                    if buf and sum(len(x.text) for x in buf) < MIN_ALONE:       # and so does the line that announces it
                        caption = "\n".join([*(x.text for x in buf), *([caption] if caption else [])])
                        buf = []
                    yield from close_text()
                if page.number != on:
                    again, on = 0, page.number
                if table and again < len(header) and b.text == header[again]:
                    again += 1
                    continue
                again = len(header) + 2
                row = _Line(b.text, page.number, page.label)
                if table and table[-1][-1].page == page.number - 1 and _CUT.match(page.label) and _row_goes_on(table[-1][-1].text, b.text):
                    table[-1].append(row)
                    continue
                if not table:
                    top = b
                if not begun and (_begins_head(b) if not table else len(header) == len(table) and _more_head(top, b, header)):
                    header.append(b.text)
                table.append([row])
                if sum(len(x.text) for parts in table for x in parts) > 8 * TARGET:
                    yield from close_table(ended=False)
                continue
            if table and len(b.text) < 60 and not b.text.endswith("."):
                table.append([_Line(b.text, page.number, page.label)])      # a wrapped cell inside the table
                continue
            yield from close_table()
            parts, last_para, flowing = [_Line(b.text, page.number, page.label)], b.text, True
            notes: list[_Line] = []
            if goes_on and not nth and _CUT.match(page.label):              # the page may have ended in the middle of a sentence
                before = [i for i, x in enumerate(buf) if x.end[0] == page.number - 1 and not _FOOTNOTE.match(x.text)]
                if before and _goes_on(buf[before[-1]].text, b.text) and all(_FOOTNOTE.match(x.text) for x in buf[before[-1] + 1:]):
                    parts.insert(0, buf[before[-1]])
                    notes = buf[before[-1] + 1:]
                    del buf[before[-1]:]
            for piece in _over_pages(parts):
                size = sum(len(x.text) for x in buf)
                if buf and (size + len(piece.text) > LIMIT or size >= TARGET):
                    tail = buf[-1]
                    yield from close_text()
                    if len(tail.text) < 220:    # a short overlap keeps a sentence and its reference together
                        buf = [tail]
                buf.append(piece)
            buf += notes
    yield from close_table()
    if bare:                                # the document ends with a heading: a line of its own
        leave(trail[-1][0])
    yield from close_text()
    leave(0)
    yield from close_text()


# In an offer document the annexures stand inside a section, and "GENERAL INFORMATION" after them does not belong to
# them. In a circular they stand by themselves after the last chapter.
_ANNEXED = re.compile(r"\s*ANNEXURE\b", re.I)
_CHAPTERS = re.compile(r"\s*(?:CHAPTER|SCHEDULE|ANNEXURE)\b", re.I)


def _next_letter(t: str, trail: list[list]) -> bool:
    """"B. Amendments to the Securities and Exchange Board of India …", three lines long, is a heading if "A. …" is one."""
    m = re.match(r"([B-Z])\. \S", t)
    return bool(m) and any(h[1].startswith(f"{chr(ord(m[1]) - 1)}. ") for h in trail)


def _level(t: str) -> float:
    u = t.strip()
    if re.match(r"^(SECTION|CHAPTER|PART|SCHEDULE)\b", u, re.I):
        return 1
    if _ANNEXED.match(u):
        return 3
    letters = [c for c in u if c.isalpha() and c.isascii()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.85:
        return 2
    if re.match(r"^\(?(?:\d{1,3}|[a-z]{1,2}|[ivx]{1,5})[.)]", u):
        deep = re.match(r"^\(?\d{1,3}((?:\.\d{1,3})*)[.)\s]", u)            # "5.1.1.4. Rationale" stands in 5.1.1, and that in 5.1
        return 4 + 0.1 * (deep[1].count(".") if deep else 0)
    return 3


_SENTENCE = re.compile(r"(?<=[.;:?!।])\s+(?=[A-Z0-9(“\"\u0900-\u0D7F])")


def _split(text: str) -> list[str]:
    """Break an over-long paragraph at sentence ends; at spaces if a sentence is itself too long."""
    if len(text) <= LIMIT:
        return [text]
    out, cur = [], ""
    for s in _SENTENCE.split(text):
        while len(s) > LIMIT:
            cut = s.rfind(" ", 0, TARGET)
            cut = cut if cut > 200 else TARGET
            if cur:
                out.append(cur); cur = ""
            out.append(s[:cut]); s = s[cut:].strip()
        if cur and len(cur) + len(s) > TARGET:
            out.append(cur); cur = s
        else:
            cur = f"{cur} {s}".strip()
    return out + ([cur] if cur else [])


# ------------------------------------------------------------------ regulations

_SUB = re.compile(r"^\((\d{1,3}[A-Z]?)\)")
_CLAUSE = re.compile(r"^(?:\(\d{1,3}[A-Z]?\)\s*)?\(?([a-z]{1,2}|[a-z]{3,4}(?=\)\s*[“\"]))\)")
_ROMAN = re.compile(r"[ivx]+")
_LIST_ENDS = re.compile(r"[.](?:[”\"’)])?$")
_ONE_MORE = re.compile(r"\b(?:and|or)$")


def provision_passages(provisions, notes) -> Iterator[Passage]:
    """Passages from parsed regulations (see regparse). One per sub-regulation where possible."""
    from .regparse import amendments, flow
    dated = amendments(notes)
    owed: dict[int, str] = {}                   # footnotes to what was omitted altogether stand with what comes next
    for p in provisions:
        paras = flow(p.lines)
        if not paras:
            owed |= {n: p.ref for n in (*p.about, *(n for ln in p.lines for n in ln.notes))}
            continue
        about, owed = owed | p.about, {}
        for n in about:
            dated.get(n, {}).setdefault("at", about[n])
        paras[0].notes = [*about, *paras[0].notes]
        where = [f"Chapter {p.chapter}: {p.chapter_title}" if p.chapter else "", p.part, p.heading]
        heading = " > ".join(w for w in where if w)
        if p.kind == "schedule":
            yield from _schedule(p, paras, dated)
            continue
        for base, group in _standing([(f"{p.ref}({sub})" if sub else p.ref, group) for sub, group in _by_sub(paras)], dated):
            yield from _clauses(base, group, heading, dated)


_ONLY_LABEL = re.compile(r"\W*\w{0,5}\W*")


def _standing(groups: list[tuple[str, list]], dated: dict) -> list[tuple[str, list]]:
    """The sub-regulations that still have words. Of one that was omitted only "(3)" is left: what is known of it goes to
    its neighbour, and says where it stood."""
    out, left = [], []
    for ref, group in groups:
        notes = [n for q in group for n in q.notes]
        if len(groups) == 1 or not all(_ONLY_LABEL.fullmatch(q.text) for q in group):
            group[0].notes = left + group[0].notes
            out.append((ref, group))
            left = []
            continue
        for n in notes:
            dated.get(n, {}).setdefault("at", ref)
        if out:
            out[-1][1][-1].notes = out[-1][1][-1].notes + notes
        else:
            left += notes
    return out


def _by_sub(paras):
    groups: list[tuple[str, list]] = []
    for q in paras:
        m = None if q.table else _SUB.match(q.text)
        if m or not groups:
            groups.append((m.group(1) if m else "", [q]))
        else:
            groups[-1][1].append(q)
    # an unnumbered opening line belongs to the first numbered one
    if len(groups) > 1 and not groups[0][0] and sum(len(q.text) for q in groups[0][1]) < 120:
        groups[1] = (groups[1][0], groups[0][1] + groups[1][1])
        groups = groups[1:]
    return groups


def _order(letter: str, before: tuple) -> tuple[int, str, str]:
    """Where a clause letter comes in a list: a … z, aa … zz, aaa. "(oa)" was put in after (o), and "(aa)" after
    (a) unless the list has already come to its z."""
    run = next((n for n, c in enumerate(letter) if c != letter[0]), len(letter))
    run = min(run, 3) if run > 1 and before >= (1, "u", "") else 1
    return run, letter[0], letter[run:]


def letters(texts: list[str]) -> list[str | None]:
    """The clause letter that each paragraph opens with, or None.

    A clause can hold a list with letters of its own: "(a) veto rights" in an explanation is not clause (a), so
    a letter that goes back starts such a list, which lasts until its last item. "(i)" is a roman one unless it
    stands between (h) and (j)."""
    found = [m.group(1) if (m := _CLAUSE.match(t)) else None for t in texts]
    out: list[str | None] = []
    at: tuple = (0, "", "")                     # the clause we are in
    inner: tuple | None = None                  # the item of the list inside it
    last = False                                # "…; and": one more item, then that list is over
    for i, letter in enumerate(found):
        out.append(None)
        if letter is None:
            continue
        here = _order(letter, at)
        follows = here[0] == at[0] == len(letter) and at[1] and ord(here[1]) == ord(at[1]) + 1
        if _ROMAN.fullmatch(letter):
            after = next((x for x in found[i + 1:] if x and (x == letter or x[0] == chr(ord(letter[0]) + 1) or x == letter + "i")), None)
            part = not at[1] and letter in ("ii", "vv", "xx") and after == 2 * chr(ord(letter[0]) + 1)      # of a long list: (ii), (jj)
            if not part and (not follows or after == letter + "i"):
                continue
        if inner and inner < (within := _order(letter, inner)) and ord(within[1]) <= ord(inner[1]) + 1:
            inner = None if last or _LIST_ENDS.search(texts[i]) else within
            last = bool(_ONE_MORE.search(texts[i]))
        elif here > at:
            at, inner, last, out[-1] = here, None, False, letter
        else:
            inner, last = _order(letter, (0, "", "")), bool(_ONE_MORE.search(texts[i]))
    return out


def _clauses(base: str, group, heading: str, dated) -> Iterator[Passage]:
    size = sum(len(q.text) for q in group)
    labels = letters(["" if q.table else q.text for q in group])
    refs = [base] + [f"{base}({c})" for c in labels if c]
    if size <= LIMIT:
        yield _provision(base, refs, group, heading, dated)
        return
    if not any(labels):                     # one long paragraph with nothing to split on
        pieces = [type(q)(t, q.page_from, q.page_to, q.notes if i == 0 else [], q.bold)
                  for q in group for i, t in enumerate(_split(q.text))]
        take = []
        for q in pieces:
            if take and sum(len(x.text) for x in take) + len(q.text) > LIMIT:
                yield _provision(base, [base], take, heading, dated)
                take = []
            take.append(q)
        yield _provision(base, [base], take, heading, dated)
        return
    lead = _opening(group[0].text) if labels[0] is None else ""
    take, got, said = [], [], ""                # said: what the passage must repeat to be understood alone
    current, opens = None, ""
    for q, c in zip(group, labels):
        size = sum(len(x.text) for x in take) + len(q.text)
        if take and (size > WHOLE or size > TARGET and (c or len(q.text) > TARGET)):
            yield _provision(_span(base, got), [f"{base}({x})" for x in got] or [base], take, heading, dated, said)
            take, got = [], [] if c or not current else [current]
            said = lead if c or not opens else f"{lead}\n{opens}".strip()
        if c:
            current, opens = c, _opening(q.text)
            got.append(c)
        take.append(q)
    if take:
        yield _provision(_span(base, got), [f"{base}({x})" for x in got] or [base], take, heading, dated, said)


def _opening(text: str) -> str:
    """The words that introduce a list, shortened in the middle: "… shall not apply, in respect of -" comes last."""
    if len(text) <= 320:
        return text
    return text[:150].rsplit(" ", 1)[0] + " … " + text[-150:].split(" ", 1)[1]


def _span(base: str, got: list[str]) -> str:
    if not got:
        return base
    return f"{base}({got[0]})" if len(got) == 1 else f"{base}({got[0]})-({got[-1]})"


def _provision(ref, refs, group, heading, dated, lead="") -> Passage:
    changes, seen = [], set()
    for q in group:
        for n in q.notes:
            a = dated.get(n)
            if a and n not in seen:
                seen.add(n)
                changes.append({k: v for k, v in a.items() if v})
    text = "\n".join(q.text for q in group)
    lead = "\n".join(x for x in (lead, group[0].head) if x)
    latest = max((c["wef"] for c in changes if "wef" in c), default="")
    meta: dict = {**({"wef": latest} if latest else {}), "amendments": changes} if changes else {}
    return Passage(f"{lead}\n{text}" if lead else text, group[0].page_from, group[-1].page_to, "provision",
                   ref, list(dict.fromkeys(refs)), heading, "en", f"page {group[0].page_from}", meta)


_SPART = re.compile(r"^P(?:ART|art)\s+([A-Z](?:-?\d)?)\b")              # LODR: "SCHEDULE IV PART B: …"
_FORM = re.compile(r"^F(?:ORM|orm)\s+([A-H]{1,2})\s*[-–]")
_ANNEX = re.compile(r"^\W{0,2}A(?:NNEXURE|nnexure)\s*[-–]?\s*([IVX]+|\d+)\s*(?P<rest>.*)$", re.S)
_NUMBERED_ROW = re.compile(r"^\W{0,2}(?:\d{1,3}|[A-Za-z]|[ivxIVX]{1,5})\W{0,2} \| (?=[^|]*[^\W\d_]{3})")
_TITLE = 90                     # what introduces a list in fewer characters is a title


def _schedule(p, paras, dated) -> Iterator[Passage]:
    """Schedules nest differently in every case, so they are cut by length, at the items where possible, and every
    passage is named after the items it holds: "Schedule VI, Part A, item 12(A)(1)"."""
    # Schedule VI names its opening "Part A" in the title line, so a schedule whose first
    # marked part is B has an unmarked Part A before it.
    first = next((m.group(1) for q in paras if len(q.text) < 200 and (m := _SPART.match(q.text))), "")
    named = _SPART.match(p.heading)
    sections: list[tuple[str, list]] = [(f"Part {named.group(1)}" if named else "Part A" if first == "B" else "", [])]
    for q in paras:
        if q.table:
            sections[-1][1].append(q)
            continue
        m, short = _SPART.match(q.text), len(q.text) < 320
        if short and (m or (f := _FORM.match(q.text))):
            sections.append((f"{'Part' if m else 'Form'} {(m or f).group(1)}", []))
        elif q.bold and short and (x := _ANNEX.match(q.text)):
            outer = sections[-1][0].split(", Annexure")[0]
            sections.append((", ".join(n for n in (outer, f"Annexure {x.group(1)}") if n), []))
            if x["rest"]:                       # "Annexure – I 1 Summary of the primary business": the first row of its table
                sections[-1][1].append(type(q)(q.text[:x.start("rest")].strip(), q.page_from, q.page_to, q.notes, True))
                q = type(q)(x["rest"], q.page_from, q.page_to, [], True)
        sections[-1][1].append(q)
    for name, group in sections:
        if group:
            yield from _section(", ".join(x for x in (p.ref, name) if x), f"{p.ref}: {p.heading}", name, group, dated)


def _section(base: str, title: str, name: str, group, dated) -> Iterator[Passage]:
    # a row of a table is an item when its first cell is a number: "9 | Average cost of acquisition"
    places = numbering.outline([(q.text, q.bold) if not q.table else (re.sub(r"^\W*(\w+)\W*? \| ", r"\1. ", q.text), False)
                                if _NUMBERED_ROW.match(q.text) else ("", False) for q in group])
    says: dict[numbering.Place, str] = {}       # what opens each item: "(F) Management:"
    for q, at in zip(group, places):
        says.setdefault(at, q.text)
    top = group[0].text if name and len(group[0].text) < 200 else ""
    take: list[tuple] = []

    def passage() -> Passage:
        inside = [at for _, at in take if at] or [()]           # the title of a part and a signature stand nowhere
        common = inside[0]
        for at in inside:
            common = common[:next((i for i, (x, y) in enumerate(zip(common, at)) if x != y), min(len(common), len(at)))]
        above = [x for i in range(1, len(common) + 1) if (x := says.get(common[:i])) and not any(x.startswith(q.text) for q, _ in take)]
        headings = [title, top if top != take[0][0].text else "", *(x.strip(" :") for x in above if len(x) <= _TITLE)]
        said = "\n".join(_opening(x) for x in above[-2:] if len(x) > _TITLE)
        refs = [_ref(base, at) for at in inside]
        return _provision(_ref(base, common, inside), refs, [q for q, _ in take], " > ".join(x for x in headings if x), dated, said)

    for q, at in zip(group, places):
        size = sum(len(x.text) for x, _ in take)
        new = take and at != take[-1][1]                        # an item begins here
        higher = new and len(at) <= min(len(x) for _, x in take)
        titled = q.bold and not q.table and numbering.heading(q.text) and not (take and take[-1][0].text.endswith((":", ":-")))
        if take and (size + len(q.text) > LIMIT or size >= TARGET or size >= MIN_ALONE and titled
                     or new and len(at) == 1 and size >= TARGET * 0.45 or higher and size >= TARGET * 0.65
                     or new and not at and len(q.text) >= MIN_ALONE):                       # the letter goes on after its list
            # what stands over a group of rows goes with its rows
            over = [take.pop()] if q.table and len(take) > 1 and take[-1][0].table and not is_row(take[-1][0].text) else []
            yield passage()
            take = over
        pieces = _split(q.text)
        for piece in pieces[:-1]:
            take.append((type(q)(piece, q.page_from, q.page_to, q.notes, q.bold), at))
            yield passage()
            take = []
        take.append((q if len(pieces) == 1 else type(q)(pieces[-1], q.page_from, q.page_to, q.notes, q.bold), at))
    if take:
        yield passage()


def _ref(base: str, at: numbering.Place, inside: Iterable[numbering.Place] = ()) -> str:
    """"Schedule VI, Part A, item 7(G)-(J)": the item that holds the whole passage, and which of its parts are here."""
    parts = [p[len(at)] for p in inside if len(p) > len(at)]
    if parts and all(p.kind == parts[0].kind not in "#x" for p in parts) and (at or parts[0] != parts[-1]) \
            and all(a.order <= b.order for a, b in zip(parts, parts[1:])):
        one, last = (numbering.path((*at, p)) for p in (parts[0], parts[-1]))
        name = one if one == last else f"{one}-({parts[-1].label})" if at else f"{one.replace('item', 'items')} to {last.replace('item ', '')}"
    else:
        name = numbering.path(at)
    return ", ".join(x for x in (base, name) if x)
