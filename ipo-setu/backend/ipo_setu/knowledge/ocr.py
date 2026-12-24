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
    unsure: dict[str, list[str]] = field(default_factory=dict)      # a figure as printed here -> how else it was read
    coarse: bool = False    # so many are unsure that none is to be relied on

    @property
    def text(self) -> str:
        return "\n".join(" | ".join(t for _, _, t in cells) for _, cells in self.lines)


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
    """Read a scan when nobody has said what language it is in.

    Most are in English, and English read together with Hindi turns "Rs. in" into Devanagari, so English
    goes first and alone, and is kept when hardly a word is in doubt. With the wrong model a Tamil deed
    comes out as confident-looking nonsense, so when the usual languages read badly, every other installed
    one tries a strip from the middle of the page and the best of them reads all of it. Returns the hints
    that worked: the next page is probably the same."""
    image = without_rules(_enlarged(image))
    got, hints = _best_language(image, hints)
    return _figures_checked(image, got), hints


def _enlarged(image):
    """A fax or a small photo, made large enough for its commas and points to be seen."""
    dpi = max(image.size) / 11.7                            # as if it were an A4 page
    if not 40 < dpi < 170:
        return image
    by = min(3.0, 220 / dpi)
    return image.resize((int(image.width * by), int(image.height * by)), 1)


def without_rules(image):
    """The page without the printed lines of its tables, which make the engine drop or garble the cells
    between them. Across, a line is a dark run of half an inch. Down, the I of a large heading is as long
    as a small cell, so a run counts only where it meets a line across, or beyond an inch."""
    try:
        import numpy as np
    except ImportError:
        return image
    grey = np.asarray(image.convert("L"))
    dark = grey < min(200, int(grey.mean()) - 40)
    dpi = max(image.size) / 11.7                            # as if it were an A4 page
    across = np.zeros_like(dark)
    for y, x0, x1 in _runs(dark, max(24, int(0.5 * dpi))):
        across[max(0, y - 1):y + 2, x0:x1] = True           # with the grey edge of the line
    lines = across.copy()
    for x, y0, y1 in _runs(dark.T, max(24, int(0.33 * dpi))):
        if y1 - y0 >= 1.2 * dpi or across[max(0, y0 - 1):y1 + 1, max(0, x - 1):x + 2].any():
            lines[y0:y1, max(0, x - 1):x + 2] = True
    if not 0.0004 <= lines.mean() <= 0.2:                   # none, or a dark photograph
        return image
    from PIL import Image
    clean = grey.copy()
    clean[lines] = 255
    return Image.fromarray(clean)


