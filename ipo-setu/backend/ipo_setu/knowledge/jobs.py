"""Read large files in the background, and pick up where we stopped.

An upload returns in milliseconds; reading happens on a worker. Pages are saved as they are
read, so a restart half-way through a 900-page scan loses at most a few pages of work, and
keyword search works as soon as the text is in — vectors follow while people already search.
"""
from __future__ import annotations

import errno
import logging
import os
import queue
import sqlite3
import sys
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from . import apart, chunker, embedder, readers
from .. import machine
from .store import NotFound, Store

log = logging.getLogger(__name__)
MAX_PAGES = int(os.environ.get("MAX_PAGES") or 5000)
_SAVE_EVERY = 12
_BATCH = 64
_MOST_STARTS = 3         # without one more page read: then the file is what stops the server


class Stopping(Exception):
    """The server is going down. The file stays as it is and is finished after the restart."""


class Worker:
    """Reads one file after another. With ``separate`` in a process of its own, as the server does."""

    def __init__(self, store: Store, separate: bool = False):
        self.store = store
        self._queue: queue.Queue = queue.Queue()
        self._waiting: set[str] = set()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._reader = apart.Reader(store.where) if separate else None

    def start(self) -> None:
        """Resume whatever a previous run left unfinished."""
        self._stop.clear()
        for _, doc in self.store.unfinished():
            self.submit(doc)
        for doc in self.store.without_vectors():
            self.submit(doc)

    def stop(self, seconds: float = 5) -> None:
        """Let go of the file being read. What was read is saved, and the next start goes on from there."""
        self._stop.set()
        thread = self._thread
        if thread:
            thread.join(seconds)

    def submit(self, doc: str) -> None:
        with self._lock:
            if doc in self._waiting:
                return
            self._waiting.add(doc)
            self._queue.put(doc)
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, name="library-reader", daemon=True)
                self._thread.start()

    def _loop(self) -> None:
        idle = 0
        while True:
            try:
                doc = self._queue.get(timeout=0.5)
            except queue.Empty:
                idle += 1
                if idle < 120 and not self._stop.is_set():
                    continue
                with self._lock:
                    if self._stop.is_set() or self._queue.empty():
                        self._thread = None
                        break
                continue
            idle = 0
            with self._lock:
                self._waiting.discard(doc)
            if self._stop.is_set():
                continue                                # still unfinished in the library, so the next start finds it
            try:
                self._do(doc)
            except Stopping:
                pass
            except Exception:
                log.exception("reading %s failed", doc)
        if self._reader:
            self._reader.close()

    def _do(self, doc: str) -> None:
        if self.store.begin(doc) > _MOST_STARTS:
            self.store.update(doc, state="failed", finished=time.time(), error=(
                f"Reading this file was started {_MOST_STARTS} times and stopped the server each time, so it was set aside. "
                "Split it into smaller files and upload those."))
            return
        if self._reader is None:
            process(self.store, doc, self._stop)
            return
        why = self._reader.read(doc, self._stop)
        if self._stop.is_set():
            self.store.update(doc, starts=0)            # not the file's fault
            return
        if why:
            self.store.update(doc, state="failed", error=why, finished=time.time())
            return
        _embed(self.store, doc, self._stop)

    def wait(self, seconds: float = 120) -> bool:
        """Block until idle. For scripts and tests."""
        end = time.time() + seconds
        while time.time() < end:
            with self._lock:
                idle = self._queue.empty() and not self._waiting
            if idle and not self.store.unfinished() and not (embedder.get() and self.store.without_vectors()):
                return True
            time.sleep(0.05)
        return False


def process(store: Store, doc: str, stop: threading.Event | None = None) -> None:
    """Everything, in this process."""
    read(store, doc, stop=stop)
    if not (stop and stop.is_set()):
        _embed(store, doc, stop)


