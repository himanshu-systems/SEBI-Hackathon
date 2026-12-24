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

from .refs import Named, named, references, without  # noqa: F401  (also used from here)
from .textnorm import fold, language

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
            "discount", "licence approval", "agreement", "signature", "quarterly",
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
_DATE = re.compile(r"\bwhen (?:was|were|did)\b|\b(?:what|which) date\b|\bdate of (?!filing|the issue|issue|opening|closing)\w+", re.I)
_DATE_INDIC = re.compile(r"कब (?:हुई|हुआ|हुए|बनी|बना)|तारीख|कधी (?:झाली|झाला|झाले)|तारखे?|ક્યારે (?:થઈ|થયો|થયું|થયા)|તારીખ|কবে|তারিখ|எப்போது|தேதி|ఎప్పుడు|తేదీ|ಯಾವಾಗ|ದಿನಾಂಕ|"
                         r"എപ്പോൾ|തീയതി|ਕਦੋਂ|ਤਾਰੀਖ|କେବେ|ତାରିଖ|\bkab (?:hui|hua|bani|bana)\b|\btareekh\b", re.I)
_COUNTED = re.compile(r"\b(?:how many|number of|no\. of)\s+(\w+)(?:\s+(\w+))?", re.I)
_HOW_MUCH_INDIC = re.compile(r"कितन|किती|કેટલ|কত|எவ்வள|எத்தனை|ఎంత|ఎన్ని|ಎಷ್ಟ|എത്ര|ਕਿੰਨ|କେତେ|\bkitn", re.I)
HAS_DURATION = re.compile(r"\b(?:days?|months?|years?|hours?|weeks?|quarter\w*|half.?year\w*)\b", re.I)
HAS_AMOUNT = re.compile(r"per cent|%|crore|lakh|₹|\brupees\b|\bhundred\b|\blots?\b|\btimes\b|\bone.(?:third|fourth|half)\b|"
                        r"\b(?:at least|not (?:less|more) than) \w+", re.I)


# ------------------------------------------------------------------ "What is a …?"

_WHAT_IS = re.compile(
    r"^\W*(?:(?:so|and|please|kindly|can you|could you|tell me|explain)\W+)*(?:what(?:'s|\s+is|\s+are|\s+does|\s+do)?|who(?:'s|\s+is|\s+are)|define|definition\s+of|"
    r"(?:the\s+)?meaning\s+of|explain|full\s+form\s+of)\s+(?:is\s+|are\s+)?(?:meant\s+by\s+|understood\s+by\s+|the\s+(?:meaning|definition|full\s+form)\s+of\s+)?"
    r"(?:the\s+term\s+)?(?:an?\s+|the\s+)?(?P<term>[^?.!,;:]{2,70}?)(?:\s+(?:means?|stands?\s+for|called))?(?:\s+(?:in|for|under)\s+(?:an?\s+|the\s+)?"
    r"(?:sme\s+)?(?:ipo|public\s+issue|icdr|sebi)(?:\s+regulations?)?)?\W*$", re.I)
_MEANING_LAST = re.compile(r"^\W*(?P<term>[^?.!,;:]{2,60}?)\s+(?:full\s+form|meaning|definition|means(?:\s+what)?|(?:stands?|short)\s+for(?:\s+what)?)\W*$", re.I)
_WHAT_IS_INDIC = re.compile(
    r"(?<!\w)(?:क्या|मतलब|अर्थ|परिभाषा|किसे|कौन|यानी|काय|म्हणजे|व्याख्या|कोण|શું|એટલે|અર્થ|વ્યાખ્યા|કોણ|কী|কি|মানে|অর্থ|সংজ্ঞা|কাকে|কে|কারা|என்ன|என்றால்|அர்த்தம்|பொருள்|வரையறை|யார்|"
    r"ఏమిటి|అంటే|అర్థం|నిర్వచనం|ఎవరు|ಏನು|ಎಂದರೆ|ಎಂದರೇನು|ಅರ್ಥ|ವ್ಯಾಖ್ಯಾನ|ಯಾರು|എന്താണ്|എന്ത്|എന്നാൽ|അർത്ഥം|നിർവചനം|ആരാണ്|ആര്|ਕੀ|ਮਤਲਬ|ਅਰਥ|ਪਰਿਭਾਸ਼ਾ|ਕੌਣ|ਕਿਸਨੂੰ|"
    r"କଣ|କ'ଣ|ମାନେ|ଅର୍ଥ|ସଂଜ୍ଞା|କିଏ|kya|matlab|arth|meaning|kaun|kise)(?!\w)", re.I)


