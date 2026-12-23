"""Ranking pieces shared by the law library and the document library."""
from __future__ import annotations

import math
import sqlite3
from typing import Iterable, Sequence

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
