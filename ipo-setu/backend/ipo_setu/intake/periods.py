"""Which accounting period a column heading means."""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date

from ..figures import figures
from ..knowledge.textnorm import BEGINS, ENDS, INDIAN, any_spelling, ascii_digits, one_spelling

_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m} | \
          {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m} | {"sept": 9}
_ELSEWHERE = """
जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर
जानेवारी फेब्रुवारी मार्च एप्रिल मे जून जुलै ऑगस्ट सप्टेंबर ऑक्टोबर नोव्हेंबर डिसेंबर
જાન્યુઆરી ફેબ્રુઆરી માર્ચ એપ્રિલ મે જૂન જુલાઈ ઓગસ્ટ સપ્ટેમ્બર ઓક્ટોબર નવેમ્બર ડિસેમ્બર
জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর
ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்
జనవరి ఫిబ్రవరి మార్చి ఏప్రిల్ మే జూన్ జూలై ఆగస్టు సెప్టెంబర్ అక్టోబర్ నవంబర్ డిసెంబర్
ಜನವರಿ ಫೆಬ್ರವರಿ ಮಾರ್ಚ್ ಏಪ್ರಿಲ್ ಮೇ ಜೂನ್ ಜುಲೈ ಆಗಸ್ಟ್ ಸೆಪ್ಟೆಂಬರ್ ಅಕ್ಟೋಬರ್ ನವೆಂಬರ್ ಡಿಸೆಂಬರ್
ജനുവരി ഫെബ്രുവരി മാർച്ച് ഏപ്രിൽ മേയ് ജൂൺ ജൂലൈ ഓഗസ്റ്റ് സെപ്റ്റംബർ ഒക്ടോബർ നവംബർ ഡിസംബർ
ਜਨਵਰੀ ਫਰਵਰੀ ਮਾਰਚ ਅਪ੍ਰੈਲ ਮਈ ਜੂਨ ਜੁਲਾਈ ਅਗਸਤ ਸਤੰਬਰ ਅਕਤੂਬਰ ਨਵੰਬਰ ਦਸੰਬਰ
ଜାନୁଆରୀ ଫେବୃଆରୀ ମାର୍ଚ୍ଚ ଅପ୍ରେଲ ମେ ଜୁନ୍ ଜୁଲାଇ ଅଗଷ୍ଟ ସେପ୍ଟେମ୍ବର ଅକ୍ଟୋବର ନଭେମ୍ବର ଡିସେମ୍ବର
"""
_OTHERS = "फेब्रुअरी=2 अप्रेल=4 अक्तूबर=10 ऑगष्ट=8 ઓગષ્ટ=8 ઓક્ટોમ્બર=10 আগষ্ট=8 అక్టోబరు=10 సెప్టెంబరు=9 నవంబరు=11 డిసెంబరు=12 ఆగస్ట్=8 ఆగష్టు=8 మార్చ్=3 " \
          "ಮಾರ್ಚಿ=3 മെയ്=5 ആഗസ്റ്റ്=8 ആഗസ്ത്=8 ஆகஸ்டு=8 மார்ச்சு=3 ਅਗੱਸਤ=8 ਅਕਤੂਬਰ=10 ଫେବ୍ରୁଆରୀ=2 ଅପ୍ରିଲ=4 ଏପ୍ରିଲ=4 ଅଗଷ୍ଟ=8 ଅଗଷ୍ଟ୍=8"
