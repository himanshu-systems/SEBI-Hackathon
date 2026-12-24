"""Scanned pages: a misread digit must never pass for a printed one.

The scans are made from pages of a real filing, so its text layer says what is truly printed.
"""
import io
import random

import pytest
from conftest import reading_of

from ipo_setu.knowledge import ocr
from ipo_setu.knowledge.pdftext import PdfFile
from ipo_setu.knowledge.readers import open_document

pytestmark = pytest.mark.skipif(not ocr.available(), reason="no OCR engine on this machine")


def scanned(path, pages, dpi, to, seed=7):
    """These pages as an office scanner gives them: a little crooked, blurred, speckled and compressed."""
    from PIL import Image, ImageFilter
    pdf, images, rnd = PdfFile(path), [], random.Random(seed)
    for n in pages:
        im = pdf.render(n, dpi / 72).convert("L").rotate(rnd.uniform(-0.6, 0.6), fillcolor=255).filter(ImageFilter.GaussianBlur(0.6 if dpi < 200 else 0.9))
        im = Image.blend(im, Image.effect_noise(im.size, 26), 0.12)
        out = io.BytesIO()
        im.save(out, "JPEG", quality=45)
        images.append(Image.open(out).convert("RGB"))
    images[0].save(to, "PDF", resolution=dpi, save_all=True, append_images=images[1:])
    return to


@pytest.fixture(scope="module")
def printed(filing, tmp_path_factory):
    """The facts of the summary pages, read from their text."""
    with open_document(filing) as r:
        pages = [r.page(n) for n in (87, 90)]
    from ipo_setu.intake import reading
    return {(f["field"], f.get("period")): f["value"] for f in reading.read(pages)["facts"] if f["kind"] == "financials"}


@pytest.mark.parametrize("dpi,least", [(200, 0.85), (150, 0.8)])
def test_figures_of_a_scanned_statement(filing, printed, tmp_path, dpi, least):
    got = reading_of(scanned(filing, (87, 90), dpi, tmp_path / "scan.pdf"))
    facts = {(f["field"], f.get("period")): f for f in got["facts"] if f["kind"] == "financials"}
    wrong = {k: (f["shown"], printed.get(k)) for k, f in facts.items() if not f.get("unsure") and k in printed and abs(f["value"] - printed[k]) > 0.0051 if isinstance(printed[k], (int, float))}
    assert wrong == {}, "misread figures that nothing warns about"
    sure = [k for k, f in facts.items() if not f.get("unsure") and k in printed]
    assert len(sure) >= least * len(printed), (len(sure), len(printed))


def test_a_scan_too_coarse_to_trust_says_so(filing, tmp_path):
    with open_document(scanned(filing, (311,), 60, tmp_path / "fax.pdf")) as r:
        page = r.page(1)
    assert page.problem and ("too coarse" in page.problem or "low confidence" in page.problem or "unclear" in page.problem)


def test_an_unclear_figure_is_shown_but_never_filled_in(monkeypatch):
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
