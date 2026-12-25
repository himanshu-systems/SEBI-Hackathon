"""Many people at the same moment, while files come and go. What was erased is gone, and nobody ever sees another company's page."""
import json
import os
import random
import re
import sqlite3
import subprocess
import sys
import threading
import time
from collections import Counter

import numpy as np
import pytest

os.environ.setdefault("EMBEDDINGS", "off")

from conftest import make_pdf

from ipo_setu.intake import kept
from ipo_setu.knowledge import chunker, store as S
from ipo_setu.knowledge.readers import Block, Page

pytestmark = pytest.mark.xdist_group("crowd")


def cut(text: str) -> list:
    return list(chunker.passages([Page(1, "page 1", [Block("para", text, False)], "text", "en")]))


def raw(library) -> bytes:
    return b"".join(p.read_bytes() for p in library.store.where.glob("library.db*")).lower()


def test_a_search_never_ends_with_a_page_saved_meanwhile(library, monkeypatch):
    """The numbers of erased passages are given out again: here to another company, in the middle of a search."""
    _, theirs = library.open()
    _, mine = library.open()
    other = library.put(theirs, "theirs.txt", b"The registrar of Borealis is Quillon.")["id"]
    doc = library.put(mine, "mine.txt", b"The registrar of Aurora is Zenith.")["id"]
    number = library.store.db.execute("SELECT id FROM passage WHERE doc=?", (doc,)).fetchone()[0]
    real, swapped = S.rerank, []

    def swap():
        with library.store.db as db:
            db.execute("DELETE FROM words WHERE rowid=?", (number,))
            db.execute("DELETE FROM document WHERE id=?", (doc,))
        library.store.save_passages(other, cut("The registrar of Borealis is Quillon, and this is secret."))
        swapped.append(library.store.db.execute("SELECT doc FROM passage WHERE id=?", (number,)).fetchone()[0])

    def meanwhile(*args, **kw):
        if not swapped:
            t = threading.Thread(target=swap)
            t.start()
            t.join()
        return real(*args, **kw)
    monkeypatch.setattr(S, "rerank", meanwhile)
    hits = library.store.search(mine, "who is the registrar")["hits"]
    assert swapped == [other], "the number was not given out again, so this proves nothing"
    assert [h["text"] for h in hits] == ["The registrar of Aurora is Zenith."]          # as it was when the search began
    assert library.store.search(mine, "who is the registrar")["hits"] == []


def test_what_was_read_from_an_erased_file_is_not_written_back(library, monkeypatch):
    """Reading the figures of a long file takes seconds, and its owner may erase it in that time."""
    _, wid = library.open()
    doc = library.put(wid, "deed.txt", b"The registered office of Zyxwavut Limited is at Plot 14, Nashik. CIN U17110MH2018PLC308212.")["id"]
    library.store.forget(wid, "facts")
    library.store.forget(wid, "found")
    real = kept.reading.read

    def slow(pages):
        got = real(pages)
        assert "U17110MH2018PLC308212" in json.dumps(got), "nothing was read, so this proves nothing"
        library.store.delete(wid, doc)
        return got
    monkeypatch.setattr(kept.reading, "read", slow)
    with pytest.raises(S.NotFound):
        kept.facts(library.store, wid, doc)
    assert library.store.records(wid, "facts") == library.store.records(wid, "found") == []
    assert b"u17110mh2018plc308212" not in raw(library)


def test_a_file_that_arrives_while_everything_is_erased_is_erased_too(library, tmp_path, monkeypatch):
    key, wid = library.open()
    library.put(wid, "a.txt", b"The first file of Zyxwavut.")
    real, late = library.store._delete, []

    def meanwhile(w, d):
        if not late:
            (tmp_path / "late").write_bytes(b"The late file of Zyxwavut.")
            late.append(library.store.add(wid, "late.txt", tmp_path / "late")[0]["id"])
            library.store.save_passages(late[0], cut("The late file of Zyxwavut."))
        return real(w, d)
    monkeypatch.setattr(library.store, "_delete", meanwhile)
    assert library.store.erase_workspace(wid) == 2
    assert list(library.store.files.iterdir()) == [] and b"zyxwavut" not in raw(library)
    assert library.store.db.execute("SELECT count(*) FROM words").fetchone()[0] == 0
    with pytest.raises(S.NotFound):
        library.store.workspace(key)
    with pytest.raises(S.NotFound):
        library.store.change(wid, "review", "x", lambda _: {"company": "Zyxwavut"})


