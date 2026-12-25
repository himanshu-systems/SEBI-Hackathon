"""Keep personal identifiers out of requests to an outside model.

A promoter's KYC sits in the same folder as the financial statements. Aadhaar and personal PAN
numbers, bank accounts, passports and mobile numbers are replaced by labels before any text
leaves this server, and put back in the answer here. The model can still say "the PAN is
[PAN-1]", and the caller receives the real number without the provider ever having seen it.

A company's own PAN, CIN, GSTIN and a director's DIN are printed in every offer document and are left alone.
"""
from __future__ import annotations

import re

from .knowledge.textnorm import any_spelling, ascii_digits

_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
      [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
      [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
      [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
      [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
      [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def is_aadhaar(digits: str) -> bool:
    """Twelve digits that pass the Verhoeff check every Aadhaar number carries."""
    digits = re.sub(r"\D", "", digits)
    if len(digits) != 12 or digits[0] in "01":
        return False
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


_AADHAAR = re.compile(r"(?<![\d,.])[2-9]\d{3}([ -]?)\d{4}\1\d{4}(?![\d,]|\.\d)")
_PAN = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{3}[PpHh][A-Za-z]\d{4}[A-Za-z](?![A-Za-z0-9])")   # P person, H family
# Indian words take endings, so what follows them does not have to end the word: खाता, खाते, खात्यात
_ACCOUNT = re.compile(r"(?:\ba/?c\b|\baccount\b|" + any_spelling(
    "खात|अकाउंट|अकाऊंट|एकाउंट|ખાત|એકાઉન્ટ|અકાઉન્ટ|অ্যাকাউন্ট|একাউন্ট|হিসাব|கணக்கு|అకౌంట్|ఖాతా|ಖಾತೆ|ಅಕೌಂಟ್|അക്കൗണ്ട്|ਖਾਤ|ਅਕਾਊਂਟ|ଖାତା|ଆକାଉଣ୍ଟ|ଏକାଉଣ୍ଟ")
    + r")[^\d\n]{0,40}?(?<!\d)(\d[\d -]{7,20}\d)(?!\d)", re.I)
_PASSPORT = re.compile(r"(?:\bpassport\b|" + any_spelling("पासपोर्ट|પાસપોર્ટ|পাসপোর্ট|பாஸ்போர்ட்|கடவுச்சீட்டு|పాస్‌పోర్ట్|ಪಾಸ್‌ಪೋರ್ಟ್|പാസ്‌പോർട്ട്|ਪਾਸਪੋਰਟ|ପାସପୋର୍ଟ")
                       + r")[^\n]{0,30}?(?<![A-Za-z0-9])([A-Za-z]\d{7})(?!\d)", re.I)
_MOBILE = re.compile(r"(?<![\d,.])(?:\+?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?![\d,]|\.\d)")
_LABEL = re.compile(r"\[?\b(AADHAAR|PAN|ACCOUNT|PASSPORT|MOBILE)-(\d+)\b\]?")


def mask(text: str) -> tuple[str, dict[str, str]]:
    """The text with personal identifiers replaced, and the table that puts them back."""
    plain = ascii_digits(text)              # same length, so positions line up in any script
    spans: list[tuple[int, int, str]] = []

    def add(kind: str, start: int, end: int) -> None:
        if not any(a < end and start < b for a, b, _ in spans):
            spans.append((start, end, kind))

    for m in _PAN.finditer(plain):
        add("PAN", *m.span())
    for m in _PASSPORT.finditer(plain):
        add("PASSPORT", *m.span(1))
    for m in _ACCOUNT.finditer(plain):
        if len(re.sub(r"\D", "", m[1])) >= 9:          # not the years 2024-2025
            add("ACCOUNT", *m.span(1))
    for m in _AADHAAR.finditer(plain):
        if is_aadhaar(m.group()):
            add("AADHAAR", *m.span())
    for m in _MOBILE.finditer(plain):
        add("MOBILE", *m.span())
    table: dict[str, str] = {}
    seen: dict[tuple[str, str], str] = {}
    counts: dict[str, int] = {}
    out, at = [], 0
    for start, end, kind in sorted(spans):
        value = text[start:end]
        same = (kind, re.sub(r"\W", "", plain[start:end]).upper())
        if same not in seen:
            counts[kind] = counts.get(kind, 0) + 1
            seen[same] = f"{kind}-{counts[kind]}"
            table[seen[same]] = value
        out += [text[at:start], f"[{seen[same]}]"]
        at = end
    return "".join(out) + text[at:], table


def unmask(value, table: dict[str, str]):
    """Put the identifiers back, in a string or anywhere inside JSON."""
    if not table:
        return value
    if isinstance(value, str):
        return _LABEL.sub(lambda m: table.get(f"{m.group(1)}-{m.group(2)}", m.group()), value)
    if isinstance(value, list):
        return [unmask(v, table) for v in value]
    if isinstance(value, dict):
        return {k: unmask(v, table) for k, v in value.items()}
    return value
