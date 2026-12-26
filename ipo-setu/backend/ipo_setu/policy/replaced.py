"""Laws a document should no longer name, because another has taken their place.

The list is ``data/policy/replaced_laws.json``, each entry with the day of the change and where that was read. Names are
compared by their words, so commas, "&", "the" and a missing "s" make no difference.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import re
from typing import NamedTuple

from .. import clock
from .registry import FOLDER

_WORD = re.compile(r"[a-z0-9]+")


class Replaced(NamedTuple):
    old: str
    by: str
    since: dt.date


def _words(name: str) -> list[str]:
    name = re.sub(r"['’‘]", "", name.lower()).replace("&", " and ")
    return [w.rstrip("s") for w in _WORD.findall(name) if w not in ("the", "and")]


@functools.lru_cache(maxsize=1)
def _known() -> list[tuple[Replaced, list[str], str, bool]]:
    out = []
    for item in json.loads((FOLDER / "replaced_laws.json").read_text("utf-8"))["items"]:
        for old in item["old"]:
            *words, year = _words(old)
            out.append((Replaced(old, item["by"], dt.date.fromisoformat(item["since"])), words, year, _words(item["by"])[:-1] == words))
    return out


def count() -> int:
    return len(_known())


def replaced(text: str, on: dt.date | None = None) -> list[Replaced]:
    """The replaced laws a text names, as the law stands on a day. "Income-tax Act" alone may be the new one, so there the year has to be given."""
    said, on = _words(text), on or clock.today()
    out = []
    for law, words, year, same in _known():
        for i in range(len(said) - len(words) + 1) if on >= law.since else ():
            if said[i:i + len(words)] == words:
                after = next(iter(said[i + len(words):i + len(words) + 1]), "")
                if after == year or not same and not re.fullmatch(r"(?:1[89]|20)\d\d", after):
                    out.append(law)
                    break
    return out
