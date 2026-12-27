"""The faults a search-and-answer system is prone to, each one tried on purpose: the wrong law, a provision that does not
exist, an answer where there is none, a slip of the pen, an index made by another version, somebody else's documents.
No model, no key and no network is needed."""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from conftest import make_pdf
from ipo_setu import evidence
from ipo_setu.knowledge import answer, chunker, embedder, numbering
from ipo_setu.knowledge.law import FOLDER, Law, library as law
from ipo_setu.knowledge.readers import Block, Page
from ipo_setu.knowledge.refs import named, without
from ipo_setu.knowledge.store import NotFound, Store
from ipo_setu.knowledge.textnorm import fold, fold_lines
from ipo_setu.model import Issuer
from ipo_setu.validation.engine import registered

BACKEND = Path(__file__).resolve().parents[1]
DATA, EVAL = BACKEND / "data", BACKEND / "eval"
QUESTIONS = ("law_dev", "law_test", "asks_dev", "asks_test", "asks_faq")
NUMBERED = re.compile(r"(?:Reg|Rule|Schedule) ")


def lines_of(path: Path) -> list[dict]:
    return [json.loads(line) for line in open(path, encoding="utf-8")]


def first(question: str) -> dict:
    got = law().search(question)
    assert got["answerable"], f"declined: {got['why']}"
    return got["lanes"][got["leads"]][0]


# ------------------------------------------------------------------ provisions, however they are written

WORDINGS = {
    "Reg.230 (1) (e)": ["Reg 230(1)(e)"],
    "regulations 236 and 238": ["Reg 236", "Reg 238"],
    "regs 260, 261 and 262": ["Reg 260", "Reg 261", "Reg 262"],
    "regulations 236 to 239": ["Reg 236", "Reg 237", "Reg 238", "Reg 239"],
    "regulation 230(1)(c), (d) and (h)": ["Reg 230(1)(c)", "Reg 230(1)(d)", "Reg 230(1)(h)"],
    "does regulation 229(1) or (2) apply to us": ["Reg 229(1)", "Reg 229(2)"],
    "clause (d) of sub-regulation (1) of regulation 230": ["Reg 230(1)(d)"],
    "clauses (a) and (b) of sub-regulation (1) of regulation 230": ["Reg 230(1)(a)", "Reg 230(1)(b)"],
    "230(1)(d) or 236(1)": ["Reg 230(1)(d)", "Reg 236(1)"],
    "clause 2(1)(pp)": ["Reg 2(1)(pp)"],
    "rule 19(2)(b) of the Securities Contracts (Regulation) Rules, 1957": ["Rule 19(2)(b)"],
    "What does Schedule VI Part A item 12(A) say?": ["Schedule VI, Part A, item 12(a)"],
    "item (12)(A) of Part A of Schedule VI": ["Schedule VI, Part A, item 12(a)"],
    "Schedule 6 part A item 12": ["Schedule VI, Part A, item 12"],
    "sub-paragraph (20) of paragraph A of Part A of Schedule III": ["Schedule III, Part A, item a(20)"],
    "para A, item 20 of Part A of Schedule III": ["Schedule III, Part A, item a(20)"],
    "Schedule V Form A item 5": ["Schedule V, Form A, item 5"],
    "Form G of Schedule V": ["Schedule V, Form G"],
    "what is form a": ["Schedule V, Form A"],
    "item 9(K)(3)": ["Schedule VI, Part A, item 9(k)(3)"],
    "regulation 246(3) read with Schedule V, Form A": ["Reg 246(3)", "Schedule V, Form A"],
    "विनियम 230(2) क्या कहता है?": ["Reg 230(2)"],
    "विनियमों 236 और 238": ["Reg 236", "Reg 238"],
    "विनियम २३०(२)": ["Reg 230(2)"],
    "अनुसूची VI भाग A मद 12(A)": ["Schedule VI, Part A, item 12(a)"],
    "વિનિયમ 229 અને 230": ["Reg 229", "Reg 230"],
    "reg 230 (1) (d) aur (e)": ["Reg 230(1)(d)", "Reg 230(1)(e)"],
    # and what only looks like one
    "what do the ICDR Regulations 2018 say about market making": [],
    "SEBI (ICDR) Regulations, 2018": [],
    "regulation 229 and 10 crore": ["Reg 229"],
    "under this regulation 10 crore is the limit": [],
    "under regulation 261, 3 years": ["Reg 261"],
    "How do I form a company?": [],
    "5(five) directors and 2(two) auditors": [],
    "Ind AS 24(9)(b)": [],
    "the company's 3 directors": [],
    "shares of ₹1,00,000(2)": [],
}


@pytest.mark.parametrize("text", WORDINGS)
def test_a_provision_is_found_in_every_wording(text):
    assert [n.ref for n in named(text)] == WORDINGS[text]


