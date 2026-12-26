"""What the documents say: only what the company said, in sentences that read well, with the figures that follow from it."""
import copy
import json
import re
from pathlib import Path

import pytest
from docx import Document

from ipo_setu import evidence
from ipo_setu.docgen import dap, parts, preview, prospectus
from ipo_setu.docgen.prospectus_bp import key_regulations
from ipo_setu.model import Issuer, money
from ipo_setu.validation import report
from ipo_setu.validation.engine import run_all

DATA = Path(__file__).resolve().parents[1] / "data"
DEMO, MAIN = (json.loads((DATA / f"{name}.json").read_text("utf-8")) for name in ("demo-norspin", "pragyawan"))
EMPTY = {"offer": {"platform": "BSE_SME", "mechanism": "BOOK_BUILT"}}
ASHA = {"name": "Asha Rao", "kind": "individual", "qualifications": ["B.Com."], "priorAssociations": ["Example Steel"], "experienceYears": 12,
        "experienceDomain": "finance", "responsibilities": "finance and accounts"}
FRESH, SELL = "offer.components.freshIssue", "offer.components.offerForSale"


def company(base=DEMO, **at) -> Issuer:
    """A company with some answers changed: company(**{"objects.otherFinanceMn": 100})."""
    data = copy.deepcopy(base)
    for path, value in at.items():
        *up, last = path.split(".")
        node = data
        for k in up:
            node = node.setdefault(k, {})
        node[last] = value
    return Issuer(data)


def chapters(iss, which=preview.render) -> dict[str, list[str]]:
    """The lines of a document by chapter. A row of a table is one line."""
    out, now = {"cover": []}, "cover"

    def words(cell) -> str:
        return cell.get("text", "") if isinstance(cell, dict) else str(cell)
    for block in which(iss)["blocks"]:
        if block["kind"] in ("chapter", "heading"):
            now = block["text"]
            out[now] = []
        elif block["kind"] == "table":
            out[now] += [" | ".join(map(words, r["cells"] if isinstance(r, dict) else r)) for r in [block.get("headers") or [], *block["rows"]]]
        elif block.get("text"):
            out[now].append(block["text"])
    return out


def text(iss, which=preview.render) -> str:
    return "\n".join(line for lines in chapters(iss, which).values() for line in lines)


# ------------------------------------------------------------------ people

def test_a_promoter_is_called_by_name_when_nobody_said_he_or_she():
    said = parts.promoter_bio(ASHA)
    assert said == ("Asha Rao is one of our Promoters. Asha Rao holds B.Com. Prior to joining our Company, Asha Rao was associated with Example Steel. "
                    "Asha Rao has over 12 years of experience in finance. Asha Rao is responsible for finance and accounts.")
    assert "Prior to joining our Company, she was associated with Example Steel. She has over 12 years" in parts.promoter_bio(ASHA | {"pronoun": "She"})


@pytest.mark.parametrize("years,said", [(12, "over 12 years"), (1, "over one year"), (0, "less than one year"), (None, "[●] years")])
def test_years_of_experience(years, said):
    assert f"Asha Rao has {said} of experience" in parts.promoter_bio(ASHA | {"experienceYears": years})


# ------------------------------------------------------------------ figures that follow from others

YEAR = {"periodId": "FY2025", "patMn": 10, "pbtMn": 13, "revenueFromOperationsMn": 200, "otherIncomeMn": 5, "netWorthMn": 80, "totalBorrowingsMn": 40, "weightedAvgShares": 4_000_000,
        "sharesOutstandingEnd": 5_000_000, "financeCostsMn": 4, "depreciationAmortisationMn": 6}


@pytest.mark.parametrize("changes,want", [
    ({}, {"ebitdaMn": 18, "totalIncomeMn": 205, "basicEps": 2.5, "dilutedEps": 2.5, "navPerShare": 16, "ronwPct": 12.5, "ebitdaMarginPct": 9, "patMarginPct": 5, "debtEquity": 0.5}),
    ({"patMn": 0}, {"basicEps": 0, "ronwPct": 0, "patMarginPct": 0}), ({"patMn": -10}, {"basicEps": -2.5, "ronwPct": -12.5}), ({"totalBorrowingsMn": 0}, {"debtEquity": 0}),
    ({"netWorthMn": -80}, {"ronwPct": "NA", "debtEquity": "NA", "navPerShare": -16}), ({"netWorthMn": 0}, {"ronwPct": "NA", "debtEquity": "NA", "navPerShare": 0}),
    ({"netWorthMn": None}, {"ronwPct": None, "debtEquity": None, "navPerShare": None}), ({"revenueFromOperationsMn": 0}, {"patMarginPct": None, "ebitdaMarginPct": None, "totalIncomeMn": 5}),
    ({"otherIncomeMn": None}, {"totalIncomeMn": None, "ebitdaMn": None}), ({"weightedAvgShares": None}, {"basicEps": None}), ({"ebitdaMn": 0}, {"ebitdaMn": 0, "ebitdaMarginPct": 0})])
