"""Record what the prospectus builder emits, without writing a .docx.

The point of doing it this way rather than writing a second renderer: the preview
and the generated document **cannot disagree**, because this runs the same chapter
functions over the same issuer. Only the sink changes — the docx helpers are
swapped for recorders that append structured blocks to a list.

A second renderer would drift the first time someone edited one and not the other,
and a preview that quietly differs from the file you download is worse than no
preview at all in a document that carries statutory liability.
"""
from __future__ import annotations

import contextlib
from typing import Any

from ..model import Issuer
from . import dap as D
from . import docx_helpers as H
from . import prospectus as P


class _Cell:
    """Stands in for a docx table cell. `_fill_cell` writes through `.text`."""
    __slots__ = ("text", "width", "bold")

    def __init__(self) -> None:
        self.text = ""
        self.width = None
        self.bold = False

    def merge(self, other: "_Cell") -> "_Cell":       # group rows merge across
        return self


class _Row:
    __slots__ = ("cells",)

    def __init__(self, n: int) -> None:
        self.cells = [_Cell() for _ in range(n)]


class _Table:
    """Enough of the python-docx table surface for the helpers that touch one."""

    def __init__(self, ncols: int) -> None:
        self.ncols = max(1, ncols)
        self.rows: list[_Row] = []
        self.alignment = None
        self.headers: list[str] = []

    def add_row(self) -> _Row:
        r = _Row(self.ncols)
        self.rows.append(r)
        return r

    def cell(self, r: int, c: int) -> _Cell:
        while len(self.rows) <= r:
            self.add_row()
        return self.rows[r].cells[c]

    def as_block(self) -> dict[str, Any]:
        body = [[c.text for c in r.cells] for r in self.rows]
        head = self.headers or []
        if not head and body:
            head, body = body[0], body[1:]
        return {"kind": "table", "headers": head, "rows": body}


def render(iss: Issuer, *, use_ai_narrative: bool = False) -> dict[str, Any]:
    """Run the real builder against a recording sink and return structured blocks."""
    blocks: list[dict[str, Any]] = []
    # Tables are appended when created, then mutated in place by the helpers that
    # add rows to them, so the recorded block has to be rendered lazily at the end.
    tables: list[_Table] = []

    def para(doc, text, *, size=H.BODY_PT, bold=False, italic=False, underline=False,
             align="justify", space_after=3, space_before=0):
        blocks.append({"kind": "para", "text": text, "bold": bold, "italic": italic,
                       "align": align, "size": size})
        return None

    def footnote(doc, text, *, italic=False):
        blocks.append({"kind": "note", "text": text, "italic": italic})
        return None

    def heading(doc, text, *, size=H.HEAD_PT, space_before=8):
        blocks.append({"kind": "heading", "text": text, "size": size})
        return None

    def title_bar(doc, text, *, shaded=True):
        blocks.append({"kind": "bar", "text": str(text).upper()})
        t = _Table(1)
        tables.append(t)
        return t

    def table(doc, headers, rows, *, widths_in=None, header_bold=True,
              size=H.BODY_PT, align_cells=None, header_center=True, header_shaded=True):
        ncols = len(headers) if headers else (len(rows[0]) if rows else 1)
        t = _Table(ncols)
        t.headers = list(headers or [])
        for row in rows:
            r = t.add_row()
            for i, val in enumerate(row):
                if isinstance(val, tuple):
                    val = val[0]
                if i < len(r.cells):
                    r.cells[i].text = str(val)
        idx = len(blocks)
        blocks.append({"kind": "table", "headers": t.headers, "rows": []})
        tables.append(t)
        t._block_idx = idx                                  # type: ignore[attr-defined]
        return t

    def merge_row(t, row_idx, text, *, bold=True, size=H.BODY_PT, align="left"):
        while len(t.rows) <= row_idx:
            t.add_row()
        t.rows[row_idx].cells[0].text = text
        for c in t.rows[row_idx].cells[1:]:
            c.text = ""
        return t.rows[row_idx].cells[0]

    def add_group_row(t, text, *, bold=True, size=H.BODY_PT):
        r = t.add_row()
        r.cells[0].text = text
        r.cells[0].bold = True
        return r.cells[0]

    def asset_frame(doc, label, owner, *, height_in=1.5):
        # The docx puts both lines in one table cell, and cell.text joins paragraphs
        # with a newline. The preview has to serialise identically or the equivalence
        # test in tests/preview_matches_docx.py fails — which is the point of it.
        blocks.append({"kind": "asset", "label": label, "owner": owner})
        return _Table(1)

    def asset_image(doc, data, caption="", *, width_in=3.0):
        blocks.append({"kind": "assetimage", "caption": caption})
        return None

    def page_break(doc):
        blocks.append({"kind": "break"})

    def qr_image(doc, url, caption, *, size_in=1.1):
        blocks.append({"kind": "note", "text": caption, "italic": True})

    def _fill_cell(cell, text, *, bold=False, italic=False, underline=False,
                   size=H.BODY_PT, align="left", color=None):
        cell.text = str(text)
        cell.bold = bold

    def _section(doc, text):
        blocks.append({"kind": "section", "text": text})

    def _chapter(doc, issuer, title, num=None):
        n = P.CHAPTER_NUM.get(title, num)
        blocks.append({"kind": "chapter", "num": n,
                       "text": P.issue_title(issuer, title), "raw": title})

    patches = {
        "para": para, "footnote": footnote, "heading": heading, "title_bar": title_bar,
        "table": table, "add_group_row": add_group_row, "page_break": page_break,
        "qr_image": qr_image, "_section": _section, "_chapter": _chapter,
        "asset_frame": asset_frame, "asset_image": asset_image,
        "new_document": _StubDoc,
    }
    if hasattr(P, "merge_row"):
        patches["merge_row"] = merge_row

    with _swapped(P, patches), _swapped(H, {"_fill_cell": _fill_cell,
                                            "merge_row": merge_row}):
        # build_prospectus ends in doc.save(out_path); the stub swallows it.
        P.build_prospectus(iss, _Sink(), use_ai_narrative=use_ai_narrative)

    for t in tables:
        i = getattr(t, "_block_idx", None)
        if i is not None:
            blocks[i] = t.as_block()

    return {"blocks": blocks, "chapters": _outline(blocks)}


