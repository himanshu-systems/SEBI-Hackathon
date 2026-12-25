"""Does a sentence say what the words it quotes say?

A wrong sentence over a genuine quotation is the most dangerous answer there is, because it looks proved.
``figures`` already refuses a figure the quotation does not have. That leaves the ways a sentence can carry the
right figures and still say something else:

    period       "3 months"                    over  "for a period of three years"
    limit        "at most 20%"                 over  "at least twenty per cent."
    choice       "whichever is higher"         over  "whichever is less"
    duty         "an announcement is optional" over  "shall make a public announcement"
    permission   "such a company can list"     over  "shall not be eligible"

It speaks up only when both sides are plain. "Needed above ₹50 crore" and "not needed up to ₹50 crore" say the
same thing, and an objection that is often wrong would cost the reader more than it saves.
"""
from __future__ import annotations

import functools
import re
from decimal import Decimal

from ..figures import ONE, Figure, Source, figures
from . import query as Q
from .textnorm import BEGINS, ENDS, INDIAN, any_spelling, ascii_digits

_PLAIN = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2011": "-", "\u00a0": " ", "\n": " "})


def _plain(text: str) -> str:
    """Lower case, plain digits and quotes. Every character stays where it was."""
    low = ascii_digits(text).translate(_PLAIN)
    return "".join(c.lower() if len(c.lower()) == 1 else c for c in low)


def differs(sentence: str, quotation: str, line: str = "") -> str:
    """What the sentence says otherwise than its quotation, in words for the reader, or "". ``line`` is the line of
    the source the quotation was taken from: a quotation that starts after "shall" still states a duty."""
    said, words = _plain(sentence), _plain(quotation)
    if said.strip(" .") in words:
        return ""
    return _period(said, words) or _choice(said, words) or _limit(said, words) or _duty(said, words, _plain(line)) or _permission(said, words)


# ------------------------------------------------------------------ words in twelve languages

_NO = {"hi": "नहीं|नही|ना", "mr": "नाही|नाहीत|नसाव|नसत", "gu": "નથી|નહીં|નહિ", "bn": "নয়|নেই|না", "ta": "இல்லை|ில்லை|அல்ல|மல்ல", "te": "లేదు|కాదు|లేద",
       "kn": "ಇಲ್ಲ|ಿಲ್ಲ|ಅಲ್ಲ|ವಲ್ಲ", "ml": "ഇല്ല|ില്ല|അല്ല|മല്ല", "pa": "ਨਹੀਂ|ਨਾ", "or": "ନାହିଁ|ନୁହେଁ|ନାହି", "hi-Latn": "nahi|nahin"}
_NO = {lang: any_spelling(words) for lang, words in _NO.items()}
# "limit" on its own is left out: न्यूनतम सीमा is a minimum
_JUST_LIMIT = {"सीमा", "मर्यादा", "મર્યાદા", "সীমা", "வரம்பு", "పరిమితి", "ಮಿತಿ", "പരിധി", "ਸੀਮਾ", "ସୀମା"}
_WEEKS = any_spelling("सप्ताह|हफ्त|आठवड|અઠવાડિય|સપ્તાહ|সপ্তাহ|வாரங|வாரம|వారాల|వారం|ವಾರ|ആഴ്ച|ਹਫ਼ਤ|ସପ୍ତାହ|hafte|hafta")


@functools.lru_cache(maxsize=8)
def _terms(english: str) -> str:
    """Every way the glossary knows of writing one idea, as alternatives for a pattern, longest first."""
    term = next(t for t in Q.glossary() if t["en"] == english)
    words = {w for k, v in term.items() if k != "en" for w in v} - _JUST_LIMIT
    return "|".join(any_spelling(re.escape(w.lower()).replace(r"\ ", r"\s+")) for w in sorted(words, key=len, reverse=True))


@functools.lru_cache(maxsize=1)
def _names() -> dict[str, str]:
    """What each unit of time is called."""
    return {"hour": r"hours?\b", "day": rf"days?\b|{_terms('days')}", "week": rf"weeks?\b|{_WEEKS}",
            "month": rf"months?\b|{_terms('months')}", "quarter": r"quarters\b", "year": rf"years?\b|{_terms('years')}"}


