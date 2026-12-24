"""Reads files in a process of its own.

Nobody has checked the files people upload, and PDFs, scans and photographs go through large C libraries. One
damaged page can make such a library crash, or never come back, and inside the server that would stop every
other company's work too. So the server hands each file to a second process and watches it. When that
process dies or falls silent, the page it was reading is left out, with a note saying so, and the rest is read.

    python -m ipo_setu.knowledge.apart <library folder>        started by ``Reader``, not by hand
"""
from __future__ import annotations

import json
import logging
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
SILENT_S = float(os.environ.get("PAGE_TIMEOUT_S") or 300)       # no page finished for this long: it never will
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
            [sys.executable, "-m", __name__, str(self._where)], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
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


# ------------------------------------------------------------------ the second process

def main(where: str) -> int:
    from .jobs import read
    from .store import Store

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

    store = Store(Path(where))
    for line in sys.stdin:
        job = json.loads(line)
        read(store, job["doc"], leave={int(n): why for n, why in job["leave"].items()}, careful=job["careful"], say=say)
        say("end")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
