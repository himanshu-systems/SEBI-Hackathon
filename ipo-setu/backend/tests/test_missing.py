"""What is missing, half entered or unusual: the checks ask for it, the documents leave a blank, and nothing breaks.

Every value of the three sample companies is taken away once, and replaced by others that the data model allows. A fault
names the value, the check and the sentence, so that it can be repeated by hand.
"""
from __future__ import annotations

import copy
import json
import random
import re
from pathlib import Path

import pytest

from ipo_setu import assets, blanks, clock, entries, evidence, sectors, worklist
from ipo_setu.ai import narrative
from ipo_setu.docgen import preview
from ipo_setu.intake import draft
from ipo_setu.knowledge import facts
from ipo_setu.model import Issuer
from ipo_setu.policy import compare
from ipo_setu.routes.common import _validator, issuer
from ipo_setu.validation import report
from ipo_setu.validation.engine import run_all

DATA = Path(__file__).resolve().parents[1] / "data"
COMPANIES, PARTS = ("demo-meridian", "demo-norspin", "pragyawan"), 3
ASKS = ("RED", "NEEDS_INPUT", "AMBER")
SCHEMA = _validator().schema


@pytest.fixture(autouse=True)
def one_day(monkeypatch, tmp_path):
    """An approval of the sample runs out some day: the tests must not change with it."""
    import datetime as dt
    monkeypatch.setattr(clock, "today", lambda: dt.date(2026, 12, 1))
    monkeypatch.setenv("LIBRARY_DIR", str(tmp_path))


def load(name: str) -> dict:
    return json.loads((DATA / f"{name}.json").read_text("utf-8"))


# ------------------------------------------------------------------ places in the data

def places(v, p: tuple = ()):
    """Every value a person can enter, the first and the last entry of each list. Not the choices nobody can leave open."""
    for k, x in v.items() if isinstance(v, dict) else [(i, v[i]) for i in sorted({0, len(v) - 1})] if isinstance(v, list) and v else []:
        at = (*p, k)
        if at[0] in ("assets", "evidence", "meta", "narrative") or k in ("statements", "annexures", "periodId") or at[:2] in (("offer", "platform"), ("offer", "mechanism")):
            continue
        if at != ("offer",) and not (at[:2] == ("financials", "periods") and len(at) == 3):
            yield at
        yield from places(x, at)


def changed(data: dict, at: tuple, *value) -> dict:
    """The company without this value, or with another one in its place. An entry of a list keeps its place and becomes empty."""
    new = copy.deepcopy(data)
    node = new
    for k in at[:-1]:
        node = node[k]
    if value:
        node[at[-1]] = value[0]
    elif isinstance(node, dict):
        del node[at[-1]]
    else:
        node[at[-1]] = {} if isinstance(node[at[-1]], dict) else ""
    return new


def dotted(at) -> str:
    return ".".join(str(k) for k in at if isinstance(k, str))


def asked(findings, at) -> bool:
    """Whether some finding names this field, the group it belongs to or something inside it. The age follows from the date of birth."""
    here = dotted(at).replace("people.directors.age", "people.directors.dateOfBirth")
    named = {re.sub(r"\[[^\]]*\]", "", x) for f in findings if f.severity in ASKS for x in f.fields or []}
    return any(x == here or here.startswith(x + ".") or x.startswith(here + ".") for x in named)


def by_rule(findings) -> dict[str, list]:
    out: dict[str, list] = {}
    for f in findings:
        out.setdefault(f.rule_id, []).append(f)
    return out