@functools.lru_cache(maxsize=1)
def _units() -> re.Pattern:
    """What follows a number and makes it a length of time: "21 clear days", "two (2) years", "२१ दिन"."""
    return re.compile(
        r"[\s-]{0,3}(?:\([^)]{1,30}\)\s*)?(?:or\s+more\s+)?"
        r"(?P<kind>(?:(?:clear|working|calendar|business|trading|consecutive|continuous|full|complete|completed|whole|financial|fiscal|"
        r"immediately|preceding|previous|last|next|more|further|additional|successive|" + any_spelling(
            "कार्य|कार्यकारी|कामकाजी|कामकाजाच्या|कैलेंडर|वर्किंग|वित्तीय|वित्त|आर्थिक|લગાતાર|વર્કિંગ|કાર્યકારી|કામકાજના|નાણાકીય|કાર્ય|কার্য|কর্ম|আর্থিক|வேலை|பணி|நிதி|"
            "పని|ఆర్థిక|ಕೆಲಸದ|ಕಾರ್ಯ|ಆರ್ಥಿಕ|പ്രവൃത്തി|പ്രവർത്തി|സാമ്പത്തിക|ਕੰਮਕਾਜੀ|ਕਾਰਜਕਾਰੀ|ਵਿੱਤੀ|କାର୍ଯ୍ୟ|ଆର୍ଥିକ") + rf")(?:[\s-]+|(?<=[{INDIAN}]))){{0,3}})"            # কার্যদিবস is written as one word
        rf"(?:{'|'.join(f'(?P<{unit}>{name})' for unit, name in _names().items())})")


# ------------------------------------------------------------------ periods

# "one year", and "for a year", but not "twice a year"
_ONE = re.compile(rf"(?<!-){BEGINS}(?:{ONE}|(?<=\bfor )a|(?<=\bof )a|(?<=\bis )a|(?<=\blasts )a|(?<=\bwithin )a|(?<=\bafter )a|(?<=\bthan )a|"
                  r"(?<=\bleast )a|(?<=\bmost )a|(?<=\bonly )a|(?<=\bexceeding )a)(?=[\s-]+)")
_WORKING = re.compile("working|business|trading|" + any_spelling("कार्य|कामकाज|वर्किंग|વર્કિંગ|કાર્ય|કામકાજ|কার্য|কর্ম|வேலை|பணி|పని|ಕೆಲಸದ|ಕಾರ್ಯ|പ്രവൃത്തി|പ്രവർത്തി|ਕੰਮਕਾਜੀ|ਕਾਰਜਕਾਰੀ|କାର୍ଯ୍ୟ"))


def _periods(text: str) -> list[tuple[Decimal, str, bool, str]]:
    """(3, "year", counted in working days?, "three years") for every length of time stated."""
    out = []
    ends = [(f.value, f.start, f.end) for f in figures(text) if not f.unit] + [(Decimal(1), m.start(), m.end()) for m in _ONE.finditer(text)]
    for value, start, end in ends:
        m = _units().match(text, end)
        if m:
            out.append((value, m.lastgroup, bool(_WORKING.search(m["kind"])), text[start:m.end()]))
    return out


def _period(said: str, words: str) -> str:
    have = _periods(words)
    for value, unit, working, shown in _periods(said):
        same = [h for h in have if h[0] == value]
        if any(u == unit and (w or not working) for _, u, w, _ in same):
            continue
        if value == 1 and not same:                 # any other number would have been missed among the figures
            same = [h for h in have if h[1] == unit]
        if same:
            return f"it says {shown}, and its quotation says {same[0][3]}"
        if not re.search(_names()[unit] + (r"|\bannual|\bhalf[\s-]yearly" if unit in ("year", "month") else ""), words):
            return f"it says {shown}, and its quotation has no such period"
    return ""


# ------------------------------------------------------------------ at least, at most

