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

from .knowledge.textnorm import ascii_digits

_DIGITS = r"\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d+)?|\d+(?:\.\d+)?"
_UNITS = {
    "%": "%", "per cent": "%", "percent": "%", "percentage points": "%", "प्रतिशत": "%", "फीसदी": "%", "ટકા": "%",
    "टक्के": "%", "শতাংশ": "%", "சதவீதம்": "%", "శాతం": "%", "ಶೇಕಡಾ": "%", "ശതമാനം": "%", "ਪ੍ਰਤੀਸ਼ਤ": "%", "ପ୍ରତିଶତ": "%",
    "thousand": "1e3", "lakh": "1e5", "lakhs": "1e5", "lac": "1e5", "lacs": "1e5", "लाख": "1e5", "લાખ": "1e5",
    "লাখ": "1e5", "লক্ষ": "1e5", "லட்சம்": "1e5", "లక్షల": "1e5", "ಲಕ್ಷ": "1e5", "ലക്ഷം": "1e5", "ਲੱਖ": "1e5", "ଲକ୍ଷ": "1e5",
    "million": "1e6", "mn": "1e6", "crore": "1e7", "crores": "1e7", "cr": "1e7", "करोड़": "1e7", "कोटी": "1e7",
    "કરોડ": "1e7", "কোটি": "1e7", "கோடி": "1e7", "కోట్ల": "1e7", "ಕೋಟಿ": "1e7", "കോടി": "1e7", "ਕਰੋੜ": "1e7", "କୋଟି": "1e7",
    "billion": "1e9", "bn": "1e9",
}
_UNIT = "|".join(sorted((re.escape(u).replace(r"\ ", r"\s+") for u in _UNITS), key=len, reverse=True))
_FIGURE = re.compile(rf"(?<![^\W_])(?<!\d[.,])({_DIGITS})(?:[\s-]*({_UNIT})(?![^\W\d_]))?", re.I)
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
_ONE = re.compile(rf"(?<![\w\u0900-\u0DFF])(?:{ONE}|a\s+single|sole)(?![\w\u0900-\u0DFF])", re.I)
_FRACTION = re.compile(r"\b(half|a\s+quarter|a\s+third)\s+(?:of|the)\b", re.I)


@dataclass(frozen=True)
class Figure:
    start: int
    end: int
    text: str
    value: Decimal          # as written: 4.2 in "4.2 crore"
    unit: str               # "%", "1e7" … or ""
    words: bool = False     # spelled out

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
        out.append(Figure(m.start(), end, text[m.start():end], Decimal(m.group(1).replace(",", "")), _unit(m.group(2))))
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
    return out if text.isascii() else sorted(out + _native(text, out), key=lambda f: f.start)


@functools.lru_cache(maxsize=1)
def _native_words() -> tuple[dict[str, tuple[int, bool]], re.Pattern]:
    """word -> (value, multiplies what came before), and a pattern for a run of them."""
    table = json.loads((Path(__file__).resolve().parents[1] / "data" / "number_words.json").read_text("utf-8"))["words"]
    words = {w: (int(n.lstrip("x")), n.startswith("x")) for lang in table.values() for n, ws in lang.items() for w in ws}
    one = "|".join(sorted(map(re.escape, words), key=len, reverse=True))
    inside = "\u0900-\u0DFF\u200c\u200d\\w"            # vowel signs are not \\w, so \\b would cut words in half
    return words, re.compile(rf"(?<![{inside}])((?:{one})(?:\s+(?:{one}))*)(?:টি|টা|জন)?(?![{inside}])(?:\s*({_UNIT})(?![{inside}]))?")


def _native(text: str, taken: list[Figure]) -> list[Figure]:
    words, pattern = _native_words()
    out = []
    for m in pattern.finditer(text):
        if not _free(taken, m.start(), m.end()):
            continue
        total = current = 0
        for w in m.group(1).split():
            n, multiplies = words[w]
            if multiplies:
                current = (current or 1) * n
                if n >= 1000:
                    total, current = total + current, 0
            else:
                current += n
        out.append(Figure(m.start(), m.end(), m.group(), Decimal(total + current), _unit(m.group(2)), True))
    return out


def _unit(u: str | None) -> str:
    return _UNITS[re.sub(r"\s+", " ", u.lower())] if u else ""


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


_NAMED = re.compile(rf"(?<!\w)(?:{_UNIT})(?!\w)", re.I)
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
