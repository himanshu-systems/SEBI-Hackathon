"""Scanned pages: a misread digit must never pass for a printed one.

The scans are made from pages of a real filing, so its text layer says what is truly printed.
"""
import re

import papers
import pytest
from papers import scanned

from ipo_setu.intake import reading, statements
from ipo_setu.knowledge import grid, ocr
from ipo_setu.knowledge.pdftext import Char
from ipo_setu.knowledge.readers import Page, open_document

pytestmark = pytest.mark.skipif(not ocr.available(), reason="no OCR engine on this machine")
STATEMENTS = (311, 313)             # the balance sheet and the profit and loss account


def _figures(pages) -> dict:
    return {(f["field"], f["period"]): f for f in reading.read(pages)["facts"] if f["kind"] == "financials" and isinstance(f["value"], (int, float))}


@pytest.fixture(scope="module")
def printed(filing):
    """What the text layer of these pages says."""
    with open_document(filing) as r:
        got = {k: f["value"] for k, f in _figures([r.page(n) for n in STATEMENTS]).items()}
    assert len(got) >= 50, "there must be something to compare with"
    return got


def _against(path, printed) -> tuple[float, dict]:
    """The share of the printed figures read right and without a doubt, and those read wrong without a word about it."""
    with open_document(path) as r:
        got = {k: f for k, f in _figures(list(r.pages())).items() if not f.get("unsure")}
    wrong = {k: (f["shown"], printed.get(k)) for k, f in got.items() if abs(f["value"] - printed.get(k, 1e9)) > 0.00051}
    return sum(k in got and k not in wrong for k in printed) / len(printed), wrong


@pytest.mark.parametrize("dpi,least", [(200, 0.92), (150, 0.92)])
def test_figures_of_a_scanned_statement(filing, printed, tmp_path, dpi, least):
    right, wrong = _against(scanned(filing, STATEMENTS, dpi, tmp_path / "scan.pdf"), printed)
    assert wrong == {}, "misread figures that nothing warns about"
    assert right >= least


@pytest.mark.parametrize("turn", [90, 180, 270, 2.5, -4])
def test_a_scan_lying_any_way_in_the_scanner(filing, printed, tmp_path, turn):
    right, wrong = _against(scanned(filing, STATEMENTS, 200, tmp_path / "scan.pdf", turn), printed)
    assert wrong == {}, "misread figures that nothing warns about"
    assert right >= 0.92


@pytest.mark.parametrize("language", sorted(p.stem for p in papers.SCANS.glob("*.png")))
def test_a_scan_in_an_indian_language(language):
    if language not in ocr.languages():
        pytest.skip(f"the engine has not been given {language}")
    from PIL import Image
    want = papers.printed_in(language)
    upside_down = language in ("ta", "or")
    with Image.open(papers.SCANS / f"{language}.png") as im:
        page = papers.office(im.convert("L"), 150, 3)
    got, hints = ocr.read_scan(page.transpose(3) if upside_down else page)
    text = re.sub("[\u200b-\u200d]", "", got.text)
    values = text.replace(",", "")
    assert language in hints or {language, hints[-1]} <= {"hi", "mr", "gu"}, "read in the wrong language"
    figures = [f for line in want["lines"] for f in re.findall(r"\d[\d,]+", line)] + [f for row in want["rows"] for f in row[1:]]
    words = [w for line in want["lines"] for w in re.findall(r"[^\d\s,.\u0964]+", line)]
    assert len(figures) == 28 and sum(f.replace(",", "") in values for f in figures) >= 25
    assert sum(re.sub("[\u200b-\u200d]", "", w) in text for w in words) >= 0.55 * len(words)
    assert sum(" | ".join(row[1:]).replace(",", "") in values for row in want["rows"]) >= 5, "the figures of a row have to stay together"


@pytest.mark.parametrize("page,captions", [(238, {"FORMAL", "TROUSER", "CASUAL", "DENIM", "JEAN", "BLAZER", "BOMBER", "JACKET"}),
                                           (239, {"WEAR", "DENIM", "TROUSER", "JEGGINGS", "FORMAL", "TROUSERS", "BOMBER", "JACKET"})])
def test_photographs_are_not_read_as_letters(filing, page, captions):
    """A catalogue page: people in clothes, with a caption under each."""
    with open_document(filing) as r:
        got = r.page(page)
    words = got.text.split()
    known = captions | {"MEN'S", "WOMEN'S", "WEAR", "BOTTOM", "TOP", "SHIRT", "T-SHIRT", "3PC", "SUIT", "BUSINESS", "FORMALS", "SWEATSHIRT", "FROMAL", str(page), "|"}
    assert got.method == "ocr" and len(captions & set(words)) >= 0.7 * len(captions)
    assert sum(w in known for w in words) >= 0.85 * len(words), [w for w in words if w not in known]