def test_the_ratios_of_a_year(changes, want):
    got = company(EMPTY).derived(YEAR | changes)
    assert {k: got[k] for k in want} == want


def test_diluted_earnings_are_not_guessed_while_shares_may_still_come():
    for capital, diluted in (({}, 2.5), ({"allConvertiblesConverted": True}, 2.5), ({"allConvertiblesConverted": False}, None), ({"esops": {"outstandingOptions": 100}}, None),
                             ({"esops": {"outstandingOptions": 0}}, 2.5)):
        assert company(EMPTY, capitalStructure=capital).derived(YEAR)["dilutedEps"] == diluted, capital


@pytest.mark.parametrize("name,own", [
    ("Revenue from operations", True), ("Cost of materials consumed", True), ("Loss on sale of assets", True), ("Profit on sale of investments", True), ("Current tax", True), ("Finance costs", True),
    ("Total income", False), ("Total expenses", False), ("Profit before tax", False), ("Profit/(loss) for the year", False), ("Profit after tax", False), ("Restated profit for the period", False),
    ("Earnings per equity share (basic)", False), ("Basic EPS (₹)", False), ("Total comprehensive income for the year", False), ("Expenses", None), ("Tax expense", None)])
def test_only_a_line_of_its_own_needs_a_reason(name, own):
    """The change of a sum, of the profit or of a figure per share follows from the lines above it. A heading is no line."""
    rows = [{"particulars": name, "values": {"FY2025": 5, "FY2024": "–"}}]
    got = company(EMPTY, **{"financials.statements.profitAndLoss": {"title": "P&L", "rows": rows}}).result_lines()
    assert got == ([] if own is None else [(name, {"FY2025": 5, "FY2024": 0}, own)])


@pytest.mark.parametrize("mn,said", [
    (None, "[●]"), (0, "Nil"), ("Nil", "Nil"), (0.05, "₹50,000"), (0.1, "₹1.00 lakh"), (9.99, "₹99.90 lakh"), (10, "₹1.00 crore"), (-250, "(25.00 crore)"), (-0.5, "(5.00 lakh)"),
    (12_345_678, "₹12,34,567.80 crore")])
def test_an_amount_is_said_as_an_indian_reader_says_it(mn, said):
    assert money(mn) == said


@pytest.mark.parametrize("changes,want", [
    ({}, 61.33), ({"offer.priceBand": {"floor": 120, "cap": 130}}, None), ({"capitalStructure.sharesOutstanding": 11_000_000}, None), ({FRESH: {}}, None)])
def test_the_net_asset_value_after_an_issue_at_a_fixed_price(changes, want):
    got = company(**{"offer.mechanism": "FIXED_PRICE", "offer.priceBand": {"fixedPrice": 130}} | changes).nav_after()
    assert (got and round(got, 2)) == want


# ------------------------------------------------------------------ what is on offer

@pytest.mark.parametrize("changes,kind,said", [
    ({}, "Fresh Issue", ["a fresh issue of up to 40,00,000 Equity Shares aggregating up to ₹ 520.00 million by our Company (the “Fresh Issue”)"]),
    ({SELL: [{"sellerName": "Manoj Saini", "shares": 1000}]}, "Fresh Issue and Offer for Sale", ["a fresh issue", "an offer for sale of up to 1,000 Equity Shares aggregating up to ₹ [●] million by Manoj Saini"]),
    ({FRESH: {"shares": 0, "amountMn": 0}, SELL: [{"sellerName": "Manoj Saini", "shares": 1000, "amountMn": 5}]}, "Offer for Sale", ["an offer for sale of up to 1,000 Equity Shares aggregating up to ₹ 5.00"]),
    ({FRESH: {"shares": 0, "amountMn": 0}, SELL: []}, "[●]", ["[●]"]), ({FRESH: {}, SELL: None}, "[●]", ["[●]"]), ({FRESH: {}, SELL: []}, "[●]", ["a fresh issue of up to [●] Equity Shares"]),
    ({SELL: None}, "[●]", ["a fresh issue of up to 40,00,000", "[●]"])])