_NOT = r"(?:not|never|no|nor|cannot|can't|without|\w+n't)"
_SMALL = r"(?:less|fewer|lower|smaller|lesser|below|short\s+of)"
_LARGE = r"(?:more|greater|higher|larger|above|exceed(?:s|ed|ing)?|in\s+excess\s+of|beyond|later|longer)"
_GAP = r"(?:(?!\b(?:and|or|but|if|that|which|who|where|when|unless)\b)[^.;,:]){0,45}?"        # words between "not" and "more than"
_LEAD = r"(?:\s+(?:than|or\s+equal|of|to|is|be|a|an|the|about|total|(?:period|term|duration)\s+of))*\s*(?:₹|rs\.?|inr|rupees)?\s*$"


_RUPEES = "₹|(?:" + any_spelling("रु|रुपये|रुपए|રૂ|રૂપિયા|টাকা|ரூ|ரூபாய்|రూ|రూపాయల|ರೂ|ರೂಪಾಯಿ|രൂ|രൂപ|ਰੁ|ਰੁਪਏ|ଟଙ୍କା") + r")\.?"


@functools.lru_cache(maxsize=1)
def _bounds() -> list[tuple[re.Pattern, str, bool]]:
    """Read against the words just before a figure; the first that fits decides. The last value tells "at least 20%",
    which sets a requirement, from "above 20%", which may only describe a case."""
    made = [
        (rf"\b{_NOT}\b{_GAP}\b{_SMALL}{_LEAD}", "least", True), (rf"\b{_NOT}\b{_GAP}\b{_LARGE}{_LEAD}", "most", True),
        (rf"\b(?:at\s+(?:the\s+)?least|minimum|min\.?){_LEAD}", "least", True),
        (rf"\b(?:at\s+(?:the\s+)?most|maximum|max\.?|within|not\s+exceeding|limited\s+to|capped\s+at|(?:limit|cap|ceiling)(?:\s+(?:is|of))?){_LEAD}", "most", True),
        (rf"\b(?:up\s?to|{_SMALL}){_LEAD}", "most", False), (rf"\b{_LARGE}{_LEAD}", "least", False),
        (rf"(?:{_terms('minimum')})[^\s\d]*\s*(?:{_RUPEES})?\s*$", "least", True),
        (rf"(?:{_terms('maximum limit shall not exceed')})[^\s\d]*\s*(?:{_RUPEES})?\s*$", "most", True),
    ]
    return [(re.compile(p), bound, sets) for p, bound, sets in made]


# "the minimum number of allottees … shall be two hundred"
_FAR = re.compile(r"\b(minimum|maximum|least|most|smallest|largest|lowest|highest|fewest)\b[^.;\d]{0,120}\b(?:shall|should|must|will)?\s*(?:be|is|are|of)\s+(?:₹|rs\.?)?\s*$")
_CASE = re.compile(r"\b(?:if|where|when|in\s+case)\b[^.;]{0,220}$")
# 20% से कम नहीं, 20 சதவீதத்திற்கு குறையாமல்: elsewhere the comparison follows the figure, and its denial follows that or is part of the word
_LESS = "(?:" + any_spelling("कम|कमी|ઓછ|কম|குறைவ|கீழ்|తక్కువ|ಕಡಿಮೆ|കുറവ|താഴെ|ਘੱਟ|କମ") + f")[{INDIAN}]{{0,6}}"
_MORE = "(?:" + any_spelling("अधिक|ज्यादा|ज़्यादा|जास्त|વધ|વધારે|বেশি|অধিক|அதிக|மேல்|மேற்பட்ட|ఎక్కువ|మించి|పైగా|ಹೆಚ್ಚ|ಮೀರಿ|കൂടുതൽ|അധികം|മുകളിൽ|ਵੱਧ|ਜ਼ਿਆਦਾ|ଅଧିକ|ବେଶୀ") + f")[{INDIAN}]{{0,6}}"
_DENIED = "(?:" + any_spelling("नहीं|नही|न|ना|नाही|नये|નહીં|નહિ|ન|নয়|না|இல்லை|கூடாது|కాదు|కాకుండా|కాని|కూడదు|కాకూడదు|ఉండకూడదు|ಇಲ್ಲ|ಇಲ್ಲದ|ಇರಬಾರದು|ಆಗಬಾರದು|"
                               "അല്ല|ഇല്ല|പാടില്ല|ആകരുത്|ਨਹੀਂ|ਨਾ|ନୁହେଁ|ନାହିଁ") + ")" + ENDS + "|" + any_spelling("नसाव|नसल")
