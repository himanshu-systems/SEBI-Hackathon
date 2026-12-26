"""When SEBI amends a regulation: it is noticed, explained, and nothing keeps passing on the old words."""
import copy
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

os.environ.setdefault("EMBEDDINGS", "off")

from ipo_setu.clock import today
from ipo_setu.knowledge import corpus
from ipo_setu.knowledge import law as module
from ipo_setu.knowledge.law import library as law
from ipo_setu.model import Issuer
from ipo_setu.policy import registry, watch
from ipo_setu.validation.engine import run_all

NORSPIN = json.loads((Path(__file__).resolve().parents[1] / "data" / "demo-norspin.json").read_text("utf-8"))
PDF = "https://www.sebi.gov.in/sebi_data/attachdocs/jan-2027/1.pdf"


def page(kind, *rows):
    return "<table>" + "".join(f'<tr role="row"><td>{when}</td> <td><a href="{url}" target="_blank">{title}</a></td></tr>'
                               for when, title, url in rows) + "</table>"


def lists(icdr_date="March 21, 2026"):
    w = "https://www.sebi.gov.in/legal/x/"
    return {
        watch.LISTS["regulation"]: page("", (2018, "Securities and Exchange Board of India (Issue of Capital and Disclosure Requirements) "
                                             f"Regulations 2018 [[Last amended on {icdr_date}]", w + "icdr.html"),
                                        (2015, "Securities and Exchange Board of India (Listing Obligations and Disclosure Requirements) "
                                         "Regulations, 2015 [Last amended on October 15, 2026]", w + "lodr.html")),
        watch.LISTS["rules"]: page("", (1957, "Securities Contracts (Regulations) Rules, 1957 Last amended on March 13, 2026]", w + "scrr.html")),
        watch.LISTS["circular"]: page("", ("Jul 14, 2026", "Master Circular for Merchant Bankers", w + "mb.html"),
                                      ("Feb 09, 2026", "Master Circular for Issue of Capital and Disclosure Requirements", w + "mc.html")),
        **{u: page("", (today().strftime("%b %d, %Y"), t, w + k)) for (k, u), t in zip(watch.NEWS.items(), (
            "Review of the framework for public issues by SMEs", "Cautionary notice on fractional ownership", "Consultation on gold", "BSE Clearing"))},
        w + "icdr.html": f"<iframe src='../../../web/?file={PDF}'></iframe>"}


@pytest.fixture
def sebi(tmp_path, monkeypatch):
    """SEBI's site as we choose to have it."""
    monkeypatch.setenv("LIBRARY_DIR", str(tmp_path))
    site = lists()

    def fetch(url):
        if isinstance(site.get(url), Exception) or url not in site:
            raise site.get(url) or OSError("not found")
        return site[url]
    monkeypatch.setattr(watch, "fetch", fetch)
    monkeypatch.setattr(watch, "download", lambda url, to: to.write_bytes(b"%PDF-"))
    return site


def amended(edit):
    """The text now in force, with the edits applied, as if it had been read from a new PDF."""
    rows = copy.deepcopy([{k: v for k, v in r.items() if k not in ("id", "source")} for r in law().rows if r["source"] == "icdr-2018"])
    return edit(rows) or rows


def halve(rows):
    for r in rows:
        if r["ref"] == "Reg 230(2)":
            r["text"] = r["text"].replace("fifteen per cent.", "ten per cent.").replace("₹10 crores", "₹3 crores")
            r["meta"]["amendments"].append({"note": 999, "action": "substituted", "wef": "2027-01-15"})
        if r["ref"] == "Reg 46(1)":
            r["text"] += " This sentence is new."
    rows.append({"ref": "Reg 230A", "refs": ["Reg 230A"], "heading": "Chapter IX: SME > New", "text": "Every issuer shall keep a website.",
                 "kind": "provision", "page": [176, 176], "scope": "sme"})


def publish(sebi, monkeypatch, edit=halve):
    rows = amended(edit)
    sebi.update(lists("January 15, 2027"))
    monkeypatch.setattr(corpus, "read_source", lambda src, path: (
        {k: src[k] for k in ("id", "title", "short", "kind", "authority", "status", "as_of", "page", "url")} | {"passages": len(rows)}, rows))
    return watch.check()


def gcp():
    return next(f for f in run_all(Issuer(NORSPIN)) if f.rule_id == "OS-01")


def test_dates_are_read_however_sebi_writes_them():
    rows = watch.listing(page("", (1957, "Rules, 1957 Last amended on March 13, 2026]", "/a.html"), ("Jul 14, 2026", "Master Circular", "/b.html"),
                              (2018, "Regulations [Last amended on 3rd February, 2027]", "/c.html"), (2005, "Rules, 2005", "/d.html")))
    assert [r["date"] for r in rows] == ["2026-03-13", "2026-07-14", "2027-02-03", ""]
    assert rows[0]["url"] == "https://www.sebi.gov.in/a.html"


