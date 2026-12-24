"""What was read from the files of a workspace, kept beside them and erased with them."""
from __future__ import annotations

from ..knowledge.store import Store
from . import reading, written
from .facts import VERSION

_READ = ("indexing", "ready")


class NotReadYet(RuntimeError):
    pass


def facts(store: Store, wid: str, doc: str, about: dict | None = None) -> dict:
    """The facts of one document. Read once, and again when the reading improves."""
    about = about or store.document(wid, doc)                   # also checks that it is this workspace's
    got = store.record(wid, "facts", doc)
    if got and got["version"] == VERSION:
        return got
    if about["state"] not in _READ:
        raise NotReadYet(about["error"] or "This file is still being read. Try again in a moment.")
    return _keep(store, wid, doc, reading.read(store.pages(doc)))


def _keep(store: Store, wid: str, doc: str, got: dict) -> dict:
    count: dict[str, int] = {}
    for f in got["facts"]:
        count[f["kind"]] = count.get(f["kind"], 0) + 1
    store.change(wid, "facts", doc, lambda _: got)
    store.change(wid, "found", doc, lambda _: {"doc": doc, "count": count, "version": VERSION})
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
            got = facts(store, wid, d["id"], d)
            out.append({"doc": d["id"], "name": d["name"], "category": d["category"], "created": d["created"], "facts": got["facts"], "statements": got["statements"]})
    return out


def counts(store: Store, wid: str) -> dict[str, dict[str, int]]:
    return {r["doc"]: r["count"] for r in store.records(wid, "found")}
