"""Turn a question, in any of twelve languages, into something that can be searched.

The regulations are in English. The people asking are often not writing English, and even
in English they use different words: "owner" for promoter, "staff" for employees, "SEBI" for
what the regulations call "the Board". A question therefore gets translated term by term with
a glossary (data/glossary.json), which costs nothing, needs no network, and can be read and
corrected by anyone. Terms borrowed from English — प्रॉफिट, લિસ્ટિંગ, மார்க்கெட் — are recognised
by sound, so they need no glossary entry.
"""
from __future__ import annotations

import functools
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .textnorm import fold, language, script_of

_DATA = Path(__file__).resolve().parents[2] / "data"
_WORD = re.compile(r"[^\W_]+(?:[\u0900-\u0DFF]+[^\W_]*)*", re.U)

# ------------------------------------------------------------------ English

# What people write -> what the regulations say. Keys are matched as whole words.
SYNONYMS = {
    "drhp": "draft offer document", "rhp": "red herring prospectus", "roc": "registrar of companies",
    "sebi": "board", "ofs": "offer for sale selling shareholders", "gcp": "general corporate purposes",
    "mpc": "minimum promoters contribution", "kmp": "key managerial personnel",
    "qib": "qualified institutional buyers", "qibs": "qualified institutional buyers",
    "nii": "non-institutional investors", "hni": "non-institutional investors",
    "rii": "individual investors", "retail": "individual investors", "aif": "alternative investment fund",
    "esop": "employee stock option", "rpt": "related party transactions", "pat": "profit after tax",
    "ebitda": "operating profits earnings before interest depreciation and tax",
    "epf": "employees provident fund", "pf": "employees provident fund",
    "esi": "employees state insurance corporation", "esic": "employees state insurance corporation",
    "owner": "promoter", "owners": "promoters", "founder": "promoter", "founders": "promoters",
    "staff": "employees", "workers": "employees", "merchant banker": "lead manager",
    "lead manager": "merchant banker", "bse sme": "sme exchange", "nse emerge": "sme exchange",
    "emerge": "sme exchange", "stock market": "stock exchange", "share market": "stock exchange",
    "demat": "dematerialised", "dematerialized": "dematerialised", "auditor": "statutory auditor",
    "repay": "repayment", "pay back": "repayment", "pay off": "repayment", "debt": "loan",
    "fewest": "minimum", "least": "minimum", "smallest": "minimum", "lowest": "minimum",
    "most": "maximum", "highest": "maximum", "largest": "maximum", "biggest": "maximum",
    "limit": "shall not exceed", "cap": "shall not exceed", "newspapers": "newspaper",
    "ad": "advertisement", "ads": "advertisement", "advert": "advertisement",
    "gift": "incentive", "gifts": "incentive", "freebies": "incentive",
    "fraud": "fraudulent borrower wilful defaulter", "defaulter": "wilful defaulter",
    "banned": "debarred", "turnover": "revenue from operations", "sales": "revenue from operations",
    "lawsuit": "litigation", "lawsuits": "litigation", "court case": "litigation", "court cases": "litigation",
    "valuation": "basis for issue price", "upi": "asba", "locked": "lock-in", "lockin": "lock-in",
    "profit": "operating profits", "profitability": "operating profits", "earn": "operating profits",
    "cin": "corporate identity number", "din": "director identification number", "eps": "earnings per share",
    "nav": "net asset value", "roce": "return on capital employed", "ronw": "return on net worth",
    "mainboard": "main board", "buyback": "buy-back", "ipo": "initial public offer",
    "underwriter": "underwriting", "allottee": "allottees", "website": "websites",
}

_STOP = set("""a an and any are as at be been being before after by can could do does did for from get give go had has
have how i if in into is it its just kind like long many may me might much must my need needed needs no not of on or
our out over per please put shall should so some such tell than that the their them then there these they this those
to too under until up us use used want was we were what when where which while who whom whose why will with within
would you your say says said about allowed allow ok okay etc also only each every all between during per does's
problem happens happen make making made still able explain show find list
""".split())

# ------------------------------------------------------------------ other languages