def test_nothing_new_says_so(sebi):
    s = watch.check()
    assert not s["problem"] and set(s["sources"]) == {"icdr-2018", "lodr-2015", "scrr-1957", "mc-icdr-2026", "mc-mb-2026"}
    assert not any(x["newer"] or x["problem"] for x in s["sources"].values()) and s["impact"] == {} and watch.doubts() == []
    assert [n["title"] for n in s["news"]] == ["Review of the framework for public issues by SMEs"]


def test_a_list_that_cannot_be_read_is_never_no_changes(sebi):
    sebi[watch.LISTS["regulation"]] = OSError("connection reset")
    sebi[watch.LISTS["rules"]] = "<html>We have a new website!</html>"
    sebi[watch.LISTS["circular"]] = page("", ("Jul 14, 2026", "Master Circular for Merchant Bankers", "/mb.html"))
    s = watch.check()
    assert "2 of 7" in s["problem"]
    assert "connection reset" in s["sources"]["icdr-2018"]["problem"] and "layout" in s["sources"]["scrr-1957"]["problem"]
    assert "Check it by hand" in s["sources"]["mc-icdr-2026"]["problem"] and not s["sources"]["mc-mb-2026"]["problem"]


def test_an_amendment_from_notice_to_new_number(sebi, monkeypatch):
    before = gcp()
    assert before.severity == "GREEN" and "15%" in before.message
    s = publish(sebi, monkeypatch)
    i = s["impact"]["icdr-2018"]
    # what changed, in SEBI's words, with the checks that depend on it first
    assert [p["name"] for p in i["provisions"]] == ["Reg 230", "Reg 230A", "Reg 46"]
    assert [p["kind"] for p in i["provisions"]] == ["changed", "added", "changed"] and "OS-01" in i["provisions"][0]["rules"]
    assert i["provisions"][0]["refs"] == ["Reg 230(2)"]
    assert [(e["before"], e["after"]) for e in i["provisions"][0]["edits"]] == [("fifteen", "ten"), ("₹10", "₹3")]
    # which numbers it moves, and to what
    moved = {n["id"]: (n["value"], n["suggested"], n["effective"]) for n in i["numbers"]}
    assert moved == {"gcp_share": (15, 10, "2027-01-15"), "gcp_ceiling": (10, 3, "2027-01-15")}
    # until somebody has read it, the check neither passes nor fails
    doubted = gcp()
    assert doubted.severity == "AMBER" and "nobody has read the change" in doubted.message
    assert law().sources["icdr-2018"]["as_of"] == "2026-03-21"

    watch.adopt("icdr-2018", "A Banker")
    assert law().sources["icdr-2018"]["as_of"] == "2027-01-15"
    assert "ten per cent." in law().rows[law().find("icdr-2018", "Reg 230(2)")[0]]["text"]
    assert law().find("icdr-2018", "Reg 230A")
    assert "new number has not been approved" in gcp().message

    for n in i["numbers"]:
        registry.approve(n["id"], n["suggested"], effective="2026-12-01", quote=n["suggestedQuote"], source="icdr-2018", by="A Banker")
    assert watch.doubts() == [] and registry.value("gcp_share") == 10
    after = gcp()
    assert "10%" in after.message and "15%" not in after.message and after.severity == "RED"
    assert [x["by"] for x in watch.state()["log"]] == ["A Banker"]


def test_a_change_elsewhere_leaves_the_checks_alone(sebi, monkeypatch):
    def edit(rows):
        for r in rows:
            if r["ref"] == "Reg 46(2)":
                r["text"] = r["text"].replace("issuer", "company")
    i = publish(sebi, monkeypatch, edit)["impact"]["icdr-2018"]
    assert [p["name"] for p in i["provisions"]] == ["Reg 46"] and not i["numbers"] and not i["sme"]
    assert gcp().severity == "GREEN" and watch.doubts() == []


def test_a_change_for_the_main_board_concerns_main_board_companies_only(sebi, monkeypatch):
    def debarred(platform):
        return next(f.severity for f in run_all(Issuer({**NORSPIN, "offer": {**NORSPIN["offer"], "platform": platform}})) if f.rule_id == "EL-05")

    def edit(rows):
        for r in rows:
            if r["ref"].startswith("Reg 5(1)"):
                r["text"] = r["text"].replace("issuer", "company")
    before = debarred("BSE_SME"), debarred("MAINBOARD")
    assert before == ("GREEN", "GREEN")
    [p] = publish(sebi, monkeypatch, edit)["impact"]["icdr-2018"]["provisions"]
    assert p["name"] == "Reg 5" and p["rules"] == ["EL-05"]
    assert (debarred("BSE_SME"), debarred("MAINBOARD")) == ("GREEN", "AMBER")


