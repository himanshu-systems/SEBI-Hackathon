"""Ranking pieces shared by the law library and the document library."""
from __future__ import annotations

import itertools
import math
import re
import sqlite3
from typing import Callable, Iterable, Sequence

from .textnorm import BEGINS, ENDS, any_spelling, cells_of, fold, is_row

# FTS5 treats combining vowel signs as separators by default, which shatters every Indian
# script ("कंपनी" becomes three fragments). Categories Mn and Mc must be declared word characters.
TOKENIZER = "porter unicode61 remove_diacritics 0 categories 'L* N* Co Mn Mc'"
RRF_K = 60


def match_any(words: Iterable[str], prefix: bool = False) -> str:
    """An FTS5 query for any of the words. Quoted, so nothing in a question is read as syntax."""
    tail = "*" if prefix else ""
    return " OR ".join('"{}"{}'.format(w.replace('"', ""), tail) for w in dict.fromkeys(words) if w.strip('" '))


def fuse(lists: Sequence[tuple[Sequence, float]]) -> dict:
    """Weighted reciprocal-rank fusion. Ranks, not scores, because BM25 and cosine do not share a scale."""
    out: dict = {}
    for items, weight in lists:
        for rank, key in enumerate(items):
            out[key] = out.get(key, 0.0) + weight / (RRF_K + rank + 1)
    return out


def idf(count: int, total: int) -> float:
    return math.log(1 + (total - count + 0.5) / (count + 0.5))


def fts_ready() -> bool:
    try:
        sqlite3.connect(":memory:").execute(f'CREATE VIRTUAL TABLE t USING fts5(x, tokenize="{TOKENIZER}")')
        return True
    except sqlite3.OperationalError:
        return False


# ------------------------------------------------------------------ re-ranking inside company documents

_FY = re.compile(r"\b(?:fy|f\.y\.|fiscals?|financial years?|fin\.? years?|year ended|years? ending)\s*(?:ended\s*)?"
                 r"(?:march 31,? ?|31(?:st)? march,? ?)?'?(20\d\d|\d\d)(?:\s*-\s*(\d{4}|\d\d))?\b", re.I)
_SPAN = re.compile(r"\b(20\d\d)\s*-\s*(20)?(\d\d)\b(?!\s*-)")
_MARCH = re.compile(r"\b(?:march\s*31(?:st)?|31(?:st)?\s*march|31[./-]0?3)[,./ -]*\s*(20\d\d|\d\d)\b", re.I)
_YEAR = re.compile(r"(?<![\w,.])(20[0-4]\d)(?![\w,])")


def fiscal_years(text: str, *, loose: bool = False) -> set[int]:
    """Fiscal years mentioned, by the year they end in: FY 2024-25, FY25 and 31 March 2025 are all 2025."""
    out: set[int] = set()
    for m in _FY.finditer(text):
        last = m.group(2) or m.group(1)
        out.add(int(last) % 100 + 2000)
    for m in _SPAN.finditer(text):
        if int(m.group(3)) == (int(m.group(1)) + 1) % 100:
            out.add(int(m.group(1)) + 1)
    out |= {int(m.group(1)) % 100 + 2000 for m in _MARCH.finditer(text)}
    if loose and not out:
        out |= {int(m.group(1)) for m in _YEAR.finditer(text)}
    return out


# Words that say which column or how much, not which line.
_NOT_LINE = set("""financial year years fy fiscal period ended march total amount value number company companys rs lakh lakhs
crore crores december january 31 share percent percentage""".split())