# Question words and grammar. Not evidence of anything, so never counted as "unknown".
_STOP_INDIC = {fold(w) for w in """
क्या कितना कितने कितनी कब कैसे कैसा कहाँ कहां कौन कौनसा कौनसी किस किसे किन क्यों है हैं था थी थे हो होना होनी होने होता होती होते
होगा होगी चाहिए का के की को से में पर और या तक लिए ने भी ही तो यह वह ये वे इस उस एक सकता सकती सकते जाता जाती जाते किया करना
करनी करने कर करें किये जा रहा रहे रहता रहते रहती पड़ता पड़ती पड़ते पड़ेगा लगता मेरा मेरी मेरे हम हमें हमारा हमारी हमारे आप अपने अपना
बनाना बनाने रखा रखना रखे रखी जाना गिने गिना बिना साथ बाद पहले नहीं मुझे लगेगा मिल मिलेगा दिया देना देनी
संख्या संख्येने સંખ્યા সংখ্যা எண்ணிக்கை సంఖ్య ಸಂಖ್ಯೆ എണ്ണം ਗਿਣਤੀ ସଂଖ୍ୟା
आहे आहेत होते किती कधी कसे कसा कुठे कोण कोणते काय का च्या चे ची चा ला ने मध्ये साठी आणि किंवा असणे असावा असावी असावे असतात असते
येते येतो करता करावे लागते लागतो पाहिजे तर हे ही हा ते ती तो मी आम्ही आमच्या आपल्या ठेवावा ठेवावे
છે છો હતું કેટલા કેટલી કેટલો કેટલું ક્યારે કેવી કેમ ક્યાં કયા કયું કઈ કોણ શું શા ના ની નું નો ને થી માં માટે અને કે પણ તો આ તે એક હોય
હોવું હોવો હોવી જોઈએ શકે શકાય શકીએ કરી કરવું કરવી કરવો રહે રહેવો પડે આપવી આપવું લાવી મારી મારું અમારી અમારા આવશે થાય થશે
কি কী কত কতটা কতজন কবে কখন কীভাবে কোথায় কে কোন হতে হবে হয় থাকে থাকতে জন্য এর এবং বা থেকে তে র কে যায় যাবে করতে করা
করে পারে পারি আমার আমাদের এই সেই একটি কতজনকে
எவ்வளவு எத்தனை எப்போது எப்படி எங்கே யார் என்ன எந்த ஆகும் வேண்டும் முடியுமா உள்ளது இருக்க இருக்கும் செய்ய செய்யப்படும் மற்றும் அல்லது
ஒரு இந்த அந்த என் எங்கள் பேருக்கு க்கு இல் மூலம்
ఎంత ఎన్ని ఎప్పుడు ఎలా ఎక్కడ ఎవరు ఏమిటి ఏ ఉండాలి ఉంది ఉంటుంది చేయాలి చేయవచ్చా వాడవచ్చా మరియు లేదా కోసం ఒక ఈ ఆ నా మా కు లో తో
ಎಷ್ಟು ಯಾವಾಗ ಹೇಗೆ ಎಲ್ಲಿ ಯಾರು ಏನು ಯಾವ ಬೇಕು ಇರಬೇಕು ಆಗಿರುತ್ತವೆ ಇದೆ ಮಾಡಬಹುದೇ ಮತ್ತು ಅಥವಾ ಒಂದು ಈ ಆ ನಮ್ಮ
എത്ര എപ്പോൾ എങ്ങനെ എവിടെ ആര് എന്ത് ഏത് വേണം ആണ് മാണ് ഉണ്ട് കഴിയുമോ ഒരു ഈ ആ എന്റെ ഞങ്ങളുടെ അല്ലെങ്കിൽ
ਕੀ ਕਿੰਨਾ ਕਿੰਨੇ ਕਿੰਨੀ ਕਦੋਂ ਕਿਵੇਂ ਕਿੱਥੇ ਕੌਣ ਕਿਹੜਾ ਹੈ ਹਨ ਦਾ ਦੇ ਦੀ ਨੂੰ ਤੋਂ ਵਿੱਚ ਨਾਲ ਅਤੇ ਜਾਂ ਲਈ ਜਾ ਸਕਦਾ ਸਕਦੀ ਸਕਦੇ ਚਾਹੀਦਾ ਇੱਕ ਮੇਰੀ ਸਾਡੀ
କଣ କେତେ କେବେ କିପରି କେଉଁଠି କିଏ କେଉଁ ଅଛି ଦରକାର ଓ କିମ୍ବା ପାଇଁ ଗୋଟିଏ
""".split()}
_STOP_LATN = set("""hai hain kya kaise kaisa kitna kitne kitni chahiye nahi nahin karna karne karni ke ki ka ko se mein me
hum hamari hamara humari humara kaun kab kahan kyun kyu liye aur agar lagta lagega milega hona hoga hogi wala wale
matlab batao sakte sakta sakti dena lena kaunsa kaunse karein kare raha rahe rahi rahenge abhi padta padti padega hota
hoti hote honge la turant pehle baad tak ya bhi hi to tha thi ek yeh ye wo mera meri mere aaj kal kar rakh rakhna rakhne
bina sath log logo logon ban sakta kis kisko sab""".split())