def render_dap(iss: Issuer, *, use_ai_narrative: bool = False) -> dict[str, Any]:
    """Same principle as render(), for the Draft Abridged Prospectus: run the real
    dap.build_dap against a recording sink instead of a .docx writer."""
    blocks: list[dict[str, Any]] = []
    tables: list[_Table] = []

    def para(doc, text, *, size=H.BODY_PT, bold=False, italic=False, underline=False,
             align="justify", space_after=3, space_before=0):
        blocks.append({"kind": "para", "text": text, "bold": bold, "italic": italic,
                       "align": align, "size": size})
        return None

    def footnote(doc, text, *, italic=False):
        blocks.append({"kind": "note", "text": text, "italic": italic})
        return None

    def heading(doc, text, *, size=H.HEAD_PT, space_before=8):
        blocks.append({"kind": "heading", "text": text, "size": size})
        return None

    def title_bar(doc, text, *, shaded=True):
        blocks.append({"kind": "bar", "text": str(text).upper()})
        t = _Table(1)
        tables.append(t)
        return t

    def table(doc, headers, rows, *, widths_in=None, header_bold=True,
              size=H.BODY_PT, align_cells=None, header_center=True, header_shaded=True):
        ncols = len(headers) if headers else (len(rows[0]) if rows else 1)
        t = _Table(ncols)
        t.headers = list(headers or [])
        for row in rows:
            r = t.add_row()
            for i, val in enumerate(row):
                if isinstance(val, tuple):
                    val = val[0]
                if i < len(r.cells):
                    r.cells[i].text = str(val)
        idx = len(blocks)
        blocks.append({"kind": "table", "headers": t.headers, "rows": []})
        tables.append(t)
        t._block_idx = idx                                  # type: ignore[attr-defined]
        return t

    def add_group_row(t, text, *, bold=True, size=H.BODY_PT):
        r = t.add_row()
        r.cells[0].text = text
        r.cells[0].bold = True
        return r.cells[0]

    def page_break(doc):
        blocks.append({"kind": "break"})

    def qr_image(doc, url, caption, *, size_in=1.1):
        blocks.append({"kind": "note", "text": caption, "italic": True})

    def _fill_cell(cell, text, *, bold=False, italic=False, underline=False,
                   size=H.BODY_PT, align="left", color=None):
        cell.text = str(text)
        cell.bold = bold

    patches = {
        "para": para, "footnote": footnote, "heading": heading, "title_bar": title_bar,
        "table": table, "add_group_row": add_group_row, "page_break": page_break,
        "qr_image": qr_image, "new_document": _StubDoc,
    }

    with _swapped(D, patches), _swapped(H, {"_fill_cell": _fill_cell}):
        D.build_dap(iss, _Sink(), use_ai_narrative=use_ai_narrative)

    for t in tables:
        i = getattr(t, "_block_idx", None)
        if i is not None:
            blocks[i] = t.as_block()

    return {"blocks": blocks, "chapters": []}


def _outline(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Section/chapter index with the block offset each one starts at, so the
    preview can jump without re-rendering."""
    out: list[dict[str, Any]] = []
    for i, b in enumerate(blocks):
        if b["kind"] == "section":
            out.append({"at": i, "level": 0, "num": None, "title": b["text"]})
        elif b["kind"] == "chapter":
            out.append({"at": i, "level": 1, "num": b.get("num"), "title": b["text"]})
    return out


class _StubDoc:
    """Stands in for the Document. Every helper that would touch it is patched, so
    the only method that survives to be called is save()."""
    def __init__(self, iss=None):
        pass

    def save(self, path):        # the caller ends with doc.save(out_path)
        return None


class _Sink(str):
    """build_prospectus takes an out_path and calls doc.save(out_path); with
    new_document() stubbed the save is a no-op on a plain object, so the path is
    never touched. Subclassing str keeps the signature honest."""
    def __new__(cls):
        return super().__new__(cls, "<preview>")


@contextlib.contextmanager
def _swapped(mod, names: dict[str, Any]):
    old = {k: getattr(mod, k, None) for k in names}
    try:
        for k, v in names.items():
            setattr(mod, k, v)
        yield
    finally:
        for k, v in old.items():
            if v is None:
                with contextlib.suppress(AttributeError):
                    delattr(mod, k)
            else:
                setattr(mod, k, v)
