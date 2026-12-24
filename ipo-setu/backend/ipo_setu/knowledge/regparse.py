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

from .pdftext import PdfFile


@dataclass
class Line:
    page: int
    text: str
    size: float
    bold: bool
    notes: list[int] = field(default_factory=list)   # footnotes referenced on this line


@dataclass
class Footnote:
    num: int
    page: int
    text: str


def read(source, *, progress=None) -> tuple[list[Line], list[Footnote]]:
    """Body lines (footnote markers stripped out and recorded) and the footnotes."""
    body: list[Line] = []
    notes: list[Footnote] = []
    with PdfFile(source) as pdf:
        sizes: Counter = Counter()
        for n in range(1, pdf.count + 1, max(1, pdf.count // 40)):
            for ln in pdf.page(n, superscripts=True).lines:
                sizes[round(ln.size, 1)] += len(ln.text)
        body_size = sizes.most_common(1)[0][0] if sizes else 12.0
        note_max = body_size - 1.4
        open_note: Footnote | None = None
        for n in range(1, pdf.count + 1):
            page = pdf.page(n, superscripts=True)
            if progress:
                progress(n, pdf.count)
            in_notes = False
            for ln in page.lines:
                text = ln.text.replace(" | ", " ").strip()
                if text.isdigit() and (ln.y > page.height * 0.9 or ln.y < page.height * 0.07):
                    continue                                        # the printed page number
                if not text and not ln.marks:
                    continue
                if ln.size <= note_max and (ln.marks or in_notes or open_note):
                    if ln.marks and not (in_notes and text[:1].islower()):
                        open_note = Footnote(ln.marks[0], n, text)
                        notes.append(open_note)
                    elif open_note:
                        open_note.text += " " + text
                    in_notes = True
                    continue
                if text:
                    body.append(Line(n, text, ln.size, ln.bold, ln.marks))
    return body, notes


# ---------------------------------------------------------------- amendment footnotes

_WEF = re.compile(r"w\.?\s*-?\s*e\.?\s*-?\s*f\.?\s*[:\-]?\s*(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{4})", re.I)
_ACT = re.compile(r"\b(Substituted|Inserted|Omitted|Renumbered|Re-numbered|Numbered|Deleted|Added)\b", re.I)
_BY = re.compile(r"\(((?:[A-Z][a-z]+ )*Amendment)\)\s*(?:Regulations|Rules),?\s*(\d{4})")
_BY2 = re.compile(r"\(Regulation\)\s*(\(?(?:[A-Z][a-z]+ )*Amendment\)?)\s*Rules,?\s*(\d{4})")
_PRIOR = re.compile(r"prior to (?:its |the |their |such )?(?:substitution|omission|amendment|deletion)"
                    r"[^“\"]{0,200}?(?:read|stood)[^“\"]{0,60}?(?:under|follows|below)?\s*[:,\-–;]*\s*[“\"]?(.*)$",
                    re.S | re.I)
_WORDS = re.compile(r"for (?:the )?(?:existing )?(?:words?|symbols?|figures?|numbers?|letters?|expression)[^“\"]*"
                    r"[“\"](.+?)[”\"]")


def amendment(note: Footnote) -> dict | None:
    """Parse one footnote into {action, by, wef, prior}. None when it is not an amendment."""
    t = " ".join(note.text.split())
    act, wef = _ACT.search(t), _WEF.search(t)
    if not act or not wef:
        return None
    d, m, y = (int(x) for x in wef.groups())
    if not (1 <= m <= 12 and 1 <= d <= 31):
        return None
    by = _BY.search(t) or _BY2.search(t)
    prior = _PRIOR.search(t)
    words = _WORDS.search(t)
    prior_text = prior.group(1).strip(" ”\"-“") if prior else None
    return {
        "note": note.num,
        "action": act.group(1).lower().replace("re-numbered", "renumbered"),
        "by": f"({by.group(1).strip('()')}) {by.group(2)}" if by else None,
        "wef": f"{y:04d}-{m:02d}-{d:02d}",
        "prior": prior_text or None,
        "priorWords": words.group(1) if words and not prior_text else None,
    }


# ---------------------------------------------------------------- structure

_CHAPTER = re.compile(r"^\W*CHAPTER\s+([IVXL]+)(?:\s*[-–]?\s*([A-Z]))?\b\s*[-–—:]?\s*(.*)$")
_SCHEDULE = re.compile(r"^\W*SCHEDULE\s+([IVXL]+)(?:\s*[-–]\s*([A-Z])\b)?\s*[-–—:]?\s*(.*)$|"
                       r"^\W{0,2}Schedule\s+([IVXL]+)()\s*[-–—:]\s*(\S.*)$")            # LODR XI and XII were put in later
_PART = re.compile(r"^\W*PART\s+([IVXA-H]+)\b\s*[-–—:]?\s*(.*)$")
_REG = re.compile(r"^\W{0,2}(\d{1,3}[A-Z]{0,2})\s?\.\s*(?=\S)(.*)$")
# after the last schedule: "Note: 1. The … Regulations, 2018 was published in the Gazette of India on …"
_HISTORY = re.compile(r"^\W*Notes?\W*$", re.I)
_PUBLISHED = re.compile(r"\bRegulations, \d{4},? (?:was|were) published in the Gazette", re.I)
_TIGHT = re.compile(r"\s+([,;:.)])")


@dataclass
class Provision:
    ref: str                       # "Reg 229", "Schedule V"
    kind: str                      # regulation | schedule
    number: str
    heading: str
    chapter: str = ""
    chapter_title: str = ""
    part: str = ""
    lines: list[Line] = field(default_factory=list)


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
    pending: list[Line] = []       # bold lines that may turn out to be the next heading
    in_schedules = False
    i = 0

    def run_on(j: int, limit: int) -> tuple[str, int]:
        """Collect the wrapped remainder of an all-capitals title."""
        got = []
        while j < min(len(body), i + limit) and _capitals(body[j].text) \
                and not any(x.match(body[j].text) for x in (_PART, _REG, _SCHEDULE)):
            got.append(body[j].text)
            j += 1
        return " ".join(got), j

    while i < len(body):
        ln = body[i]
        t = ln.text
        m = _SCHEDULE.match(t)
        if m and (ln.bold or _capitals(t)) and len(t) < 170:
            in_schedules = True
            more, i = run_on(i + 1, 5)
            number, letter, title = (g or "" for g in (m.groups()[:3] if m.group(1) else m.groups()[3:]))
            num = number + (f"-{letter}" if letter else "")
            cur = Provision(f"Schedule {num}", "schedule", num, _tidy(title + " " + more))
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
        m = _CHAPTER.match(t)
        if m and (ln.bold or _capitals(t)):
            chap = m.group(1) + (f"-{m.group(2)}" if m.group(2) else "")
            more, i = run_on(i + 1, 4)
            chap_title, part, cur, pending = _tidy(m.group(3) + " " + more), "", None, []
            continue
        m = _PART.match(t)
        if m and (ln.bold or _capitals(t)):
            more, i = run_on(i + 1, 3)
            part = _tidy(f"Part {m.group(1)}: {m.group(2)} {more}")
            cur, pending = None, []
            continue
        m = _REG.match(t)
        n = int(re.match(r"\d+", m.group(1)).group()) if m else 0
        letter = bool(m) and m.group(1)[-1:].isalpha()
        if m and (last < n <= last + 4 or (n == last and letter and out and out[-1].number != m.group(1))):
            # "...specified in Schedule / XIII." — a wrapped numeral, not part of the next heading
            while pending and re.fullmatch(r"[IVXL]+\.?", pending[0].text.strip()):
                pending = pending[1:]
            heading = _tidy(" ".join(p.text for p in pending[-3:]))
            if cur and pending and cur.lines[-len(pending):] == pending:
                del cur.lines[-len(pending):]          # the heading belongs to this regulation
            cur = Provision(f"{unit} {m.group(1)}", "regulation", m.group(1), heading, chap, chap_title, part)
            if m.group(2).strip(" []*"):
                cur.lines.append(Line(ln.page, m.group(2), ln.size, ln.bold, ln.notes))
            out.append(cur)
            last, pending = n, []
            i += 1
            continue
        pending = pending + [ln] if ln.bold else []
        if cur:
            cur.lines.append(ln)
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


def flow(lines: list[Line]) -> list[Para]:
    """Re-flow printed lines into paragraphs.

    A new paragraph starts at (1), (a), (i), a numbered item, Provided, Explanation, or a
    bold sub-heading; everything else is a wrapped line of the paragraph before it.
    """
    out: list[Para] = []
    for ln in lines:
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
    done = []
    for p in out:
        t = _TIGHT.sub(r"\1", re.sub(r"\s+", " ", _BRACKETS.sub("", p.text)).strip())
        done += [Para(piece, p.page_from, p.page_to, p.notes, p.bold) for piece in _NEXT_TERM.split(t) if piece.strip()]
    return done
