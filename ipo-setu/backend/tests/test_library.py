"""Uploads: every page accounted for, nothing leaked, nothing lost."""
import io
import os
import re
import threading
import time
import zipfile

import pytest

os.environ.setdefault("EMBEDDINGS", "off")      # these tests are about reading, not ranking

from ipo_setu.knowledge import jobs, ocr
from ipo_setu.knowledge.readers import Page
from ipo_setu.knowledge.store import NotFound, Store


def _docx(*paragraphs, table=()):
    import docx
    d = docx.Document()
    for style, text in paragraphs:
        d.add_paragraph(text, style=style)
    if table:
        t = d.add_table(rows=0, cols=len(table[0]))
        for row in table:
            for cell, text in zip(t.add_row().cells, row):
                cell.text = text
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def _xlsx(sheets):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for r in rows:
            ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ------------------------------------------------------------------ large files

def test_every_page_of_a_504_page_filing_is_accounted_for(library, filing):
    _, wid = library.open()
    doc = library.put(wid, filing.name, filing)
    assert doc["state"] == "ready" and doc["pages"] == 504 and doc["read"] == 504
    # two pages are scans. They are read when OCR is installed and reported when it is not
    if ocr.available():
        assert doc["methods"].get("ocr") == 2 and doc["coverage"] == 1.0
    else:
        assert doc["unread"] == 2 and [p["page"] for p in doc["problems"] if p["unread"]] == [238, 239]
    # a figure from page 200, far beyond the 60,000 characters the first version stopped at
    hits = library.store.search(wid, "restated revenue from operations 10,064.84")["hits"]
    assert any("10,064.84" in h["text"] for h in hits)


def test_reading_resumes_where_it_stopped(library, filing, monkeypatch):
    _, wid = library.open()
    path = library.store.where / "copy"
    path.write_bytes(filing.read_bytes())
    doc, _ = library.store.add(wid, filing.name, path)
    real, saved = Store.save_pages, []

    def dies_after_100(self, d, pages):
        real(self, d, pages)
        saved.extend(p.number for p in pages)
        if len(saved) > 100:
            raise SystemExit("power cut")
    monkeypatch.setattr(Store, "save_pages", dies_after_100)
    with pytest.raises(SystemExit):
        jobs.process(library.store, doc["id"])
    monkeypatch.setattr(Store, "save_pages", real)
    before = library.store.document(wid, doc["id"])
    assert before["state"] == "reading" and 100 < before["read"] < 200

    again = Store(library.store.where)              # a new process opens the same folder
    read = []
    monkeypatch.setattr(Store, "save_pages", lambda self, d, pages: (read.extend(p.number for p in pages),
                                                                    real(self, d, pages)))
    worker = jobs.Worker(again)
    worker.start()
    assert worker.wait(60)
    assert again.document(wid, doc["id"])["read"] == 504
    assert not set(read) & set(saved), "pages already read were read again"


def test_waiting_for_the_reader_ends_when_it_stands_still_not_when_it_is_slow(library, monkeypatch):
    """On a busy machine a large file takes minutes. A fixed limit would call that a fault."""
    _, wid = library.open()
    pages, go_on = 12, threading.Event()

    def slowly(store, doc, stop=None):
        for n in range(1, pages + 1):
            if n > 6:
                go_on.wait(20)
            time.sleep(0.15)
            store.save_pages(doc, [Page(n, f"page {n}")])
        store.update(doc, state="ready")
    monkeypatch.setattr(jobs, "process", slowly)
    path = library.store.where / "copy"
    path.write_bytes(b"slow")
    doc, _ = library.store.add(wid, "slow.txt", path)
    library.worker.submit(doc["id"])
    started = time.monotonic()
    assert library.worker.wait(0.6) is False                    # six pages arrive one after another, then nothing moves
    assert time.monotonic() - started > 0.9, "it gave up while pages were still coming in"
    go_on.set()
    assert library.worker.wait(5) is True


