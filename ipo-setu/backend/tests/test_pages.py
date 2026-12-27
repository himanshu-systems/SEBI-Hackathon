"""PDF pages that are turned, tilted or stamped. Read across its lines, 471.10 upside down becomes 01.174, which looks like a real figure."""
import papers
import pytest
from conftest import make_pdf

from ipo_setu.intake import reading
from ipo_setu.knowledge import grid
from ipo_setu.knowledge.chunker import passages
from ipo_setu.knowledge.pdftext import PdfFile
from ipo_setu.knowledge.readers import open_document
from ipo_setu.knowledge.textnorm import cells_of, undrawn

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


# ------------------------------------------------------------------ what a page looks like

def _blocks(tmp_path, *ops) -> list[tuple[str, str]]:
    (tmp_path / "page.pdf").write_bytes(papers.drawn(list(ops)))
    with open_document(tmp_path / "page.pdf") as r:
        return [(b.kind, b.text) for b in r.page(1).blocks]


@pytest.mark.parametrize("plain, bold", [("F1", "F2"), ("F4", "F5")], ids=["fonts every reader has", "Microsoft: Print To PDF"])
def test_only_what_is_bold_is_a_heading(tmp_path, plain, bold):
    """Such files name no thickness, or 4200 for all of their fonts. Then no line was bold, or every line was, and the first line
    of any paragraph became the title of the rest."""
    got = _blocks(tmp_path, papers.words(72, 760, "Need for review", face=bold), papers.words(72, 740, "The limit of one crore rupees may no longer reflect the", face=plain),
                  papers.words(72, 726, "size of a company that wants to be listed today.", face=plain))
    assert got == [("heading", "Need for review"), ("para", "The limit of one crore rupees may no longer reflect the size of a company that wants to be listed today.")]


@pytest.mark.parametrize("one_shape", [False, True], ids=["line by line", "as one shape"])
def test_columns_are_told_apart_by_the_lines_between_them(tmp_path, one_shape):
    """Read across, "Existing | Proposed" becomes a rule that nobody ever wrote."""
    got = _blocks(tmp_path, papers.ruled([72, 300, 520], [700, 676, 600], one_shape),
                  papers.words(78, 684, "Existing provision", face="F2"), papers.words(306, 684, "Suggested draft", face="F2"),
                  papers.words(78, 660, "An issuer shall be eligible only"), papers.words(306, 660, "An issuer whose value does not"),
                  papers.words(78, 646, "if its capital is up to ten crore"), papers.words(306, 646, "exceed one thousand crore rupees"),
                  papers.words(78, 632, "rupees."), papers.words(306, 632, "shall make the offer here."))
    assert got == [("row", "Existing provision | Suggested draft"),
                   ("row", "An issuer shall be eligible only if its capital is up to ten crore rupees. | An issuer whose value does not exceed one thousand crore "
                           "rupees shall make the offer here.")]


def test_a_cell_beside_an_empty_one_keeps_its_place(tmp_path):
    """What is new stands on the right, and nothing on the left. By itself it would not say that it is only a suggestion."""
    got = _blocks(tmp_path, papers.ruled([72, 300, 520], [700, 676, 600]),
                  papers.words(78, 684, "Existing provision", face="F2"), papers.words(306, 684, "Suggested draft", face="F2"),
                  papers.words(306, 660, "Provided that an issuer which has"), papers.words(306, 646, "filed its draft may go on."))
    assert got == [("row", "Existing provision | Suggested draft"), ("row", " | Provided that an issuer which has filed its draft may go on.")]


def test_an_empty_cell_keeps_its_place(tmp_path):
    """Left out, 14.75 of fiscal 2024 seemed to stand under 2025."""
    xs, ys = [72, 230, 320, 410, 500], [700, 676, 652, 628, 604]
    rows = [("", "FY 2025", "FY 2024", "FY 2023"), ("Revenue from operations", "100.10", "90.20", "80.30"), ("Loans from directors", "", "14.75", ""), ("Provisions", "", "", "1.92")]
    got = _blocks(tmp_path, papers.ruled(xs, ys), *(papers.words(x + 6, y - 16, t, face="F1" if n else "F2") for n, (y, r) in enumerate(zip(ys, rows)) for x, t in zip(xs, r) if t))
    assert [cells_of(t) for _, t in got] == [["", "FY 2025", "FY 2024", "FY 2023"], ["Revenue from operations", "100.10", "90.20", "80.30"], ["Loans from directors", "", "14.75"],
                                             ["Provisions", "", "", "1.92"]]


