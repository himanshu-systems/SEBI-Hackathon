"""Page-by-page PDF reading on PDFium.

Why not pypdf, which the project already used: on the 504-page Norspin filing pypdf takes
about 11 seconds and holds the whole document, while PDFium takes under two and stays flat.
More importantly PDFium exposes where each character sits, which is what lets a table row
come out as a row (`Revenue from Operations | 8,717.08 | 10,064.84`) instead of a column of
labels followed by a column of loose numbers.
"""
from __future__ import annotations

import ctypes
import logging
import math
import re
import struct
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import groupby
from pathlib import Path
from typing import Iterable, Iterator

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from . import grid
from .textnorm import DRAWN

log = logging.getLogger(__name__)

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
    led: bool = False                                   # the first of them stands before the line's first word

    @property
    def text(self) -> str:
        return CELL.join(t for _, _, t in self.cells)


@dataclass
class PdfPage:
    number: int
    width: float            # as it is read: a sideways table counts as turned upright
    height: float
    lines: list[TextLine]
    fonts: set[str]
    images: int             # raster images covering a real part of the page
    grids: list[grid.Grid] = field(default_factory=list)    # tables with drawn borders; their text is not in ``lines``
    foot: float | None = None                               # where the line above the footnotes is drawn, when asked for them

    @property
    def text(self) -> str:
        return "\n".join([l.text for l in self.lines] + [CELL.join(c.text for c in row if c.text) for g in self.grids for row in g.lines()])

    @property
    def items(self) -> list["TextLine | grid.Grid"]:
        """Lines and tables from top to bottom."""
        return sorted([*self.lines, *self.grids], key=lambda i: i.y if isinstance(i, TextLine) else i.top)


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

    def page(self, number: int, *, superscripts: bool = False, tables: bool = False) -> PdfPage:
        with LOCK:
            pg = self._doc[number - 1]
            try:
                chars, others, fonts, turn = _chars(pg)
                images = _image_count(pg, *pg.get_size())
                rules = _rules(pg, turn) if (tables or superscripts) and chars else None
                chars = _rupees(pg, turn, chars) if superscripts else chars
            finally:
                pg.close()
        ink = _ordinals([c for c in _undrawn(chars) if not c.c.isspace()])
        marks = _marks(ink) if superscripts else []
        ink = _without(ink, marks)
        grids: list[grid.Grid] = []
        if tables and rules and all(rules):
            grids, used = grid.find(ink, *rules, _line, small=superscripts)     # those who ask for footnotes read a rulebook
            ink = [c for c in ink if id(c) not in used]
        lines = _lines(ink, [m for m in marks if not any(g.noted(_number(m), m[0].x0, m[0].y - 0.3 * m[0].size) for g in grids)])
        for ln in (ln for part in others for ln in _lines([c for c in part if not c.c.isspace()])):     # a watermark, a stamp, a note up the margin
            ln.y = max([turn.height, *(o.y for o in lines[-1:])]) + 14
            lines.append(ln)
        left = min((ln.x0 for ln in lines), default=0.0)
        foot = [y for y, x0, x1 in (rules[0] if superscripts and rules else []) if abs(x1 - x0 - _SEPARATOR) < 2.5 and abs(x0 - left) < 20]
        return PdfPage(number, turn.width, turn.height, lines, fonts, images, grids, max(foot, default=None))

    def pages(self, start: int = 1) -> Iterator[PdfPage]:
        for n in range(start, self.count + 1):
            yield self.page(n)

    def raw(self, number: int) -> str:
        """The page's text just as the file gives it, in no useful order: what everything read from it is measured against."""
        with LOCK:
            pg = self._doc[number - 1]
            try:
                return pg.get_textpage().get_text_bounded()
            finally:
                pg.close()

    def render(self, number: int, scale: float = 2.0, grey: bool = False, most: int = 40_000_000):
        """The page as a PIL image of at most so many dots, for OCR and for showing a citation in place."""
        with LOCK:
            pg = self._doc[number - 1]
            try:
                w, h = pg.get_size()
                scale = min(scale, math.sqrt(most / max(w * h, 1)), 16_000 / max(w, h, 1))
                return pg.render(scale=scale, grayscale=grey).to_pil().convert("L" if grey else "RGB")
            finally:
                pg.close()

    def locate(self, number: int, quote: str) -> list[tuple[float, float, float, float]]:
        """Boxes (left, top, right, bottom) covering a quotation, as shares of the page as it is shown."""
        with LOCK:
            pg = self._doc[number - 1]
            try:
                chars, others, _, turn = _chars(pg)
                shown = Turn.of(pg, raw.FPDFPage_GetRotation(pg) * 90)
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
        return [turn.onto(shown, box) for r in rows.values() for box in _boxes(r)]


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