@pytest.mark.parametrize("source, typed, ref, absent", [
    ("icdr-2018", "Reg 229(2)", "Reg 229(2)", ""),
    ("icdr-2018", " reg 229 (2) ", "Reg 229(2)", ""),
    ("icdr-2018", "Regulation 229(2)", "Reg 229(2)", ""),
    ("icdr-2018", "229(2)", "Reg 229(2)", ""),
    ("icdr-2018", "Reg.229", "Reg 229", ""),
    ("icdr-2018", "२२९(२)", "Reg 229(2)", ""),
    ("icdr-2018", "विनियम 229", "Reg 229", ""),
    ("icdr-2018", "Rule 229", "Reg 229", ""),
    ("icdr-2018", "schedule vi part a", "Schedule VI, Part A", ""),
    ("icdr-2018", "Sch. 6", "Schedule VI", ""),
    ("icdr-2018", "SCHEDULE VI, PART A, ITEM 10(b)(1)", "Schedule VI, Part A, item 10(B)(1)", ""),
    ("icdr-2018", "Reg 230(9)", "Reg 230", "Reg 230(9)"),               # there is no such clause, and that is said
    ("icdr-2018", "Reg 230(1)(z)", "Reg 230(1)", "Reg 230(1)(z)"),
    ("scrr-1957", "19(2)(b)", "Rule 19(2)(b)", ""),
    ("scrr-1957", "Regulation 19", "Rule 19", ""),
    ("icdr-2018", "Reg 9999", "", ""),
    ("icdr-2018", "Section 26 of the Companies Act", "", ""),             # not Regulation 26
    ("icdr-2018", "LODR regulation 33", "", ""),
    ("icdr-2018", "", "", ""),
    ("icdr-2018", "(", "", ""),
    ("notes-process", "229", "", ""),
    ("notes-process", "the steps in short > 1. decide and get ready", "The steps in short > 1. Decide and get ready", ""),
    ("mc-icdr-2026", "Page 16", "Page 16", ""),
    ("mc-icdr-2026", "p. 16", "Page 16", ""),
    ("mc-icdr-2026", "16", "Page 16", ""),
    ("mc-icdr-2026", "Page 9999", "", ""),
    ("mc-icdr-2026", "Reg 16", "", ""),
    ("icdr-2018", "Page 16", "", ""),
])
def test_a_provision_can_be_typed_the_way_people_write_it(source, typed, ref, absent):
    assert law().meant(source, typed) == (ref, absent)


def test_every_passage_is_opened_by_its_own_name():
    for i, row in enumerate(law().rows):
        if row["ref"]:
            assert law().meant(row["source"], row["ref"]) == (row["ref"], "") and i in law().find(row["source"], row["ref"])


@pytest.mark.parametrize("ref, before, after, whole", [
    ("Reg 229(2)", "Reg 229(1)", "Reg 229(3)", "Reg 229"),
    ("Reg 229", "Reg 228", "Reg 230", ""),                                # from a whole regulation to the next whole one
    ("Reg 230(1)", "Reg 229(6)", "Reg 230(2)", "Reg 230"),
    ("Reg 1", "", "Reg 2", ""),
])
def test_the_text_can_be_read_on(ref, before, after, whole):
    assert law().around(law().find("icdr-2018", ref), ref) == {"before": before, "after": after, "whole": whole}


@pytest.mark.parametrize("source", [s["id"] for s in json.loads((FOLDER / "manifest.json").read_text("utf-8"))["sources"]])
def test_leafing_through_a_text_leads_to_every_passage(source):
    """Regulations by their numbers, circulars page by page, notes by their headings."""
    listed = [p["ref"] for part in law().contents(source) for p in part["provisions"]]
    if law().sources[source]["url"] and listed[0].startswith("Page "):          # where one chapter ends the next may begin
        listed = list(dict.fromkeys(listed))
    assert listed and len(listed) == len(set(listed)) and all(law().meant(source, ref) == (ref, "") for ref in listed)
    assert {i for ref in listed for i in law().find(source, ref)} == {i for i, r in enumerate(law().rows) if r["source"] == source}
    if not law().rows[law().find(source, listed[0])[0]]["ref"]:
        for a, b in zip(listed, listed[1:]):                            # and one leads to the next, there and back
            assert law().around(law().find(source, a), a)["after"] == b and law().around(law().find(source, b), b)["before"] == a


def test_the_contents_follow_the_chapters():
    chapter = [p for p in law().contents("icdr-2018") if p["title"].startswith("Chapter IX") and "Part I:" in p["title"]]
    assert [p["ref"] for p in chapter[0]["provisions"]] == ["Reg 228", "Reg 229", "Reg 230"]


def test_the_items_of_a_schedule_are_called_by_what_they_are_about():
    title = {p["ref"]: p["title"] for part in law().contents("icdr-2018") for p in part["provisions"]}
    assert title["Schedule VI, Part A, item 9"] == "Particulars of the issue"
    assert title["Schedule VI, Part A, item 15"] == "Offering Information"
    assert title["Schedule VI, Part A, items 6 to 7"] == "Introduction; General information"
    assert title["Schedule VI, Part A, items 16 to 17"] == ""           # a whole sentence is no title
    assert not any(t.startswith("See ") or "follow" in t.lower() for r, t in title.items() if "Schedule" in r)


def test_a_circular_is_opened_by_its_chapters_and_a_note_by_its_headings():
    parts = law().contents("mc-icdr-2026")
    chapter = [p for p in parts if p["title"].startswith("Chapter 5: Compensation to Retail Individual Investors")]
    assert len(chapter) == 1 and [p["ref"] for p in chapter[0]["provisions"]] == ["Page 15", "Page 16", "Page 17"]
    assert chapter[0]["provisions"][1]["title"].startswith("Half Yearly Report")
    assert not any("....." in p["title"] or "....." in x["title"] for s in law().sources for p in law().contents(s) for x in p["provisions"])
    paper = {p["title"]: p["provisions"] for p in law().contents("cp-sme-2026-10")}
    assert paper["5. Proposals > 5.1. Review of Eligibility Framework"][0]["title"].startswith("5.1.1. Shift from Post-Issue Paid-up Capital")
    for source in ("cp-sme-2026-10", "mc-icdr-2026", "mc-mb-2026"):
        for part in law().contents(source):
            pages = [int(p["ref"].removeprefix("Page ")) for p in part["provisions"]]
            assert pages == sorted(set(pages)), (source, part["title"], pages)
    steps = law().contents("notes-process")
    assert [p["title"] for p in steps] == ["The steps of an SME IPO", "The steps in short", "What an SME pays to SEBI and to the exchange",
                                           "How long does an SME IPO take"]
    assert steps[1]["provisions"][1] == {"ref": "The steps in short > 1. Decide and get ready", "title": "1. Decide and get ready"}
    act = law().contents("notes-companies-act")
    assert len(act) > 5 and not any(p["title"].startswith("Companies Act 2013 + SCRA") for p in act[1:])