_NOT_LESS = any_spelling("குறையாம|குறையாத|குறையக்கூடாது|குறைவில்லாம|குறைவில்லாத|తగ్గకుండా|తగ్గకూడదు|తగ్గరాదు|తగ్గని|ಕಡಿಮೆಯಿಲ್ಲ|ಕಡಿಮೆಯಾಗಬಾರದು|ಕಡಿಮೆಯಾಗದ|കുറയരുത്|കുറയാത്ത|കുറയാതെ|കുറയാൻ പാടില്ല|കുറവല്ല|കുറവാകരുത്")
_NOT_MORE = any_spelling("மிகாம|மிகாத|மிகக்கூடாது|மேற்படாம|மேற்படாத|தாண்டாம|தாண்டக்கூடாது|மீறாம|மீறக்கூடாது|మించకుండా|మించకూడదు|మించరాదు|మించని|దాటకూడదు|దాటరాదు|ಮೀರಬಾರದು|ಮೀರದ|ಹೆಚ್ಚಿರಬಾರದು|ಹೆಚ್ಚಿಲ್ಲ|"
                         "ಹೆಚ್ಚಾಗಬಾರದು|ದಾಟಬಾರದು|കൂടരുത്|കൂടാത്ത|കൂടാൻ പാടില്ല|കവിയരുത്|കവിയാത്ത|കവിയാൻ പാടില്ല|കൂടുതലാകരുത്|കൂടുതലല്ല")
_THAN = r"[^\d.,।]{0,16}?"
_WORD = r"(?:[^\s\d.,।]+\s+){0,2}?"
_AFTER = [(re.compile(p), b) for p, b in (
    (r"\s*(?:\w+\s+){0,2}?or\s+(?:less|below|lower|fewer|under)\b", "most"), (r"\s*(?:\w+\s+){0,2}?or\s+(?:more|above|higher|greater|over)\b", "least"),
    (r"\s*(?:\w+\s+){0,2}?at\s+(?:the\s+)?most\b", "most"), (r"\s*(?:\w+\s+){0,2}?at\s+(?:the\s+)?least\b", "least"),
    (rf"{_THAN}(?:{_NOT_LESS})", "least"), (rf"{_THAN}(?:{_NOT_MORE})", "most"),
    (rf"{_THAN}{BEGINS}(?:{_LESS})\s+{_WORD}(?:{_DENIED})", "least"), (rf"{_THAN}{BEGINS}(?:{_MORE})\s+{_WORD}(?:{_DENIED})", "most"),
    (rf"{_THAN}{BEGINS}(?:{_LESS}){ENDS}", "most"), (rf"{_THAN}{BEGINS}(?:{_MORE}){ENDS}", "least"),
    ("[\\s-]*(?:" + any_spelling("तक|पर्यंत|સુધી|পর্যন্ত|வரை|వరకు|ವರೆಗೆ|വരെ|ਤੱਕ|ପର୍ଯ୍ୟନ୍ତ") + ")", "most"))]


def _bound(text: str, f: Figure, others: list[Figure]) -> tuple[str, bool]:
    """Whether the text makes this figure the "least" or the "most" there may be, and whether as a requirement."""
    start = max([0, *(g.end for g in others if g.end <= f.start)])
    before = text[max(start, f.start - 90):f.start]
    for pattern, bound, sets in _bounds():
        if pattern.search(before):
            return bound, sets
    after = text[f.end:f.end + 48]
    for pattern, bound in _AFTER:
        if pattern.match(after):
            return bound, False
    m = None if _units().match(text, f.end) else _FAR.search(text[max(start, f.start - 200):f.start])
    return ("", False) if not m else ("least" if m[1] in ("minimum", "least", "smallest", "lowest", "fewest") else "most", True)


_MEANS = {"least": "at least", "most": "at most"}