def test_erasing_does_not_wait_for_a_long_read(library):
    """SQLite empties its log only when nobody is in the middle of a query. Reading a long file must not be one long query."""
    _, wid = library.open()
    long = library.put(wid, "long.txt", b"x")["id"]
    library.store.save_pages(long, [Page(n, f"page {n}", [Block("para", f"Line {n} of the report.", False)], "text", "en") for n in range(1, 301)])
    doc = library.put(wid, "short.txt", b"The owner is Zyxwavut.")["id"]
    pages, halfway, go_on = [], threading.Event(), threading.Event()

    def read():
        for p in library.store.pages(long):
            pages.append(p.number)
            if p.number == 120:
                halfway.set()
                go_on.wait(60)
    t = threading.Thread(target=read)
    t.start()
    assert halfway.wait(30)
    began = time.monotonic()
    library.store.delete(wid, doc)
    took = time.monotonic() - began
    gone = b"zyxwavut" not in raw(library)
    go_on.set()
    t.join()
    assert took < 10 and gone, f"it took {took:.1f} s"
    assert pages == list(range(1, 301))
    assert [p.number for p in library.store.pages(long, 40, 75)] == list(range(40, 115))


_ANOTHER = """
import sys, time
from pathlib import Path
from ipo_setu.knowledge.store import Store
where, key, turns = sys.argv[1:]
store = Store(Path(where))
wid = store.workspace(key)
def note(letter):
    with open(where + "/order", "a") as f:
        f.write(letter)
def turn(_):
    note("r")
    time.sleep(0.05)
    return {}
note("w")                                               # from here on it waits
for _ in range(int(turns)):
    store.change(wid, "turn", "reader", turn)
"""


def test_the_reader_gets_its_turn_while_the_server_is_busy(library):
    """Files are read in a process of their own. It has to save what it read, also while the server writes without a pause: left
    to SQLite it got no turn in a whole minute, and the file was given up as unreadable."""
    key, wid = library.open()
    order, go_on = library.store.where / "order", threading.Event()

    def turn(_):
        with order.open("a") as f:
            f.write("s")
        time.sleep(0.05)
        return {}

    def busy(n: int):
        while not go_on.is_set():
            library.store.change(wid, "turn", str(n), turn)
    crowd = [threading.Thread(target=busy, args=(n,)) for n in range(4)]
    [t.start() for t in crowd]
    try:
        subprocess.run([sys.executable, "-c", _ANOTHER, str(library.store.where), key, "10"], check=True, timeout=60)
    finally:
        go_on.set()
        [t.join() for t in crowd]
    turns = re.search("w(.*r)", order.read_text())[1]
    assert turns.count("r") == 10 and len(turns) <= 40, f"10 turns of the reader among {len(turns)}"


def test_an_erase_does_not_stop_everybody_who_writes(library):
    """The log can be emptied once nobody reads from it. Until then the others go on working."""
    _, wid = library.open()
    doc = library.put(wid, "a.txt", b"The owner is Zyxwavut.")["id"]
    kept_file = library.put(wid, "b.txt", b"The registrar is Zenith.")["id"]
    reading, erased, saved = threading.Event(), threading.Event(), []

    def read():
        with library.store._moment():
            library.store.documents(wid)
            reading.set()
            end = time.monotonic() + 20
            while len(saved) < 5 and time.monotonic() < end:
                time.sleep(0.01)

    def erase():
        library.store.delete(wid, doc)
        erased.set()

    def write():
        while not erased.is_set():
            library.store.update(kept_file, category="registrar")
            if not library.store.has(doc):                              # the erase has begun
                saved.append(time.monotonic())
            time.sleep(0.01)
    crowd = [threading.Thread(target=job) for job in (read, erase, write)]
    crowd[0].start()
    assert reading.wait(10)
    [t.start() for t in crowd[1:]]
    [t.join(60) for t in crowd]
    assert len(saved) >= 5 and erased.is_set()
    assert b"zyxwavut" not in raw(library)


