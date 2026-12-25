"""The same thing in ten Indian languages: words, figures, dates, units, provisions, sentences.

The examples stand in ``tests/languages/*.txt``, so that whoever speaks one of these languages can add a line without
touching code. A mistake here is silent: a figure loses its crore, a quarter becomes a year, a wrong sentence passes.
"""
from __future__ import annotations

import importlib
import json
import pkgutil
import re
import re._constants as C
import re._parser as P
from pathlib import Path

import pytest

import ipo_setu
from ipo_setu import figures
from ipo_setu.intake import periods
from ipo_setu.intake.tables import unit_in
from ipo_setu.knowledge import answer, claims, refs
from ipo_setu.knowledge import query as Q
from ipo_setu.knowledge.law import library
from ipo_setu.knowledge.textnorm import ENDS, any_spelling, fold, one_spelling
from ipo_setu.privacy import mask

HERE = Path(__file__).parent / "languages"
DATA = Path(__file__).parent.parent / "data"
TEN = {"hi", "mr", "gu", "bn", "ta", "te", "kn", "ml", "pa", "or"}


def lines(name: str) -> list[str]:
    found = [x for x in (HERE / f"{name}.txt").read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]
    assert len(found) >= 10, name
    return found


def rows(name: str) -> list[list[str]]:
    return [[c.strip() for c in x.split(" | ")] for x in lines(name)]


# ------------------------------------------------------------------ words

@pytest.mark.xdist_group("law")
def test_borrowed_words_are_found_by_their_sound():
    sounds = library().sounds
    known = {w[:4] for words in sounds.values() for w in words}
    right, missed, wrong = [], [], []
    for line in lines("borrowed"):
        lang, _, pairs = line.partition(":")
        for pair in pairs.split(","):
            word, english = pair.strip().split("=")
            if english[:4] not in known:
                continue
            got = Q.by_sound(fold(word), sounds)
            (right if any(g[:4] == english[:4] for g in got) else wrong if got else missed).append(f"{lang} {word}={english}: {got[:2]}")
    total = len(right) + len(missed) + len(wrong)
    assert total > 350
    assert len(right) >= 0.91 * total, missed
    assert len(wrong) <= 2, wrong


@pytest.mark.xdist_group("law")
def test_everyday_words_are_hardly_ever_taken_for_english_ones():
    law, seen = library(), set()
    for line in lines("everyday"):
        lang, _, words = line.partition(":")
        words = words.split()
        got = {w: Q.by_sound(fold(w), law.sounds) for w in words}
        taken = [(w, g[0]) for w, g in got.items() if g and g[0] not in law._elsewhere]     # स्कूल is "school" indeed
        seen.add(lang)
        assert len(words) > 50 and len(taken) <= 0.1 * len(words), (lang, taken)
    assert seen == TEN


@pytest.mark.xdist_group("law")
def test_everyday_words_are_read_as_what_they_mean():
    """Complaint, delay, meeting, newspaper: a question in plain words is lost when they are unknown."""
    law, checked, wrong = library(), 0, []
    for english, *cells in rows("concepts"):
        assert len(cells) == len(TEN), english
        for word in (w.strip() for cell in cells if cell != "-" for w in cell.split(",")):
            read = Q.parse(word, law.sounds, lambda x: law.count(x) > 0)
            checked += 1
            if not {t for g in read.gloss for t in Q.tokens(g)} & set(Q.tokens(english)):
                wrong.append((english, word, read.gloss))
    assert checked > 600 and not wrong, wrong[:20]


def test_small_words_and_words_of_the_law_are_kept_apart():
    """A word in both lists is taken for grammar, and what the question is about is lost."""
    stems = {one_spelling(w): t["en"] for t in Q.glossary() for lang in TEN for w in t[lang]}
    both = {w: stems[w] for w in Q._STOP_INDIC if w in stems}
    assert len(stems) > 2500 and len(Q._STOP_INDIC) > 5000 and len(both) <= 6, both


