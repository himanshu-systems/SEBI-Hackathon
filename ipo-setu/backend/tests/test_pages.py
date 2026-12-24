"""PDF pages that are turned, tilted or stamped. Read across its lines, 471.10 upside down becomes 01.174, which looks like a real figure."""
import papers
import pytest
from conftest import make_pdf

from ipo_setu.intake import reading
from ipo_setu.knowledge.chunker import passages
from ipo_setu.knowledge.pdftext import PdfFile
from ipo_setu.knowledge.readers import open_document
from ipo_setu.knowledge.textnorm import undrawn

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


# ------------------------------------------------------------------ borders typed with dashes

REGISTER = """SHAREHOLDING PATTERN
----------------------------------------------------------------
Name of shareholder  Category         Shares       Percent
================================================================
Manoj Saini          Promoter         5,900,000    58.57%
Sunita Saini         Promoter Group     300,000     2.98%
----------------------------------------------------------------
Total                                 6,200,000    61.55%
________________________________________________________________
"""


def _pieces(path):
    with open_document(path) as r:
        return list(passages(list(r.pages())))


def test_typed_borders_do_not_part_a_table_from_its_headings(tmp_path):
    (tmp_path / "register.txt").write_text(REGISTER)
    (table,) = _pieces(tmp_path / "register.txt")
    assert table.kind == "table" and table.text.split("\n") == [
        "SHAREHOLDING PATTERN", "Name of shareholder | Category | Shares | Percent", "Manoj Saini | Promoter | 5,900,000 | 58.57%",
        "Sunita Saini | Promoter Group | 300,000 | 2.98%", "Total | 6,200,000 | 61.55%"]


def test_a_typed_border_does_not_run_into_the_words_of_a_pdf(tmp_path):
    (tmp_path / "register.pdf").write_bytes(make_pdf(["Capital", "-" * 60, "Cumulative shares in issue 1,00,72,581", "-" * 60 + "Prepared by the Secretary"]))
    text = "\n".join(p.text for p in _pieces(tmp_path / "register.pdf"))
    assert "--" not in text
    for words in ("Capital", "Cumulative shares in issue 1,00,72,581", "Prepared by the Secretary"):
        assert words in text


@pytest.mark.parametrize("line", ["Borrowings  -  -  12.50", "Provision -- see note 4", "Interest (net) | --- | 4.10", "2024-25 pre-IPO placement", "PAN: AAAPL1234C - - -",
                                  "Risk factors ........ 23"])
def test_dashes_that_mean_something_stay(line):
    """A dash in a table is a nil, and dots lead to a page number."""
    assert undrawn(line) == line