def _limit(said: str, words: str) -> str:
    mine, theirs = figures(said), figures(words)
    for f in mine:
        bound, sets = _bound(said, f, mine)
        if not bound:
            continue
        told = set()
        for g in theirs:
            if Source(words, [g]).has(f):
                other, _ = _bound(words, g, theirs)
                # "If there are less than 200 allottees, the money goes back" is why at least 200 are needed
                told.add("" if sets and other != bound and _CASE.search(words[:g.start]) else other)
        if len(told) != 1 or "" in told:
            continue
        other, free = told.pop(), _no_duty(said)
        if other != bound and not free:             # "needed above ₹50 crore" is "not needed at ₹50 crore or less"
            return f"it says {_MEANS[bound]} {f.text}, and its quotation says {_MEANS[other]}"
        if other == bound and free and _DUTY.search(words) and not _WAY_OUT.search(words):
            return f"it says there is no such duty, and its quotation lays one down for {_MEANS[bound]} {f.text}"
    return ""


# ------------------------------------------------------------------ whichever is less

_CHOICES = [(re.compile(english + "|" + any_spelling(others)), pair, side) for english, others, pair, side in (
    (r"which\s?ever\s+is\s+(?:the\s+)?(?:less|lower|lesser|smaller)|\bthe\s+(?:lower|lesser|smaller|less)\s+of\b|\bif\s+(?:that|this|it)\s+is\s+(?:less|lower|smaller)",
     r"जो\s+(?:भी\s+)?कम|जे\s+कमी|જે\s+(?:પણ\s+)?ઓછ|(?:যেটি|যেটা|যা)\s+কম|எது\s+குறை|ఏది\s+తక్కువ|ಯಾವುದು\s+ಕಡಿಮೆ|ഏതാണോ\s+കുറ|ഏതാണ്\s+കുറ|ਜੋ\s+(?:ਵੀ\s+)?ਘੱਟ|ଯାହା\s+କମ|ଯେଉଁଟି\s+କମ", "size", "less"),
    (r"which\s?ever\s+is\s+(?:the\s+)?(?:more|higher|greater|larger)|\bthe\s+(?:higher|greater|larger)\s+of\b|\bif\s+(?:that|this|it)\s+is\s+(?:more|higher|greater|larger)",
     r"जो\s+(?:भी\s+)?(?:अधिक|ज़्यादा)|जे\s+(?:जास्त|अधिक)|જે\s+(?:પણ\s+)?વધ|(?:যেটি|যেটা|যা)\s+(?:বেশি|অধিক)|எது\s+(?:அதிக|கூடுத)|ఏది\s+ఎక్కువ|ಯಾವುದು\s+ಹೆಚ್ಚ|"
     r"(?:ഏതാണോ|ഏതാണ്)\s+(?:കൂടുത|അധിക)|ਜੋ\s+(?:ਵੀ\s+)?(?:ਵੱਧ|ਜ਼ਿਆਦਾ)|(?:ଯାହା|ଯେଉଁଟି)\s+(?:ଅଧିକ|ବେଶୀ)", "size", "more"),
    (r"which\s?ever\s+(?:is|comes|occurs|happens|falls)\s+(?:the\s+)?(?:earlier|earliest|first|sooner)|\bthe\s+earlier\s+of\b",
     r"जो\s+(?:भी\s+)?पहले|जे\s+(?:आधी|अगोदर)|જે\s+(?:પણ\s+)?(?:પહેલ|વહેલ)|(?:যেটি|যেটা|যা)\s+আগে|எது\s+(?:முந்த|முதல)|ఏది\s+ముందు|ఏది\s+ముందై|ಯಾವುದು\s+ಮೊದಲ|(?:ഏതാണോ|ഏതാണ്)\s+ആദ്യ|"
     r"ਜੋ\s+(?:ਵੀ\s+)?ਪਹਿਲ|(?:ଯାହା|ଯେଉଁଟି)\s+(?:ପ୍ରଥମ|ଆଗ)", "time", "earlier"),
    (r"which\s?ever\s+(?:is|comes|occurs|happens|falls)\s+(?:the\s+)?(?:later|latest|last)|\bthe\s+later\s+of\b",
     r"जो\s+(?:भी\s+)?बाद|जे\s+(?:नंतर|उशिरा)|જે\s+(?:પણ\s+)?(?:પછી|મોડ)|(?:যেটি|যেটা|যা)\s+পরে|எது\s+(?:பிந்த|பின்ன|தாமத)|ఏది\s+తర్వాత|ఏది\s+ఆలస్య|ಯಾವುದು\s+(?:ನಂತರ|ತಡ)|"
     r"(?:ഏതാണോ|ഏതാണ്)\s+(?:പിന്നീട|വൈകി)|ਜੋ\s+(?:ਵੀ\s+)?ਬਾਅਦ|(?:ଯାହା|ଯେଉଁଟି)\s+(?:ପର|ବିଳମ୍ବ)", "time", "later"))]


