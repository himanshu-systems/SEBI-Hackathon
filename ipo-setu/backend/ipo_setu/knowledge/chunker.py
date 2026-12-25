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
from typing import Iterable, Iterator

from . import numbering
from .readers import Page
from .textnorm import language

VERSION = 3             # of how documents are cut. Raise it with every change here: stored files are then cut again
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

def passages(pages: Iterable[Page]) -> Iterator[Passage]:
    """Stream passages from pages. Holds one passage in memory at a time."""
    trail: list[list] = []                  # [level, heading, page, label, whether a passage carries it yet]
    buf: list[tuple[str, int, str]] = []    # (text, page, label)
    table: list[tuple[str, int, str]] = []
    header: list[str] = []
    caption = ""
    last_para = ""
    bare = False                            # a heading came, and nothing under it yet

    def path() -> str:
        return " > ".join(h[1] for h in trail)

    def leave(level: int) -> None:
        """Go back up to this level. A heading that nothing stood under is a line of its own ("100% Book Built Issue")."""
        at = next((i for i, h in enumerate(trail) if h[0] >= level), len(trail))
        buf.extend((text, number, label) for _, text, number, label, carried in trail[at:] if not carried)
        del trail[at:]

    def emit(items, kind, prefix="") -> Iterator[Passage]:
        if not items:
            return
        for h in trail:
            h[4] = True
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
                lead = [caption if first else _opening(caption)] if caption else []
                if not first:
                    lead += header
                yield from emit(take, "table", "\n".join(lead))
                first = False
        table, header, caption = [], [], ""

    for page in pages:
        for b in page.blocks:
            if b.kind == "heading" and len(b.text) <= HEADING:
                yield from close_table()
                if sum(len(t) for t, _, _ in buf) >= MIN_ALONE:
                    yield from close_text()
                # what is too small to stand alone stays with what follows
                lvl = _level(b.text)
                leave(lvl)
                trail.append([lvl, b.text, page.number, page.label, False])
                last_para, bare = b.text, True
                continue
            bare = False
            if b.kind == "row":
                if not table:
                    # the line above a table is its caption ("Amount in ₹ lakhs") and changes what it means
                    caption = last_para if len(last_para) < 200 or len(last_para) < 700 and _ANNOUNCES.search(last_para) else ""
                    if buf and buf[-1][0] == caption:
                        buf.pop()               # it travels with the table instead
                    if buf and sum(len(t) for t, _, _ in buf) < MIN_ALONE:      # and so does the line that announces it
                        caption = "\n".join([*(t for t, _, _ in buf), *([caption] if caption else [])])
                        buf = []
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
    if bare:                                # the document ends with a heading: a line of its own
        leave(trail[-1][0])
    yield from close_text()
    leave(0)
    yield from close_text()


def _level(t: str) -> int:
    u = t.strip()
    if re.match(r"^(SECTION|CHAPTER|PART|SCHEDULE)\b", u, re.I):
        return 1
    if re.match(r"^ANNEXURE\b", u, re.I):       # stands inside a section: "GENERAL INFORMATION" does not belong to it
        return 3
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
_CLAUSE = re.compile(r"^(?:\(\d{1,3}[A-Z]?\)\s*)?\(?([a-z]{1,2}|[a-z]{3,4}(?=\)\s*[“\"]))\)")
_ROMAN = re.compile(r"[ivx]+")
_LIST_ENDS = re.compile(r"[.](?:[”\"’)])?$")
_ONE_MORE = re.compile(r"\b(?:and|or)$")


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
            if not follows or after == letter + "i":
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
    labels = letters([q.text for q in group])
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
    meta: dict = {"wef": max(c["wef"] for c in changes), "amendments": changes} if changes else {}
    return Passage(f"{lead}\n{text}" if lead else text, group[0].page_from, group[-1].page_to, "provision",
                   ref, list(dict.fromkeys(refs)), heading, "en", f"page {group[0].page_from}", meta)


_SPART = re.compile(r"^P(?:ART|art)\s+([A-Z](?:-?\d)?)\b")              # LODR: "SCHEDULE IV PART B: …"
_FORM = re.compile(r"^F(?:ORM|orm)\s+([A-H]{1,2})\s*[-–]")
_ANNEX = re.compile(r"^\W{0,2}A(?:NNEXURE|nnexure)\s*[-–]?\s*([IVX]+|\d+)\s*(?P<rest>.*)$", re.S)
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
    places = numbering.outline([(q.text, q.bold) for q in group])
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
        titled = q.bold and numbering.heading(q.text) and not (take and take[-1][0].text.endswith((":", ":-")))
        if take and (size + len(q.text) > LIMIT or size >= TARGET or size >= MIN_ALONE and titled
                     or new and len(at) == 1 and size >= TARGET * 0.45 or higher and size >= TARGET * 0.65
                     or new and not at and len(q.text) >= MIN_ALONE):                       # the letter goes on after its list
            yield passage()
            take = []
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