def documents(data: dict) -> list[str]:
    """Every sentence of both documents."""
    def texts(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "text" and isinstance(v, str):
                    yield v
                elif k not in ("kind", "id"):
                    yield from texts(v)
        elif isinstance(node, list):
            for x in node:
                yield from [x] if isinstance(x, str) else texts(x)
    said = [t for make in (preview.render, preview.render_dap) for t in texts(make(Issuer(data)))]
    return [s.strip() for t in said for s in re.split(r"(?<=[.;:?!])\s+", t) if s.strip()]


def words(sentence: str) -> set[str]:
    return set(re.findall(r"[a-z]+", sentence.lower()))


#: Sentences that may appear when a value is missing: what follows from the other values, the law itself, and general lists that say so.
FOLLOWS = re.compile(r"""conversion\ of\ our\ Company\ into\ a\ public | ^info@ | \bAs\ certified\ by\b | ^We\ sell\ in\ \d | ^The\ largest\ shares\ of\ our\ revenue
    | ^(?:•\ )?We\ operate\ (?:a|an)\ | ^•\ (?:our\ ability|changes\ in\ the\ regulatory|general\ economic) | ^This\ list\ is\ general | \[Check\ before\ filing: | ^the\ deployment\ schedule\ adds\ up
    | will\ not\ use\ the\ Net\ Proceeds\ for\ any\ investment\ in\ the\ equity | ^Pending\ utilisation | ^(?:Approval\ of\ the\ KPIs|Equity\ Shares\ held\ by|Bridge\ loans|E(?:PF|SIC)\ contributions).*:$
    | \bas\ at\ March\ 31,\ 2025\b | ^As\ (?:at|on)\ March\ 31,\ 2025 | nine\ month\ period\ ended\ December\ 31,\ 2025 | ^The\ figures\ of\ our\ Company\ are\ those\ for
    | ^(?:Revenue\ \(₹\ mn\)|Industry\ P/E\ ratio.*:|Its\ P/E\ ratio\ follows\ from\ the\ Offer\ Price\.)$""", re.X)
#: A summary is measured by its words, so it is shorter without one of its parts, and that is no better verdict on the part.
BY_LENGTH = {"CP-11"}
#: Without "she" or "he" the name is repeated. Without any law or article the outline is printed, which says that it is general.
OTHER_WORDS = {"people.promoters.pronoun", "legal", "legal.keyRegulations", "legal.articlesProvisions"}


# ------------------------------------------------------------------ a value is missing

@pytest.mark.parametrize("part", range(PARTS))
@pytest.mark.parametrize("name", COMPANIES)
def test_a_value_taken_away(name, part):
    """No false alarm, no better verdict and no new blank without a question, and no statement nobody has made."""
    base = load(name)
    was, said = by_rule(run_all(Issuer(base))), documents(base)
    known, before = [words(s) for s in set(said)], set(said)
    faults, tried = [], 0
    for at in list(places(base))[part::PARTS]:
        data, tried = changed(base, at), tried + 1
        found, where = run_all(Issuer(data)), ".".join(map(str, at))
        now, has_question = by_rule(found), asked(found, at)
        faults += [f"{where}: {f.rule_id} fails: {f.message}" for f in found if "could not be evaluated" in f.message]
        for rule in was.keys() | now.keys():
            old, new = was.get(rule, []), now.get(rule, [])
            if sum(f.severity == "RED" for f in new) > sum(f.severity == "RED" for f in old):
                faults.append(f"{where}: {rule} is RED only because something is missing: {next(f.message for f in new if f.severity == 'RED')}")
            if not has_question and rule not in BY_LENGTH and _worst(new) < _worst(old):
                faults.append(f"{where}: {rule} looks better and nobody asks: {new[0].message if new else 'it says nothing now'}")
        text = documents(data)
        if not has_question and sum("[●]" in s for s in text) > sum("[●]" in s for s in said):
            faults.append(f"{where}: a blank in the documents that nobody asks about")
        for s in set(text) - before:
            if "[●]" not in s and len(w := words(s)) > 1 and not FOLLOWS.search(s) and dotted(at) not in OTHER_WORDS and not any(w <= k for k in known):
                faults.append(f"{where}: the documents state what nobody has said: {s}")
    assert tried > 100
    assert not faults, f"{len(faults)} faults:\n" + "\n".join(sorted(set(faults))[:30])


def _worst(findings) -> int:
    return max(({"RED": 3, "NEEDS_INPUT": 2, "AMBER": 2}.get(f.severity, 0) for f in findings), default=0)


# ------------------------------------------------------------------ an unusual value

def schema_at(at: tuple) -> dict | None:
    def step(node, key):
        while "$ref" in node:
            node = SCHEMA["$defs"][node["$ref"].split("/")[-1]]
        for one in (*node.get("anyOf", ()), *node.get("oneOf", ())):
            if (got := step(one, key)) is not None:
                return got
        if isinstance(key, int):
            return node.get("items")
        more = node.get("additionalProperties")
        return node.get("properties", {}).get(key) or (more if isinstance(more, dict) else None)
    node = SCHEMA
    for k in at:
        node = step(node, k)
        if node is None:
            return None
    return node


ODD = (0, -1, 0.004, 10**12, 1.5, True, False, None, "", " ", "Nil", "–", "NA", "Not Quantifiable", "<b>x</b> & \"y\" [●] {{offer.faceValue}}", "Lorem ipsum dolor sit amet. " * 40,
       "2099-12-31", "1900-01-01", "मेरिडियन", [], {})
EVERYTHING = {
    "server": lambda d: issuer(copy.deepcopy(d)), "checks": lambda d: _checks(d), "report": lambda d: report.to_html(run_all(Issuer(d)), "X", ""), "prospectus": lambda d: preview.render(Issuer(d)), "abridged": lambda d: preview.render_dap(Issuer(d)),
    "tasks": lambda d: worklist.build(Issuer(d)), "evidence": lambda d: evidence.summary(Issuer(d)), "draft": lambda d: narrative.draft(Issuer(d)), "facts": lambda d: list(facts._facts(d)),
    "trades": lambda d: sectors.to_dict(Issuer(d)), "pictures": lambda d: assets.to_dict(Issuer(d)), "coming law": lambda d: compare.compare(Issuer(d)), "compare": lambda d: draft.said(d)}


def _checks(data):
    if broken := [f"{f.rule_id}: {f.message}" for f in run_all(Issuer(data)) if "could not be evaluated" in f.message]:
        raise RuntimeError("; ".join(broken))


def failures(data: dict, what: str, parts=EVERYTHING) -> list[str]:
    out = []
    for part in parts:
        try:
            EVERYTHING[part](data)
        except Exception as e:
            out.append(f"{what}: {part}: {e.__class__.__name__}: {e}"[:400])
    return out


@pytest.mark.parametrize("name", COMPANIES)
def test_an_unusual_value_breaks_nothing(name):
    """0, a negative or huge number, "Nil", a dash, markup, an empty list: whatever the data model allows, each value gets one of them."""
    base, dice, faults, tried = load(name), random.Random(7), [], 0
    for at in places(base):
        sub = schema_at(at)
        assert sub is not None, f"{dotted(at)} is not in the data model"
        allowed = [v for v in ODD if _validator().evolve(schema=sub).is_valid(v)]
        for value in dice.sample(allowed, min(1, len(allowed))):
            tried += 1
            faults += failures(changed(base, at, value), f"{'.'.join(map(str, at))} = {value!r:.40}", ("checks", "prospectus", "abridged"))
    assert tried > 300
    assert not faults, "\n".join(faults[:30])


@pytest.mark.parametrize("seed", range(3))
def test_many_unusual_values_at_once_break_nothing(seed):
    dice, faults = random.Random(seed), []
    for n in range(60):
        name = COMPANIES[n % len(COMPANIES)]
        data = load(name)
        for at in dice.sample(list(places(data)), 8):
            try:
                allowed = [v for v in ODD if _validator().evolve(schema=schema_at(at)).is_valid(v)]
                data = changed(data, at, dice.choice(allowed)) if allowed and dice.random() < 0.6 else changed(data, at)
            except (KeyError, IndexError, TypeError):
                continue                                # an earlier change took this place away
        faults += failures(data, f"seed {seed}, company {n}")
    assert not faults, "\n".join(faults[:30])


# ------------------------------------------------------------------ entries only begun

def lists(node=None, at: tuple = ()):
    """Every list of the data model, as a path with 0 for the entries on the way."""
    node = node or SCHEMA
    while "$ref" in node:
        node = SCHEMA["$defs"][node["$ref"].split("/")[-1]]
    for one in (*node.get("anyOf", ()), *node.get("oneOf", ())):
        yield from lists(one, at)
    for k, v in node.get("properties", {}).items():
        if at or k not in ("assets", "evidence", "meta", "narrative"):
            yield from lists(v, (*at, k))
    if isinstance(node.get("items"), dict):
        yield at, node["items"]
        if at[-1] != "rows":
            yield from lists(node["items"], (*at, 0))


@pytest.mark.parametrize("name", ["demo-norspin", None])
def test_a_person_presses_add_and_has_written_nothing_yet(name):
    """An empty entry in any list, with a full company and with an empty one."""
    faults, seen = [], 0
    for at, entry in lists():
        data = load(name) if name else {"offer": {"platform": "BSE_SME", "mechanism": "BOOK_BUILT"}}
        node = data
        for i, k in enumerate(at):
            empty = [] if i == len(at) - 1 or at[i + 1] == 0 else {}
            if isinstance(node, list):
                node += [{}] if not node else []
            elif node.get(k) is None:
                node[k] = empty
            node = node[k]
        while "$ref" in entry:
            entry = SCHEMA["$defs"][entry["$ref"].split("/")[-1]]
        del node[(schema_at(at).get("maxItems") or len(node) + 1) - 1:]             # the form offers no more entries than the model takes
        node.append({} if "properties" in entry else entry["enum"][0] if "enum" in entry else "")
        if at == ("financials", "periods"):
            node[-1]["periodId"] = "FY2020"
        seen += 1
        faults += failures(data, dotted(at))
        if at in {tuple(k.split(".")) for k in entries.KEYS} and not asked(run_all(Issuer(data)), at):
            faults.append(f"{dotted(at)}: nobody asks to complete the entry")
    assert seen > 45
    assert not faults, "\n".join(faults[:30])


# ------------------------------------------------------------------ the whole company

@pytest.mark.parametrize("name", COMPANIES)
def test_the_order_of_the_years_changes_nothing(name):
    base, turned = load(name), load(name)
    turned["financials"]["periods"].reverse()
    assert len(base["financials"]["periods"]) > 2
    assert [(f.rule_id, f.severity, f.message) for f in run_all(Issuer(turned))] == [(f.rule_id, f.severity, f.message) for f in run_all(Issuer(base))]
    assert documents(turned) == documents(base)


#: How many lines of a complete company's documents wait for the price and the dates, by chapter. A chapter that is not named has none.
WAITING = {
    "prospectus": {
        "cover": 3, "Definitions and Abbreviations": 4, "The Issue": 8, "Summary of the Issue Document": 3, "Capital Structure": 17,
        "Objects of the Issue": 12, "Basis for Issue Price": 10, "Restated Financial Information": 1, "Capitalisation Statement": 5,
        "Other Regulatory and Statutory Disclosures": 1, "Terms of the Issue": 1, "Issue Structure": 1},
    "abridged": {
        "cover": 3, "4. Objects of the Issue": 2,
        "5. Pre-Issue and Post-Issue shareholding of our Promoters, members of the Promoter Group and the top 10 Shareholders": 8,
        "9. The details of weighted average cost of acquisition of shares for Promoters and Selling Shareholders": 3}}


@pytest.mark.parametrize("which", WAITING)
def test_a_complete_company_has_only_blanks_that_depend_on_the_price(which):
    """Page numbers are left out: Word fills them in. A new blank belongs to a field somebody is asked for, or it is worked out."""
    iss = Issuer(load("demo-meridian"))
    assert blanks.questions(iss) == []
    chapter, waiting = "cover", {}
    for block in (preview.render if which == "prospectus" else preview.render_dap)(iss)["blocks"]:
        if block["kind"] in ("chapter", "heading"):
            chapter = block["text"]
        for line in block["rows"] if block["kind"] == "table" else [block]:
            text = re.sub(r"on page \[●\]", "", json.dumps(line, ensure_ascii=False))
            if "[●]" in text and not re.search(r'"\d+\. [A-Z][^|]*"[^|]*"\[●\]"[^|]*$', text):
                waiting.setdefault(chapter, []).append(text)
    assert {k: len(v) for k, v in waiting.items()} == WAITING[which], json.dumps(waiting, ensure_ascii=False, indent=1)[:4000]


def test_an_empty_company_is_asked_and_never_praised():
    found = run_all(Issuer({"offer": {"platform": "BSE_SME", "mechanism": "BOOK_BUILT"}}))
    assert [f.message for f in found if f.severity in ("RED", "GREEN")] == []
    assert sum(f.severity == "NEEDS_INPUT" for f in found) > 40


def test_no_two_checks_put_the_same_question():
    """A person who has answered once must not find the same field in another question. What a check tests besides may name it."""
    for data in ({"offer": {"platform": "BSE_SME", "mechanism": "BOOK_BUILT"}}, *map(load, COMPANIES)):
        found = run_all(Issuer(data))
        mine = {re.sub(r"\[[^\]]*\]", "", x) for f in found if f.rule_id == "CP-10" for x in f.fields or []}
        others = {re.sub(r"\[[^\]]*\]", "", x): f.rule_id for f in found if f.rule_id != "CP-10" and f.severity == "NEEDS_INPUT" for x in f.fields or []}
        assert {x: others[x] for x in mine & others.keys()} == {}


def test_every_question_comes_with_words_for_the_person_who_answers_it():
    """A task that only says "Provide this detail." sends nobody anywhere."""
    seen = 0
    for data in ({"offer": {"platform": "BOTH_SME", "mechanism": "BOOK_BUILT"}}, {"offer": {"platform": "MAINBOARD", "mechanism": "FIXED_PRICE"}}, *map(load, COMPANIES)):
        for group in worklist.build(Issuer(data))["groups"]:
            for task in group["tasks"]:
                seen += 1
                assert len(task["title"]) > 15 and task["title"] != "Provide this detail." and task["how"], task
    assert seen > 150


def test_the_fields_of_one_question_belong_to_one_task():
    """So that a question reaches the one who can answer it."""
    checked = 0
    for data in ({"offer": {"platform": "BOTH_SME", "mechanism": "BOOK_BUILT"}}, *map(load, COMPANIES)):
        for f in run_all(Issuer(data)):
            if f.rule_id == "CP-10" and f.severity == "NEEDS_INPUT":
                checked += 1
                assert len({worklist._owner_for(x)[0] for x in f.fields}) == 1, (f.message, {x: worklist._owner_for(x)[0] for x in f.fields})
    assert checked > 25
