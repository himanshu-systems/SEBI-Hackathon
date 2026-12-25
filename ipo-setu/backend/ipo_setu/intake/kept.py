"""What was read from the files of a workspace, kept beside them and erased with them."""
from __future__ import annotations

import logging
import time

from ..knowledge.store import NotFound, Store
from . import reading, written
from .facts import VERSION

log = logging.getLogger(__name__)
_READ = ("indexing", "ready")
_AT_WORK_S = 600            # reading the facts of the longest filing takes seconds
_TRIES = 2
NO_FACTS = "The figures and names in this file could not be read automatically. Its pages can still be searched and asked about; type the values in yourself."


class NotReadYet(RuntimeError):
    pass


def facts(store: Store, wid: str, doc: str, about: dict | None = None, *, alone: bool = False) -> dict:
    """The facts of one document. Read once, and again when the reading improves.

    That it has begun is written down first. So a file that takes the process down here is given up after the second
    time, and does not take down whatever asks next. ``alone`` says that nobody else can be at it."""
    about = about or store.document(wid, doc)                   # also checks that it is this workspace's
    got = store.record(wid, "facts", doc)
    tries = 0
    if got and got["version"] == VERSION:
        if "begun" not in got:
            return got
        tries = got["tries"]
    if about["state"] not in _READ or tries and not alone and time.time() - got["begun"] < _AT_WORK_S:
        raise NotReadYet(about["error"] or "This file is still being read. Try again in a moment.")
    none = {"version": VERSION, "facts": [], "statements": {}}
    if tries >= _TRIES:
        return _keep(store, wid, doc, {**none, "problem": NO_FACTS})
    store.change(wid, "facts", doc, lambda _: {**none, "begun": time.time(), "tries": tries + 1}, about=doc)
    try:
        return _keep(store, wid, doc, reading.read(store.pages(doc)))
    except NotFound:                                            # erased meanwhile, so nothing of it may be kept
        raise
    except Exception:
        log.exception("could not read facts from %s", doc)
        return _keep(store, wid, doc, {**none, "problem": NO_FACTS})


def _keep(store: Store, wid: str, doc: str, got: dict) -> dict:
    count: dict[str, int] = {}
    for f in got["facts"]:
        count[f["kind"]] = count.get(f["kind"], 0) + 1
    store.change(wid, "facts", doc, lambda _: got, about=doc)
    store.change(wid, "found", doc, lambda _: {"doc": doc, "count": count, "version": VERSION}, about=doc)
    return got


def with_ai(store: Store, wid: str, doc: str, kinds: list[str], llm=None) -> tuple[dict, dict]:
    """Ask the model for what the rules missed in this document. (facts, account of what was asked and dropped)"""
    got = facts(store, wid, doc)
    more, account = written.fill(got, list(store.pages(doc)), kinds, llm)
    if more is not got:
        _keep(store, wid, doc, more)
    return more, account


def readings(store: Store, wid: str, docs: list[str] | None = None) -> list[dict]:
    """Every finished document of a workspace with its facts, ready to be put side by side."""
    out = []
    for d in store.documents(wid):
        if d["state"] in _READ and (docs is None or d["id"] in docs):
            try:
                got = facts(store, wid, d["id"], d)
            except (NotReadYet, NotFound):
                continue
            out.append({"doc": d["id"], "name": d["name"], "category": d["category"], "created": d["created"], "facts": got["facts"], "statements": got["statements"]})
    return out


def counts(store: Store, wid: str) -> dict[str, dict[str, int]]:
    return {r["doc"]: r["count"] for r in store.records(wid, "found")}
