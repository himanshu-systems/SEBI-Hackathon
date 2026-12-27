"""Searching a company's own files: the right passage, the right line of it, and "not covered" where nothing answers.

Each test stands for a fault that was found in a real 504-page filing. No model, no key and no network is needed."""
import re

import pytest

from ipo_setu.knowledge import answer, chunker, quote
from ipo_setu.knowledge.law import library as law
from ipo_setu.knowledge.query import _has, parse
from ipo_setu.knowledge.rank import counts, general_law, label_cells, row_labels
from ipo_setu.knowledge.readers import Block, Page
from ipo_setu.knowledge.shortforms import short_forms

# ------------------------------------------------------------------ words

SAME = """renewal renew, renew renewed, renewal renewed, shares share, produced production, allotment allotted, company companies, planned planning,
operating operations, registered registration, eligible eligibility, underwriting underwriter, insured insurance, borrowings borrowing,
manufactured manufacturing, pay payment, tax taxation, incorporated incorporation, utilisation utilised, listing listed, subsidiary subsidiaries,
bank banks, issue issued, price pricing, apply application, applicant application, finance financial, party parties, contribute contribution,
trade trading, use used, rent rental, liability liabilities, acquire acquired, lease leased, men men"""
OTHER = """france franchise, cloud cloudflare, company comparable, company comparison, plan plant, part party, pan panel, pan pantry, shares sharma,
net network, land landlord, pay payroll, register registrar, age agent, cash cashew, rate ratio, fund fundamental, debt debtors, bank bankruptcy,
premises premium, test testament, real realise, sector section, state station, invest investigation, person personnel, mark market, unit unity,
port portion, form formula, term terminal, order ordinary, act action, gold goldman, tea team, stain stainless, score scorecard"""


def pairs(text: str) -> list[tuple[str, str]]:
    return [tuple(p.split()) for p in text.replace("\n", " ").split(",")]


@pytest.mark.parametrize("a, b", pairs(SAME))
def test_a_word_is_found_with_another_ending(a, b):
    assert _has(a, f"the {b} of") and _has(b, f"the {a} of")


@pytest.mark.parametrize("a, b", pairs(OTHER))
def test_a_word_that_only_begins_alike_is_another_word(a, b):
    assert not _has(a, f"the {b} of") and not _has(b, f"the {a} of")


@pytest.mark.parametrize("line, wanted", [
    ("We sell through 14 Exclusive Brand Outlets (EBOs) in three states.", {("ebo", "exclusive brand outlets")}),
    ("EBO | Exclusive Brand Outlet", {("ebo", "exclusive brand outlet")}),
    ("the Reserve Bank of India (hereinafter referred to as the “RBI”)", {("rbi", "reserve bank of india")}),
    ("Return on Net Worth (RoNW)", {("ronw", "return on net worth")}),
    ("Stock Keeping Units (“SKUs”) and Multi Brand Outlets (MBOs)", {("sku", "stock keeping units"), ("mbo", "multi brand outlets")}),
    ("a private company (PVT) of the promoters", set()),
    ("(NOTE) this is no abbreviation of anything", set()),
    ("R | Registered", set()),
])
def test_abbreviations_are_taken_from_the_words_that_explain_them(line, wanted):
    assert short_forms(line) == wanted


# ------------------------------------------------------------------ cutting: whatever is in no passage can never be found

def flat(text: str) -> str:
    return re.sub(r"\W+", "", text).lower()