@dataclass
class Turn:
    """From a page's own coordinates, where up is more, to the page as it is read: turned clockwise by so many
    degrees, measured from its top left corner, where down is more."""
    a: float
    b: float
    c: float
    d: float
    e: float
    f: float
    width: float
    height: float

    @classmethod
    def of(cls, page, degrees: float) -> "Turn":
        box = raw.FS_RECTF()
        if raw.FPDF_GetPageBoundingBox(page, box):
            l, b, r, t = box.left, box.bottom, box.right, box.top
        else:
            (r, t), l, b = page.get_size(), 0.0, 0.0
        cos, sin = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
        us = [x * cos + y * sin for x in (l, r) for y in (b, t)]
        vs = [x * sin - y * cos for x in (l, r) for y in (b, t)]
        return cls(cos, sin, sin, -cos, -min(us), -min(vs), max(us) - min(us), max(vs) - min(vs))

    def __call__(self, x: float, y: float) -> tuple[float, float]:
        return self.a * x + self.c * y + self.e, self.b * x + self.d * y + self.f

    def onto(self, other: "Turn", box: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        """A box on this page, on the same page turned another way, as shares of its width and height."""
        det = self.a * self.d - self.b * self.c
        at = []
        for u in (box[0] - self.e, box[2] - self.e):
            for v in (box[1] - self.f, box[3] - self.f):
                at.append(other((self.d * u - self.c * v) / det, (self.a * v - self.b * u) / det))
        return (min(x for x, _ in at) / other.width, min(y for _, y in at) / other.height,
                max(x for x, _ in at) / other.width, max(y for _, y in at) / other.height)


def _chars(page) -> tuple[list[Char], list[list[Char]], set[str], Turn]:
    """The characters of a page as it is read, those written at another angle apart from them, its fonts, and how it was turned.

    A wide table is often printed sideways on an upright page, or the page itself is turned. Read in the page's own
    coordinates its words fall apart into letters, and upside down 471.10 becomes 01.174."""
    tp = page.get_textpage()
    try:
        n = tp.count_chars()
        # The *loose* box is the advance width. The ordinary box is the inked outline, and a thin
        # "1" then appears to have gaps around it — which would split 1,198.11 into "1 ,198. 1 1".
        box = raw.FS_RECTF()
        ox, oy = ctypes.c_double(), ctypes.c_double()
        buf, flags = ctypes.create_string_buffer(128), ctypes.c_int()
        found: list[tuple] = []
        angles: Counter = Counter()
        faces: dict[tuple[bytes, int], bool] = {}           # (the name of a font, its thickness): whether it is bold
        pending = 0
        spaced = turned = False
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
            raw.FPDFText_GetFontInfo(tp, i, buf, 128, flags)
            face = buf.value, raw.FPDFText_GetFontWeight(tp, i)
            if face not in faces:
                faces[face] = _is_bold(tp, i, *face)
            angle = 0.0
            l, b, r, t = box.left, box.bottom, box.right, box.top
            if turned or i % 40 == 0 or abs(ox.value - l) > 0.06 * size:            # upright text begins where its box does
                angle = -math.degrees(raw.FPDFText_GetCharAngle(tp, i)) % 360
                angle = 0.0 if angle < 0.1 or angle > 359.9 else angle
                turned = turned or angle != 0
            found.append((chr(u), ox.value, oy.value, l, b, r, t, size, faces[face], spaced, angle))
            if turned:
                angles[round(angle)] += 1
            spaced = False
        fonts = {name.decode("utf-8", "replace") for name, _ in faces if name}
    finally:
        tp.close()
    if not turned:
        turn = Turn.of(page, 0.0 if found else raw.FPDFPage_GetRotation(page) * 90)
        return _placed(found, turn, 0.0), [], fonts, turn
    angles[0] += len(found) - sum(angles.values())
    main = max(angles, key=angles.get)

    def away(c: tuple, way: float) -> float:
        return (c[-1] - way + 180) % 360 - 180
    near: list[tuple] = []
    left: list[tuple] = []
    for other, run in groupby(found, lambda c: abs(away(c, main)) > 3):             # a scan's text layer follows its tilt
        run = list(run)
        (left if other and len(run) > 2 else near).extend(run)                      # a slanted hyphen is still part of its word
    exact = main + sorted(away(c, main) for c in near)[len(near) // 2]
    turn, others = Turn.of(page, exact), []
    while left:
        way = left[0][-1]
        others.append(_placed([c for c in left if abs(away(c, way)) <= 3], Turn.of(page, way), way))
        left = [c for c in left if abs(away(c, way)) > 3]
    return _placed(near, turn, exact), others, fonts, turn


_BOLD = re.compile(rb"bold|black|heavy|demi", re.I)


def _is_bold(tp, i: int, name: bytes, weight: int) -> bool:
    """Whether a character is bold. What a PDF says of the thickness of a font is missing for the fonts every reader has, and
    nonsense in what "Microsoft: Print To PDF" writes: 4200 for plain Arial. Then the font file within the PDF tells."""
    if _BOLD.search(name):
        return True
    if 100 <= weight <= 1000:
        return weight >= 600
    obj, size = raw.FPDFText_GetTextObject(tp, i), ctypes.c_size_t()
    font = raw.FPDFTextObj_GetFont(obj) if obj else None
    if not font or raw.FPDFFont_GetIsEmbedded(font) != 1 or not raw.FPDFFont_GetFontData(font, None, 0, size) or size.value < 60:
        return False
    file = (ctypes.c_uint8 * size.value)()
    if not raw.FPDFFont_GetFontData(font, file, size, size):
        return False
    data = bytes(file)
    if data[:4] not in (b"\0\1\0\0", b"OTTO", b"true"):         # the older kinds begin with their name
        return bool(_BOLD.search(data[:1500]))
    try:
        at = {data[k:k + 4]: struct.unpack_from(">I", data, k + 8)[0] for k in range(12, 12 + 16 * struct.unpack_from(">H", data, 4)[0], 16)}
        if b"OS/2" in at:
            return struct.unpack_from(">H", data, at[b"OS/2"] + 4)[0] >= 600
        return b"head" in at and bool(struct.unpack_from(">H", data, at[b"head"] + 44)[0] & 1)
    except struct.error:
        return False


def _placed(found: list[tuple], turn: Turn, degrees: float) -> list[Char]:
    cos, sin = abs(math.cos(math.radians(degrees))), abs(math.sin(math.radians(degrees)))
    square = cos * cos - sin * sin
    ax, bx, ay, by, e, f = turn.a, turn.b, turn.c, turn.d, turn.e, turn.f
    out: list[Char] = []
    for c, x, y, l, b, r, t, size, bold, spaced, _ in found:
        w, h = r - l, abs(t - b)
        if degrees:                              # the box is drawn round the turned letter: back to its own width and height
            w, h = ((w * cos - h * sin) / square, (h * cos - w * sin) / square) if abs(square) > 0.2 else (0.55 * size, 1.15 * size)
            at = ax * (l + r) / 2 + ay * (b + t) / 2 + e - w / 2
        else:
            over = x - l if c.isascii() and c.isalpha() else 0.0        # an italic p hangs over its neighbour, an italic f over both
            if 0.02 * size < over < 0.3 * size:
                l, w = x, w - over * (2 if c == "f" else 1)
            at = l + e
        if size <= 1.01 or h and not 0.4 < 1.15 * size / h < 2.5:        # the size is in the page's scale, or left out
            size = h / 1.15 or (out[-1].size if out else 10.0)
        if w <= 0:
            w, at = 0.4 * size, ax * x + ay * y + e
        out.append(Char(c, at, at + w, bx * x + by * y + f, size, bold, spaced))
    return out


def _rules(page, turn: Turn) -> tuple[list[grid.Rule], list[grid.Rule]]:
    """The straight lines drawn on a page: (across, down). A border is either a very thin filled box
    (Word), a stroked line, or the edge of a stroked box."""
    across: list[grid.Rule] = []
    down: list[grid.Rule] = []
    l, b, r, t = (ctypes.c_float() for _ in range(4))
    m = raw.FS_MATRIX()
    stroke, fill = ctypes.c_int(), ctypes.c_int()

    def add(x0: float, y0: float, x1: float, y1: float) -> None:
        (x0, y0), (x1, y1) = turn(x0, y0), turn(x1, y1)
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        if y1 - y0 <= 2.2 < x1 - x0 - 1:
            across.append(((y0 + y1) / 2, x0, x1))
        elif x1 - x0 <= 2.2 < y1 - y0 - 1:
            down.append(((x0 + x1) / 2, y0, y1))

    def walk(count: int, get, outer: tuple[float, ...], depth: int) -> None:
        a, c_, d, e = outer[0], outer[1], outer[2], outer[3]        # scale and shift; tables are never skewed
        for i in range(count):
            o = get(i)
            kind = raw.FPDFPageObj_GetType(o)
            if kind == raw.FPDF_PAGEOBJ_FORM and depth < 3:
                raw.FPDFPageObj_GetMatrix(o, m)
                walk(raw.FPDFFormObj_CountObjects(o), lambda k, o=o: raw.FPDFFormObj_GetObject(o, k),
                     (a * m.a, c_ * m.d, a * m.e + d, c_ * m.f + e), depth + 1)
            if kind != raw.FPDF_PAGEOBJ_PATH or not raw.FPDFPageObj_GetBounds(o, l, b, r, t):
                continue
            x0, y0, x1, y1 = a * l.value + d, c_ * b.value + e, a * r.value + d, c_ * t.value + e
            if abs(x1 - x0) <= 2.2 or abs(y1 - y0) <= 2.2:
                add(x0, y0, x1, y1)
            elif raw.FPDFPath_GetDrawMode(o, fill, stroke) and 2 <= raw.FPDFPath_CountSegments(o) <= 400:
                raw.FPDFPageObj_GetMatrix(o, m)
                for p, q in _strokes(o, m) if stroke.value else _bars(o, m):
                    add(a * p[0] + d, c_ * p[1] + e, a * q[0] + d, c_ * q[1] + e)
    try:
        walk(raw.FPDFPage_CountObjects(page), lambda k: raw.FPDFPage_GetObject(page, k), (1.0, 1.0, 0.0, 0.0), 0)
    except Exception:           # a malformed drawing must not stop the text being read
        return [], []
    return across, down


Line2 = tuple[tuple[float, float], tuple[float, float]]


def _bars(path, m) -> Iterator[Line2]:
    """The parts of a filled shape, each by two of its corners. Windows prints the borders of several cells as one shape."""
    x, y = ctypes.c_float(), ctypes.c_float()
    part: list[tuple[float, float]] = []
    for i in range((n := raw.FPDFPath_CountSegments(path)) + 1):
        seg = raw.FPDFPath_GetPathSegment(path, i) if i < n else None
        if part and (not seg or raw.FPDFPathSegment_GetType(seg) == raw.FPDF_SEGMENT_MOVETO):
            xs, ys = zip(*part)
            yield (min(xs), min(ys)), (max(xs), max(ys))
            part = []
        if seg:
            raw.FPDFPathSegment_GetPoint(seg, x, y)
            part.append((m.a * x.value + m.c * y.value + m.e, m.b * x.value + m.d * y.value + m.f))


def _strokes(path, m) -> Iterator[Line2]:
    x, y = ctypes.c_float(), ctypes.c_float()
    first = last = None
    for i in range(raw.FPDFPath_CountSegments(path)):
        seg = raw.FPDFPath_GetPathSegment(path, i)
        raw.FPDFPathSegment_GetPoint(seg, x, y)
        at = (m.a * x.value + m.c * y.value + m.e, m.b * x.value + m.d * y.value + m.f)
        kind = raw.FPDFPathSegment_GetType(seg)
        if kind == raw.FPDF_SEGMENT_MOVETO:
            first = at
        elif kind == raw.FPDF_SEGMENT_LINETO and last:
            yield last, at
        if raw.FPDFPathSegment_GetClose(seg) and first:
            yield at, first
        last = at


def _image_count(page, w: float, h: float) -> int:
    n = 0
    try:
        for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=2):
            a, b, c, d = obj.get_bounds() if hasattr(obj, "get_bounds") else obj.get_pos()
            if (c - a) * (d - b) > 0.2 * w * h:
                n += 1
    except Exception as e:              # a malformed image must not stop the text being read
        log.debug("an image on this page could not be measured: %s", e)
    return n


def _rupees(page, turn: Turn, chars: list[Char]) -> list[Char]:
    """In some of SEBI's texts the rupee sign is a little picture before the figure: "( 1,00,000/-)"."""
    out = list(chars)
    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=1):
        a, b, c, d = obj.get_bounds() if hasattr(obj, "get_bounds") else obj.get_pos()
        (x0, y0), (x1, y1) = turn(a, b), turn(c, d)
        if abs(x1 - x0) < 8 and abs(y1 - y0) < 14:
            i = next((i for i, ch in enumerate(out) if ch.c.isdigit() and abs(ch.y - max(y0, y1)) < 0.2 * ch.size
                      and -0.05 * ch.size < ch.x0 - max(x0, x1) < 0.25 * ch.size), None)
            if i is not None:
                out.insert(i, Char("₹", min(x0, x1), out[i].x0, out[i].y, out[i].size, out[i].bold, out[i].spaced))
                out[i + 1] = replace(out[i + 1], spaced=False)
    return out


