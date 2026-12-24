"""Which accounting period a column heading means."""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date

_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m} | \
          {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m} | {"sept": 9} | \
          {"जनवरी": 1, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7, "अगस्त": 8, "सितंबर": 9, "सितम्बर": 9,
           "अक्टूबर": 10, "नवंबर": 11, "नवम्बर": 11, "दिसंबर": 12, "दिसम्बर": 12, "માર્ચ": 3, "સપ્ટેમ્બર": 9, "ડિસેમ્બર": 12}
_M = "|".join(sorted(_MONTHS, key=len, reverse=True))
_GAP = r"[^\w]{0,3}(?:[A-Za-z.]{1,4}[^\w]{1,3})?"       # a stray "No." from the next heading cell may sit inside
_DATES = [
    re.compile(rf"\b({_M})\.?\s*(\d{{1,2}})(?:st|nd|rd|th)?{_GAP}((?:19|20)\d\d)\b", re.I),        # March 31, 2025
    re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?[\s.,\-/']*(?:of\s+)?({_M})[a-z]*{_GAP}((?:19|20)\d\d)\b", re.I),   # 31 March 2025
    re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?[\s.\-/']*({_M})[a-z]*[\s.\-/']+(\d\d)(?![\d,])", re.I),        # 31-Mar-25
    re.compile(r"(?<![\d.])(\d{1,2})[./-](\d{1,2})[./-]((?:19|20)?\d\d)(?![\d.])"),                 # 31.03.2025, day first
    re.compile(r"(?<!\d)((?:19|20)\d\d)-(\d{2})-(\d{2})(?!\d)"),                                    # 2025-03-31
]
_FISCAL = re.compile(r"\b(?:F\.?\s?Y\.?|fiscal(?:\s+year)?|financial\s+year|वित्त(?:ीय)?\s+वर्ष)\s*[-:]?\s*(?:ended\s+(?:on\s+)?)?"
                     r"((?:19|20)?\d\d)\s*(?:[-–/]\s*((?:19|20)?\d\d))?(?!\d)", re.I)
_SPAN = re.compile(r"(?<![\d.,/])(20\d\d)\s*[-–/]\s*((?:20)?\d\d)(?![\d.,/])")
_YEAR = re.compile(r"(?<![\d.,/-])(20[0-4]\d)(?![\d.,/-])")
_PART = re.compile(r"\b(?:(H1|Q1)|(\d{1,2})\s?M)\s*[-'’]?\s*(?:F\.?Y\.?\s*[-'’]?\s*)?((?:20)?\d\d)(?:\s*[-–/]\s*(\d\d))?\b", re.I)      # H1 FY26, 9M FY2026
_LONE = re.compile(r"\b(?:Q[2-4]|H2)\b", re.I)           # one quarter by itself is not an accounting period to date
_NUMBER = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
_LENGTH = re.compile(rf"\b({'|'.join(_NUMBER)}|\d{{1,2}})[\s-]*months?\b", re.I)


@dataclass(frozen=True)
class Period:
    end: date
    months: int         # 12 for a full year

    @property
    def kind(self) -> str:
        return "fiscal" if self.months == 12 else "stub"

    @property
    def id(self) -> str:
        return f"FY{self.end.year}" if self.kind == "fiscal" else f"STUB{self.end.year}"

    def names(self) -> dict:
        """The labels the documents print for this period."""
        day = say(self.end)
        if self.kind == "fiscal":
            return {"periodId": self.id, "kind": "fiscal", "endDate": self.end.isoformat(),
                    "label": f"As at and for the Financial Year ended {day}", "shortLabel": f"Fiscal {self.end.year}",
                    "phraseLabel": f"the Financial Year ended {day}"}
        n = {i: w for w, i in _NUMBER.items()}[self.months]
        return {"periodId": self.id, "kind": "stub", "endDate": self.end.isoformat(),
                "label": f"As at and for the {n} months ended {day}", "shortLabel": f"{n.capitalize()} months ended {day}",
                "phraseLabel": f"the {n} month period ended {day}"}


MONTH_DAY = re.compile(rf"\b(?:{_M})\.?\s*\d{{1,2}}\b", re.I)


def say(d: date) -> str:
    return f"{d:%B} {d.day}, {d.year}"


def dates(text: str) -> list[tuple[int, int, date]]:
    """Every date in a text as (start, end, date). Two-figure years are 20xx; 04/01/2025 is 4 January."""
    out: list[tuple[int, int, date]] = []
    for i, rx in enumerate(_DATES):
        for m in rx.finditer(text):
            a, b, c = m.groups()
            y, mo, d = (c, _MONTHS[a.lower()], b) if i == 0 else (c, _MONTHS[b.lower()], a) if i in (1, 2) else \
                (c, b, a) if i == 3 else (a, b, c)
            y = int(y) + (2000 if len(str(y)) == 2 else 0)
            try:
                when = date(y, int(mo), int(d))
            except ValueError:
                continue
            if not any(m.start() < e and s < m.end() for s, e, _ in out):
                out.append((m.start(), m.end(), when))
    return sorted(out)


def parse(heading: str, context: str = "") -> Period | None:
    """The period a column heading names. ``context`` is the table's title, for a column headed only "2025"."""
    found = dates(heading)
    years = set(_YEAR.findall(heading))
    if found:
        ends = [d for i, (_, _, d) in enumerate(found) if i == len(found) - 1 or (d.month, d.day) != (4, 1)]
        if len(set(ends)) > 1 or years - {str(d.year) for _, _, d in found}:
            return None                                     # two headings run together: it could be either
        return _ending(ends[-1], heading + " " + context)
    if _LONE.search(heading):
        return None
    if m := _PART.search(heading):
        n = {"h1": 6, "q1": 3}.get((m.group(1) or "").lower()) or int(m.group(2))
        if not 0 < n < 12:
            return None
        y, mo = _year(m.group(4) or m.group(3)) - (n <= 9), (3 + n) % 12 or 12
        return Period(date(y, mo, calendar.monthrange(y, mo)[1]), n)
    m = _FISCAL.search(heading) or _SPAN.search(heading)
    if m:
        first, second = m.group(1), m.group(2)
        return Period(date(_year(second or first), 3, 31), 12)
    m = _YEAR.search(heading)
    if not m or len(years) > 1:
        return None
    named = [k for k in _MONTHS if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", (heading + " " + context).lower())]
    month = _MONTHS[named[0]] if len({_MONTHS[k] for k in named}) == 1 else 3 if not named else 0
    if not month:
        return None
    y = int(m.group(1))
    return _ending(date(y, month, calendar.monthrange(y, month)[1]), heading + " " + context)


def _ending(end: date, text: str) -> Period | None:
    if not 2000 <= end.year <= 2060:
        return None
    if (end.month, end.day) == (3, 31):
        return Period(end, 12)
    m = _LENGTH.search(text)
    said = (_NUMBER.get(m.group(1).lower()) if m.group(1).isalpha() else int(m.group(1))) if m else None
    since_april = (end.month - 4) % 12 + 1
    return Period(end, said if said and 0 < said < 12 else since_april if since_april < 12 else 11)


def _year(y: str) -> int:
    return int(y) if len(y) == 4 else 2000 + int(y)