LONG = "On April 25, 2025 our Company allotted 17,477 Equity Shares of face value of ₹10 each at a price of ₹1,430 per Equity Share by way of a private placement to the persons named in the list " * 2
AWKWARD = {
    "a sentence in bold type that is taken for a heading": [Block("heading", LONG, True), Block("para", "The money was received in full."), Block("heading", "NEXT", True)],
    "headings with nothing under them": [Block("heading", "SECTION V", True), Block("heading", "OUR MANAGEMENT", True), Block("heading", "Managing Director Asha Rao", True),
                                         Block("heading", "SECTION VI", True), Block("para", "Something else.")],
    "a heading at the very end": [Block("para", "Text. " * 20), Block("heading", "Signed by Asha Rao in Pune", True)],
    "a long sentence that announces a table": [Block("para", "The equity share capital as on the date of this document, held by the promoters named Rao and Iyer, " * 5 + "is set out below:"),
                                               *[Block("row", f"Holder {n} | {n * 100}") for n in range(1, 90)]],
    "a table without any announcement": [Block("row", f"Machine {n} | {n} pcs | Tirupur") for n in range(1, 130)],
    "one very long paragraph": [Block("para", " ".join(f"word{n}" for n in range(3000)))],
    "very short pieces": [Block("para", w) for w in "alpha beta gamma delta epsilon zeta eta theta".split()],
    "a wide line": [Block("row", " | ".join(f"cell{n}" for n in range(400)))],
}


@pytest.mark.parametrize("what", AWKWARD)
def test_no_word_is_lost_when_a_file_is_cut(what):
    pages = [Page(1, "page 1", AWKWARD[what][:3]), Page(2, "page 2", AWKWARD[what][3:])]
    got = "\n".join(flat(f"{p.heading} {p.text}") for p in chunker.passages(pages))
    missing = [w for b in AWKWARD[what] for w in b.text.split() if flat(w) not in got]
    assert missing == []
    assert all(p.text.strip() for p in chunker.passages(pages))


def test_the_last_passage_of_a_file_keeps_its_heading():
    """It had none: the way back up at the end of a file came before the last text was written down."""
    text = "The company was incorporated in Panipat and makes home textiles for its customers. " * 3
    pages = [Page(1, "page 1", [Block("heading", "OUR BUSINESS"), Block("para", text), Block("heading", "OUR AUDITORS"), Block("para", text)])]
    assert [p.heading for p in chunker.passages(pages)] == ["OUR BUSINESS", "OUR AUDITORS"]


def _cut(*blocks: str) -> list:
    """Passages of a page on which a line in brackets is a title."""
    return list(chunker.passages([Page(1, "page 1", [Block("heading", b[1:-1]) if b[0] == "[" else Block("para", b) for b in blocks])]))


def test_a_numbered_section_keeps_the_sections_it_stands_in():
    """"5.1.1.4. Rationale" alone does not say what was reasoned about."""
    text = "The present rule looks at the capital of a company and not at its value. " * 5
    got = _cut("[5. Proposals]", "[5.1. Eligibility]", "[5.1.1. Market value]", "[5.1.1.1. Existing provision]", text, "[5.1.1.2. Rationale]", text, "[Reasons]", text,
               "[5.1.2. Conversion]", text, "[5.2 Lock-in]", text, "[6. Comments]", text, "[ANNEXURE A]", text)
    assert [p.heading for p in got] == [
        "5. Proposals > 5.1. Eligibility > 5.1.1. Market value > 5.1.1.1. Existing provision", "5. Proposals > 5.1. Eligibility > 5.1.1. Market value > 5.1.1.2. Rationale",
        "5. Proposals > 5.1. Eligibility > 5.1.1. Market value > 5.1.1.2. Rationale > Reasons", "5. Proposals > 5.1. Eligibility > 5.1.2. Conversion",
        "5. Proposals > 5.2 Lock-in", "6. Comments", "ANNEXURE A"]


def _over(first: list[Block], second: list[Block], label: str = "page") -> list:
    return list(chunker.passages([Page(7, f"{label} 7", first), Page(8, f"{label} 8", second)]))


