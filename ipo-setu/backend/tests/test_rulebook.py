"""The law, from SEBI's print to our passages. A rulebook is read by where its words stand: a small raised number leads to a
footnote, a line of two inches parts the footnotes from the text, and a box is a table. Each of these was once read wrongly, and
a condition was missing from an answer without anybody noticing."""
from __future__ import annotations

import json
import re

import pytest

from ipo_setu.knowledge import chunker, corpus, pdftext, regparse
from ipo_setu.knowledge.law import FOLDER
from ipo_setu.knowledge.textnorm import cells_of
from papers import drawn, rule, ruled, words

pytestmark = pytest.mark.xdist_group("law")
MANIFEST = json.loads((FOLDER / "manifest.json").read_text("utf-8"))["sources"]
BY_2025 = "by the SEBI (Issue of Capital and Disclosure Requirements) (Amendment) Regulations, 2025 w.e.f. 08.03.2025"


def read(tmp_path, *pages):
    (tmp_path / "law.pdf").write_bytes(drawn(*pages))
    return regparse.read(tmp_path / "law.pdf")


def shown(tmp_path, *ops, **kw) -> list[str]:
    (tmp_path / "page.pdf").write_bytes(drawn(list(ops)))
    with pdftext.PdfFile(tmp_path / "page.pdf") as pdf:
        return [ln.text for ln in pdf.page(1, **kw).lines]


# ------------------------------------------------------------------ words

def test_words_pressed_together_are_parted(tmp_path):
    assert shown(tmp_path, words(72, 700, "Every~Bidder~shall pay the~amount in~full.")) == ["Every Bidder shall pay the amount in full."]


@pytest.mark.parametrize("apart", [1.3, 1.8])
def test_letters_set_apart_are_one_word(tmp_path, apart):
    """In such a heading the gaps between the letters are as wide as those between pressed words."""
    assert shown(tmp_path, words(72, 700, "PROSPECTUS", apart=apart)) == ["PROSPECTUS"]


def test_an_italic_f_does_not_swallow_the_space_before_it(tmp_path):
    line = "summary of financial information of five years, of the price and of funds"
    assert shown(tmp_path, words(72, 700, line, face="F3")) == [line]


def test_raised_letters_stay_in_their_line(tmp_path):
    x = [72]

    def put(text, size=11, up=0):
        out = words(x[0], 700 + up, text, size)
        x[0] += 0.5561 * size * len(text) if text.isdigit() else {"st": 5.5, "th": 5.9}.get(text, 200)
        return out
    x[0] = 72
    first = [put("31"), put("st", 7, 4.4)]
    assert shown(tmp_path, *first, words(x[0] + 3, 700, "March 2025")) == ["31st March 2025"]


@pytest.mark.parametrize("cell", ["-", "—"])
def test_a_row_of_dashes_in_a_table_is_kept(tmp_path, cell):
    """A dash in every cell says "none" seventeen times. It is no border typed with dashes."""
    row = [words(72, 700, "Mutual Funds")] + [words(170 + 24 * i, 700, cell) for i in range(17)]
    assert shown(tmp_path, *row) == ["Mutual Funds" + f" | {cell}" * 17]


@pytest.mark.parametrize("border", ["-" * 60, "- " * 40, "_" * 60, "— " * 20])
def test_a_border_typed_with_dashes_is_left_out(tmp_path, border):
    assert shown(tmp_path, words(72, 700, "Name and address"), words(72, 690, border), words(72, 676, "Signature")) == ["Name and address", "Signature"]


def test_the_rupee_sign_of_the_old_font_is_read(tmp_path):
    from ipo_setu.knowledge.textnorm import clean
    assert clean("(` in lakhs) ` 50,000/- and `10,000") == "(₹ in lakhs) ₹ 50,000/- and ₹10,000"
    assert clean("the `5` in a program, a ` alone") == "the `5` in a program, a ` alone"


# ------------------------------------------------------------------ footnotes

TEXT = [words(72, 760, "1. (1) The issuer shall file "), words(222, 764, "1", 6.5), words(226, 760, "[the draft] with the exchange."),
        words(72, 740, "(2) The fees are as follows:"), words(72, 724, "1 Up to ten crore rupees one lakh rupees", 8),
        words(72, 712, "2 More than ten crore rupees two lakh rupees", 8)]
NOTE = [words(72, 190, "1", 5), words(76, 187, f"Substituted {BY_2025} for the words “a draft”.", 8)]


