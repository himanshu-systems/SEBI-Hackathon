"""Remember the results of pure functions of the issuer document.

`validate`, `worklist`, `evidence`, `assets` and the review all run the rule engine over the same
issuer. A page that asks for all of them at once would run every check several times over.

Results are keyed on a hash of what they were computed from and on the state of the law, so any edit,
and any amendment, misses and recomputes and nothing is ever stale. Bounded, least recently used first out. Two requests for the same thing at the
same time compute it once: the second waits for the first.

Nothing that writes or builds a file is kept here, and nothing is written to disk.
"""
from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from typing import Any, Callable

from .policy import registry

MAX_ENTRIES = 64

_store: "OrderedDict[tuple[str, ...], Any]" = OrderedDict()
_stats = {"hit": 0, "miss": 0}
_lock = threading.Lock()
_running: dict[tuple[str, ...], threading.RLock] = {}


def issuer_key(payload: dict) -> str:
    """Stable hash of a JSON document.

    sort_keys so a re-ordered but identical document still hits; default=str so an
    unexpected type degrades to a miss rather than raising inside a request.
    """
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.blake2b(blob.encode("utf-8"), digest_size=16).hexdigest()


def memo(name: str, payload: dict, compute: Callable[[], Any], *, keep: Callable[[Any], bool] = lambda v: True) -> Any:
    """`keep` says whether a result is worth remembering; a failed attempt is not."""
    key = (name, issuer_key(payload), registry.stamp())
    with _lock:
        if key in _store:
            return _hit(key)
        turn = _running.setdefault(key, threading.RLock())
    with turn:
        with _lock:
            if key in _store:
                return _hit(key)
        try:
            value = compute()
            with _lock:
                _stats["miss"] += 1
                if keep(value):
                    _store[key] = value
                    while len(_store) > MAX_ENTRIES:
                        _store.popitem(last=False)
            return value
        finally:
            with _lock:
                _running.pop(key, None)


def _hit(key: tuple[str, ...]) -> Any:
    _stats["hit"] += 1
    _store.move_to_end(key)
    return _store[key]


def forget(name: str) -> None:
    """Drop everything remembered under this name."""
    with _lock:
        for key in [k for k in _store if k[0] == name]:
            del _store[key]


def stats() -> dict:
    with _lock:
        total = _stats["hit"] + _stats["miss"]
        return {**_stats, "entries": len(_store), "hitRate": round(100 * _stats["hit"] / total, 1) if total else 0.0}


def clear() -> None:
    with _lock:
        _store.clear()