def test_a_sentence_that_runs_over_the_end_of_a_page_is_one_sentence():
    """A quotation of its first half says nothing, or the opposite. A source printed at the foot of the page is no part of it."""
    note = "16 SEBI/HO/CFD/DIL/CIR/P/2020/221 dated November 03, 2020"
    (p,) = _over([Block("para", "The promoters shall not sell any share unless the"), Block("para", note)], [Block("para", "exchange has agreed in writing."), Block("para", "The end.")])
    assert p.text.split("\n") == ["The promoters shall not sell any share unless the exchange has agreed in writing.", note, "The end."]
    assert (p.page_from, p.page_to, p.label) == (7, 8, "page 7 to page 8")


@pytest.mark.parametrize("before, after, label", [
    ("The issue opens on Monday.", "iPhone cases are our main product.", "page"), ("Net worth", "Our net worth rose.", "page"),
    ("Machine for cutting", "cloth of any width", "Sheet1 rows"), ("Our plan has two parts:", "a new unit and a new store.", "page")])
def test_what_is_no_running_sentence_is_not_joined(before, after, label):
    got = _over([Block("para", before)], [Block("para", after)], label)
    assert before in "\n".join(p.text for p in got).split("\n")


@pytest.mark.parametrize("printed", ["on every page", "once"])
def test_every_row_of_a_long_table_stands_once_under_its_head(printed):
    """A long table is given out in parts. None of its rows may be taken for a head, and a row cut by a page end stays whole."""
    head, second = "Name of the customer | Orders | Amount (₹ in lakhs)", "| (in numbers) | (audited)"
    tail = "supplied under an agreement that both sides can end at any time by a letter sent"
    pages = []
    for n in range(12):
        rows = [f"Customer {n * 40 + k} of the northern region | {n * 40 + k + 7} | {n * 40 + k}.55" for k in range(40)]
        begins = [] if n == 0 else ["thirty days before | |"]
        ends = [f"Goods for page {n}, {tail} | |"] if n < 11 else []
        pages.append(Page(n + 1, f"page {n + 1}", [Block("row", r) for r in ([head, second] if n == 0 or printed == "on every page" else []) + begins + rows + ends]))
    got = list(chunker.passages(pages))
    lines = [line for p in got for line in p.text.split("\n")]
    assert len(got) > 12 and all(p.text.startswith(f"{head}\n{second}\n") for p in got)
    assert lines.count(head) == lines.count(second) == len(got)
    for n in range(480):
        assert lines.count(f"Customer {n} of the northern region | {n + 7} | {n}.55") == 1, n
    for n in range(11):
        assert sum(x.startswith(f"Goods for page {n}, {tail} thirty days before") for x in lines) == 1, n


@pytest.mark.parametrize("rows,head", [
    (["Particulars | FY 2025 | FY 2024", "Revenue | 10,064.84 | 6,070.89"], 1),                                     # a row like the others is no head
    (["Term | Description", "Allottee | A successful bidder"], 1), (["Name | Role", "Aarti Sharma | Director"], 1),
    (["Particulars | FY 2025 | FY 2024", "| Audited | Audited", "Revenue | 10,064.84 | 6,070.89"], 2),
    (["Particulars | FY 2025 | FY 2024", "(₹ in lakhs) | |", "Revenue | 10,064.84 | 6,070.89"], 2),
    (["**Particulars | For the period ended | |", "**| January 31, 2026 | March 31, 2025", "**| (audited) | 2024", "Revenue | 8,717.08 | 10,064.84"], 3),
    (["**Total | 183.60", "**Total reserves | 2,423.33", "Loans | 14.75"], 1),
    (["1. | 2025-26 | December | 100", "2. | 2025-26 | November | 450"], 0), (["Loans | | 14.75", "Cash | | 3.10"], 0)])
def test_which_rows_are_the_head_of_a_table(rows, head):
    """The head stands again above every part of a table that is cut; ``**`` marks bold rows."""
    first = [Block("row", r.removeprefix("**"), r.startswith("**")) for r in rows]
    more = [Block("row", f"Line {n} of the table with some words | {n}.10 | {n}.25") for n in range(120)]
    got = list(chunker.passages([Page(1, "page 1", first + more)]))
    assert len(got) > 3
    for p in got[1:]:
        lines = p.text.split("\n")
        assert lines[:head] == [b.text for b in first[:head]] and lines[head].startswith("Line "), lines[:4]


