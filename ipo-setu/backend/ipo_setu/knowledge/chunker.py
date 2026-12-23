"""Cut documents into passages small enough to retrieve and complete enough to understand.

A passage is what gets searched and what gets quoted, so it must stand on its own. Three
things make that hard in this domain, and each has a rule here:

* A clause means nothing without its lead-in. "(h) … repayment of loan taken from promoter"
  is only a prohibition because of "(1) An issuer … shall ensure that". Split clauses carry it.
* A table row means nothing without its column headings, so every slice of a table repeats them.
* A paragraph means less without its section, so each passage keeps its heading path.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Iterator

from .readers import Block, Page
from .textnorm import language

TARGET = 1100           # characters; about 250 tokens of English, 350 of Hindi
LIMIT = 1700
MIN_ALONE = 180         # shorter than this joins its neighbour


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

def passages(pages: Iterable[Page]) -> Iterator[Passage]:
    """Stream passages from pages. Holds one passage in memory at a time."""
    trail: list[tuple[int, str]] = []       # (level, heading)
    buf: list[tuple[str, int, str]] = []    # (text, page, label)
    table: list[tuple[str, int, str]] = []
    header: list[str] = []
    caption = ""
    last_para = ""

    def path() -> str:
        return " > ".join(h for _, h in trail)

    def emit(items, kind, prefix="") -> Iterator[Passage]:
        if not items:
            return
        body = "\n".join(t for t, _, _ in items)
        text = f"{prefix}\n{body}".strip() if prefix else body
        yield Passage(text, items[0][1], items[-1][1], kind, heading=path(), language=language(body),
                      label=items[0][2] if items[0][1] == items[-1][1] else f"{items[0][2]} to {items[-1][2]}")

    def close_text() -> Iterator[Passage]:
        nonlocal buf
        yield from emit(buf, "text")
        buf = []

    def close_table() -> Iterator[Passage]:
        nonlocal table, header, caption
        if table:
            rows, first = table, True
            while rows:
                take, size = [], 0
                while rows and (size < TARGET or not take):
                    take.append(rows[0])
                    size += len(rows[0][0])
                    rows = rows[1:]
                if len(rows) == 1:              # do not strand a single row
                    take, rows = take + rows, []
                lead = [caption] if caption else []
                if not first:
                    lead += header
                yield from emit(take, "table", "\n".join(lead))
                first = False
        table, header, caption = [], [], ""

    for page in pages:
        for b in page.blocks:
            if b.kind == "heading":
                yield from close_table()
                if sum(len(t) for t, _, _ in buf) >= MIN_ALONE:
                    yield from close_text()
                elif buf:                       # too small to stand alone: keep it with what follows
                    pass
                lvl = _level(b.text)
                while trail and trail[-1][0] >= lvl:
                    trail.pop()
                trail.append((lvl, b.text[:140]))
                last_para = b.text
                continue
            if b.kind == "row":
                if not table:
                    # the line above a table is its caption ("Amount in ₹ lakhs") and changes what it means
                    caption = last_para if len(last_para) < 200 else ""
                    if buf and buf[-1][0] == caption:
                        buf.pop()               # it travels with the table instead
                    yield from close_text()
                if len(table) < 2:
                    header.append(b.text)
                table.append((b.text, page.number, page.label))
                if sum(len(t) for t, _, _ in table) > 8 * TARGET:
                    keep = header
                    cap = caption
                    yield from close_table()
                    header, caption = keep, cap
                continue
            if table and len(b.text) < 60 and not b.text.endswith("."):
                table.append((b.text, page.number, page.label))     # a wrapped cell inside the table
                continue
            yield from close_table()
            last_para = b.text
            for piece in _split(b.text):
                size = sum(len(t) for t, _, _ in buf)
                if buf and (size + len(piece) > LIMIT or size >= TARGET):
                    tail = buf[-1]
                    yield from close_text()
                    if len(tail[0]) < 220:      # a short overlap keeps a sentence and its reference together
                        buf = [tail]
                buf.append((piece, page.number, page.label))
    yield from close_table()
    yield from close_text()


def _level(t: str) -> int:
    u = t.strip()
    if re.match(r"^(SECTION|CHAPTER|PART|SCHEDULE|ANNEXURE)\b", u, re.I):
        return 1
    letters = [c for c in u if c.isalpha() and c.isascii()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.85:
        return 2
    if re.match(r"^\(?(?:\d{1,3}|[a-z]{1,2}|[ivx]{1,5})[.)]", u):
        return 4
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
_CLAUSE = re.compile(r"^\(?([a-z]{1,2})\)")
_ROMAN = re.compile(r"^\(?([ivx]{1,5})\)")


def provision_passages(provisions, notes) -> Iterator[Passage]:
    """Passages from parsed regulations (see regparse). One per sub-regulation where possible."""
    from .regparse import amendment, flow
    dated = {}
    for n in notes:
        a = amendment(n)
        if a:
            dated.setdefault(n.num, a)
    for p in provisions:
        paras = flow(p.lines)
        if not paras:
            continue
        where = [f"Chapter {p.chapter}: {p.chapter_title}" if p.chapter else "", p.part, p.heading]
        heading = " > ".join(w for w in where if w)
        if p.kind == "schedule":
            yield from _schedule(p, paras, dated)
            continue
        for sub, group in _by_sub(paras):
            base = f"{p.ref}({sub})" if sub else p.ref
            yield from _clauses(base, group, heading, dated)


def _by_sub(paras):
    groups: list[tuple[str, list]] = []
    for q in paras:
        m = _SUB.match(q.text)
        if m or not groups:
            groups.append((m.group(1) if m else "", [q]))
        else:
            groups[-1][1].append(q)
    # an unnumbered opening line belongs to the first numbered one
    if len(groups) > 1 and not groups[0][0] and sum(len(q.text) for q in groups[0][1]) < 120:
        groups[1] = (groups[1][0], groups[0][1] + groups[1][1])
        groups = groups[1:]
    return groups


def _label(q, prev: str) -> str | None:
    """Clause letter of a paragraph. "(i)" is roman unless the letter before it was h."""
    m = _CLAUSE.match(q.text)
    if not m:
        return None
    c = m.group(1)
    if _ROMAN.match(q.text) and not (c == "i" and prev == "h") and not (c == "v" and prev == "u") \
            and not (c == "x" and prev == "w"):
        return None
    return c


def _clauses(base: str, group, heading: str, dated) -> Iterator[Passage]:
    size = sum(len(q.text) for q in group)
    labels, prev = [], ""
    for q in group:
        c = _label(q, prev)
        labels.append(c)
        prev = c or prev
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
    lead = group[0].text if labels[0] is None else ""
    lead = lead if len(lead) <= 320 else lead[:300].rsplit(" ", 1)[0] + " …"
    take, got, first = [], [], True
    current = None
    for q, c in zip(group, labels):
        if take and (c or len(q.text) > TARGET) and sum(len(x.text) for x in take) + len(q.text) > TARGET:
            yield _provision(_span(base, got), [f"{base}({x})" for x in got] or [base], take, heading, dated,
                             "" if first else lead)
            take, got, first = [], [], False
            if not c and current:
                got = [current]
        current = c or current
        if c:
            got.append(c)
        take.append(q)
    if take:
        yield _provision(_span(base, got), [f"{base}({x})" for x in got] or [base], take, heading, dated,
                         "" if first else lead)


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
    meta: dict = {"wef": max(c["wef"] for c in changes), "amendments": changes} if changes else {}
    return Passage(f"{lead}\n{text}" if lead else text, group[0].page_from, group[-1].page_to, "provision",
                   ref, list(dict.fromkeys(refs)), heading, "en", f"page {group[0].page_from}", meta)


_SPART = re.compile(r"^P(?:ART|art)\s+([A-Z](?:-?\d)?)\b")
_FORM = re.compile(r"^F(?:ORM|orm)\s+([A-H]{1,2})\s*[-–]")
_SITEM = re.compile(r"^\(?(\d{1,2}|[IVX]{1,5}|[A-Z])[.)]\s")


def _schedule(p, paras, dated) -> Iterator[Passage]:
    """Schedules nest differently in every case, so they are cut by length at paragraph
    boundaries, tracking the Part / Form and the nearest bold heading for the reference."""
    # Schedule VI names its opening "Part A" in the title line, so a schedule whose first
    # marked part is B has an unmarked Part A before it.
    first = next((m.group(1) for q in paras if len(q.text) < 200 and (m := _SPART.match(q.text))), "")
    part, head, item = "Part A" if first == "B" else "", "", ""
    take: list = []

    def ref() -> str:
        return ", ".join(x for x in (p.ref, part, f"item {item}" if item else "") if x)

    start = ref()
    for q in paras:
        m = _SPART.match(q.text) or _FORM.match(q.text)
        size = sum(len(x.text) for x in take)
        if m and len(q.text) < 320:
            if take:
                yield _sched(p, start, take, head, dated)
            take = []
            part = ("Part " if _SPART.match(q.text) else "Form ") + m.group(1)
            head, item = "", ""
            start = ref()
            take.append(q)
            continue
        s = _SITEM.match(q.text)
        if take and (size + len(q.text) > LIMIT or size >= TARGET or (q.bold and size >= MIN_ALONE)):
            yield _sched(p, start, take, head, dated)
            take = []
        if q.bold and len(q.text) < 200:
            head = q.text
        if s and s.group(1).isdigit():
            item = s.group(1)
        if not take:
            start = ref()
        for piece in _split(q.text) if len(q.text) > LIMIT else [q.text]:
            if piece is q.text:
                take.append(q)
            else:
                r = type(q)(piece, q.page_from, q.page_to, q.notes, q.bold)
                if sum(len(x.text) for x in take) + len(piece) > LIMIT:
                    yield _sched(p, start, take, head, dated)
                    take = []
                take.append(r)
    if take:
        yield _sched(p, start, take, head, dated)


def _sched(p, ref, take, head, dated) -> Passage:
    heading = " > ".join(x for x in (f"{p.ref}: {p.heading}", head) if x)
    return _provision(ref, [ref, p.ref], take, heading, dated)
