"""The rules that turn on a number in the law: right number, right base, right side of the line."""
import copy
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from ipo_setu import clock, evidence, policy, sectors
from ipo_setu.docgen.dap import summaries
from ipo_setu.knowledge.law import library as law
from ipo_setu.languages import cin_codes, regional_language
from ipo_setu.model import Issuer
from ipo_setu.policy.compare import _apart, compare, rules_for
from ipo_setu.policy.replaced import replaced
from ipo_setu.validation.engine import registered, run_all

DEMO = json.loads((Path(__file__).resolve().parents[1] / "data" / "demo-norspin.json").read_text("utf-8"))


@pytest.fixture(autouse=True)
def private(tmp_path, monkeypatch):
    monkeypatch.setenv("LIBRARY_DIR", str(tmp_path))


def company(**at) -> Issuer:
    """The demo company with some answers changed: company(**{"objects.otherFinanceMn": 100})."""
    d = copy.deepcopy(DEMO)
    for path, v in at.items():
        *up, last = path.split(".")
        node = d
        for k in up:
            node = node.setdefault(k, {})
        node[last] = v
    return Issuer(d)


def ruling(iss, rule_id):
    found = [f for f in run_all(iss) if f.rule_id == rule_id]
    order = ["RED", "NEEDS_INPUT", "AMBER", "INFO", "GREEN"]
    return min((f.severity for f in found), key=order.index, default=None)


GCP = {"kind": "general_corporate", "particulars": "General corporate purposes"}
BUY = {"kind": "inorganic_growth", "particulars": "Acquisition, target to be identified"}


def money_plan(gcp, buy=None, fresh=520.0, ofs=0.0):
    items = [{**GCP, "amountMn": gcp}] + ([{**BUY, "amountMn": buy}] if buy is not None else [])
    sellers = [{"sellerName": "Manoj Saini", "sellerType": "Promoter Selling Shareholder", "shares": 100, "amountMn": ofs}] if ofs else []
    return company(**{"objects.items": items, "offer.components": {"freshIssue": {"amountMn": fresh, "shares": 4000000},
                                                                  "offerForSale": sellers}})


@pytest.mark.parametrize("gcp,fresh,ofs,want", [
    (78.0, 520, 0, "GREEN"), (78.1, 520, 0, "RED"),             # 15% of ₹52 crore
    (100.0, 900, 0, "GREEN"), (100.1, 900, 0, "RED"),           # the ₹10 crore ceiling
    (78.1, 520, 100, "RED"),                                    # money for sellers is not raised by the issuer
])
def test_general_corporate_purposes(gcp, fresh, ofs, want):
    assert ruling(money_plan(gcp, fresh=fresh, ofs=ofs), "OS-01") == want


def test_the_ten_crore_ceiling_goes_when_notified():
    with policy.using(upcoming=True):
        assert ruling(money_plan(100.1, fresh=900), "OS-01") == "GREEN"


@pytest.mark.parametrize("gcp,buy,want", [
    (50, 125, "GREEN"),         # 24% alone, 33.7% together: the old check wrongly failed this at 25% together
    (50, 131, "RED"),           # 25.2% alone
    (70, 115, "RED"),           # 35.6% together
])
def test_unidentified_acquisitions(gcp, buy, want):
    assert ruling(money_plan(gcp, buy), "OS-17") == want


@pytest.mark.parametrize("answers,want", [
    ({}, "NEEDS_INPUT"), ({"capitalStructure.requiredHoldingsDematerialised": True}, "GREEN"),
    ({"capitalStructure.requiredHoldingsDematerialised": False}, "RED")])
def test_demat(answers, want):
    assert ruling(company(**answers), "EL-14") == want


def test_one_paper_holding_by_a_promoter_is_enough():
    d = copy.deepcopy(DEMO)
    d["capitalStructure"]["requiredHoldingsDematerialised"] = True
    d["capitalStructure"]["holders"][0]["dematerialised"] = False
    assert ruling(Issuer(d), "EL-14") == "RED"


@pytest.mark.parametrize("shares,want", [(4000000, "GREEN"), (3500000, "AMBER"), (3000000, "RED")])
def test_minimum_public_offer(shares, want):
    # 10,072,581 shares exist and 202,000 are set aside: 28.4% gross; 25.8% gross but 24.3% net; 22.9%
    assert ruling(company(**{"offer.components.freshIssue": {"amountMn": 520.0, "shares": shares}}), "OS-06") == want


@pytest.mark.parametrize("other,firm,want", [(0, None, "GREEN"), (None, None, "NEEDS_INPUT"), (100, None, "NEEDS_INPUT"),
                                             (100, 75, "GREEN"), (100, 74, "RED")])
