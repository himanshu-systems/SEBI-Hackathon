"""Which of the changes SEBI has decided a question is about.

"What will change in 2027?" is about all of them, "Is market making being removed?" about one, and "When do the new
rules apply?" about none of them alone. Each is answered from the list in ``data/policy/changes.json``, where every
change stands with today's rule, the new one and SEBI's own words, and not from the passages of the press release and
the consultation paper that happen to share most words with the question.
"""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass, field

from ..policy import registry
from . import query as Q
from .rank import idf
from .textnorm import BEGINS, any_spelling, fold

#: words that say that something changes, or that an SME issue is meant, and never what changes
_GENERAL = set("""new newly change changes changed changing old revised revision amended amendment amendments amend rule rules regulation regulations
norm norms framework frameworks regime law laws legal requirement requirements provision provisions condition conditions sme smes ipo ipos fpo initial public offer offers
issue issues issuer issuers sebi securities exchange india board decide decided decides decision decisions deciding approve approved approves december october dec oct
year years recent recently latest upcoming coming future soon now today currently next relax relaxed relaxing tighten tightened introduce introduced introducing
remove removed removing removal abolish abolished scrap scrapped replace replaced reduce reduced reducing reduction decrease increase increased raise raised lower lowered
end ended ending ended expiry go going goes gone stay stays remain remains continue meeting press release summary summarise summarize overview brief important main key major
name know company companies small medium enterprise enterprises s rs total example different difference differ case kind type plan plans planned planning proposed proposal
announcement advertisement resolution licence approval platform consultation discussion paper papers higher greater bigger larger smaller longer shorter fewer less number""".split())
#: the same in other languages, with "to apply", "to come into force", "to announce" and the months of the paper and the decision
_TALK = any_spelling(
    "लागू|तय|मंजूर|मंज़ूर|निर्णय|फैसल|फ़ैसल|ताज़|ताज|हाल|प्रभाव|हट|बढ़|घट|बदल|कब|"
    "ठरव|ठरल|अलीकड|काढ|वाढ|कधी|લાગુ|નક્કી|નિર્ણય|મંજૂર|તાજેતર|અમલ|દૂર|ઘટ|વધ|બદલ|ક્યાર|কার্যকর|চালু|প্রযোজ্য|সিদ্ধান্ত|সাম্প্রতিক|বদল|পাল্ট|কবে|কখন|"
    "அமல|நடைமுறை|முடிவ|சமீப|மாறு|மாற்ற|எப்போ|எப்பொழு|అమలు|వర్తి|నిర్ణయ|ఇటీవల|మారు|మార్ప|ఎప్పు|ఎప్పటి|ಜಾರಿ|ಅನ್ವಯ|ನಿರ್ಧಾರ|ನಿರ್ಣಯ|ಇತ್ತೀಚ|ಬದಲಾ|ಯಾವಾಗ|"
    "പ്രാബല്യ|നിലവി|ബാധക|തീരുമാന|അടുത്തിട|മാറ|എപ്പോ|ਲਾਗੂ|ਫੈਸਲ|ਫ਼ੈਸਲ|ਮਨਜ਼ੂਰ|ਮਨਜੂਰ|ਤੈਅ|ਬਦਲ|ਕਦੋਂ|ଲାଗୁ|କାର୍ଯ୍ୟକାରୀ|ନିଷ୍ପତ୍ତି|ବଦଳ|କେବେ|"
    "दिसंबर|दिसम्बर|डिसेंबर|ડિસેમ્બર|ডিসেম্বর|டிசம்பர்|డిసెంబర్|ಡಿಸೆಂಬರ್|ഡിസംബ|ਦਸੰਬਰ|ଡିସେମ୍ବର|अक्टूबर|अक्तूबर|ऑक्टोबर|ઓક્ટોબર|অক্টোবর|அக்டோபர்|అక్టోబర్|ಅಕ್ಟೋಬರ್|ഒക്ടോബ|ਅਕਤੂਬਰ|ଅକ୍ଟୋବର|"
    "dec|oct|disam|lagu|laagu|tay|tai|decide|faisl|faisal|nirnay|manzoor|manjoor|manjur|approve|badal|badl|hata|badh|ghat|kab")
