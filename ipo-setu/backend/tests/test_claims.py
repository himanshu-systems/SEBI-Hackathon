"""A genuine quotation under a sentence that says something else. Every case here once got through."""
import json
import re
from pathlib import Path

import pytest

from ipo_setu.figures import figures
from ipo_setu.knowledge import cells, claims
from ipo_setu.knowledge.law import library
from ipo_setu.knowledge.query import glossary
from ipo_setu.knowledge.quote import why_not

QUOTES = {
    "lock-in": "shall be locked-in for a period of three years from the date of commencement of commercial production or from the date of "
               "allotment in the initial public offer, whichever is later",
    "holding": "the promoters of the issuer shall hold at least twenty per cent. of the post-issue capital",
    "general": "shall not exceed fifteen per cent. of the amount being raised by the issuer or ₹10 crores, whichever is less",
    "barred": "An issuer shall not be eligible to make an initial public offer if any of its promoters or directors is a wilful defaulter "
              "or a fraudulent borrower",
    "allottees": "The minimum number of allottees in an initial public offer shall be two hundred",
    "refund": "if the number of allottees in an initial public offer is less than two hundred, all the monies shall be refunded",
    "agency": "If the issue size, excluding the size of offer for sale by selling shareholders, exceeds fifty crore rupees, the issuer shall "
              "make arrangements for the use of proceeds of the issue to be monitored by a credit rating agency",
    "notice": "make a public announcement in one English national daily newspaper within two working days of filing the draft offer document",
    "comments": "shall be made public for comments, if any, for a period of at least twenty one days from the date of filing",
    "group": "the promoter group may contribute to the minimum promoters' contribution",
    "wait": "only after a period of one year from the date of such final change",
}
BEFORE = {"notice": "(2) The issuer shall, after filing the draft offer document with the SME exchange, "}

TRUE = [
    ("lock-in", "The promoters' minimum contribution is locked in for three years."),
    ("lock-in", "These shares cannot be sold for 3 years."),
    ("lock-in", "The three-year lock-in runs from the later of the two dates."),
    ("lock-in", "प्रवर्तकों का अंशदान 3 साल तक लॉक रहता है।"),
    ("lock-in", "પ્રમોટરોનો ફાળો ત્રણ વર્ષ માટે લોક રહે છે."),
    ("holding", "Promoters must hold at least 20% after the issue."),
    ("holding", "Promoters cannot hold less than 20% after the issue."),
    ("holding", "इश्यू के बाद प्रवर्तकों के पास कम से कम 20% होना चाहिए।"),
    ("holding", "20% से कम नहीं होना चाहिए।"),
    ("general", "At most 15% of the money, or ₹10 crore if that is less."),
    ("general", "You may use up to 15% for general purposes."),
    ("general", "यह 15% या ₹10 करोड़ से अधिक नहीं हो सकता, जो भी कम हो।"),
    ("barred", "A company with a wilful defaulter as a director cannot make an IPO."),
    ("barred", "You can make an IPO only if none of the promoters is a wilful defaulter."),
    ("allottees", "There must be at least 200 allottees."),
    ("refund", "There must be at least 200 allottees."),
    ("refund", "With fewer than 200 allottees the money goes back."),
    ("agency", "A monitoring agency is needed if the issue is above ₹50 crore."),
    ("agency", "A monitoring agency is not needed for an issue of ₹50 crore or less."),
    ("notice", "The announcement must be made within 2 working days of filing."),
    ("comments", "The draft stays open for comments for at least 21 days."),
    ("comments", "मसौदा कम से कम 21 दिन तक सार्वजनिक रहता है।"),
    ("group", "Relatives in the promoter group can add to the contribution."),
    ("wait", "You can file one year after the change."),
]
FALSE = [
    ("lock-in", "The promoters' minimum contribution is locked in for three months.", "three years"),
    ("lock-in", "The promoters' contribution does not need to be locked in.", "not required"),
    ("lock-in", "It is locked for 3 years from the earlier of the two dates.", "whichever is later"),
    ("lock-in", "प्रवर्तकों का अंशदान 3 महीने तक लॉक रहता है।", "three years"),
    ("lock-in", "પ્રમોટરોનો ફાળો 3 મહિના માટે લોક રહે છે.", "three years"),
    ("holding", "Promoters may hold at most 20% after the issue.", "at least"),
    ("holding", "Promoters cannot hold more than 20% after the issue.", "at least"),
    ("holding", "इश्यू के बाद प्रवर्तकों के पास अधिकतम 20% हो सकता है।", "at least"),
    ("holding", "20% से अधिक नहीं होना चाहिए।", "at least"),
    ("general", "At least 15% of the money raised must go to general corporate purposes.", "at most"),
    ("general", "The limit is 15% or ₹10 lakh, whichever is less.", "10 lakh"),
    ("general", "The limit is 15% or ₹10 crore, whichever is higher.", "whichever is less"),
    ("general", "सीमा 15% या ₹10 करोड़ है, जो भी अधिक हो।", "whichever is less"),
    ("barred", "A company with a wilful defaulter as a director can make an IPO.", "forbids"),
    ("barred", "You are eligible if any promoter is a wilful defaulter.", "forbids"),
    ("allottees", "There can be at most 200 allottees.", "at least"),
    ("refund", "If there are more than 200 allottees, the money goes back.", "at most"),
    ("agency", "A monitoring agency is needed if the issue is below ₹50 crore.", "at least"),
    ("agency", "A monitoring agency is not required.", "not required"),
    ("notice", "The announcement must be made within 2 months of filing.", "two working days"),
    ("notice", "The announcement is optional.", "not required"),
    ("notice", "No newspaper announcement is required.", "not required"),
    ("comments", "The draft stays open for comments for 21 working days.", "twenty one days"),
    ("group", "The promoter group cannot add to the contribution.", "allows"),
    ("wait", "You can file one month after the change.", "one year"),
]


