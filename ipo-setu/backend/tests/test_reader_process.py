"""Files that crash the reader, hang it or outlive a restart. The server and everybody else's files carry on."""
import os
import textwrap
import threading
import time
from pathlib import Path

import pytest

os.environ.setdefault("EMBEDDINGS", "off")

from conftest import make_pdf

from ipo_setu.knowledge import apart, jobs
from ipo_setu.knowledge.store import Store

ROOT = Path(__file__).resolve().parents[1]
PAGES = [[f"Chapter {n}", f"The company sold {n}00 looms in Rajkot in the year {2000 + n}."] for n in range(1, 41)]


@pytest.fixture
def broken(tmp_path, monkeypatch):
    """Makes the second process misbehave the way a C library does, without touching the code that ships."""
    def plant(code: str):
        (tmp_path / "plant").mkdir(exist_ok=True)
        (tmp_path / "plant" / "sitecustomize.py").write_text(
            "import os, signal, sys, time\n"
            "if 'ipo_setu.knowledge.apart' in sys.orig_argv:\n"
            f"    sys.path.insert(0, {str(ROOT)!r})\n"
            "    from ipo_setu.knowledge import readers\n"
            "    real = readers.PdfReader.page\n"
            "    crash = lambda: os.kill(os.getpid(), signal.SIGKILL)\n" + textwrap.indent(textwrap.dedent(code), "    "))
        monkeypatch.setenv("PYTHONPATH", str(tmp_path / "plant"))
    return plant


@pytest.fixture
def desk(tmp_path):
    store = Store(tmp_path / "library")
    worker = jobs.Worker(store, separate=True)
    wid = store.workspace(store.open_workspace())

    class Desk:
        def __init__(self):
            self.store, self.worker, self.wid = store, worker, wid

        def add(self, name, data):
            path = tmp_path / os.urandom(4).hex()
            path.write_bytes(data)
            return store.add(wid, name, path)[0]["id"]

        def read(self, name, data):
            doc = self.add(name, data)
            worker.submit(doc)
            assert worker.wait(40), "the reader did not come back"
            return store.document(wid, doc)

        def finds(self, words):
            return store.search(wid, words)["hits"]
    yield Desk()
    worker.stop()


def test_a_page_that_crashes_the_reader_is_left_out_and_the_rest_is_read(desk, broken):
    broken("readers.PdfReader.page = lambda self, n: crash() if n in (7, 23) else real(self, n)")
    d = desk.read("looms.pdf", make_pdf(*PAGES))
    assert d["state"] == "ready" and d["pages"] == 40 and d["unread"] == 2
    assert [p["page"] for p in d["problems"]] == [7, 23]
    assert all("made the reader stop" in p["problem"] for p in d["problems"])
    first = desk.finds("How many looms were sold in 2040?")[0]
    assert "4000 looms" in first["text"] and first["page"][0] <= 40 <= first["page"][1]
    assert not any(" 700 looms" in h["text"] for h in desk.finds("looms sold in the year 2007"))


def test_a_page_that_never_ends_is_left_out(desk, broken, monkeypatch):
    monkeypatch.setattr(apart, "SILENT_S", 2)
    broken("readers.PdfReader.page = lambda self, n: time.sleep(999) if n == 3 else real(self, n)")
    d = desk.read("looms.pdf", make_pdf(*PAGES[:5]))
    assert d["state"] == "ready" and [p["page"] for p in d["problems"]] == [3]
    assert "without an end" in d["problems"][0]["problem"]


def test_a_file_that_cannot_even_be_opened_fails_and_the_next_one_is_read(desk, broken):
    broken("""
        real_open = readers.PdfFile
        readers.PdfFile = lambda path, password=None: crash() if os.path.getsize(path) < 1500 else real_open(path, password)
        """)
    bad = desk.read("bad.pdf", make_pdf(["short"]))
    assert bad["state"] == "failed" and "could not be read" in bad["error"] and "new PDF" in bad["error"]
    assert desk.read("good.pdf", make_pdf(*PAGES[:9]))["state"] == "ready"


def test_a_restart_goes_on_from_the_last_page(desk, filing):
    doc = desk.add("filing.pdf", filing.read_bytes())
    desk.worker.submit(doc)
    end = time.monotonic() + 30
    while desk.store.document(desk.wid, doc)["read"] < 60 and time.monotonic() < end:
        time.sleep(0.02)
    desk.worker.stop()                              # what the server does when it is told to go
    d = desk.store.document(desk.wid, doc)
    assert d["state"] == "reading" and 60 <= d["read"] < 504 and not d["error"]
    assert desk.store.db.execute("SELECT starts FROM document").fetchone()[0] == 0
    desk.worker.start()
    assert desk.worker.wait(60)
    d = desk.store.document(desk.wid, doc)
    assert d["state"] == "ready" and d["read"] == 504 and not d["error"]


def test_a_file_that_stops_the_whole_server_is_set_aside(desk):
    doc = desk.add("killer.pdf", make_pdf(*PAGES))
    for _ in range(3):                              # begun, and then the machine was gone
        assert desk.store.begin(doc) <= 3
    desk.worker.start()
    assert desk.worker.wait(20)
    d = desk.store.document(desk.wid, doc)
    assert d["state"] == "failed" and "set aside" in d["error"]
    again = desk.read("killer.pdf", make_pdf(*PAGES))        # uploading it again gives it another chance
    assert again["state"] == "ready"


def test_the_process_is_gone_after_the_worker_stops(desk):
    desk.read("a.pdf", make_pdf(*PAGES[:2]))
    process = desk.worker._reader._process
    assert process.poll() is None
    desk.worker.stop()
    assert process.poll() is not None


def test_a_full_disk_is_not_blamed_on_the_file(library, monkeypatch):
    import sqlite3

    def full(*_):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(Store, "save_passages", full)
    _, wid = library.open()
    d = library.put(wid, "a.pdf", make_pdf(*PAGES[:2]))
    assert d["state"] == "failed" and "Nothing is wrong with the file" in d["error"]


def test_the_same_file_twice_at_the_same_moment_is_one_document(desk, tmp_path, monkeypatch):
    data = make_pdf(*PAGES[:2])
    together = threading.Barrier(4)
    from ipo_setu.knowledge import store as module
    real = module._file_hash

    def hashed(path):
        got = real(path)
        together.wait(5)                            # all four have looked, none has added
        return got
    monkeypatch.setattr(module, "_file_hash", hashed)
    got, errors = [], []

    def add():
        try:
            got.append(desk.add("same.pdf", data))
        except Exception as e:
            errors.append(e)
    threads = [threading.Thread(target=add) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and len(set(got)) == 1
    assert len(desk.store.documents(desk.wid)) == 1 and len(list(desk.store.files.iterdir())) == 1
