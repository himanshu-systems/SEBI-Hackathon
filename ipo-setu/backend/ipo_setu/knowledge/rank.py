"""Ranking pieces shared by the law library and the document library."""
from __future__ import annotations

import math
import re
import sqlite3
from typing import Callable, Iterable, Sequence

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


_NAMED = re.compile(r"\b(?:mr|ms|mrs|shri|smt|dr|m/s)\b\.?|contact person|(?:e-?mail(?: id)?|website) *[:|]|\S@\w|\bllp\b|private limited|"
                    r"pvt\.? ltd|& (?:co|associates)\b|bank (?:ltd|limited)|श्री|શ્રી")
_MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
_DATED = re.compile(rf"\b{_MONTH} +\d{{1,2}},? +(?:19|20)\d\d|\b\d{{1,2}}(?:st|nd|rd|th)? +(?:of +)?{_MONTH},? +(?:19|20)\d\d|"
                    r"\b\d{1,2}[./-]\d{1,2}[./-](?:19|20)\d\d\b")
_SHARE = re.compile(r"%|\bper ?cent|\bpercentage|\bmargin|\bratio|\bgrowth|\bshare of\b")


_YEAR_WORD = re.compile(r"(?:fy)?'?(?:20)?\d\d|(?:fy)?20\d{4}")


def is_column_word(unit: tuple[str, ...]) -> bool:
    return all(x in _NOT_LINE or x.isdigit() or _YEAR_WORD.fullmatch(x) for x in unit)


def says(unit: tuple[str, ...], text: str, years: set[int], present: Callable[[tuple, str], bool]) -> bool:
    """``present``, except that a year is found however it is written: FY2025 in "March 31, 2025"."""
    if years and len(unit) == 1 and _YEAR_WORD.fullmatch(unit[0]):
        return bool(years & fiscal_years(text, loose=True))
    return present(unit, text)


_COUNT = r"(?:\d[\d,]*|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|no|nil)"


def rerank(fused: dict, rows: dict, units: list[tuple[str, ...]], *, weight: Callable[[tuple], float],
           present: Callable[[tuple, str], bool], tokens: Callable[[str], list[str]], question: str, expects: str,
           counted: tuple[str, ...] = ()) -> dict:
    """Order candidates by what they actually say.

    ``rows[id]`` has a folded heading and body. Rank fusion decides who is considered; this
    decides who comes first: the share of the things asked about that are found (rare ones count
    for more), a table line whose label *is* the thing asked about, the right year, words that
    stand together in the question standing together in the passage, and, for "how many
    directors", a number right before "directors".
    """
    if not fused:
        return {}
    top = max(fused.values())
    w = {u: weight(u) for u in units}
    total = sum(w.values()) or 1.0
    line = [u for u in units if not is_column_word(u)]
    asked_years = fiscal_years(question, loose=True)
    flat = [x for u in line for x in u]
    pairs = [(a, b) for a, b in zip(flat, flat[1:]) if a != b]
    out = {}
    for key, base in fused.items():
        row = rows.get(key)
        if row is None:
            continue
        body = row["body"]
        whole = row["heading"].rsplit(" > ", 1)[-1] + " \n " + body
        score = 0.55 * base / top + sum(w[u] for u in units if says(u, whole, asked_years, present)) / total
        if pairs:
            score += 0.35 * sum(re.search(rf"(?<!\w){_stem(a)}\w*\W+(?:\w+\W+)?{_stem(b)}", whole) is not None
                                for a, b in pairs) / len(pairs)
        if line and expects != "name":
            score += 0.7 * _label(line, body, tokens, present, bool(_SHARE.search(question)))
        if asked_years:
            score += 0.25 if asked_years & fiscal_years(whole) else 0.0
        if counted and any(re.search(rf"(?<![\w,.]){_COUNT}\W+(?:\w+\W+){{0,2}}{_stem(n)}", body)
                           for n in counted):
            score += 0.35
        if expects == "name" and _NAMED.search(body):       # "who is the registrar" wants a name, not a rule
            score += 0.35
        if expects in ("amount", "duration") and not re.search(r"\d", body):
            score -= 0.25
        if expects == "date" and any(_DATED.search(x) and any(says(u, x, asked_years, present) for u in line if w[u] >= 0.5 * max(w.values()))
                                     for x in re.split(r"\n|(?<=[a-z)]\.) ", body)):
            score += 0.35                                   # "when was it incorporated": a date in the sentence that says so
        if len(body) < 200 and body.rstrip().endswith(":"):
            score -= 0.4                                    # it announces what the next passage says
        out[key] = score
    return out


def _stem(w: str) -> str:
    return re.escape(w if len(w) <= 4 else w[:max(4, len(w) - 2)])


def row_labels(body: str) -> list[str]:
    """What each line of a table is about: its cells up to the first figure."""
    out = []
    for row in body.split("\n"):
        cells = row.split(" | ")
        if len(cells) < 2 or not re.search(r"\d", row):
            continue
        n = next((i for i, c in enumerate(cells) if re.match(r"[(\-]?\s*(?:rs\.? |₹)?\d", c)), 1)
        out.append(" ".join(cells[:max(1, n)])[:120])       # a wide gap can split a label in two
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
                        and not any(x.startswith(y[:max(4, len(y) - 2)]) for y in wanted))
            best = max(best, hit / len(line) / (1 + 0.35 * extra) * (1.0 if whole else 0.6))
    return best
