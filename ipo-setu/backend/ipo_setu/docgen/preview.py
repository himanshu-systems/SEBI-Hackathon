"""Record what the document builders say, without writing a .docx.

The preview runs the same chapter functions over the same issuer as the download, so the two cannot
disagree. Only the document they are given differs: a `Record` keeps structured blocks where a real
document lays out paragraphs (`docx_helpers.recordable` hands each call to it). Every request has its
own Record, so any number of people can preview at once.

A second renderer would drift the first time someone edited one and not the other, and a preview that
quietly differs from the file you download is worse than no preview at all in a document that carries
statutory liability.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from ..model import PLACEHOLDER, Issuer
from . import dap as D
from . import docx_helpers as H
from . import prospectus as P


class _Cell:
    def __init__(self) -> None:
        self.text, self.bold = "", False

    def on_fill_cell(self, text, *, bold=False, **_) -> None:
        self.text, self.bold = str(text), bold

    def on_page_number_of(self, mark, **_) -> None:
        self.text = PLACEHOLDER                 # Word works it out; there are no pages here


class _Row:
    def __init__(self, n: int) -> None:
        self.cells = [_Cell() for _ in range(n)]


class _Table:
    """As much of a Word table as the chapter functions use."""

    def __init__(self, headers, rows, ncols: int) -> None:
        self.headers, self.ncols, self.rows, self.groups = [str(h) for h in headers or []], max(1, ncols), [], []
        for row in rows:
            for cell, value in zip(self.add_row().cells, row):
                cell.text = str(value[0] if isinstance(value, tuple) else value)

    def add_row(self) -> _Row:
        self.rows.append(_Row(self.ncols))
        return self.rows[-1]

    def on_add_group_row(self, text, **_) -> _Cell:
        self.groups.append(len(self.rows))
        cell = self.add_row().cells[0]
        cell.text, cell.bold = str(text), True
        return cell

    def block(self) -> dict[str, Any]:
        head, body = self.headers, [[c.text for c in r.cells] for r in self.rows]
        groups = self.groups
        if not head and body:
            head, body, groups = body[0], body[1:], [g - 1 for g in groups]
        return {"kind": "table", "headers": head, "rows": body, "groups": groups}


class Record:
    """Stands in for the Word document."""

    def __init__(self) -> None:
        self._items: list[Any] = []

    def blocks(self) -> list[dict[str, Any]]:
        return [i.block() if isinstance(i, _Table) else i for i in self._items]     # tables are filled after they are added

    def save(self, path) -> None:
        """Nothing to write."""

    def _keep(self, kind: str, **fields) -> None:
        self._items.append({"kind": kind, **fields})

    def on_para(self, text, *, size=H.BODY_PT, bold=False, italic=False, align="justify", **_):
        self._keep("para", text=text, bold=bold, italic=italic, align=align, size=size)

    def on_footnote(self, text, *, italic=False):
        self._keep("note", text=text, italic=italic)

    def on_heading(self, text, *, size=H.HEAD_PT, **_):
        self._keep("heading", text=text, size=size)

    def on_title_bar(self, text, **_):
        self._keep("bar", text=str(text).upper())

    def on_table(self, headers, rows, **_) -> _Table:
        t = _Table(headers, rows, len(headers) if headers else len(rows[0]) if rows else 1)
        self._items.append(t)
        return t

    def on_page_break(self):
        self._keep("break")

    def on_asset_frame(self, label, owner, **_):
        self._keep("asset", label=label, owner=owner)

    def on_asset_image(self, data, caption="", **_):
        self._keep("assetimage", caption=caption)

    def on_qr_beside(self, url, caption, text, **_):
        self._keep("note", text=caption, italic=True)
        self.on_para(text)

    def on_section(self, text):
        self._keep("section", text=text)

    def on_chapter(self, iss, title):
        self._keep("chapter", num=P.CHAPTER_NUM[title], text=P.issue_title(iss, title), raw=title)


def render(iss: Issuer, *, use_ai_narrative: bool = False) -> dict[str, Any]:
    """The offer document as blocks, with an index of its chapters."""
    doc = Record()
    P.build_prospectus(iss, "", use_ai_narrative=use_ai_narrative, doc=doc)
    blocks = doc.blocks()
    return {"blocks": blocks, "chapters": _outline(blocks)}


def render_dap(iss: Issuer, *, use_ai_narrative: bool = False) -> dict[str, Any]:
    """The Draft Abridged Prospectus, the same way."""
    doc = Record()
    D.build_dap(iss, "", use_ai_narrative=use_ai_narrative, doc=doc)
    return {"blocks": doc.blocks(), "chapters": []}


def _outline(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Section and chapter index with the block each one starts at, so the preview can jump."""
    return [{"at": i, "level": int(b["kind"] == "chapter"), "num": b.get("num"), "title": b["text"]}
            for i, b in enumerate(blocks) if b["kind"] in ("section", "chapter")]


def fingerprints(blocks: list[dict[str, Any]]) -> dict[int, str]:
    """A digest of what each chapter says. An approval holds only while the digest it was given on does."""
    out: dict[int, Any] = {}
    now = None
    for b in blocks:
        if b["kind"] in ("section", "chapter"):
            now = b.get("num")
        if now is not None:
            out.setdefault(now, hashlib.sha256()).update(json.dumps(b, sort_keys=True, ensure_ascii=False).encode())
    return {num: h.hexdigest()[:16] for num, h in out.items()}