# Concepts too general to show, on their own, that a question is about a public issue.
_GENERIC = {"days", "months", "years", "period", "minimum", "maximum limit shall not exceed", "amount", "change",
            "compulsory required", "condition", "regulation", "per cent", "price", "report", "public", "crore",
            "lakh", "interest", "filing", "project", "bank", "sell", "loss", "land property", "tax", "customers",
            "suppliers", "proceeds of the issue", "announcement advertisement", "daily newspaper", "control",
            "discount", "licence approval", "agreement", "signature", "quarterly", "project", "report",
            "plant and machinery", "converted", "application", "manufacturing facility factory"}

_CHANGE = re.compile(
    r"\b(propos\w*|approved?|new|revised?|upcoming|coming|chang\w+|will|consult\w*|board (?:meeting|decision|decid\w*)|"
    r"decid\w*|decision|transition|existing (?:and|or|versus)|replac\w*|remov\w*|being|future|not yet|notified|"
    r"december 2026|dec 2026|october 2026|amend\w*)\b", re.I)


# What kind of thing would answer this: a length of time, or an amount, share or number.
_DURATION = re.compile(r"\b(how long|how (?:early|soon|old|often|late)|how many (?:working |calendar )?(?:days|months|years|weeks)|"
                       r"deadline|time ?limit|waiting period|by when|within what time|frequency|duration|gap between)\b", re.I)
_AMOUNT = re.compile(r"\b(how (?:much|many|big|large|small)|what (?:percentage|share|amount|number)|percentage|limit|"
                     r"minimum|maximum|cap|fewest|largest|smallest|lowest|highest|ratio|size)\b", re.I)
_NAME = re.compile(r"\b(who|whom|whose|names?|which (?:bank|person|company|firm|auditor)\w*)\b", re.I)
_NAME_INDIC = re.compile(r"(?<!\w)(?:कौन|किसने|नाम|नाव|कोण|કોણ|નામ|কে|নাম|யார்|பெயர்|ఎవరు|పేరు|ಯಾರು|ಹೆಸರು|ആര്|പേര്|ਕੌਣ|ਨਾਮ|କିଏ|ନାମ|kaun|naam)(?!\w)", re.I)
_COUNTED = re.compile(r"\b(?:how many|number of|no\. of)\s+(\w+)(?:\s+(\w+))?", re.I)
_HOW_MUCH_INDIC = re.compile(r"कितन|किती|કેટલ|কত|எவ்வள|எத்தனை|ఎంత|ఎన్ని|ಎಷ್ಟ|എത്ര|ਕਿੰਨ|କେତେ|\bkitn", re.I)
HAS_DURATION = re.compile(r"\b(?:days?|months?|years?|hours?|weeks?|quarter\w*|half.?year\w*)\b", re.I)
HAS_AMOUNT = re.compile(r"per cent|%|crore|lakh|₹|\brupees\b|\bhundred\b|\blots?\b|\btimes\b|\bone.(?:third|fourth|half)\b|"
                        r"\b(?:at least|not (?:less|more) than) \w+", re.I)