def _undrawn(chars: list[Char]) -> list[Char]:
    """Without borders typed with dashes. Their line often lies so close to the next one that the two are read as one.
    A row of a table with a dash in every cell is none: there the dashes stand columns apart."""
    drop: set[int] = set()
    for (c, _, _), run in groupby(chars, lambda c: (c.c, round(c.y), c.c in DRAWN)):
        if c in DRAWN and len(run := list(run)) >= 8 and sorted(b.x0 - a.x1 for a, b in zip(run, run[1:]))[len(run) // 2] < 0.6 * run[0].size:
            drop.update(map(id, run))
    return [c for c in chars if id(c) not in drop] if drop else chars


def _ordinals(ink: list[Char]) -> list[Char]:
    """"31st March" and "30th/60th day" are often typed with raised letters, which would stand on a line of their own."""
    for d, a, b in zip(ink, ink[1:], ink[2:]):
        if d.c.isdigit() and (a.c + b.c).lower() in ("st", "nd", "rd", "th") and a.size < 0.85 * d.size \
                and 0.1 * d.size < d.y - a.y < 0.75 * d.size and abs(a.y - b.y) < 0.5 and -1 < a.x0 - d.x1 < 0.4 * d.size:
            a.y = b.y = d.y
    return ink


def _marks(ink: list[Char]) -> list[list[Char]]:
    """The small raised numbers that lead to footnotes."""
    sizes = Counter(round(c.size, 1) for c in ink)
    largest = max((s for s, n in sizes.items() if n >= 3), default=0)
    marks = _group_marks([c for c in ink if c.c.isdigit() and c.size <= _RAISED * largest])
    while marks:
        lines = _on_baselines(_without(ink, marks))
        # small and raised beside its own line, that is: most of a page may be set in the size of the footnotes
        sure = [m for m in marks if lines and m[0].size <= _RAISED * (ln := _beside(m, lines)).size and len(m) <= 4
                and (0.15 < (up := (ln.y - m[0].y) / ln.size) < 0.6 or abs(up) < 0.05 and _bracket_after(m, ink))]
        if len(sure) == len(marks):
            break
        marks = sure
    return marks


def _without(ink: list[Char], marks: list[list[Char]]) -> list[Char]:
    out = {id(c) for m in marks for c in m}
    return [c for c in ink if id(c) not in out] if out else ink


def _beside(mark: list[Char], lines: list[TextLine]) -> TextLine:
    return min(lines, key=lambda ln: abs(ln.y - mark[0].y - ln.size / 3))


def _number(mark: list[Char]) -> int:
    return int("".join(c.c for c in mark))


def _lines(ink: list[Char], marks: Iterable[list[Char]] = ()) -> list[TextLine]:
    lines = _on_baselines(ink)
    for m in marks if lines else ():
        ln = _beside(m, lines)
        ln.led = ln.led or m[0].x0 < ln.x0
        ln.marks.append(_number(m))
    return _stitch(_drawn_together(lines))


_SEPARATOR = 144                # points: Word draws a line of two inches above the footnotes
_RAISED = 0.72                  # a footnote number is at most this large, measured by the line it stands on


def _bracket_after(mark: list[Char], ink: list[Char]) -> bool:
    return any(c.c == "[" and abs(c.y - mark[-1].y) < 1 and -1 < c.x0 - mark[-1].x1 < 2 for c in ink)


def _on_baselines(ink: list[Char]) -> list[TextLine]:
    rows: list[list[Char]] = []
    for c in sorted(ink, key=lambda c: c.y):
        if rows and abs(c.y - rows[-1][0].y) <= max(1.6, 0.18 * c.size):
            rows[-1].append(c)
        else:
            rows.append([c])
    # sorted() is by y only, so a long table row whose cells differ by a hair can split; rejoin
    return _apart([_line(r) for r in rows], rows)


def _group_marks(small: list[Char]) -> list[list[Char]]:
    rows: list[list[Char]] = []
    for c in sorted(small, key=lambda c: c.y):
        if rows and c.y - rows[-1][0].y < 2:
            rows[-1].append(c)
        else:
            rows.append([c])
    out: list[list[Char]] = []
    for row in rows:
        for i, c in enumerate(sorted(row, key=lambda c: c.x0)):
            if i and -1 < c.x0 - out[-1][-1].x1 < 2 and abs(c.size - out[-1][-1].size) < 0.5:
                out[-1].append(c)
            else:
                out.append([c])
    return out


_MARKER = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2}){1,4}\.?|\(?(?:\d{1,3}[A-Z]?|[a-zA-Z]{1,2}|[ivxlIVXL]{1,6})[.)]|[•●▪➢✓\-–*o\uf0b7\uf0d8\uf0a7])$")


