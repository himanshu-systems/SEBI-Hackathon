"""The provisions a text names, and the law each one belongs to.

"Regulation 230(1)(c), (d) and (h)", "item 12(A) of Part A of Schedule VI", "विनियम 230" and "Section 62(1)(c) of
the Companies Act" are all read here. The last matters as much as the first: Section 62 of the Companies Act is
not Regulation 62, so a provision of a law whose text is not in the library is returned with the name of that law
instead of being looked up under the same number in another one.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from string import ascii_lowercase

from ..figures import INDIAN_UNIT
from .textnorm import BEGINS, ENDS, INDIAN, any_spelling, fold


@dataclass(frozen=True)
class Named:
    ref: str                # "Reg 230(1)(d)", "Schedule VI, Part A, item 12(A)", "Section 62(1)(c)"
    source: str = ""        # the text here that it is in, when the words say so
    law: str = ""           # "the Companies Act", when it is in a law whose text is not here


# ------------------------------------------------------------------ how laws are named

_HERE = (
    ("icdr-2018", re.compile(any_spelling(r"\bicdr\b|issue of capital and disclosure|आईसीडीआर|આઈસીડીઆર|আইসিডিআর|ஐசிடிஆர்|ఐసిడిఆర్|ಐಸಿಡಿಆರ್|ഐസിഡിആർ|ਆਈਸੀਡੀਆਰ|ଆଇସିଡିଆର"))),
    ("lodr-2015", re.compile(any_spelling(r"\blodr\b|listing obligations|\blisting regulations|एलओडीआर|એલઓડીઆર|এলওডিআর|எல்ஓடிஆர்|ఎల్ఓడిఆర్|ಎಲ್ಒಡಿಆರ್|എൽഒഡിആർ|ਐਲਓਡੀਆਰ|ଏଲଓଡିଆର"))),
    ("scrr-1957", re.compile(r"\bscrr\b|securities contracts? ?\(? ?regulations? ?\)? ?rules")),
)
_TITLE = re.compile(r"(?:\b(?:sebi|securities and exchange board of india)\b[\s,]*)?\(?\s*\b(?:icdr|issue of capital and disclosure requirements|lodr|"
                    r"listing obligations and disclosure requirements|scrr|securities contracts \(regulation\) rules)\b\s*\)?"
                    r"(?:\s*(?:regulations?|rules)\b)?(?:\s*,?\s*\b(?:2018|2015|1957)\b)?", re.I)
_ASKING = set("what does about under with from which where when mean means meaning that this tell explain full form stand stands says".split())
# the name shown, what it is made of (an Act has sections, regulations have regulations), and how it is written
_AWAY = (
    ("the rules under the Companies Act", "rule", r"companies ?\([^()]{3,90}\)[^.?;]{0,40}\brules|\bpas rules|\bcompanies rules"),
    ("the Companies Act", "sec", r"compan(?:y|ies)'? act|\bca,? ?2013|compan(?:y|ies) law|कंपनी अधिनियम|कंपनी एक्ट|कंपनी कानून|कंपनी कायद|"
                                 r"કંપની અધિનિયમ|કંપની કાયદ|કંપની એક્ટ|কোম্পানি আইন|কোম্পানি অ্যাক্ট|கம்பெனி சட்ட|கம்பெனிகள் சட்ட|நிறுவனங்கள் சட்ட|కంపెనీల చట్ట|కంపెనీ చట్ట|"
                                 r"ಕಂಪನಿ ಕಾಯ್ದೆ|ಕಂಪನಿಗಳ ಕಾಯ್ದೆ|കമ്പനി നിയമ|കമ്പനീസ് ആക്ട്|ਕੰਪਨੀ ਐਕਟ|ਕੰਪਨੀਜ਼ ਐਕਟ|କମ୍ପାନୀ ଆଇନ|କମ୍ପାନୀ ଅଧିନିୟମ"),
    ("the Securities Contracts (Regulation) Act", "sec", r"\bscra\b|securities contracts? ?\(? ?regulations? ?\)? ?act"),
    ("the SEBI Act", "sec", r"\bsebi act|securities and exchange board of india act|सेबी अधिनियम|सेबी एक्ट|सेबी कायद|સેબી અધિનિયમ|સેબી એક્ટ|"
                            r"সেবি আইন|செபி சட்ட|సెబీ చట్ట|ಸೆಬಿ ಕಾಯ್ದೆ|സെബി നിയമ|ਸੇਬੀ ਐਕਟ|ସେବି ଆଇନ"),
    ("the Income-tax Act", "sec", r"income.?tax|\bit act\b|आयकर|इनकम टैक्स|प्राप्तिकर|આવકવેરા|ઇન્કમ ટેક્સ|আয়কর|வருமான வரி|ఆదాయపు పన్ను|ಆದಾಯ ತೆರಿಗೆ|"
                                  r"ആദായ നികുതി|ആദായനികുതി|ਆਮਦਨ ਕਰ|ਇਨਕਮ ਟੈਕਸ|ଆୟକର"),
    ("the Depositories Act", "sec", r"depositor(?:y|ies) act"),
    ("the Insolvency and Bankruptcy Code", "sec", r"\bibc\b|insolvency"),
    ("the foreign exchange law", "sec reg rule", r"\bfema\b|foreign exchange management|फेमा|ફેમા|ফেমা|ஃபெமா|ఫెమా|ಫೆಮಾ|ഫെമ|ਫੇਮਾ|ଫେମା"),
    ("the goods and services tax law", "sec rule", r"\b[cis]?gst\b|goods and services tax|जीएसटी|જીએસટી|জিএসটি|ஜிஎஸ்டி|జీఎస్టీ|ಜಿಎಸ್ಟಿ|ജിഎസ്ടി|ਜੀਐਸਟੀ|ଜିଏସଟି"),
    ("the Constitution", "art", r"\bconstitution\b|संविधान|राज्यघटन|બંધારણ|সংবিধান|அரசியலமைப்பு|రాజ్యాంగ|ಸಂವಿಧಾನ|ഭരണഘടന|ਸੰਵਿਧਾਨ|ସମ୍ବିଧାନ"),
    ("the articles of association", "art", r"articles of association"),
    ("the insider trading regulations", "reg", r"insider.?trading|\bpit\b"),
    ("the takeover regulations", "reg", r"\bsast\b|take.?over|substantial acquisition"),
    ("the merchant bankers regulations", "reg", r"merchant bankers? ?\)? ?regulations"),
    ("the regulations on alternative investment funds", "reg", r"\baif\b|alternative investment fund"),
    ("the buy-back regulations", "reg", r"buy.?back"),
    ("the delisting regulations", "reg", r"\bdelisting"),
)
_AWAY = tuple((name, kinds.split(), re.compile(any_spelling(how))) for name, kinds, how in _AWAY)
COMPANIES_ACT = next(how.pattern for name, _, how in _AWAY if name == "the Companies Act")
_PLAIN = set("sebi the these those said this that same regulations regulation rules rule act code new old current principal its india "
             "indian 2018 2015 1957 2013 amended existing present of".split())
_ANOTHER = re.compile(r"([^.?;:]{0,90}?)\b(regulations|rules|act|code)\b")
_MADE_OF = {"reg": ("regulations", "code"), "rule": ("rules", "act", "code")}


_BELONGS = re.compile(r"[\s,]*(?:of|under|in|from|to|as per)\s+(?:the )?")
_CONTRACTS = re.compile(r"(?:scra\b|securities contracts?)")


def _whose(kind: str, before: str, after: str, whole: str) -> tuple[str, str]:
    """(source here, law elsewhere) of a provision: what is said right behind it ("of the Companies Act"), else
    what was last named in front of it, else the one text of ours the question names at all."""
    if kind == "art":
        return "", next((name for name, kinds, how in _AWAY if "art" in kinds and how.search(whole)), "the articles of association")
    if m := _BELONGS.match(after):
        rest = after[m.end():m.end() + 110]
        if kind == "rule" and _CONTRACTS.match(rest):       # its rules are here, the Act is not
            return "scrr-1957", ""
        at = [(x.start(), s, "") for s, how in _HERE if (x := how.search(rest))]
        at += [(x.start(), "", name) for name, kinds, how in _AWAY if (kind in kinds or kind == "sched") and (x := how.search(rest))]
        if at and min(at)[0] < 70:
            return min(at)[1:]
        if not m[0].strip(" ,").startswith("in") and (x := _ANOTHER.match(rest)) and x[2] in _MADE_OF.get(kind, (x[2],)) \
                and set(re.findall(r"\w+", x[1])) - _PLAIN:
            return "", "another law"
    at = [(x.end(), s, "") for s, how in _HERE for x in how.finditer(before)]
    at += [(x.end(), "", name) for name, kinds, how in _AWAY if kind in kinds or kind == "sched" for x in how.finditer(before)
           if kind == "sec" or len(before) - x.end() < 16]
    if kind == "sec":
        named = [x for x in at if x[2]] or [(0, "", name) for name, kinds, how in _AWAY if "sec" in kinds and how.search(whole)]
        return "", max(named)[2] if named else "an Act"
    if at:
        return max(at)[1:]
    here = [s for s, how in _HERE if how.search(whole)]
    return (here[0] if len(here) == 1 else ""), ""


# ------------------------------------------------------------------ how provisions are named

_BRACKET = r"\(\s*(?:\d{1,2}[a-z]{0,2}|[ivxl]{1,6}[a-z]?|[a-z]{1,2}|" + "|".join(3 * c for c in ascii_lowercase) + r")\s*\)"
_NUMBER = r"\d{1,3}[a-z]{0,2}(?![\w%]|[.,]\d)"
_ONE = re.compile(rf"({_NUMBER})((?:\s*{_BRACKET})*)")
_FURTHER = re.compile(rf"(?:{_BRACKET}\s*)+")
_KEY = re.compile(r"(?<![\w'-])(?:(?P<reg>regulations?|regs?)|(?P<rule>rules?)|(?P<art>articles?)|"
                  r"(?P<sec>sections?|secs?|u/s|ss?(?=\. ?\d|\d|\s\d+ ?\()))"
                  r"\.?\s*(?:nos?\.?\s*)?(?=\d)")
# how the law itself writes it: "clause (d) of sub-regulation (1) of regulation 230"
_WITHIN = re.compile(rf"((?:(?:sub-?\s?)?(?:clauses?|regulations?|rules?|sections?|paragraphs?)\s*{_BRACKET}(?:\s*(?:,|and|or|&)\s*{_BRACKET})*"
                     r"\s*(?:of|to|in)\s+(?:the\s+)?){1,4})$")
_TIME = ("दिन|दिवस|दिवशी|हफ्त|सप्ताह|आठवड|महीन|महिन|माह|मास|साल|वर्ष|वर्षे|દિવસ|અઠવાડિય|મહિન|માસ|વર્ષ|দিন|সপ্তাহ|মাস|বছর|বৎসর|நாள்|நாட்க|வார|மாத|ஆண்டு|வருட|రోజు|వార|నెల|సంవత్సర|ఏళ్ల|"
         "ದಿನ|ವಾರ|ತಿಂಗಳ|ವರ್ಷ|ദിവസ|ആഴ്ച|മാസ|വർഷ|ਦਿਨ|ਹਫ਼ਤ|ਮਹੀਨ|ਸਾਲ|ଦିନ|ସପ୍ତାହ|ମାସ|ବର୍ଷ")
#: what follows a number that is an amount or a length of time, not the number of a provision: "नियम 3 साल का", "rule 20%"
QUANTITY = (r"\s*(?:-\s*)?(?:%|per ?cent|days?\b|weeks?\b|months?\b|years?\b|crores?\b|cr\b|lakhs?\b|lacs?\b|mn\b|million|billion|"
            rf"rupees|rs\b|shares?\b|times\b|allottees|directors|lots?\b|{INDIAN_UNIT}|{any_spelling(_TIME)})")
_NOT_A_NUMBER = re.compile(QUANTITY)
_AND = r"और|तथा|एवं|या|व|आणि|किंवा|અને|અથવા|এবং|বা|ও|மற்றும்|அல்லது|మరియు|లేదా|ಮತ್ತು|ಅಥವಾ|കൂടാതെ|അല്ലെങ്കിൽ|ਅਤੇ|ਜਾਂ|ଏବଂ|କିମ୍ବା"
_JOIN = re.compile(rf"\s*(?:,\s*(?:and\b|or\b|&)?|(?:and|or|to|aur|ya|r/w|read with)\b|&|/|-|(?:{fold(_AND)}){ENDS})\s*")
_GOES_ON = re.compile(r"\s*(?:$|[?.,;:)&/-]|(?:and|or|to|of|in|under|for|on|say|says|mean|means|require|requires|apply|applies|cover|covers|deal|"
                      r"deals|state|states|is|are|do|does|read|aur|ya|ke|ki|ka|kya|mein|me)\b|[\u0900-\u0dff])")
_BARE = re.compile(rf"(?<![\w.(/-])({_NUMBER.split('(?!')[0]})((?:\s?{_BRACKET})+)")
_NO_REG = re.compile(r"\b(?:ind as|ias|ifrs|note|page|table|annexure|annex|figure|articles?|art\.?|rs\.?|serial|s\.? ?no\.?|question|q\.?)\s*(?:no\.?\s*)?$")
_AN_ITEM = re.compile(r"\b(?:items?|paragraphs?|paras?|points?)\s*$")

_LABEL = r"(?:\d{1,2}[a-z]?\b|[a-z]\b|\(\s*\w{1,5}\s*\))(?:\s*\(\s*\w{1,5}\s*\))*"
_ITEM = rf"\b(?:sub-?)?(?:items?|paragraphs?|paras?|clauses?|points?)\b\s*({_LABEL})"
_WHICH = r"([ivxl]{1,6}(?:-[a-z])?|\d{1,2})"
_SCHED = re.compile(rf"\bschedule[\s-]+{_WHICH}\b(?:[\s,(]*(part|form)[\s-]+([a-h]{{1,2}}\d?)\b)?(?:[\s,)]*{_ITEM}(?:[\s,]*{_ITEM})?)?")
# the other way round: "item (12)(A) of Part A of Schedule VI", "sub-paragraph (20) of paragraph A of Part A of Schedule III"
_OF = r"\s*(?:,|of|in|to|under)\s*(?:the\s+)?"
_SCHED_OF = re.compile(rf"(?:(?:{_ITEM}\s*(,|of|in|to|under)\s*(?:the\s+)?)?{_ITEM}{_OF})?(?:\b(part|form)[\s-]+([a-h]{{1,2}}\d?){_OF})?\bschedule[\s-]+{_WHICH}\b")
_SHORT_SCHEDULE = re.compile(r"\b(?:sch|sched)\b\.?\s*(?=(?:[ivxl]{1,6}|\d{1,2})\b)")
_FORM = re.compile(r"\bform\s+(aa|[a-h])\b(?!\s+of\b)")
_FORM_A = re.compile(r"\bF(?:orm|ORM)\s+A\b|\b(?i:form a)\s*(?:$|[?.,;:)]|(?i:certificate|is|and form)\b)")

# The words for them in other languages, where a number, a numeral or a letter follows
_WORDS = (
    ("regulation", r"\d", "विनियमन|विनियम|रेगुलेशन|रेग्युलेशन|વિનિયમ|રેગ્યુલેશન|প্রবিধান|রেগুলেশন|ஒழுங்குமுறை|ரெகுலேஷன்|రెగ్యులేషన్|ವಿನಿಯಮ|ರೆಗ್ಯುಲೇಷನ್|"
                          "റെഗുലേഷൻ|ਵਿਨਿਯਮ|ਰੈਗੂਲੇਸ਼ਨ|ବିନିୟମ|ରେଗୁଲେସନ|viniyam"),
    ("rule", r"\d", "नियम|रूल|નિયમ|নিয়ম|விதி|నిబంధన|నియమం|ನಿಯಮ|ചട്ടം|ਨਿਯਮ|ନିୟମ|niyam"),
    ("article", r"\d", "अनुच्छेद|અનુચ્છેદ|আর্টিকেল|অনুচ্ছেদ"),
    ("section", r"\d", "धारा|कलम|सेक्शन|કલમ|સેક્શન|ধারা|সেকশন|பிரிவு|సెక్షన్|ಸೆಕ್ಷನ್|ಕಲಂ|വകുപ്പ്|സെക്ഷൻ|ਧਾਰਾ|ଧାରା|dhara|dhaara|kalam"),
    ("schedule", r"[ivxl]{1,6}\b|\d", "अनुसूची|शेड्यूल|અનુસૂચિ|શેડ્યૂલ|তফসিল|অনুসূচী|அட்டவணை|షెడ్యూల్|ಅನುಸೂಚಿ|ಶೆಡ್ಯೂಲ್|ഷെഡ്യൂൾ|ਅਨੁਸੂਚੀ|ଅନୁସୂଚୀ|anusuchi"),
    ("part", r"[a-h]\b", "भाग|ભાગ|অংশ|பகுதி|భాగం|ಭಾಗ|ഭാഗം|ਭਾਗ|ଭାଗ|bhag"),
    ("item", r"\d|\(", "मद|आइटम|આઇટમ|দফা|আইটেম|பத்தி|అంశం|ಐಟಂ|ഇനം|ਆਈਟਮ"),
    ("form", r"[a-h]\b", "फॉर्म|फ़ॉर्म|प्ररूप|ફોર્મ|ফর্ম|படிவம்|ఫారం|ಫಾರ್ಮ್|ನಮೂನೆ|ഫോം|ਫਾਰਮ|ଫର୍ମ"),
)
#: the same words, for a pattern on text as it was written
PROVISIONS = any_spelling("|".join(words for _, _, words in _WORDS))
_WORDS = tuple((en, re.compile(rf"{BEGINS}(?:{'|'.join(fold(w) for w in words.split('|'))})[{INDIAN}]{{0,3}}\s*[,:-]?\s*(?={then})"))
               for en, then, words in _WORDS)
_ROMAN = ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX",
          "XXI", "XXII", "XXIII", "XXIV", "XXV")
_KINDS = {"reg": "Reg", "rule": "Rule", "sec": "Section", "art": "Article"}


def _listed(t: str, at: int) -> tuple[list[tuple[str, str]], int]:
    """The labels from ``at`` on: "260, 261 and 262" is three, and so is "230(1)(c), (d) and (h)"."""
    out: list[tuple[str, str]] = []
    end = at
    while True:
        if m := _ONE.match(t, at):
            tail = re.sub(r"\s", "", m[2])
            if not tail and (_NOT_A_NUMBER.match(t, m.end()) or out and not _GOES_ON.match(t, m.end())):
                break
        elif out and (m := _FURTHER.match(t, at)):
            tail = re.sub(r"\s", "", m[0])
            number, held = out[-1]
            above = re.findall(r"\([^()]*\)", held)[:-len(re.findall(r"\(", tail))]
            out.append((number, "".join(above) + tail))
            end = m.end()
            if not (j := _JOIN.match(t, end)):
                break
            at = j.end()
            continue
        else:
            break
        out.append((m[1], tail))
        end = m.end()
        if not (j := _JOIN.match(t, end)):
            break
        between, at = j[0].strip(), j.end()
        # "regulations 236 to 239" are four
        if between in ("to", "-") and not tail and m[1].isdigit() and (n := _ONE.match(t, at)) and n[1].isdigit() and not n[2] \
                and 0 < int(n[1]) - int(m[1]) <= 10 and _GOES_ON.match(t, n.end()):
            out += [(str(i), "") for i in range(int(m[1]) + 1, int(n[1]))]
    return out, end


def _scan(text: str) -> tuple[str, list[tuple[int, int, str, str]]]:
    """The text as it is compared, and every provision in it: where it stands, what kind it is, and its reference."""
    t = _SHORT_SCHEDULE.sub("schedule ", fold(text))
    for english, how in _WORDS:
        t = how.sub(english + " ", t)
    found: list[tuple[int, int, str, str]] = []
    for m in _KEY.finditer(t):
        kind = m.lastgroup
        labels, end = _listed(t, m.end())
        start = m.start()
        if len(labels) == 1 and (w := _WITHIN.search(t[max(0, start - 160):start])):
            innermost, *outer = [re.findall(_BRACKET, x) for x in re.split(r"\b(?:of|to|in)\b", w[1])[:-1]]
            (n, tail), start = labels[0], start - len(w[1])
            above = tail + "".join(x[0] for x in reversed(outer))
            labels = [(n, re.sub(r"\s", "", above + x)) for x in innermost]
        found += [(start, end, kind, f"{_KINDS[kind]} {n.upper()}{tail}") for n, tail in labels if n.strip("0")]
    of = {m.end(): m for m in _SCHED_OF.finditer(t) if m[3] or m[4]}
    for m in _SCHED.finditer(t):
        number, kind, letter, item, within = m.groups()
        start = m.start()
        if before := of.get(m.end(1)):
            if not item:                                # "paragraph (20) of paragraph A", but "paragraph A, item 20"
                item, within = (before[1], before[3]) if before[2] == "," else (before[3], before[1])
            kind, letter = kind or before[4], letter or before[5]
            start = before.start()
        if number.isdigit():
            if not 0 < int(number) < len(_ROMAN):
                continue
            number = _ROMAN[int(number)]
        ref = f"Schedule {number.upper()}" + (f", {kind.title()} {letter.upper()}" if kind else "")
        if item:                                        # "para A, item 20" is A(20)
            first, *rest = re.findall(r"\w+", f"{item} {within or ''}")
            ref += f", item {first}" + "".join(f"({x})" for x in rest)
        found.append((start, m.end(), "sched", ref))
    for m in _BARE.finditer(t):
        front = t[max(0, m.start() - 24):m.start()]
        if any(a <= m.start() < b for a, b, _, _ in found) or not m[1].strip("0") or _NO_REG.search(front):
            continue
        label = m[1].upper() + re.sub(r"\s", "", m[2])
        if _AN_ITEM.search(front):                      # only the schedules have items, and nearly always Schedule VI is meant
            found.append((m.start(), m.end(), "sched", f"Schedule VI, Part A, item {label}"))
        else:
            found.append((m.start(), m.end(), "reg", f"Reg {label}"))
    if not found and (m := _FORM.search(t)) and (m[1] != "a" or _FORM_A.search(text)):
        found.append((m.start(), m.end(), "sched", f"Schedule V, Form {m[1].upper()}"))

    return t, sorted(found, key=lambda x: x[0])


def named(text: str) -> list[Named]:
    """Every provision ``text`` names, in the order it names them."""
    t, found = _scan(text)
    starts = sorted({a for a, _, _, _ in found}) + [len(t)]
    out: list[Named] = []
    for a, b, kind, ref in found:
        lo = max((e for s, e, _, _ in found if s < a), default=0)
        source, law = _whose(kind, t[lo:a], t[b:next(s for s in starts if s > a)], t)
        if (one := Named(ref, source, law)) not in out:
            out.append(one)
    return out


def without(text: str) -> str:
    """What is left of a question when the provisions and the laws it names are taken out: what it is about."""
    t, found = _scan(text)
    ends = [b for _, b, kind, _ in found if _whose(kind, "", t[b:], t)[1] == "another law"]     # "of SEBI (Research Analysts) Regulations"
    cut = [(b, b + (m := _BELONGS.match(t[b:])).end() + _ANOTHER.match(t[b + m.end():]).end()) for b in ends]
    cut += [(a, b) for a, b, _, _ in found] + [m.span() for how in (*(h for _, h in _HERE), *(h for _, _, h in _AWAY)) for m in how.finditer(t)]
    return " ".join("".join(" " if any(a <= i < b for a, b in cut) else c for i, c in enumerate(t)).split())


def titled(text: str) -> tuple[str, str]:
    """The law held here that a question names, "" when none, and the question without that name: "what do the ICDR
    Regulations 2018 say about market making" is about market making, not about regulations or 2018."""
    m = _TITLE.search(text)
    source = next((s for s, how in _HERE if m and how.search(m[0].lower())), "")
    rest = " ".join(_TITLE.sub(" ", text).split()) if source else text
    return source, rest if set(re.findall(r"\w{4,}", rest.lower())) - _ASKING else text


def references(text: str) -> list[tuple[str, str]]:
    """(source or "", reference) for the provisions of the texts in the library."""
    return [(n.source, n.ref) for n in named(text) if not n.law]