@pytest.mark.parametrize("line", [True, False], ids=["with the drawn line", "without it"])
def test_small_print_in_the_text_is_no_footnote(tmp_path, line):
    """A list of fees in the size of the footnotes, numbered from 1, was taken for footnotes, and was gone from the law."""
    body, notes = read(tmp_path, TEXT + ([rule(72, 200, 216, 200)] if line else []) + NOTE)
    assert [(n.num, n.text[:11]) for n in notes] == [(1, "Substituted")]
    assert [ln.notes for ln in body if "file" in ln.text] == [[1]]
    assert {"1 Up to ten crore rupees one lakh rupees", "2 More than ten crore rupees two lakh rupees"} <= {ln.text for ln in body}


def test_a_footnote_goes_on_overleaf(tmp_path):
    quoted = f"Substituted {BY_2025}. Prior to its substitution it read as under: “The issuer shall file"
    first = [words(72, 760, "1. (1) The issuer shall wait "), words(222, 764, "1", 6.5), words(226, 760, "[a year]."), words(72, 740, "It shall say so.")]
    body, notes = read(tmp_path, [*first, words(72, 190, "1", 5), words(76, 187, quoted, 8)],
                       [words(72, 760, "(2) It shall publish the draft at once."), words(72, 740, "It shall also tell the exchange."),
                        words(76, 187, "the draft within six months.”", 8)])
    assert [n.text.endswith("shall file the draft within six months.”") for n in notes] == [True]
    assert body[-1].text == "It shall also tell the exchange."


@pytest.mark.parametrize("mark", [words(180, 760, "1", 6.5), words(180, 760, "1", 11)], ids=["small but not raised", "as large as the words"])
def test_a_number_right_before_a_bracket_is_a_footnotes(tmp_path, mark):
    size = 11 if b"11.00" in mark else 6.5
    body, notes = read(tmp_path, [words(72, 760, "1. (1) In relation to a"), mark, words(180 + 0.5561 * size, 760, "[share transfer] facility."),
                                  words(72, 740, "It is kept open for all of them."), rule(72, 200, 216, 200), *NOTE])
    assert "1[" not in body[0].text and "[share transfer] facility." in body[0].text and body[0].notes == [1]


@pytest.mark.parametrize("said, wanted", [
    (f"Inserted {BY_2025}.", {"action": "inserted", "by": "(Amendment) 2025", "wef": "2025-03-08"}),
    ("Omitted by the SEBI (Issue of Capital and Disclosure Requirements) (Fourth Amendment) Regulations, 2019 w.e.f. July 29, 2019.",
     {"action": "omitted", "by": "(Fourth Amendment) 2019", "wef": "2019-07-29"}),
    ("Substituted by the SEBI (Issue of Capital and Disclosure Requirements) (Amendment) Regulations, 2020 w.e.f. 24.27.2018 for the word “any”.",
     {"action": "substituted", "wef": "", "priorWords": "any"}),              # a day that does not exist is no day
    (f"Omitted {BY_2025}. Before omission, regulation 38 read as under: “38. (1) The issuer shall deposit one per cent.”",
     {"action": "omitted", "prior": "38. (1) The issuer shall deposit one per cent."}),
    (f"Substituted {BY_2025}. Prior to its substitution, it read as follows: ‘(a) the “lead manager” shall sign;’",
     {"prior": "(a) the “lead manager” shall sign;"}),
    (f"The words “or its promoters” omitted {BY_2025}.", {"action": "omitted", "priorWords": "or its promoters"}),
    ("Renumbered as sub-regulation (4) by the SEBI (Issue of Capital and Disclosure Requirements) (Amendment) Regulations, 2025 w.e.f. 08.03.2025.",
     {"action": "renumbered"}),
    ("In this regulation the word “day” means a working day.", None),
])
def test_what_a_footnote_says_of_the_history(said, wanted):
    got = regparse.amendments([regparse.Footnote(1, 1, said)])
    if wanted is None:
        assert got == {}
    for key, value in (wanted or {}).items():
        assert got[1][key] == value


def test_ibid_is_the_amendment_before_it():
    got = regparse.amendments([regparse.Footnote(1, 1, f"Inserted {BY_2025}."), regparse.Footnote(2, 1, "Omitted, ibid. Prior to omission, it read as under: “(d) others.”")])
    assert got[2] == {"note": 2, "action": "omitted", "by": "(Amendment) 2025", "wef": "2025-03-08", "prior": "(d) others.", "priorWords": None}


