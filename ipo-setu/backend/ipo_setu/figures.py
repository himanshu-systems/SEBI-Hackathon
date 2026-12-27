"""Find every figure in a text, however it is written, and say whether a source supports it.

    12,34,567   1,234,567   ₹4.2 crore   15%   १५ प्रतिशत   fifteen per cent.   two-thirds   तीन साल

A check that only sees digits is easy to walk past: "fifteen customers account for half of our
revenue" contains two invented figures and no digit at all.
"""
from __future__ import annotations

import bisect
import functools
import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from .knowledge.textnorm import BEGINS, ENDS, INDIAN, any_spelling, ascii_digits, language, one_spelling

_DIGITS = r"\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d+)?|\d+(?:\.\d+)?"
_UNITS = {
    "%": "%", "per cent": "%", "percent": "%", "percentage points": "%",
    "thousand": "1e3", "lakh": "1e5", "lakhs": "1e5", "lac": "1e5", "lacs": "1e5", "million": "1e6", "mn": "1e6",
    "crore": "1e7", "crores": "1e7", "cr": "1e7", "billion": "1e9", "bn": "1e9", "lakh crore": "1e12", "lakh crores": "1e12",
    # Hindi in Latin letters
    "karod": "1e7", "karor": "1e7", "laakh": "1e5", "hazaar": "1e3", "hazar": "1e3", "hajar": "1e3", "pratishat": "%", "feesadi": "%", "takka": "%", "takke": "%",
}
# In Indian languages, each as it begins: case endings follow (કરોડની, லட்சத்தில்). लक्ष्य is a goal, not a lakh.
_INDIAN_UNITS = {
    "%": "प्रतिशत फीसद टक्क ટકા શતાંશ শতাংশ পার্সেন্ট சதவீத சதவிகித விழுக்காட శాత ಪ್ರತಿಶತ ശതമാന ਪ੍ਰਤੀਸ਼ਤ ਫੀਸਦ ପ୍ରତିଶତ",
    "1e3": "हजार હજાર হাজার ஆயிர వేల వెయ్యి ಸಾವಿರ ആയിര ਹਜ਼ਾਰ ହଜାର",
    "1e5": "लाख લાખ লাখ লক্ষ லட்ச லக்ஷ இலட்ச లక్ష ಲಕ್ಷ ലക്ഷ ਲੱਖ ଲକ୍ଷ",
    "1e6": "मिलियन મિલિયન মিলিয়ন மில்லியன் మిలియన్ ಮಿಲಿಯನ್ മില്യ ਮਿਲੀਅਨ ମିଲିୟନ",
    "1e7": "करोड़ कोटी કરોડ কোটি கோடி కోటి కోట్ల ಕೋಟಿ കോടി ਕਰੋੜ କୋଟି",
}
_CONJUNCT = "[" + "".join(chr(b + 0x4D) for b in range(0x0900, 0x0D80, 0x80)) + "]"


def indian_unit(*units: str) -> str:
    """A pattern for these units ("%", "1e5", "1e7" …) as Indian languages write them, with their endings."""
    words = "|".join(any_spelling(w) for u in units or _INDIAN_UNITS for w in _INDIAN_UNITS[u].split())
    more = f"|{any_spelling('टक्क्य')}" if not units or "%" in units else ""
    return rf"(?:(?:{words})(?<!{_CONJUNCT})(?!{_CONJUNCT}){more})[{INDIAN}]{{0,10}}"


INDIAN_UNIT = indian_unit()
_THOUSANDS_OF = rf"(?:{indian_unit('1e3')}|{indian_unit('1e5')})\s+{indian_unit('1e7')}"     # दस हज़ार करोड़, one lakh crore
_UNIT = "|".join([*sorted((re.escape(u).replace(r"\ ", r"\s+") for u in _UNITS), key=len, reverse=True), _THOUSANDS_OF, INDIAN_UNIT])
_FIGURE = re.compile(rf"(?<![^\W_])(?<!\d[.,])({_DIGITS})(?:[\s-]*({_UNIT})(?![^\W\d_]))?", re.I)
_BEFORE = re.compile(rf"(?:{any_spelling('ಶೇಕಡಾ|ಶೇಕಡ|ಶೇ|শতকরা|शेकडा|ଶତକଡ଼ା')})[.\s]*$")       # ಶೇಕಡಾ 20 is 20%
# Figures glued to letters are names or codes (IATF16949, U17299GJ2015, 3XL), not quantities.