def read(store: Store, doc: str, *, leave: dict[int, str] | None = None, careful: bool = False, say=lambda word, number: None,
         stop: threading.Event | None = None) -> None:
    """Pages, passages and facts. ``leave`` are pages that must not be touched again, with the reason;
    ``careful`` reads one page at a time; ``say`` is told which page is begun and done."""
    row = store.db.execute("SELECT * FROM document WHERE id=?", (doc,)).fetchone()
    if row is None or row["state"] in ("ready", "failed"):      # deleted while it waited, or nothing to do
        return
    try:
        _read(store, doc, row["name"], leave or {}, careful, say, stop)
    except Stopping:
        store.update(doc, starts=0)
        return
    except readers.UnreadableFile as e:
        store.update(doc, state="failed", error=str(e), finished=time.time())
        return
    except Exception as e:
        if sys.is_finalizing() or "interpreter shutdown" in str(e):
            return                                      # a script that ended without stopping the worker
        log.exception("could not read %s", doc)
        ours = isinstance(e, (sqlite3.OperationalError, MemoryError)) or isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT, errno.EMFILE)
        store.update(doc, state="failed", finished=time.time(), error=(
            f"The server ran short of storage or memory while reading this file ({type(e).__name__}). Nothing is wrong with the file: upload it again later." if ours else
            f"This file could not be read ({type(e).__name__}). Try saving it as PDF again."))
        return
    _facts(store, row["workspace"], doc)


def _read(store: Store, doc: str, name: str, leave: dict[int, str], careful: bool, say, stop) -> None:
    with readers.open_document(store.path(doc), name, leave=set(leave), say=say) as r:
        if r.count and r.count > MAX_PAGES:
            raise readers.UnreadableFile(f"This file has {r.count:,} pages; the limit is {MAX_PAGES:,}. "
                                         "Split it and upload the parts.")
        store.update(doc, state="reading", kind=r.kind, pages=r.count, error=None)
        done = {p.number for p in store.pages(doc)}
        buffer: list = [readers.Page(n, f"page {n}", method="unread", problem=why) for n, why in leave.items() if n not in done]
        done |= set(leave)
        saved = time.time()
        for page in _ordered(r, done, careful, say):
            buffer.append(page)
            if len(buffer) >= _SAVE_EVERY or time.time() - saved > 1.5:
                store.save_pages(doc, buffer)
                buffer, saved = [], time.time()
            if stop and stop.is_set():
                store.save_pages(doc, buffer)
                raise Stopping
            if page.number >= MAX_PAGES and r.count is None:
                break
        store.save_pages(doc, buffer)
    total = store.db.execute("SELECT count(*) FROM page WHERE doc=?", (doc,)).fetchone()[0]
    if not total:
        raise readers.UnreadableFile("This file has no readable content.")
    store.update(doc, state="indexing", pages=total)
    store.clear_passages(doc)
    batch: list = []
    for p in chunker.passages(store.pages(doc)):
        batch.append(p)
        if len(batch) >= 400:
            store.save_passages(doc, batch)
            batch = []
            say("alive", 0)
            if stop and stop.is_set():
                raise Stopping
    store.save_passages(doc, batch)
    store.update(doc, state="ready", finished=time.time())


def _facts(store: Store, wid: str, doc: str) -> None:
    """Figures, names and dates, so they are there when somebody opens the file. If it fails the file can still be searched."""
    from ..intake import kept
    try:
        kept.facts(store, wid, doc)
    except NotFound:
        pass                                        # deleted meanwhile
    except Exception:
        log.exception("could not read facts from %s", doc)


def _ordered(r: readers.Reader, done: set[int], careful: bool = False, say=lambda word, number: None):
    """Pages in order. OCR runs several pages at once; a text layer is fast enough on its own."""
    if not isinstance(r, readers.PdfReader):
        for p in r.pages():
            say("alive", 0)
            if p.number not in done:
                yield p
        return

    def one(n: int) -> readers.Page:
        say("start", n)
        page = r.page(n)
        say("done", n)
        return page
    todo = [n for n in range(1, r.count + 1) if n not in done]
    workers = 1 if careful else machine.helpers(200)        # about what recognising the print of one scanned page takes
    with ThreadPoolExecutor(workers, thread_name_prefix="page") as pool:
        window: deque = deque()
        for n in todo:
            window.append(pool.submit(one, n))
            if len(window) >= (1 if careful else workers * 3):
                yield window.popleft().result()
        while window:
            yield window.popleft().result()


def _embed(store: Store, doc: str, stop: threading.Event | None = None) -> None:
    model = embedder.get()
    if model is None:
        return                                      # keyword search still covers the document
    while not (stop and stop.is_set()):
        rows = store.missing_vectors(doc, _BATCH)
        if not rows:
            return
        store.save_vectors(doc, [i for i, _ in rows], model.passages([t for _, t in rows]))
