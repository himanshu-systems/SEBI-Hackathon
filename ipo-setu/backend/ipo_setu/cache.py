"""Memoise the pure derivations over an issuer.

`validate`, `worklist`, `evidence` and `assets` are all pure functions of the issuer
document, and several of them run the rule engine internally. A dashboard that asks
for all four therefore evaluates the same 57 rules three or four times over.

Keyed on a hash of the canonical JSON, so any edit to the issuer misses the cache and
recomputes — there is no staleness window. Bounded and LRU so a long session cannot
grow it without limit.

Deliberately not caching anything that writes, calls a model, or builds a file: those
are not pure, and a cached "generated" document would be a correctness bug rather than
a speed-up.
"""
from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from typing import Any, Callable

MAX_ENTRIES = 32

_store: "OrderedDict[tuple[str, str], Any]" = OrderedDict()
_stats = {"hit": 0, "miss": 0}


def issuer_key(payload: dict) -> str:
    """Stable hash of the issuer document.

    sort_keys so a re-ordered but identical document still hits; default=str so an
    unexpected type degrades to a miss rather than raising inside a request.
    """
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.blake2b(blob.encode("utf-8"), digest_size=16).hexdigest()


def memo(name: str, payload: dict, compute: Callable[[], Any]) -> Any:
    key = (name, issuer_key(payload))
    if key in _store:
        _stats["hit"] += 1
        _store.move_to_end(key)
        return _store[key]
    _stats["miss"] += 1
    value = compute()
    _store[key] = value
    _store.move_to_end(key)
    while len(_store) > MAX_ENTRIES:
        _store.popitem(last=False)
    return value


def stats() -> dict:
    total = _stats["hit"] + _stats["miss"]
    return {**_stats, "entries": len(_store),
            "hitRate": round(100 * _stats["hit"] / total, 1) if total else 0.0}


def clear() -> None:
    _store.clear()
    _stats.update(hit=0, miss=0)