def judged(key: str, sentence: str) -> str:
    return why_not(sentence, QUOTES[key], BEFORE.get(key, "") + QUOTES[key])


@pytest.mark.parametrize("key,sentence", TRUE)
def test_a_fair_sentence_is_kept(key, sentence):
    assert judged(key, sentence) == ""


@pytest.mark.parametrize("key,sentence,reason", FALSE)
def test_a_sentence_that_says_something_else_is_dropped(key, sentence, reason):
    assert reason in judged(key, sentence)


LANGUAGES = [k for k in glossary()[0] if k not in ("en", "hi-Latn")]
NOT = {"hi": "नहीं", "mr": "नाही", "gu": "નથી", "bn": "নয়", "ta": "இல்லை", "te": "లేదు", "kn": "ಇಲ್ಲ", "ml": "ഇല്ല", "pa": "ਨਹੀਂ", "or": "ନାହିଁ"}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_same_in_every_language(lang):
    term = {t["en"]: t.get(lang, []) for t in glossary()}
    least, most = QUOTES["holding"], "shall not exceed twenty per cent. of the post-issue capital"
    limits = [w for w in term["maximum limit shall not exceed"] if w not in claims._JUST_LIMIT]
    assert term["minimum"] and limits
    for word in term["minimum"]:
        assert why_not(f"{word} 20%", least, least) == "" and "at most" in why_not(f"{word} 20%", most, most), word
    for word in limits:
        assert why_not(f"{word} 20%", most, most) == "" and "at least" in why_not(f"{word} 20%", least, least), word
    lock = QUOTES["lock-in"]
    for word in term["years"]:
        assert why_not(f"3 {word}", lock, lock) == "", word
    for word in term["months"] + term["days"]:
        assert "three years" in why_not(f"3 {word}", lock, lock), word
    for word in term["compulsory required"]:
        assert "not required" in why_not(f"{word} {NOT[lang]}", lock, lock), word


ONE_YEAR = ["The lock-in is one year.", "The lock-in is a year.", "The lock-in is 1 year.", "लॉक-इन एक वर्ष का है।", "लॉक-इन 1 वर्ष का है।", "લોક-ઇન એક વર્ષ છે.", "লক-ইন এক বছর।",
            "லாக்-இன் காலம் ஒரு ஆண்டு.", "లాక్-ఇన్ ఒక సంవత్సరం.", "ಲಾಕ್-ಇನ್ ಒಂದು ವರ್ಷ.", "ലോക്ക്-ഇൻ ഒരു വർഷം.", "ਲਾਕ-ਇਨ ਇੱਕ ਸਾਲ ਹੈ।", "ଲକ୍-ଇନ୍ ଏକ ବର୍ଷ।", "lock-in ek saal ka hai"]


@pytest.mark.parametrize("sentence", ONE_YEAR)
def test_one_year_is_a_length_of_time_although_one_is_mostly_no_figure(sentence):
    one, three = (f"shall be locked-in for a period of {n} from the date of allotment" for n in ("one year", "three years"))
    assert why_not(sentence, one, one) == ""
    assert why_not(sentence, three, three)