_PERSON = re.compile(r"(?<![\w’'])[A-Z][A-Za-z’'.&-]*(?: (?:of |and )?[A-Z][A-Za-z’'.&-]*)+")
# Words written with a capital in an offer document that are nobody's name.
_TITLES = set("""a account accounts act additional agency agent allotment and annexure annual applicable applicant applicants application april articles asba assistant associate
association audit august auditor auditors bank banker bankers basis bid bidder bidders board book branch broker brokers business ca capital centre certificate chair chairman
chairperson chief collection committee committees companies company compliance consent corporate corporation customer customers date december demat department depositories
depository deputy designated designation details development director directors document documents dr draft equity escrow exchange exchanges executive february finance
financial firm fiscal form founder fresh fund general government group guidelines head herring icdr id in independent india indian individual information institutional investor investors issue
issuer it january july june key law lead lead legal limited listing llp ltd maker manager managerial managers managing march market material may member members memorandum merchant ministry mobile mr
mrs ms name net nominee non november number object objects october of offer office officer operations opening our owner page paid participant participants partner party peer period person personnel
portion president price private proceeds promoter promoters prospectus public qib red redressal registered registrar registration regulation regulations related relationship relevant remuneration report
reserve retail return revenue rta rtas rules running schedule scheme scsb scsbs sebi secretary section sections securities senior september share shareholder shareholders shares sheet sme smt
sponsor stakeholders state statement statutory stock sub supplier suppliers syndicate table terms the this to tax transfer trust understanding underwriter underwriters unit upi vice we website whole-time working""".split())
_NAMED = re.compile(r"\b(?:mr|ms|mrs|shri|smt|dr|m/s)\b\.?|contact person|(?:e-?mail(?: id)?|website) *[:|]|\S@\w|\bllp\b|private limited|"
                    r"pvt\.? ltd|& (?:co|associates)\b|bank (?:ltd|limited)|" + BEGINS + "(?:" + any_spelling("श्री|શ્રી|শ্রী|ஸ்ரீ|திரு|శ్రీ|ಶ್ರೀ|ശ്രീ|ਸ਼੍ਰੀ|ଶ୍ରୀ") + ")" + ENDS)
_MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
_DATED = re.compile(rf"\b{_MONTH} +\d{{1,2}},? +(?:19|20)\d\d|\b\d{{1,2}}(?:st|nd|rd|th)? +(?:of +)?{_MONTH},? +(?:19|20)\d\d|"
                    r"\b\d{1,2}[./-]\d{1,2}[./-](?:19|20)\d\d\b")
_SHARE = re.compile(r"%|\bper ?cent|\bpercentage|\bmargin|\bratio|\bgrowth|\bshare of\b")
_PLACED = re.compile(r"(?<![\w.,/-])[1-9]\d{2} ?\d{3}(?![\w,/]|\.\d)|\b(?:district|tehsil|taluk|sector[- ]\d|plot no|village|nagar|andhra|assam|bihar|goa|gujarat|haryana|"
                     r"himachal|jharkhand|karnataka|kerala|madhya|maharashtra|odisha|punjab|rajasthan|tamil nadu|telangana|uttar pradesh|uttarakhand|bengal|delhi)\b")
# What stands under "The Patents Act, 1970" is what a law says, not what the company has.
_STATUTE = re.compile(r"\W*(?:\(?(?:\d{1,2}|[a-z]|[ivx]{1,4})[.)] *)?(?:(?!per\b|under\b|with\b|by\b|vs?\b|against\b|pursuant\b)[\w&’'()/,-]+ ){1,14}(?:acts?|codes?|rules|regulations|ordinance|sanhita|scheme|policy|bill)"
                      r"(?: of india)?,? *\(?(?:19|20)\d\d\b.{0,60}")
_ASKS_LAW = re.compile(r"\b(?:acts?|laws?|rules?|regulat\w+|legal\w*|legislation|statut\w+|codes?|compl(?:y|ies|iance)|licen[cs]\w*|permi\w+|approv\w+|regist\w+|sections?|polic(?:y|ies)|schemes?)\b")
# "PAN of the company" is not the promoter's.
AHEAD = re.compile(r"\b(?:will|going to|propos\w+|plan(?:s|ned|ning)?|intend\w*|upcoming|future)\b")
_COMPANYS = re.compile(r"\bof (?:the|our|this|your) (?:company|issuer|firm|business)\b|\b(?:company|issuer|firm)(?:'s|’s)")
_OTHERS = re.compile(r"\b(promoters?|directors?|managerial|management|peers?|registrar|lead manager|bankers?|auditors?|shareholders?|customers?|suppliers?|group compan(?:y|ies))\b")