@pytest.mark.parametrize("text, ref, whose", [
    ("Section 62(1)(c) of the Companies Act", "Section 62(1)(c)", "the Companies Act"),
    ("clause (c) of sub-section (1) of section 62 of the Companies Act, 2013", "Section 62(1)(c)", "the Companies Act"),
    ("कंपनी अधिनियम की धारा 62(1)(c)", "Section 62(1)(c)", "the Companies Act"),
    ("ধারা 26 কোম্পানি আইন", "Section 26", "the Companies Act"),
    ("s. 180(1)(c)", "Section 180(1)(c)", "an Act"),
    ("SEBI Act section 11(2)(a)", "Section 11(2)(a)", "the SEBI Act"),
    ("Schedule III of the Companies Act", "Schedule III", "the Companies Act"),
    ("Rule 3 of the Companies (Prospectus and Allotment of Securities) Rules, 2014", "Rule 3", "the rules under the Companies Act"),
    ("regulation 3 of the insider trading regulations", "Reg 3", "the insider trading regulations"),
    ("regulation 7 of SEBI (Research Analysts) Regulations", "Reg 7", "another law"),
    ("article 21 of the constitution", "Article 21", "the Constitution"),
])
def test_a_provision_of_another_law_is_not_looked_up_in_ours(text, ref, whose):
    assert [(n.ref, n.law) for n in named(text)] == [(ref, whose)]


@pytest.mark.parametrize("text, wanted", [
    ("regulation 15 of LODR and regulation 230 of ICDR", [("lodr-2015", "Reg 15"), ("icdr-2018", "Reg 230")]),
    ("ICDR regulation 230 and LODR regulation 15", [("icdr-2018", "Reg 230"), ("lodr-2015", "Reg 15")]),
    ("Is the company under the Companies Act covered by regulation 230?", [("", "Reg 230")]),
    ("regulation 230 in an IPO under the Companies Act", [("", "Reg 230")]),
    ("SCRR rule 19(2)(b)", [("scrr-1957", "Rule 19(2)(b)")]),
])
def test_each_provision_goes_with_the_law_named_beside_it(text, wanted):
    assert [(n.source, n.ref) for n in named(text) if not n.law] == wanted


@pytest.mark.parametrize("text", ["regulation 7 of SEBI (Research Analysts) Regulations", "regulation 7 of the SEBI Research Analysts Regulations",
                                  "regulation 12 of SEBI (Merchant Bankers) Regulations", "rule 3 of the Companies (Prospectus and Allotment of Securities) Rules"])
def test_the_name_of_another_law_is_not_what_a_question_is_about(text):
    """"Research analysts" is also in our law's publicity rules; asked for by the name of their own regulations, they are not meant."""
    got = law().search(text)
    assert not got["answerable"] and "not in this library" in got["why"]


def test_the_subject_is_what_is_left():
    assert without("What does regulation 230(1)(h) of ICDR say about loans from promoters?") == "what does of say about loans from promoters?"


# ------------------------------------------------------------------ a named provision is answered from itself

@pytest.mark.parametrize("question, ref", [
    ("What does regulation 230(2) say?", "Reg 230(2)"), ("नियम 230(2)", "Reg 230(2)"), ("rule 230(2)", "Reg 230(2)"),
    ("regulation 19(2)(b)", "Rule 19(2)(b)"), ("what do the ICDR Regulations 2018 say about the period of market making", "Reg 261(1)"),
    ("what does regulation 230 say about loans from promoters", "Reg 230(1)(h)"),
    ("schedule 6 part a item 12(A)(3)", "Schedule VI, Part A, item 12(A)(3)"),
])
def test_the_provision_asked_for_comes_first(question, ref):
    h = first(question)
    assert ref in (h["ref"], *h["refs"])


def test_two_provisions_are_both_shown():
    got = [h["ref"] for h in law().search("regulation 15 of LODR and regulation 230 of ICDR")["lanes"]["law"]]
    assert any(r.startswith("Reg 15(") for r in got) and any(r.startswith("Reg 230(") for r in got)


def test_a_number_nobody_has_is_said_to_be_missing():
    got = law().search("regulation 999")
    assert not got["answerable"] and got["why"] == "There is no Regulation 999 in the texts held here."
    got = law().search("what does regulation 230(9) say")
    assert got["answerable"] and got["note"] == "There is no Regulation 230(9) in the texts held here; what follows is Regulation 230."
    assert law().search("what does regulation 230(1)(d)(iv) say")["note"] == ""


def test_another_laws_section_is_never_answered_from_ours():
    got = answer.answer("section 180(1)(c) borrowing limit", write=False)
    assert got["status"] == "not_covered" and "not in this library" in got["why"] and not got["numbers"]
    got = answer.answer("What does section 62(1)(c) of the Companies Act say?", write=False)
    assert got["status"] == "answered" and "not in this library" in got["note"]
    assert all("62" in s["text"] for s in got["sources"]), "something is shown that does not mention the section"


# ------------------------------------------------------------------ every reference kept anywhere leads to its text