@dataclass
class Query:
    text: str
    language: str
    english: str                                        # what the meaning-search is given
    words: list[str] = field(default_factory=list)      # English keywords
    native: list[str] = field(default_factory=list)     # keywords in the original script
    concepts: list[str] = field(default_factory=list)   # glossary concepts recognised
    gloss: list[str] = field(default_factory=list)      # the question, term by term, in English
    unknown: list[str] = field(default_factory=list)    # content words nothing recognised
    refs: list[tuple[str, str]] = field(default_factory=list)   # (source hint, "Reg 230(1)(d)")
    asks_change: bool = False                           # about proposals or decisions, not today's law
    expects: str = ""                                   # "duration", "amount", "name", or nothing in particular
    counted: tuple[str, ...] = ()                       # "how many directors" -> ("directors",)

    @property
    def own_words(self) -> list[str]:
        """The content words the person actually used, without the synonyms added for searching."""
        if self.language != "en":
            return self.words
        return [w for w in dict.fromkeys(tokens(self.text)) if w not in _STOP and len(w) > 1]

    @property
    def units(self) -> list[tuple[str, ...]]:
        """The things asked about. A word in English; a whole glossary concept otherwise, so that
        राजस्व stands for "revenue from operations" and not for three separate words."""
        if self.language == "en":
            return [(w,) for w in self.own_words]
        out = [tuple(w for w in tokens(g) if w not in _STOP) for g in self.gloss]
        return [u for u in dict.fromkeys(out) if u] + [(w,) for w in self.unknown]

    @property
    def specific(self) -> bool:
        return any(c not in _GENERIC for c in self.concepts)


# ------------------------------------------------------------------ glossary

@functools.lru_cache(maxsize=1)
def glossary() -> list[dict]:
    return json.loads((_DATA / "glossary.json").read_text("utf-8"))["terms"]


@functools.lru_cache(maxsize=32)
def _phrases(lang: str) -> dict[str, list[tuple[list[str], str]]]:
    """First two letters -> [(stems, English)], longest phrase first."""
    out: dict[str, list[tuple[list[str], str]]] = {}
    langs = {"hi": ("hi", "mr"), "mr": ("mr", "hi")}.get(lang, (lang,))
    for l in langs:
        for term in glossary():
            for w in term.get(l, []):
                stems = tokens(w)
                if stems:
                    out.setdefault(stems[0][:2], []).append((stems, term["en"]))
    for v in out.values():
        v.sort(key=lambda p: (-len(p[0]), -sum(map(len, p[0]))))
    return out


def tokens(text: str) -> list[str]:
    return [m.group() for m in _WORD.finditer(fold(text).replace("-", " "))]


def _match(words: list[str], i: int, table) -> tuple[int, str] | None:
    for stems, en in table.get(words[i][:2], []):
        if i + len(stems) <= len(words) and all(_stem(words[i + k], s, k == len(stems) - 1)
                                                for k, s in enumerate(stems)):
            return len(stems), en
    return None


def _stem(word: str, stem: str, last: bool) -> bool:
    if word == stem:
        return True
    # inflections are suffixes: प्रमोटर -> प्रमोटरों. A short stem must not swallow a long, different word.
    return word.startswith(stem) and len(word) - len(stem) <= (6 if len(stem) >= 4 else 3)


# ------------------------------------------------------------------ recognising borrowed words by sound

_BASE = {0x0980, 0x0A00, 0x0A80, 0x0B00, 0x0B80, 0x0C00, 0x0C80, 0x0D00, 0x0900}
# Offsets within every Brahmic Unicode block line up, so one table reads nine scripts.
_CONS = {0x15: "k", 0x16: "k", 0x17: "g", 0x18: "g", 0x19: "n", 0x1A: "c", 0x1B: "c", 0x1C: "j", 0x1D: "j",
         0x1E: "n", 0x1F: "t", 0x20: "t", 0x21: "d", 0x22: "d", 0x23: "n", 0x24: "t", 0x25: "t", 0x26: "d",
         0x27: "d", 0x28: "n", 0x29: "n", 0x2A: "p", 0x2B: "f", 0x2C: "b", 0x2D: "b", 0x2E: "n", 0x2F: "",
         0x30: "r", 0x31: "r", 0x32: "l", 0x33: "l", 0x34: "l", 0x35: "v", 0x36: "s", 0x37: "s", 0x38: "s",
         0x39: "", 0x02: "n", 0x58: "k", 0x59: "k", 0x5A: "g", 0x5B: "j", 0x5C: "r", 0x5D: "r", 0x5E: "f",
         0x5F: ""}