_DEFINITE = re.compile(r"^\W*(?:who|what)(?:'s|\s+is|\s+are)\s+the\s+(?!meaning|definition|full)", re.I)


def singular(words) -> tuple[str, ...]:
    """Words as they are compared with a defined term: "buyers" with "buyer", "securities" with "security"."""
    return tuple(w if len(w) < 4 or w.endswith("ss") else re.sub(r"ies$", "y", w) if w.endswith("ies") else w.removesuffix("s")
                 for w in words if len(w) > 1)


# ------------------------------------------------------------------ slips of the finger

#: English words that are one or two letters away from a word of the law. They are spelt right: "police" is no "place".
_RIGHT = set("""addiction assistant beating black bread bright bunker calculator cheating coast commerce community compatible
concept conception conductor confession confidence confusion contest contrast conversation cooking crisis debate debut defend
destination drift efficiency exciting feeling fellow finalist forest genetic granite healthy heating heroin importance infection
inspector instructor integration interactive leaving lunch massage mating mentor modal module monarch monster motivation mountain
movie mystery neutral painting parrot pasta pastel patient patients pepper physician plane planet playing police prison proposition
protest reception refresh reparation reportage responsive revolution scala science seating selfie senate serious silent smell solid
spell stable stick stroke stuck sweet systematic talking theme thirsty thorough thought tradition training transform trendy trick
truck voice wearing weather worried wrote""".split())


def _letters(word: str) -> int:
    """Which letters a word has, one bit for each: quick to compare before the slips are counted."""
    return functools.reduce(lambda bits, c: bits | 1 << ord(c) - 97, word, 0)


def spelling(counts: dict[str, int]) -> dict[str, list[tuple[str, int, int]]]:
    """Known words by their first letter, for ``nearest``."""
    out: dict[str, list[tuple[str, int, int]]] = {}
    for w, n in counts.items():
        if len(w) >= 4 and re.fullmatch("[a-z]+", w):
            out.setdefault(w[0], []).append((w, n, _letters(w)))
    return out


def nearest(word: str, words: dict[str, list[tuple[str, int, int]]], least: int = 5) -> list[str]:
    """The words that may be meant by one nothing knows: "promotors", "eligiblity". One slip is allowed, two in a long
    word. In a short one only a vowel, a doubled letter or two letters that changed places: "horse" is not a slip
    for "house". ``words`` is what ``spelling`` made. Those that need the fewest slips, the commonest first."""
    if len(word) < least or not re.fullmatch("[a-z]+", word):
        return []
    most = 2.0 if len(word) >= 9 or len(word) >= 6 and least <= 5 else 1.0
    found: list[tuple[float, int, str]] = []
    letters = _letters(word)
    for other, count, has in words.get(word[0], ()):
        if abs(len(other) - len(word)) <= 2 and (letters ^ has).bit_count() <= 2 * most:
            slips = _slips(word, other, most)
            if slips > most or slips > 1 and len(word) < 9 and sound(word) != sound(other):
                continue
            most = min(most, slips)
            found.append((slips, -count, other))
    return [w for slips, _, w in sorted(found) if slips <= most]


