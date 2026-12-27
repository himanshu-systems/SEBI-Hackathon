"""The numbers in the checks are the numbers in the law."""
import datetime as dt
import json
from pathlib import Path

import pytest

from ipo_setu import policy
from ipo_setu.knowledge.law import library
from ipo_setu.knowledge.textnorm import fold
from ipo_setu.policy import registry

LAW = Path(__file__).resolve().parents[1] / "data" / "law"


@pytest.fixture(autouse=True)
def private(tmp_path, monkeypatch):
    monkeypatch.setenv("LIBRARY_DIR", str(tmp_path))


def text_of(source: str, ref: str = "") -> str:
    rows = [json.loads(x) for x in open(LAW / f"{source}.jsonl", encoding="utf-8")]
    return " ".join(fold(r["text"]) for r in rows if not ref or ref == r["ref"] or ref in r["refs"]
                    or any(x.startswith(ref + "(") for x in [r["ref"], *r["refs"]]))


@pytest.mark.parametrize("p", [p for p in registry._shipped()[0] if p["basis"] == "law"], ids=lambda p: p["id"])
def test_number_is_in_the_notified_text(p):
    assert fold(p["quote"]) in text_of(p["source"], p["ref"]), "the quotation is not in the provision it cites"
    assert registry.states(p["quote"], p["value"], p["unit"]), "the quotation does not state the number"
    status = {s["id"]: s["status"] for s in json.loads((LAW / "manifest.json").read_text())["sources"]}
    assert status[p["source"]] == "in_force"


@pytest.mark.parametrize("c", policy.changes(), ids=lambda c: c["id"])
def test_change_is_in_the_board_decision(c):
    whole = text_of(c["decision"])
    assert fold(c["quote"]) in whole
    units = {p["id"]: p["unit"] for p in registry._shipped()[0]}
    for pid, v in c["sets"].items():
        if v not in (None, 0, 0.5):         # "removed", "every issue", "six months"
            assert registry.states(c["quote"] + " " + whole, v, units[pid]), pid
    law = {r for x in open(LAW / "icdr-2018.jsonl", encoding="utf-8") for r in [json.loads(x)["ref"], *json.loads(x)["refs"]]}
    for ref in c["affects"]:
        assert any(r == ref or r.startswith(ref + "(") or ref.startswith(r + "(") for r in law), ref


def test_transition_is_quoted():
    assert fold(registry.transition()["quote"]) in text_of("sebi-board-2026-12-22")


def test_a_question_about_any_change_can_be_led_to_sebis_words():
    """The words of every change stand in one passage of the decision, and the words people use for it stay in the house."""
    changes = json.loads((LAW.parent / "policy" / "changes.json").read_text("utf-8"))
    for name in [c["id"] for c in changes["items"]] + ["decided", "applies"]:
        source, words = registry.in_words([name])
        assert words and all(library().saying(source, w) for w in words), name
    assert all(c["ask"] for c in changes["items"]) and not any("ask" in c for c in [*registry.changes(), registry.transition()])


def test_regimes():
    assert policy.share("gcp_share") == 0.15 and policy.mn("gcp_ceiling") == 100
    with policy.using(upcoming=True):
        assert policy.share("gcp_share") == 0.15 and policy.mn("gcp_ceiling") is None
        assert policy.value("min_allottees") == 500 and policy.mn("monitoring_threshold") == 0
    assert policy.value("min_allottees") == 200
    with policy.using(on="2024-06-01"):
        assert policy.value("min_allottees") == 50 and policy.share("gcp_share") == 0.25


def test_an_update_needs_a_name_a_date_and_words_that_state_the_number():
    q = "the number of allottees in an initial public offer is less than five hundred"
    for bad in ({"by": " "}, {"quote": "five hundred"}, {"quote": q.replace("five", "four")}, {"effective": "soon"}):
        with pytest.raises(ValueError):
            registry.approve("min_allottees", 500, **{"effective": "2027-01-15", "quote": q, "source": "Gazette", "by": "A", **bad})
    registry.approve("min_allottees", 500, effective="2027-01-15", quote=q, source="Gazette", by="A. Reviewer")
    with policy.using(on=dt.date(2027, 1, 14)):
        assert policy.value("min_allottees") == 200
    with policy.using(on="2027-01-15"):
        p = policy.parameter("min_allottees")
        assert p["value"] == 500 and p["approvedBy"] == "A. Reviewer"
    assert next(c for c in policy.changes() if c["id"] == "allottees")["notified"]


def test_coming_is_found_by_provision():
    assert [c["id"] for c in policy.coming("Reg 230(2)")] == ["gcp"]
    assert {c["id"] for c in policy.coming("Reg 238")} == {"lock-in-promoters"}
    assert policy.coming("Reg 230(1)(d)") == []