def test_every_way_to_spell_a_word_is_one_word():
    same, other = [], []
    for line in lines("spellings"):
        (same if " = " in line else other).append(re.split(" [=/] ", line))
    assert len(same) > 30 and len(other) >= 10
    for a, b in same:
        assert fold(a) == fold(b), (a, b)
        for x, y in ((a, b), (b, a), (a, a), (b, b)):
            assert re.fullmatch(any_spelling(x) + ENDS, y), (x, y)
    for a, b in other:
        assert fold(a) != fold(b) and not re.fullmatch(any_spelling(a), b), (a, b)


def test_the_pattern_of_a_word_finds_it_written_and_folded():
    terms = json.loads((DATA / "glossary.json").read_text(encoding="utf-8"))["terms"]
    words = {w for t in terms for lang, ws in t.items() if lang in TEN for w in ws}
    words |= {w for line in (DATA / "small_words.txt").read_text(encoding="utf-8").splitlines() if line[:3] in {f"{x}:" for x in TEN} for w in line[3:].split()}
    words |= {w for lang in json.loads((DATA / "number_words.json").read_text(encoding="utf-8"))["words"].values() for ws in lang.values() for w in ws}
    assert len(words) > 4000
    for w in words:
        pattern = re.compile(any_spelling(w))
        assert pattern.fullmatch(w) and pattern.fullmatch(one_spelling(w)), w


# ------------------------------------------------------------------ patterns

def _indian(code: int | None) -> bool:
    return code is not None and 0x0900 <= code < 0x0E00 and code not in (0x0964, 0x0965)


def _last(seq) -> set[int | None]:
    """The characters that a part of a pattern can end with. None: it may be empty."""
    out: set[int | None] = set()
    for op, av in reversed(list(seq)):
        if op is C.LITERAL:
            here = {av}
        elif op is C.SUBPATTERN:
            here = _last(av[3])
        elif op is C.ATOMIC_GROUP:
            here = _last(av)
        elif op is C.BRANCH:
            here = set().union(*(_last(b) for b in av[1]))
        elif op in (C.MAX_REPEAT, C.MIN_REPEAT, C.POSSESSIVE_REPEAT):
            here = _last(av[2]) | ({None} if av[0] == 0 else set())
        elif op is C.IN:
            here = {x for o, a in av if o is C.RANGE for x in a} | {a for o, a in av if o is C.LITERAL}
        else:
            here = {None} if op in (C.ASSERT, C.ASSERT_NOT, C.AT) else {0}
        out |= here - {None}
        if None not in here:
            return out
    return out | {None}


def _inside(op, av):
    if op is C.SUBPATTERN:
        yield av[3]
    elif op is C.ATOMIC_GROUP:
        yield av
    elif op is C.BRANCH:
        yield from av[1]
    elif op in (C.MAX_REPEAT, C.MIN_REPEAT, C.POSSESSIVE_REPEAT):
        yield av[2]
    elif op in (C.ASSERT, C.ASSERT_NOT):
        yield av[1]


def _cut_short(seq) -> bool:
    r"""Whether \b or (?!\w) stands right behind an Indian letter."""
    items = list(seq)
    for i, (op, av) in enumerate(items):
        ends = op is C.AT and av is C.AT_BOUNDARY or op is C.ASSERT_NOT and av[0] == 1 and list(av[1]) == [(C.IN, [(C.CATEGORY, C.CATEGORY_WORD)])]
        if ends and i and any(map(_indian, _last(items[:i]))) or any(map(_cut_short, _inside(op, av))):
            return True
    return False


def _patterns(value, depth=0):
    if isinstance(value, re.Pattern):
        yield value
    elif depth < 4 and isinstance(value, (dict, list, tuple, set)):
        for v in value.values() if isinstance(value, dict) else value:
            yield from _patterns(v, depth + 1)


