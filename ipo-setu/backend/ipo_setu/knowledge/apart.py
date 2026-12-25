"""Reads files in a process of its own.

Nobody has checked the files people upload, and PDFs, scans and photographs go through large C libraries. One
damaged page can make such a library crash, or never come back, and inside the server that would stop every
other company's work too. So the server hands each file to a second process and watches it. When that
process dies or falls silent, the page it was reading is left out, with a note saying so, and the rest is read.

Small jobs, the picture of a page or a file sent along with a request, get a process each: ``draw`` and ``pages``.

    python -m ipo_setu.knowledge.apart <library folder>        started by ``Reader``, not by hand
    python -m ipo_setu.knowledge.apart --draw|--pages <file>   one job, its result in that file
"""
from __future__ import annotations

import dataclasses
import io
import json
import logging
import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from .. import machine
from .readers import Block, Page, UnreadableFile, open_document

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
SILENT_S = float(os.environ.get("PAGE_TIMEOUT_S") or 300)       # no page finished for this long: it never will
MEMORY_MB = int(os.environ.get("PAGE_MEMORY_MB") or min(400 + 250 * machine.helpers(200), max(450, (machine.memory_mb() or 4000) - 200)))
_THREADS = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}      # each thread sets memory aside
_MARK = "::"                                                    # C libraries print to the same stream
LEFT_OUT = "this page {how}, so it was left out. Upload it separately as a picture, or type in what it says"
NOT_READ = "This file {how}, so it could not be read. Save or print it as a new PDF, or photograph its pages, and upload that."
_HOW = {"died": "made the reader stop working", "silent": "kept the reader busy without an end"}


class Reader:
    """The server's side. The process starts with the first file and is closed when there is nothing to do."""

    def __init__(self, where: Path):
        self._where = where
        self._process: subprocess.Popen | None = None
        self._said: queue.Queue = queue.Queue()

    def read(self, doc: str, stop: threading.Event) -> str | None:
        """Read one file into the library. Returns why the whole file had to be given up, or None."""
        leave: dict[int, str] = {}
        careful, failed = False, 0
        while True:
            busy, how = self._attempt(doc, leave, careful, stop)
            if not how:
                return None
            if stop.is_set():
                return None
            log.warning("reading %s %s; pages being read: %s", doc, how, sorted(busy) or "none")
            if len(busy) == 1:
                leave[busy.pop()] = LEFT_OUT.format(how=_HOW[how])
            elif busy:
                careful = True              # several at once, so go again one by one and see which it is
            else:
                failed += 1                 # not on a page: while opening, or between pages
                if failed == 2:
                    return NOT_READ.format(how=_HOW[how])

    def _attempt(self, doc: str, leave: dict[int, str], careful: bool, stop: threading.Event) -> tuple[set[int], str]:
        """(pages it was busy with, how it ended). An empty second part is a normal end."""
        if self._process is None or self._process.poll() is not None:
            self._open()
        busy: set[int] = set()
        try:
            self._process.stdin.write(json.dumps({"doc": doc, "leave": leave, "careful": careful}) + "\n")
            self._process.stdin.flush()
        except OSError:
            self.close()
            return busy, "died"
        heard = time.monotonic()
        while True:
            try:
                line = self._said.get(timeout=0.25)
            except queue.Empty:
                if stop.is_set():
                    self.close()
                    return busy, "died"
                if time.monotonic() - heard > SILENT_S:
                    self.close()
                    return busy, "silent"
                continue
            heard = time.monotonic()
            if line is None:
                self.close()
                return busy, "died"
            word, _, number = line.strip().partition(" ")
            if word == _MARK + "start":
                busy.add(int(number))
            elif word == _MARK + "done":
                busy.discard(int(number))
            elif word == _MARK + "end":
                return busy, ""

    def _open(self) -> None:
        self._process = p = subprocess.Popen(
            [sys.executable, "-m", __name__, str(self._where)], cwd=ROOT, env={**os.environ, **_THREADS}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace")
        self._said = said = queue.Queue()

        def listen() -> None:
            for line in p.stdout:
                said.put(line)
            said.put(None)
        threading.Thread(target=listen, name="reader-output", daemon=True).start()

    def close(self) -> None:
        p, self._process = self._process, None
        if p is None:
            return
        p.kill()                            # what it had read is in the library already
        p.wait()
        for stream in (p.stdin, p.stdout):
            try:
                stream.close()
            except OSError:
                pass                        # a last line nobody will read


def _limited() -> None:
    """A small file can ask for memory without end. The system would then stop whatever it likes, the server included."""
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_DATA, (MEMORY_MB << 20, MEMORY_MB << 20))
    except (ImportError, ValueError, OSError):          # Windows, or a limit set from outside
        log.info("the memory of the reader is not limited on this system")


# ------------------------------------------------------------------ one small job