_NAMED = {name: i for line in _ELSEWHERE.split("\n") for i, name in enumerate(line.split(), 1)} | {n: int(i) for n, i in (x.split("=") for x in _OTHERS.split())}
_MONTHS |= {one_spelling(name): i for name, i in _NAMED.items()}
# no letter may follow: में is "in", not May and a dot
_INDIAN = f"(?:{'|'.join(any_spelling(n) for n in sorted(_NAMED, key=len, reverse=True))}){ENDS}"
_M = "|".join([*sorted((m for m in _MONTHS if m.isascii()), key=len, reverse=True), _INDIAN])
_GAP = r"[^\w]{0,3}(?:[A-Za-z.]{1,4}[^\w]{1,3})?"       # a stray "No." from the next heading cell may sit inside
_DATES = [
    re.compile(rf"\b({_M})\.?\s*(\d{{1,2}})(?:st|nd|rd|th)?{_GAP}((?:19|20)\d\d)\b", re.I),        # March 31, 2025
    re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th|শে|ই|লা|রা|ঠা)?[\s.,\-/']*(?:of\s+)?({_M})[a-z]*{_GAP}((?:19|20)\d\d)\b", re.I),   # 31 March 2025
    re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?[\s.\-/']*({_M})[a-z]*[\s.\-/']+(\d\d)(?![\d,])", re.I),        # 31-Mar-25
    re.compile(r"(?<![\d.])(\d{1,2})[./-](\d{1,2})[./-]((?:19|20)?\d\d)(?![\d.])"),                 # 31.03.2025, day first
    re.compile(r"(?<!\d)((?:19|20)\d\d)-(\d{2})-(\d{2})(?!\d)"),                                    # 2025-03-31
    re.compile(rf"(?<!\d)((?:19|20)\d\d)[{INDIAN}]{{0,3}}[\s,-]*({_INDIAN})\s*(\d{{1,2}})(?!\d)"),       # 2025 மார்ச் 31, 2025ರ ಮಾರ್ಚ್ 31
]
_FISCAL = re.compile(r"(?:\b(?:F\.?\s?Y\.?|fiscal(?:\s+year)?|financial\s+year)|(?:" + any_spelling(
    "वित्त वर्ष|वित्तीय वर्ष|आर्थिक वर्ष|નાણાકીય વર્ષ|અર્થિક વર્ષ|আর্থিক বছর|অর্থবছর|অর্থ বছর|நிதியாண்டு|நிதி ஆண்டு|ఆర్థిక సంవత్సరం|ಆರ್ಥಿಕ ವರ್ಷ|ಹಣಕಾಸು ವರ್ಷ|സാമ്പത്തിക വർഷം|ਵਿੱਤੀ ਸਾਲ|ଆର୍ଥିକ ବର୍ଷ")
    + rf")[{INDIAN}]{{0,8}})\s*[-:]?\s*(?:ended\s+(?:on\s+)?)?((?:19|20)?\d\d)\s*(?:[-–/]\s*((?:19|20)?\d\d))?(?!\d)", re.I)
_SPAN = re.compile(r"(?<![\d.,/])(20\d\d)\s*[-–/]\s*((?:20)?\d\d)(?![\d.,/])")
_YEAR = re.compile(r"(?<![\d.,/-])(20[0-4]\d)(?![\d.,/-])")
_PART = re.compile(r"\b(?:(H1|Q1)|(\d{1,2})\s?M)\s*[-'’]?\s*(?:F\.?Y\.?\s*[-'’]?\s*)?((?:20)?\d\d)(?:\s*[-–/]\s*(\d\d))?\b", re.I)      # H1 FY26, 9M FY2026
_LONE = re.compile(r"\b(?:Q[2-4]|H2)\b", re.I)           # one quarter by itself is not an accounting period to date
_NUMBER = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
_LENGTH = re.compile(rf"\b({'|'.join(_NUMBER)}|\d{{1,2}})[\s-]*months?\b", re.I)
# How long a period is, where the heading says so in words
_SAID = [(n, re.compile(rf"\b(?:{english})\b|{any_spelling(others)}", re.I)) for n, english, others in (
    (6, r"half[\s-]?year(?:ly)?|six[\s-]monthly", "छमाही|अर्धवार्षिक|अर्ध वार्षिक|अर्धवर्ष|सहामाही|અર્ધવાર્ષિક|અર્ધ વાર્ષિક|છમાસિક|ষান্মাসিক|অর্ধবার্ষিক|அரையாண்டு|అర్ధ సంవత్సర|అర్ధ వార్షిక|"
        "అర్ధవార్షిక|ಅರ್ಧ ವಾರ್ಷಿಕ|ಅರ್ಧವಾರ್ಷಿಕ|അർദ്ധ വാർഷിക|അർദ്ധവാർഷിക|ਛਿਮਾਹੀ|ଅର୍ଦ୍ଧବାର୍ଷିକ"),
    (3, r"quarter(?:s|ly)?", "तिमाही|त्रैमासिक|ત્રિમાસિક|ત્રૈમાસિક|ত্রৈমাসিক|காலாண்டு|త్రైమాసిక|ತ್ರೈಮಾಸಿಕ|ത്രൈമാസ|ਤਿਮਾਹੀ|ତ୍ରୈମାସିକ"),
    (1, r"(?:the\s+)?month\s+(?:of|ended|ending)|monthly", "मासिक|માસિક|মাসিক|மாதாந்திர|నెలవారీ|ಮಾಸಿಕ|പ്രതിമാസ|ਮਾਸਿਕ|ମାସିକ"),
    (12, r"years?\s+(?:ended|ending)|annual(?:ly)?", "समाप्त वर्ष|समाप्त साल|पूरा वर्ष"))]