def test_a_long_text_over_two_pages_knows_its_pages():
    first, second = "Our first unit makes towels. " * 60 + "The second one, which", "stands in Panipat, makes bed sheets. " + "It has forty looms. " * 60
    got = _over([Block("para", first)], [Block("para", second.strip())])
    assert " ".join(p.text for p in got).count("The second one, which stands in Panipat, makes bed sheets.") == 1
    pages = [(p.page_from, p.page_to) for p in got]
    assert pages[0] == (7, 7) and pages[-1] == (8, 8) and (7, 8) in pages


def test_the_head_of_a_table_is_said_once_although_every_page_prints_it():
    head, rows = "Particulars | FY 2025 | FY 2024", [f"Item {n} | {n}.10 | {n}.20" for n in range(1, 9)]
    (p,) = _over([Block("row", head)] + [Block("row", r) for r in rows[:4]], [Block("row", head)] + [Block("row", r) for r in rows[4:]])
    assert p.text.split("\n") == [head, *rows] and (p.page_from, p.page_to) == (7, 8)


def test_a_row_cut_by_the_end_of_a_page_is_one_row_and_a_new_row_is_not():
    long = "The company has filed a case against the buyer for a cheque that was not paid by the"
    (p,) = _over([Block("row", "No. | Case | Amount"), Block("row", f"1 | {long} | 12.50")], [Block("row", " | bank for want of money. | "), Block("row", "2 | another case about the same thing | 14.00")])
    assert p.text.split("\n") == ["No. | Case | Amount", f"1 | {long} bank for want of money. | 12.50", "2 | another case about the same thing | 14.00"]


def test_cells_as_long_as_a_page_are_read_column_by_column():
    """SEBI sets the rule in force beside the one it suggests. Read across, or cut anywhere, one passes for the other."""
    now, then = "The capital after the issue is at most ten crore rupees. " * 50, "The value after the issue is at most one thousand crore rupees. " * 50
    got = _over([Block("heading", "5. Proposals"), Block("row", "No. | Existing provision | Suggested draft", True), Block("row", f"1 | {now.strip()} | {then.strip()}")], [Block("para", "The end.")])
    assert {p.heading for p in got} == {"5. Proposals > Existing provision", "5. Proposals > Suggested draft", "5. Proposals"} and len(got) > 5
    for p in got[:-1]:
        assert "No.: 1\n" in p.text and len(p.text) < 1800 and ("ten crore" in p.text) == p.heading.endswith("Existing provision") != ("thousand" in p.text)


def test_the_title_of_a_short_section_stands_before_its_text():
    """It came after it, so "None." seemed to be said of the section before."""
    text = "The company makes home textiles in Panipat and sells them in eleven countries. " * 5
    got = _cut("[1. Business]", text, "[2. Subsidiaries]", "None.", "[3. Associates]", "None either.", "[4. Auditors]", text)
    assert got[-1].heading == "4. Auditors" and got[-1].text.startswith("2. Subsidiaries\nNone.\n3. Associates\nNone either.\nThe company makes")


@pytest.mark.parametrize("before", ["A line.", "A longer line that can stand alone. " * 12])
def test_a_heading_at_the_very_end_of_a_file_is_a_line_of_its_own(before):
    got = list(chunker.passages([Page(1, "page 1", [Block("heading", "OUR BUSINESS"), Block("para", before), Block("heading", "ANNEXURE")])]))
    assert got[0].heading == "OUR BUSINESS" and before.split()[-1] in got[0].text and "ANNEXURE" in got[-1].text


# ------------------------------------------------------------------ what a line of a table is about

