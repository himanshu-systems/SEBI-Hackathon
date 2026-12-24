"""PDF pages that are turned, tilted or stamped. Read across its lines, 471.10 upside down becomes 01.174, which looks like a real figure."""
import papers
import pytest

from ipo_setu.intake import reading
from ipo_setu.knowledge.pdftext import PdfFile
from ipo_setu.knowledge.readers import open_document

LINES = [" | ".join(r) for r in papers.ROWS]


def _ink(path, quote) -> tuple[float, int]:
    """How dark the marked places are on the picture of the page, and how many there are."""
    with PdfFile(path) as f:
        boxes, picture = f.locate(1, quote), f.render(1, 1.0).convert("L")
    dots = []
    for box in boxes:
        dots += picture.crop(tuple(int(v * (picture.width, picture.height)[i % 2]) for i, v in enumerate(box))).get_flattened_data()
    return sum(d < 128 for d in dots) / max(1, len(dots)), len(boxes)


@pytest.mark.parametrize("shown", [0, 90, 180, 270])
@pytest.mark.parametrize("runs", [0, 90, 180, 270])
def test_a_page_reads_the_same_whichever_way_it_is_turned(tmp_path, runs, shown):
    path = tmp_path / "turned.pdf"
    path.write_bytes(papers.turned(runs, shown))
    with open_document(path) as r:
        page = r.page(1)
    assert page.text.split("\n") == [papers.TITLE, *LINES]
    got = {(f["field"], f["period"]): f["value"] for f in reading.read([page])["facts"] if f["kind"] == "financials"}
    assert len(got) == 12 and got["netWorthMn", "FY2023"] == 47.11 and got["revenueFromOperationsMn", "FY2025"] == 1006.484
    dark, boxes = _ink(path, "10,064.84")
    assert boxes and dark > 0.1, "the words are not where the mark is"


@pytest.mark.parametrize("stamped", [False, True])
@pytest.mark.parametrize("degrees", [0.5, 2, 5, -1, -5])
def test_a_crooked_text_layer(tmp_path, degrees, stamped):
    path = tmp_path / "tilted.pdf"
    path.write_bytes(papers.tilted(degrees, stamped))
    with open_document(path) as r:
        lines = r.page(1).text.split("\n")
    assert lines[:len(LINES)] == LINES, "the rows are mixed up, or the stamp got into them"
    assert (lines[len(LINES):] != []) is stamped