def _choice(said: str, words: str) -> str:
    def picks(text: str) -> dict[str, set[str]]:
        out: dict[str, set[str]] = {}
        for pattern, pair, side in _CHOICES:
            if pattern.search(text):
                out.setdefault(pair, set()).add(side)
        return out
    here, there = picks(said), picks(words)
    for pair in here:
        if pair in there and not here[pair] & there[pair]:
            return f"it says whichever is {min(here[pair])}, and its quotation says whichever is {min(there[pair])}"
    return ""


# ------------------------------------------------------------------ must, may, may not

_NO_DUTY = re.compile(
    r"\b(?:not|never|\w+n't|no\s+longer)\s+(?:\w+\s+){0,3}?(?:requir\w+|need\w*|mandatory|compulsory|necessary|obligatory|obliged|have\s+to|has\s+to|appl(?:y|ies|icable))\b|"
    r"\bneeds?\s+not\b|\bneedn't\b|\bno\s+(?:need|requirement|obligation|duty)\b|\boptional\b|\bexempt(?:ed)?\b|"
    r"\bno\s+(?:[\w'-]+\s+){1,6}?(?:is|are)\s+(?:required|needed|necessary|mandatory|compulsory)\b")
_DUTY = re.compile(r"\b(?:shall|must|(?:is|are)\s+(?:\w+\s+)?required|mandatory|compulsor(?:y|ily)|obliged)\b")
_WAY_OUT = re.compile(r"\b(?:not|no|nor|none|nothing|unless|except\w*|exempt\w*|other\s+than|may|only|provided|option\w*|without|omitted|nil)\b")
_CONDITION = re.compile(r"\b(?:if|where|when|in\s+case|exceed\w*|more\s+than|less\s+than|above|below|under|up\s?to|within|applicable|small\w*|large\w*|unless|except|until|before|after|once|only)\b")
_MAY = re.compile(r"\b(?:can|may|could|allowed|permitted|(?:is|are|be|remains?)\s+eligible|eligible\s+(?:to|for)|free\s+to|able\s+to)\b")
_MAY_NOT = re.compile(r"\b(?:cannot|can't|may\s+not|must\s+not|mustn't|not\s+(?:be\s+)?(?:allowed|permitted|eligible)|ineligible|prohibited|forbidden|barred)\b")
_HEDGE = re.compile(r"\b(?:not|no|nor|none|neither|never|nobody|nothing|cannot|\w+n't|unless|only|until|except\w*|without|after|once|provided|free\s+of|clear\s+of|other\s+than|before)\b")
_FORBIDS = re.compile(r"\b(?:shall|may|must|can|should)\s+(?:not|neither)\b|\bno\s+(?:\w+\s+){1,5}?shall\b|\bprohibited\b|\bineligible\b|\bcannot\b")
_LET = re.compile(r"\b(?:may|permitted|allowed|except\w*|unless|provided|other\s+than|only|nothing\s+contained|exceed\w*|(?:more|less|fewer|later|earlier|lower|higher)\s+than|excess|until|before|after)\b")
_PERMITS = re.compile(r"\b(?:may|permitted|allowed|eligible|entitled)\b")
_LIMITS = re.compile(r"\b(?:not|no|nor|none|neither|never|cannot|only|unless|except\w*|until|prohibit\w*|lock\w*|restrict\w*|subject\s+to|provided|without|exceed\w*|other\s+than|ineligible|debar\w*|shall)\b")