def test_firm_finance(other, firm, want):
    assert ruling(company(**{"objects.otherFinanceMn": other, "objects.firmlyArrangedMn": firm}), "OS-20") == want


@pytest.mark.parametrize("low,high,want", [(100, 120, "GREEN"), (100, 121, "RED"), (9, 10, "RED")])
def test_price_band(low, high, want):
    assert ruling(company(**{"offer.priceBand": {"floor": low, "cap": high}}), "OS-21") == want


@pytest.mark.parametrize("converted,draft,now,then", [
    ("2025-05-15", "2026-08-08", "RED", "GREEN"),       # full year ends March 2027; four quarters end June 2026
    ("2025-04-01", "2026-04-01", "GREEN", "GREEN"), ("2025-07-02", "2026-08-08", "RED", "RED")])
def test_waiting_after_conversion(converted, draft, now, then):
    iss = company(**{"identity.priorEntityType": "llp", "identity.conversionFromPriorEntityDate": converted,
                     "offer.documentDates.draftDate": draft})
    assert ruling(iss, "EL-10") == now
    with policy.using(upcoming=True):
        assert ruling(iss, "EL-10") == then


def test_accounts_too_old():
    assert ruling(company(), "CP-06") == "AMBER"                                                     # to 31 Jan, draft in August
    assert ruling(company(**{"offer.documentDates.draftDate": "2026-03-01"}), "CP-06") == "GREEN"    # opens by 31 July


def test_comparison_shows_what_the_december_decision_does():
    got = compare(company(**{"intermediaries.underwriters": []}))
    rows = {r["ruleId"]: r for r in got["rows"]}
    assert rows["OS-04"]["effect"] == "easier" and rows["OS-04"]["changes"] == ["underwriting"]
    assert rows["EL-01"]["changes"] == ["market-cap"] and "EL-14" not in rows
    small = compare(company(**{"offer.components.freshIssue": {"amountMn": 60.0, "shares": 4000000}}))
    assert next(r for r in small["rows"] if r["ruleId"] == "OS-07")["then"]["severity"] == "AMBER"


def test_every_provision_a_rule_cites_is_in_the_library():
    for r in registered():
        for ref in r["refs"]:
            assert law().holds(*ref.split("#")), (r["rule_id"], ref)


def test_a_changed_provision_leads_to_its_checks():
    assert [r["rule_id"] for r in rules_for(["icdr-2018#Reg 230(2)"])] == ["OS-01"]
    assert {r["rule_id"] for r in rules_for(["icdr-2018#Reg 230"])} >= {"OS-01", "OS-02", "OS-17", "EL-14", "EL-15", "OS-20"}


def test_no_rule_crashes_on_an_empty_company():
    from api import get_blank
    assert not [f for f in run_all(Issuer(get_blank())) if "could not be evaluated" in f.message]


@pytest.mark.parametrize("state,language", [("Gujarat", "Gujarati"), ("TAMIL NADU", "Tamil"), ("Orissa", "Odia"), ("Delhi", "Hindi"),
                                            ("Jammu & Kashmir", "Urdu"), ("Atlantis", ""), (None, "")])
def test_regional_language(state, language):
    assert regional_language(state) == language


# ------------------------------------------------------------------ what is missing is asked for, what is known decides

ACCOUNTS, NOBODY = copy.deepcopy(DEMO["financials"]["periods"]), []
SHARES, FRESH, SELL = "capitalStructure.sharesOutstanding", "offer.components.freshIssue", "offer.components.offerForSale"


def seller(shares=None, amount=None, name="Manoj Saini"):
    return [{"sellerName": name, "sellerType": "Promoter Selling Shareholder", "shares": shares, "amountMn": amount}]


def year(period_id, **values):
    return {"financials.periods": [p | values if p["periodId"] == period_id else p for p in ACCOUNTS]}


def uses(*amounts, cost=0, general=...):
    items = [{"kind": "capex", "particulars": f"Machine {i + 1}", "amountMn": a} for i, a in enumerate(amounts)]
    return {"objects.items": items + ([] if general is ... else [{**GCP, "amountMn": general}]), "objects.issueExpenses": [{"particulars": "Fees", "amountMn": cost}] if cost else []}


def holders(**categories):
    """The register with other categories or numbers: holders(Manoj={"shares": None})."""
    return {"capitalStructure.holders": [h | categories.get(h["name"].replace(" ", "_"), {}) for h in DEMO["capitalStructure"]["holders"]]}


