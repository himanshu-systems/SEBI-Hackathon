"""Abbreviations as a document explains them itself: "Exclusive Brand Outlets (EBOs)", or a line of its list of terms.

A company's papers are full of short forms that no general list has. A question about its brand outlets must find
the table that only speaks of EBOs, and one about EBOs the paragraph that spells them out."""
from __future__ import annotations

import re

from .textnorm import cells_of

_SMALL = frozenset("of and the in for to on by a an or with at &".split())
_WORDS = re.compile(r"[^\W_]+(?:['’][^\W_]+)?|&")
_CALLED = r"(?:(?:the|hereinafter|referred|to|as|collectively|together|called)\s+){0,6}"
_IN_BRACKETS = re.compile(rf"\(\s*{_CALLED}[\"“”'‘’]*([A-Z][A-Za-z&]{{2,7}}?)(?:['’]?s)?[\"“”'‘’]*\s*\)")
_ALONE = re.compile(r"[\"“”'‘’]*([A-Z][A-Za-z&]{2,7}?)(?:['’]?s)?[\"“”'‘’]*")


def short_forms(text: str) -> set[tuple[str, str]]:
    """Pairs of a short form and what it stands for, both in small letters: ("ebo", "exclusive brand outlets")."""
    found = set()
    for line in text.split("\n"):
        for m in _IN_BRACKETS.finditer(line):
            found.add((m[1], _spelt(m[1], line[max(0, m.start() - 140):m.start()], last=True)))
        cells = list(filter(None, cells_of(line)))
        for short, long in zip(cells, cells[1:]):           # EBO | Exclusive Brand Outlet
            if m := _ALONE.fullmatch(short.strip()):
                found.add((m[1], _spelt(m[1], long[:140], last=False)))
    return {(short.lower(), long) for short, long in found if long and "&" not in short}


def _spelt(short: str, text: str, last: bool) -> str:
    """The words whose first letters make the short form, right before it (``last``) or right after it, or ""."""
    letters = [c for c in short if c.isupper()]
    words = [w for w in _WORDS.findall(text)]
    if len(letters) < 2:
        return ""
    if last:
        words.reverse()
        letters.reverse()
    i = 0
    for letter in letters:
        while i < len(words) and words[i].lower() in _SMALL and (words[i][0].upper() != letter or words[i + 1:i + 2] and words[i + 1][0].upper() == letter):
            i += 1
        if i >= len(words) or words[i][0].upper() != letter:
            return ""
        i += 1
    took = words[:i]
    if last:
        took.reverse()
    return " ".join(w.lower() for w in took) if max(map(len, took)) > 2 else ""