def test_a_heading_on_a_dark_ground_is_read():
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default(34)
    img = Image.new("L", (1654, 2339), 255)
    d = ImageDraw.Draw(img)
    for x, y, ground, ink, text in [(100, 200, 40, 255, "Particulars"), (900, 200, 40, 255, "March 2025"), (100, 280, 190, 0, "Assets"), (900, 280, 190, 0, "Rs. in lakhs"),
                                    (100, 360, 255, 0, "Inventories"), (900, 360, 255, 0, "1,240.55")]:
        d.rectangle((x, y, x + 780, y + 78), fill=ground)
        d.text((x + 24, y + 18), text, ink, font=font)
    text = ocr.read_scan(img)[0].text
    assert "Particulars" in text and "March 2025" in text and "Assets" in text and "1,240.55" in text


LINES = ["The Company was incorporated at Pune in the year 2007.", "Its registered office is at Plot 14, Ambad, Nashik.", "It sells woven cloth to 212 customers in nine States.",
         "Revenue was Rs. 1,240.55 lakh in the year 2025.", "The promoters hold 88.20 per cent of the shares."]


def _typed(title: str = "", size: int = 0, ink: int = 0, ground: int = 255, heavy: int = 0, top: int = 520):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("L", (1654, 2339), 255)
    d = ImageDraw.Draw(img)
    if title:
        d.rectangle((100, 160, 1580, 160 + 2 * size), fill=ground)
        d.text((130, 160 + size * 0.4), title, ink, font=ImageFont.load_default(size), stroke_width=heavy, stroke_fill=ink)
    for i, line in enumerate(LINES * 2):
        d.text((160, top + 60 * i), line, 0, font=ImageFont.load_default(32))
    return img


@pytest.mark.parametrize("ink,ground", [(255, 50), (0, 255), (0, 170)])
@pytest.mark.parametrize("size,heavy", [(66, 0), (66, 2), (100, 0), (100, 4), (133, 5)])
def test_a_large_title_in_any_colour(ink, ground, size, heavy):
    """A thick black letter was once taken for a dark band, and the strokes of a white one for the borders of cells."""
    text = ocr.read_scan(_typed("NOTICE 2025", size, ink, ground, heavy))[0].text
    assert "NOTICE 2025" in text and all(line in text for line in LINES), text[:200]


@pytest.mark.parametrize("around", ["a dark frame", "a dark table", "a dark margin", "half a dark cover"])
def test_paper_inside_something_dark_stays_paper(around):
    from PIL import Image, ImageDraw
    img = _typed(top=300)
    if around == "a dark frame":
        ImageDraw.Draw(img).rectangle((40, 40, 1614, 2299), outline=30, width=28)
    elif around == "half a dark cover":
        ImageDraw.Draw(img).rectangle((0, 1100, 1654, 2339), fill=40)
    elif around == "a dark margin":
        ImageDraw.Draw(img).rectangle((0, 0, 110, 2339), fill=60)
    else:
        table = Image.new("L", (1900, 2650), 45)
        table.paste(img, (120, 150))
        img = table
    got = ocr.read_scan(img)[0]
    assert all(line in got.text for line in LINES), got.text[:300]
    assert len(got.text) < 1.1 * len("\n".join(LINES * 2)), "the dark part is read as letters"


def test_a_scan_too_coarse_to_trust_says_so(filing, tmp_path):
    with open_document(scanned(filing, (311,), 60, tmp_path / "fax.pdf")) as r:
        page = r.page(1)
    assert page.problem and ("too coarse" in page.problem or "low confidence" in page.problem or "unclear" in page.problem)


@pytest.mark.parametrize("read,printed_", [("9.717.82", "9,717.82"), ("9,717,82", "9,717.82"), ("(1.234.50)", "(1,234.50)"), ("64.96.430", "64,96,430"), ("1.00.72.581", "1,00,72,581"),
                                           ("Rs.12.500.00", "Rs.12,500.00"), ("9.717", "9.717"), ("9,717.82", "9,717.82"), ("31.12.2025", "31.12.2025"), ("3.2.1", "3.2.1"),
                                           ("11.10", "11.10"), ("1,00,72,581", "1,00,72,581"), ("12.08.25", "12.08.25"), ("1.234.567.8901", "1.234.567.8901")])
def test_a_comma_read_as_a_point(read, printed_):
    assert ocr._parse(["\t".join(["5", "1", "1", "1", "1", "1", "10", "10", "90", "20", "91", read])]).words[0][4] == printed_