@pytest.mark.parametrize("rule_id,changes,want,said", [
    # the size of the company: shares there are today, and the new ones
    ("EL-01", {SHARES: None, "financials.periods": []}, "NEEDS_INPUT", "number of shares there are today"),
    ("EL-01", {SHARES: 21_000_000}, "GREEN", "₹25.00 crore"), ("EL-01", {SHARES: 21_000_001}, "RED", "limit ₹25.00 crore"),
    ("EL-01", {SHARES: 25_000_001}, "RED", "before the issue is already"),
    ("EL-01", {FRESH: {}}, "AMBER", "not fixed yet"), ("EL-01", {FRESH: {"shares": 0, "amountMn": 0}, SELL: seller(1000)}, "GREEN", "₹10.07 crore"),
    # an offer for sale: half of what the seller holds, a fifth of the issue
    ("EL-04", {SELL: None}, "NEEDS_INPUT", "or that nobody does"), ("EL-04", {SELL: NOBODY}, "GREEN", "Nobody sells"),
    ("EL-04", {FRESH: {"shares": 4_000_000}, SELL: seller(1_000_000)}, "GREEN", "20.00% of the total issue"),
    ("EL-04", {FRESH: {"shares": 4_000_000}, SELL: seller(1_000_001)}, "RED", "of the total issue (limit 20%)"),
    ("EL-04", {FRESH: {"shares": 40_000_000}, SELL: seller(2_950_001)}, "RED", "limit 50%"),
    ("EL-04", {SELL: seller()}, "NEEDS_INPUT", "Enter how many shares Manoj Saini sells"),
    ("EL-04", {SELL: seller(1000, name="Somebody Else")}, "NEEDS_INPUT", "not in the shareholder register"),
    ("EL-04", {FRESH: {"shares": 0, "amountMn": 0}, SELL: seller(1000)}, "RED", "100.00% of the total issue"),
    ("EL-04", {FRESH: {"amountMn": 520}, SELL: seller(1000)}, "AMBER", "cannot be computed until pricing"),
    # promoters who changed
    ("EL-06", {"legal.regulatoryDeclarations.promoterChangeLastYear": None}, "NEEDS_INPUT", "all promoters changed or a new promoter"),
    ("EL-06", {"legal.regulatoryDeclarations.promoterChangeLastYear": True, "legal.regulatoryDeclarations.promoterChangeDate": "2026-01-10"}, "RED", "within the last year"),
    ("EL-06", {"legal.regulatoryDeclarations.promoterChangeLastYear": False, "legal.regulatoryDeclarations.promoterChangeDate": "2026-01-10"}, "NEEDS_INPUT", "One of the two must be wrong"),
    ("EL-06", {"legal.regulatoryDeclarations.promoterChangeLastYear": False, "legal.regulatoryDeclarations.promoterChangeDate": "2020-01-10"}, "GREEN", "No complete change"),
    # the size of the issue
    ("EL-08", {FRESH: {"amountMn": 99.9}}, "AMBER", "below the ₹10.00 crore"), ("EL-08", {FRESH: {"amountMn": 100}}, "GREEN", "meets"),
    ("EL-08", {FRESH: {}}, "NEEDS_INPUT", "The size of the issue is not complete"), ("EL-08", {FRESH: {"amountMn": 100}, SELL: seller(1000)}, "GREEN", "meets"),
    ("EL-08", {FRESH: {"amountMn": 50}, SELL: seller(1000)}, "NEEDS_INPUT", "not complete"),
    # borrowings up to three times the net worth, except for lenders
    ("EL-13", year("FY2025", netWorthMn=100, totalBorrowingsMn=300), "GREEN", "3.00:1"), ("EL-13", year("FY2025", netWorthMn=100, totalBorrowingsMn=301), "RED", "3.01:1"),
    ("EL-13", year("FY2025", netWorthMn=None), "NEEDS_INPUT", "not on record for FY2025"), ("EL-13", year("FY2025", netWorthMn=-1), "RED", "negative or nil net worth"),
    ("EL-13", year("FY2025", netWorthMn=100, totalBorrowingsMn=900) | {"business.sectors": ["nbfc"]}, "INFO", "which you say yours is"),
    ("EL-13", year("FY2025", netWorthMn=100, totalBorrowingsMn=900) | {"business.overview": "Our Company is a non-deposit taking NBFC engaged in lending to micro enterprises."}, "AMBER", "say so under the trades"),
    ("EL-13", year("FY2025", netWorthMn=100, totalBorrowingsMn=900) | {"business.overview": "We manufacture garments. We have a cash credit facility with two banks and pay by net banking."}, "RED", "9.00:1"),
    # loans of the promoters may not be repaid from the issue
    ("OS-02", {"objects.items": [{"kind": "debt_repayment", "particulars": "Repayment of unsecured loans from our promoters", "amountMn": 10}]}, "RED", "loans from our promoters"),
    ("OS-02", {"objects.items": [{"kind": "debt_repayment", "particulars": "Repayment of loans availed from our Directors", "amountMn": 10}]}, "RED", "repays a loan"),
    ("OS-02", {"objects.items": [{"kind": "debt_repayment", "particulars": "Repayment of a promoter loan", "amountMn": 10}]}, "RED", "repays a loan"),
    ("OS-02", {"objects.items": [{"kind": "debt_repayment", "particulars": "Repayment of term loans", "amountMn": 10, "detail": {"lenders": "HDFC Bank and Manoj Saini"}}]}, "RED", "Manoj Saini is named among the lenders"),
    ("OS-02", {"objects.items": [{"kind": "debt_repayment", "particulars": "Repayment of term loans of HDFC Bank. None of these loans is from a promoter.", "amountMn": 10}]}, "AMBER", "Confirm with lender certificates"),
    ("OS-02", {"objects.items": [{"kind": "debt_repayment", "particulars": "Repayment of a bank loan guaranteed by our promoters", "amountMn": 10}]}, "AMBER", "Confirm with lender certificates"),
    ("OS-02", {"objects.items": [{"kind": "capex", "particulars": "New machines", "amountMn": 10}]}, "GREEN", "no borrowing-repayment"),
    # what the promoters keep
    ("OS-03", holders(Manoj_Saini={"shares": 700_000}), "NEEDS_INPUT", "does not say who holds"),
    ("OS-03", holders(Manoj_Saini={"shares": 700_000}, Other_public_shareholders={"shares": 572_581 + 5_200_000}), "RED", "19.90%"),
    ("OS-03", {SELL: seller()}, "NEEDS_INPUT", "Enter how many shares Manoj Saini sells"),
    ("OS-03", {FRESH: {"amountMn": 520}}, "AMBER", "depends on the number of new shares"), ("OS-03", {}, "GREEN", "locked in for 3 years"),
    # shares on offer, and room for 200 allottees at ₹2 lakh each
    ("OS-06", {FRESH: {"shares": 0, "amountMn": 0}, SELL: NOBODY}, "NEEDS_INPUT", "No shares are on offer"), ("OS-06", {SELL: seller()}, "NEEDS_INPUT", "needed to test"),
    ("OS-07", {FRESH: {"amountMn": 39.9}}, "RED", "minimum of 200 allottees cannot be met"), ("OS-07", {FRESH: {"amountMn": 40}}, "AMBER", "margin is thin"),
    ("OS-07", {FRESH: {"amountMn": 80}}, "GREEN", "comfortably above"), ("OS-07", {FRESH: {"amountMn": 39.9}, SELL: seller(1000)}, "NEEDS_INPUT", "has room for 200 allottees"),
    # the uses of the money and the fresh issue of ₹52 crore
    ("OS-13", uses(521), "RED", "more than the fresh issue"), ("OS-13", uses(200, None), "NEEDS_INPUT", "Enter an amount for Machine 2"), ("OS-13", uses(520), "GREEN", "the whole fresh issue"),
    ("OS-13", uses(500, cost=20), "GREEN", "the whole fresh issue"), ("OS-13", uses(500, cost=27), "AMBER", "have the company pay the cost from its own funds"),
    ("OS-13", uses(400, cost=27), "AMBER", "without a use"), ("OS-13", uses(450, cost=27, general=None), "INFO", "leaves ₹4.30 crore"),
    ("OS-01", uses(450, general=None), "AMBER", "not fixed yet"), ("OS-01", uses(400, cost=27, general=None), "AMBER", "Say what the rest is for, or raise less"),
    # somebody watches how more than ₹50 crore are used
    ("OS-18", {FRESH: {"amountMn": 500}, "objects.monitoringAgencyRequired": None}, "INFO", "no monitoring agency is needed"), ("OS-18", {FRESH: {"amountMn": 500.1}, "objects.monitoringAgencyRequired": None}, "NEEDS_INPUT", "whether one is being appointed"),
    ("OS-18", {FRESH: {"amountMn": 500.1}, "objects.monitoringAgencyRequired": False}, "RED", "none is on record"),
    ("OS-18", {FRESH: {"amountMn": 500.1}, "objects.monitoringAgencyRequired": True}, "GREEN", "recorded as required"),
    # transactions with related parties
    ("CS-11", {"financials.relatedParty": {"byPeriod": {"FY2025": 5}, "transactions": [{"party": "A", "byPeriod": {"FY2025": 3}}, {"party": "B", "byPeriod": {}}]}}, "NEEDS_INPUT", "B in FY2025"),
    ("CS-11", {"financials.relatedParty": {"byPeriod": {"FY2025": 5}, "transactions": [{"party": "A", "byPeriod": {"FY2025": 6}}, {"party": "B", "byPeriod": {}}]}}, "RED", "itemised ₹60.00 lakh vs stated ₹50.00 lakh"),
    ("CS-11", {"financials.relatedParty": {"byPeriod": {"FY2025": 5}, "transactions": [{"party": "A", "byPeriod": {"FY2025": 5}}]}}, "GREEN", "tie to the 1 itemised transaction across 1 period"),
    ("CS-15", {"objects.merchantBankerFees": {"fixedFeeMn": 8, "successFeeMn": 4, "otherFeeMn": 1, "totalFeeMn": 13}}, "GREEN", "fees of the merchant banker"),
    ("CS-15", {"objects.merchantBankerFees": {"fixedFeeMn": 8, "successFeeMn": 4, "otherFeeMn": 0, "totalFeeMn": 13}}, "RED", "given as ₹1.30 crore, but the parts add up to ₹1.20 crore"),
    ("CS-15", {"objects.merchantBankerFees": {"fixedFeeMn": 8, "successFeeMn": 6, "otherFeeMn": None, "totalFeeMn": 13}}, "RED", "add up to ₹1.40 crore"),
    ("CS-15", {"objects.issueExpensesMn": 30, "objects.issueExpenses": [{"particulars": "Banker", "amountMn": 13}, {"particulars": "Printing", "amountMn": 4}]}, "RED", "cost of the issue: the total is given as ₹3.00 crore"),
    ("CS-15", {"objects.issueExpensesMn": 17, "objects.issueExpenses": [{"particulars": "Banker", "amountMn": 13}, {"particulars": "Printing", "amountMn": 4}]}, "GREEN", "cost of the issue"),
    # sums where something is missing
    ("CS-01", holders(Manoj={"shares": None}), "NEEDS_INPUT", "missing for Manoj"), ("CS-01", holders(Manoj={"shares": 9_000_000}), "RED", "exceed"),
    ("CS-04", year("FY2025", ebitdaMn=0, operatingProfitMn=None), "RED", "stated EBITDA Nil"),
    ("CS-08", {"business.exports.byPeriod": {"FY2025": {"domesticMn": 1}}}, "NEEDS_INPUT", "sales abroad are missing"),
    # the number of the company
    ("CS-09", {"identity.registeredOffice.state": "HARYANA"}, "GREEN", "state"), ("CS-09", {"identity.registeredOffice.state": "Goa"}, "AMBER", "does not match"),
    # licences
    ("XD-07", {"legal.governmentApprovals": [{"approval": "Fire clearance", "status": "obtained", "validUntil": "2026-11-30"}]}, "AMBER", "Fire clearance on November 30, 2026"),
    ("XD-07", {"legal.governmentApprovals": [{"approval": "Fire clearance", "status": "obtained", "validUntil": "2026-12-01"}]}, "GREEN", "obtained"),
    ("XD-07", {"legal.governmentApprovals": [{"approval": "Fire clearance", "status": "obtained", "validUntil": None}]}, "GREEN", "obtained"),
    ("XD-07", {"legal.governmentApprovals": [{"approval": "Fire clearance"}]}, "NEEDS_INPUT", "Say whether you have"),
    ("XD-07", {"legal.governmentApprovals": [{"approval": "Fire clearance", "status": "not_yet_applied"}]}, "RED", "not yet been applied for"),
])
def test_verdicts(rule_id, changes, want, said, monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: dt.date(2026, 12, 1))
    iss = company(**changes)
    assert ruling(iss, rule_id) == want, [f.message for f in run_all(iss) if f.rule_id == rule_id]
    assert any(said in f.message for f in run_all(iss) if f.rule_id == rule_id and f.severity == want), [f.message for f in run_all(iss) if f.rule_id == rule_id]


