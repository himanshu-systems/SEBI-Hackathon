"""Page-by-page PDF reading on PDFium.

Why not pypdf, which the project already used: on the 504-page Norspin filing pypdf takes
about 11 seconds and holds the whole document, while PDFium takes under two and stays flat.
More importantly PDFium exposes where each character sits, which is what lets a table row
come out as a row (`Revenue from Operations | 8,717.08 | 10,064.84`) instead of a column of
labels followed by a column of loose numbers.
"""
from __future__ import annotations

import ctypes
import re
import threading
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import pypdfium2 as pdfium
import pypdfium2.raw as raw

# PDFium is not thread-safe, not even across separate documents. Every call goes through here.
LOCK = threading.RLock()

CELL = " | "


class PdfError(ValueError):
    """The PDF cannot be opened. The message is written for the person who uploaded it."""


@dataclass
class Char:
    c: str
    x0: float
    x1: float
    y: float            # baseline, measured from the top of the page
    size: float
    bold: bool
    spaced: bool = False        # PDFium saw a space before this character


@dataclass
class TextLine:
    y: float
    x0: float
    x1: float
    size: float
    bold: bool
    cells: list[tuple[float, float, str]] = field(default_factory=list)
    marks: list[int] = field(default_factory=list)      # superscript footnote numbers

    @property
    def text(self) -> str:
        return CELL.join(t for _, _, t in self.cells)


@dataclass
class PdfPage:
    number: int
    width: float
    height: float
    lines: list[TextLine]
    fonts: set[str]
    images: int             # raster images covering a real part of the page

    @property
    def text(self) -> str:
        return "\n".join(l.text for l in self.lines)


class PdfFile:
    """An open PDF. Pages are loaded one at a time and released again."""

    def __init__(self, source: str | Path | bytes, password: str | None = None):
        with LOCK:
            try:
                self._doc = pdfium.PdfDocument(source if isinstance(source, bytes) else str(source),
                                               password=password)
            except pdfium.PdfiumError as e:
                if "assword" in str(e):
                    raise PdfError("This PDF is password-protected. Remove the password and upload it again, "
                                   "or enter the password when uploading.") from None
                raise PdfError("This file could not be opened as a PDF. It may be damaged or only partly "
                               "downloaded.") from None
            self.count = len(self._doc)

    def close(self) -> None:
        with LOCK:
            self._doc.close()

    def __enter__(self) -> "PdfFile":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def page(self, number: int, *, superscripts: bool = False) -> PdfPage:
        with LOCK:
            pg = self._doc[number - 1]
            try:
                w, h = pg.get_size()
                chars, fonts = _chars(pg, h)
                images = _image_count(pg, w, h)
            finally:
                pg.close()
        return PdfPage(number, w, h, _lines(chars, superscripts), fonts, images)

    def pages(self, start: int = 1) -> Iterator[PdfPage]:
        for n in range(start, self.count + 1):
            yield self.page(n)

    def render(self, number: int, scale: float = 2.0):
        """The page as a PIL image, for OCR and for showing a citation in place."""
        with LOCK:
            pg = self._doc[number - 1]
            try:
                return pg.render(scale=scale).to_pil().convert("RGB")
            finally:
                pg.close()

    def locate(self, number: int, quote: str) -> list[tuple[float, float, float, float]]:
        """Boxes (left, top, right, bottom in points) covering a quotation, for highlighting."""
        with LOCK:
            pg = self._doc[number - 1]
            try:
                _, h = pg.get_size()
                chars, _ = _chars(pg, h)
            finally:
                pg.close()
        have, owner = [], []
        for i, ch in enumerate(chars):
            for c in _solid(ch.c):                      # a ligature is one box and two letters
                have.append(c)
                owner.append(i)
        hay = "".join(have)

        def span(text: str) -> list[int]:
            want = "".join(_solid(text))
            at = hay.find(want) if len(want) >= 4 else -1
            return list(range(at, at + len(want))) if at >= 0 else []
        found = span(quote)
        if not found:                                   # a table is not drawn in reading order: find it cell by cell
            found = [k for piece in re.split(r"\n| \| ", quote) for k in span(piece)]
        rows: dict[int, list[Char]] = {}
        for c in (chars[owner[k]] for k in found):
            rows.setdefault(round(c.y / 3), []).append(c)
        return [box for r in rows.values() for box in _boxes(r)]