_RUN_ON = re.compile(r"[a-z)][0-9A-Z]")


def _apart(lines: list[TextLine], rows: list[list[Char]]) -> list[TextLine]:
    """Part two cells that touch. In a column that is too narrow a long entry runs up to the next one and is read as one
    word, "Director07629843". It is cut where the same column begins on at least two lines nearby (three when a space
    stands there, which may be an ordinary one), or where a number begins that is as long as those of two other lines."""
    starts = [[(x0, t[0].isdigit(), len(t) if t.isdigit() else 0) for x0, _, t in ln.cells[1:]] for ln in lines]
    out = []
    for i, ln in enumerate(lines):
        if not any(_RUN_ON.search(t) for _, _, t in ln.cells):
            out.append(ln)
            continue
        row = sorted(rows[i], key=lambda c: (c.x0, c.x1))
        near = [s for j in range(max(0, i - 15), min(len(lines), i + 16)) if j != i for s in starts[j]]
        cuts = set()
        for k, (a, b) in enumerate(zip(row, row[1:]), 1):
            if (a.c.islower() or a.c == ")") and (b.c.isdigit() or b.c.isupper()):
                long = next((n for n, c in enumerate(row[k:]) if not c.c.isdigit() or n and c.x0 - row[k + n - 1].x1 > 0.6 * c.size), len(row) - k)
                same = sum(abs(x - b.x0) < 0.4 and digit == b.c.isdigit() for x, digit, _ in near)
                touching = not b.spaced and b.x0 - a.x1 <= 0.2 * b.size
                if same >= 2 and touching or same >= 3 and not b.c.isdigit() or long >= 5 and sum(n == long for *_, n in near) >= 2:
                    cuts.add(id(b))
        out.append(_line(row, cuts) if cuts else ln)
    return out


