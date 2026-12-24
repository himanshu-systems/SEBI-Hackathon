"""Optical character recognition for scanned pages and photographed certificates.

Two engines are supported and neither is required:

* the ``tesseract`` program, which is what the Docker image installs, and
* the ``tesserocr`` Python package, handy where system packages cannot be installed.

With neither, scanned pages are still *reported* — the reader marks them unread and the
document shows, for example, "3 of 40 pages are scans and were not read". The one outcome
this module exists to prevent is a scanned page being treated as an empty one.
"""
from __future__ import annotations

import functools
import io
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field

import numpy as np

from . import grid
from .pdftext import Char, TextLine

log = logging.getLogger(__name__)

# UI language code -> Tesseract model name
MODEL = {"en": "eng", "hi": "hin", "mr": "mar", "gu": "guj", "bn": "ben", "ta": "tam", "te": "tel",
         "kn": "kan", "ml": "mal", "pa": "pan", "or": "ori", "ur": "urd"}
_INDIC = set(MODEL.values()) - {"eng"}
_TIMEOUT_S = 90


Word = tuple[float, float, float, float, str, tuple]        # left, right, middle, height, text, printed line


@dataclass
class OcrText:
    lines: list[tuple[float, list[tuple[float, float, str]]]]       # (y, cells), a cell being (left, right, text)
    confidence: float       # 0..100, word-weighted
    doubtful: float = 0.0   # share of the letters in words the engine was unsure of
    words: list[Word] = field(default_factory=list)
    sure: list[float] = field(default_factory=list)     # how sure the engine is of each of ``words``, 0..100
    weak: list[tuple[float, int]] = field(default_factory=list)     # (height on the page, letters) of the words it was unsure of
    unsure: dict[str, list[str]] = field(default_factory=dict)      # a figure as printed here -> how else it was read
    coarse: bool = False    # so many are unsure that none is to be relied on
    grids: list[grid.Grid] = field(default_factory=list)            # tables with drawn borders; their text is not in ``lines``

    @property
    def fits(self) -> float:
        """How well the language fits, 0..100, told by the words alone: figures are read right with any."""
        words = [(len(w[4]), s) for w, s in zip(self.words, self.sure) if s >= 0 and not _is_figure(w[4])]
        return sum(n * s for n, s in words) / sum(n for n, _ in words) if words else self.confidence

    @property
    def items(self) -> list["tuple | grid.Grid"]:
        """Lines and tables from top to bottom."""
        return sorted([*self.lines, *self.grids], key=lambda i: i.top if isinstance(i, grid.Grid) else i[0])

    @property
    def text(self) -> str:
        rows: list[list[str]] = []
        for i in self.items:
            rows += [[c.text for c in r] for r in i.lines()] if isinstance(i, grid.Grid) else [[t for _, _, t in i[1]]]
        return "\n".join(" | ".join(filter(None, r)) for r in rows if any(r))


@functools.lru_cache(maxsize=1)
def engine() -> dict | None:
    """The engine in use and the languages it can read, or None."""
    exe = shutil.which("tesseract")
    if exe:
        try:
            out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=20, check=False)
            langs = [l.strip() for l in (out.stdout + out.stderr).splitlines()[1:] if l.strip()]
            return {"kind": "program", "name": "tesseract", "path": exe,
                    "languages": [l for l in langs if l not in ("osd", "snum")]}
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        import tesserocr
        path, langs = tesserocr.get_languages(os.environ.get("TESSDATA_PREFIX", ""))
        if langs:
            return {"kind": "module", "name": "tesserocr", "path": path,
                    "languages": [l for l in langs if l != "osd"]}
    except Exception as e:
        log.info("no OCR engine on this machine (%s): scans are listed as unread", type(e).__name__)
    return None


def available() -> bool:
    return engine() is not None


def choose_languages(hints: list[str] | None = None) -> str:
    """Tesseract language string. Hints first, then English, then whatever else is installed.

    Three models at most: accuracy and speed both fall as more are combined.
    """
    eng = engine()
    if not eng:
        return "eng"
    have = eng["languages"]
    configured = [x for x in os.environ.get("OCR_LANGUAGES", "").replace("+", ",").split(",") if x.strip()]
    order = [MODEL.get(h, h) for h in (hints or [])] + ["eng"] + [c.strip() for c in configured] + ["hin", "guj"]
    picked: list[str] = []
    for l in order:
        if l in have and l not in picked:
            picked.append(l)
    return "+".join(picked[:3]) or have[0]


def languages() -> list[str]:
    """The languages this server can read from a scan, by their two-letter codes."""
    have = (engine() or {}).get("languages", [])
    return [code for code, model in MODEL.items() if model in have]


