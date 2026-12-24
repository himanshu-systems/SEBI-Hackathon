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
import os
import shutil
import subprocess
from dataclasses import dataclass

# UI language code -> Tesseract model name
MODEL = {"en": "eng", "hi": "hin", "mr": "mar", "gu": "guj", "bn": "ben", "ta": "tam", "te": "tel",
         "kn": "kan", "ml": "mal", "pa": "pan", "or": "ori", "ur": "urd"}
_INDIC = set(MODEL.values()) - {"eng"}
_TIMEOUT_S = 90


@dataclass
class OcrText:
    lines: list[tuple[float, list[tuple[float, float, str]]]]       # (y, cells), a cell being (left, right, text)
    confidence: float       # 0..100, word-weighted

    @property
    def text(self) -> str:
        return "\n".join(" | ".join(t for _, _, t in cells) for _, cells in self.lines)


@functools.lru_cache(maxsize=1)
def engine() -> dict | None:
    """The engine in use and the languages it can read, or None."""
    exe = shutil.which("tesseract")
    if exe:
        try:
            out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=20)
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
    except Exception:
        pass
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

    With the wrong model a Tamil deed comes out as confident-looking nonsense, so when the usual
    languages read badly, every other installed one tries a strip from the middle of the page and the
    best of them reads all of it. Returns the hints that worked: the next page is probably the same."""
    usual = choose_languages(hints)
    first = read_image(image, usual)
    if first.confidence >= 75:
        return first, hints or []
    others = [m for m in (engine() or {}).get("languages", []) if m in _INDIC and m not in usual.split("+")]
    if not others:
        return first, hints or []
    w, h = image.size
    strip = image.crop((int(w * 0.05), int(h * 0.12), int(w * 0.95), int(h * 0.45)))
    scores = {m: read_image(strip, m).confidence for m in others}
    best = max(scores, key=scores.get)
    if scores[best] < first.confidence + 15:
        return first, hints or []
    code = next(c for c, m in MODEL.items() if m == best)
    again = read_image(image, choose_languages([code]))
    return (again, [code]) if again.confidence > first.confidence else (first, hints or [])


def read_image(image, languages: str = "eng") -> OcrText:
    eng = engine()
    if eng is None:
        raise RuntimeError("No OCR engine is installed")
    if eng["kind"] == "program":
        return _program(eng["path"], image, languages)
    return _module(eng["path"], image, languages)


def _program(exe: str, image, languages: str) -> OcrText:
    buf = io.BytesIO()
    image.save(buf, "PNG")
    out = subprocess.run([exe, "stdin", "stdout", "-l", languages, "--psm", "3", "tsv"],
                         input=buf.getvalue(), capture_output=True, timeout=_TIMEOUT_S,
                         env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode("utf-8", "replace")[:200])
    return _lines(out.stdout.decode("utf-8", "replace").split("\n")[1:])


def _module(path: str, image, languages: str) -> OcrText:
    import tesserocr
    with tesserocr.PyTessBaseAPI(path=path, lang=languages, psm=tesserocr.PSM.AUTO) as api:
        api.SetImage(image)
        api.Recognize()
        return _lines(api.GetTSVText(0).split("\n"))


def _lines(tsv: list[str]) -> OcrText:
    """Words with their places, put back into lines and columns.

    Tesseract reads a printed table one column at a time. Words that sit side by side are joined again
    when one side is figures, so a scanned balance sheet keeps each amount beside its label."""
    lines: dict[tuple, list[tuple[float, float, float, float, str]]] = {}
    conf = weight = 0.0
    for row in tsv:
        f = row.rstrip("\r").split("\t")
        if len(f) < 12 or f[0] != "5" or not f[11].strip():
            continue
        x, y, w, h = map(float, f[6:10])
        word = f[11].strip()
        lines.setdefault(tuple(f[2:5]), []).append((x, x + w, y + h / 2, h, word))
        if (c := float(f[10])) >= 0:
            conf, weight = conf + c * len(word), weight + len(word)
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
    return OcrText([(o.y, o.cells()) for o in out], conf / weight if weight else 0.0)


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