def test_a_serial_number_is_not_what_a_line_is_about():
    assert label_cells("2. | Permanent Account Number (PAN) | AAFCN1234L")[0] == "Permanent Account Number (PAN)"
    assert label_cells("Revenue | 12 | 14") == ["Revenue", "12", "14"]
    assert label_cells("7 | 8 | 9") == ["7", "8", "9"], "three figures have no label to skip to"
    assert row_labels("(a) | Raw material | consumed | 1,204.10 | 990.20")[:2] == ["Raw material", "Raw material consumed"]


@pytest.mark.parametrize("asked, body, there", [
    ("how many directors are on the board", "Our Board comprises 5 (five) Directors", True),
    ("how many directors are on the board", "Our Board comprises five Directors", True),
    ("how many directors are on the board", "The Directors are appointed by the members of the Company", False),
    ("how many employees do you have", "We had 344 employees on our payroll", True),
    ("how many employees do you have", "Our employees are covered by insurance", False),
    ("how many customer complaints were received", "We depend on 10 customers. Complaints are answered within 7 days", False),
])
def test_a_question_that_asks_for_a_count_needs_one(asked, body, there):
    q = parse(asked, law().sounds, lambda w: True)
    assert bool(counts(q.counted, body.lower())) == there


def test_a_description_of_an_act_is_no_statement_about_the_company():
    assert general_law("key regulations and policies > the patents act, 1970", "how many patents does the company hold")
    assert general_law("a. the central goods and services tax act, 2017", "how much gst did the company pay")
    assert not general_law("the patents act, 1970", "what does the patents act say")
    assert not general_law("our business > intellectual property", "how many patents does the company hold")


# ------------------------------------------------------------------ a company's report

REPORT = """OUR BUSINESS

We make knitted garments for men and children at our manufacturing unit in Tirupur, Tamil Nadu. The unit has 212 sewing machines and can make 1.8 million pieces a year. In Fiscal 2025 we used 71 per cent of this capacity.

We sell to 34 customers. Our five largest customers gave 48.20 per cent of our revenue in Fiscal 2025, and the largest of them, Kaveri Retail Limited, 19.10 per cent.

We run 14 Exclusive Brand Outlets (EBOs) in Tamil Nadu, Kerala and Karnataka. The rent of the outlets was ₹1.92 crore in Fiscal 2025.

OUR EXPANSION

We propose to open six EBOs in Hyderabad and Vijayawada out of the money raised in the issue. No agreement for the shops has been signed so far.

OUR PEOPLE

We had 418 employees on our rolls on March 31, 2025, of whom 260 are women. Our employees are not members of any union.

OUR MANAGEMENT

Meenakshi Sundaram is the Managing Director and Harish Pillai the Chief Financial Officer. The Company Secretary is Divya Nair. Our Board has six Directors, of whom Lata Krishnan and Imran Qureshi are independent.

KEY REGULATIONS AND POLICIES

The Patents Act, 1970

The Patents Act governs the grant of patents in India. A patent is granted for twenty years from the date of filing of the application.

The Trade Marks Act, 1999

The Trade Marks Act provides for the registration of trade marks and the remedies for infringement.

OUR BORROWINGS

We owe ₹11.40 crore to Indian Overseas Bank as a cash credit at 9.75 per cent a year. The loan is secured on our stock and on the personal guarantee of the Managing Director. We insure our stock and machines for ₹22 crore.

LEGAL MATTERS

A demand of ₹34.60 lakh for Fiscal 2021 under the goods and services tax law is pending before the Commissioner (Appeals), Coimbatore. There is no criminal case against the Company or its Directors.
"""


@pytest.fixture
def report(library):
    _, wid = library.open()
    library.put(wid, "report.txt", (REPORT + "\n\n".join(f"Annexure {n}. The figures of store {n} were checked by the store manager and found in order." for n in range(1, 60))).encode())
    return lambda q, **kw: answer.answer(q, store=library.store, workspace=wid, write=False, **kw)