def stored_references():
    for r in registered():
        for ref in r["refs"]:
            yield f"check {r['rule_id']}", *ref.split("#")
        for n in named(r["citation"]):
            yield f"citation of {r['rule_id']}", n.source, "" if n.law else n.ref
    for t in law().topics:
        source, _, ref = t["ref"].partition("#")
        yield f"topic “{t['topic']}”", source, ref
    for i in json.loads((DATA / "due_diligence.json").read_text("utf-8"))["items"]:
        for ref in (i["ref"], *i["checks"]):
            yield f"checklist {i['id']}", "icdr-2018", ref
    for p in json.loads((DATA / "policy" / "parameters.json").read_text("utf-8"))["items"]:
        if p["basis"] == "law":
            yield f"number {p['id']}", p["source"], p["ref"]
    for c in json.loads((DATA / "policy" / "changes.json").read_text("utf-8"))["items"]:
        for ref in c["affects"]:
            yield f"change {c['id']}", "icdr-2018", ref
    for e in evidence.CATALOGUE:
        for n in named(e.citation):
            yield f"evidence {e.id}", n.source, "" if n.law else n.ref
    for name in QUESTIONS:
        for q in lines_of(EVAL / f"{name}.jsonl"):
            for wanted in q["expect"] or ():
                source, _, ref = wanted.rpartition("#")
                yield f"{name}: {q['q']}", source, ref if NUMBERED.match(ref) else ""


def test_every_topic_leads_to_a_passage():
    """Passages of circulars and notes have no numbers: their topics name them by words that stand in them."""
    unnumbered = [t for t in law().topics if "#" not in t["ref"]]
    assert len(unnumbered) > 60
    for t in law().topics:
        assert t["passages"], t["topic"]
    for t in unnumbered:
        said = [law().rows[i] for i in t["passages"]]
        assert all(r["source"] == t["ref"] and fold(t["says"]) in fold(r["text"]) for r in said), t["topic"]


def test_every_part_of_a_circular_that_a_question_expects_exists():
    seen = 0
    for name in QUESTIONS:
        for q in lines_of(EVAL / f"{name}.jsonl"):
            for wanted in q["expect"] or ():
                source, _, part = wanted.rpartition("#")
                if part.startswith("src:"):
                    seen += 1
                    assert part[4:].split("/")[0] in law().sources, wanted
                elif not NUMBERED.match(part):
                    seen += 1
                    begins = re.compile(re.escape(part) + r"\b")
                    assert any(begins.match(p) for r in law().rows if r["source"] == source for p in r["heading"].split(" > ")), (q["q"], wanted)
    assert seen > 30


def test_nothing_of_our_own_notes_on_the_program_is_shown_as_law():
    """The library once held a note on how the program was researched, with headings such as "Defects found"."""
    for row in law().rows:
        assert "IPO Setu" not in row["text"] + row["heading"], row["heading"]
        assert not re.search(r"> (?:\d+\. )?(?:Sources|Open questions)", row["heading"]), row["heading"]


def test_no_remark_to_a_developer_is_shown_as_an_answer():
    """The notes were written while the program was built: "verify the table before hard-coding a fee (open question §11)"."""
    for row in law().rows:
        if law().sources[row["source"]]["status"] == "notes":
            said = f"{row['heading']}\n{row['text']}"
            assert not re.search(r"open question|hard-?cod|build time|\bTODO\b|to be verified|not yet verified", said, re.I), row["heading"]


@pytest.mark.parametrize("question, first", [
    ("What fee does SEBI charge?", "What an SME pays to SEBI and to the exchange"),
    ("fees payable to the Board along with the draft offer document", "Schedule III, item 2(a)"),
    ("application fee for a relaxation from SEBI", "Reg 300"),
    ("what does it cost to stay listed every year", "Exchange fees")])
def test_a_question_about_fees_leads_to_the_fee_that_is_meant(question, first):
    got = law().search(question)
    top = got["lanes"][got["leads"]][0]
    assert first in top["ref"] + top["heading"], (got["leads"], top["ref"], top["heading"])


def test_every_reference_in_the_program_leads_to_its_text():
    seen, wrong = 0, []
    for where, source, ref in stored_references():
        if ref:
            seen += 1
            if not law().holds(source, ref):
                wrong.append((where, source, ref))
    assert not wrong and seen > 700


@pytest.mark.parametrize("company", ["demo-norspin", "demo-meridian", "pragyawan"])
def test_every_provision_the_documents_cite_exists(company):
    from ipo_setu.docgen import preview
    iss = Issuer(json.loads((DATA / f"{company}.json").read_text("utf-8")))
    seen = 0
    for doc, made in (("prospectus", preview.render(iss)), ("abridged prospectus", preview.render_dap(iss))):
        text = json.dumps(made, ensure_ascii=False)
        for n in named(re.sub(r"\\[nt]", " ", text)):
            if not n.law and n.ref.startswith(("Reg", "Schedule")):
                seen += 1
                assert law().holds(n.source, n.ref), f"the {doc} cites {n.ref}"
    assert seen > 5


def test_the_eligibility_regulation_follows_the_capital_and_not_the_pricing():
    from ipo_setu.docgen import preview
    base = json.loads((DATA / "demo-norspin.json").read_text("utf-8"))
    for capital_mn, mechanism, reg in ((60, "BOOK_BUILT", "Regulation 229(1)"), (60, "FIXED_PRICE", "Regulation 229(1)"),
                                       (101, "BOOK_BUILT", "Regulation 229(2)"), (101, "FIXED_PRICE", "Regulation 229(2)")):
        d = json.loads(json.dumps(base))
        d["offer"]["mechanism"] = mechanism
        d["offer"]["components"]["freshIssue"] = {"amountMn": 100.0, "shares": 1_000_000}
        d["capitalStructure"]["sharesOutstanding"] = capital_mn * 100_000      # of ₹10 each
        text = json.dumps(preview.render(Issuer(d)), ensure_ascii=False)
        other = {"Regulation 229(1)": "Regulation 229(2)", "Regulation 229(2)": "Regulation 229(1)"}[reg]
        assert reg in text and other not in text, (capital_mn, mechanism)