# ------------------------------------------------------------------ tables

def test_a_table_inside_a_table_is_read_once_and_in_its_place(tmp_path):
    outer, inner = ruled([72, 110, 500], [600, 560, 420, 380]), ruled([130, 300, 480], [530, 510, 490])
    body, _ = read(tmp_path, [
        words(72, 700, "Annexure"), outer, inner,
        words(80, 580, "4"), words(116, 580, "Objects of the issue"), words(80, 545, "5"), words(116, 545, "Shareholding as follows:"),
        words(136, 515, "Name"), words(306, 515, "Number of shares"), words(136, 495, "Promoter"), words(306, 495, "to be filled in"),
        words(80, 400, "6"), words(116, 400, "Financial information")])
    assert [ln.text for ln in body] == ["Annexure", "4 | Objects of the issue", "5 | Shareholding as follows:", "Name | Number of shares",
                                        "Promoter | to be filled in", "6 | Financial information"]


def line(text, table=1, bold=False, notes=()):
    return regparse.Line(1, text, 11, bold, list(notes), table)


def test_a_row_further_down_knows_its_heads():
    said = [line("S. No. | Name | Shares", bold=True), line("Promoters"), line("1. | A | 5"), line("Public"), line("2. | B | 6"),
            line("S. No. | Name | Shares", 2, bold=True), line("3. | C | 7", 2), line("(b) Others:", 0), line("Total | 18", 3)]
    paras = regparse.flow(said)
    assert [(p.text, p.head) for p in paras] == [
        ("S. No. | Name | Shares", ""), ("Promoters", "S. No. | Name | Shares"), ("1. | A | 5", "S. No. | Name | Shares\nPromoters"),
        ("Public", "S. No. | Name | Shares"), ("2. | B | 6", "S. No. | Name | Shares\nPublic"),
        ("3. | C | 7", "S. No. | Name | Shares\nPublic"), ("(b) Others:", ""), ("Total | 18", "")]      # printed again overleaf: said once


def test_a_provision_for_a_time_that_is_over_is_history():
    """The halved fees of 2020 still stand in SEBI's print, beside those that are paid today."""
    body = [line("Size | Fees", notes=[1]), line("Up to ten crore | one lakh rupees"),
            line("[Size | Fees", 2, True, [2]), line("Up to ten crore # | fifty thousand rupees.]", 2), line("# to be read as twenty-five crore", 2), line("(b) Rights issue:", 0)]
    notes = [regparse.Footnote(1, 1, f"Inserted {BY_2025}."),
             regparse.Footnote(2, 1, "Inserted by the SEBI (Payment of Fees) (Amendment) Regulations, 2020 for the period from 01.06.2020 to 31.12.2020.")]
    regparse._over(body, notes)
    assert [ln.text for ln in body] == ["Size | Fees", "Up to ten crore | one lakh rupees", "(b) Rights issue:"]
    assert body[1].notes == [2]
    was = regparse.amendments(notes)[2]
    assert (was["action"], was["wef"], was["until"]) == ("ended", "2020-06-01", "2020-12-31")
    assert was["prior"] == "Size | Fees\nUp to ten crore # | fifty thousand rupees.\n# to be read as twenty-five crore"


@pytest.mark.parametrize("until", ["31.12.2030", "31.13.2020"])
def test_a_provision_that_still_applies_stays(until):
    body = [line("(a) Public issue:", 0), line("[Up to ten crore | fifty thousand rupees]", notes=[1])]
    regparse._over(body, [regparse.Footnote(1, 1, f"Inserted by the SEBI (Payment of Fees) (Amendment) Regulations, 2020 for the period from 01.06.2020 to {until}."),
                          regparse.Footnote(2, 1, f"Inserted {BY_2025}.")])
    assert len(body) == 2


# ------------------------------------------------------------------ nothing may get lost

def test_a_law_text_that_lost_words_is_refused(tmp_path, monkeypatch):
    lines = [words(72, 780 - 16 * i, f"({i}) The issuer shall comply with requirement number {i} of the exchange.") for i in range(1, 40)]
    (tmp_path / "c.pdf").write_bytes(drawn(lines))
    src = dict(id="c", title="A circular", short="C", kind="circular", authority=2, status="in_force", as_of="2026-01-01", page="", url="")
    info, rows = corpus.read_source(src, tmp_path / "c.pdf")
    assert info["held"] == 1.0 and "requirement number 39" in rows[-1]["text"]
    whole = chunker.passages
    monkeypatch.setattr(chunker, "passages", lambda pages: [p for p in whole(pages)][:-1])
    with pytest.raises(ValueError, match="of its words could be read; missing are, for example, "):
        corpus.read_source(src, tmp_path / "c.pdf")