def test_a_form_has_no_columns_to_keep(tmp_path):
    """Every row of it is divided in another way, and the places between would only be noise."""
    ops = [papers.rule(72, y, 520, y) for y in (700, 676, 652, 628)] + [papers.rule(x, 628, x, 700) for x in (72, 520)]
    ops += [papers.rule(300, 676, 300, 700), papers.rule(180, 652, 180, 676), papers.rule(400, 628, 400, 652), papers.rule(240, 628, 240, 652)]
    got = _blocks(tmp_path, *ops, papers.words(78, 684, "Name of the company"), papers.words(306, 684, "Norspin Limited"), papers.words(78, 660, "PAN"), papers.words(186, 660, "AAFCN1234L"),
                  papers.words(78, 636, "Date of the letter"), papers.words(246, 636, "4 January 2025"), papers.words(406, 636, "Signed"))
    assert got == [("row", "Name of the company | Norspin Limited"), ("row", "PAN | AAFCN1234L"), ("row", "Date of the letter | 4 January 2025 | Signed")]


@pytest.mark.parametrize("first, second, whole", [
    ("equipment/machineri", "es for the new unit", "equipment/machineries for the new unit"), ("Kotak Mahind", "ra Bank Limited", "Kotak Mahindra Bank Limited"),
    ("shares of the comp", "any and its rights", "shares of the company and its rights"), ("in the business as", "at the end of the year", "in the business as at the end of the year"),
    ("selling through D2C", "brands of the group", "selling through D2C brands of the group"), ("write to www.abc.com", "Contact person: Asha", "write to www.abc.com Contact person: Asha")])
def test_words_broken_at_the_edge_of_a_cell_are_mended_and_others_kept_apart(first, second, whole):
    assert grid._wrapped([first, second], [True], set()) == whole


def test_a_column_head_in_two_lines_is_no_title(tmp_path):
    got = _blocks(tmp_path, papers.words(72, 760, "Particulars", face="F2"), papers.words(300, 760, "Outstanding for these periods", face="F2"),
                  papers.words(320, 747, "as at 31 January, 2026", face="F2"), papers.words(72, 730, "Dues to small enterprises"), papers.words(300, 730, "12.40"),
                  papers.words(72, 700, "31 January 2026", face="F2"), papers.words(72, 670, "Notes to the accounts", face="F2"))
    assert got == [("row", "Particulars | Outstanding for these periods as at 31 January, 2026"), ("row", "Dues to small enterprises | 12.40"),
                   ("para", "31 January 2026"), ("heading", "Notes to the accounts")]


def _across(y: float, text: str, x0: float = 72, x1: float = 512) -> bytes:
    """The words of a line set apart until it fills this width. Every letter of this font is half as wide as it is high."""
    said = text.split()
    gap = (x1 - x0 - sum(5.5 * len(w) for w in said)) / (len(said) - 1)
    return b"\n".join(papers.words(x0 + 5.5 * len("".join(said[:i])) + i * gap, y, w, face="F4") for i, w in enumerate(said))


def test_a_line_drawn_out_to_the_margin_is_no_row_of_a_table(tmp_path):
    """"Company | also | enhances | its | market": where a long address does not fit, the line before it is left with a few words
    set far apart. That cut the sentence in three."""
    full, few, fewer, last = ("The company sells its goods in its own shops and in those of its dealers. The", "company also enhances its market reach through its websites like",
                              "the two that are named below and those that it", "will open in the years to come.")
    got = _blocks(tmp_path, _across(760, full), _across(746, few), papers.words(72, 732, last, face="F4"))
    assert got == [("para", f"{full} {few} {last}")]
    got = _blocks(tmp_path, _across(760, few), _across(746, fewer), _across(732, full), papers.words(72, 718, last, face="F4"))
    assert got == [("para", f"{few} {fewer} {full} {last}")], "at the top of a page, and two such lines in a row"


def test_heads_that_stand_the_same_distance_apart_stay_heads(tmp_path):
    got = _blocks(tmp_path, papers.words(512 - 5.5 * 44, 760, "(Amounts in lakhs, unless otherwise stated.)", face="F4"),
                  _across(740, "Particulars Year-2025 Year-2024 Year-2023"), papers.words(72, 726, "Revenue", face="F4"), papers.words(457, 726, "10,064.84", face="F4"))
    assert got[1] == ("row", "Particulars | Year-2025 | Year-2024 | Year-2023")


def test_a_web_address_goes_on_in_the_next_line(tmp_path):
    got = _blocks(tmp_path, papers.ruled([72, 160, 384], [700, 676, 640, 610]), papers.words(78, 684, "Paper", face="F2"), papers.words(166, 684, "Where to find it", face="F2"),
                  papers.words(78, 660, "List of banks"), papers.words(166, 660, "https://www.sebi.gov.in/sebiweb/doRecogni"), papers.words(166, 648, "sed=yes on the site"),
                  papers.words(78, 624, "Form"), papers.words(166, 624, "At the exchange"))
    assert ("row", "List of banks | https://www.sebi.gov.in/sebiweb/doRecognised=yes on the site") in got