_YEAR_WORD = re.compile(r"(?:fy)?'?(?:20)?\d\d|(?:fy)?20\d{4}")


def is_column_word(unit: tuple[str, ...]) -> bool:
    return all(x in _NOT_LINE or x.isdigit() or _YEAR_WORD.fullmatch(x) for x in unit)


def says(unit: tuple[str, ...], text: str, years: set[int], present: Callable[[tuple, str], bool]) -> bool:
    """``present``, except that a year is found however it is written: FY2025 in "March 31, 2025"."""
    if years and len(unit) == 1 and _YEAR_WORD.fullmatch(unit[0]):
        return bool(years & fiscal_years(text, loose=True))
    return present(unit, text)


_COUNT = r"(?:\d[\d,]*|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|no|nil)"


def general_law(heading: str, question: str) -> bool:
    """Whether a passage only describes a law, while the question is not about laws."""
    return bool(_STATUTE.fullmatch(heading.rsplit(" > ", 1)[-1].strip())) and not _ASKS_LAW.search(question)


# Words that carry little by themselves. A passage may answer without them: "how much comes from the top five customers".
_LIGHT = set("""came come comes coming taken take takes taking took gave give given gives put kept keep keeps name names named people person
persons own owned owns does done got getting total various different exact exactly currently now today present new proposed planned one two
three four five six seven eight nine ten""".split())


_BESIDE = set("""a also an and appointed are as been being by currently designated has her him his is its m mr mrs ms named namely of our presently s
shri smt than the them to was were who whom""".split())


def names_one(text: str, units: Sequence[tuple[str, ...]], present: Callable[[tuple, str], bool]) -> bool:
    """Does a line say who it is? "Meenakshi Sundaram is the Managing Director" and "Registrar to the Issue | Kaveri Fintech
    Limited" do. "Secured on the guarantee of the Managing Director" does not, nor does "the Memorandum of Understanding with
    the Registrar", though it has capitals: the name stands right beside the office. ``text`` with its capitals."""
    asked = [u for u in units if not light(u) and u[0] not in ("company", "issuer", "firm", "business")] or list(units)
    for line in _SENTENCE.split(text):
        if not all(present(u, fold(line)) for u in asked):
            continue
        for m in _PERSON.finditer(line):
            own = [w for w in re.findall(r"[a-z]+", m.group().lower()) if w not in _TITLES and not any(present(u, w) for u in asked)]
            if len(own) < 2 and not (own and re.search(r"\b(?:limited|ltd|llp|bank|company|co)\b", m.group(), re.I)):
                continue
            near = _beside(line[m.end():m.end() + 90]) + " " + _beside(line[max(0, m.start() - 90):m.start()], back=True)
            if all(present(u, near) or u[0].startswith("bank") and present(u, fold(m.group())) for u in asked):
                return True
    return False


def _beside(text: str, back: bool = False) -> str:
    """The words of an office that follow a name, or with ``back`` go before it, up to the first word that is of neither kind."""
    words = re.findall(r"[a-z]+(?:-[a-z]+)*", text.lower())
    return " ".join(itertools.takewhile(lambda w: w in _BESIDE or w in _TITLES or w.startswith("independ"), reversed(words) if back else words))


_IN = re.compile(r"\b(?:in|at|near|from|around) (?:the )?((?:[A-Z][a-z]{2,}(?:, | and | )?)+)")
_SENTENCE = re.compile(r"\n|(?<=[a-z)]\.)\s")