# ------------------------------------------------------------------ the library itself

def test_everything_has_its_vector():
    assert law()._vectors is not None and law().without_vector == [], "run scripts/build_law_corpus.py --vectors"


def test_vectors_of_another_model_are_not_used(tmp_path, caplog):
    shutil.copytree(FOLDER, tmp_path / "law")
    z = np.load(tmp_path / "law" / "vectors.npz", allow_pickle=False)
    np.savez_compressed(tmp_path / "law" / "vectors.npz", keys=z["keys"], vectors=z["vectors"], model=np.array("another-model 000000000000"))
    other = Law(tmp_path / "law")
    assert other._vectors is None and "another-model" in caplog.text
    assert other.search("market maker for how many years")["lanes"]["law"][0]["ref"] == "Reg 261(1)", "words alone must still find it"


def test_a_folder_without_everyday_questions_still_works(tmp_path):
    shutil.copytree(FOLDER, tmp_path / "law", ignore=shutil.ignore_patterns("everyday.txt", "vectors.npz"))
    assert Law(tmp_path / "law").search("minimum application size")["answerable"]


@pytest.mark.parametrize("source, ref, says", [
    ("icdr-2018", "Schedule VI, Part A, item 10(F)(d)", "Interest of Directors"),
    ("icdr-2018", "Schedule VI, Part A, item 12(A)", "Outstanding Litigations"),
    ("icdr-2018", "Schedule VI, Part A, item 8(B)(h)", "Total shareholding of each of the promoters"),
    ("icdr-2018", "Schedule VI, Part A, item 9(K)(4)", "weighted average cost of acquisition"),
    ("icdr-2018", "Schedule VI, Part A, item 5(G)(24)", "(24)"),
    ("icdr-2018", "Schedule VI, Part E", "abridged prospectus"),
    ("icdr-2018", "Schedule V, Form G, item 5", "underwriting and market making"),
    ("icdr-2018", "Schedule XX, item 1", "exit offer"),
    ("icdr-2018", "Reg 2(1)(pp)", "“promoter group” includes"),
    ("lodr-2015", "Schedule III, Part A, item A(15)", "Schedule of analysts or institutional investors meet"),
    ("lodr-2015", "Schedule XI, item 1", "scheme of arrangement"),
    ("lodr-2015", "Schedule XII", "related party"),
    ("lodr-2015", "Reg 15(2)(b)", "SME Exchange"),
    ("scrr-1957", "Rule 19A", "public shareholding"),
])
def test_a_number_of_the_law_stands_on_its_own_words(source, ref, says):
    assert law().holds(source, ref)
    assert fold(says) in fold(" ".join(law().rows[i]["text"] for i in law().find(source, ref)))


def test_the_items_of_the_disclosure_schedule_are_all_there_in_order():
    items = []
    for r in law().rows:
        for ref in (r["ref"], *r["refs"]):
            if (m := re.match(r"Schedule VI, Part A, item (\d+)", ref)) and int(m[1]) not in items:
                items.append(int(m[1]))
    assert items == [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]         # (4) was omitted


def test_no_line_stands_twice_in_a_passage():
    twice = [(r["source"], r["ref"], r["page"][0]) for r in law().rows if any(n > 1 for x, n in Counter(r["text"].split("\n")).items() if len(x) >= 60)]
    assert twice == []


def test_passages_fit_the_model_and_say_something():
    sizes = [len(r["text"]) for r in law().rows if r["source"] == "icdr-2018"]
    assert min(sizes) >= 20 and max(sizes) <= 2500


@pytest.mark.parametrize("texts, wanted", [
    (["(a) one;", "(b) two:", "(i) first;", "(ii) second;", "(c) three."], ["a", "b", None, None, "c"]),
    (["(g) seven;", "(h) eight;", "(i) nine;", "(j) ten."], ["g", "h", "i", "j"]),
    (["(h) eight:", "(i) first;", "(ii) second.", "(i) nine;", "(j) ten."], ["h", None, None, "i", "j"]),
    (["(e) five", "Explanation:", "(a) veto rights; and", "(b) voting rights.", "(f) six"], ["e", None, None, None, "f"]),
    (["(zz) “trust” means a trust;", "(aaa) “unit” means a unit;", "(bbb) “year” means a year."], ["zz", "aaa", "bbb"]),
    (["no letter", "(1) a number"], [None, None]),
])
def test_clauses_are_told_from_the_lists_inside_them(texts, wanted):
    assert chunker.letters(texts) == wanted


@pytest.mark.parametrize("paras, wanted", [
    (["(1) One", "(A) First", "(1) under it", "(a) deeper", "(B) Second", "(2) Two"], ["1", "1(A)", "1(A)(1)", "1(A)(1)(a)", "1(B)", "2"]),
    (["(9) Nine", "(A) Part", "(i) x", "(ii) y", "(B) Part", "(10) Ten"], ["9", "9(A)", "9(A)(i)", "9(A)(ii)", "9(B)", "10"]),
    (["1. One", "2. Two", "2.1 Inside", "3. Three"], ["1", "2", None, "3"]),
])
def test_numbers_of_schedule_items_are_worked_out_from_the_whole_list(paras, wanted):
    got = [numbering.path(p) for p in numbering.outline([(p, False) for p in paras])]
    assert [g for g, w in zip(got, wanted) if w] == [f"item {w}" for w in wanted if w]