_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_SCALE = {"hundred": 100, "thousand": 10 ** 3, "lakh": 10 ** 5, "lakhs": 10 ** 5, "lac": 10 ** 5, "million": 10 ** 6,
          "crore": 10 ** 7, "crores": 10 ** 7, "billion": 10 ** 9}
_PART = {"half": Decimal("0.5"), "halves": Decimal("0.5"), "third": Decimal(1) / 3, "thirds": Decimal(1) / 3,
         "fourth": Decimal("0.25"), "fourths": Decimal("0.25"), "quarter": Decimal("0.25"),
         "quarters": Decimal("0.25"), "fifth": Decimal("0.2"), "fifths": Decimal("0.2")}
_WORD = "|".join(sorted([*_ONES, *_TENS, *_SCALE], key=len, reverse=True))
_WORDS = re.compile(rf"\b((?:{_WORD})(?:(?:\s+and\s+|[\s-]+)(?:{_WORD}))*)(?:[\s-]+(half|halves|thirds?|fourths?|quarters?|"
                    rf"fifths?))?\b(?:\s*({_UNIT})(?![^\W\d_]))?", re.I)
ONE = "one|एक|એક|এক|একটি|ஒரு|ஒன்று|ఒక|ఒకటి|ಒಂದು|ഒരു|ഒന്ന്|ਇੱਕ|ਇਕ|ଏକ|ଗୋଟିଏ|ek"      # left out of what follows: mostly it is no figure
_ONE = re.compile(rf"{BEGINS}(?:{ONE}|a\s+single|sole){ENDS}", re.I)
HALF = Decimal("0.5")                                   # साढ़े तीन is three and a half
_FRACTION = re.compile(r"\b(half|a\s+quarter|a\s+third)\s+(?:of|the)\b", re.I)


@dataclass(frozen=True)
class Figure:
    start: int
    end: int
    text: str
    value: Decimal          # as written: 4.2 in "4.2 crore"
    unit: str               # "%", "1e7" … or ""
    words: bool = False     # spelled out
    till: int = 0           # where its number words end and its unit begins, for one spelled out in an Indian language

    @property
    def amount(self) -> Decimal:
        return self.value * Decimal(self.unit) if self.unit.startswith("1e") else self.value


def figures(text: str) -> list[Figure]:
    return list(_remembered(text) if len(text) <= 2000 else _figures(text))


@functools.lru_cache(maxsize=4096)
def _remembered(text: str) -> tuple[Figure, ...]:
    return tuple(_figures(text))


def _free(taken: list[Figure], a: int, b: int) -> bool:
    """Whether none of the figures found so far stands here. ``taken`` is in the order of the text."""
    i = bisect.bisect_left(taken, b, key=lambda f: f.start)
    return not i or taken[i - 1].end <= a