_together = threading.BoundedSemaphore(machine.helpers(150))


class Lost(RuntimeError):
    """The process that had the file crashed or never came back."""


def was_left_out(page: Page) -> bool:
    """Reading this page took a process down, so nothing should open it again."""
    return page.method == "unread" and (page.problem or "").endswith(LEFT_OUT.partition("{how}")[2])


def _once(what: str, job: dict, seconds: float) -> tuple[dict, bytes]:
    with _together, tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "out"
        try:
            run = subprocess.run([sys.executable, "-m", __name__, f"--{what}", str(out)], cwd=ROOT, env={**os.environ, **_THREADS}, input=json.dumps(job), text=True,
                                 encoding="utf-8", stdout=subprocess.DEVNULL, timeout=seconds, check=False)
        except subprocess.TimeoutExpired:
            raise Lost("silent") from None
        if run.returncode or not out.exists():
            log.warning("%s ended with code %s", what, run.returncode)
            raise Lost("died")
        about, _, rest = out.read_bytes().partition(b"\n")
        return json.loads(about), rest


def draw(path: Path, kind: str, number: int, quote: str = "", scale: float = 1.6) -> tuple[bytes, float | None]:
    """A page as a WebP picture with the quoted words marked, and how far down the first of them is (0 to 1), or
    None when they were not found. Raises Lost."""
    about, picture = _once("draw", {"path": str(path), "kind": kind, "number": number, "quote": quote, "scale": scale}, 30)
    return picture, about["at"]


def pages(path: Path, name: str) -> list[Page]:
    """Every page of a small file. Raises UnreadableFile with a message for the person who sent it."""
    try:
        about, rest = _once("pages", {"path": str(path), "name": name}, min(SILENT_S, 240))
    except Lost as e:
        raise UnreadableFile(NOT_READ.format(how=_HOW[str(e)])) from None
    if about["problem"]:
        raise UnreadableFile(about["problem"])
    return [Page(**{**p, "blocks": [Block(**b) for b in p["blocks"]]}) for p in json.loads(rest)]


def _drawn(job: dict) -> tuple[dict, bytes]:
    from PIL import Image, ImageChops, ImageDraw, ImageOps

    from .pdftext import PdfFile
    scale, boxes = job["scale"], []
    if job["kind"] == "image":
        with Image.open(job["path"]) as im:
            im.seek(job["number"] - 1)
            im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((int(900 * scale), int(1300 * scale)))
    else:
        with PdfFile(job["path"]) as f:
            im = f.render(job["number"], scale)
            boxes = f.locate(job["number"], job["quote"]) if job["quote"].strip() else []
    if boxes:
        paint = Image.new("RGB", im.size, "white")
        pen = ImageDraw.Draw(paint)
        for box in boxes:
            pen.rectangle([v * (im.width, im.height)[i % 2] for i, v in enumerate(box)], fill=(255, 224, 102))
        im = ImageChops.multiply(im, paint)
    out = io.BytesIO()
    im.save(out, "WEBP", quality=82, method=3)
    return {"at": min(max(0.0, box[1]) for box in boxes) if boxes else None}, out.getvalue()


def _paged(job: dict) -> tuple[dict, bytes]:
    try:
        with open_document(job["path"], job["name"]) as r:
            found = [dataclasses.asdict(p) for p in r.pages()]
    except UnreadableFile as e:
        return {"problem": str(e)}, b""
    return {"problem": ""}, json.dumps(found).encode()


def one(what: str, where: str) -> int:
    _limited()
    about, rest = {"--draw": _drawn, "--pages": _paged}[what](json.load(sys.stdin))
    Path(where).write_bytes(json.dumps(about).encode() + b"\n" + rest)
    return 0


# ------------------------------------------------------------------ the second process

def main(where: str) -> int:
    from .jobs import read
    from .store import Store

    _limited()
    signal.signal(signal.SIGINT, signal.SIG_IGN)        # Ctrl+C reaches both; the server decides
    if hasattr(os, "nice"):
        os.nice(5)                                      # people waiting for an answer come first
    logging.basicConfig(level=logging.INFO, format="%(levelname)s reader: %(message)s")
    alone = threading.Lock()

    def say(word: str, number: int | str = "") -> None:
        with alone:
            try:
                sys.stdout.write(f"{_MARK}{word} {number}\n")
                sys.stdout.flush()
            except OSError:                             # the server is gone
                os._exit(1)

    store = Store(Path(where), patience=600)
    for line in sys.stdin:
        job = json.loads(line)
        read(store, job["doc"], leave={int(n): why for n, why in job["leave"].items()}, careful=job["careful"], say=say)
        say("end")
    return 0


if __name__ == "__main__":
    raise SystemExit(one(*sys.argv[1:]) if sys.argv[1].startswith("--") else main(sys.argv[1]))
