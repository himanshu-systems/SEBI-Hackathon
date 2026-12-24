"""Files that crash the reader, hang it or outlive a restart. The server and everybody else's files carry on."""
import os
import threading
import time

import pytest

os.environ.setdefault("EMBEDDINGS", "off")

from conftest import make_pdf

from ipo_setu.knowledge import apart, jobs
from ipo_setu.knowledge.store import Store

PAGES = [[f"Chapter {n}", f"The company sold {n}00 looms in Rajkot in the year {2000 + n}."] for n in range(1, 41)]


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


def test_a_file_that_wants_all_the_memory_is_refused_and_the_next_one_is_read(desk, broken):
    broken("""
        def hog(self, n):
            if self._pdf.count == 5:
                self.hog = bytearray(12 << 30)
            return real(self, n)
        readers.PdfReader.page = hog
        """)
    bad = desk.read("hog.pdf", make_pdf(*PAGES[:5]))
    assert bad["state"] == "failed" and "more memory than one file may use" in bad["error"]
    assert desk.read("good.pdf", make_pdf(*PAGES[:9]))["state"] == "ready"


def test_a_crash_while_reading_the_facts_leaves_the_file_searchable(desk, broken):
    from ipo_setu.intake import kept
    broken("""
        from ipo_setu.intake import reading
        reading.read = lambda pages: crash()
        """)
    d = desk.read("looms.pdf", make_pdf(*PAGES[:9]))
    assert d["state"] == "ready" and not d["error"] and desk.finds("looms sold in the year 2007")
    got = kept.facts(desk.store, desk.wid, d["id"])          # and the server does not try it itself
    assert got["facts"] == [] and "could not be read automatically" in got["problem"]
    assert kept.readings(desk.store, desk.wid)[0]["facts"] == []


def test_facts_interrupted_once_are_read_the_second_time(desk, broken, tmp_path):
    from ipo_setu.intake import kept
    broken(f"""
        from ipo_setu.intake import reading
        whole, once = reading.read, {str(tmp_path / "once")!r}
        def read(pages):
            if not os.path.exists(once):
                open(once, "w").close()
                crash()
            return whole(pages)
        reading.read = read
        """)
    d = desk.read("shares.pdf", make_pdf(["STATEMENT OF PROFIT AND LOSS (Rs. in lakhs)", "The authorised share capital of the Company is Rs. 15,00,00,000 divided into",
                                          "1,50,00,000 Equity Shares of Rs. 10 each."]))
    got = kept.facts(desk.store, desk.wid, d["id"])
    assert (tmp_path / "once").exists() and not got.get("problem") and any(f["kind"] == "capital" for f in got["facts"])


def test_facts_still_being_read_are_not_read_a_second_time(library, monkeypatch):
    from ipo_setu.intake import kept, reading
    _, wid = library.open()
    d = library.put(wid, "a.pdf", make_pdf(*PAGES[:2]))
    library.store.change(wid, "facts", d["id"], lambda _: {"version": kept.VERSION, "begun": time.time(), "tries": 1, "facts": [], "statements": {}})
    monkeypatch.setattr(reading, "read", lambda pages: pytest.fail("read twice at once"))
    with pytest.raises(kept.NotReadYet, match="still being read"):
        kept.facts(library.store, wid, d["id"])
    assert kept.readings(library.store, wid) == []           # left out of a comparison, not an error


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