def test_what_is_on_offer(changes, kind, said):
    iss = company(**changes)
    got = parts.pieces(iss)
    assert parts.offer(iss)["type"] == kind and len(got) == len(said)
    for one, start in zip(got, said):
        assert one.startswith(start)
    assert text(iss) and text(iss, preview.render_dap)                          # both documents are written whatever is on offer


@pytest.mark.parametrize("base,provisions", [(DEMO, ("230(2)", "230(3)", "Regulations 236 and 238", "239", "260", "262")), (MAIN, ("7(2)", "7(3)", "Regulations 14 and 16", "17", "40", "41"))])
def test_the_terms_of_each_board_are_its_own(base, provisions):
    iss = company(base)
    told = [*parts.general_purposes(iss), *parts.lock_in(iss), parts.underwriting(iss), parts.monitoring(iss)]
    assert len(told) == len(provisions)
    for sentence, provision in zip(told, provisions):
        assert re.search(rf"\b{provision}(?!\d)" if provision[0] == "R" else rf"\bRegulation {re.escape(provision)}(?!\d)", sentence), (provision, sentence)


@pytest.mark.parametrize("base,limit", [(DEMO, 500), (MAIN, 1000)])
def test_when_somebody_has_to_watch_the_use_of_the_money(base, limit):
    def said(**changes):
        return parts.monitoring(company(base, **{"objects.monitoringAgencyRequired": None} | changes))
    assert "is not required" in said(**{FRESH: {"amountMn": limit}}) and "will be appointed" in said(**{FRESH: {"amountMn": limit + 0.1}})
    assert "will be appointed" in said(**{FRESH: {"amountMn": 1}, "objects.monitoringAgencyRequired": True})
    assert "which is ₹ [●] million" in said(**{FRESH: {}}) and "does not receive any proceeds" in said(**{FRESH: {"amountMn": 0}})


BIDDING = re.compile(r"\bBid(?!har)|\bbidd|\b[Bb]ook[ -][Bb]uil|\bBOOK (?:BUILT|RUNNING)|[Rr]ed [Hh]erring|RED HERRING|Price Band|[Cc]ut-[Oo]ff Price|Floor Price|Cap Price|\bBRLM")
OWN_WORDS = {"business.overview": "We make garments.", "business.geographies": {}, "objects.merchantBankerFees": None, "objects.issueExpenses": []}


@pytest.mark.parametrize("which", [preview.render, preview.render_dap])
@pytest.mark.parametrize("platform", ["BSE_SME", "MAINBOARD"])
def test_an_issue_at_a_fixed_price_has_applicants_and_no_bids(platform, which):
    at = {"offer.platform": platform, "offer.priceBand": {"fixedPrice": 130}} | OWN_WORDS
    fixed, built = (chapters(company(**at | {"offer.mechanism": m}), which) for m in ("FIXED_PRICE", "BOOK_BUILT"))
    assert [(c, line[:300]) for c, lines in fixed.items() for line in lines if BIDDING.search(line)] == []
    assert sum(bool(BIDDING.search(line)) for lines in built.values() for line in lines) > 3
    if which is preview.render:
        assert "Who Can Apply" in fixed["Issue Procedure"] and "Who Can Bid" in built["Issue Procedure" if platform == "BSE_SME" else "Offer Procedure"]


# ------------------------------------------------------------------ only the law of its own board

@pytest.mark.parametrize("which", [preview.render, preview.render_dap])
@pytest.mark.parametrize("base", [DEMO, EMPTY, MAIN, {"offer": {"platform": "MAINBOARD", "mechanism": "BOOK_BUILT"}}], ids=["SME", "SME, empty", "main board", "main board, empty"])
def test_a_document_names_only_regulations_of_its_board(base, which):
    iss = Issuer(base)
    said = text(iss, which)
    numbers = {int(n) for pair in re.findall(r"\bRegulations? (\d+)(?:\(\w+\))*(?:,? (?:and|to|or) (\d+))?", said) for n in pair if n}
    assert numbers and {n for n in numbers if (4 <= n <= 226 if iss.is_sme else 227 <= n <= 281)} == set()
    assert ("Chapter IX" in said) == iss.is_sme and (iss.is_sme or not re.search(r"\bSME\b|EMERGE|Emerge|Market Maker", said))


# ------------------------------------------------------------------ papers in hand, papers to come

