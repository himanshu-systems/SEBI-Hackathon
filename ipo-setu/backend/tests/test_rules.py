"""The rules that turn on a number in the law: right number, right base, right side of the line."""
import copy
import json
from pathlib import Path

import pytest

from ipo_setu import policy
from ipo_setu.languages import regional_language
from ipo_setu.model import Issuer
from ipo_setu.policy.compare import compare, rules_for
from ipo_setu.validation.engine import registered, run_all

DEMO = json.loads((Path(__file__).resolve().parents[1] / "data" / "demo-norspin.json").read_text("utf-8"))
LAW = Path(__file__).resolve().parents[1] / "data" / "law"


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
    known = {}
    for r in registered():
        for ref in r["refs"]:
            source, name = ref.split("#")
            if source not in known:
                known[source] = {x for line in open(LAW / f"{source}.jsonl", encoding="utf-8")
                                 for x in [json.loads(line)["ref"], *json.loads(line)["refs"]]}
            assert any(k == name or k.startswith(name + "(") for k in known[source]), (r["rule_id"], ref)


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