def _runs(dark, long: int) -> list[tuple[int, int, int]]:
    """Dark stretches of at least this length: the row each is on, and where it starts and ends."""
    import numpy as np
    if dark.shape[1] <= long:
        return []
    half = long // 2                                        # a long run covers one of these columns: look nowhere else
    rows = np.unique(np.nonzero(dark[:, half::half] & dark[:, half - half // 2::half][:, :dark[:, half::half].shape[1]])[0])
    out = []
    for y in rows.tolist():
        edge = np.flatnonzero(np.diff(np.concatenate(([0], dark[y].view(np.int8), [0]))))
        for x0, x1 in zip(edge[::2].tolist(), edge[1::2].tolist()):
            if x1 - x0 >= long:
                out.append((y, x0, x1))
    return out


def _best_language(image, hints: list[str] | None) -> tuple[OcrText, list[str]]:
    if not hints or hints == ["en"]:
        english = read_image(image, "eng")
        if english.confidence >= 88 and english.doubtful < 0.05:
            return english, ["en"]
        hints = []
    usual = choose_languages(hints)
    first = read_image(image, usual)
    if first.confidence >= 75:
        return first, hints or ["en", "hi"]
    others = [m for m in (engine() or {}).get("languages", []) if m in _INDIC and m not in usual.split("+")]
    if not others:
        return first, hints or ["en", "hi"]
    w, h = image.size
    strip = image.crop((int(w * 0.05), int(h * 0.12), int(w * 0.95), int(h * 0.45)))
    scores = {m: read_image(strip, m).confidence for m in others}
    best = max(scores, key=scores.get)
    if scores[best] < first.confidence + 15:
        return first, hints or ["en", "hi"]
    code = next(c for c, m in MODEL.items() if m == best)
    again = read_image(image, choose_languages([code]))
    return (again, [code]) if again.confidence > first.confidence else (first, hints or ["en", "hi"])


def read_image(image, languages: str = "eng") -> OcrText:
    return _read(image, languages)


def _read(image, languages: str, figures_on_one_line: bool = False) -> OcrText:
    eng = engine()
    if eng is None:
        raise RuntimeError("No OCR engine is installed")
    return (_program if eng["kind"] == "program" else _module)(eng["path"], image, languages, figures_on_one_line)


def _program(exe: str, image, languages: str, one_line: bool) -> OcrText:
    buf = io.BytesIO()
    image.save(buf, "PNG")
    how = ["--psm", "7", "-c", f"tessedit_char_whitelist={_DIGITS}"] if one_line else ["--psm", "3"]
    out = subprocess.run([exe, "stdin", "stdout", "-l", languages, *how, "tsv"],
                         input=buf.getvalue(), capture_output=True, timeout=_TIMEOUT_S,
                         env={**os.environ, "OMP_THREAD_LIMIT": "1"}, check=False)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode("utf-8", "replace")[:200])
    return _parse(out.stdout.decode("utf-8", "replace").split("\n")[1:])


def _module(path: str, image, languages: str, one_line: bool) -> OcrText:
    import tesserocr
    with tesserocr.PyTessBaseAPI(path=path, lang=languages, psm=tesserocr.PSM.SINGLE_LINE if one_line else tesserocr.PSM.AUTO) as api:
        if one_line:
            api.SetVariable("tessedit_char_whitelist", _DIGITS)
        api.SetImage(image)
        api.Recognize()
        return _parse(api.GetTSVText(0).split("\n"))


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


def _figures_checked(image, got: OcrText) -> OcrText:
    """A misread digit looks like any other digit, and 3,430.59 without its point is a hundred times too
    much. So every figure is read again at another size. Where the two differ a close-up of it decides,
    and a figure with three different readings is listed as unsure."""
    figures = [i for i, w in enumerate(got.words) if _is_figure(w[4])]
    if not figures:
        return got
    again = _read(image.resize((int(image.width * 0.8), int(image.height * 0.8)), 1), "eng").words
    again = [(a / 0.8, b / 0.8, y / 0.8, h / 0.8, t, k) for a, b, y, h, t, k in again]
    open_ = []
    for i in figures:
        x0, x1, y, h, text, _ = got.words[i]
        other = " ".join(w[4] for w in again if min(x1, w[1]) - max(x0, w[0]) > 0.4 * min(x1 - x0, w[1] - w[0]) and abs(w[2] - y) < 0.6 * h)
        if _same(other) != _same(text):
            open_.append((i, other))
    for n, (i, other) in enumerate(open_):
        x0, x1, y, h, text, line = got.words[i]
        closer = _close_up(image, x0, x1, y, h) if n < _CLOSE_UPS else ""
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


def _close_up(image, x0: float, x1: float, y: float, h: float) -> str:
    from PIL import ImageOps
    crop = image.crop((max(0, int(x0 - 0.5 * h)), max(0, int(y - 1.0 * h)), min(image.width, int(x1 + 0.5 * h)), min(image.height, int(y + 1.0 * h))))
    scale = min(4.0, max(1.0, 44 / max(h, 1)))
    crop = ImageOps.expand(crop.convert("L").resize((max(1, int(crop.width * scale)), max(1, int(crop.height * scale))), 1), 24, 255)
    return " ".join(w[4] for w in _read(crop, "eng", True).words)


# ------------------------------------------------------------------ words back into lines

def _parse(tsv: list[str]) -> OcrText:
    words: list[Word] = []
    conf = weight = doubt = 0.0
    for row in tsv:
        f = row.rstrip("\r").split("\t")
        if len(f) < 12 or f[0] != "5" or not f[11].strip():
            continue
        x, y, w, h = map(float, f[6:10])
        word = f[11].strip()
        words.append((x, x + w, y + h / 2, h, word, tuple(f[2:5])))
        if (c := float(f[10])) >= 0:
            conf, weight = conf + c * len(word), weight + len(word)
            doubt += len(word) * (c < 60)
    return OcrText(_lines(words), conf / weight if weight else 0.0, doubt / weight if weight else 0.0, words)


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
    if any(o.figures for o in out):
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