@pytest.mark.parametrize("name,field", [
    ("I Revenue from Operations", "revenueFromOperationsMn"), ("I Revenue from Operations —", "revenueFromOperationsMn"), ("| Revenue from operations", "revenueFromOperationsMn"),
    ("I] Other Income", "otherIncomeMn"), ("ll, Total Income (I+I1)", "totalIncomeMn"), ("Ill, Total Income (I+II)", "totalIncomeMn"), ("II Total Income (I+tI)", "totalIncomeMn"),
    ("ill Total Income (I+)", "totalIncomeMn"), ("III Total Income (I+11)", "totalIncomeMn"), ("VII Profit Before Tax (V-Vl)", "pbtMn"), ("IX. Profit / (Loss) for the Year (Vil-Vill)", "patMn"),
    ("Income", None), ("Total Income Tax", None), ("Illegal Total Income", None), ("(e) Finance costs", "financeCostsMn"), ("Profit Before Exceptional Items and Taxes (III-IV)", None)])
def test_the_name_of_a_row_survives_its_misread_numbering(name, field):
    assert (statements.field_of(name) or (None,))[0] == field


def _statement(notes: list[str]) -> Page:
    """A table with drawn borders and a column of annexure numbers, as a scan gives it."""
    rows = [["Particulars", "Ann exur e No.", "March 31, 2025", "March 31, 2024"], ["I Revenue from Operations", notes[0], "10,064.84", "6,070.89."],
            ["II Other Income", notes[1], "0.37", "0.07"], ["III Total Income (I+II)", "", "10,065.21", "6,070.96"], ["Total expenses", notes[2], "8,628.28", "5,519.67"],
            ["Note: read this with the accounting policies"]]
    cells = [[i, j, i + 1, j + 1 if len(r) > 1 else 4, t] for i, r in enumerate(rows) for j, t in enumerate(r) if t]
    return Page(1, "page 1", [], "ocr", layout=[[60.0, [[60.0, 500.0, "Restated Statement of Profit and Loss (₹ in lakhs)"]]], [90.0, {"rows": 6, "cols": 4, "cells": cells}]])


@pytest.mark.parametrize("notes", [["II.1", "II.2", "II.7"], ["W.1", "W.2", "7"], ["lee", "1.2", "I-11"], ["Wd", "i.2", "Il.7"], ["—", "Wi", "W.7"]])
def test_misread_note_numbers_are_neither_names_nor_figures(notes):
    got = {(f["field"], f["period"]): f["value"] for f in reading.read([_statement(notes)])["facts"]}
    assert got == {("revenueFromOperationsMn", "FY2025"): 1006.484, ("revenueFromOperationsMn", "FY2024"): 607.089,      # a spot after a figure is no second point
                   ("otherIncomeMn", "FY2025"): 0.037, ("otherIncomeMn", "FY2024"): 0.007, ("totalIncomeMn", "FY2025"): 1006.521, ("totalIncomeMn", "FY2024"): 607.096}


def test_a_line_the_scanner_lost_does_not_join_the_last_figures_to_the_note():
    """The line under the last row is too faint. The upright lines still stop there."""
    names = ["Basic", "Diluted", "Note: read this with the policies"]
    across = [(100, 50, 410), (120, 50, 410), (160, 50, 410)]
    down = [(50, 100, 160), (410, 100, 160), (250, 100, 140), (330, 100, 140)]
    words = [("Basic", 55, 110), ("11.89", 260, 110), ("8.90", 340, 110), ("Diluted", 55, 130), ("12.00", 260, 130), ("8.99", 340, 130), (names[2], 55, 150)]
    chars = [Char(t, x, x + 5 * len(t), y + 3, 10, False) for t, x, y in words]
    for lines in (across, [*across, (140, 50, 410)], [*across, (140, 50, 250)]):
        (g,), _ = grid.find(chars, lines, down, ocr._joined)
        assert [[c.text for c in r if c.text] for r in g.lines()] == [["Basic", "11.89", "8.90"], ["Diluted", "12.00", "8.99"], [names[2]]], lines


def test_cells_that_are_joined_on_purpose_stay_joined():
    """A heading over two columns, and a name beside two rows: no line is missing there."""
    across = [(100, 50, 350), (120, 150, 350), (140, 50, 350), (160, 150, 350), (180, 50, 350)]
    down = [(50, 100, 180), (350, 100, 180), (150, 100, 180), (250, 120, 180)]
    words = [("Name", 60, 120), ("Shares", 160, 110), ("before", 160, 130), ("after", 260, 130), ("Asha", 60, 160), ("10", 160, 150), ("20", 260, 150), ("30", 160, 170), ("40", 260, 170)]
    (g,), _ = grid.find([Char(t, x, x + 5 * len(t), y + 3, 10, False) for t, x, y in words], across, down, ocr._joined)
    assert {(c.row, c.col, c.row_end, c.col_end): c.text for c in g.cells} == {
        (0, 0, 2, 1): "Name", (0, 1, 1, 3): "Shares", (1, 1, 2, 2): "before", (1, 2, 2, 3): "after",
        (2, 0, 4, 1): "Asha", (2, 1, 3, 2): "10", (2, 2, 3, 3): "20", (3, 1, 4, 2): "30", (3, 2, 4, 3): "40"}