def test_one_as_an_ordinary_word():
    three, twice = "one of the lead managers shall hold it for three years", "shall submit its results on a half yearly basis within forty five days"
    assert why_not("One of the lead managers must hold it for three years.", three, three) == ""
    assert why_not("At least 1 lead manager must hold it.", three, three) == ""
    assert why_not("Results are filed twice a year, within 45 days.", twice, twice) == ""


NUMBERS = [p for p in json.loads((Path(__file__).resolve().parents[1] / "data" / "policy" / "parameters.json").read_text("utf-8"))["items"] if p["quote"]]


@pytest.mark.parametrize("p", NUMBERS, ids=lambda p: p["id"])
def test_every_registered_number_against_its_own_words(p):
    """SEBI's words for each limit the checks use, with the unit and the direction right, and then wrong."""
    quote, amount = p["quote"], f"{p['value']:g}"
    unit = p["unit"]
    if unit in ("years", "months", "days"):
        said = "one" if amount == "1" else amount
        assert why_not(f"The period is {said} {unit if said != 'one' else unit[:-1]}.", quote, quote) == ""
        wrong = "years" if unit == "months" else "months"
        assert why_not(f"The period is {said} {wrong if said != 'one' else wrong[:-1]}.", quote, quote)
    shape = {"%": "{}%", "₹ crore": "₹{} crore", "₹ lakh": "₹{} lakh"}.get(unit, "{} " + unit)
    amount, another = shape.format(amount), shape.format(f"{p['value'] + 7:g}")
    assert why_not(f"The figure given here is {amount}.", quote, quote) == ""
    assert why_not(f"The figure given here is {another}.", quote, quote)
    words = claims._plain(quote)
    all_of_them = figures(words)
    mine = [f for f in all_of_them if f"{float(f.value):g}" == f"{p['value']:g}" or unit == "₹ crore" and float(f.amount) == p["value"] * 1e7]
    sides = {claims._bound(words, f, all_of_them)[0] for f in mine} - {""}
    if len(sides) == 1 and not claims._CASE.search(words):
        forms = {"least": ("at least {}", "a minimum of {}", "not less than {}", "{} or more", "कम से कम {}", "ઓછામાં ઓછા {}", "குறைந்தபட்சம் {}"),
                 "most": ("at most {}", "a maximum of {}", "not more than {}", "up to {}", "{} or less", "अधिकतम {}", "વધુમાં વધુ {}", "அதிகபட்சம் {}")}
        for side, ways in forms.items():
            for way in ways:
                assert bool(why_not(way.format(amount), quote, quote)) == (side not in sides), way


def test_no_line_of_the_law_contradicts_itself():
    seen, wrong = set(), []
    for r in library().rows:
        for line in r["text"].split("\n"):
            if len(line) > 20 and line not in seen:
                seen.add(line)
                if why := claims.differs(f"As the text has it: {line}", line, line):
                    wrong.append((r["source"], r["ref"], why, re.sub(r"\s+", " ", line)[:200]))
    assert len(seen) > 5000 and not wrong, wrong[:5]


# ------------------------------------------------------------------ amounts, their units and their years

LIMIT = "Provided that the amount for general corporate purposes shall not exceed fifteen per cent. of the amount being raised by the issuer or ₹10 crores, whichever is lower."
RESULTS = "Restated statement of profit and loss (₹ in lakhs)\nParticulars | 2025 | 2024\nRevenue from operations | 10,064.84 | 6,070.89\nProfit after tax | 1,058.30 | 387.92"
RATIOS = "Accounting ratios (₹ in lakhs, except per share data)\nEarnings per share | 10.50 | 3.85\nNet worth | 2,038.07 | 979.77"
FACE = "The equity shares have a face value of ₹10 each and the issue aggregates to ₹45 crore."
REVENUE = "Revenue from operations | 10,064.84 | 6,070.89"