def test_vectors_that_come_too_late_belong_to_nobody_else(library):
    """The model works on passages for a while. By the time it is done their numbers may be another file's."""
    _, wid = library.open()
    doc = library.put(wid, "a.txt", b"The registrar is Zenith.")["id"]
    late = [i for i, _ in library.store.missing_vectors(doc, 10)]
    library.store.delete(wid, doc)
    new = library.put(wid, "b.txt", b"The auditors are Rao and Company.")["id"]
    assert late == [i for i, _ in library.store.missing_vectors(new, 10)], "the number was not given out again, so this proves nothing"
    library.store.save_vectors(doc, late, np.ones((len(late), 384), dtype=np.float32) / 384 ** 0.5)
    assert library.store.missing_vectors(new, 10), "it was given the meaning of an erased file"


def test_a_file_cut_anew_is_searched_anew(library):
    """The vectors are kept in memory until the files change, and cutting a file anew leaves as many of them as before."""
    _, wid = library.open()
    doc = library.put(wid, "a.txt", b"The registrar is Zenith.")["id"]

    def give(value):
        ids = [i for i, _ in library.store.missing_vectors(doc, 10)]
        library.store.save_vectors(doc, ids, np.full((len(ids), 384), value, dtype=np.float32) / 384 ** 0.5)
        return library.store._vectors(wid)[2].sum()
    assert give(1.0) > 10
    library.store.replace_passages(doc, cut("The registrar is Zenith, of Mumbai."), chunker.VERSION + 1)
    assert give(-1.0) < -10


def test_a_file_left_behind_by_a_crash_is_erased(library):
    _, wid = library.open()
    doc = library.put(wid, "a.txt", b"The registrar is Zenith.")["id"]
    for name, age in (("0" * 16, 7200), ("1" * 16, 60)):
        (library.store.files / name).write_bytes(b"Zyxwavut")
        os.utime(library.store.files / name, (time.time() - age,) * 2)
    os.utime(library.store.path(doc), (time.time() - 7200,) * 2)
    assert library.store.sweep() == 1
    assert {f.name for f in library.store.files.iterdir()} == {doc, "1" * 16}       # one may just be arriving


# ------------------------------------------------------------------ over HTTP

def test_erasing_everything_includes_uploads_that_never_finished(client):
    me = {"X-Workspace": client.post("/api/workspace").json()["key"]}
    up = client.post("/api/uploads", params={"name": "a.pdf", "size": 100}, headers=me).json()["id"]
    assert client.patch(f"/api/uploads/{up}", params={"at": 0}, content=b"Zyxwavut", headers=me).json()["have"] == 8
    from ipo_setu.routes import common
    assert [p.read_bytes() for p in common.incoming().iterdir()] == [b"Zyxwavut"]
    assert client.delete("/api/workspace", headers=me).json() == {"erasedDocuments": 0}
    assert list(common.incoming().iterdir()) == []
    assert client.patch(f"/api/uploads/{up}", params={"at": 8}, content=b"x", headers=me).status_code == 401


def test_a_file_erased_during_a_request_is_not_a_fault_of_the_server(client, monkeypatch):
    from ipo_setu.routes import common
    me = {"X-Workspace": client.post("/api/workspace").json()["key"]}
    doc = client.post("/api/documents", params={"name": "a.pdf"}, content=make_pdf(["The registrar is Zenith."]), headers=me).json()["document"]["id"]
    assert common.worker().wait(60)
    store = common.library()
    real = type(store).document

    def then_gone(self, wid, d):
        about = real(self, wid, d)
        self.path(d).unlink(missing_ok=True)
        with self.db as db:
            db.execute("DELETE FROM document WHERE id=?", (d,))
        return about
    monkeypatch.setattr(type(store), "document", then_gone)
    got = client.get(f"/api/documents/{doc}/file", headers=me)
    assert got.status_code == 404 and "erased" in got.json()["detail"]