_MONTHS_LONG = re.compile(r"\s*(?:" + any_spelling("महीन|महिन|माह|मास|મહિન|માસ|মাস|மாத|నెల|ತಿಂಗಳ|മാസ|ਮਹੀਨ|ମାସ") + ")")
# A table over quarters: a column headed only "December 31, 2024" may be the three months to that day
_QUARTERS = re.compile(r"\bquarters?\s+(?:and\b|ended|ending|&|/)|\bquarterly\s+(?:results?|financial)|\bthree\s+months(?:\s+period)?\s+ended|" + any_spelling("तिमाही|ત્રિમાસિક|ত্রৈমাসিক|காலாண்டு"), re.I)
_UNKNOWN_MONTH = re.compile(r"(?<![\d.,])(?:[12]?\d|3[01])\s*[^\W\da-zA-Z_][^\d]{1,20}(?:19|20)\d\d(?!\d)")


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
    text = ascii_digits(text)
    for i, rx in enumerate(_DATES):
        for m in rx.finditer(text):
            a, b, c = m.groups()
            y, mo, d = (c, _month(a), b) if i == 0 else (c, _month(b), a) if i in (1, 2) else (c, b, a) if i == 3 else (a, b, c) if i == 4 else (a, _month(b), c)
            y = int(y) + (2000 if len(str(y)) == 2 else 0)
            try:
                when = date(y, int(mo), int(d))
            except ValueError:
                continue
            if not any(m.start() < e and s < m.end() for s, e, _ in out):
                out.append((m.start(), m.end(), when))
    return sorted(out)


def _month(name: str) -> int:
    return _MONTHS.get(name.lower()) or _MONTHS[one_spelling(name)]


_ANY_MONTH = re.compile(rf"{BEGINS}({_M}){ENDS}", re.I)


def _months_in(text: str) -> set[int]:
    """The months a text names. "May" and its like count only beside a number: "figures may not add up", "राशि लाख मे"."""
    text = ascii_digits(text)
    return {n for m in _ANY_MONTH.finditer(text) if (n := _month(m[1])) != 5
            or re.match(r"[\s.,]*\d", text[m.end():]) or re.search(r"\d[\s.,]*$", text[:m.start()])}


def parse(heading: str, context: str = "") -> Period | None:
    """The period a column heading names. ``context`` is the table's title, for a column headed only "2025".

    A period runs from April to its end. "Quarter ended March 31, 2025", "Half year ended March 31, 2025" and "Year ended
    December 31, 2024" name none that an offer document reports, and the figures under them are not the year's."""
    p = _read(ascii_digits(heading), ascii_digits(context))
    if not p:
        return None
    said = _length(heading)
    return p if (said == p.months if said else p.months == 3 or not _QUARTERS.search(context)) else None


def is_heading(text: str) -> bool:
    """Whether a cell names a period, usable or not."""
    return _read(ascii_digits(text), "") is not None


def _length(heading: str) -> int | None:
    """For how many months the figures under a heading are, if it says so."""
    if m := _LENGTH.search(heading):
        return _NUMBER.get(m[1].lower()) if m[1].isalpha() else int(m[1])
    if not heading.isascii():
        for f in figures(heading):
            if not f.unit and _MONTHS_LONG.match(heading, f.end):
                return int(f.value)
    return next((n for n, how in _SAID if how.search(heading)), None)


def _read(heading: str, context: str) -> Period | None:
    found = dates(heading)
    years = set(_YEAR.findall(heading))
    if found:
        ends = [d for i, (_, _, d) in enumerate(found) if i == len(found) - 1 or (d.month, d.day) != (4, 1)]
        if len(set(ends)) > 1 or years - {str(d.year) for _, _, d in found}:
            return None                                     # two headings run together: it could be either
        return _ending(ends[-1])
    if _LONE.search(heading) or _UNKNOWN_MONTH.search(heading):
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
    named = _months_in(heading) or _months_in(context)
    if len(named) > 1:
        return None
    month = min(named, default=3)
    y = int(m.group(1))
    return _ending(date(y, month, calendar.monthrange(y, month)[1]))


def _ending(end: date) -> Period | None:
    if not 2000 <= end.year <= 2060:
        return None
    return Period(end, 12 if (end.month, end.day) == (3, 31) else (end.month - 4) % 12 + 1 if end.month != 3 else 11)


def _year(y: str) -> int:
    return int(y) if len(y) == 4 else 2000 + int(y)