@pytest.mark.parametrize("changes", [
    {"objects.merchantBankerFees": {"fixedFeeMn": 8, "successFeeMn": 4, "otherFeeMn": None, "totalFeeMn": 13}},
    {"objects.merchantBankerFees": {"fixedFeeMn": 8, "successFeeMn": 4, "otherFeeMn": 0, "totalFeeMn": None}},
    {"objects.issueExpensesMn": 30, "objects.issueExpenses": [{"particulars": "Banker", "amountMn": 13}, {"particulars": "Printing"}], "objects.merchantBankerFees": {"totalFeeMn": None}},
])
def test_cost_of_the_issue_with_a_part_still_open_is_no_contradiction(changes):
    """The part that is missing can be the rest, and without a total there is nothing to compare."""
    assert ruling(company(**changes), "CS-15") is None


# ------------------------------------------------------------------ court cases

LINE = {"entityClass": "company", "direction": "against", "category": "criminal", "count": 1, "amountMn": 2.0}
CASE = {"entityClass": "company", "direction": "against", "category": "criminal", "forum": "Court of the Chief Judicial Magistrate", "amountMn": 2.0}


@pytest.mark.parametrize("table,cases,want", [
    ([LINE], [CASE], "GREEN"), ([LINE], [], "NEEDS_INPUT"), ([LINE | {"count": 2}], [CASE], "NEEDS_INPUT"), ([LINE | {"count": "Nil"}], [CASE], "AMBER"), ([], [CASE], "AMBER"), ([], [], None),
    ([LINE], [CASE | {"amountMn": 3.0}], "AMBER"), ([LINE], [CASE | {"amountMn": "Not Quantifiable"}], "GREEN"), ([LINE | {"count": None}], [], None),
    ([LINE | {"category": "tax", "count": 5}], [], "GREEN"),                                    # tax claims may be given in numbers alone
    ([LINE, LINE | {"entityClass": "directors"}], [CASE], "NEEDS_INPUT"), ([LINE, LINE | {"direction": "by"}], [CASE, CASE | {"direction": "by"}], "GREEN")])