# ------------------------------------------------------------------ what a term means

@pytest.mark.parametrize("question, clause", [
    ("what is promoter group", "Reg 2(1)(pp)"), ("SCSB full form", "Reg 2(1)(aaa)"), ("what is DRHP", "Reg 2(1)(n)"),
    ("डीआरएचपी क्या है", "Reg 2(1)(n)"), ("who is a promoter?", "Reg 2(1)(oo)"), ("QIB kya hota hai", "Reg 2(1)(ss)"),
])
def test_a_definition_is_answered_with_the_clause_that_gives_it(question, clause):
    got = answer.answer(question, write=False)
    assert got["leads"] == "law"
    s = got["sources"][0]
    shown = " ".join(s["text"][a:b] for a, b in s["quote"])
    label = re.search(r"\((\w+)\)$", clause)[1]
    assert f"({label})" in shown.replace(" ", ""), f"the quotation is not from {clause}: {shown[:90]}"


# ------------------------------------------------------------------ slips of the pen

@pytest.mark.parametrize("typed, meant", [
    ("minimun promotors contribtion", "minimum promoters contribution"), ("eligiblity for sme ipo", "eligibility"), ("undrwriting of the issue", "underwriting"),
    ("monitering agency when needed", "monitoring"), ("red hering prospectus", "herring"), ("litigaton", "litigation"),
])
def test_a_slip_is_read_as_the_word_that_was_meant(typed, meant):
    assert meant in law().search(typed)["understoodAs"]


@pytest.mark.parametrize("typed", ["police", "patient", "science", "conception", "pepper", "stable", "heating", "wrote", "spell", "debate"])
def test_a_right_word_is_never_mended(typed):
    assert law().search(f"{typed} of the company")["understoodAs"] == ""


def test_a_slip_is_mended_only_with_words_of_ones_own_documents(library):
    _, a = library.open()
    _, b = library.open()
    library.put(a, "a.txt", b"CARE Ratings was appointed as monitoring agency for the use of the proceeds.")
    library.put(b, "b.txt", b"Our Company bakes bread for schools in Pune and nearby towns.")
    assert library.store.search(a, "monitering agency")["understoodAs"] == "monitoring agency"
    got = library.store.search(b, "monitering agency")
    assert got["understoodAs"] == "" and not got["answerable"], "a word of another company's documents was given away"


# ------------------------------------------------------------------ nothing is made up where there is nothing

@pytest.mark.parametrize("question", [q["q"] for q in lines_of(EVAL / "asks_dev.jsonl") if q["expect"] is None])
def test_a_question_about_something_else_is_declined(question):
    got = answer.answer(question, write=False)
    assert got["status"] == "not_covered" and got["why"] and not got["checks"] and not got["numbers"]


@pytest.mark.parametrize("question, says", [
    ("up to what amount can one apply by UPI", "upi"), ("how many days after closing are the shares listed", "listing of shares"),
    ("has the one per cent security deposit been abolished", "security deposit"), ("at what time does bidding close on the last day", "5 pm"),
    ("audiovisual presentation of the offer document", "audiovisual"), ("what does the issue summary document contain", "issue summary document"),
    ("what does it cost to list on the SME platform", "listing fee"), ("stamp duty on new shares", "stamp"),
    ("how long does an SME IPO take", "how long does an sme ipo take"), ("what are the steps of an SME IPO", "merchant banker"),
])
def test_what_only_a_circular_or_a_note_says_is_found(question, says):
    assert says in fold(first(question)["text"] + " " + first(question)["heading"])


_ONE_START = """
import hashlib, json, sys
sys.path.insert(0, "eval")
from ipo_setu.knowledge.law import library
law = library()
asked = [json.loads(line)["q"] for name in ("law_dev", "asks_dev", "asks_faq") for line in open(f"eval/{name}.jsonl", encoding="utf-8")]
said = [[[(h["id"], h["score"], h["topic"]) for h in lane] for lane in got["lanes"].values()] + [got["leads"], got["confidence"], got["understoodAs"]]
        for got in map(law.search, asked)]
print(len(asked), hashlib.sha256(json.dumps(said).encode()).hexdigest())
"""


def test_every_start_gives_the_same_answers():
    """Python shuffles its sets anew at every start. An answer that hangs on their order changes when the server restarts."""
    runs = [subprocess.Popen([sys.executable, "-c", _ONE_START], cwd=BACKEND, stdout=subprocess.PIPE, text=True,
                             env={**os.environ, "PYTHONHASHSEED": seed, "EMBEDDINGS": "off"}) for seed in ("1", "2")]
    said = [run.communicate(timeout=120)[0].split() for run in runs]
    assert said[0] == said[1] and int(said[0][0]) > 300


class Remembering:
    """Stands in for the meaning model and keeps what it was asked."""
    def __init__(self):
        self.asked = []

    def query(self, text):
        self.asked.append(text)
        return np.eye(1, embedder.DIM, dtype=np.float32)[0]


def test_the_model_gets_the_question_as_typed(monkeypatch):
    """What we recognise of a question in another language is often half of it; the model understands the whole."""
    model = Remembering()
    monkeypatch.setattr(embedder, "get", lambda wait=False: model)
    law().search("प्रमोटर के शेयर कितने साल लॉक-इन रहते हैं?")
    assert "प्रमोटर के शेयर कितने साल लॉक-इन रहते हैं?" in model.asked and any(re.search(r"promoter.*lock", t) for t in model.asked)
    model.asked.clear()
    law().search("What must the prospectus contain?")
    assert model.asked == ["What must the prospectus contain?"], "a question in plain English needs one look, not two"