def test_an_amended_schedule_item_is_named_and_nothing_else_is(sebi, monkeypatch):
    """A longer item pushes the text after it into other passages. Only the item that changed may be reported."""
    def edit(rows):
        at = next(i for i, r in enumerate(rows) if "Schedule VI, Part A, item 12(A)(2)" in r["refs"])
        lines = rows[at]["text"].split("\n")
        n = next(i for i, x in enumerate(lines) if x.startswith("(2) Outstanding dues to creditors"))
        lines[n] += " including the age of each due"
        after = rows[at + 1]
        rows[at]["text"], after["text"] = "\n".join(lines[:-1]), lines[-1] + "\n" + after["text"]
        rows[at]["ref"], after["ref"] = "Schedule VI, Part A, item 12(A)(1)-(2)(i)", "Schedule VI, Part A, item 12(A)(2)-(3)"
    [p] = publish(sebi, monkeypatch, edit)["impact"]["icdr-2018"]["provisions"]
    assert p["name"] == "Schedule VI, Part A, item 12" and p["kind"] == "changed" and p["sme"]
    assert [(e["before"], e["after"]) for e in p["edits"]] == [("", "including the age of each due")]
    assert "XD-01" in p["rules"] and not {"OS-01", "CS-12", "XD-05"} & set(p["rules"])


def test_a_badly_read_text_is_not_offered(sebi, monkeypatch):
    s = publish(sebi, monkeypatch, lambda rows: rows[:200])
    assert "could not be read" in s["sources"]["icdr-2018"]["problem"] and s["impact"] == {}
    with pytest.raises(KeyError):
        watch.adopt("icdr-2018", "A Banker")


def test_a_text_adopted_while_the_old_one_was_loading_is_the_one_used(sebi, monkeypatch):
    publish(sebi, monkeypatch)
    read, go_on = threading.Event(), threading.Event()

    class Slow(module.Law):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            read.set()
            assert go_on.wait(20)
    monkeypatch.setattr(module, "_held", None)
    monkeypatch.setattr(module, "Law", Slow)
    asking = threading.Thread(target=law)
    asking.start()
    assert read.wait(20)                                    # the old text is in hand, and not yet put away
    watch.adopt("icdr-2018", "A Banker")
    go_on.set()
    asking.join(20)
    assert law().sources["icdr-2018"]["as_of"] == "2027-01-15"


def test_many_first_questions_load_the_law_once(monkeypatch):
    made = []

    class Counted(module.Law):
        def __init__(self, *a, **k):
            made.append(1)
            super().__init__(*a, **k)
    monkeypatch.setattr(module, "_held", None)
    monkeypatch.setattr(module, "Law", Counted)
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda _: law(), range(8)))
    assert len(made) == 1 and len({id(x) for x in got}) == 1


def test_a_shipped_text_newer_than_the_adopted_one_wins(sebi, monkeypatch):
    publish(sebi, monkeypatch)
    watch.adopt("icdr-2018", "A Banker")
    path = watch.folder() / "icdr-2018.json"
    got = json.loads(path.read_text("utf-8"))
    got["info"]["as_of"] = "2025-01-01"
    path.write_text(json.dumps(got), "utf-8")
    assert law().sources["icdr-2018"]["as_of"] == "2026-03-21"
    path.write_text("{ not json", "utf-8")
    assert law().sources["icdr-2018"]["as_of"] == "2026-03-21"


def test_only_sebis_site_is_ever_opened():
    for url in ("http://www.sebi.gov.in/a", "https://www.sebi.gov.in.evil.example/a", "https://evil.example/www.sebi.gov.in", "file:///etc/passwd"):
        with pytest.raises(ValueError):
            watch._open(url)


def test_approvals_need_the_servers_key(client, monkeypatch):
    body = {"value": 10, "effective": "2027-01-15", "quote": "shall not exceed ten per cent. of the amount", "source": "icdr-2018", "by": "A"}
    url = "/api/law/numbers/gcp_share"
    monkeypatch.delenv("ADMIN_KEY", raising=False)
    assert client.post(url, json=body, headers={"X-Admin-Key": ""}).status_code == 403
    monkeypatch.setenv("ADMIN_KEY", "correct horse")
    assert client.post(url, json=body).status_code == 403
    assert client.post(url, json=body, headers={"X-Admin-Key": "wrong"}).status_code == 403
    key = {"X-Admin-Key": "correct horse"}
    assert client.post(url, json={**body, "value": 12}, headers=key).status_code == 422         # the quotation says ten
    before = client.post("/api/validate", json=NORSPIN).json()
    assert client.post(url, json={**body, "effective": "2026-01-01"}, headers=key).status_code == 200
    assert client.post("/api/validate", json=NORSPIN).json() != before                          # nothing remembered from the old law
    assert client.post("/api/law/updates/icdr-2018/adopt", json={"by": "A"}, headers=key).status_code == 404