def test_every_case_that_is_counted_is_described(table, cases, want):
    assert ruling(company(**{"legal.litigation": table, "legal.litigationDetails": cases}), "CS-14") == want


# ------------------------------------------------------------------ laws that another has replaced

@pytest.mark.parametrize("name,on,old", [
    ("The Factories Act, 1948", "2026-12-01", "Factories Act, 1948"), ("Factories Act 1948 and the rules made thereunder", "2026-12-01", "Factories Act, 1948"),
    ("the factories act", "2026-12-01", "Factories Act, 1948"), ("The Factories Act, 1948", "2025-11-20", None), ("The Factories Act, 1948", "2025-11-21", "Factories Act, 1948"),
    ("Employees Provident Fund & Miscellaneous Provisions Act, 1952", "2026-12-01", "Employees' Provident Funds and Miscellaneous Provisions Act, 1952"),
    ("The Income Tax Act, 1961", "2026-04-01", "Income-tax Act, 1961"), ("The Income Tax Act, 1961", "2026-03-31", None), ("The Income-tax Act, 2025", "2026-12-01", None),
    ("The Income-tax Act", "2026-12-01", None),                                                 # may be the new one
    ("The Code on Wages, 2019", "2026-12-01", None), ("The Companies Act, 2013", "2026-12-01", None), ("Tamil Nadu Factories Welfare Rules", "2026-12-01", None)])
