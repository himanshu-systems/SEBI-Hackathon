"""The server over HTTP: large uploads, private files, sources that can be opened, and limits."""
import io
import json
import os
import re
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("EMBEDDINGS", "off")

from conftest import make_pdf

NORSPIN = json.loads((Path(__file__).resolve().parents[1] / "data" / "demo-norspin.json").read_text("utf-8"))
DEED = make_pdf(["Lease deed", "This lease is made on 4 May 2024 for the factory at Plot 14, Ambad."],
                ["Rent", "The monthly rent is Rs. 2,40,000 and rises by 5% every year."])


@pytest.fixture
def me(client):
    return {"X-Workspace": client.post("/api/workspace").json()["key"]}


def ready(client, me, doc, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        d = client.get(f"/api/documents/{doc}", headers=me).json()
        if d["state"] in ("ready", "failed"):
            return d
        time.sleep(0.05)
    raise AssertionError("not read in time")


def put(client, me, name, data):
    got = client.post("/api/documents", params={"name": name}, content=data, headers=me)
    assert got.status_code == 201, got.text
    return ready(client, me, got.json()["document"]["id"])


def test_an_upload_survives_a_dropped_connection(client, me, filing):
    data = filing.read_bytes()
    up = client.post("/api/uploads", params={"name": "filing.pdf", "size": len(data)}, headers=me).json()
    at, step = 0, 3_000_000
    while at < len(data):
        got = client.patch(f"/api/uploads/{up['id']}", params={"at": at}, content=data[at:at + step], headers=me)
        assert got.status_code == 200, got.text
        if at == step:      # the reply to this part never reached the browser, so it sends the part again
            again = client.patch(f"/api/uploads/{up['id']}", params={"at": at}, content=data[at:at + step], headers=me)
            assert again.status_code == 409 and again.json()["detail"]["have"] == 2 * step
            assert client.get(f"/api/uploads/{up['id']}", headers=me).json()["have"] == 2 * step
        at += step
    doc = got.json()["document"]
    assert client.get(f"/api/uploads/{up['id']}", headers=me).status_code == 404        # finished
    d = ready(client, me, doc["id"])
    assert d["pages"] == 504 and d["bytes"] == len(data)
    assert client.get(f"/api/documents/{doc['id']}/file", headers=me).content == data
    hits = client.post("/api/search", json={"question": "restated revenue from operations 10,064.84"}, headers=me).json()
    assert any("10,064.84" in h["text"] for h in hits["hits"])


def test_a_source_opens_at_the_words_it_quotes(client, me):
    from PIL import Image, ImageChops
    d = put(client, me, "deed.pdf", DEED)
    a = client.post("/api/ask", json={"question": "What is the monthly rent?", "where": "documents", "write": False}, headers=me).json()
    src = a["sources"][0]
    assert a["status"] == "answered" and src["doc"] == d["id"] and src["page"] == 2 and "2,40,000" in src["text"]
    page = client.get(f"/api/documents/{d['id']}/pages/2", headers=me).json()
    assert "2,40,000" in " ".join(b["text"] for b in page["blocks"])
    url = f"/api/documents/{d['id']}/pages/2/image"
    plain = client.get(url, headers=me)
    marked = client.get(url, params={"quote": src["find"]}, headers=me)
    assert plain.headers["x-marked"] == "0" and marked.headers["x-marked"] == "1"
    a, b = (Image.open(io.BytesIO(r.content)).convert("RGB") for r in (plain, marked))
    assert a.size == b.size and a.tobytes() != b.tobytes()
    top = ImageChops.difference(a, b).convert("L").point(lambda v: 255 * (v > 40)).getbbox()[1] / a.height
    assert abs(float(marked.headers["x-mark-at"]) - top) < 0.01 and plain.headers["x-mark-at"] == "", "a reader is taken to the wrong place"
    assert client.get(url, params={"quote": "The monthly rent is Rs. 9,99,999"}, headers=me).headers["x-marked"] == "0"
    assert client.get(f"/api/documents/{d['id']}/pages/3/image", headers=me).status_code == 404


@pytest.mark.parametrize("question,page", [("What is the security deposit?", 1), ("Who bears the stamp duty of the deed?", 2)])
def test_a_sentence_over_a_page_end_is_marked_where_it_answers(client, me, question, page):
    """The words that are looked for are those that stand on the page, not the whole sentence."""
    d = put(client, me, "deed.pdf", make_pdf(
        ["Deed of lease", "The lessor lets the godown to the lessee.", "The security deposit of Rs. 7,20,000 paid by the lessee today is"],
        ["returned within thirty days after the end of the lease, and the stamp duty of the deed is borne by Bharat Mills.", "Signed at Panipat."]))
    a = client.post("/api/ask", json={"question": question, "where": "documents", "write": False}, headers=me).json()
    src = a["sources"][0]
    assert "7,20,000 paid by the lessee today is returned within thirty days" in src["text"], "the sentence was not joined"
    assert (src["page"], src["pages"]) == (page, [1, 2])
    assert client.get(f"/api/documents/{d['id']}/pages/{page}/image", params={"quote": src["find"]}, headers=me).headers["x-marked"] == "1"


def test_nobody_reaches_another_companys_files(client, me):
    d = put(client, me, "deed.pdf", DEED)
    other = {"X-Workspace": client.post("/api/workspace").json()["key"]}
    for path in ("", "/file", "/pages/1", "/pages/1/image"):
        assert client.get(f"/api/documents/{d['id']}{path}", headers=other).status_code == 404
        assert client.get(f"/api/documents/{d['id']}{path}").status_code == 401
        assert client.get(f"/api/documents/{d['id']}{path}", headers={"X-Workspace": "guess"}).status_code == 401
    assert client.post("/api/search", json={"question": "monthly rent"}, headers=other).json()["hits"] == []
    assert client.delete(f"/api/documents/{d['id']}", headers=other).status_code == 404
    up = client.post("/api/uploads", params={"name": "x.pdf", "size": 10}, headers=me).json()["id"]
    assert client.patch(f"/api/uploads/{up}", params={"at": 0}, content=b"1", headers=other).status_code == 404
    for bad in ("..", "%2e%2e%2f%2e%2e", "0" * 16):
        assert client.get(f"/api/uploads/{bad}", headers=me).status_code in (404, 405)


def test_erasing_a_workspace_removes_the_files(client, me, tmp_path):
    put(client, me, "deed.pdf", DEED)
    assert client.delete("/api/workspace", headers=me).json() == {"erasedDocuments": 1}
    assert client.get("/api/documents", headers=me).status_code == 401
    left = b"".join(p.read_bytes() for p in (tmp_path / "library").rglob("*") if p.is_file())
    assert b"2,40,000" not in left and b"Ambad" not in left


def test_too_much_is_refused_before_it_fills_the_disk(client, me, monkeypatch):
    from ipo_setu.routes import common, documents
    monkeypatch.setattr(common, "MAX_UPLOAD", 1000)
    monkeypatch.setattr(documents, "MAX_UPLOAD", 1000)
    assert client.post("/api/documents", params={"name": "a.pdf"}, content=b"x" * 2000, headers=me).status_code == 413
    assert client.post("/api/uploads", params={"name": "a.pdf", "size": 2000}, headers=me).status_code == 413
    unsized = client.post("/api/documents", params={"name": "a.pdf"}, content=(b"x" * 400 for _ in range(9)), headers=me)
    assert unsized.status_code == 413
    assert list(common.incoming().iterdir()) == [] and client.get("/api/documents", headers=me).json() == {"documents": []}
    monkeypatch.setattr(common, "MAX_JSON", 1000)
    assert client.post("/api/validate", json=NORSPIN).status_code == 413


def test_more_than_was_announced_is_refused(client, me):
    up = client.post("/api/uploads", params={"name": "a.pdf", "size": 10}, headers=me).json()["id"]
    assert client.patch(f"/api/uploads/{up}", params={"at": 0}, content=b"x" * 11, headers=me).status_code == 422
    assert client.post("/api/documents", params={"name": "empty.pdf"}, content=b"", headers=me).status_code == 422


def test_the_law_can_be_asked_without_an_account(client):
    a = client.post("/api/ask", json={"question": "How much can go to general corporate purposes?", "write": False}).json()
    assert a["status"] == "answered" and a["sources"][0]["ref"] == "Reg 230(2)" and "fifteen per cent" in a["sources"][0]["text"]
    assert a["sources"][0]["url"].endswith(".pdf#page=175")
    p = client.get("/api/law/provision", params={"source": "icdr-2018", "ref": "Reg 230(2)"}).json()
    assert {n["id"] for n in p["numbers"]} >= {"gcp_share", "gcp_ceiling"} and "OS-01" in {c["rule_id"] for c in p["checks"]}
    assert (p["ref"], p["absent"], p["before"], p["after"], p["whole"]) == ("Reg 230(2)", "", "Reg 230(1)(h)", "Reg 230(3)", "Reg 230")
    loose = client.get("/api/law/provision", params={"source": "icdr-2018", "ref": "regulation 230 (99)"}).json()
    assert (loose["ref"], loose["absent"]) == ("Reg 230", "Reg 230(99)")
    missing = client.get("/api/law/provision", params={"source": "icdr-2018", "ref": "Reg 9999"})
    assert missing.status_code == 404 and missing.json()["detail"] == "ICDR has no Reg 9999."
    assert client.get("/api/law/provision", params={"source": "nothing", "ref": "Reg 230"}).status_code == 404
    gone = client.get("/api/law/provision", params={"source": "icdr-2018", "ref": "Regulation 259"}).json()
    assert (gone["ref"], gone["passages"], gone["before"], gone["after"]) == ("Reg 259", [], "Reg 258", "Reg 260")
    assert gone["omitted"]["wef"] == "2024-05-18" and gone["omitted"]["prior"].startswith("Security deposit 259. (1) The issuer shall"), "what it said is kept"
    for ref in (gone["before"], gone["after"]):                 # one can go on reading from there
        assert client.get("/api/law/provision", params={"source": "icdr-2018", "ref": ref}).json()["passages"]
    assert len(client.get("/api/law/contents", params={"source": "icdr-2018"}).json()["parts"]) > 50
    assert client.get("/api/law/contents", params={"source": "nothing"}).status_code == 404
    assert client.post("/api/ask", json={"question": "Best biryani in Hyderabad?", "write": False}).json()["status"] == "not_covered"


def test_both_frameworks_can_be_compared(client):
    got = client.post("/api/law/compare", json=NORSPIN).json()
    assert got["rows"] and got["transition"]["days"] == 90
    assert len(client.get("/api/law/changes").json()["changes"]) == 16


def test_ai_calls_are_limited_per_visitor(client, me, monkeypatch):
    """Per company, and per address too: a new or invented key buys no new budget."""
    from ipo_setu.routes import common
    ask = lambda h, **more: client.post("/api/ask", json={"question": "What is lock-in?", **more}, headers=h).status_code
    draft = lambda h: client.post("/api/narrative/business", json=NORSPIN, headers=h).status_code
    monkeypatch.setattr(common, "AI_PER_MINUTE", 2)
    assert [ask({}) for _ in range(5)] == [200] * 5, "without an AI there is nothing to save"

    monkeypatch.setattr(common, "LLM", lambda: SimpleNamespace(live=True))
    other = {"X-Workspace": client.post("/api/workspace").json()["key"]}
    assert [ask(me), draft(me), draft(me), ask(me)] == [200, 200, 429, 429]
    assert [ask(other), ask(other), ask(other)] == [200, 200, 429]
    assert [ask(me, write=False) for _ in range(3)] == [200] * 3, "an answer in the words of the source costs nothing"
    third = {"X-Workspace": client.post("/api/workspace").json()["key"]}
    assert [ask(third), ask(third), ask(third)] == [200, 200, 429], "three times the budget from one address, and no more"
    assert ask({"X-Workspace": client.post("/api/workspace").json()["key"]}) == 429

    common._calls.clear()
    assert [draft(h) for h in ({}, {"X-Workspace": "invented-1"}, {"X-Workspace": "invented-2"})] == [200, 200, 429]
    late = client.post("/api/ask", json={"question": "What is lock-in?"})
    assert late.status_code == 429 and 0 < int(late.headers["retry-after"]) <= 61


@pytest.mark.parametrize("header,peer,who", [
    ("", "203.0.113.7", "203.0.113.7"),
    ("X-Real-IP", "100.64.0.2", "198.51.100.4"),                    # the proxy's own address says nothing
    ("X-Missing", "203.0.113.7", "203.0.113.7"),
])
def test_a_visitor_is_told_apart_behind_a_proxy(monkeypatch, header, peer, who):
    from ipo_setu.routes import common
    monkeypatch.setattr(common, "CLIENT_HEADER", header)
    from_ = lambda ip: SimpleNamespace(headers={"X-Real-IP": ip}, client=SimpleNamespace(host=peer))
    assert common.address(from_("198.51.100.4")) == who
    if header == "X-Real-IP":
        assert common.address(from_("2001:db8:1:2:aaaa::1")) == common.address(from_("2001:db8:1:2:bbbb::9")) != common.address(from_("2001:db8:1:3::1"))
        assert common.address(from_("::ffff:198.51.100.4")) == who and common.address(from_("nonsense" * 50)) == ("nonsense" * 50)[:60]


def test_a_header_from_the_visitor_buys_no_new_budget(client, monkeypatch):
    """Without a proxy in front, anyone could write another address into the header."""
    from ipo_setu.routes import common
    monkeypatch.setattr(common, "AI_PER_MINUTE", 1)
    monkeypatch.setattr(common, "LLM", lambda: SimpleNamespace(live=True))
    ask = lambda n: client.post("/api/narrative/business", json=NORSPIN, headers={"X-Real-IP": f"198.51.100.{n}", "X-Forwarded-For": f"198.51.100.{n}"}).status_code
    common._calls.clear()
    assert [ask(n) for n in range(3)] == [200, 429, 429]


def test_a_name_in_any_script_can_be_downloaded(client):
    for name in ("नॉरस्पिन इंजीनियरिंग लिमिटेड", 'A/B "Quoted"\r\nX: y Limited'):
        r = client.post("/api/generate/dap", json={**NORSPIN, "identity": {**NORSPIN["identity"], "legalName": name}})
        assert r.status_code == 200 and r.content[:2] == b"PK" and "x" not in r.headers
        assert "filename*=UTF-8''" in r.headers["content-disposition"]


def test_a_review_needs_the_companys_key(client, me):
    s = client.post("/api/review/init", json=NORSPIN, headers=me).json()
    assert s["recordIntact"] and s["gate"]["sectionsTotal"] == 36
    assert client.get(f"/api/review/{s['id']}").status_code == 401
    assert client.get(f"/api/review/{s['id']}", headers={"X-Workspace": client.post("/api/workspace").json()["key"]}).status_code == 404
    one = client.post(f"/api/review/{s['id']}/section/{s['sections'][0]['id']}", json={"status": "approved", "actor": "B"}, headers=me)
    assert one.json()["gate"]["approved"] == 1
    assert client.post(f"/api/review/{s['id']}/section/nope", json={"status": "approved"}, headers=me).status_code == 404
    assert client.post(f"/api/review/{s['id']}/section/ch-1", json={"status": "great"}, headers=me).status_code == 422
    refused = client.post(f"/api/review/{s['id']}/certify", json={"actor": "B", "issuer": NORSPIN}, headers=me)
    assert refused.status_code == 409 and "chapter" in refused.json()["detail"].lower()


def test_text_pasted_from_anywhere_ends_up_in_a_word_file(client):
    """Word, PDF viewers and phones leave marks in copied text that a .docx cannot hold: they used to be a server error."""
    pasted = "We make garments\x0b in\x00 Pune\x1b,\u200b sold\ufffe under\ud800 our\x0c brand\u202e."
    d = {**NORSPIN, "business": {**NORSPIN["business"], "overview": pasted, "strengths": [{"text": pasted}]}}
    body = json.dumps(d).encode()                       # as a browser sends it: every one of these marks escaped
    for path in ("/api/generate/prospectus", "/api/generate/dap"):
        r = client.post(path, content=body, headers={"content-type": "application/json"})
        assert r.status_code == 200, r.text[:300]
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            assert "We make garments" in z.read("word/document.xml").decode("utf-8")


def test_odd_characters_in_a_review_or_a_question(client, me):
    s = client.post("/api/review/init", json=NORSPIN, headers=me).json()
    odd = lambda path, body: client.post(path, content=json.dumps(body).encode(), headers={**me, "content-type": "application/json"})
    got = odd(f"/api/review/{s['id']}/section/{s['sections'][0]['id']}", {"comment": "Look\x00 at\ud800 this\u202e", "actor": "A\x1b Banker"})
    note = got.json()["sections"][0]["comments"][0]
    assert got.status_code == 200 and (note["text"], note["author"]) == ("Look at this", "A Banker") and got.json()["recordIntact"]
    for path, body in (("/api/ask", {"question": "What is\ud800 lock-in\x00?", "write": False}), ("/api/law/search", {"question": "lock\u200b-in \udfff"}), ("/api/search", {"question": "rent\ud800", "docs": ["\ud800"]}),
                       ("/api/facts/use", {"issuer": NORSPIN, "ids": ["\ud800"], "choice": {"\ud800": 1}})):
        assert odd(path, body).status_code in (200, 404, 422), path
    assert odd("/api/ask", {"question": "\x00\u200b"}).status_code < 500


def test_every_text_a_person_can_send_is_cleaned():
    """A new endpoint that takes a plain ``str`` fails here."""
    from ipo_setu.routes import documents, law, review
    from ipo_setu.routes.common import Text
    seen = 0
    for route in (*documents.router.routes, *law.router.routes, *review.router.routes):
        for p in (*route.dependant.query_params, *route.dependant.body_params):
            kind = p.field_info.annotation
            seen += "Text" in str(kind)
            assert kind is not str and "str" not in re.findall(r"\w+", str(kind).replace(str(Text), "")), f"{route.path}: {p.name}"
    assert seen > 20


def test_more_text_than_a_prospectus_is_refused_at_once(client):
    for more in ({"overview": "a b " * 1_100_000}, {"riskFactors": [{"title": "a", "body": []}] * 120_000}):
        got = client.post("/api/validate", json={**NORSPIN, "business": {**NORSPIN["business"], **more}})
        assert got.status_code == 413 and got.json()["detail"]["path"][0] == "business", got.text[:200]


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity", "1e999", "1e30", "-1e18"])
def test_a_number_no_company_can_have_is_refused_with_the_place(client, number):
    body = json.dumps(NORSPIN).replace(str(NORSPIN["financials"]["periods"][0]["revenueFromOperationsMn"]), number, 1)
    for path in ("/api/validate", "/api/generate/dap", "/api/narrative/draft"):
        r = client.post(path, content=body, headers={"content-type": "application/json"})
        assert r.status_code == 422 and "path" in r.json()["detail"], r.text[:200]


def test_a_bad_issuer_is_refused_with_the_place(client):
    bad = {**NORSPIN, "offer": {**NORSPIN["offer"], "platform": "NASDAQ"}}
    got = client.post("/api/validate", json=bad)
    assert got.status_code == 422 and got.json()["detail"]["path"] == ["offer", "platform"]


@pytest.mark.parametrize("blank", [None, ""])
@pytest.mark.parametrize("path", [
    ["financials", "periods", 0, "patMn"], ["financials", "periods", 0, "sharesOutstandingEnd"], ["offer", "faceValue"],
    ["capitalStructure", "authorizedCapitalMn"], ["objects", "items", 0, "amountMn"], ["offer", "components", "freshIssue", "amountMn"],
    ["identity", "incorporationDate"], ["people", "directors", 0, "din"], ["legal", "litigation", 0, "amountMn"]], ids=lambda p: str(p[-1]) if isinstance(p, list) else None)
def test_an_emptied_field_is_not_given_and_never_blocks_the_company(client, path, blank):
    """Somebody clears one figure. The checks must go on and ask for it, not refuse everything."""
    emptied = at = json.loads(json.dumps(NORSPIN))
    for k in path[:-1]:
        at = at[k]
    assert at[path[-1]] not in (None, ""), "this field was empty before"
    at[path[-1]] = blank
    for where in ("validate", "worklist", "preview/prospectus", "preview/dap", "narrative/draft", "evidence"):
        got = client.post(f"/api/{where}", json=emptied)
        assert got.status_code == 200, (where, got.text[:300])
        if where == "validate":
            before = {f["message"] for f in client.post("/api/validate", json=NORSPIN).json()["findings"] if f["severity"] == "RED"}
            assert not {f["message"] for f in got.json()["findings"] if f["severity"] == "RED"} - before, "an empty field became a breach"


@pytest.mark.parametrize("path, value, words", [
    (["identity", "cin"], "U18209", "21 characters, such as U"),
    (["identity", "legalName"], 5, "needs text, not “5”"),
    (["offer", "platform"], "NASDAQ", "not one of the choices: BSE_SME"),
    (["financials", "periods", 0, "revenueFromOperationsMn"], "lots", "needs a number, not “lots”"),
    (["objects", "items", 0, "amountMn"], [1], "needs a number, not a list"),
    (["people", "directors", 0, "din"], 12345678, "needs text, not “12345678”"),
    (["identity", "incorporationDate"], "13 April 2018", "a date"),
    (["offer", "documentDates", "draftDate"], "2026-02-30", "a date"),
])
def test_a_bad_value_is_refused_in_words(client, path, value, words):
    """A first-time issuer reads this, not a programmer."""
    bad = at = json.loads(json.dumps(NORSPIN))
    for k in path[:-1]:
        at = at[k]
    at[path[-1]] = value
    detail = client.post("/api/validate", json=bad).json()["detail"]
    assert words in detail["schemaError"] and detail["path"] == path
    assert not re.search(r"\^|\$|\bpattern\b|\bNone\b|\bnull\b|is not of type", detail["schemaError"]), detail


def test_an_entry_that_is_only_begun_is_kept_and_asked_about(client):
    """Somebody presses "Add a director", types the designation and goes for lunch: nothing is refused, nothing is lost."""
    begun = json.loads(json.dumps(NORSPIN))
    begun["people"]["directors"].insert(1, {"designation": "Independent Director"})
    begun["capitalStructure"]["holders"].append({})
    found = client.post("/api/validate", json=begun)
    assert found.status_code == 200, found.text[:300]
    asked = [f for f in found.json()["findings"] if f["severity"] == "NEEDS_INPUT"]
    assert any("people.directors[1].name" in f["fields"] for f in asked), [f["fields"] for f in asked]
    assert any("capitalStructure.holders" in str(f["fields"]) for f in asked), [f["fields"] for f in asked]
    assert not [f for f in found.json()["findings"] if f["severity"] == "RED"]
    for where in ("worklist", "preview/prospectus", "preview/dap", "narrative/draft", "evidence", "generate/prospectus", "generate/dap"):
        got = client.post(f"/api/{where}", json=begun)
        assert got.status_code == 200, (where, got.text[:300])


def test_two_attempts_at_once_do_not_mix_their_bytes(server):
    """The signal drops, the phone reconnects and sends the same part while the server still holds the old connection."""
    import threading

    import httpx
    me = {"X-Workspace": server.post("/api/workspace").json()["key"]}
    data = DEED + b"\n%" + bytes(range(256)) * 3000
    up = server.post("/api/uploads", params={"name": "deed.pdf", "size": len(data)}, headers=me).json()["id"]
    released, first = threading.Event(), []

    def slow():
        yield data[:100_000]
        released.wait(10)
        yield data[100_000:]

    def old_connection():
        try:
            with httpx.Client(base_url=server.base_url, trust_env=False, timeout=20) as c:
                first.append(c.patch(f"/api/uploads/{up}", params={"at": 0}, content=slow(), headers=me).status_code)
        except httpx.HTTPError as e:
            first.append(type(e).__name__)
    old = threading.Thread(target=old_connection)
    old.start()
    have, end = 0, time.monotonic() + 5
    while have < 100_000 and time.monotonic() < end:
        have = server.get(f"/api/uploads/{up}", headers=me).json()["have"]
    got = server.patch(f"/api/uploads/{up}", params={"at": have}, content=data[have:], headers=me)
    released.set()
    old.join(10)
    doc = got.json()["document"]["id"]
    assert server.get(f"/api/documents/{doc}/file", headers=me).content == data
    assert first[0] != 200


def test_figures_in_a_spreadsheet_keep_every_digit(client, me):
    import openpyxl
    book = openpyxl.Workbook()
    for row in (["Particulars", "Amount"], ["Land at Rajkot", 123456789.12], ["Rate", 0.1 + 0.2], ["Tiny", 1.5e-07], ["Large", 98765432109876]):
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    d = put(client, me, "assets.xlsx", out.getvalue())
    text = "\n".join(b["text"] for b in client.get(f"/api/documents/{d['id']}/pages/1", headers=me).json()["blocks"])
    for shown in ("123456789.12", "0.3", "0.00000015", "98765432109876"):
        assert shown in text, text


def test_a_page_that_cannot_be_drawn_still_has_its_text(client, me, broken):
    broken("""
        from ipo_setu.knowledge import pdftext
        draw = pdftext.PdfFile.render
        pdftext.PdfFile.render = lambda self, n, *a, **k: crash() if n == 2 else draw(self, n, *a, **k)
        """)
    pages = f"/api/documents/{put(client, me, 'deed.pdf', DEED)['id']}/pages"
    bad = client.get(f"{pages}/2/image", headers=me)
    assert bad.status_code == 422 and "Open the file itself" in bad.json()["detail"]
    assert "2,40,000" in client.get(f"{pages}/2", headers=me).text
    good = client.get(f"{pages}/1/image", headers=me)
    assert good.status_code == 200 and good.content[8:12] == b"WEBP"


def test_a_page_that_crashed_the_reader_is_never_opened_again(client, me, broken, monkeypatch):
    from ipo_setu.knowledge import apart
    broken("readers.PdfReader.page = lambda self, n: crash() if n == 2 else real(self, n)")
    d = put(client, me, "deed.pdf", DEED)
    assert d["state"] == "ready" and [p["page"] for p in d["problems"]] == [2]
    monkeypatch.setattr(apart, "draw", lambda *a: pytest.fail("opened again"))
    assert client.get(f"/api/documents/{d['id']}/pages/2/image", headers=me).status_code == 422


def test_a_crashing_file_sent_with_a_request_is_refused_and_the_next_is_read(client, broken):
    import base64
    broken("readers.PdfReader.page = lambda self, n: crash() if self._pdf.count == 1 else real(self, n)")

    def send(data):
        return client.post("/api/extract/capital", json={"name": "deed.pdf", "fileBase64": base64.b64encode(data).decode()})
    kinds = [k["kind"] for k in client.get("/api/extract/kinds").json()["kinds"]]
    assert "capital" in kinds
    bad = send(make_pdf(["One page only"]))
    assert bad.status_code == 422 and "made the reader stop working" in bad.json()["detail"]
    assert send(DEED).status_code == 200


def test_pictures_for_many_people_at_once(server, filing):
    from concurrent.futures import ThreadPoolExecutor
    head = {"X-Workspace": server.post("/api/workspace").json()["key"]}
    d = put(server, head, "deed.pdf", DEED)
    with ThreadPoolExecutor(12) as pool:
        got = list(pool.map(lambda n: server.get(f"/api/documents/{d['id']}/pages/{n % 2 + 1}/image", params={"quote": "The monthly rent is"}, headers=head), range(12)))
    assert {g.status_code for g in got} == {200} and [g.headers["x-marked"] for g in got] == ["0", "1"] * 6
