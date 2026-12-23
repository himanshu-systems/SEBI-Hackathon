"""Optical character recognition for scanned pages and photographed certificates.

Two engines are supported and neither is required:

* the ``tesseract`` program, which is what the Docker image installs, and
* the ``tesserocr`` Python package, handy where system packages cannot be installed.

With neither, scanned pages are still *reported* — the reader marks them unread and the
document shows, for example, "3 of 40 pages are scans and were not read". The one outcome
this module exists to prevent is a scanned page being treated as an empty one.
"""
from __future__ import annotations

import csv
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
    text: str
    confidence: float       # 0..100, word-weighted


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
    rows = csv.DictReader(io.StringIO(out.stdout.decode("utf-8", "replace")), delimiter="\t",
                          quoting=csv.QUOTE_NONE)
    lines: list[list[str]] = []
    key = None
    conf = weight = 0.0
    for r in rows:
        word = (r.get("text") or "").strip()
        if not word:
            continue
        k = (r["block_num"], r["par_num"], r["line_num"])
        if k != key:
            lines.append([])
            key = k
        lines[-1].append(word)
        c = float(r["conf"])
        if c >= 0:
            conf += c * len(word)
            weight += len(word)
    return OcrText("\n".join(" ".join(l) for l in lines), conf / weight if weight else 0.0)


def _module(path: str, image, languages: str) -> OcrText:
    import tesserocr
    with tesserocr.PyTessBaseAPI(path=path, lang=languages, psm=tesserocr.PSM.AUTO) as api:
        api.SetImage(image)
        text = api.GetUTF8Text() or ""
        return OcrText("\n".join(l.strip() for l in text.splitlines() if l.strip()),
                       float(api.MeanTextConf()))