def odd_questions(n: int):
    """Everything a keyboard, a paste or an attacker can produce, the same on every run."""
    pick = random.Random(7)
    words = ["lock-in", "Reg 230", "(", ")", "\"", "*", "AND", "OR", "NOT", "NEAR(", "^", ":", "-", "--", ";", "'", "%", "₹", "५०", "वर्ष", "પ્રમોટર", "வாரியம்",
             "🙂", "\u200b", "\u202e", "\x00", "\n", "\t", "<script>", "{{x}}", "../../etc", "SELECT", "Schedule VI,,", "((((", "regulation", "rule 0", "item", "a" * 300,
             "1" * 60, "1,00,00,000", "ﷺ", "é", "ß", "ĳ", "İ", "Ⅵ", "½", "²"]
    for _ in range(n):
        yield pick.choice(["", " "]).join(pick.choice(words) for _ in range(pick.randint(1, 14)))


def test_no_question_breaks_the_search(library):
    _, wid = library.open()
    library.put(wid, "a.txt", "The promoters hold 54,32,100 shares. प्रमोटर के पास शेयर हैं।".encode())
    for q in [*odd_questions(400), "", " ", "?", "()", "a", "।"]:
        got = law().search(q)
        assert isinstance(got["answerable"], bool) and 0 <= got["confidence"] <= 1, q
        assert isinstance(library.store.search(wid, q)["answerable"], bool), q


def test_no_question_breaks_the_answer(library):
    _, wid = library.open()
    library.put(wid, "a.txt", b"The promoters hold 54,32,100 shares.")
    issuer = json.loads((DATA / "demo-norspin.json").read_text("utf-8"))
    for q in odd_questions(60):
        got = answer.answer(q, issuer=issuer, store=library.store, workspace=wid, write=False)
        assert got["status"] in ("answered", "not_covered"), q
        for s in got["sources"]:
            assert all(0 <= a < b <= len(s["text"]) for a, b in s["quote"]), q


# ------------------------------------------------------------------ an index made by another version

def digest(items) -> str:
    return hashlib.sha256("\n".join(items).encode()).hexdigest()[:16]


SAMPLE = [Page(1, "page 1", [Block("heading", "SECTION I: GENERAL", True), Block("para", "Our Company was incorporated on April 13, 2018 as a private limited company. " * 9),
                             Block("para", "The details are as follows:"), Block("row", "Particulars | FY 2025 | FY 2024", True)]
               + [Block("row", f"Line {n} | {n * 11}.10 | {n * 7}.25") for n in range(1, 60)]),
          Page(2, "page 2", [Block("row", "Total | 9,999.00 | 7,777.00"), Block("heading", "RISK FACTORS", True),
                             Block("para", "We depend on a few customers. " * 60), Block("para", "Short note.")]),
          Page(3, "page 3", [Block("heading", "A. Review of the framework", True), Block("heading", "1.2.7. Other measures:", True), Block("para", "The limit goes. " * 15),
                             Block("heading", "B. Amendments to the Regulations on listing obligations and disclosure requirements and to those on the issue of capital, "
                                              "relating to the monitoring of how the proceeds are used", True), Block("para", "Every issue needs an agency. " * 9)])]


# The same sentence in ten languages, with the letters that can be written in two ways. The index holds every word in one
# spelling, so a change of the spelling rules makes the stored words unfindable, just as a change in cutting does.
SPELLED = """कम्पनी का फ़ंड ₹१० करोड़ है और ऑफ़िस किराये पर है। | कंपनीचे शेअर्स आठवड़ा व वर्ष पूर्वी | કમ્પનીનો ઇશ્યૂ ₹૧૦ કરોડનો છે
কোম্পানীর ব্যাঙ্ক ঋণ ৫ কোটি টাকা, ঝুঁকি আছে | நிறுவனத்தின் பங்குகள் ௫ ஆண்டுகள் | కంపెనీ షేర్‌హోల్డర్లు 20% వాటా
ಕಂಪನಿಯ ಇಶ್ಯೂ ಗಾತ್ರ ೧೦ ಕೋಟಿ | കമ്പനിയുടെ ഷെയര്‍ പ്രൊമോട്ടര്‍ പതിനഞ്ചു് | ਕੰਪਨੀ ਦੇ ਸ਼ੇਅਰ ਲੱਖ | କମ୍ପାନୀର ଅଂଶଧନ ୧୦ କୋଟି
The Company\u2019s  \u201cOffice\u201d \ufb01ling \u2013 Caf\u00e9, ﬂoor 2"""


def test_a_change_in_how_files_are_cut_comes_with_a_new_version():
    cut = digest(f"{p.kind}|{p.heading}|{p.page_from}-{p.page_to}|{p.text}" for p in chunker.passages(SAMPLE))
    spelt = digest([fold_lines(SPELLED)])
    assert (chunker.VERSION, cut, spelt) == (5, "922e60061f391184", "de53a733d65affa8"), (
        "Files are cut or spelt differently in the index than before. Raise chunker.VERSION, so that files already stored are "
        "cut again, and write the new line here.")


def test_files_cut_by_an_earlier_version_are_cut_again(library):
    _, wid = library.open()
    doc = library.put(wid, "a.pdf", make_pdf(["The auditors are Rao and Company.", "They were appointed in 2021."]))["id"]
    db = library.store.db
    with db:
        db.execute("UPDATE document SET cut=0 WHERE id=?", (doc,))
        db.execute("UPDATE words SET body='nothing of use' WHERE rowid IN (SELECT id FROM passage WHERE doc=?)", (doc,))
    assert not library.store.search(wid, "who are the auditors")["answerable"]
    library.worker.start()
    assert library.worker.wait(30)
    assert library.store.search(wid, "who are the auditors")["answerable"] and library.store.outdated(chunker.VERSION) == []