@pytest.mark.parametrize("question, holds", [
    ("who is the CFO", "Harish Pillai"), ("who is the managing director", "Meenakshi Sundaram"), ("who are the independent directors", "Lata Krishnan"),
    ("how many people work for the company", "418 employees"), ("how many exclusive brand outlets do we have", "14 Exclusive Brand Outlets"),
    ("where will the new exclusive brand outlets be opened", "Hyderabad"), ("where is the factory", "Tirupur"), ("which bank has given a loan", "Indian Overseas Bank"),
    ("what is the capacity of the unit", "1.8 million pieces"), ("is there any tax demand pending", "34.60 lakh"), ("are there criminal cases", "no criminal case"),
    ("who is the largest customer", "Kaveri Retail"), ("rent of the shops", "1.92 crore"), ("is the stock insured", "22 crore"),
    ("कंपनी में कितने कर्मचारी हैं?", "418 employees"), ("હમારી કંપનીના મેનેજિંગ ડિરેક્ટર કોણ છે?", "Meenakshi Sundaram"),
])
def test_a_question_about_the_company_is_answered_from_its_file(report, question, holds):
    got = report(question)
    assert got["status"] == "answered", got["why"]
    assert got["leads"] == "documents"
    assert holds in got["sources"][0]["text"], got["sources"][0]["text"][:200]


@pytest.mark.parametrize("question", [
    "What is the capital of France?", "who won the cricket match yesterday", "best places to visit in Kerala", "write a poem about the sea", "how do I cook rice",
    "how many patents does the company hold", "what was the revenue in fiscal 2019", "who is the head of research and development",
    "how many vehicles does the company own", "how much did the company spend on advertising on television", "is the company listed in Singapore",
])
def test_what_the_file_does_not_say_is_declined(report, question):
    got = report(question)
    assert got["status"] == "not_covered", [s["text"][:120] for s in got["sources"][:1]]
    assert got["why"]


def test_a_rule_is_answered_from_the_law_with_little_of_the_file(report):
    got = report("How long are the shares of the promoters locked in?")
    assert got["leads"] == "law" and got["sources"][0]["kind"] == "law"
    assert sum(s["kind"] == "document" for s in got["sources"]) <= 1


def test_a_question_about_the_company_does_not_bring_the_law_along(report):
    assert {s["kind"] for s in report("who is the managing director")["sources"]} == {"document"}


# ------------------------------------------------------------------ which line is marked

BOARD = """A. BOARD OF DIRECTORS
Name | Designation | DIN | Date of appointment
Manoj Saini | Managing Director | 08110165 | 2018-04-13
Bhagwati Joshi | Non-Executive Non-Independent Director | 10894595 | 2025-01-04
Keshav Ahuja | Non-Executive Independent Director | 07629843 | 2025-11-06
Swati Bansal | Non-Executive Independent Director | 11354641 | 2025-11-06"""


@pytest.mark.parametrize("question, marked, not_marked", [
    ("who are our independent directors", ["Keshav Ahuja", "Swati Bansal"], ["Bhagwati Joshi", "Manoj Saini"]),
    ("who is the managing director", ["Manoj Saini"], ["Keshav Ahuja"]),
])
def test_the_line_that_answers_is_marked_and_its_opposite_is_not(question, marked, not_marked):
    spans = quote.from_document(BOARD, "table", parse(question, law().sounds, lambda w: True))
    said = "\n".join(BOARD[a:b] for a, b in spans)
    assert "Name | Designation" in said and all(x in said for x in marked) and not any(x in said for x in not_marked), said


# ------------------------------------------------------------------ without the vectors of the everyday questions

def test_missing_law_vectors_do_not_make_everything_sure(monkeypatch):
    monkeypatch.setattr(law(), "_everyday_vectors", None)
    assert law().usual(parse("what is our revenue", law().sounds, lambda w: True), model=None) is None