def test_searching_while_a_file_is_being_read(library, filing):
    _, wid = library.open()
    library.put(wid, "note.txt", "The promoter pledged 1,20,000 shares to Axis Bank.".encode())
    path = library.store.where / "copy"
    path.write_bytes(filing.read_bytes())
    doc, _ = library.store.add(wid, filing.name, path)
    library.worker.submit(doc["id"])
    errors, answers = [], []

    def ask():
        try:
            for _ in range(15):
                answers.append(library.store.search(wid, "pledged shares Axis Bank")["hits"][0]["name"])
        except Exception as e:
            errors.append(e)
    threads = [threading.Thread(target=ask) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and len(answers) == 90
    assert library.worker.wait(60)


# ------------------------------------------------------------------ privacy

def test_one_company_cannot_reach_another(library):
    key_a, a = library.open()
    key_b, b = library.open()
    doc = library.put(a, "board.txt", b"Aurora Mills will buy a loom for Rs 4.20 crore.")
    assert library.store.search(a, "loom purchase Aurora")["hits"]
    assert library.store.search(b, "loom purchase Aurora")["hits"] == []
    for call in (lambda: library.store.document(b, doc["id"]), lambda: library.store.page(b, doc["id"], 1),
                 lambda: library.store.delete(b, doc["id"]), lambda: library.store.workspace(key_a[:-1] + "x"),
                 lambda: library.store.workspace(""), lambda: library.store.workspace(None)):
        with pytest.raises(NotFound):
            call()
    raw = b"".join(p.read_bytes() for p in library.store.where.glob("library.db*"))
    assert key_a.encode() not in raw and key_b.encode() not in raw, "a workspace key is stored in the clear"


def test_erasing_really_erases(library):
    key, wid = library.open()
    doc = library.put(wid, "secret.txt", b"Zyxwavut Limited owes Rs 9.87 crore to its promoter.")
    file = library.store.path(doc["id"])
    assert file.exists()
    library.store.erase_workspace(wid)
    assert not file.exists()
    raw = b"".join(p.read_bytes() for p in library.store.where.glob("library.db*")).lower()
    assert b"zyxwavut" not in raw, "deleted text is still in the database file"
    with pytest.raises(NotFound):
        library.store.workspace(key)


def test_the_same_file_twice_is_one_document(library):
    _, wid = library.open()
    first = library.put(wid, "a.txt", b"Same content here.")
    second = library.put(wid, "b.txt", b"Same content here.")
    assert first["id"] == second["id"] and len(library.store.documents(wid)) == 1


# ------------------------------------------------------------------ formats

def test_word_file_with_a_table(library):
    _, wid = library.open()
    doc = library.put(wid, "resolution.docx", _docx(
        ("Heading 1", "Objects of the Issue"), ("Normal", "The Board resolved to raise fresh capital."),
        table=[("Object", "Amount (₹ lakh)"), ("Plant and machinery", "1,240.50"), ("Working capital", "860.00")]))
    assert doc["state"] == "ready", doc["error"]
    text = library.store.page(wid, doc["id"], 1).text
    assert "Plant and machinery | 1,240.50" in text and "Objects of the Issue" in text


def test_a_large_spreadsheet_keeps_its_column_names(library):
    _, wid = library.open()
    rows = [["Invoice", "Customer", "State", "Amount"]] + [
        [f"INV-{i:05d}", f"Customer {i % 37}", "Gujarat" if i % 3 else "Kerala", i * 10.5] for i in range(1, 5001)]
    doc = library.put(wid, "sales.xlsx", _xlsx({"Sales": rows, "Notes": [["Prepared by", "Accounts"]]}))
    assert doc["state"] == "ready" and doc["pages"] > 80
    last = library.store.page(wid, doc["id"], doc["pages"] - 1)
    assert last.blocks[0].text == "Invoice | Customer | State | Amount" and "INV-05000" in last.text
    assert last.label.startswith("Sales rows") and last.label.endswith("5001")


def test_older_encodings_and_csv(library):
    _, wid = library.open()
    a = library.put(wid, "old.csv", "Party;Amount\r\nCafé Développement;1.200,50\r\n".encode("cp1252"))
    b = library.put(wid, "utf16.txt", "Registered office: Ahmedabad".encode("utf-16"))
    assert "Café Développement | 1.200,50" in library.store.page(wid, a["id"], 1).text
    assert "Ahmedabad" in library.store.page(wid, b["id"], 1).text


def test_html_drops_scripts_and_keeps_tables(library):
    _, wid = library.open()
    doc = library.put(wid, "page.html", b"<!doctype html><html><head><title>x</title></head><body><script>steal()"
                                        b"</script><h2>Litigation</h2><p>No criminal proceedings.</p><table><tr>"
                                        b"<th>Case</th><th>Amount</th></tr><tr><td>GST</td><td>14.2</td></tr></table>")
    text = library.store.page(wid, doc["id"], 1).text
    assert "steal" not in text and "Case | Amount" in text and "GST | 14.2" in text


def test_indian_language_documents_are_found_from_english_and_back(library):
    _, wid = library.open()
    library.put(wid, "land.txt", "જમીનનો ભાડા કરાર: કંપનીએ ફેક્ટરી માટે 11 વર્ષનો ભાડા કરાર કર્યો છે. માસિક ભાડું રૂ. 1,85,000 છે.".encode())
    library.put(wid, "hindi.txt", "प्रमोटर ने बैंक से ऋण लिया है और शेयर गिरवी रखे हैं।".encode())
    assert library.store.search(wid, "promoter loan from bank")["hits"][0]["name"] == "hindi.txt"
    assert library.store.search(wid, "फैक्ट्री का किराया")["hits"][0]["name"] == "land.txt"


@pytest.mark.skipif(not ocr.available(), reason="no OCR engine on this machine")
def test_a_photographed_certificate_is_read(library):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1400, 420), "white")
    font = ImageFont.load_default(54)
    ImageDraw.Draw(img).multiline_text((50, 60), "CERTIFICATE OF INCORPORATION\nCorporate Identity Number\n"
                                                 "U17299GJ2015PTC084321", "black", font=font, spacing=26)
    out = io.BytesIO()
    img.save(out, "PNG")
    _, wid = library.open()
    doc = library.put(wid, "photo.png", out.getvalue())
    page = library.store.page(wid, doc["id"], 1)
    assert page.method == "ocr" and "INCORPORATION" in page.text and "U17299GJ2015PTC084321" in page.text


# ------------------------------------------------------------------ files that must be refused, politely

def _bomb():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * (700 * 1024 * 1024))
    return out.getvalue()


@pytest.mark.parametrize("name,data,say", [
    ("empty.pdf", b"", "empty"),
    ("really-a-program.pdf", b"MZ\x90\x00\x03\x00\x00\x00", "not supported"),
    ("cut.pdf", b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog", ""),
    ("old.doc", b"\xd0\xcf\x11\xe0" + b"\x00" * 600, "old-format"),
    ("photos.zip", None, "archive"),
    ("bomb.docx", "bomb", "unreasonable size"),
])
def test_bad_files_fail_with_a_reason(library, name, data, say):
    if data is None:
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("a.txt", "x")
        data = out.getvalue()
    elif data == "bomb":
        data = _bomb()
    _, wid = library.open()
    doc = library.put(wid, name, data)
    assert doc["state"] == "failed" and say in doc["error"]
    assert not re.search(r"Traceback|/home/|\.py\b", doc["error"])


def test_document_ids_cannot_walk_the_disk(library):
    for bad in ("../library.db", "..", "a" * 15, "A" * 16, "0" * 17):
        with pytest.raises(NotFound):
            library.store.path(bad)