def _solid(text: str) -> list[str]:
    """Letters, digits and vowel signs. Line breaks, commas, quotation marks and hyphens differ between
    a page and the text read from it, so they take no part in finding one in the other."""
    return [c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum() or unicodedata.category(c)[0] == "M"]


def _boxes(line: list[Char]) -> list[tuple[float, float, float, float]]:
    """One box for each run of a line, so a highlight does not cross the gap between two columns."""
    line = sorted(line, key=lambda c: c.x0)
    runs = [[line[0]]]
    for c in line[1:]:
        runs[-1].append(c) if c.x0 - runs[-1][-1].x1 < 1.5 * c.size else runs.append([c])
    return [(r[0].x0 - 1, min(c.y - c.size * 0.82 for c in r), max(c.x1 for c in r) + 1, max(c.y + c.size * 0.24 for c in r))
            for r in runs]


def _chars(page, height: float) -> tuple[list[Char], set[str]]:
    tp = page.get_textpage()
    try:
        n = tp.count_chars()
        # The *loose* box is the advance width. The ordinary box is the inked outline, and a thin
        # "1" then appears to have gaps around it — which would split 1,198.11 into "1 ,198. 1 1".
        box = raw.FS_RECTF()
        ox, oy = ctypes.c_double(), ctypes.c_double()
        buf, flags = ctypes.create_string_buffer(128), ctypes.c_int()
        out: list[Char] = []
        fonts: set[str] = set()
        last_font = None
        pending = 0
        spaced = False
        for i in range(n):
            u = raw.FPDFText_GetUnicode(tp, i)
            if u in (0x20, 0xA0, 0x09, 0x0D, 0x0A):
                spaced = True
                continue
            if u in (0, 0xFFFE, 0xFFFF):
                continue
            if 0xD800 <= u <= 0xDBFF:            # high surrogate: wait for the low half
                pending = u
                continue
            if 0xDC00 <= u <= 0xDFFF and pending:
                u, pending = 0x10000 + ((pending - 0xD800) << 10) + (u - 0xDC00), 0
            size = raw.FPDFText_GetFontSize(tp, i)
            raw.FPDFText_GetLooseCharBox(tp, i, box)
            raw.FPDFText_GetCharOrigin(tp, i, ox, oy)
            weight = raw.FPDFText_GetFontWeight(tp, i)
            if i % 40 == 0:
                raw.FPDFText_GetFontInfo(tp, i, buf, 128, flags)
                if buf.value and buf.value != last_font:
                    last_font = buf.value
                    fonts.add(buf.value.decode("utf-8", "replace"))
            if size <= 1.01:                     # generated spaces and scaled text report size 1
                size = abs(box.top - box.bottom) / 1.15 or (out[-1].size if out else 10.0)
            x0, x1 = (box.left, box.right) if box.right > box.left else (ox.value, ox.value + 0.4 * size)
            out.append(Char(chr(u), x0, x1, height - oy.value, size, weight >= 600, spaced))
            spaced = False
        return out, fonts
    finally:
        tp.close()


def _image_count(page, w: float, h: float) -> int:
    n = 0
    try:
        for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=2):
            a, b, c, d = obj.get_bounds() if hasattr(obj, "get_bounds") else obj.get_pos()
            if (c - a) * (d - b) > 0.2 * w * h:
                n += 1
    except Exception:       # a malformed image object must not stop the text being read
        pass
    return n


def _lines(chars: list[Char], superscripts: bool) -> list[TextLine]:
    ink = [c for c in chars if not c.c.isspace()]
    if not ink:
        return []
    sizes: dict[float, int] = {}
    for c in ink:
        sizes[round(c.size, 1)] = sizes.get(round(c.size, 1), 0) + 1
    body = max(sizes, key=sizes.get)

    # 1. baselines. Small raised characters are footnote markers, attached afterwards.
    small = [c for c in ink if c.size <= body * 0.72 and c.c.isdigit()] if superscripts else []
    small_ids = {id(c) for c in small}
    rows: list[list[Char]] = []
    for c in sorted((c for c in ink if id(c) not in small_ids), key=lambda c: c.y):
        if rows and abs(c.y - rows[-1][0].y) <= max(1.6, 0.18 * c.size):
            rows[-1].append(c)
        else:
            rows.append([c])
    # sorted() is by y only, so a long table row whose cells differ by a hair can split; rejoin
    lines = [_line(r) for r in rows]
    for m in _group_marks(small):
        if lines:
            y = m[0].y
            near = min(lines, key=lambda ln: abs(ln.y - (y + 4)))
            digits = "".join(c.c for c in m)
            if len(digits) <= 4:
                near.marks.append(int(digits))
    return _stitch(lines)


