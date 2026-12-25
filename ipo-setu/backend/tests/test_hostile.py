"""Damaged, misnamed and hostile files, each read as the server reads it: in the second process, one after another."""
import io
import os
import resource
import zipfile

import pytest

os.environ.setdefault("EMBEDDINGS", "off")

import hostile

from ipo_setu.knowledge import jobs
from ipo_setu.knowledge.store import Store

pytestmark = pytest.mark.xdist_group("hostile")


@pytest.fixture(scope="module")
def read(tmp_path_factory):
    """name -> (what the library says of the file, its text). One process reads them all, so a file that spoils it fails the next ones too."""
    folder = tmp_path_factory.mktemp("hostile")
    store = Store(folder / "library")
    worker = jobs.Worker(store, separate=True)
    wid = store.workspace(store.open_workspace())
    out = {}
    for name, (build, _) in hostile.FILES.items():
        path = folder / "upload"
        path.write_bytes(build())
        doc = store.add(wid, name, path)[0]["id"]
        worker.submit(doc)
        came_back = worker.wait(150)         # one of them takes 15 seconds on an idle machine
        out[name] = (store.document(wid, doc) | {"came_back": came_back}, "\n".join(p.text for p in store.pages(doc)))
    worker.stop()
    return out


@pytest.mark.parametrize("name", hostile.FILES)
def test_a_file_like_this_is_read_or_refused_with_a_reason(read, name):
    about, text = read[name]
    want = hostile.FILES[name][1]
    assert about["came_back"], "the reader did not come back"
    said = " ".join([about["error"] or "", *(p["problem"] for p in about["problems"])])
    assert not hostile.private(said + text), "it shows something of this machine"
    if about["state"] == "failed":
        assert want != "read" and len(about["error"]) > 30 and (want in about["error"]), about["error"]
    else:
        assert about["state"] == "ready" and want in ("read", ""), "it should have been refused"
        assert text.strip() or about["problems"], "an empty file passed for a read one"
        assert want != "read" or any(word in text for word in ("85,000", "85000", "Rent", "rent"))


def test_none_of_them_took_much_memory(read):
    """One of them once took 13 GB, for a table that claims to have a billion columns."""
    most = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    assert most < 900, f"{most:.0f} MB"


def test_one_damaged_page_leaves_the_others(library):
    page = [hostile._page(contents=b"%d 0 R" % n) for n in (4, 6, 8)]
    said = [hostile._stream(hostile._TEXT.replace(b"85,000", amount)) for amount in (b"11,000", b"22,000", b"33,000")]
    data = hostile.pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count 3 /Kids [3 0 R 5 0 R 7 0 R] >>",
                        page[0], said[0], b"<< /Type /Nothing >>", said[1], page[2], said[2]]).replace(b"/F1 5 0 R", b"/F1 9 0 R")
    _, wid = library.open()
    d = library.put(wid, "rent.pdf", data)
    text = "\n".join(p.text for p in library.store.pages(d["id"]))
    assert d["state"] == "ready" and "11,000" in text and "33,000" in text and "22,000" not in text
    assert [p["page"] for p in d["problems"]] == [2] and "damaged" in d["problems"][0]["problem"]


def test_one_damaged_sheet_leaves_the_others(library):
    import openpyxl
    book = openpyxl.Workbook()
    book.active.title = "Rent"
    book.active.append(["Rent", 11000])
    for name, amount in (("Power", 22000), ("Wages", 33000)):
        book.create_sheet(name).append([name, amount])
    whole, cut = io.BytesIO(), io.BytesIO()
    book.save(whole)
    with zipfile.ZipFile(whole) as z, zipfile.ZipFile(cut, "w") as out:
        for n in z.namelist():
            out.writestr(n, z.read(n)[:-60] if n.endswith("sheet2.xml") else z.read(n))
    _, wid = library.open()
    d = library.put(wid, "costs.xlsx", cut.getvalue())
    text = "\n".join(p.text for p in library.store.pages(d["id"]))
    assert d["state"] == "ready" and "11000" in text and "33000" in text
    assert len(d["problems"]) == 1 and "damaged" in d["problems"][0]["problem"]


def test_a_file_longer_than_the_limit_says_where_reading_stopped(library, monkeypatch):
    monkeypatch.setattr(jobs, "MAX_PAGES", 3)
    _, wid = library.open()
    d = library.put(wid, "long.txt", "\n\n".join(f"Paragraph {n}. " + "The lease of the shed runs on. " * 100 for n in range(12)).encode())
    assert d["state"] == "ready" and d["pages"] == 4 and d["unread"] == 1
    assert "first 3 parts" in d["problems"][0]["problem"]
    exact = library.put(wid, "short.txt", b"The lease runs on.")
    assert exact["unread"] == 0


def test_a_sheet_of_thousands_of_empty_columns_is_not_padded(library):
    _, wid = library.open()
    d = library.put(wid, "wide.xlsx", hostile.FILES["sixteen-thousand-columns.xlsx"][0]())
    text = next(iter(library.store.pages(d["id"]))).text
    assert len(text) < 200 and "Rent" in text and "85000" in text