def test_vectors_kept_from_another_model_are_made_again(library):
    _, wid = library.open()
    doc = library.put(wid, "a.txt", b"The auditors are Rao and Company.")["id"]
    db = library.store.db
    ids = [r[0] for r in db.execute("SELECT id FROM passage WHERE doc=?", (doc,))]
    library.store.save_vectors(doc, ids, np.ones((len(ids), embedder.DIM), dtype=np.float32) / embedder.DIM ** 0.5)
    assert library.store.without_vectors() == []
    assert Store(library.store.where).without_vectors() == [], "opening the library again must not throw good vectors away"
    with db:
        db.execute("UPDATE setting SET value='another-model' WHERE name='vectors made by'")
    again = Store(library.store.where)
    assert again.without_vectors() == [doc] and len(again._vectors(wid)[0]) == 0


def test_a_library_of_the_first_version_opens(tmp_path):
    """Its tables had fewer columns. The file must open, and what is in it must be found."""
    import sqlite3
    where = tmp_path / "library"
    where.mkdir()
    old = sqlite3.connect(where / "library.db")
    old.executescript("""
        CREATE TABLE workspace (id TEXT PRIMARY KEY, created REAL, used REAL);
        CREATE TABLE document (id TEXT PRIMARY KEY, workspace TEXT NOT NULL REFERENCES workspace(id) ON DELETE CASCADE, name TEXT NOT NULL, kind TEXT,
            category TEXT, bytes INTEGER, sha256 TEXT, state TEXT NOT NULL, error TEXT, pages INTEGER, read INTEGER DEFAULT 0,
            passages INTEGER DEFAULT 0, vectors INTEGER DEFAULT 0, created REAL, finished REAL);
        CREATE TABLE page (doc TEXT NOT NULL REFERENCES document(id) ON DELETE CASCADE, number INTEGER NOT NULL, label TEXT, method TEXT, language TEXT,
            confidence REAL, problem TEXT, blocks TEXT, PRIMARY KEY (doc, number)) WITHOUT ROWID;
        INSERT INTO workspace VALUES ('w', 1, 1);
        INSERT INTO document VALUES ('d', 'w', 'a.txt', 'text', '', 10, 'x', 'ready', NULL, 1, 1, 0, 0, 1, 1);
        INSERT INTO page VALUES ('d', 1, 'page 1', 'text', 'en', 1.0, '', '[["p", "The auditors are Rao and Company.", 0]]');""")
    old.close()
    from ipo_setu.knowledge.jobs import Worker
    store = Store(where)
    worker = Worker(store)
    worker.start()
    assert worker.wait(30)
    assert store.search("w", "who are the auditors")["answerable"]
    worker.stop()


# ------------------------------------------------------------------ whose documents

def test_naming_another_companys_document_finds_nothing(library):
    _, a = library.open()
    _, b = library.open()
    doc = library.put(a, "board.txt", b"Aurora Mills will buy a loom for Rs 4.20 crore.")["id"]
    library.put(b, "own.txt", b"Our Company makes paper bags.")
    assert library.store.search(a, "Aurora loom", docs=[doc])["hits"]
    assert library.store.search(b, "Aurora loom", docs=[doc])["hits"] == []
    got = answer.answer("What will Aurora Mills buy?", store=library.store, workspace=b, docs=[doc], where="documents", write=False)
    assert "loom" not in json.dumps(got).lower()


def test_a_deleted_document_is_gone_from_every_answer(library):
    _, wid = library.open()
    doc = library.put(wid, "a.txt", b"The registrar is Zenith Share Services.")["id"]
    library.put(wid, "b.txt", b"The auditors are Rao and Company.")
    assert "Zenith" in json.dumps(answer.answer("who is the registrar", store=library.store, workspace=wid, where="documents", write=False))
    library.store.delete(wid, doc)
    assert "Zenith" not in json.dumps(answer.answer("who is the registrar", store=library.store, workspace=wid, where="documents", write=False))
    with pytest.raises(NotFound):
        library.store.page(wid, doc, 1)


def test_documents_that_disagree_are_both_shown(library):
    _, wid = library.open()
    library.put(wid, "march.txt", b"The authorised share capital of our Company is Rs 10,00,00,000.")
    library.put(wid, "june.txt", b"The authorised share capital of our Company is Rs 15,00,00,000.")
    got = answer.answer("What is our authorised share capital?", store=library.store, workspace=wid, where="documents", write=False)
    assert {s["title"] for s in got["sources"]} == {"march.txt", "june.txt"}


def test_a_file_can_be_erased_while_others_search(library):
    _, wid = library.open()
    keep = library.put(wid, "keep.txt", b"The auditors are Rao and Company.")["id"]
    wrong: list = []

    def ask():
        for _ in range(40):
            try:
                hits = library.store.search(wid, "who are the auditors")["hits"]
                if keep not in {h["doc"] for h in hits}:
                    wrong.append("the kept file was not found")
            except Exception as e:                      # noqa: BLE001 - any error is the finding
                wrong.append(repr(e))
    people = [threading.Thread(target=ask) for _ in range(4)]
    [p.start() for p in people]
    for n in range(12):
        gone = library.put(wid, f"{n}.txt", f"The auditors of company {n} are Somebody Else.".encode())["id"]
        library.store.delete(wid, gone)
    [p.join() for p in people]
    assert wrong == [] and [d["id"] for d in library.store.documents(wid)] == [keep]