def test_a_law_text_whose_footnotes_run_into_it_is_refused(tmp_path):
    """Their earlier wordings would be quoted as what the law says."""
    src = dict(id="r", title="Regulations", short="R", kind="regulation", authority=1, status="in_force", as_of="2026-01-01", page="", url="", unit="Reg")
    law = [words(72, 760, "CHAPTER I", face="F2"), words(72, 740, "PRELIMINARY", face="F2"),
           *(op for i in range(1, 9) for op in (words(72, 740 - 40 * i, f"Duty number {i}", face="F2"), words(72, 725 - 40 * i, f"{i}. The issuer shall wait "),
                                                words(206, 729 - 40 * i, f"{i}", 6.5), words(210, 725 - 40 * i, f"[six months for {i}] before it files.")))]
    notes = [f"Substituted {BY_2025}. Prior to its substitution, it read as “a year for {i}”." for i in range(1, 9)]
    marked = [op for i, n in enumerate(notes, 1) for op in (words(72, 193 - 12 * i, str(i), 5), words(76, 190 - 12 * i, n, 8))]
    (tmp_path / "good.pdf").write_bytes(drawn([*law, rule(72, 200, 216, 200), *marked]))
    _, rows = corpus.read_source(src, tmp_path / "good.pdf")
    assert [r["ref"] for r in rows] == [f"Reg {i}" for i in range(1, 9)]
    assert not any("a year" in r["text"] for r in rows) and [r["meta"]["amendments"][0]["prior"] for r in rows] == [f"a year for {i}" for i in range(1, 9)]
    (tmp_path / "bad.pdf").write_bytes(drawn([*law, *(words(72, 190 - 12 * i, n, 11) for i, n in enumerate(notes, 1))]))
    with pytest.raises(ValueError, match="footnotes could be told from the text"):
        corpus.read_source(src, tmp_path / "bad.pdf")


# ------------------------------------------------------------------ the law as it is stored

def rows(source: str) -> list[dict]:
    return [json.loads(x) for x in (FOLDER / f"{source}.jsonl").read_text("utf-8").splitlines()]


@pytest.mark.parametrize("source", MANIFEST, ids=lambda s: s["id"])
def test_a_stored_text_is_whole_and_clean(source):
    if source["url"]:
        assert source["held"] >= 0.99
    for r in rows(source["id"]):
        said = r["heading"] + r["text"] + json.dumps(r.get("meta", {}), ensure_ascii=False)
        assert not re.search(r"[\x00-\x09\x0b-\x1f\x7f\u00ad\ue000-\uf8ff\ufffd]", said), r["ref"]
        assert not re.search(r"\*\*|(?<!\w)`(?!\w)|\]\(http", r["text"]) or source["kind"] != "notes", r["ref"]


@pytest.mark.parametrize("source, last, none", [("icdr-2018", 818, set()), ("lodr-2015", 795, {47}), ("scrr-1957", 64, set())])
def test_every_amendment_is_kept_beside_the_text_it_changed(source, last, none):
    """SEBI numbers the footnotes of a text without a gap, so a missing one is ours. Footnote 47 of the LODR is no amendment."""
    kept = {a["note"] for r in rows(source) for a in r.get("meta", {}).get("amendments", [])}
    assert kept == set(range(1, last + 1)) - none


@pytest.mark.parametrize("source, unit, skipped", [("icdr-2018", "Reg", {"Reg 64(2)", "Reg 108(1)"}), ("lodr-2015", "Reg", set()), ("scrr-1957", "Rule", {"Rule 21(1)"})])
def test_every_missing_number_was_omitted_by_somebody(source, unit, skipped):
    """Regulations 292A to 292P were once missing altogether. ``skipped`` are numbers SEBI's own print does not have."""
    subs, omitted = {}, set()
    for r in rows(source):
        omitted |= {a["at"] for a in r.get("meta", {}).get("amendments", []) if a.get("at") and a["action"] == "omitted"}
        for ref in (r["ref"], *r["refs"]):
            if m := re.match(rf"{unit} (\d+[A-Z]*)(?:\((\d+)[A-Z]*\))?", ref):
                subs.setdefault(m[1], set()).update([int(m[2])] if m[2] else [])
    whole = {int(re.match(r"\d+", n)[0]) for n in subs}
    missing = {f"{unit} {n}" for n in range(1, max(whole) + 1) if n not in whole}
    missing |= {f"{unit} {n}({k})" for n, have in subs.items() for k in range(1, max(have, default=0) + 1) if k not in have}
    assert len(whole) > 20 and missing - omitted <= skipped