def _whereabouts(text: str, said: Callable[[str], float]) -> float:
    """How well a passage says where, 0 to 1: up to three places, counted as far as the line they stand in speaks of the
    thing. "Six EBOs in Hyderabad" tells where the new ones open, "14 outlets in Kerala" where the old ones are. In a table
    the thing stands in the heading. ``text`` with its capitals."""
    best = 0.0
    for x in _SENTENCE.split(text):
        found = len(_PLACED.findall(fold(x))) + sum(w.lower() not in _TITLES for m in _IN.finditer(x) for w in re.findall(r"[A-Z][a-z]+", m[1]))
        if found:
            best = max(best, min(3, found) / 3 * (1.0 if is_row(x) else said(fold(x))))
    return best


def light(unit: tuple[str, ...]) -> bool:
    return all(x in _LIGHT for x in unit)


def rerank(fused: dict, rows: dict, units: list[tuple[str, ...]], *, weight: Callable[[tuple], float],
           present: Callable[[tuple, str], bool], tokens: Callable[[str], list[str]], question: str, expects: str,
           counted: tuple[str, ...] = (), also: dict | None = None) -> dict:
    """Order candidates by what they actually say.

    ``rows[id]`` has a folded heading and body. Rank fusion decides who is considered; this
    decides who comes first: the share of the things asked about that are found (rare ones count
    for more), a table line whose label *is* the thing asked about, the right year, words that
    stand together in the question standing together in the passage, and, for "how many
    directors", a number right before "directors". ``also`` has the documents' own abbreviations:
    "EBO" says all three words of "exclusive brand outlets", and says them together. ``rows[id]["text"]``, wanted for
    "who" and "where", is the passage with its capitals.
    """
    if not fused:
        return {}
    top = max(fused.values())
    w = {u: weight(u) * (0.3 if light(u) else 1.0) for u in units}
    total = sum(w.values()) or 1.0
    line = [u for u in units if not is_column_word(u)]
    heavy = [u for u in line if w[u] >= 0.5 * max(w.values())]

    def said(x: str) -> float:
        return sum(w[u] for u in units if says(u, x, asked_years, present)) / total
    asked_years = fiscal_years(question, loose=True)
    flat = [x for u in line for x in u]
    small = r"(?:(?:of|to|the|and|for|in|on|our|a|an)\W+){0,3}"
    pairs = [(a, b, [o for o in (also or {}).get((a,), ()) if o in also.get((b,), ())]) for a, b in zip(flat, flat[1:]) if a != b]
    ahead = bool(AHEAD.search(question))
    out = {}
    for key, base in fused.items():
        row = rows.get(key)
        if row is None:
            continue
        body = row["body"]
        whole = row["heading"].rsplit(" > ", 1)[-1] + " \n " + body
        score = 0.55 * base / top + said(whole)
        if pairs:
            score += 0.35 * sum(re.search(rf"(?<!\w){_stem(a)}\w*\W+(?:\w+\W+|{small}){_stem(b)}", whole) is not None or any(present(o, whole) for o in short)
                                for a, b, short in pairs) / len(pairs)
        if line and expects != "name":
            score += 0.7 * _label(line, body, tokens, present, bool(_SHARE.search(question)))
        if asked_years:
            score += 0.25 if asked_years & fiscal_years(whole) else 0.0
        if counted and any(re.search(rf"(?<![\w,.]){_COUNT}\W+(?:\w+\W+){{0,2}}{_stem(n)}", body)
                           for n in counted):
            score += 0.35
        if expects == "name":                               # "who is the registrar" wants a name, not a rule
            headed = bool(line) and all(present(u, row["heading"].rsplit(" > ", 1)[-1]) for u in line) and _NAMED.search(body)
            score += 0.45 if headed or line and names_one(row.get("text", ""), line, present) else 0.35 if _NAMED.search(body) else 0.0
        if expects in ("amount", "duration") and not re.search(r"\d", body):
            score -= 0.25
        if expects == "date" and any(_DATED.search(x) and any(says(u, x, asked_years, present) for u in heavy) for x in _SENTENCE.split(body)):
            score += 0.35                                   # "when was it incorporated": a date in the sentence that says so
        if expects == "place":
            score += 0.45 * _whereabouts(row.get("text") or body, said)
        if ahead:                                           # "where will it open?" is not answered by where it is
            score += 0.2 if any(AHEAD.search(x) and any(says(u, x, asked_years, present) for u in heavy) for x in _SENTENCE.split(whole)) else -0.1
        if len(body) < 200 and body.rstrip().endswith(":"):
            score -= 0.4                                    # it announces what the next passage says
        if general_law(row["heading"], question):
            score -= 0.4
        if _COMPANYS.search(question) and expects != "name":
            whose = {m[1][:7] for m in _OTHERS.finditer(row["heading"].rsplit(" > ", 2)[-1] + " " + body[:80])}
            score -= 0.3 if whose and not any(w in question for w in whose) else 0.0
        out[key] = score
    return out