def read_scan(image, hints: list[str] | None = None) -> tuple[OcrText, list[str]]:
    """Read a scan when nobody has said what language it is in, nor which way up it lies.

    Most are in English, and English read together with Hindi turns "Rs. in" into Devanagari, so English goes
    first and alone, and is kept when hardly a word is in doubt. With the wrong model a Tamil deed comes out as
    confident-looking nonsense: so where the reading is in doubt, the other installed languages try a few lines,
    both ways up, and the one that fits reads the page. Returns the languages that worked: the next page is
    probably the same."""
    image, pictures = _white_paper(_enlarged(image))
    image = _level(image)
    bare, rules = without_rules(image)
    got, hints, turned = _best_language(bare, hints, _photographs(image) if pictures else [])
    if turned:
        bare, rules = without_rules(image.transpose(3))
    return _tabled(bare, _read_again(bare, got, pictures and _latin(got)), rules, choose_languages(hints)), hints


def _tabled(image, got: OcrText, rules: tuple[list, list], languages: str) -> OcrText:
    """Everything in points, as on an A4 page, and the words of a table with drawn borders cell by cell: the
    heading "For the period ended / March 31, 2025" stands beside others that begin half a line higher."""
    points = 72 * 11.7 / max(image.size)
    across, down = ([(at * points, a * points, b * points) for at, a, b in r] for r in rules)
    words = [(x0 * points, x1 * points, y * points, h * points, t, line) for x0, x1, y, h, t, line in got.words]
    chars = [Char(t, x0, x1, y + 0.3 * h, h, False) for x0, x1, y, h, t, _ in words]
    got.grids, used = grid.find(chars, across, down, _joined)
    got.words = words
    got.lines = _lines([w for w, c in zip(words, chars) if id(c) not in used])
    for g in got.grids:
        _headings(image, g, points, languages, got.unsure)
    return got


def _headings(image, g: grid.Grid, points: float, languages: str, unsure: dict[str, list[str]]) -> None:
    """Headings stand side by side with their lines at different heights, and the engine, reading across, makes
    one line of two. So each is read again by itself: without its date a column of figures says nothing."""
    first = next((r for r, cells in enumerate(g.lines()) if sum(_is_figure(c.text) for c in cells) >= 2), 0)
    cells = [c for c in g.cells if c.row < min(first, 4) and c.text][:24]
    boxes = [(x0 / points + 3, y0 / points + 3, x1 / points - 2, y1 / points - 2) for x0, y0, x1, y1 in map(g.box, cells)]
    for c, alone in zip(cells, _each(image, boxes, languages)):
        if alone.words and alone.confidence >= 60:
            before, c.text = c.text.split(), " ".join(t for _, line in alone.lines for _, _, t in line)
            digits = re.sub(r"\D", "", c.text)
            for t in [t for t in unsure if t in before and re.sub(r"\D", "", t) in digits]:
                del unsure[t]                                   # a third reading agrees


