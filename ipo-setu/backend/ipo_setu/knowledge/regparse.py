"""Turn a SEBI consolidated-regulation PDF into structured provisions.

SEBI publishes each regulation as a consolidated PDF in which the law itself is set in one
size and the amendment history sits in smaller footnotes: who substituted what, with effect
from which date, and very often the wording it replaced. That layout is worth more than the
text alone, because it is a machine-readable version history — so this parser keeps the two
apart instead of flattening the page the way a plain text extraction does.

It runs both at build time (scripts/build_law_corpus.py) and inside the app, when a newly
amended regulation is imported on the Law updates page.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from .grid import Grid
from .pdftext import PdfFile
from .textnorm import is_row


@dataclass
class Line:
    page: int
    text: str
    size: float
    bold: bool
    notes: list[int] = field(default_factory=list)   # footnotes referenced on this line
    table: int = 0                                   # a row of the so-manieth table: "Size of the issue | Amount"


@dataclass
class Footnote:
    num: int
    page: int
    text: str
    said: str = ""                                   # what it put into the text for a time that is over


def read(source, *, progress=None) -> tuple[list[Line], list[Footnote]]:
    """Body lines (footnote markers stripped out and recorded) and the footnotes."""
    body: list[Line] = []
    notes: list[Footnote] = []
    until = tables = 0                                                  # the last page with lines of the last footnote
    with PdfFile(source) as pdf:
        sizes: Counter = Counter()
        for n in range(1, pdf.count + 1, max(1, pdf.count // 40)):
            for ln in pdf.page(n, superscripts=True).lines:
                sizes[round(ln.size, 1)] += len(ln.text)
        # the text is what is set largest and is not only a heading; the footnotes of an old law may be longer than its text
        small = max((s for s, much in sizes.items() if much > 0.2 * sizes.total()), default=12.0) - 1.4
        for n in range(1, pdf.count + 1):
            page = pdf.page(n, superscripts=True, tables=True)
            if progress:
                progress(n, pdf.count)
            lines = [ln for ln in page.lines if (ln.text.strip() or ln.marks) and not _page_number(ln, page.height)]
            open_note = notes[-1] if notes and until >= n - 1 and goes_on(notes[-1].text) else None
            first = _notes_begin(lines, page.foot, small, notes[-1].num + 1 if notes else 1, open_note is not None)
            foot = page.foot if page.foot is not None else lines[first].y if first < len(lines) else float("inf")
            rows = [row for i, g in enumerate(page.grids, tables + 1) for row in _rows(n, g, i)]
            tables += len(page.grids)
            for y, ln in sorted([*((ln.y, ln) for ln in lines), *rows], key=lambda x: x[0]):
                if y < foot:
                    if isinstance(ln, Line):
                        body.append(ln)
                    elif text := ln.text.replace(" | ", " ").strip():
                        body.append(Line(n, text, ln.size, ln.bold, ln.marks))
                    continue
                until = n
                if isinstance(ln, Line):                # a table in an earlier wording
                    if notes:
                        notes[-1].text += " " + ln.text
                    continue
                text = ln.text.replace(" | ", " ").strip()
                due = notes[-1].num + 1 if notes else 1
                if ln.led and due <= ln.marks[0] <= due + 4:
                    notes.append(Footnote(ln.marks[0], n, text))
                elif (m := re.match(rf"{due}\s+(?=[A-Z“\"(])", text)):                     # its number is set as large as its words
                    notes.append(Footnote(due, n, text[m.end():]))
                elif notes:
                    notes[-1].text += " " + text
    _full_size(body, notes)
    _over(body, notes)
    return body, notes


_TOLD = re.compile(r"^\W*(?:\d+\W*)?(?:Substituted|Inserted|Omitted|Re-?numbered|Deleted|Added)\s+(?:by|vide)\s+(?:the\s+)?(?:SEBI|Securities)\b", re.I)


def told_apart(body: list[Line], notes: list[Footnote]) -> float:
    """How well the footnotes were told from the text: every number in the text has its footnote, every footnote its place
    in the text, and none is taken for a line of the law."""
    marked, found = {k for ln in body for k in ln.notes}, {n.num for n in notes}
    everything = len(marked | found) + sum(1 for ln in body if _TOLD.match(ln.text))
    return len(marked & found) / everything if everything else 1.0


def _rows(page: int, g: Grid, table: int) -> list[tuple[float, Line]]:
    """The rows of a table and how far down the page they begin, because a table may stand in a cell of another one."""
    marks: dict[int, list[int]] = {}
    for row, number in g.notes:
        marks.setdefault(row, []).append(number)
    said = g.said()
    clauses = all(len(cells) == 2 and re.fullmatch(r"\W{0,2}\(\w{1,5}\)", cells[0]) for _, cells, _ in said)       # "(7) | Any provident fund …"
    out = [(g.ys[row], Line(page, (" " if clauses else " | ").join(cells), 0, bold, marks.pop(row, []), 0 if clauses else table)) for row, cells, bold in said]
    if out:
        out[-1][1].notes += [k for ks in marks.values() for k in ks]
    return out


def _page_number(ln, height: float) -> bool:
    text = ln.text.strip()
    return bool(ln.y > height * 0.9 or ln.y < height * 0.07) and (text.isdigit() or bool(_PAGE_OF.match(text)))


def goes_on(note: str) -> bool:
    """Whether a footnote is unfinished at the end of a page: a quotation is still open, or a sentence."""
    return note.count("“") > note.count("”") or note.count('"') % 2 == 1 or not re.search(r"[.;”\"’')\]\d]\s*$", note)


def _notes_begin(lines: list, foot: float | None, small: float, due: int, unfinished: bool) -> int:
    """The index of the first line that belongs to a page's footnotes.

    Word draws a line above them. A PDF that has lost it shows them only as small lines at the end of the page, and
    forms are set in the same small type. There the footnotes begin at the last line that opens with the next number;
    small lines above it belong to a footnote that goes on from the page before, or else to the text."""
    if foot is not None:
        return next((i for i, ln in enumerate(lines) if ln.y > foot), len(lines))
    start = len(lines)
    while start and lines[start - 1].size <= small:
        start -= 1
    if unfinished:
        return start
    for number in range(due, due + 5):
        begins = [i for i in range(start, len(lines)) if lines[i].led and lines[i].marks[0] == number and lines[i].text[:1] != "["]
        if begins:
            return begins[-1]
    return len(lines)


def _full_size(body: list[Line], notes: list[Footnote]) -> None:
    """Some footnote numbers are set as large as the text: "in relation to 63[***]share transfer". Such a number is one
    when a footnote of the page bears it, nothing else is marked with it, and a bracket follows at once."""
    marked = {k for ln in body for k in ln.notes}
    open_ = {(n.page, n.num) for n in notes if n.num not in marked}
    for ln in body:
        def taken(m: re.Match, ln=ln) -> str:
            if (ln.page, int(m[0])) not in open_:
                return m[0]
            open_.discard((ln.page, int(m[0])))
            ln.notes.append(int(m[0]))
            return ""
        ln.text = re.sub(r"(?<![\w.,/-])\d{1,4}(?=\[)", taken, ln.text)


def _over(body: list[Line], notes: list[Footnote]) -> None:
    """What was put in "for the period from 01.06.2020 to 31.12.2020" still stands in SEBI's print, though it is no longer
    the law. It leaves the text, between the brackets that mark it, and is kept with its footnote."""
    today = max((_date(n.text) for n in notes), default="")
    for n in notes:
        if not (m := _FOR.search(n.text)) or not "" < _day(m[4], m[5], m[6]) < today:
            continue
        at = next((i for i, ln in enumerate(body) if n.num in ln.notes and ln.text.startswith("[")), len(body))
        depth, end = 0, at
        for end in range(at, min(len(body), at + 80)):
            depth += body[end].text.count("[") - body[end].text.count("]")
            if depth <= 0:
                break
        if at in (0, len(body)) or depth or not body[end].text.endswith("]"):
            continue                                    # not where it begins and ends: it stays, and its dates are said
        while end + 1 < len(body) and body[end].table and body[end + 1].text[:1] in "#*" and body[end + 1].text[:3] != "***":
            end += 1                                    # "# to be read as …" under the table
        n.said = "\n".join(_BRACKETS.sub("", ln.text) for ln in body[at:end + 1])
        body[at - 1].notes += [k for ln in body[at:end + 1] for k in ln.notes]
        del body[at:end + 1]


# ---------------------------------------------------------------- amendment footnotes

_DAY = r"(\d{1,2})\s?[.\-/]\s?(\d{1,2})\s?[.\-/]\s?(\d{4})"
_SPOKEN = r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})"
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_FROM = r"(?:w\.?\s*-?\s*e\.?\s*-?\s*f\b\.?\s*[:\-]?\s*(?:from\s+)?|\bdated\s+)"
_FOR = re.compile(rf"\bfor the period from {_DAY} to {_DAY}", re.I)
_WEF, _WEF_SPOKEN = re.compile(_FROM + _DAY, re.I), re.compile(_FROM + _SPOKEN, re.I)
_ACT = re.compile(r"\b(Substituted?|Inserted|Omitted|Re-?numbered|Numbered|Deleted|Added|Renamed|converted|placed)\b", re.I)
_ACTIONS = {"substitute": "substituted", "re-numbered": "renumbered", "converted": "changed", "placed": "moved"}
_BY = re.compile(r"\(((?:[A-Z][a-z]+ )*Amendment)\)\s*\(?(?:Regulations|Rules)\)?,?\s*(\d{4})")
_BY2 = re.compile(r"\(Regulation\)\s*(\(?(?:[A-Z][a-z]+ )*Amendment\)?)\s*Rules,?\s*(\d{4})")
_SAME = re.compile(r"\bibid\b", re.I)
_QUOTED = "[“”\"‘]"
_PRIOR = re.compile(r"\b(?:prior to|before)\s+(?:(?:its|the|their|such)\s+)?(?:substitution|omission|amendment|deletion|this)\b"
                    rf"[^“”\"‘]{{0,260}}?(?:(?={_QUOTED})|(?:under|follows|below)\s*[:,;\-–]+\s*)(.*)$", re.S | re.I)
_WHOLE = re.compile(r"prior to (?:its |the |their )?omission,?\s*(?:the\s+)?(?:existing\s+)?regulation\s+(\d+[A-Z]*)\s+read", re.I)
_NAMED = r"(?:existing )?(?:words?|symbols?|figures?|numbers?|letters?|expression|phrase|date)[^“”\"‘]*"
_SAID = r"(?:[“”\"]\s*([^“”\"]+)|‘([^‘’]+)’)"
_WORDS = re.compile(rf"\bfor\s+(?:the\s+)?(?:{_NAMED}|following\W*|items?\s+)?{_SAID}|"       # substituted for the words “…”
                    rf"^\W*(?:omitted\s+)?(?:the\s+)?{_NAMED}{_SAID}", re.I)                 # the words “…” omitted


def _inside(quoted: str) -> str:
    """An earlier wording without the quotation marks around it. Marks that belong to it stay, in pairs."""
    q = quoted.strip(" -–")
    if q[:1] and q[0] in "“”\"‘":
        q = q[1:].lstrip()
    if (m := re.search(r"\s*[“”\"’]\s*[.;,]*\s*$", q)) and (
            m[0].strip()[0] in "“’" or q.count("”") > q.count("“") or q.count('"') % 2):
        q = q[:m.start()]
    return q


def _date(text: str) -> str:
    """The day from which an amendment applies, or "" when the footnote gives none that exists."""
    if m := _WEF.search(text) or _FOR.search(text):
        return _day(*m.groups()[:3])
    m = _WEF_SPOKEN.search(text)
    return _day(m[2], _MONTHS.index(m[1].lower()) + 1, m[3]) if m else ""


def _day(d, month, y) -> str:
    try:
        return date(int(y), int(month), int(d)).isoformat()
    except ValueError:                                  # "w.e.f. 24.27.2018"
        return ""


def amendment(note: Footnote, before: dict | None = None) -> dict | None:
    """Parse one footnote into {action, by, wef, prior}. None when it is not an amendment. ``before`` is what the footnote
    before it said, for "Inserted, ibid."."""
    t = " ".join(note.text.replace("\x02", "-").split())
    head = re.split(r"[Pp]rior to |[“\"]", t)[0] or t
    act, same = _ACT.search(head) or _ACT.search(t), _SAME.search(t[:60])
    by, wef = _BY.search(t) or _BY2.search(t), _date(t)
    if not act and not same or not (by or wef or same):
        return None
    prior, words, whole = _PRIOR.search(t), _WORDS.search(t), _WHOLE.search(t)
    prior_text = _inside(prior.group(1)) if prior else None
    done = act.group(1).lower() if act else (before or {}).get("action") or "changed"
    if whole and (its := re.match(r"(\d{1,3}[A-Z]*)\b", prior_text or "")):
        whole = its                                     # "Regulation 29N read as under: “292N (1) Zero Coupon …"
    out = {
        **({"at": f"Reg {whole[1]}"} if whole else {}),
        "note": note.num,
        "action": _ACTIONS.get(done, done),
        "by": f"({by.group(1).strip('()')}) {by.group(2)}" if by else None,
        "wef": wef,
        "prior": prior_text or None,
        "priorWords": next(filter(None, words.groups()), "").strip() or None if words and not prior_text else None,
    }
    if m := _FOR.search(t):
        out["until"] = _day(m[4], m[5], m[6])
        if note.said:
            out |= {"action": "ended", "prior": note.said}
    if same and before:
        out["by"], out["wef"] = out["by"] or before["by"], out["wef"] or before["wef"]
    return out


def amendments(notes: list[Footnote]) -> dict[int, dict]:
    """What every footnote says about the history of the text, by its number."""
    out: dict[int, dict] = {}
    last = None
    for n in notes:
        if a := amendment(n, last):
            out.setdefault(n.num, a)
            last = a
    return out


# ---------------------------------------------------------------- structure

_CHAPTER = re.compile(r"^\W*CHAPTER\s+([IVXL]+)(?:\s*[-–]?\s*([A-Z]))?\b\s*[-–—:]?\s*(.*)$")
_SCHEDULE = re.compile(r"^\W*SCHEDULE\s+([IVXL]+)(?:\s*[-–]\s*([A-Z])\b)?\s*[-–—:]?\s*(.*)$|"
                       r"^\W{0,2}Schedule\s+([IVXL]+)()\s*[-–—:]\s*(\S.*)$")            # LODR XI and XII were put in later
_PART = re.compile(r"^\W*PART\s+([IVXA-H]+)\b\s*[-–—:]?\s*(.*)$")
_REG = re.compile(r"^\W{0,2}(\d{1,3}[A-Z]{0,2})\s?\.\s*(?=\S)(.*)$")
_REG_BARE = re.compile(r"^\W{0,2}(\d{1,3}[A-Z]{1,2})\s+(?=[A-Z(\[])(.*)$")          # "292A In this Chapter": put in later, without a stop
# after the last schedule: "Note: 1. The … Regulations, 2018 was published in the Gazette of India on …"
_HISTORY = re.compile(r"^\W*Notes?\W*$", re.I)
_PUBLISHED = re.compile(r"\bRegulations, \d{4},? (?:was|were) published in the Gazette", re.I)
_TIGHT = re.compile(r"\s+([,;:.)])")


@dataclass
class Provision:
    """A regulation, a rule or a schedule with its printed lines."""
    ref: str                       # "Reg 229", "Schedule V"
    kind: str                      # regulation | schedule
    number: str
    heading: str
    chapter: str = ""
    chapter_title: str = ""
    part: str = ""
    lines: list[Line] = field(default_factory=list)
    about: dict[int, str] = field(default_factory=dict)     # footnotes to the headings above it -> which heading


def provisions(body: list[Line], *, unit: str = "Reg") -> list[Provision]:
    """Split the body into regulations and schedules.

    A regulation starts on `229.` only when the number moves forward by a small step from the
    previous one. Lists inside a regulation also start `1.` / `2.`, and without that check
    every one of them would be taken for a new regulation.
    """
    out: list[Provision] = []
    cur: Provision | None = None
    chap = chap_title = part = ""
    last = 0
    titles: dict[int, str] = {}    # footnotes to the names of chapters and parts that no regulation has followed yet
    pending: list[Line] = []       # bold lines that may turn out to be the next heading
    in_schedules = False
    i = 0

    def run_on(j: int, limit: int) -> tuple[str, int]:
        """Collect the wrapped remainder of an all-capitals title."""
        got = []
        while j < min(len(body), i + limit) and _capitals(body[j].text) and not body[j].table \
                and not any(x.match(body[j].text) for x in (_PART, _REG, _SCHEDULE)):
            got.append(body[j].text)
            j += 1
        return " ".join(got), j

    while i < len(body):
        ln = body[i]
        t = ln.text
        m = _SCHEDULE.match(t)
        if m and (ln.bold or _capitals(t)) and len(t) < 170 and not ln.table:
            in_schedules = True
            at = i
            more, i = run_on(i + 1, 5)
            number, letter, title = (g or "" for g in (m.groups()[:3] if m.group(1) else m.groups()[3:]))
            num = number + (f"-{letter}" if letter else "")
            cur = Provision(f"Schedule {num}", "schedule", num, _tidy(title + " " + more),
                            about={k: f"the title of Schedule {num}" for x in body[at:i] for k in x.notes})
            out.append(cur)
            pending, part = [], ""
            continue
        if in_schedules:
            if ln.bold and _HISTORY.match(t) and _PUBLISHED.search(" ".join(x.text for x in body[i + 1:i + 5])):
                while cur and cur.lines and cur.lines[-1].bold and _capitals(cur.lines[-1].text):
                    cur.lines.pop()             # who signed the regulations
                cur = Provision("Amendment history", "schedule", "", "Amendment history")
                out.append(cur)
            if cur:
                cur.lines.append(ln)
            i += 1
            continue
        if ln.table:
            pending = []
            if cur:
                cur.lines.append(ln)
            i += 1
            continue
        m = _CHAPTER.match(t)
        if m and (ln.bold or _capitals(t)):
            chap = m.group(1) + (f"-{m.group(2)}" if m.group(2) else "")
            at = i
            more, i = run_on(i + 1, 4)
            titles |= {k: f"Chapter {chap}" for x in body[at:i] for k in x.notes}
            chap_title, part, cur, pending = _tidy(m.group(3) + " " + more), "", None, []
            continue
        m = _PART.match(t)
        if m and (ln.bold or _capitals(t)):
            at = i
            more, i = run_on(i + 1, 3)
            part = _tidy(f"Part {m.group(1)}: {m.group(2)} {more}")
            titles |= {k: f"Chapter {chap}, Part {m.group(1)}" for x in body[at:i] for k in x.notes}
            cur, pending = None, []
            continue
        m = _REG.match(t)
        if not m and (m := _REG_BARE.match(t)) and not (
                out and re.fullmatch(rf"{last}[A-Z]*", m.group(1)) and out[-1].number < m.group(1)
                and not _REFTAIL.search(_BRACKETS.sub("", body[i - 1].text))):
            m = None
        n = int(re.match(r"\d+", m.group(1)).group()) if m else 0
        letter = bool(m) and m.group(1)[-1:].isalpha()
        if m and (last < n <= last + 4 or (n == last and letter and out and out[-1].number != m.group(1))):
            # "...specified in Schedule / XIII." — a wrapped numeral, not part of the next heading
            while pending and re.fullmatch(r"[IVXL]+\.?", pending[0].text.strip()):
                pending = pending[1:]
            heading = _tidy(" ".join(p.text for p in pending[-3:]))
            if cur and pending and cur.lines[-len(pending):] == pending:
                del cur.lines[-len(pending):]          # the heading belongs to this regulation
                cur.lines += [p for p in pending if p.notes and not _BRACKETS.sub("", p.text).strip()]     # but "[***]" does not
            cur = Provision(f"{unit} {m.group(1)}", "regulation", m.group(1), heading, chap, chap_title, part, about=titles)
            titles = {}
            if m.group(2).strip(" []*"):
                titled = [k for p in pending[-3:] if _BRACKETS.sub("", p.text).strip() for k in p.notes]
                cur.lines.append(Line(ln.page, m.group(2), ln.size, ln.bold, titled + ln.notes))
            out.append(cur)
            last, pending = n, []
            i += 1
            continue
        pending = pending + [ln] if ln.bold else []
        if cur:
            cur.lines.append(ln)
        elif not _BRACKETS.sub("", t).strip():                  # "[***]" right under a heading: what was the first regulation there
            titles |= {k: f"Chapter {chap}{', ' if part else ''}{part.split(':')[0]}" for k in ln.notes}
        i += 1
    return out


def _capitals(t: str) -> bool:
    letters = [c for c in t if c.isalpha()]
    return len(letters) > 3 and sum(c.isupper() for c in letters) / len(letters) > 0.85


def _tidy(s: str) -> str:
    s = re.sub(r"\[?\*{1,3}\]?", "", s)
    s = re.sub(r"\s+", " ", s.replace("[", "").replace("]", "")).strip(" -–:;.")
    return _TIGHT.sub(r"\1", s)


_LEAD = re.compile(r"^[\[\]\s.;:,“”\"*]{0,8}(?=\()")        # "[.] [(3) In an issue…": amendment brackets
# "…in terms of sub-regulation" / "(1) of this regulation": the wrapped half of a cross-reference
_REFTAIL = re.compile(r"\b(?:sub-?)?(?:regulation|clause|section|rule|paragraph|para|item|proviso|explanation)s?"
                      r"(?:\s*\(?[\dA-Za-z]{1,4}\)?(?:\s*\(\w{1,4}\))*\s*(?:,|and|or|to|&))*\s*$|"
                      r"\b(?:regulation|section|rule)\s+\d{1,3}[A-Z]{0,2}\s*$", re.I)
_PAGE_OF = re.compile(r"^Page\s+\d+\s+of\s+\d+$", re.I)
_BRACKETS = re.compile(r"\[?\s*\*{3}\s*\]?|[\[\]]")        # "[***]" marks omitted text
# "(aaa) “self-certified syndicate bank” means …; (bbb) “selling shareholder(s)” means …" is printed as one paragraph
_NEXT_TERM = re.compile(r"(?<=[;.])\s*(?=\([a-z]{1,4}\)\s*[“\"][^”\"]{2,80}[”\"]\s*(?:shall\s+)?(?:means?|includes?|has|have)\b)")
_START = re.compile(r"^\W{0,2}(?:\((?:\d{1,3}[A-Z]?|[a-z]{1,2}|[ivxl]+|[A-Z]{1,2})\)|\d{1,3}[.)]\s|[A-Z][.)]\s|"
                    r"[a-z][.)]\s|[ivx]+[.)]\s|Provided\b|Explanation\b|Illustration\b|Note\b|F(?:orm|ORM)\s+[A-H]{1,2}\s*[-–]|P(?:art|ART)\s+[A-Z]\d?\s*[-–]|"
                    r"\d{1,2}\s\([a-z]\)\s*\([ivx]\)|[ivx]{2,4}\.(?=[a-z]{3})|[A-Z]\.(?=[A-Z][a-z]{2})|We (?:also )?enclose\b|[•➢✓])")


@dataclass
class Para:
    text: str
    page_from: int
    page_to: int
    notes: list[int]
    bold: bool
    table: int = 0
    head: str = ""              # of a row further down in a table: what stands over its columns, and over its group of rows


def flow(lines: list[Line]) -> list[Para]:
    """Re-flow printed lines into paragraphs.

    A new paragraph starts at (1), (a), (i), a numbered item, Provided, Explanation, or a
    bold sub-heading; everything else is a wrapped line of the paragraph before it.
    """
    out: list[Para] = []
    for ln in lines:
        if ln.table or out and out[-1].table:
            out.append(Para(ln.text if ln.table else _LEAD.sub("", ln.text), ln.page, ln.page, list(ln.notes), ln.bold, ln.table))
            continue
        text = _LEAD.sub("", ln.text)
        if _PAGE_OF.match(text.strip()):
            continue
        starts = bool(_START.match(text)) and not (out and text.lstrip().startswith("(")
                                                   and _REFTAIL.search(_BRACKETS.sub("", out[-1].text[-90:])))
        new = not out or starts or ln.bold != out[-1].bold
        if new and out and ln.bold and not starts and out[-1].bold:
            new = False
        if new:
            out.append(Para(text, ln.page, ln.page, list(ln.notes), ln.bold))
        else:
            p = out[-1]
            p.text += ("" if p.text.endswith("-") else " ") + ln.text
            p.page_to = ln.page
            p.notes += ln.notes
    done: list[Para] = []
    left: list[int] = []                                    # footnotes of a paragraph of which only "[***]" is left
    for p in out:
        t = _TIGHT.sub(r"\1", re.sub(r"\s+", " ", _BRACKETS.sub("", p.text)).strip())
        if p.table:
            t = re.sub(r"(?: \|)+$", "", t)                 # the last column was omitted
        pieces = [piece for piece in ([t] if p.table else _NEXT_TERM.split(t)) if piece.strip(" |")]
        if pieces:
            done += [Para(piece, p.page_from, p.page_to, (left if i == 0 else []) + p.notes, p.bold, p.table) for i, piece in enumerate(pieces)]
            left = []
        elif done:
            done[-1].notes = done[-1].notes + p.notes
        else:
            left += p.notes
    columns = group = ""
    for before, p in zip([None, *done], list(done)):
        if not p.table:
            continue
        if p.bold and p.text == columns and before.table:
            before.notes = before.notes + p.notes           # overleaf the heads are printed once more
            done.remove(p)
            continue
        cells, figures = is_row(p.text), re.search(r"(?:^|\| )[\d,.%₹ ]+(?: \||$)", p.text)
        first = before is None or not before.table or before.table != p.table and p.bold
        if first:
            columns = group = ""                            # but a table that goes on overleaf keeps its heads
        p.head = "\n".join(x for x in (columns, group if cells else "") if x)
        if not cells:
            group = p.text                                  # "Promoter(s)", alone in its row
        elif not figures and (first or p.bold and not columns):
            columns, group = p.text, ""
    return done