# ------------------------------------------------------------------ is the answer there at all?

ENOUGH = 0.45
_THE_COMPANY = re.compile(r"\b(?:the|our|this|its|their|your) (?:company|issuer|firm|business)\b|\bcompany's|\bour\b|\bwe\b", re.I)
_PROPER = re.compile(r"(?<=[a-z,] )(?:[A-Z][a-z]+(?: (?=[A-Z][a-z]))?)+")
_FIGURE = rf"(?<![\w/.,-])(?!(?:19|20)\d\d\b){_COUNT}(?![\w/-]|[.)] |\W+(?:working |calendar )?(?:days?|weeks?|months?|years?|hours?|per ?cent|%))"


def counts(words: Sequence[str], body: str) -> bool:
    """Is there a number of these things: "344 employees", "patents: nil", a line "Employees | 344", a column "No. of directors"?
    Of "customer complaints" the last word is the thing, where the text has it."""
    words = next(([w] for w in reversed(words) if _root(w) in body), words)
    lines = body.split("\n")
    for i, line in enumerate(lines):
        if not any(_root(w) in line for w in words):
            continue
        if len(cells := label_cells(line)) > 1:
            if any(re.search(_FIGURE, c) for c in cells) or any(is_row(x) and re.search(_FIGURE, x) for x in lines[i + 1:i + 3]):
                return True
        elif any(re.search(rf"{_FIGURE}[^\w.;]+(?:[\w-]+[^\w.;]+){{0,3}}?{_stem(w)}|(?<!\w){_stem(w)}\w*[^\w.;]+(?:[a-z-]+[^\w.;]+){{0,4}}?{_FIGURE}", line) for w in words):
            return True
    return False