def _slips(a: str, b: str, most: float) -> float:
    """How many slips turn one word into the other. A consonant put in, left out or changed counts double in a short word."""
    hard = 1.0 if len(a) >= 7 else 2.0

    def cost(x: str, before: str, after: str) -> float:
        return 1.0 if x in "aeiou" or x in (before, after) else hard
    rows = [[0.0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        rows[i][0] = rows[i - 1][0] + 1
    for j in range(1, len(b) + 1):
        rows[0][j] = rows[0][j - 1] + 1
    for i, x in enumerate(a, 1):
        for j, y in enumerate(b, 1):
            put_in = rows[i - 1][j] + cost(x, a[i - 2:i - 1], a[i:i + 1])
            left_out = rows[i][j - 1] + cost(y, b[j - 2:j - 1], b[j:j + 1])
            changed = rows[i - 1][j - 1] + (0 if x == y else 1.0 if x in "aeiou" and y in "aeiou" else hard)
            rows[i][j] = min(put_in, left_out, changed)
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)
        if min(rows[i]) > most:
            return 9.0
    return rows[-1][-1]


def respelt(text: str, lang: str, known, near) -> str:
    """The question with its slips mended. A name is left alone: a word with a capital in the middle of a sentence.
    ``near(word, least, before, after)`` gives the word meant, seen with its neighbours: "red hering" is no "hearing"."""
    found = list(re.finditer(r"[A-Za-z]{5,}", text))
    capitals = sum(m.group()[0].isupper() for m in found) >= 0.6 * len(found)
    out, at = [], 0
    for m in found:
        word = m.group().lower()
        if m.group()[0].isupper() and not capitals and m.start() > 0 or word in SYNONYMS or word in _STOP or lang == "hi-Latn" and word in _STOP_LATN:
            continue
        if word in _RIGHT or known(word) or lang == "hi-Latn" and _match([word], 0, _phrases(lang)):
            continue
        beside = tokens(text[at:m.start()])[-1:] + [""], tokens(text[m.end():])[:1] + [""]
        meant = near(word, 5 if lang == "en" else 7, beside[0][0], beside[1][0])
        if meant:
            out += [text[at:m.start()], meant]
            at = m.end()
    return "".join([*out, text[at:]])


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
    refs: list[tuple[str, str]] = field(default_factory=list)   # (source, if the question says, and "Reg 230(1)(d)")
    foreign: list[Named] = field(default_factory=list)  # provisions named that are in a law not held here
    asks_change: bool = False                           # about proposals or decisions, not today's law
    expects: str = ""                                   # "duration", "amount", "name", "date", or nothing in particular
    counted: tuple[str, ...] = ()                       # "how many directors" -> ("directors",)
    asked: str = ""                                     # as it was typed, when ``text`` has its slips mended
    means: tuple[str, ...] = ()                         # "what is a DRHP?" -> ways of writing the term whose meaning is asked
    defines: bool = False                               # it asks for the meaning; "promoter group" or "who is the promoter?" may not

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
    if word.isascii():                                  # Hindi in Latin letters: "banate" (makes) is not "ban"
        return len(stem) >= 4 and word.startswith(stem) and len(word) - len(stem) <= 3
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


# English letters by name: डीआरएचपी is D-R-H-P. The other scripts are moved onto Devanagari, whose blocks line up;
# Tamil writes T and D, P and B, C and S alike.
_NAMES = {"a": "ए", "b": "बी पी", "c": "सी ची", "d": "डी टी", "e": "ई", "f": "एफ", "g": "जी", "h": "एच एइच हेच एचच", "i": "आई ऐ", "j": "जे", "k": "के", "l": "एल", "m": "एम एं", "n": "एन",
          "o": "ओ", "p": "पी", "q": "क्यू कयू", "r": "आर", "s": "एस", "t": "टी", "u": "यू", "v": "वी", "w": "डब्ल्यू", "x": "एक्स", "y": "वाई", "z": "जेड"}
_SAME = {0x0E: 0x0F, 0x10: 0x0F, 0x08: 0x07, 0x40: 0x3F, 0x42: 0x41, 0x46: 0x47, 0x48: 0x47, 0x4A: 0x4B, 0x12: 0x13, 0x11: 0x13, 0x36: 0x38, 0x37: 0x38, 0x4D: None, 0x3C: None, 0x0A: 0x09}
_SPOKEN = ("drhp rhp sme ipo bse nse qib nii hni rii kmp asba icdr lodr scrr ofs gcp roc rta aif esop rpt mpc fpo scsb upi pan gst cin din eps nav epf esic pat psu nbfc llp ca cs cfo ceo").split()


def _plain(word: str) -> str:
    """Letters of any Brahmic script as offsets in their block, with long and short vowels alike."""
    out = []
    for ch in word:
        if 0x0900 <= ord(ch) < 0x0E00:
            at = ord(ch) & 0x7F
            at = _SAME.get(at, at)
            if at is not None:
                out.append(chr(0x0900 + at))
    return "".join(out)


@functools.lru_cache(maxsize=1)
def _spoken() -> dict[str, str]:
    out: dict[str, str] = {}
    for short in _SPOKEN:
        ways = [""]
        for c in short:
            ways = [w + _plain(n) for w in ways for n in _NAMES[c].split()]
        for w in ways:
            out.setdefault(w, short)
    return out


def spoken_letters(word: str) -> str:
    """The abbreviation behind डीआरएचपी, આરએચપી or டிஆர்எச்பி, also with a case ending, or ""."""
    plain, known = _plain(word), _spoken()
    for cut in range(len(plain), max(3, len(plain) - 5), -1):
        if plain[:cut] in known:
            return known[plain[:cut]]
    return ""


# ------------------------------------------------------------------ parse

def parse(text: str, vocabulary: dict[str, list[str]] | None = None, known=None, near=None, written=None) -> Query:
    """``vocabulary`` maps sound -> English words in the corpus; ``known(word)`` says whether the corpus contains
    a word at all, ``written(word)`` whether it is spelt right, and ``near`` gives the one a misspelt word stands for."""
    lang = language(text)
    asked, text = text.strip(), respelt(text, lang, written or known, near) if near else text
    names = named(text)
    q = Query(text=text.strip(), language=lang, english="", refs=[(n.source, n.ref) for n in names if not n.law], foreign=[n for n in names if n.law],
              asks_change=bool(_CHANGE.search(text)), asked=asked if asked != text.strip() else "")
    words = tokens(text)
    gloss: list[str] = []
    if lang == "en":
        q.expects = "duration" if _DURATION.search(text) else "amount" if _AMOUNT.search(text) else \
            "name" if _NAME.search(text) else "date" if _DATE.search(text) else ""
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
        term = " ".join(tokens(m["term"] if (m := _WHAT_IS.match(text) or _MEANING_LAST.match(text)) else text))
        q.means, q.defines = (term, SYNONYMS[term]) if term in SYNONYMS else (term,), bool(m) and not _DEFINITE.match(text)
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
        if not w.isascii():                             # डीआरएचपी, also as डी आर एच पी
            for n in range(min(5, len(words) - i + 1), 0, -1):
                part = words[i - 1:i - 1 + n]
                if (n == 1 or max(map(len, part)) <= 5) and (said := spoken_letters("".join(part))):
                    i, w = i - 1 + n, said
                    break
        if w.isascii():                                 # an English word or abbreviation inside the question
            if w in SYNONYMS:
                gloss.append(SYNONYMS[w])
                q.concepts.append(SYNONYMS[w])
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
    elif _DATE_INDIC.search(text):
        q.expects = "date"
    q.words = [w for w in dict.fromkeys(tokens(q.english)) if w not in _STOP]
    q.native = list(dict.fromkeys(q.native))
    if gloss and not q.unknown and not q.counted:
        q.means, q.defines = (q.english,), bool(_WHAT_IS_INDIC.search(text)) and q.expects != "name"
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