_LATIN = [("tion", "sn"), ("sion", "sn"), ("ph", "f"), ("sh", "s"), ("ch", "c"), ("ck", "k"), ("kh", "k"),
          ("gh", "g"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("jh", "j"), ("qu", "kv"), ("x", "ks"), ("z", "j"),
          ("w", "v"), ("q", "k")]


def sound(word: str) -> str:
    """Consonant skeleton. प्रॉफिट and "profit" both give "prft"."""
    if any(ord(c) >= 0x0900 for c in word):
        out = []
        for ch in word:
            base = ord(ch) & ~0x7F
            if base in _BASE:
                out.append(_CONS.get(ord(ch) - base, ""))
        s = "".join(out)
    else:
        s = word.lower()
        for a, b in _LATIN:
            s = s.replace(a, b)
        s = re.sub(r"g(?=[eiy])", "j", re.sub(r"c(?=[eiy])", "s", s))
        s = s.replace("c", "k") if "ch" not in word.lower() else s
        s = re.sub(r"[aeiouyh]", "", s).replace("m", "n")
    return re.sub(r"(.)\1+", r"\1", s)


def by_sound(word: str, vocabulary: dict[str, list[str]]) -> list[str]:
    s = sound(word).replace("m", "n")
    for cut in range(3):                    # બોર્ડમાં is "board" with a case ending
        stem = s[:len(s) - cut]
        if len(stem) >= 3 and stem in vocabulary:
            return vocabulary[stem][:2]
    return []


# ------------------------------------------------------------------ references

_REF = re.compile(r"\b(reg(?:ulation)?s?|rules?)\.?\s*(\d{1,3}[a-z]{0,2})((?:\s*\(\s*\w{1,4}\s*\))*)", re.I)
_REF_INDIC = re.compile(r"(?:विनियम|विनियमन|नियम|નિયમ|વિનિયમ|নিয়ম|প্রবিধান|விதி|నిబంధన|ನಿಯಮ|ചട്ടം|ਨਿਯਮ)\s*"
                        r"(\d{1,3}[a-z]{0,2})((?:\s*\(\s*\w{1,4}\s*\))*)", re.I)
_REF_BARE = re.compile(r"(?<![\w.])(\d{1,3}[a-z]{0,2})((?:\s?\(\s*\w{1,4}\s*\))+)", re.I)
_REF_SCHED = re.compile(r"\bschedule\s+([ivxl]{1,6}(?:-[a-z])?)\b(?:[\s,]*(part|form)\s+([a-h]\d?)\b)?", re.I)
_REF_FORM = re.compile(r"\bform\s+([a-h]{1,2})\b(?!\s+of\b)", re.I)


def references(text: str) -> list[tuple[str, str]]:
    t = fold(text)
    hint = "lodr-2015" if re.search(r"\blodr\b|listing obligations", t) else \
        "scrr-1957" if re.search(r"\bscrr\b|securities contracts", t) else \
        "icdr-2018" if re.search(r"\bicdr\b", t) else ""
    out: list[tuple[str, str]] = []

    def add(kind, num, tail):
        ref = f"{kind} {num.upper()}" + re.sub(r"\s", "", tail)
        if (hint, ref) not in out:
            out.append((hint, ref))

    taken = []
    for m in _REF.finditer(t):
        add("Rule" if m.group(1).lower().startswith("rule") else "Reg", m.group(2), m.group(3))
        taken.append(m.span())
    for m in list(_REF_INDIC.finditer(t)) + list(_REF_BARE.finditer(t)):
        if not any(a <= m.start() < b for a, b in taken) and m.group(1).strip("0"):
            add("Reg", m.group(1), m.group(2))
    for m in _REF_SCHED.finditer(t):
        part = f", {m.group(2).title()} {m.group(3).upper()}" if m.group(2) else ""
        out.append((hint, f"Schedule {m.group(1).upper()}{part}"))
    if not out and (m := _REF_FORM.search(t)):
        out.append((hint, f"Schedule V, Form {m.group(1).upper()}"))
    return out


# ------------------------------------------------------------------ parse

def parse(text: str, vocabulary: dict[str, list[str]] | None = None, known=None) -> Query:
    """``vocabulary`` maps sound -> English words in the corpus; ``known(word)`` says whether the
    corpus contains a word at all."""
    lang = language(text)
    q = Query(text=text.strip(), language=lang, english="", refs=references(text),
              asks_change=bool(_CHANGE.search(text)))
    words = tokens(text)
    gloss: list[str] = []
    if lang == "en":
        q.expects = "duration" if _DURATION.search(text) else "amount" if _AMOUNT.search(text) else \
            "name" if _NAME.search(text) else ""
        if m := _COUNTED.search(text):
            q.counted = tuple(w.lower() for w in m.groups() if w and len(w) > 3 and w.lower() not in _STOP)
        content = [w for w in words if w not in _STOP and len(w) > 1]
        i = 0
        while i < len(words):
            two = " ".join(words[i:i + 2])
            if two in SYNONYMS:
                q.words += tokens(SYNONYMS[two])
                i += 2
            else:
                if words[i] in SYNONYMS:
                    q.words += tokens(SYNONYMS[words[i]])
                i += 1
        q.unknown = [w for w in content if w not in SYNONYMS and not w.isdigit() and known and not known(w)]
        q.words = list(dict.fromkeys(content + [w for w in q.words if w not in _STOP]))
        q.english = text.strip()
        if q.words and any(w in SYNONYMS for w in words):
            q.english += " (" + " ".join(dict.fromkeys(SYNONYMS[w] for w in words if w in SYNONYMS)) + ")"
        return q

    table = _phrases(lang)
    i, how_many = 0, False
    while i < len(words):
        w = words[i]
        how_many = how_many or bool(_HOW_MUCH_INDIC.match(w))
        got = _match(words, i, table)
        if got:
            n, en = got
            if how_many and not q.counted:
                q.counted = tuple(x for x in tokens(en) if len(x) > 3)[:2]
            q.concepts.append(en)
            gloss.append(en)
            q.native += words[i:i + n]
            i += n
            continue
        i += 1
        if w in _STOP_INDIC or (lang == "hi-Latn" and w in _STOP_LATN) or w.isdigit() or len(w) < 2:
            if w.isdigit():
                gloss.append(w)
            continue
        if w.isascii():                                 # an English word inside the question
            if w in SYNONYMS:
                gloss.append(SYNONYMS[w])
            elif w not in _STOP and known and known(w):
                gloss.append(w)
            elif w not in _STOP:
                q.unknown.append(w)
            continue
        borrowed = by_sound(w, vocabulary or {})
        if borrowed:
            gloss.append(borrowed[0])
        else:
            q.unknown.append(w)
        q.native.append(w)
    q.gloss = list(dict.fromkeys(gloss))
    q.english = " ".join(q.gloss)
    if _HOW_MUCH_INDIC.search(text):
        q.expects = "duration" if {"days", "months", "years", "period"} & set(q.concepts) else "amount"
    elif _NAME_INDIC.search(text):
        q.expects = "name"
    q.words = [w for w in dict.fromkeys(tokens(q.english)) if w not in _STOP]
    q.native = list(dict.fromkeys(q.native))
    return q


def _has(word: str, body: str) -> bool:
    stem = word if len(word) <= 4 else word[:max(4, len(word) - 2)]     # shares/share, renewal/renew
    return re.search(rf"(?<!\w){re.escape(stem)}", body) is not None


def _most(words: list[str] | tuple[str, ...], body: str) -> bool:
    return bool(words) and sum(_has(w, body) for w in words) >= 0.6 * len(words)


def present(word: str | tuple[str, ...], body: str) -> bool:
    """Does folded text contain this word or concept, an inflection of it, or what the law calls it?

    Most of a phrase must be there. Finding "tax" is not finding "earnings before interest,
    depreciation and tax"."""
    if isinstance(word, tuple):
        if len(word) > 1:
            return _most(word, body)
        word = word[0]
    return _has(word, body) or _most([w for w in tokens(SYNONYMS.get(word, "")) if w not in _STOP], body)


def expand_to(words: list[str], lang: str) -> list[str]:
    """English keywords -> stems in another language, to search documents written in it."""
    have = set(words)
    out: list[str] = []
    for term in glossary():
        key = [w for w in tokens(term["en"]) if w not in _STOP]
        if key and sum(w in have for w in key) >= max(1, (len(key) + 1) // 2) and key[0] in have:
            out += term.get(lang, [])
    return list(dict.fromkeys(out))