def _each(image, boxes: list[tuple], languages: str, height: list[float] | None = None) -> list[OcrText]:
    """Several small parts of the page, each read by itself: the engine gets them one under another on one sheet,
    since starting it for each takes longer than reading. ``height`` is that of the print in each part, which is
    then a figure, enlarged to where the engine reads best."""
    from PIL import Image
    parts = []
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        part = image.crop((max(0, int(x0)), max(0, int(y0)), min(image.width, int(x1)), min(image.height, int(y1)))).convert("L")
        if min(part.size) < 8:
            part = Image.new("L", (24, 24), 255)
        if height:
            by = min(4.0, max(1.0, 44 / max(height[i], 1)))
            part = part.resize((max(1, int(part.width * by)), max(1, int(part.height * by))), 1)
        parts.append(part)
    if not parts:
        return []
    gap, tops = 48, []
    sheet = Image.new("L", (max(p.width for p in parts) + 2 * gap, sum(p.height + gap for p in parts) + gap), 255)
    y = gap
    for part in parts:
        sheet.paste(part, (gap, y))
        tops.append(y - gap // 2)
        y += part.height + gap
    return _parts(_engine(sheet, languages, FIGURE if height else BLOCK), [*tops, y])


def _joined(row: list[Char]) -> TextLine:
    row = sorted(row, key=lambda c: c.x0)
    x0, x1 = row[0].x0, max(c.x1 for c in row)
    return TextLine(row[0].y, x0, x1, sorted(c.size for c in row)[len(row) // 2], False, [(x0, x1, " ".join(c.c for c in row))])


def _white_paper(image) -> tuple[object, bool]:
    """Black print on white, whatever it is printed on, and whether there are photographs on the page. The engine
    leaves out the grey heading row of a table, and with it the years its figures belong to; a photo of a page has
    the shadow of the phone; a title may be white on blue. A photograph stays as it is: made white, its outlines
    are taken for letters."""
    from PIL import Image, ImageFilter
    grey = image.convert("L")
    k = 300 / max(grey.size)                                # 25 dots an inch, where a letter is a dot or two
    if k >= 0.5:
        return image, False

    def reduced(k: float, window: int):
        return grey.resize((max(9, int(grey.width * k)), max(9, int(grey.height * k))), 4).filter(ImageFilter.MedianFilter(window))
    near, ink = reduced(k, 9), np.asarray(grey)
    around = np.asarray(_spread(_spread(near, 8), 8, False))
    paper = np.where(np.asarray(near) < 110, around, near)  # that dark it is the inside of a large letter, or a band, see below
    paper = np.asarray(Image.fromarray(paper).resize(grey.size, 2))
    bands = _dark_bands(reduced(2 * k, 3), grey.size)
    out = np.empty_like(ink)
    white_on_dark = np.zeros(ink.shape, dtype=bool)
    for y in range(0, len(ink), 256):                       # a page in one go takes 200 MB
        p, i = paper[y:y + 256].astype(np.float32), ink[y:y + 256].astype(np.float32)
        clean = i * 255 / np.maximum(p, 1)
        if bands:
            inside, ground, beside = (m[y:y + 256].astype(np.float32) for m in bands)
            print_ = 255 - (i - ground) * 255 / (255 - ground)
            clean = np.where(inside > 195, print_, np.where(inside > 60, 255, np.where(beside > 0, i * 255 / np.maximum(beside, 1), clean)))
            white_on_dark[y:y + 256] = (inside > 195) & (print_ < 100)
        out[y:y + 256] = clean.clip(0, 255)
    if bands:                                               # the white lines between the cells of a dark heading
        dpi = max(ink.shape) / 11.7
        for m, inside, page in ((white_on_dark, bands[0], out), (white_on_dark.T, bands[0].T, out.T)):
            for y, x0, x1 in _runs(m, max(12, int(0.2 * dpi)), max(9, int(0.15 * dpi))):
                # such a line reaches the edge of the heading, which the strokes of a large white letter do not
                if x0 == 0 or x1 == m.shape[1] or inside[y, x0 - 1] <= 195 or inside[y, x1] <= 195:
                    page[max(0, y - 2):y + 3, x0:x1] = 255
    pictures = _photographs(grey)
    for x0, y0, x1, y1 in pictures:
        out[y0:y1, x0:x1] = ink[y0:y1, x0:x1]
    return Image.fromarray(out), bool(pictures)


def _spread(m, steps: int, brightest: bool = True):
    """The brightest, or the darkest, shade within so many dots."""
    from PIL import ImageFilter
    for _ in range(steps):
        m = m.filter((ImageFilter.MaxFilter if brightest else ImageFilter.MinFilter)(3))
    return m


def _dark_bands(small, size) -> tuple | None:
    """Grounds as dark as print, whose edges have to be known to the dot or they come out as black lines: a map of
    them (255 inside, 0 outside), the shade of each, and around them the shade of the paper beside. ``small`` has
    50 dots an inch."""
    from PIL import Image, ImageFilter
    spread, n = _spread, np.asarray(small)
    even = np.asarray(spread(small, 2)).astype(np.int16) - np.asarray(spread(small, 2, False)) <= 12
    band = even & (n < 110)
    if not band.any():
        return None
    where = Image.fromarray((_touched(n < 110, band) * 255).astype(np.uint8))
    where = np.asarray(spread(spread(where, 5), 5, False)) > 0
    outside = _long(even & (n > 160), 25)                   # paper, also where a dark frame runs round it
    outside[[0, -1]] = outside[:, [0, -1]] = True
    where = Image.fromarray((~_touched(~where, outside) * 255).astype(np.uint8))     # what is left in a band is print
    where = np.asarray(spread(spread(where, 4, False), 4)) > 0
    where = _touched(where, _straight(where, n < 110) | _straight(where.T, n.T < 110).T)
    if not where.any():
        return None
    where = Image.fromarray((where * 255).astype(np.uint8))
    ground = spread(Image.fromarray(np.where(band, n, 254).astype(np.uint8)), 8, False)
    outside = np.asarray(spread(where, 6)) > np.asarray(where)
    beside = np.where(outside, np.asarray(spread(Image.fromarray(np.where(even, n, 0).astype(np.uint8)), 5)), 0)
    return tuple(np.asarray(m.resize(size, 2)) for m in (where.filter(ImageFilter.BoxBlur(1)), ground)) + (np.asarray(Image.fromarray(beside.astype(np.uint8)).resize(size, 0)),)


def _straight(where, dark):
    """The parts that are dark along a straight edge above and below, for a length of several times their height.
    A large black title is dark too, with its strokes grown together, but its edges are those of its letters."""
    from PIL import Image
    edge, runs = _long(dark, 25) & where, _runs_of(where.T).T

    def reaches(at):
        hit = np.zeros(runs.max() + 1, dtype=bool)
        hit[runs[at]] = True
        hit[0] = False
        return hit[runs]
    above, below = edge.copy(), edge.copy()
    above[3:] &= ~where[:-3]
    below[:-3] &= ~where[3:]
    both = reaches(above) & reaches(below)
    both = np.asarray(_spread(_spread(Image.fromarray((both * 255).astype(np.uint8)), 3), 3, False)) > 0       # over the lines between cells
    both &= where
    tall, along = np.bincount(runs.ravel())[runs], _runs_of(both)
    length = np.bincount(along.ravel())
    tall = np.bincount(along.ravel(), weights=tall.ravel()) / np.maximum(length, 1)
    good = (length >= 50) & (length >= 4 * tall) | (length >= 60) & (tall >= 60)      # no letter is that large
    good[0] = False
    return good[along]


def _runs_of(m):
    """The number of the run that each point of a map lies in, row by row. 0 is outside."""
    flat = np.pad(m, ((0, 0), (0, 1))).ravel()
    return (np.cumsum(np.diff(flat.astype(np.int8), prepend=0) == 1) * flat).reshape(len(m), -1)[:, :-1]


def _long(m, least: int):
    """The points of a map that have at least so many in a row."""
    runs = _runs_of(m)
    enough = np.bincount(runs.ravel()) >= least
    enough[0] = False
    return enough[runs]


def _touched(m, seeds):
    """The connected parts of a map that have a seed in them."""
    across, down = _runs_of(m), _runs_of(m.T).T
    seeds, before = seeds & m, -1
    while seeds.sum() != before:
        before = seeds.sum()
        for runs in (across, down):
            hit = np.zeros(runs.max() + 1, dtype=bool)
            hit[runs[seeds]] = True
            hit[0] = False
            seeds = hit[runs]
    return seeds


def _photographs(grey) -> list[tuple[int, int, int, int]]:
    """Where there are photographs, as (left, top, right, bottom). Behind print the ground has one shade, or a
    shadow that grows slowly, along the whole line or column; in a photograph it changes from place to place."""
    cell, k = 12, 100 * 11.7 / max(grey.size)               # an eighth of an inch
    g = np.asarray(grey.resize((max(1, int(grey.width * k)), max(1, int(grey.height * k))), 4))
    rows, columns = g.shape[0] // cell, g.shape[1] // cell
    if min(rows, columns) < 6:
        return []
    dots = g[:rows * cell, :columns * cell].reshape(rows, cell, columns, cell).transpose(0, 2, 1, 3).reshape(rows, columns, -1)
    ground = np.partition(dots, int(cell * cell * 0.85), axis=2)[:, :, int(cell * cell * 0.85)].astype(np.int16)

    def even(m):
        """How long the even stretch is that each cell lies in, along its row."""
        out = np.empty(m.shape, dtype=np.int16)
        for y, line in enumerate(m):
            ends = np.concatenate(([0], np.flatnonzero(np.abs(np.diff(line)) > 6) + 1, [len(line)]))
            out[y] = np.repeat(np.diff(ends), np.diff(ends))
        return out
    uneven = np.maximum(even(ground), even(ground.T).T) < 6
    found, left = [], {(int(y), int(x)) for y, x in zip(*np.nonzero(uneven))}
    while left:
        near = [left.pop()]
        for y, x in near:                                   # grows while it is walked
            for c in [(y + j, x + i) for j in range(-3, 4) for i in range(-3, 4)]:
                if c in left:
                    left.discard(c)
                    near.append(c)
        ys, xs = [c[0] for c in near], [c[1] for c in near]
        y0, x0, y1, x1 = min(ys), min(xs), max(ys) + 1, max(xs) + 1
        if min(y1 - y0, x1 - x0) >= 6 and len(near) >= 0.2 * (y1 - y0) * (x1 - x0):
            found.append(tuple(int(v * cell / k) for v in (max(0, x0 - 1), max(0, y0 - 1), x1 + 1, y1 + 1)))
    return found


def _level(image):
    """The scan with its lines of print level, though perhaps upside down.

    A sheet goes into the scanner crooked or sideways, and a wide table is often printed sideways. The engine
    then joins one row with the next, or takes the columns for rows and is sure of it."""
    k = 1000 / max(image.size)
    small = image.convert("L").resize((max(1, int(image.width * k)), max(1, int(image.height * k))), 4)
    ys, xs = np.nonzero(_dark(small, 30))
    if len(ys) < 300:
        return image
    if len(ys) > 40_000:
        some = np.random.default_rng(1).choice(len(ys), 40_000, replace=False)
        ys, xs = ys[some], xs[some]

    def sharp(degrees: float) -> float:
        """Level lines of print leave the space between them empty. A sheet is tilted the same way whichever way the print runs."""
        t = np.tan(np.radians(degrees))
        return max(_edged(ys - xs * t), _edged(xs + ys * t))
    tilt = 0.0
    for step, far in ((0.5, 16), (0.1, 4), (0.02, 4)):      # a border must not climb by more than its own thickness
        tilt = float(max(tilt + step * np.arange(-far, far + 1), key=sharp))
    if 0.03 < abs(tilt) < 7.9:
        image, small = (i.convert("L").rotate(tilt, resample=3, expand=True, fillcolor=255) for i in (image, small))
    dark = _dark(without_rules(small)[0], 30)
    ys, xs = np.nonzero(dark)
    if len(ys) < 300:
        return image
    # letters stand close together along a line, and lines of print stand apart: near 0 on a page of pictures, 2 to 5 on others
    upright = np.log(max(_close(dark), 0.01) / max(_close(dark.T), 0.01)) / 0.26 + np.log(_edged(ys) / _edged(xs)) / 1.1
    return image if upright > -0.8 else image.transpose(2)


def _dark(image, by: int):
    grey = np.asarray(image.convert("L"), dtype=np.int16)
    return grey < min(200, int(grey.mean()) - by)


def _edged(at) -> float:
    """How sharply the amount of ink changes from one line of dots to the next."""
    across = np.bincount((at - at.min()).astype(np.int64)).astype(float)
    return float((np.diff(across) ** 2).sum())


def _close(dark) -> float:
    """How often ink is followed by more ink after a small gap. Along a line of print it is the next letter."""
    edge = np.diff(np.pad(dark.astype(np.int8), ((0, 0), (1, 1))), axis=1)
    (row, begin), (_, end) = np.nonzero(edge == 1), np.nonzero(edge == -1)
    gaps = (begin[1:] - end[:-1])[row[1:] == row[:-1]]
    return float((gaps <= 4).mean()) if len(gaps) else 0.0


def _enlarged(image):
    """A fax or a small photo, made large enough for its commas and points to be seen."""
    dpi = max(image.size) / 11.7                            # as if it were an A4 page
    if not 40 < dpi < 170:
        return image
    by = min(3.0, 220 / dpi)
    return image.resize((int(image.width * by), int(image.height * by)), 1)


def without_rules(image) -> tuple[object, tuple[list, list]]:
    """The page without the printed lines of its tables, which make the engine drop or garble the cells
    between them, and where those lines were: across (y, from, to) and down (x, from, to). Across, a line is a
    dark run of half an inch. Down, the I of a large heading is as long as a small cell, so a run counts only
    where it meets a line across, or beyond an inch. Lines are thin: a dark photograph is left alone."""
    grey, dark = np.asarray(image.convert("L")), _dark(image, 40)
    dpi = max(image.size) / 11.7                            # as if it were an A4 page

    def headline(y: int, x0: int, x1: int) -> bool:
        """Hindi, Bengali and Punjabi letters hang from a line of their own."""
        return x1 - x0 < 2 * dpi and dark[min(dark.shape[0] - 1, y + int(0.06 * dpi)), x0:x1].mean() > 0.2
    across = np.zeros_like(dark)
    thick = max(6, int(0.08 * dpi))
    rows = [r for r in _runs(dark, max(24, int(0.5 * dpi)), thick) if not headline(*r)]
    for y, x0, x1 in rows:
        across[max(0, y - 1):y + 2, x0:x1] = True           # with the grey edge of the line
    lines = across.copy()
    columns = []
    for x, y0, y1 in _runs(dark.T, max(24, int(0.33 * dpi)), thick):
        if y1 - y0 >= 1.2 * dpi or across[max(0, y0 - 1):y1 + 1, max(0, x - 1):x + 2].any():
            lines[y0:y1, max(0, x - 1):x + 2] = True
            columns.append((x, y0, y1))
    if not 0.0004 <= lines.mean() <= 0.2:                   # none, or a dark photograph
        return image, ([], [])
    from PIL import Image
    clean = grey.copy()
    clean[lines] = 255
    return Image.fromarray(clean), (rows, columns)


def _runs(dark, long: int, thick: int) -> list[tuple[int, int, int]]:
    """Dark stretches of at least this length and not part of an area this thick: the row each is on, and where
    it starts and ends."""
    if dark.shape[1] <= long:
        return []
    half = long // 2                                        # a long run covers one of these columns: look nowhere else
    rows = np.unique(np.nonzero(dark[:, half::half] & dark[:, half - half // 2::half][:, :dark[:, half::half].shape[1]])[0])
    out = []
    for y in rows.tolist():
        edge = np.flatnonzero(np.diff(np.concatenate(([0], dark[y].view(np.int8), [0]))))
        for x0, x1 in zip(edge[::2].tolist(), edge[1::2].tolist()):
            if x1 - x0 >= long and not any(0 <= at < len(dark) and dark[at, x0:x1].mean() > 0.6 for at in (y - thick, y + thick)):
                out.append((y, x0, x1))
    return out


def _best_language(image, hints: list[str] | None, pictures: list) -> tuple[OcrText, list[str], bool]:
    """The best reading, the languages that gave it, and whether the page had to be turned upside down for it."""
    hints = hints or ["en"]
    langs = "eng" if hints == ["en"] else choose_languages(hints)
    got = read_image(image, langs, pictures)
    if langs != "eng" and _latin(got) and (english := read_image(image, "eng", pictures)).confidence >= got.confidence - 1:
        got, hints, langs = english, ["en"], "eng"
    if got.confidence >= (88 if langs == "eng" else 75) and got.doubtful < (0.05 if langs == "eng" else 0.25):
        return got, hints, False
    strip = _doubted(image, got)
    if strip is None:
        return got, hints, False
    usual = choose_languages([])
    others = [m for m in (engine() or {}).get("languages", []) if m in _INDIC and m not in usual.split("+")]
    now = best = read_image(strip, langs).fits
    found = None
    for turned, tried in [(True, langs), (True, "eng"), *((t, m) for t in (False, True) for m in (usual, *others))]:
        if (turned, tried) != (False, langs) and (score := read_image(strip.transpose(3) if turned else strip, tried).fits) > max(best, now + 15):
            best, found = score, (turned, tried)
            if best >= 80:                                  # with the wrong one it is 55 at most
                break
    if found:
        turned, tried = found
        code = hints if tried == langs else ["en"] if tried == "eng" else ["en", "hi"] if tried == usual else [next(c for c, m in MODEL.items() if m == tried)]
        w, h = image.size
        again = read_image(image.transpose(3) if turned else image, "eng" if tried == "eng" else choose_languages(code),
                           [(w - x1, h - y1, w - x0, h - y0) for x0, y0, x1, y1 in pictures] if turned else pictures)
        if again.confidence > got.confidence:
            return again, code, turned
    return got, hints, False


def _latin(got: OcrText) -> bool:
    """Hardly a letter of another script: then English alone reads it better."""
    letters = [c for w in got.words for c in w[4] if c.isalpha()]
    return sum(c > "\u024f" for c in letters) < 0.1 * len(letters)


def _doubted(image, got: OcrText):
    """The few lines the engine was least sure of, or, where it found no words, those with the most print."""
    tall = max(0.07 * image.height, 5 * float(np.median([w[3] for w in got.words])) if got.words else 0, 90)
    if tall >= 0.8 * image.height:
        return image
    if got.weak:
        top = max((y for y, _ in got.weak), key=lambda t: sum(n for y, n in got.weak if t <= y <= t + tall)) - 0.15 * tall
    else:
        dark = _dark(image, 30).mean(axis=1)
        if dark.max() < 0.005:
            return None                                     # an empty page
        top = int(np.argmax(np.convolve(dark, np.ones(int(tall)), "valid")))
    top = min(max(0, int(top)), int(image.height - tall))
    return image.crop((0, top, image.width, top + int(tall)))


def read_image(image, languages: str = "eng", pictures: list | tuple = ()) -> OcrText:
    return _parse(_engine(image, languages), pictures)


PAGE, BLOCK, FIGURE = 3, 6, 7               # what the engine is told it is looking at; figures are a block of nothing but digits


def _engine(image, languages: str, as_: int = PAGE) -> list[str]:
    """The words found, each a line of a table: page, block, paragraph, line, word, left, top, width, height, confidence, text."""
    eng = engine()
    if eng is None:
        raise RuntimeError("No OCR engine is installed")
    return (_program if eng["kind"] == "program" else _module)(eng["path"], image, languages, as_)


def _program(exe: str, image, languages: str, as_: int) -> list[str]:
    buf = io.BytesIO()
    image.save(buf, "PNG")
    # not the word "tsv", which names a file that a folder of models may lack: the answer would then be plain text
    how = ["--psm", str(min(as_, BLOCK)), "-c", "tessedit_create_tsv=1", *(["-c", f"tessedit_char_whitelist={_DIGITS}"] if as_ == FIGURE else [])]
    out = subprocess.run([exe, "stdin", "stdout", "-l", languages, *how],
                         input=buf.getvalue(), capture_output=True, timeout=_TIMEOUT_S,
                         env={**os.environ, "OMP_THREAD_LIMIT": "1"}, check=False)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode("utf-8", "replace")[:200])
    rows = out.stdout.decode("utf-8", "replace").split("\n")
    if not rows[0].startswith("level\t"):                   # else the page would pass for a blank one
        raise RuntimeError("Tesseract did not answer in columns")
    return rows[1:]


def _module(path: str, image, languages: str, as_: int) -> list[str]:
    import tesserocr
    with tesserocr.PyTessBaseAPI(path=path, lang=languages, psm=min(as_, BLOCK)) as api:
        if as_ == FIGURE:
            api.SetVariable("tessedit_char_whitelist", _DIGITS)
        api.SetImage(image)
        api.Recognize()
        return api.GetTSVText(0).split("\n")


# ------------------------------------------------------------------ figures

_DIGITS = "0123456789.,()-"
_CLOSE_UPS = 60             # figures of one page looked at a third time


def _is_figure(t: str) -> bool:
    n = sum(c.isdigit() for c in t)
    return n >= 2 and n >= 0.5 * len(t)


def _same(t: str) -> str:
    """The figure for comparing: its digits with their points and commas, and whether it is negative."""
    m = re.search(r"\d(?:[\d.,]*\d)?", t)
    return ("-" if re.match(r"\W*[(\-–]", t) else "") + m.group(0) if m else ""


def _read_again(image, got: OcrText, captions: bool = False) -> OcrText:
    """A misread digit looks like any other digit, and 3,430.59 without its point is a hundred times too
    much. So every figure is read again at another size. Where the two differ a close-up of it decides,
    and a figure with three different readings is listed as unsure.

    ``captions``: on a page with photographs the engine loses whole lines, not the same ones at every size, so
    a line of words it is sure of is added when only the second reading has it."""
    figures = [i for i, w in enumerate(got.words) if _is_figure(w[4])]
    if not figures and not captions:
        return got
    second = read_image(image.resize((int(image.width * 0.8), int(image.height * 0.8)), 1))
    again = [(a / 0.8, b / 0.8, y / 0.8, h / 0.8, t, k) for a, b, y, h, t, k in second.words]
    if captions:
        for (x0, x1, y, h, text, line), sure in zip(again, second.sure):
            if sure >= 90 and re.fullmatch(r"[^\W\d_][\w'’&./-]{2,}", text) and not any(
                    min(x1, w[1]) > max(x0, w[0]) and abs(w[2] - y) < max(h, w[3]) for w in got.words):
                got.words.append((x0, x1, y, h, text, (0, *line)))      # a line of its own
                got.sure.append(sure)
        got.lines = _lines(got.words)
    open_ = []
    for i in figures:
        x0, x1, y, h, text, _ = got.words[i]
        other = " ".join(w[4] for w in again if min(x1, w[1]) - max(x0, w[0]) > 0.4 * min(x1 - x0, w[1] - w[0]) and abs(w[2] - y) < 0.6 * h)
        if _same(other) != _same(text):
            open_.append((i, other))
    look = [got.words[i] for i, _ in open_[:_CLOSE_UPS]]
    close = _each(image, [(x0 - 0.5 * h, y - h, x1 + 0.5 * h, y + h) for x0, x1, y, h, _, _ in look], "eng", [w[3] for w in look])
    for n, (i, other) in enumerate(open_):
        x0, x1, y, h, text, line = got.words[i]
        closer = " ".join(w[4] for w in close[n].words) if n < len(close) else ""
        readings = [_same(text), _same(other), _same(closer)]
        agreed = next((r for r in readings if r and readings.count(r) >= 2), None)
        if agreed is None:
            got.unsure[text] = [r for r in dict.fromkeys(readings[1:]) if r and r != readings[0]]
        elif agreed != readings[0]:
            got.words[i] = (x0, x1, y, h, other if agreed == readings[1] else closer, line)
    if open_:
        got.lines = _lines(got.words)
    if len(got.unsure) >= 5 and len(got.unsure) >= 0.1 * len(figures):     # then the ones that agree are no safer
        got.coarse = True
        got.unsure = {got.words[i][4]: got.unsure.get(got.words[i][4], []) for i in figures}
    return got


# ------------------------------------------------------------------ words back into lines

# 9.717.82, 64.96.430 and 9,717,82: a comma taken for a point, or the other way round. No number has two points,
# and in none do two digits follow the last comma
_POINTS = re.compile(r"(?<!\d)(?<!\d[.,])(\d{1,3}(?:[.,]\d{2,3})*[.,]\d{3})([.,]\d{1,2})?(?![\d]|[.,]\d)")


def _with_commas(m: re.Match) -> str:
    whole, rest = m.group(1), m.group(2) or ""
    if not rest and len(re.findall("[.,]", whole)) < 2:     # 9.717 may well be what is printed
        return m.group(0)
    return whole.replace(".", ",") + rest.replace(",", ".")


def _parse(tsv: list[str], pictures: list | tuple = ()) -> OcrText:
    """The words with their places. In a photograph, folds and hair are read as letters, so there only a word
    the engine is sure of counts."""
    words: list[Word] = []
    sureness: list[float] = []
    weak: list[tuple[float, int]] = []
    conf = weight = 0.0
    for row in tsv:
        f = row.rstrip("\r").split("\t")
        if len(f) < 12 or f[0] != "5" or not f[11].strip():
            continue
        x, y, w, h = map(float, f[6:10])
        word, sure = f[11].strip(), float(f[10])
        if (sure < 70 or len(re.findall(r"\w", word)) < 2) and any(x0 < x + w / 2 < x1 and y0 < y + h / 2 < y1 for x0, y0, x1, y1 in pictures):
            continue
        if re.fullmatch(r"[|lI!]{1,3}", word):              # the printed lines are gone, so this is a numeral: I, II, III
            word = "I" * len(word)
        word = _POINTS.sub(_with_commas, word)
        words.append((x, x + w, y + h / 2, h, word, tuple(f[2:5])))
        sureness.append(sure)
        if sure >= 0:
            conf, weight = conf + sure * len(word), weight + len(word)
            if sure < 60:
                weak.append((y + h / 2, len(word)))
    return OcrText(_lines(words), conf / weight if weight else 0.0, sum(n for _, n in weak) / weight if weight else 0.0, words, sureness, weak)


def _parts(tsv: list[str], tops: list[int]) -> list[OcrText]:
    """The words of a sheet of several parts, given back to the part each stands in."""
    rows: list[list[str]] = [[] for _ in tops[1:]]
    for row in tsv:
        f = row.split("\t")
        if len(f) >= 12 and f[0] == "5":
            middle = float(f[7]) + float(f[9]) / 2
            for i, (top, bottom) in enumerate(zip(tops, tops[1:])):
                if top <= middle < bottom:
                    rows[i].append(row)
    return [_parse(r) for r in rows]


def _lines(words: list[Word]) -> list[tuple[float, list[tuple[float, float, str]]]]:
    """Words with their places, put back into lines and columns.

    Tesseract reads a printed table one column at a time. Words that sit side by side are joined again
    when one side is figures, so a scanned balance sheet keeps each amount beside its label."""
    lines: dict[tuple, list[tuple[float, float, float, float, str]]] = {}
    for w in words:
        lines.setdefault(w[5], []).append(w[:5])
    got = [_Line(sorted(words)) for words in lines.values()]
    out: list[_Line] = []
    for l in got:
        beside = next((o for o in out if abs(o.y - l.y) < 0.5 * min(o.h, l.h) and (o.x1 < l.x0 or l.x1 < o.x0)
                       and (o.figures or l.figures)), None)
        if beside:
            beside.join(l)
        else:
            out.append(l)
    if any(o.figures for o in out) or any(len(w[5]) > 3 for w in words):
        out.sort(key=lambda o: o.y)
    return [(o.y, o.cells()) for o in out]


class _Line:
    def __init__(self, words):
        self.words = words
        self._measure()

    def _measure(self) -> None:
        self.x0, self.x1 = self.words[0][0], max(w[1] for w in self.words)
        self.y = sorted(w[2] for w in self.words)[len(self.words) // 2]
        self.h = sorted(w[3] for w in self.words)[len(self.words) // 2]
        text = "".join(w[4] for w in self.words)
        self.figures = sum(c.isdigit() for c in text) > 0.45 * len(text)

    def join(self, other: "_Line") -> None:
        self.words, figures = sorted(self.words + other.words), self.figures or other.figures
        self._measure()
        self.figures = figures

    def cells(self) -> list[tuple[float, float, str]]:
        out: list[list] = []
        for x0, x1, _, _, word in self.words:
            if out and x0 - out[-1][1] <= 1.7 * self.h:
                out[-1][1], out[-1][2] = max(x1, out[-1][1]), out[-1][2] + " " + word
            else:
                out.append([x0, x1, word])
        return [tuple(c) for c in out]