def _tsv(*words: tuple[str, float]) -> list[str]:
    return ["\t".join(["5", "1", "1", "1", "1", str(i), str(100 * i), "10", "90", "20", str(sure), w]) for i, (w, sure) in enumerate(words, 1)]


def test_a_language_is_judged_by_its_words_not_by_the_figures():
    """In a table of figures any language reads half the page surely."""
    wrong = ocr._parse(_tsv(("BAQIAT", 20), ("Hodmsa", 25), ("7,466.76", 96), ("5,598.90", 96), ("2,300.43", 95), ("2,932.24", 95)))
    assert wrong.confidence > 65 and wrong.fits < 25
    only = ocr._parse(_tsv(("7,466.76", 90), ("5,598.90", 90)))
    assert only.fits == only.confidence, "nothing but figures: they are all there is to judge by"


def test_the_engine_answers_in_columns_even_without_its_extra_files(monkeypatch, tmp_path):
    """The word "tsv" on its command line names a file that a folder of models may lack. It then prints plain text,
    and the page would come back empty without a word about it."""
    from PIL import Image
    paper, asked, answer = Image.new("L", (300, 300), 255), [], b"level\tpage_num\ttext\n"
    monkeypatch.setattr(ocr.subprocess, "run", lambda cmd, **_: asked.append(cmd) or ocr.subprocess.CompletedProcess(cmd, 0, answer, b""))
    monkeypatch.setattr(ocr, "engine", lambda: {"kind": "program", "path": "tesseract", "languages": ["eng"]})
    assert ocr.read_image(paper).words == [] and "tsv" not in asked[0] and "tessedit_create_tsv=1" in asked[0]
    answer = b"Revenue from operations 10,064.84\n"
    with pytest.raises(RuntimeError, match="columns"):
        ocr.read_image(paper)


def test_an_unclear_figure_is_shown_but_never_filled_in():
    from ipo_setu.intake import draft, reading
    from ipo_setu.knowledge.readers import Block, Page
    rows = [["Particulars", "March 31, 2025", "March 31, 2024"], ["Revenue from operations", "10,064.84", "6,070.89"], ["Profit before tax", "1,436.93", "5561.29"],
            ["Finance costs", "311.46", "8289"], ["Profit after tax", "1,058.30", "387.92"], ["Net worth", "2,038.07", "979.77"]]
    page = Page(1, "page 1", [Block("para", "Statement of Profit and Loss (₹ in lakhs)"), *[Block("row", " | ".join(r)) for r in rows]], method="ocr", unsure={"5561.29": ["551.29"]})
    got = reading.read([page])
    unsure = {(f["field"], f["period"]): f["problem"] for f in got["facts"] if f.get("unsure")}
    assert set(unsure) == {("pbtMn", "FY2024"), ("financeCostsMn", "FY2024")} and "551.29" in unsure["pbtMn", "FY2024"] and "point" in unsure["financeCostsMn", "FY2024"]
    last = next(p for p in reading.fragment("financials", got)["periods"] if p["periodId"] == "FY2024")
    assert "pbtMn" not in last and "financeCostsMn" not in last and last["patMn"] == 38.792
    row = next(r for r in draft.compare({}, [{"doc": "d", "name": "scan.pdf", "category": "", "created": 0, **got}])["rows"] if r["field"] == "pbtMn" and r["period"] == "FY2024")
    assert row["unsure"] and row["problem"]


def test_table_borders_do_not_hide_the_cells():
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default(30)
    img = Image.new("RGB", (1500, 620), "white")
    d = ImageDraw.Draw(img)
    rows = [["Particulars", "FY 2025", "FY 2024"], ["Revenue", "10,064.84", "6,070.89"], ["Profit", "1,058.30", "387.92"], ["Net worth", "2,038.07", "979.77"]]
    for i, r in enumerate(rows):
        for j, c in enumerate(r):
            box = (60 + 460 * j, 60 + 110 * i, 60 + 460 * (j + 1), 60 + 110 * (i + 1))
            d.rectangle(box, outline="black", width=4)
            d.text((box[0] + 30, box[1] + 36), c, "black", font=font)
    text = ocr.read_scan(img)[0].text
    assert all(c in text for r in rows[1:] for c in r), text