def trust(q, passages: Sequence[tuple[str, str]], *, weight: Callable[[tuple], float], nowhere: Callable[[str], bool],
          tokens: Callable[[str], list[str]], everyday: Sequence[str] = (), near: tuple[float, float] | None = None) -> tuple[float, list[str]]:
    """How far the best of these passages answers the question, 0 to 1, and which words of it they miss.

    Every long document holds "capital" and "France" somewhere. So one passage has to cover the question, not three of them
    together. What it lacks counts double when nothing can stand in for it: the year, a name, the office of the person asked
    for, a word that is nowhere in the files, a number when the question is how many. And a question that is closer to an
    everyday one ("how do I renew my driving licence") than to the files is about something else, whatever words they share.

    ``passages`` are folded headings and texts, the best first. ``near`` is how close in meaning the question is to the
    files and to everyday questions, when there is a model to tell."""
    years = fiscal_years(question := fold(q.text), loose=True)
    things = [u for u in q.units if not is_column_word(u)] or list(q.units)
    if not passages or not things:
        return 0.0, []
    w = {u: weight(u) * (0.3 if light(u) else 0.5 if near and u[0] in q.unknown and not u[0].isascii() else 1.0) for u in things}
    whole = sum(w.values()) or 1.0

    def covers(text: str) -> float:
        return sum(w[u] for u in things if says(u, text, years, q.present)) / whole
    texts = [f"{heading} \n {body}" for heading, body in passages]
    share = [covers(t) * (0.6 if general_law(heading, question) else 1.0) for t, (heading, _) in zip(texts, passages)]
    covered = max(share)
    best = texts[share.index(covered)]
    lost = [u for u in things if not says(u, best, years, q.present) and not light(u)]
    named = {x for m in _PROPER.finditer(q.text) for x in tokens(m.group())}
    missed = [" ".join(u) for u in lost if u[0] in named or q.expects == "name" and u[0].isascii() or u[0].isascii() and all(nowhere(x) for x in u)]
    other_year = [str(y) for y in sorted(years) if not any(y in fiscal_years(t, loose=True) or str(y) in t for t in texts)]
    missed += other_year
    if q.counted and not missed and not any(counts(q.counted, body) for _, body in passages):
        missed += ["a number"]
    elsewhere = max((covers(line) for line in everyday), default=0.0)
    if near:
        own, usual = near
        score = 0.6 * covered + 0.4 * min(1.0, max(0.0, (own - usual) / 0.08)) - 0.3 * min(1.0, max(0.0, (usual - own) / 0.05))
    else:
        score = covered - 0.5 * min(1.0, max(0.0, (elsewhere - covered) / 0.3 if _THE_COMPANY.search(question) else (elsewhere - covered + 0.1) / 0.1))
    score = max(0.0, score - (0.35 if missed else 0.0))
    if other_year and fiscal_years(best):                       # a table of other years does not hold this one
        score = min(score, ENOUGH - 0.05)
    return round(score, 2), missed or [" ".join(u) for u in lost]


def _root(w: str) -> str:
    return w if len(w) <= 4 else w[:max(4, len(w) - 2)]


def _stem(w: str) -> str:
    return re.escape(_root(w))


_NUMBERED = re.compile(r"\(?(?:\d{1,3}|[a-zA-Z]|[ivxIVX]{1,5})\)?[.)]?\s*")


def label_cells(row: str) -> list[str]:
    """The cells of a table's line without the number it stands under: "2. | Permanent Account Number (PAN) | …"."""
    cells = cells_of(row)
    while len(cells) > 1 and not cells[0].strip():              # a sheet often begins in its second column
        cells = cells[1:]
    return cells[1:] if len(cells) > 2 and _NUMBERED.fullmatch(cells[0]) and re.search(r"[^\W\d_]{2}", cells[1]) else cells


def row_labels(body: str) -> list[str]:
    """What each line of a table is about: its first cell, and its cells up to the first figure, because a wide gap
    can split a label in two."""
    out = []
    for row in body.split("\n"):
        cells = label_cells(row)
        if len(cells) < 2 or not re.search(r"\d", row):
            continue
        n = next((i for i, c in enumerate(cells) if re.match(r"[(\-]?\s*(?:rs\.? |₹)?\d", c)), 1)
        out += dict.fromkeys((cells[0][:120], " ".join(cells[:max(1, n)])[:120]))
    return out


def _label(line: list[tuple[str, ...]], body: str, tokens, present, share: bool = False) -> float:
    """How well the best table row's label matches the thing asked about, 0 to 1. "% of revenue from operations" is
    no revenue, unless a share is what was asked for."""
    best = 0.0
    for label in row_labels(body):
        whole = share or not _SHARE.search(label)
        label = tokens(label)[:14]
        text = " ".join(label)
        hit = sum(present(u, text) for u in line) if label else 0
        if hit:
            wanted = {x for u in line for x in u}
            extra = sum(1 for x in label if len(x) > 2 and x not in _NOT_LINE and x not in ("from", "the", "and", "for")
                        and not any(x.startswith(_root(y)) for y in wanted))
            best = max(best, hit / len(line) / (1 + 0.35 * extra) * (1.0 if whole else 0.6))
    return best
