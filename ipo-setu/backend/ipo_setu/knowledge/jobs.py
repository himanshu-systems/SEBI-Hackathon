"""Read large files in the background, and pick up where we stopped.

An upload returns in milliseconds; reading happens on a worker. Pages are saved as they are
read, so a restart half-way through a 900-page scan loses at most a few pages of work, and
keyword search works as soon as the text is in — vectors follow while people already search.
"""
from __future__ import annotations

import logging
import os
import queue
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from . import chunker, embedder, readers
from .store import NotFound, Store

log = logging.getLogger(__name__)
MAX_PAGES = int(os.environ.get("MAX_PAGES", 5000))
_SAVE_EVERY = 12
_BATCH = 64


class Worker:
    def __init__(self, store: Store):
        self.store = store
        self._queue: queue.Queue = queue.Queue()
        self._waiting: set[str] = set()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Resume whatever a previous run left unfinished."""
        for _, doc in self.store.unfinished():
            self.submit(doc)
        for doc in self.store.without_vectors():
            self.submit(doc)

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
        while True:
            try:
                doc = self._queue.get(timeout=60)
            except queue.Empty:
                with self._lock:
                    if self._queue.empty():
                        self._thread = None
                        return
                continue
            with self._lock:
                self._waiting.discard(doc)
            try:
                process(self.store, doc)
            except Exception:
                log.exception("reading %s failed", doc)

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


def process(store: Store, doc: str) -> None:
    row = store.db.execute("SELECT * FROM document WHERE id=?", (doc,)).fetchone()
    if row is None:                                 # deleted while it waited
        return
    if row["state"] != "ready":
        try:
            _read(store, doc, row["name"])
        except readers.UnreadableFile as e:
            store.update(doc, state="failed", error=str(e), finished=time.time())
            return
        except Exception as e:
            log.exception("could not read %s", doc)
            store.update(doc, state="failed", finished=time.time(),
                         error=f"This file could not be read ({type(e).__name__}). Try saving it as PDF again.")
            return
        _facts(store, row["workspace"], doc)
    _embed(store, doc)


def _read(store: Store, doc: str, name: str) -> None:
    with readers.open_document(store.path(doc), name) as r:
        if r.count and r.count > MAX_PAGES:
            raise readers.UnreadableFile(f"This file has {r.count:,} pages; the limit is {MAX_PAGES:,}. "
                                         "Split it and upload the parts.")
        store.update(doc, state="reading", kind=r.kind, pages=r.count, error=None)
        done = {p.number for p in store.pages(doc)}
        buffer: list = []
        saved = time.time()
        for page in _ordered(r, done):
            buffer.append(page)
            if len(buffer) >= _SAVE_EVERY or time.time() - saved > 1.5:
                store.save_pages(doc, buffer)
                buffer, saved = [], time.time()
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


def _ordered(r: readers.Reader, done: set[int]):
    """Pages in order. OCR runs several pages at once; a text layer is fast enough on its own."""
    if not isinstance(r, readers.PdfReader):
        yield from (p for p in r.pages() if p.number not in done)
        return
    todo = [n for n in range(1, r.count + 1) if n not in done]
    workers = max(1, min(4, (os.cpu_count() or 2) - 1))
    with ThreadPoolExecutor(workers, thread_name_prefix="page") as pool:
        window: deque = deque()
        for n in todo:
            window.append(pool.submit(r.page, n))
            if len(window) >= workers * 3:
                yield window.popleft().result()
        while window:
            yield window.popleft().result()


def _embed(store: Store, doc: str) -> None:
    model = embedder.get()
    if model is None:
        return                                      # keyword search still covers the document
    while True:
        rows = store.missing_vectors(doc, _BATCH)
        if not rows:
            return
        store.save_vectors(doc, [i for i, _ in rows], model.passages([t for _, t in rows]))