_WHEN = re.compile(r"\bwhen\b|\bfrom (?:what|which) (?:date|day)\b|\bkab(?:se)?\b|" + BEGINS + "(?:" + any_spelling(
    "कब|कधी|ક્યાર|কবে|কখন|எப்போ|எப்பொழு|ఎప్పు|ఎప్పటి|ಯಾವಾಗ|എപ്പോ|ਕਦੋਂ|କେବେ") + ")", re.I)
_KEPT = {"making"}                      # a small word in every other question, and half of "market making"


@dataclass
class Asked:
    ids: list[str] = field(default_factory=list)        # the changes meant, the closest first
    everything: bool = False                            # what is changing altogether
    when: bool = False                                  # from when the changes apply
    sure: float = 0.0


def asked(q: Q.Query, count, rows: int) -> Asked | None:
    """What a question about changes asks for, or None when no decided change is meant. ``count(word)`` says in how many
    of the ``rows`` passages of the library a word stands: "underwriting" tells more than "shares"."""
    about, pairs, lost = _subject(q)
    when = bool(_WHEN.search(fold(q.text)))
    coming = [c["id"] for c in registry.changes() if not c["notified"]]
    if not coming or lost and not about:
        return None
    if not about:
        return Asked([], not when, when, 0.9)
    weight = {w: idf(count(w), rows) for w in [*about, *lost]}
    total = sum(weight.values()) or 1.0
    covered, close = {}, {}
    for k, (names, says) in registry.asked_as().items():
        if k in coming or not k:                        # what it is about counts more than what it mentions
            covered[k] = sum(weight[w] * (1.0 if Q.present(w, fold(names)) else 0.6 if Q.present(w, fold(says)) else 0.0) for w in about) / total
            close[k] = covered[k] + (0.3 if pairs & _beside(names) else 0.0)
    best = max(close.values())
    if max(covered.values()) < 0.5:
        return None
    chosen = sorted((k for k in close if close[k] >= 0.85 * best), key=lambda k: -close[k])
    if "" in chosen:
        return Asked([], False, True, covered[""])
    return Asked(chosen, False, when, max(covered[k] for k in chosen))


def _subject(q: Q.Query) -> tuple[list[str], set[tuple[str, str]], list[str]]:
    """What the question is about when the words are left out that only say that something changes, the words that stand
    side by side in it ("main board" is not the Board, nor "market making" the market value), and the words nobody knows."""
    # "badal" is both: niyam badal rahe hain, company ko badalna
    phrases = [q.subject] if q.language == "en" else [g for g in q.gloss if g != "converted" or not q.asks_change or _converts(q.text)]
    about, pairs = [], set()
    for phrase in phrases:
        words = [w for w in Q.tokens(phrase) if w not in Q._STOP or w in _KEPT]
        pairs |= _neighbours(words)
        about += [w for w in words if w not in _GENERAL and w not in _KEPT and len(w) > 1 and not w.isdigit()]
    lost = [] if q.language == "en" else [w for w in q.unknown if not _talk().match(w)]
    return list(dict.fromkeys(about)), pairs, lost


def _converts(text: str) -> bool:
    return bool(re.search(r"\bconver|\bparivart|\brupant|\bllp\b|\bfirm|\bpartner|" + any_spelling(
        "परिवर्त|रूपांत|एलएलपी|साझेदार|भागीदार|फर्म|રૂપાંત|પરિવર્ત|ભાગીદાર|রূপান্ত|অংশীদার|கூட்டாண்மை|మార్పిడి|భాగస్వా|ಪರಿವರ್ತ|ಪಾಲುದಾರ|പരിവർത്ത|പങ്കാളി|ਤਬਦੀਲ|ਸਾਂਝੇਦਾਰ|ରୂପାନ୍ତର|ଭାଗୀଦାର"), text, re.I))


@functools.lru_cache(maxsize=1)
def _talk() -> re.Pattern:
    """Words that begin like "to change", "to apply" or "rule", with any ending: नियमांनुसार, "according to the rules"."""
    rules = next(t for t in Q.glossary() if t["en"] == "regulation")
    return re.compile(f"(?:{_TALK}|" + any_spelling("|".join(w for stems in rules.values() if isinstance(stems, list) for w in stems)) + ")", re.I)


def _neighbours(words: list[str]) -> set[tuple[str, str]]:
    return set(zip(Q.singular(words), Q.singular(words[1:])))


def _beside(line: str) -> set[tuple[str, str]]:
    return _neighbours([w for w in Q.tokens(line) if w not in Q._STOP or w in _KEPT])