@functools.lru_cache(maxsize=1)
def _no_duty_elsewhere() -> re.Pattern:
    term = next(t for t in Q.glossary() if t["en"] == "compulsory required")
    each = [rf"(?:{'|'.join(map(re.escape, term[lang]))})[^\s]{{0,8}}\s*(?:[^\s]{{1,6}}\s+)?(?:{no})" for lang, no in _NO.items() if term.get(lang)]
    return re.compile("|".join(each))


def _no_duty(text: str) -> bool:
    return bool(_NO_DUTY.search(text) or _no_duty_elsewhere().search(text))


# "can" where the verb carries it: कर सकते हैं, કરી શકાય, செய்யலாம். எல்லாம், "all", ends the same way.
_CAN = re.compile(any_spelling("सकता|सकते|सकती|शकत|शकतो|शकते|શકે|શકો|શકાય|શકીએ|શકું|পারে|পারেন|পারবে|পারি|ਸਕਦਾ|ਸਕਦੇ|ਸਕਦੀ|ପାରିବ|ପାରନ୍ତି|ପାରେ|ಬಹುದು|వచ్చు|முடியும்|"
                               "ക്കാം|യ്യാം|കഴിയും|പറ്റും|സാധിക്കും") + "|(?<!\u0b8e\u0bb2\u0bcd)" + any_spelling("லாம்") + ENDS + r"|\bsakt[aei]\b")
_CAN_HEDGE = re.compile(any_spelling(
    "नहीं|नाही|केवल|सिर्फ|तभी|जब तक|बिना|बशर्ते|फक्त|शिवाय|जोपर्यंत|बाद|नंतर|के अलावा|નહી|નથી|નહિ|ફક્ત|માત્ર|સિવાય|વગર|પછી|"
    "শুধু|কেবল|ছাড়া|পর্যন্ত|পরে|বাদে|ব্যতীত|யாத|இல்லை|கூடாது|மட்டும|தவிர|வரை|பிறகு|பின்|இன்றி|కాదు|లేదు|కూడదు|మాత్ర|తప్ప|వరకు|తర్వాత|లేకుండా|"
    "ಇಲ್ಲ|ಬಾರದು|ಮಾತ್ರ|ಹೊರತು|ವರೆಗೆ|ನಂತರ|ಇಲ್ಲದೆ|ഇല്ല|രുത്|മാത്ര|ഒഴികെ|വരെ|ശേഷം|കൂടാതെ|ഇല്ലാതെ|ਨਹੀਂ|ਸਿਰਫ|ਕੇਵਲ|ਬਿਨਾਂ|ਜਦੋਂ ਤੱਕ|ਬਾਅਦ|ਇਲਾਵਾ|ନାହିଁ|କେବଳ|ବିନା|ପର୍ଯ୍ୟନ୍ତ|ପରେ|ବ୍ୟତୀତ")
    + f"|{BEGINS}(?:{any_spelling('न|না')}){ENDS}" + r"|\bnahin?\b|\bsirf\b|\btabhi\b|\bbina\b")


def _duty(said: str, words: str, line: str) -> str:
    if not _no_duty(said) or not (_DUTY.search(words) or _DUTY.search(line)) or _WAY_OUT.search(words):
        return ""
    if _CONDITION.search(words) and (figures(said) or _CONDITION.search(said) or not said.isascii()):
        return ""                           # "not needed for a smaller issue" may follow from "if the issue size exceeds"
    return "it says something is not required, and its quotation requires it"


def _permission(said: str, words: str) -> str:
    may = _MAY.search(said) and not _HEDGE.search(said) or _CAN.search(said) and not _CAN_HEDGE.search(said)
    if may and _FORBIDS.search(words) and not _LET.search(words):
        return "it says something is allowed, and its quotation forbids it"
    if _MAY_NOT.search(said) and not _CONDITION.search(said) and _PERMITS.search(words) and not _LIMITS.search(words):
        return "it says something is not allowed, and its quotation allows it"
    return ""