def _line(row: list[Char], cuts: set[int] = frozenset()) -> TextLine:
    row = sorted(row, key=lambda c: (c.x0, c.x1))
    size = sorted(c.size for c in row)[len(row) // 2]
    cells: list[tuple[float, float, str]] = []
    cur, x0, prev = [], row[0].x0, None
    for i, c in enumerate(row):
        if prev is not None:
            gap = c.x0 - prev.x1
            if gap > max(1.15 * size, 7.0) or id(c) in cuts:            # a column gutter
                cells.append((x0, prev.x1, "".join(cur)))
                cur, x0 = [], c.x0
            elif (c.spaced and gap > 0.02 * size or gap > 0.2 * size or gap > 0.105 * size and _parted(row, i, size)) and not _combining(c.c):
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


def _parted(row: list[Char], i: int, size: float) -> bool:
    """Whether a narrow gap before a letter parts two words. In a line that was pressed together the spaces are narrow, and
    some PDFs leave them out of their text. But where letters are set apart, "t h e", there is such a gap beside every one."""
    def gap(k: int) -> float:
        return row[k].x0 - row[k - 1].x1 if 0 < k < len(row) and not row[k].spaced else 0.0
    if not (row[i - 1].c.isalpha() and row[i].c.isalpha()) or any(gap(k) > 0.06 * size and c.c not in "aAI" for k, c in ((i - 1, row[i - 1]), (i + 1, row[i]))):
        return False
    gaps = sorted(gap(k) for k in range(1, len(row)) if not row[k].spaced and row[k - 1].c.isalpha() and row[k].c.isalpha())
    return gaps[len(gaps) // 2] < 0.035 * size


def _combining(ch: str) -> bool:
    import unicodedata
    return unicodedata.category(ch) in ("Mn", "Mc", "Me")


_NUMERIC = set("0123456789.,()-%–—₹[]●*+/ ")


def _drawn_together(lines: list[TextLine]) -> list[TextLine]:
    """Undo what justified text does to a line with few words: they are set so far apart that each looks like a cell of a
    table, "Company | also | enhances | its | market". But they stand the same distance apart, and the line begins and ends
    where the one before or after it does."""
    for at in (range(len(lines)), reversed(range(len(lines)))):         # two such lines can follow each other
        for i in at:
            l = lines[i]
            gaps = [b[0] - a[1] for a, b in zip(l.cells, l.cells[1:])]
            if len(gaps) < 2 or max(gaps) - min(gaps) > 1.5:
                continue
            indent = 45 if len(gaps) > 2 else 3                         # the first line of a paragraph may stand further in
            if any(len(m.cells) == 1 and m.x1 - m.x0 > 150 and abs(m.x1 - l.x1) < 3 and abs(m.x0 - l.x0) < indent and 0 < abs(m.y - l.y) < 4 * l.size
                   for m in lines[max(0, i - 1):i + 2]):
                l.cells = [(l.x0, l.x1, " ".join(t for *_, t in l.cells))]
    return lines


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
    normal = min(gaps[len(gaps) // 2], 2 * max(l.size for l in lines)) if gaps else 12     # few lines are left between ruled tables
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
