"""The banker's review: sign-off sticks to the words that were signed, and the record shows tampering."""
import copy
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from ipo_setu.docgen import preview
from ipo_setu.docgen.prospectus import CHAPTER_NUM, TOC, build_prospectus
from ipo_setu.docgen.dap import build_dap
from ipo_setu.knowledge.law import library as law
from ipo_setu.knowledge.store import NotFound
from ipo_setu.knowledge.textnorm import fold
from ipo_setu.model import Issuer
from ipo_setu.review.workspace import Reviews, altered_at, checklist, gate

DATA = Path(__file__).resolve().parents[1] / "data"
NORSPIN = json.loads((DATA / "demo-norspin.json").read_text("utf-8"))
MERIDIAN = json.loads((DATA / "demo-meridian.json").read_text("utf-8"))


@pytest.fixture
def review(library, monkeypatch):
    """A review with every chapter approved and every item ticked."""
    from ipo_setu.review import workspace
    real = workspace.summary
    monkeypatch.setattr(workspace, "summary", lambda f: {**real(f), "counts": {**real(f)["counts"], "RED": 0, "NEEDS_INPUT": 0}})
    _, wid = library.open()
    r = Reviews(library.store)
    s = r.open(wid, Issuer(NORSPIN))
    for sec in s["sections"]:
        r.update_section(wid, s["id"], sec["id"], status="approved", actor="A Banker")
    for item in s["checklist"]:
        r.tick(wid, s["id"], item["id"], True, actor="A Banker")
    return r, wid, s["id"]


def test_a_change_in_the_law_is_named_in_the_review(client):
    from ipo_setu.policy import watch
    me = {"X-Workspace": client.post("/api/workspace").json()["key"]}
    first = client.post("/api/review/init", json=NORSPIN, headers=me).json()
    assert first["lawChanges"] == []
    watch._change(lambda s: s["impact"].update({"icdr-2018": {
        "title": "ICDR Regulations", "to": "2027-01-05", "readAt": "2027-01-06", "provisions": [{"refs": ["Reg 229"], "rules": ["EL-01"]}], "numbers": []}}))
    assert client.get(f"/api/review/{first['id']}", headers=me).json()["lawChanges"] == [
        {"source": "icdr-2018", "title": "ICDR Regulations", "on": "2027-01-05", "why": "nobody has read the change here yet", "refs": ["Reg 229"]}]


def test_chapters_are_numbered_once_everywhere():
    nums = [n for _, n in TOC if n]
    assert nums == list(range(1, 37)) and len(CHAPTER_NUM) == 36
    outline = [c["num"] for c in preview.render(Issuer(NORSPIN))["chapters"] if c["level"] == 1]
    assert outline == nums


def test_a_finished_review_can_be_certified(review):
    r, wid, sid = review
    s = r.get(wid, sid)
    assert gate(s) == {**gate(s), "ready": True, "approved": 36, "checklistDone": len(checklist())}
    s = r.certify(wid, sid, actor="A Banker")
    assert s["certifiedBy"] == "A Banker" and s["audit"][-1]["action"] == "certified"


def test_certification_is_refused_while_anything_is_open(review):
    r, wid, sid = review
    r.update_section(wid, sid, "ch-11", status="flagged", comment="Check the object amounts", actor="A Banker")
    with pytest.raises(ValueError, match="1 chapter flagged"):
        r.certify(wid, sid, actor="A Banker")
    assert r.get(wid, sid)["audit"][-1]["action"] == "certify_blocked"


def test_a_change_reopens_only_the_chapters_it_touches(review):
    r, wid, sid = review
    r.certify(wid, sid, actor="A Banker")
    changed = copy.deepcopy(NORSPIN)
    changed["company" if "company" in changed else "identity"]["website"] = "https://example.com"
    changed["dividendPolicy"] = changed.get("dividendPolicy")
    s = r.open(wid, Issuer(changed))
    assert s["id"] == sid and not s["certifiedAt"]
    reopened = {x["title"] for x in s["sections"] if x["status"] == "in_review"}
    assert 0 < len(reopened) < 8 and all(x["changed"] for x in s["sections"] if x["title"] in reopened)
    said = [a["action"] for a in s["audit"][-2:]]
    assert said == ["text_changed", "certification_withdrawn"]
    # nothing changed this time, so nothing moves
    again = r.open(wid, Issuer(changed))
    assert len(again["audit"]) == len(s["audit"]) and sum(x["status"] == "approved" for x in again["sections"]) == 36 - len(reopened)


def test_two_people_working_at_once_lose_nothing(review):
    r, wid, sid = review
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda n: r.update_section(wid, sid, f"ch-{n % 36 + 1}", comment=f"note {n}"), range(72)))
    s = r.get(wid, sid)
    assert sum(len(x["comments"]) for x in s["sections"]) == 72 and altered_at(s["audit"]) is None


def test_an_edited_record_shows(review):
    r, wid, sid = review
    audit = r.get(wid, sid)["audit"]
    assert altered_at(audit) is None
    audit[10]["actor"] = "Someone Else"
    assert altered_at(audit) == 10


def test_a_review_opens_only_with_its_own_key(review, library):
    r, _, sid = review
    _, other = library.open()
    with pytest.raises(NotFound):
        r.get(other, sid)


def test_erasing_a_workspace_erases_its_review(review, library):
    r, wid, sid = review
    library.store.erase_workspace(wid)
    assert library.store.db.execute("SELECT count(*) FROM record").fetchone()[0] == 0


def test_each_checklist_item_stands_on_the_words_of_the_item_it_cites():
    """Its words must be in the numbered paragraph it names, not merely somewhere on the same form."""
    for i in checklist():
        text = " ".join(law().rows[k]["text"] for k in law().find("icdr-2018", i["ref"]))
        if n := re.search(r"item (\d+)", i["ref"]):
            start = text.index(f"({n[1]})")
            end = text.find(f"({int(n[1]) + 1})", start)
            text = text[start:end if end > 0 else None]
        assert fold(i["says"]) in fold(text), (i["id"], i["ref"])
        for c in i["checks"]:
            assert law().holds("icdr-2018", c), (i["id"], c)


def test_previews_at_the_same_time_do_not_mix(tmp_path):
    want = {k: json.dumps(preview.render(Issuer(d))) for k, d in (("n", NORSPIN), ("m", MERIDIAN))}

    def one(i):
        k = "nm"[i % 2]
        iss = Issuer(copy.deepcopy(NORSPIN if k == "n" else MERIDIAN))
        if i % 5 == 0:
            build_prospectus(iss, str(tmp_path / f"{i}.docx"))
        if i % 7 == 0:
            build_dap(iss, str(tmp_path / f"{i}d.docx"))
        return json.dumps(preview.render(iss)) == want[k]
    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(one, range(48)))