def _figures(text: str) -> list[Figure]:
    plain = ascii_digits(text)
    out: list[Figure] = []
    for m in _FIGURE.finditer(plain):
        end = m.end()
        if end < len(plain) and plain[end].isalpha() and not m.group(2):
            continue
        unit = _unit(m.group(2)) or ("%" if not text.isascii() and _BEFORE.search(text, max(0, m.start() - 12), m.start()) else "")
        out.append(Figure(m.start(), end, text[m.start():end], Decimal(m.group(1).replace(",", "")), unit))
    spelled = []
    for m in _WORDS.finditer(plain):
        if not _free(out, m.start(), m.end()):
            continue
        parts = [w for w in re.split(r"[\s-]+", m.group(1).lower()) if w != "and"]
        unit = _unit(m.group(3))
        if all(w in _SCALE for w in parts) and not unit:    # "crores of rupees" states no figure
            continue
        value = _spoken(parts)
        if m.group(2):
            value *= _PART[m.group(2).lower()]
        elif value == 1 and not unit:                   # "one of the promoters"
            continue
        spelled.append(Figure(m.start(), m.end(), text[m.start():m.end()], value, unit, True))
    out = sorted(out + spelled, key=lambda f: f.start)
    parts = [Figure(m.start(1), m.end(1), text[m.start(1):m.end(1)], _PART[m.group(1).split()[-1].lower()], "", True)
             for m in _FRACTION.finditer(plain) if _free(out, m.start(), m.end())]
    out = sorted(out + parts, key=lambda f: f.start)
    if not text.isascii():
        out = sorted(out + _native(text, out, *_native_words()[:2]), key=lambda f: f.start)
    words, sure, any_of_them = _native_words()[2:]
    if any_of_them.search(plain):
        out = sorted(out + _native(text, out, words, any_of_them if language(text) == "hi-Latn" else sure), key=lambda f: f.start)
    return out


#: what a number in Hindi written with Latin letters counts, besides the units: "das saal", "do lot"
_COUNTED_HINDI = r"(?:saal|varsh|mahin\w+|dino|dinon|haft\w+|logon|hiss\w+|sadasy\w*)"
_COUNTED = (rf"(?:{_COUNTED_HINDI}|sal|din|guna|baar|log|lots?|shares?|years?|months?|days?|directors?|promoters?|investors?|"
            r"allottees?|banks?|compan(?:y|ies)|customers?|members?)")


@functools.lru_cache(maxsize=1)
def _native_words() -> tuple[dict, re.Pattern, dict, re.Pattern, re.Pattern]:
    """word -> (value, multiplies what came before), and a pattern for a run of them; then the same for Hindi in Latin
    letters, with one pattern for any text and one for a text that is known to be Hindi."""
    read = json.loads((Path(__file__).resolve().parents[1] / "data" / "number_words.json").read_text("utf-8"))
    latin, unsure = read["words"].pop("hi-Latn"), set(read["mostly something else"].split())

    def table(languages) -> dict[str, tuple[Decimal, bool]]:
        return {w: (Decimal(n.strip("x+")), n[0] == "x") for lang in languages for n, ws in lang.items() for w in ws}

    def one_of(words) -> str:
        return "|".join(any_spelling(w) for w in sorted(words, key=len, reverse=True))
    spelt, plain = table(read["words"].values()), table([latin])
    one, any_latin, sure = one_of(spelt), one_of(plain), one_of(set(plain) - unsure)
    times = one_of(w for w, (_, multiplies) in plain.items() if multiplies)
    more, of = rf"(?:\s+(?:{any_latin})(?!\w)){{0,7}}", rf"\s*(?:{_UNIT}|{_COUNTED})(?!\w)"
    counts = rf"(?={more}{of})"                         # Das is a name, and "teen" an English word
    certain = "|".join((rf"(?=(?:{any_latin})(?!\w){more}\s+{_COUNTED_HINDI}(?!\w))", rf"(?=(?:(?:{any_latin})\s+){{0,7}}(?:{sure})(?!\w){more}{of})",
                        rf"(?=(?:(?:{any_latin})\s+){{1,7}}(?:{times})(?!\w){more}{of})"))         # "do saal", "pandrah percent", "do sau shares"
    return {one_spelling(w): v for w, v in spelt.items()}, \
        re.compile(rf"{BEGINS}((?:{one}){ENDS}(?:\s+(?:{one}){ENDS})*|(?:{one})(?=টি|টা|জন))(?:টি|টা|জন)?{ENDS}(?:\s*({_UNIT}){ENDS})?"), plain, \
        re.compile(rf"(?<!\w)(?:{certain})((?:{any_latin})(?!\w){more})(?:\s*({_UNIT})(?!\w))?", re.I), \
        re.compile(rf"(?<!\w)((?:(?:{sure})|(?:{any_latin}){counts})(?!\w){more})(?:\s*({_UNIT})(?!\w))?", re.I)