def test_no_pattern_ends_an_indian_word_the_english_way():
    r"""A vowel sign is no letter to Python, so \b after "लाभ को" fails behind the last sign. Use BEGINS and ENDS."""
    assert _cut_short(P.parse(r"(?:लाख|करोड़ी)\b")) and _cut_short(P.parse(r"टका(?!\w)")) and not _cut_short(P.parse(r"लाख|\brs\b"))
    seen = 0
    for m in pkgutil.walk_packages(ipo_setu.__path__, "ipo_setu."):
        module = importlib.import_module(m.name)
        for name, value in vars(module).items():
            for p in _patterns(value) if not name.startswith("__") else ():
                if isinstance(p.pattern, str) and any(_indian(ord(c)) for c in p.pattern):
                    seen += 1
                    assert not _cut_short(P.parse(p.pattern, p.flags)), f"{module.__name__}.{name}"
    assert seen > 60


@pytest.mark.parametrize("question", ["क्या यह अनिवार्य है।", "यह नियम।", "এটা কি বাধ্যতামূলক।", "ఇది తప్పనిసరి।", "ਕੀ ਇਹ ਜ਼ਰੂਰੀ।"])
def test_a_word_before_the_full_stop_is_a_word(question):
    assert answer._RULE.search(question)


# ------------------------------------------------------------------ figures, dates, units

@pytest.mark.parametrize("text,value,unit", rows("figures"))
def test_figures_and_their_units(text, value, unit):
    got = figures.figures(text)
    assert [(f.value, f.unit or "-") for f in got] == [(figures.Decimal(value), unit)]


@pytest.mark.parametrize("heading,period", rows("headings"))
def test_the_period_over_a_column(heading, period):
    got = periods.parse(heading)
    assert (f"{got.end} {got.months}" if got else "-") == period


@pytest.mark.parametrize("text,unit", rows("units"))
def test_the_unit_over_a_table(text, unit):
    assert (unit_in(text) or "-") == unit


def test_months_of_ten_languages():
    for line in periods._ELSEWHERE.split("\n"):
        names = line.split()
        assert len(names) in (0, 12)
        for month, name in enumerate(names, 1):
            for text in (f"28 {name} 2025", f"२८ {name} २०२५", f"28 {name}, 2025"):
                assert [d.isoformat() for _, _, d in periods.dates(text)] == [f"2025-{month:02}-28"], text


# ------------------------------------------------------------------ provisions

@pytest.mark.parametrize("text,wanted", rows("provisions"))
def test_a_provision_is_known_by_its_name(text, wanted):
    assert (", ".join(n.ref + (f" @ {n.law}" if n.law else "") for n in refs.named(text)) or "-") == wanted


# ------------------------------------------------------------------ what a sentence says

_SENTENCES = lines("sentences")
_QUOTED = {m[1]: m[2] for x in _SENTENCES if (m := re.match(r"\[([\w-]+)\] (.+)", x))}
_SAID = [(x[0], *(c.strip() for c in x[1:].split(" | "))) for x in _SENTENCES if x[0] in "+-"]


def test_the_sentences_cover_every_language():
    for sign in "+-":
        assert {lang for s, _, lang, _ in _SAID if s == sign} == TEN
    assert {quoted for _, quoted, _, _ in _SAID} == set(_QUOTED)


@pytest.mark.parametrize("sign,quoted,lang,sentence", _SAID)
def test_a_sentence_against_its_quotation(sign, quoted, lang, sentence):
    objection = claims.differs(sentence, _QUOTED[quoted])
    assert bool(objection) == (sign == "-"), objection


# ------------------------------------------------------------------ private numbers

@pytest.mark.parametrize("text", [
    "बैंक खाता संख्या 123456789012 में", "खाता नं. 1234 5678 9012 3", "खाते क्रमांक 123456789012", "ખાતા નંબર 123456789012", "ব্যাংক অ্যাকাউন্ট নম্বর ১২৩৪৫৬৭৮৯০১২",
    "வங்கி கணக்கு எண் 123456789012", "బ్యాంకు ఖాతా సంఖ్య 123456789012", "ಬ್ಯಾಂಕ್ ಖಾತೆ ಸಂಖ್ಯೆ 123456789012", "അക്കൗണ്ട് നമ്പർ 123456789012", "ਖਾਤਾ ਨੰਬਰ 123456789012",
    "ଖାତା ନମ୍ବର 123456789012", "account no. 123456789012", "a/c 123456789012", "पासपोर्ट सं. K1234567", "பாஸ்போர்ட் எண் K1234567", "ಪಾಸ್ಪೋರ್ಟ್ K1234567", "passport K1234567"])