def provision(source: str, ref: str) -> str:
    return "\n".join(r["text"] for r in rows(source) if r["ref"] == ref or ref in r["refs"])


@pytest.mark.parametrize("source, ref, said", [
    ("scrr-1957", "Rule 8(8)(a)-(f)", "(e) the Industrial Credit and Investment Corporation"), ("scrr-1957", "Rule 8(8)(n)", "Category I and Category II foreign"),
    ("scrr-1957", "Rule 8(7)", "Any provident fund represented by its trustees"), ("lodr-2015", "Reg 41A(1)", "SR equity shares shall be treated at par"),
    ("lodr-2015", "Reg 43A(1)", "top 1000 listed entities"), ("lodr-2015", "Reg 63(2)", "(b) regulation 51;"), ("icdr-2018", "Reg 292P", "Zero Coupon Zero Principal Instruments"),
    ("icdr-2018", "Schedule VI, Part E, Annexure I, item 1", "in not more than 500 words"), ("icdr-2018", "Reg 230(1)(h)", "repayment of loan taken from promoter")])
def test_what_once_was_lost_is_there(source, ref, said):
    """Each of these had been left out, or stood under another number, in an earlier library."""
    assert said in provision(source, ref)


def test_the_fees_and_limits_of_the_tables_stand_in_their_columns():
    def fees(item: str) -> list[list[str]]:
        return [cells_of(x) for x in provision("icdr-2018", f"Schedule III, item 2({item})").split("\n") if "| " in x]
    head, small, middle, large = fees("a")
    assert head[1:] == ["Amount / Rate of fees", "Amount / Rate of fees for filing within one year after expiry of SEBI Observation letter"]
    assert small[1] == "A flat charge of one lakh rupees (₹1,00,000/-)." and middle[1:] == ["0.1 per cent. of the issue size.", "0.05 per cent of the issue size."]
    assert large[1].startswith("Five crore rupees (₹5,00,00,000/-) plus 0.025 per cent.")
    assert [c[1] for c in fees("b")[1:]] == ["A flat charge of fifty thousand rupees (₹50,000/-).", "0.05 per cent. of the issue size."]
    assert fees("d")[0] == ["", "Amount / Rate of fees"], "the first column has no head, and the only head does not stand over it"
    limits = [cells_of(x) for x in provision("lodr-2015", "Schedule XII").split("\n") if x.startswith(("(I)", "(II)", "(III)"))]
    assert [c[0] for c in limits] == ["(I) Up to ₹20,000 Crore", "(II) More than ₹20,000 Crore to upto ₹40,000 Crore", "(III) More than ₹40,000 Crore"]
    assert limits[1][1].startswith("₹2,000 Crore + 5%") and limits[2][1].startswith("₹3,000 Crore + 2.5%")


def test_what_applied_only_for_a_time_is_no_law_any_more():
    """SEBI halved some fees from June to December 2020. The halves stood beside the full fees, as if both applied."""
    ended = [a for r in rows("icdr-2018") for a in r.get("meta", {}).get("amendments", []) if a["action"] == "ended"]
    assert {(a["wef"], a["until"]) for a in ended} == {("2020-06-01", "2020-12-31")} and all(a["prior"] for a in ended)


@pytest.mark.parametrize("page, heading, said, not_said", [
    (28, "Suggested Draft of the Regulation based on the proposal", "six months from the date of allotment", "three years from the date of commencement of commercial production"),
    (28, "Existing Provisions", "one year from the date of allotment", "six months from the date of allotment")])
def test_a_proposal_is_told_from_the_rule_in_force(page, heading, said, not_said):
    """Both stand side by side in SEBI's paper and were read across: one sentence made of two."""
    text = "\n".join(r["text"] for r in rows("cp-sme-2026-10") if r["page"][0] in (page, page + 1) and r["heading"].endswith(f"5.4.6. Proposed Amendments to the SEBI ICDR Regulations > {heading}"))
    assert said in text and not_said not in text