def in_digits(text: str) -> str:
    """The figures an Indian language spells out, written in digits: "पंद्रह प्रतिशत" is "15 प्रतिशत"."""
    for f in reversed(figures(text)):
        if f.till:
            text = f"{text[:f.start]}{f.value.normalize():f}{text[f.till:]}"
    return text


def _native(text: str, taken: list[Figure], words: dict[str, tuple[Decimal, bool]], pattern: re.Pattern) -> list[Figure]:
    out = []
    for m in pattern.finditer(text):
        if not _free(taken, m.start(), m.end()):
            continue
        run: list[list] = []                            # [start, end, thousands and more, the rest]
        for w in re.finditer(r"\S+", m.group(1)):
            n, multiplies = words[one_spelling(w.group()).lower()]
            now = run[-1][3] if run else Decimal(0)
            if multiplies and run:
                run[-1][3] = (now or 1) * n
                if n >= 1000:
                    run[-1][2:] = run[-1][2] + run[-1][3], Decimal(0)
            elif multiplies or not run or now and now != HALF and now % 100 and not (now >= 20 and now % 10 == 0 and n < 10):
                run.append([w.start(), 0, Decimal(0), n])               # "do teen log" are two or three people, not five
            else:
                run[-1][3] = now + n
            run[-1][1] = w.end()
        for k, (a, b, large, rest) in enumerate(run):
            last = k == len(run) - 1
            a, b = m.start(1) + a, m.start(1) + b
            unit = _unit(m.group(2)) if last else ""
            if not unit and _BEFORE.search(text, max(0, a - 12), a):                    # ಶೇಕಡಾ ಹದಿನೈದು
                unit = "%"
            out.append(Figure(a, m.end() if last else b, text[a:m.end() if last else b], large + rest, unit, True, b))
    return out


@functools.lru_cache(maxsize=512)
def _unit(u: str | None) -> str:
    if not u or u.isascii():
        return _UNITS[re.sub(r"\s+", " ", u.lower())] if u else ""
    said = [next(unit for unit in _INDIAN_UNITS if re.match(indian_unit(unit), word)) for word in u.split()]
    return said[0] if len(said) == 1 else f"1e{sum(int(x[2:]) for x in said)}"


def _spoken(parts: list[str]) -> Decimal:
    total = current = 0
    for w in parts:
        if w in _ONES:
            current += _ONES[w]
        elif w in _TENS:
            current += _TENS[w]
        elif w == "hundred":
            current = (current or 1) * 100
        else:
            total += (current or 1) * _SCALE[w]
            current = 0
    return Decimal(total + current)


_NAMED = re.compile(rf"{BEGINS}(?:{_UNIT}){ENDS}", re.I)
_CURRENCY = rf"(?:₹|\brs\b\.?|\binr\b|\brupees\b|{BEGINS}(?:{any_spelling('रु|रुपये|रुपए|રૂ|રૂપિયા|টাকা|ரூ|ரூபாய்|రూ|రూపాయలు|ರೂ|ರೂಪಾಯಿ|രൂ|രൂപ|ਰੁ|ਰੁਪਏ|ଟଙ୍କା')})\.?)"
_MONEY = re.compile(rf"{_CURRENCY}\s*$", re.I)
_HEADING = re.compile(rf"(?:{_CURRENCY}|\bin\b)\s*(?:in\s+)?(?:{_CURRENCY}\s*)?({_UNIT}){ENDS}", re.I)           # "(₹ in lakh)" over a table
_NEAR = Decimal("0.004")