def test_an_account_or_passport_number_never_leaves(text):
    hidden = mask(text)[0]
    assert not re.search(r"\d{4}|K12", hidden.replace("[", " ")) and hidden != text


@pytest.mark.parametrize("text", ["accounts for 2024-2025", "खाता वर्ष 2024-2025", "revenue 12,34,56,789 account"])
def test_years_and_amounts_are_not_taken_for_account_numbers(text):
    assert mask(text)[0] == text


# ------------------------------------------------------------------ whole questions

NEWSPAPER = {
    "en": "In which newspapers must the announcement be published?", "hi": "घोषणा किन अखबारों में प्रकाशित करनी होगी?", "mr": "घोषणा कोणत्या वर्तमानपत्रांत प्रसिद्ध करावी लागते?",
    "gu": "જાહેરાત કયા અખબારોમાં પ્રકાશિત કરવી પડે?", "bn": "ঘোষণা কোন সংবাদপত্রে প্রকাশ করতে হবে?", "ta": "அறிவிப்பு எந்த செய்தித்தாள்களில் வெளியிட வேண்டும்?",
    "te": "ప్రకటనను ఏ వార్తాపత్రికల్లో ప్రచురించాలి?", "kn": "ಪ್ರಕಟಣೆಯನ್ನು ಯಾವ ಪತ್ರಿಕೆಗಳಲ್ಲಿ ಪ್ರಕಟಿಸಬೇಕು?", "ml": "പരസ്യം ഏത് പത്രങ്ങളിൽ പ്രസിദ്ധീകരിക്കണം?",
    "pa": "ਇਸ਼ਤਿਹਾਰ ਕਿਹੜੇ ਅਖ਼ਬਾਰਾਂ ਵਿੱਚ ਛਾਪਣਾ ਪੈਂਦਾ ਹੈ?", "or": "ବିଜ୍ଞାପନ କେଉଁ ଖବରକାଗଜରେ ପ୍ରକାଶ କରିବାକୁ ହେବ?", "hi-Latn": "vigyapan kis akhbar me chhapwana hai",
}
WEATHER = ["आज का मौसम कैसा है", "आज हवामान कसे आहे", "આજે હવામાન કેવું છે", "আজ আবহাওয়া কেমন", "இன்று வானிலை எப்படி இருக்கிறது", "ఈ రోజు వాతావరణం ఎలా ఉంది", "ಇಂದು ಹವಾಮಾನ ಹೇಗಿದೆ",
           "ഇന്ന് കാലാവസ്ഥ എങ്ങനെയുണ്ട്", "ਅੱਜ ਮੌਸਮ ਕਿਵੇਂ ਹੈ", "ଆଜି ପାଗ କେମିତି ଅଛି", "aaj mausam kaisa hai"]


@pytest.mark.xdist_group("law")
@pytest.mark.parametrize("lang", NEWSPAPER)
def test_the_newspaper_rule_is_found_in_every_language(lang):
    got = answer.answer(NEWSPAPER[lang], write=False)
    assert got["status"] == "answered", got["why"]
    assert any("newspaper" in s["text"] or "national daily" in s["text"] for s in got["sources"][:3])


@pytest.mark.xdist_group("law")
@pytest.mark.parametrize("question", WEATHER)
def test_the_weather_is_no_question_about_an_issue(question):
    assert answer.answer(question, write=False)["status"] == "not_covered"


@pytest.mark.xdist_group("law")
@pytest.mark.parametrize("sign,question", rows("changes"))
def test_a_question_about_coming_rules_is_told_from_one_about_a_change_in_the_issue(sign, question):
    got = library().search(question)
    assert (got["leads"] == "coming") == (sign == "+")