def _group_marks(small: list[Char]) -> list[list[Char]]:
    out: list[list[Char]] = []
    for c in sorted(small, key=lambda c: (round(c.y), c.x0)):
        if out and abs(c.y - out[-1][-1].y) < 2 and c.x0 - out[-1][-1].x1 < 2:
            out[-1].append(c)
        else:
            out.append([c])
    return out


_MARKER = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2}){1,4}\.?|\(?(?:\d{1,3}[A-Z]?|[a-zA-Z]{1,2}|[ivxlIVXL]{1,6})[.)]|[•●▪➢✓\-–*o\uf0b7\uf0d8\uf0a7])$")


def _line(row: list[Char]) -> TextLine:
    row = sorted(row, key=lambda c: (c.x0, c.x1))
    size = sorted(c.size for c in row)[len(row) // 2]
    cells: list[tuple[float, float, str]] = []
    cur, x0, prev = [], row[0].x0, None
    for c in row:
        if prev is not None:
            gap = c.x0 - prev.x1
            if gap > max(1.15 * size, 7.0):               # a column gutter
                cells.append((x0, prev.x1, "".join(cur)))
                cur, x0 = [], c.x0
            elif (c.spaced and gap > 0.02 * size or gap > 0.2 * size) and not _combining(c.c):
                cur.append(" ")
        cur.append(c.c)
        if prev is None or c.x1 > prev.x1 or c.x0 > prev.x0 + 0.1:
            prev = c
    cells.append((x0, prev.x1, "".join(cur)))
    if len(cells) > 1 and _MARKER.match(cells[0][2]):      # "(a)<tab>text" is a list item, not a table row
        a, b = cells[0], cells[1]
        cells[:2] = [(a[0], b[1], f"{a[2]} {b[2]}")]
    bold = sum(c.bold for c in row) > 0.6 * len(row)
    return TextLine(row[0].y, row[0].x0, max(c.x1 for c in row), size, bold,
                    [(a, b, t.strip()) for a, b, t in cells if t.strip()])


def _combining(ch: str) -> bool:
    import unicodedata
    return unicodedata.category(ch) in ("Mn", "Mc", "Me")


_NUMERIC = set("0123456789.,()-%–—₹[]●*+/ ")


def _stitch(lines: list[TextLine]) -> list[TextLine]:
    """Rejoin a table label that wraps around its own figures.

    In a printed table the figures are centred against a two- or three-line label, so by
    baseline they arrive as label / figures / rest-of-label. Read that way the figure has lost
    its meaning. When a figures-only line sits closer to its neighbours than normal line
    spacing, and to their right, it belongs to them.
    """
    if len(lines) < 3:
        return lines
    gaps = sorted(b.y - a.y for a, b in zip(lines, lines[1:]) if b.y > a.y)
    normal = gaps[len(gaps) // 2] if gaps else 12
    out: list[TextLine] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        if out and _figures(ln):
            above = out[-1]
            below = lines[i + 1] if i + 1 < len(lines) else None
            up = ln.y - above.y < 0.86 * normal and len(above.cells) == 1 and above.x1 <= ln.x0 + 2 \
                and not _figures(above)
            down = below is not None and below.y - ln.y < 0.86 * normal and len(below.cells) == 1 \
                and below.x1 <= ln.x0 + 2 and not _figures(below)
            if up or down:
                label = [above.cells[0][2]] if up else []
                if up:
                    out.pop()
                if down:
                    label.append(below.cells[0][2])
                    i += 1
                x0 = above.x0 if up else below.x0
                out.append(TextLine(ln.y, x0, ln.x1, ln.size, ln.bold,
                                    [(x0, ln.x0 - 4, " ".join(label))] + ln.cells, ln.marks))
                i += 1
                continue
        out.append(ln)
        i += 1
    return out


def _figures(ln: TextLine) -> bool:
    t = "".join(c[2] for c in ln.cells)
    return any(ch.isdigit() for ch in t) and all(ch in _NUMERIC for ch in t)