def test_replaced_laws(name, on, old):
    assert next((r.old for r in replaced(name, dt.date.fromisoformat(on))), None) == old


def test_two_laws_in_one_name_are_both_found():
    got = company(**{"legal.keyRegulations": [{"name": "Payment of Wages Act, 1936 and Minimum Wages Act, 1948"}], "offer.documentDates.draftDate": "2026-12-01"})
    said = next(f.message for f in run_all(got) if f.rule_id == "AD-04")
    assert "the Payment of Wages Act, 1936 and the Minimum Wages Act, 1948" in said and "the Code on Wages, 2019, in force since November 21, 2025" in said


def test_the_program_itself_names_no_replaced_law():
    """In the documents, the evidence list, the trades and the questions. The outline of the laws may say what the new Codes took the place of."""
    from ipo_setu import worklist
    from ipo_setu.docgen import preview
    from ipo_setu.docgen.prospectus_bp import key_regulations
    said, on = [], dt.date(2026, 12, 1)
    for data in ({"offer": {"platform": "BSE_SME", "mechanism": "BOOK_BUILT"}}, {"offer": {"platform": "MAINBOARD", "mechanism": "BOOK_BUILT"}}):
        iss = Issuer(data)
        said += [json.dumps(x, ensure_ascii=False) for x in (preview.render(iss)["blocks"], preview.render_dap(iss)["blocks"], worklist.build(iss), evidence.catalogue_for(iss))]
        said += [f"{f.message} {f.citation}" for f in run_all(iss)]
    said += [json.dumps([a.__dict__ for a in s.approvals], ensure_ascii=False, default=str) for s in sectors.CATALOGUE]
    outline = " ".join(text for _, text in key_regulations(Issuer({"offer": {"platform": "BSE_SME"}, "business": {"facilities": [{"kind": "manufacturing"}]}}))[1])
    assert "in place of the Income-tax Act, 1961" in outline
    found = {r.old for text in said for r in replaced(re.sub(r"in place of the Income-tax Act, 1961|\(earlier: [^)]*\)", "", text), on)}
    assert found == set()