class Source:
    """A text that figures may rest on: 15% on "fifteen per cent.", and 4.2 crore on 420 lakh. Read once, asked often."""

    def __init__(self, text: str, have: list[Figure] | None = None):
        self.text = text
        have = figures(text) if have is None else have
        self.units: dict[Decimal, set[str]] = {}
        for s in have:
            self.units.setdefault(s.value, set()).add(s.unit)
        self.amounts = {s.amount for s in have if s.unit != "%"}
        self.parts = {s.value for s in have if s.words and s.value < 1 and s.unit != "%"}       # one-half
        self.shares = sorted({s.value for s in have if s.unit == "%"})

    @functools.cached_property
    def named(self) -> set[str]:
        """The units the text names anywhere: in a table they stand in the heading, apart from the figures."""
        return {_unit(m.group()) for m in _NAMED.finditer(self.text)}

    @functools.cached_property
    def one(self) -> bool:
        return bool(_ONE.search(self.text))

    def has(self, f: Figure) -> bool:
        units = self.units.get(f.value, set())
        if f.unit in units or f.value == 1 and not f.unit and self.one:         # "1 year" for "one year"
            return True
        # a table prints 28.54 under a "%" heading, and one-half may be told as 50%
        if f.unit == "%":
            return "" in units and "%" in self.text or any(abs(f.value / 100 - p) < _NEAR for p in self.parts)
        if not f.unit and "%" in units and "%" in self.text:
            return True
        if f.words and f.value < 1:
            i = bisect.bisect_right(self.shares, (f.value - _NEAR) * 100)
            if i < len(self.shares) and self.shares[i] < (f.value + _NEAR) * 100:
                return True
        if f.amount in self.amounts:                    # ₹50 crore, fifty crore, 50,00,00,000
            return True
        # the unit stands apart from the number, as in a table headed "₹ in lakh"
        return bool({f.unit or u for u in units if u != "%" and not (f.unit and u)} & self.named)


def unsupported(text: str, source_text: str) -> list[Figure]:
    """Figures stated in ``text`` that ``source_text`` does not contain."""
    source = Source(source_text)
    return [f for f in figures(text) if not source.has(f)]


# what a table "in lakh" still prints in rupees
_EACH = re.compile(r"\bper\s+(?:equity\s+)?share|\beach\b|\beps\b|\bearnings?\s+per|\bface\s+value|\bprice|\bnav\b|\bnet\s+asset\s+value|" + any_spelling("प्रति|दर|દીઠ|প্রতি|ஒரு பங்கு"), re.I)


def units_over(line: str) -> set[str]:
    """What a heading says the amounts under it are in: "1e5" for "(₹ in lakhs)" or "( Amount in Lakhs, except % )"."""
    return {_unit(m[1]) for m in _HEADING.finditer(line)} - {"%"}


def without_unit(text: str, quotation: str, source_text: str = "") -> list[tuple[Figure, str]]:
    """Amounts of money that lost the lakh or crore their source has: "₹10" on "₹10 crore", with that unit.

    ``Source.has`` lets the bare number pass, because a table prints it apart from its unit. ``source_text`` is what the
    quotation was taken from: there the unit of a table stands."""
    said = figures(text)
    if {f.unit for f in said if f.unit.startswith("1e")} or not said or {_unit(m[0]) for m in _NAMED.finditer(text)} - {"%"}:
        return []                                       # "between ₹10 and ₹20 crore" names it once
    there = figures(quotation)
    heading = set() if _EACH.search(quotation) else units_over(source_text or quotation)
    out = []
    for f in said:
        if f.unit or not _MONEY.search(text, max(0, f.start - 14), f.start):
            continue
        units = {g.unit for g in there if g.value == f.value}
        attached = {u for u in units if u.startswith("1e")}
        if attached and attached == units:
            out.append((f, min(attached)))
        elif units == {""} and len(heading) == 1 and not any(g.value == f.value and _MONEY.search(quotation, max(0, g.start - 14), g.start) for g in there):
            out.append((f, min(heading)))
    return out


NAMES = {"1e3": "thousand", "1e5": "lakh", "1e6": "million", "1e7": "crore", "1e9": "billion", "1e12": "lakh crore"}