def test_nothing_breaks_and_nothing_leaks_while_files_come_and_go(server):
    """Four companies upload, read, ask and erase at once. Each one's papers name its own secret."""
    import httpx

    from ipo_setu.routes import common
    start, wrong, seen, good = time.monotonic(), [], Counter(), []
    names = ["Aurorix", "Borealon", "Cindrella", "Dravitan"]
    people = {n: {"X-Workspace": server.post("/api/workspace").json()["key"]} for n in names}
    papers: dict[str, list[str]] = {n: [] for n in names}
    blank = server.get("/api/blank").json()

    def enough() -> bool:                                               # so the test says as much on a slow machine
        return len(seen) == 11 and min(seen.values()) >= 3 and len(good) > 100

    def going() -> bool:
        return time.monotonic() < start + (9 if enough() else 150)

    def check(who: str, got: httpx.Response, *fine: int) -> httpx.Response:
        said = got.content if got.headers["content-type"] == "application/octet-stream" else got.text.encode()
        seen[got.request.method, re.sub("[0-9a-f]{16}", "*", got.request.url.path)] += 1
        good.extend([1] * got.is_success)
        if got.status_code not in fine:
            wrong.append(f"{got.request.method} {got.request.url.path}: {got.status_code} {got.text[:200]}")
        wrong.extend(f"{who} was shown {n} by {got.request.url.path}" for n in names if n != who and n.encode() in said)
        return got

    def owner(who: str, dice: random.Random):
        with httpx.Client(base_url=server.base_url, headers=people[who], trust_env=False, timeout=60) as c:
            n = 0
            while going():
                n += 1
                text = make_pdf([f"The registrar of {who} Limited is {who} Registry number {n}."], [f"The rent of {who} is Rs. {n},500 a month."])
                papers[who].append(check(who, c.post("/api/documents", params={"name": f"{who}-{n}.pdf"}, content=text), 201).json()["document"]["id"])
                time.sleep(dice.random() * 0.2)
                if len(papers[who]) > 2:
                    check(who, c.delete(f"/api/documents/{papers[who].pop(dice.randrange(len(papers[who])))}"), 200)

    def reader(who: str, dice: random.Random):
        with httpx.Client(base_url=server.base_url, headers=people[who], trust_env=False, timeout=60) as c:
            while going():
                doc = dice.choice(papers[who] or ["0" * 16])
                what = dice.randrange(9)
                if what == 0:
                    check(who, c.get("/api/documents"), 200)
                elif what == 1:
                    check(who, c.get(f"/api/documents/{doc}"), 200, 404)
                elif what == 2:
                    check(who, c.get(f"/api/documents/{doc}/file"), 200, 404)
                elif what == 3:
                    check(who, c.get(f"/api/documents/{doc}/pages/2"), 200, 404)
                elif what == 4 and dice.random() < 0.2:                 # a process of its own each time
                    check(who, c.get(f"/api/documents/{doc}/pages/1/image", params={"quote": "The registrar"}), 200, 404)
                elif what == 5:
                    check(who, c.get(f"/api/documents/{doc}/facts"), 200, 404, 409)
                elif what == 6:
                    check(who, c.post("/api/facts/compare", json={"issuer": blank}), 200)
                elif what == 7:
                    check(who, c.post("/api/search", json={"question": "who is the registrar"}), 200)
                else:
                    check(who, c.post("/api/ask", json={"question": "What is the monthly rent?", "write": False}), 200)
    crowd = [threading.Thread(target=job, args=(n, random.Random(f"{n}{i}"))) for n in names for i, job in enumerate((owner, reader, reader))]
    [t.start() for t in crowd]
    [t.join() for t in crowd]
    assert wrong == [] and enough()
    assert common.worker().wait(60)
    for n in names:                                                     # and what stayed is all there
        found = server.post("/api/search", json={"question": "who is the registrar", "k": 40}, headers=people[n]).json()["hits"]
        assert {h["doc"] for h in found} == set(papers[n]) and papers[n]
        assert server.delete("/api/workspace", headers=people[n]).json() == {"erasedDocuments": len(papers[n])}
    where = common.library().where
    assert list((where / "files").iterdir()) == []
    left = sqlite3.connect(where / "library.db")
    tables = ("document", "page", "passage", "words", "short", "record")
    assert [left.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables] == [0] * 6         # noqa: S608  (names from the line above)