# ------------------------------------------------------------------ the main board

MAIN = json.loads((Path(__file__).resolve().parents[1] / "data" / "pragyawan.json").read_text("utf-8"))


def main_board(**at) -> Issuer:
    return Issuer({**company(**at).d, "offer": {**company(**at).d["offer"], "platform": "MAINBOARD"}})


def of_the_other_board(refs, sme: bool) -> list[str]:
    """Regulations 227 to 281 are about SME issues, those from 4 to 58 about the main board."""
    numbers = [(r, int(m.group(1))) for r in refs if (m := re.search(r"Reg(?:ulation)? (\d+)", r))]
    return [r for r, n in numbers if (4 <= n <= 58 if sme else 227 <= n <= 281)]


@pytest.mark.parametrize("iss", [Issuer(MAIN), Issuer({"offer": {"platform": "MAINBOARD", "mechanism": "BOOK_BUILT"}}), company(), Issuer({"offer": {"platform": "NSE_EMERGE", "mechanism": "FIXED_PRICE"}})],
                         ids=["main board", "main board, empty", "SME", "SME, empty"])
def test_a_company_is_measured_by_the_regulations_of_its_own_board(iss):
    found, papers = run_all(iss), [s.spec for s in evidence.assess(iss) if s.status != "not_applicable"]
    assert len(found) > 25 and len(papers) > 25
    cited = [r for f in found for r in f.refs] + re.findall(r"ICDR Reg [^;]*|Reg \d+", " ".join(f"{f.citation}; " for f in found)) + [part for s in papers for part in s.citation.split(";")]
    assert of_the_other_board([c for c in cited if "scrr" not in c and "SCRR" not in c], iss.is_sme) == []


@pytest.mark.parametrize("rule_id,changes,want,said", [
    ("EL-01", {}, "INFO", "Regulation 6(1)"),
    ("OS-01", money_plan(130.0).d["objects"], "GREEN", "25% of the amount"), ("OS-01", money_plan(130.1).d["objects"], "RED", "25% of the amount"),
    ("OS-18", {FRESH: {"amountMn": 1000}, "objects.monitoringAgencyRequired": None}, "INFO", "within ₹100.00 crore"),
    ("OS-18", {FRESH: {"amountMn": 1000.1}, "objects.monitoringAgencyRequired": None}, "NEEDS_INPUT", "above ₹100.00 crore"),
    ("OS-20", {"objects.otherFinanceMn": 100, "objects.firmlyArrangedMn": 74}, "RED", "75%"), ("OS-20", {"objects.otherFinanceMn": None}, "NEEDS_INPUT", "Say how much money your plans need"),
    ("OS-03", {}, "GREEN", "(at least 20% needed)."), ("EL-02", {}, None, ""), ("EL-04", {}, None, ""), ("OS-04", {}, None, ""), ("OS-05", {}, None, "")])
def test_verdicts_on_the_main_board(rule_id, changes, want, said):
    iss = main_board(**(changes if any("." in k for k in changes) or not changes else {"objects": changes}))
    assert ruling(iss, rule_id) == want
    assert want is None or any(said in f.message for f in run_all(iss) if f.rule_id == rule_id), [f.message for f in run_all(iss) if f.rule_id == rule_id]


def test_the_evidence_list_knows_both_boards():
    def papers(iss):
        return {s.spec.id: s.spec for s in evidence.assess(iss) if s.status != "not_applicable"}
    sme, main = papers(company(evidence={})), papers(main_board(evidence={}))
    assert {"doc.site-visit-report", "agr.market-making"} <= sme.keys() and not {"doc.site-visit-report", "agr.market-making"} & main.keys()
    assert "Chapter IX" in sme["cert.eligibility"].title and "Chapter II " in main["cert.eligibility"].title
    assert evidence.BY_ID["cert.eligibility"].citation == "ICDR Reg 229 and 230"               # the list itself is never changed
    for iss, limit in ((company, 500), (main_board, 1000)):
        for amount, wanted in ((limit, False), (limit + 0.1, True)):
            assert ("agr.monitoring" in papers(iss(evidence={}, **{FRESH: {"amountMn": amount}, "objects.monitoringAgencyRequired": None}))) is wanted


# ------------------------------------------------------------------ which trade a company is in

TRADES = json.loads((Path(__file__).parent / "data" / "trades.json").read_text("utf-8"))


@pytest.mark.parametrize("text,want", TRADES["own"])
def test_the_trade_is_read_from_what_the_company_does(text, want):
    assert {s.id for s in sectors.detect(Issuer({"business": {"overview": text}}))} == set(want)