@pytest.mark.parametrize("sentence,quotation,source", [
    ("The limit is ₹10 crore, or 15% if that is lower.", LIMIT, LIMIT), ("The limit is 15% or ₹10 crore, whichever is lower.", LIMIT, LIMIT),
    ("सीमा ₹10 करोड़ है।", LIMIT, LIMIT), ("limit ₹10 karod hai", LIMIT, LIMIT), ("Each share has a face value of ₹10.", FACE, FACE),
    ("Revenue in fiscal 2025 was ₹10,064.84 lakh.", REVENUE, RESULTS), ("Revenue in fiscal 2024 was ₹6,070.89 lakh.", REVENUE, RESULTS),
    ("Revenue rose from ₹6,070.89 to ₹10,064.84 lakh.", REVENUE, RESULTS), ("Revenue (₹ in lakh) was 10,064.84.", REVENUE, RESULTS),
    ("Earnings per share were ₹10.50.", "Earnings per share | 10.50 | 3.85", RATIOS)])
def test_an_amount_told_with_its_unit_and_its_year_passes(sentence, quotation, source):
    assert why_not(sentence, quotation, source) == ""


@pytest.mark.parametrize("sentence,quotation,source", [
    ("The limit is ₹10.", LIMIT, LIMIT), ("सीमा ₹10 है।", LIMIT, LIMIT), ("सीमा रु. 10 है।", LIMIT, LIMIT), ("வரம்பு ₹10 ஆகும்.", LIMIT, LIMIT),
    ("The limit is ₹10 lakh.", LIMIT, LIMIT), ("The issue is of ₹45.", FACE, FACE),
    ("Revenue in fiscal 2025 was ₹10,064.84.", REVENUE, RESULTS), ("Net worth was ₹2,038.07.", "Net worth | 2,038.07 | 979.77", RATIOS),
    ("Revenue in fiscal 2024 was ₹10,064.84 lakh.", REVENUE, RESULTS), ("Revenue in fiscal 2025 was ₹6,070.89 lakh.", REVENUE, RESULTS),
    ("Revenue in fiscal 2025 was ₹10,064.84 crore.", REVENUE, RESULTS)])
def test_an_amount_without_its_crore_or_from_another_year_is_refused(sentence, quotation, source):
    assert why_not(sentence, quotation, source)


# ------------------------------------------------------------------ which year a figure stands under

YEARS = ["Particulars", "FY 2025", "FY 2024"]


@pytest.mark.parametrize("over, row, want", [
    (YEARS, ["Loans", "12", "14"], {"12": "FY 2025", "14": "FY 2024"}),
    (YEARS, ["Loans", "", "14"], {"14": "FY 2024"}),                                                    # a table with borders keeps the empty cell
    (["", "FY 2025", "FY 2024", "FY 2023"], ["Loans", "12", "14"], {"12": "FY 2025", "14": "FY 2024"}),
    (YEARS, ["Loans", "12", "14", "see the note"], {"12": "FY 2025", "14": "FY 2024"}),                 # the last column has no head
    (YEARS, ["Revenue from", "operations", "12", "14"], {"12": "FY 2025", "14": "FY 2024"}),            # a wide gap in the label
    (["FY 2025", "FY 2024"], ["Loans", "12", "14"], {"12": "FY 2025", "14": "FY 2024"}),
    (["Particulars", "Annexure No.", "FY 2025", "FY 2024"], ["Basic EPS", "11", "12"], {"11": "FY 2025", "12": "FY 2024"}),
    # Nobody can tell which figure is missing in these, or what one of them is:
    (YEARS, ["Loans", "12"], {}), (["FY 2025", "FY 2024", "FY 2023"], ["Loans", "12", "14"], {}), (YEARS, ["Revenue from", "operations", "12"], {}),
    (["Particulars", "FY 2025", "FY 2024", "Change %"], ["Loans", "14", "5%"], {}),
    (["Particulars", "Note No.", "FY 2025", "FY 2024"], ["Loans from", "directors", "12", "100", "200"], {})])
def test_a_figure_stands_under_its_own_year_or_under_none(over, row, want):
    got = {row[j]: over[k] for j, k in cells._aligned(row, over) if row[j][:1].isdigit()}
    assert got == want


def test_a_figure_beside_an_empty_cell_is_not_given_to_the_wrong_year():
    table = "Particulars | FY 2025 | FY 2024 | FY 2023\nRevenue from operations | 100.10 | 90.20 | 80.30\nLoans from directors |  | 14.75 | 16.20"
    row = table.split("\n")[-1]
    at = [[table.index(row), len(table)]]
    assert cells.check("Loans from directors were 14.75 in FY 2025.", row, at, table)[0] == "it says 2025, and the figure it quotes stands under 2024"
    assert cells.check("Loans from directors were 14.75 in FY 2024.", row, at, table) == ("", "FY 2024")