def test_every_consent_has_words():
    for platform in ("BSE_SME", "MAINBOARD"):
        iss = company(evidence={}, **{"offer.platform": platform, "offer.components.offerForSale": [{"sellerName": "Manoj Saini", "shares": 1000}]})
        said = " ".join(parts.consents(iss))
        assert "have given their consent" not in said and "will be obtained prior to the filing of this Draft Red Herring Prospectus: " in said
    wanted = {s.id for s in evidence.CATALOGUE if s.kind == "consent"}
    everybody = company(evidence={"consents": [{"id": c, "status": "received"} for c in wanted]})
    said = " ".join(parts.consents(everybody))
    assert "will be obtained" not in said and said.count(";") == len([s for s in evidence.assess(everybody) if s.spec.kind == "consent" and s.status == "received"]) - 1 > 5


def test_only_papers_in_hand_are_certain():
    """An eligibility certificate, an audit committee's approval or an arm's length opinion that nobody holds is not claimed."""
    with_all, without = text(company()), text(company(evidence={}))
    for claim in ("is in compliance with the conditions specified in Regulation 230", "The break-up has been certified by an independent chartered accountant"):
        assert claim in with_all and claim not in without, claim


def test_a_draft_is_not_signed():
    for base in (DEMO, MAIN, EMPTY):
        said = text(Issuer(base)) + text(Issuer(base), preview.render_dap)
        assert "to be signed by the board of directors" in said.lower()
        assert re.findall(r".*(?:Sd/-|\[MOCK\]|\bnan\b|\{\{|\bNone\b(?! of )).*", said) == []


# ------------------------------------------------------------------ chapters

def test_money_used_is_no_negative_money_earned():
    now = DEMO["financials"]["periods"]
    for value, said in ((-7.84, "net cash used in operating activities was ₹ 7.84 million"), (7.84, "net cash generated from operating activities was ₹ 7.84 million"),
                        (None, "net cash generated from operating activities was ₹ [●] million")):
        iss = company(**{"financials.periods": [p | {"cashFlowOperatingMn": value} for p in now]})
        assert said in text(iss).replace("Net cash", "net cash")


def test_until_when_a_licence_is_valid():
    def row(**end):
        iss = company(**{"legal.governmentApprovals": [{"approval": "Fire clearance", "status": "obtained", "authority": "Fire Service", "registrationNumber": "F-1", "issuedOn": "2024-01-02"} | end]})
        return next(line for line in chapters(iss)["Government and Other Approvals"] if "Fire clearance" in line)
    assert "Valid until cancelled" in row(validUntil=None) and "March 31, 2027" in row(validUntil="2027-03-31")
    assert "Valid until cancelled" not in row() and "[●]" in row()


def test_a_directors_case_is_not_the_companys():
    case = {"category": "criminal", "direction": "against", "forum": "Court of the Chief Judicial Magistrate", "brief": "A complaint.", "caseNumber": "7/2025"}
    heads = {}
    for who in ("company", "directors", "promoters"):
        lines = chapters(company(**{"legal.litigationDetails": [case | {"entityClass": who}]}))["Outstanding Litigation and Material Developments"]
        at = next(i for i, line in enumerate(lines) if "7/2025" in line)
        heads[who] = next(line for line in reversed(lines[:at]) if re.search(r"\bagainst\b", line, re.I) and len(line) < 120)
    assert re.search(r"our Company", heads["company"], re.I) and re.search(r"our Directors", heads["directors"], re.I) and re.search(r"our Promoters", heads["promoters"], re.I), heads


def test_the_outline_of_the_laws_says_that_it_is_general():
    def said(laws):
        return "\n".join(chapters(company(**{"legal.keyRegulations": laws}))["Key Regulations and Policies"])
    general = "The laws that apply especially to the business of our Company are [●]."
    assert general in said(None) and general not in said([]) and general not in said([{"name": "Legal Metrology Act, 2009"}]) and "Legal Metrology Act, 2009" in said([{"name": "Legal Metrology Act, 2009"}])
    assert len(key_regulations(Issuer(EMPTY))[1]) > 3


# ------------------------------------------------------------------ files

@pytest.mark.parametrize("base", [EMPTY, {"offer": {"platform": "MAINBOARD", "mechanism": "FIXED_PRICE"}}])
def test_a_company_without_a_name_gets_its_files(base, tmp_path):
    iss = Issuer(copy.deepcopy(base))
    for name, build in (("p.docx", prospectus.build_prospectus), ("d.docx", dap.build_dap)):
        build(iss, tmp_path / name)
        read = Document(str(tmp_path / name))
        assert len(read.paragraphs) > 60 and any("[●]" in p.text for p in read.paragraphs)
    assert "<html" in report.to_html(run_all(iss), iss.legal_name, "")