def test_real_descriptions_are_read_as_well_as_before():
    """17 companies that filed in 2026, paraphrased. Four of them are known to be read wrong: the company can choose its trades itself."""
    right = sum({s.id for s in sectors.detect(Issuer({"business": {"overview": text}}))} == set(want) for text, want in TRADES["real"])
    assert right >= 13


def test_what_the_company_says_about_its_trade_counts_more_than_the_guess():
    text = {"overview": "We manufacture tablets and capsules."}
    assert {s.id for s in sectors.detect(Issuer({"business": text}))} == {"manufacturing", "pharma"}
    assert {s.id for s in sectors.detect(Issuer({"business": text | {"sectors": ["food"]}}))} == {"food"}
    assert sectors.detect(Issuer({"business": text | {"sectors": []}})) == []                    # none of the trades on the list


@pytest.mark.parametrize("state,codes", [("Haryana", ["HR"]), ("TAMIL NADU", ["TN"]), ("Orissa", ["OR", "OD"]), ("New Delhi", ["DL"]), ("Jammu & Kashmir", ["JK"]), ("Atlantis", []), (None, [])])
def test_state_in_a_company_number(state, codes):
    assert cin_codes(state) == codes


# ------------------------------------------------------------------ how long a summary may be

def _with(place: str, text: str) -> Issuer:
    """The demo company with short summaries everywhere, and this text in one of them."""
    d = copy.deepcopy(DEMO)
    d["business"] = {"overview": "We make towels."}
    d["industry"]["summaryParagraphs"] = ["Towels are in demand."]
    d["people"]["promoters"] = [{**p, "bio": "A weaver by trade."} for p in d["people"]["promoters"]]
    d["objects"]["items"] = [{**i, "briefDescription": "New looms."} for i in d["objects"]["items"]]
    if place == "business":
        d["business"]["overview"] = text
    elif place == "industry":
        d["industry"]["summaryParagraphs"] = [text]
    elif place == "promoter":
        d["people"]["promoters"][0]["bio"] = text
    else:
        d["objects"]["items"][0]["briefDescription"] = text
    return Issuer(d)


@pytest.mark.parametrize("place, most, names", [
    ("business", 500, "summary of your business"), ("industry", 250, "summary of your industry"), ("promoter", 100, "description of"), ("object", 100, "summary of the object")])
def test_the_summaries_keep_to_the_words_the_law_allows(place, most, names):
    """Schedule VI, Part E, Annexure I. A text of exactly that many words is right, one word more is not. The sentences the
    program adds, on where the offices are, count as well."""
    text = lambda n: _with(place, " ".join(["towel"] * n))
    ours = max(words for what, words, *_ in summaries(text(most)) if names in what) - most
    said = lambda n: [f for f in run_all(text(n - ours)) if f.rule_id == "CP-11"]
    assert 0 <= ours < 60 and [f.severity for f in said(most)] == ["GREEN"]
    (long,) = said(most + 1)
    assert long.severity == "AMBER" and names in long.message and f"has {most + 1} words where the law allows {most}." in long.message and long.fields


def test_an_accepted_business_text_is_shortened_only_where_the_law_limits_it(client):
    """The abridged prospectus prints as much of it as 500 words allow, the full one all of it."""
    d = _with("business", "We make towels.").d
    paragraphs = [{"topic": f"Part {n}", "text": f"Part {n} says: " + " ".join(["towel"] * 117) + f" end{n}."} for n in range(1, 8)]
    d["narrative"] = {"businessOverview": {"paragraphs": paragraphs, "draftedBy": "me", "draftedAt": "2026-01-01", "acceptedBy": "Asha", "acceptedAt": "2026-01-02"}}
    short, whole = (json.dumps(client.post(f"/api/preview/{kind}", json=d).json(), ensure_ascii=False) for kind in ("dap", "prospectus"))
    assert [f"end{n}." in short for n in range(1, 8)] == [True] * 3 + [False] * 4
    assert all(f"end{n}." in whole for n in range(1, 8))


def test_two_long_messages_are_shown_without_what_is_the_same_in_both():
    same = "These papers are still missing: " + "the board resolution, " * 15 + "and others."
    assert _apart(f"{same} 6 papers come later. End.", f"{same} 7 papers come later. End.") == ("6 papers come later.", "7 papers come later.")
    assert _apart("6 papers. End.", "7 papers. End.") is None               # short enough to be read whole
    assert _apart(f"{same} End.", f"{same} 7 papers come later. End.") is None      # one only adds to the other
    assert _apart(same, same.replace("board", "audit committee's")) is None         # nothing in common to leave out
