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

from ..figures import in_digits
from .refs import Named, named, references, titled, without  # noqa: F401  (also used from here)
from .textnorm import BEGINS, ENDS, INDIAN, any_spelling, fold, language, one_spelling

_DATA = Path(__file__).resolve().parents[2] / "data"
_WORD = re.compile(rf"[^\W_]+(?:[{INDIAN}]+[^\W_]*)*", re.U)

# ------------------------------------------------------------------ English

# What people write -> what the regulations and the documents say. Keys are matched as whole words; a stroke parts
# names of which one is enough.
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
    "market making": "market maker", "underwriter": "underwriting", "allottee": "allottees", "website": "websites",
    "loans": "borrowings", "borrowed": "borrowings", "salary": "remuneration", "salaries": "remuneration", "rent": "lease", "rented": "lease",
    "clients": "customers", "vendors": "suppliers", "competitors": "peers", "pieces": "pcs", "quantity": "qty", "payroll": "employees", "headcount": "employees", "cfo": "chief financial officer",
    "ceo": "chief executive officer", "pan": "permanent account number", "tan": "tax deduction account number",
    "factory": "manufacturing facility / manufacturing unit / plant", "factories": "manufacturing facilities / manufacturing units / plants",
    "shop": "outlet / store", "shops": "outlets / stores", "store": "outlet / shop", "stores": "outlets / shops",
}

_STOP = set("""a an and any are as at be been being before after by can could do does did for from get give go had has
have how i if in into is it its just kind like long many may me might much must my need needed needs no not of on or
our out over per please put shall should so some such tell than that the their them then there these they this those
to too under until up us use used want was we were what when where which while who whom whose why will with within
would you your say says said about allowed allow ok okay etc also only each every all between during per does's
problem happens happen make making made still able explain show find list arise arises arising
itself himself herself themselves ourselves yourself myself
""".split())

# ------------------------------------------------------------------ other languages

def _small_words() -> tuple[set[str], set[str]]:
    """Question words and grammar in Indian scripts, and in Hindi written with English letters. Not evidence of anything,
    so never counted as "unknown"."""
    indic, latin = set(), set()
    for line in (_DATA / "small_words.txt").read_text(encoding="utf-8").splitlines():
        lang, colon, words = line.partition(":")
        if lang.endswith("*"):                          # everyday verbs: every beginning with every ending
            stems, _, ends = words.partition("|")
            indic.update(one_spelling(s + e).strip() for s in stems.split() for e in ends.split())
        elif colon and not line.startswith("#"):
            (latin if lang == "hi-Latn" else indic).update(fold(w) for w in words.split())
    return indic, latin


_STOP_INDIC, _STOP_LATN = _small_words()

# Concepts too general to show, on their own, that a question is about a public issue.
_GENERIC = {"days", "months", "years", "period", "minimum", "maximum limit shall not exceed", "amount", "change",
            "compulsory required", "condition", "regulation", "per cent", "price", "report", "public", "crore",
            "lakh", "interest", "filing", "project", "bank", "sell", "loss", "land property", "tax", "customers",
            "suppliers", "proceeds of the issue", "announcement advertisement", "daily newspaper", "control",
            "discount", "licence approval", "agreement", "signature", "quarterly",
            "plant and machinery", "converted", "application", "manufacturing facility factory", "fees", "value",
            # what any office, school or bank is asked about, too: only together do they make a question about an issue
            "published publication", "withdrawal withdrawn", "cancelled cancellation", "opening commencement", "closing closure",
            "ended expiry", "increase", "decrease reduction", "document", "person", "relative family", "complaint grievance",
            "responsible liable", "meeting", "chairman chairperson", "offer proposal", "exemption relaxation", "delay", "business",
            "information", "valid validity", "foreign non-resident", "independent", "committee", "date", "language",
            "inspection verification", "removal removed", "calculated computation", "payment", "transactions dealings",
            "redressal resolved", "available", "right entitlement", "officer", "declaration undertaking affidavit", "government",
            "court"}

#: subjects of a company's life that everybody has, too
_DAILY = {"loan", "repayment", "insurance", "lease rent", "certificate", "remuneration salary", "guarantee", "pledge", "price", "buy", "sell", "gift",
          "old", "cash", "account", "expenses", "interest rate", "land property", "registered office address", "notice", "employees"}

# A question about the law changing, and not about something that changes in a company or an issue. "Will", "new",
# "proposed" and "changed" alone say nothing: "how will the money raised be used", "can new shares be issued", "the company
# changed its name", "what do we need for our upcoming issue".
_LAWS = r"(?:rules?|regulations?|norms?|framework|regime|laws?|requirements?|criteri(?:a|on)|eligibility|limits?|ceilings?|thresholds?|conditions?|minimum|maximum|tests?)"
_RULED = rf"(?:{_LAWS}|lock.?in|underwriting|market.?mak\w+|allottees|lots?|application(?! forms?)|monitoring|migration|cap|paid.?up capital)"      # what the rules are about
_ALTER = r"(?:chang\w*|revis\w+|replac\w+|remov\w+|abolish\w*|relax\w*|tighten\w*|increas\w+|reduc\w+|rais\w+|lower(?:ed|ing)|scrap\w*|end(?:ed|ing)?|introduc\w+|cut|eas(?:ed|ing)|drop(?:ped)?|gone|go(?:ing|es)? away)"
_ENDS_IT = r"(?:(?:abolish|relax|shorten|tighten)(?:ed|es|ing)?|scrap(?:ped|s|ping)?|drop(?:ped|s|ping)?|do(?:ne|ing)? away)"          # "a relaxation from SEBI" is asked for by an issuer
#: things of a company or an issue: their change is no change of the law
_THEIRS = r"(?:directors?|auditors?|managers?|registrars?|bankers?|compan(?:y|ies)|issuers?|issues?|share(?:s|holding|holders)?|holdings?|promoters?|investors?|lenders?|loans?|borrowings?|" \
          r"agreements?|prices?|band|objects?|drafts?|documents?|prospectus|articles|memorandum|moa|aoa|clauses?|resolutions?|accounts?|statements?|inventor(?:y|ies)|names?|address|office|funds?|" \
          r"money|amounts?|proceeds|bids?|revenue|employees|projects?|machine\w*|factor(?:y|ies)|plants?|licen[cs]es?|certificates?)"
#: it names who changes the law, or the new law itself
_NEW_LAW = re.compile("|".join((
    rf"\bsebi(?:'s)? (?:\w+ ){{0,2}}(?:board|decid\w*|decisions?|plan(?:s|ning)?|propos\w+|consult\w+|new|latest|recent|upcoming|{_ALTER})\b|\bdecided by sebi|\b(?:chang\w+|amend\w+|rules?|norms|framework|relaxations|decisions?|new|reforms?) (?:\w+ ){{0,3}}approved by sebi|\bboard (?:decision|decid|approved)",
    r"\b(?:consultation|discussion) papers?\b|\bpublic consultation\b|\bgazette\b|\btransition(?:al)? (?:period|provisions?|time|rules?)\b",
    rf"\b(?:proposed|new|latest|recent|revised|changed|amended|upcoming|coming) (?:(?!{_THEIRS}\b)[\w-]+ ){{0,3}}(?:{_LAWS}|icdr|lodr)\b|\b(?:proposed|new|latest|recent|upcoming|coming|approved|planned) (?:changes?|amendments?)\b(?! (?:in|of|to) (?:the |our |its )?{_THEIRS})|\bchanges (?:are )?(?:coming|planned|expected|on (?:the|their) way)\b|\b(?:is|are|was|were) (?:\w+ )?proposed (?!to\b)",
    rf"\b(?:{_LAWS}|changes|amendments?|decisions?) (?:\w+ ){{0,3}}notified\b|\bnot(?:ified)? (?:yet|already)(?: the)?(?: law| in force|\W*$)|\balready (?:the )?(?:law|in force)\b",
    rf"\bamend(?:ments?|ed|s|ing)? (?:\w+ ){{0,4}}(?:{_LAWS}|sebi|icdr|lodr)\b|\b(?:{_LAWS}|sebi|icdr|lodr) (?:\w+ ){{0,3}}amend(?:ments?|ed|s|ing)?\b|\b(?:changes|amendments) (?:\w+ )?(?:approved|apply)\b",
    rf"\b(?:existing|old) (?:and|or|versus|vs) (?:the )?(?:revised|new|proposed) (?:\w+ )?{_LAWS}\b|\bfrom 20(?:2[7-9]|3\d)\b|\bchang\w+ .*\b20(?:2[7-9]|3\d)|\b20(?:2[7-9]|3\d)\b.* chang\w+",
)), re.I)
#: a rule goes, falls or rises; "can the lock-in be reduced?" asks for the rule as it is
_RULE_ALTERS = re.compile(rf"\b(?:will|has|have|is|are|did) (?:[\w%₹.,-]+ ){{0,8}}?{_RULED} (?:[\w-]+ ){{0,6}}{_ALTER}\b|\b{_RULED} (?:[\w-]+ ){{0,3}}(?:will|is|are|was|were|has|have|being|been) (?:[\w-]+ ){{0,3}}{_ALTER}\b|"
                          rf"\b(?:how|what) (?:will|has|have|is|are) (?:the )?(?:\w+ )?{_RULED} chang\w*|\bwill (?:[\w%₹.,-]+ ){{0,8}}?{_RULED} (?:[\w-]+ ){{0,5}}(?:stay|(?:still|no longer|continue to|remain) (?:be |compulsory|mandatory|required))|"
                          rf"\b{_RULED} (?:[\w-]+ ){{0,3}}will (?:still|no longer|not|soon) be\b|"
                          rf"^(?!\W*(?:can|may|could|must)\b).*\b(?:{_RULED} .*\b{_ENDS_IT}\b|{_ENDS_IT} (?:with )?(?:[\w-]+ ){{0,4}}{_RULED})", re.I)
_WHAT_CHANGES = re.compile(r"\bwhat (?:else |all )?(?:(?:will|is|has|have|are) (?:be |been )?chang\w+|changes\b(?!.*\b(?:must|need\w*|requir\w+|should|disclos\w+|report\w*|inform\w*)\b))", re.I)
_MONTH = re.compile(r"\b(?:dec(?:ember)?|oct(?:ober)?) 2026\b", re.I)          # of the Board's meeting, and of the paper before it
#: the paper is where to look, and "propose" says nothing about what
_PAPER = re.compile(r"\b(?:(?:sebi(?:'s)?|the|its|this|that|public|recent|latest|oct(?:ober)?|2026|in|of|from|by) )*(?:(?:consultation|discussion) papers?|(?<=2026 )paper|(?<=sebi's )paper|(?<=the )paper(?= (?:propos|suggest|recommend)))\b"
                    r"(?: (?:of|from|dated|in|published|issued|on|\d{1,2}(?:st|nd|rd|th)?|oct(?:ober)?|2026)\b)*", re.I)
_PAPER_SAYS = re.compile(r"\b(?:propos(?:e[sd]?|als?|ing)|suggest(?:s|ed|ions?)?|recommend(?:s|ed|ations?)?|says?|sebi(?:'s)?|does|did)\b", re.I)
_YEAR_AHEAD = re.compile(r"(?<!\d)20(?:2[7-9]|3\d)(?!\d)")
_CHANGING_INDIC = re.compile(any_spelling(
    r"बदलेंग|बदलेग|बदल रह|बदल गए|बदल गये|बदलने वाल|बदलाव|संशोधन|बदलणार|बदलत|बदलले|सुधारणा|બદલાશે|બદલાય|બદલાઈ|સુધાર|বদলাবে|বদলাচ্ছে|বদলেছে|পাল্টাবে|"
    r"সংশোধন|மாறும்|மாறுகி|மாறப்|மாறிய|திருத்த|మారుతా|మారుతున్న|మారబో|మారాయి|సవరణ|ಬದಲಾಗ|ತಿದ್ದುಪಡಿ|മാറും|മാറുന്ന|മാറിയ|ഭേദഗതി|ਬਦਲਣਗੇ|ਬਦਲੇਗ|ਬਦਲ ਰਹ|"
    r"ਬਦਲ ਰਿਹ|ਬਦਲ ਗਏ|ਸੋਧ|ବଦଳିବ|ବଦଳୁଛ|ବଦଳିଛ|ସଂଶୋଧନ|\bbadlenge\b|\bbadleg|\bbadal rah|\bbadalne wal|\bsanshodhan\b"), re.I)
# Weaker signs. The question is about a change only when one that was decided fits it: "What is new in our business?" has none.
_PERHAPS = re.compile(r"\bwhat(?:'s| is| are)? (?:the |all )?new\b|\b(?:after|under|with|once) (?:the|these|those) (?:changes?|reforms?|amendments?)\b(?! (?:in|of|to)\b)|"
                      r"\bsebi(?: has| had)?(?: now| just| finally| recently| already)? (?:approved|cleared|announced|agreed)\b", re.I)
_ALTERS = {"removal removed", "ended expiry", "cancelled cancellation", "increase", "decrease reduction"}      # with "rule" beside it
#: "according to the rules" asks for the rule as it is, and "our" for something of the company
_AS_IT_IS = re.compile(BEGINS + "(?:" + any_spelling(
    "अनुसार|मुताबिक|तहत|हिसाब|नुसार|प्रमाणे|મુજબ|અનુસાર|પ્રમાણે|অনুযায়ী|অনুসারে|মতে|ప్రకారం|ಪ್ರಕಾರ|പ്രകാരം|ਅਨੁਸਾਰ|ਮੁਤਾਬਕ|ਤਹਿਤ|ଅନୁସାରେ|ଅନୁଯାୟୀ|"
    "हमार|हमें|आमच|आपल्या|અમાર|આપણ|আমাদের|আমার|எங்கள்|எங்களது|எங்களுக்கு|ನಮ್ಮ|ഞങ്ങള|ਸਾਡ|ਆਪਣ|anusar|mutabik|tehat|hisab|hamar|humar|apn") + "|(?:" + any_spelling("మా|మాకు|మన|మనకు|ଆମ|ଆମର") + ")" + ENDS + r")|விதிகளின்\s?படி|விதிப்படி", re.I)
_DECIDED = re.compile(any_spelling(
    "फैसल|फ़ैसल|निर्णय|तय किय|तय की|मंजूर किय|मंजूर की|मंज़ूर किय|मंज़ूर की|ठरवल|मंजूर केल|નિર્ણય|નક્કી કર્ય|મંજૂર કર્ય|সিদ্ধান্ত|অনুমোদন করে|முடிவு செய்|முடிவெடு|నిర్ణయ|"
    "ನಿರ್ಧಾರ|ನಿರ್ಣಯ|ನಿರ್ಧರಿಸ|തീരുമാന|ਫੈਸਲ|ਫ਼ੈਸਲ|ਤੈਅ ਕੀਤ|ਮਨਜ਼ੂਰ ਕੀਤ|ਮਨਜੂਰ ਕੀਤ|ନିଷ୍ପତ୍ତି") + r"|\bdecide\b|\bfa[iy]?sla|\bnirnay|\b(?:tay|tai|approve|manzoor|manjoor|manjur) ki", re.I)
_NO_LONGER = re.compile(any_spelling(
    "नहीं रहेग|नहीं रहेंग|राहणार नाह|નહીં રહે|નહિ રહે|રહેશે નહ|থাকবে না|లేకుండా పో|ఇకపై|ಇನ್ನು ಮುಂದೆ|ഇനി|இனி|ਨਹੀਂ ਰਹੇ|ରହିବ ନାହିଁ") + r"|\bnah(?:i|in|ee|een) rahe", re.I)
_IN_CASE = re.compile(rf"\b(?:if|when|once|after|in case|where)\b[^?.]{{0,80}}\b{_ALTER}\b", re.I)     # "what will happen if the price band is revised"


def _asks_change(text: str) -> bool:
    """Whether a question in English is about what SEBI has decided or proposed, and not about the law as it stands."""
    if _NEW_LAW.search(text):
        return True
    if _IN_CASE.search(text):
        return False
    alters = _RULE_ALTERS.search(text) or _WHAT_CHANGES.search(text)
    return bool(alters and not re.search(rf"\b(?:our|their|its|the company's) (?:[\w-]+ ){{0,2}}(?:{_THEIRS}|capital)\b|{_ALTER} (?:in|of|to) (?:the |our |its )?{_THEIRS}\b", text, re.I)
                or _MONTH.search(text) and re.search(rf"\b(?:sebi|board|decision|{_LAWS})\b", text, re.I))


# Of these, the ones that say how much, how long or whether, and never what about.
_MEASURE = {"days", "months", "years", "period", "minimum", "maximum limit shall not exceed", "amount", "change", "compulsory required",
            "condition", "regulation", "per cent", "crore", "lakh", "quarterly"}


# What kind of thing would answer this: a length of time, or an amount, share or number.
_DURATION = re.compile(r"\b(how long|how (?:early|soon|old|often|late)|how many (?:working |calendar )?(?:days|months|years|weeks)|"
                       r"deadline|time ?limit|waiting period|by when|within what time|frequency|duration|gap between)\b", re.I)
_AMOUNT = re.compile(r"\b(how (?:much|many|big|large|small)|what (?:percentage|share|amount|number)|percentage|limit|"
                     r"minimum|maximum|cap|fewest|largest|smallest|lowest|highest|ratio|size)\b", re.I)
_NAME = re.compile(r"\b(who|whom|whose|names?|which (?:bank|person|company|firm|auditor)\w*)\b", re.I)
_WHO = re.compile(r"\W*(?:(?:and|so|tell me|please)\W+)*who(?:se|m|'s)?\b", re.I)     # "who is the largest customer" asks for no amount
_NAME_INDIC = re.compile(BEGINS + "(?:" + any_spelling("कौन|किसने|नाम|नाव|कोण|કોણ|નામ|কে|নাম|யார்|பெயர்|ఎవరు|పేరు|ಯಾರು|ಹೆಸರು|ആര്|പേര്|ਕੌਣ|ਨਾਮ|କିଏ|ନାମ|kaun|naam") + ")" + ENDS, re.I)
_DATE = re.compile(r"\bwhen (?:was|were|did)\b|\b(?:what|which) date\b|\bdate of (?!filing|the issue|issue|opening|closing)\w+", re.I)
_DATE_INDIC = re.compile(any_spelling(r"कब (?:हुई|हुआ|हुए|बनी|बना)|तारीख|कधी (?:झाली|झाला|झाले)|तारखे|तारख|ક્યારે (?:થઈ|થયો|થયું|થયા)|તારીખ|কবে|তারিখ|எப்போது|தேதி|ఎప్పుడు|తేదీ|ಯಾವಾಗ|ದಿನಾಂಕ|"
                         r"എപ്പോൾ|തീയതി|ਕਦੋਂ|ਤਾਰੀਖ|କେବେ|ତାରିଖ|\bkab (?:hui|hua|bani|bana)\b|\btareekh\b"), re.I)
_PLACE = re.compile(r"\bwhere\b|\baddress(?:es)?\b|\b(?:what|which) (?:is the |are the )?(?:city|cities|town|state|states|district|place|places|locations?)\b", re.I)
_PLACE_INDIC = re.compile(rf"{BEGINS}(?:{any_spelling('पत्ता')}|{any_spelling('पता')}{ENDS})|" + any_spelling(r"कहाँ|कुठे|ક્યાં|સરનામું|কোথায়|ঠিকানা|எங்கே|எங்கு|முகவரி|ఎక్కడ|చిరునామా|ಎಲ್ಲಿ|ವಿಳಾಸ|എവിടെ|വിലാസം|ਕਿੱਥੇ|ਪਤਾ|କେଉଁଠି|ଠିକଣା|\bkahan?\b|\bpata\b"), re.I)
_COUNTED = re.compile(r"\b(?:how many|number of|no\. of)\s+(\w+)(?:\s+(\w+))?", re.I)
_STAFF = {"people", "persons", "staff", "workers"}
_HOW_MUCH_INDIC = re.compile(any_spelling(r"कितन|किती|કેટલ|কত|எவ்வள|எத்தனை|ఎంత|ఎన్ని|ಎಷ್ಟ|എത്ര|ਕਿੰਨ|କେତେ|\bkitn"), re.I)
# "Must", "should" and "have to": English says them with words of their own, these languages mostly with an ending
_MUST_INDIC = re.compile(any_spelling(
    r"चाहिए|चाहिये|पड़त|पड़े|पड़न|(?:ना|नी|ने) (?:होगा|होगी|होंगे)|पाहिज|लागतो|लागते|लागतात|लागेल|लागतील|જોઈએ|જોઈશે|પડે|પડશે|উচিত|তে হবে|তে হয়|লাগবে|வேண்டு|வேண்டிய|"
    r"కావాలి|కావాలా|ాలి|ాలా|ಬೇಕ|വേണം|ਚਾਹੀਦ|ਪੈਂਦ|ਪਵੇਗ|ପଡ଼େ|ପଡ଼ିବ|ଉଚିତ")
    + "|(?:" + any_spelling("ണോ|കണം|യണം|റണം|ടണം") + ")" + ENDS + r"|\b(?:chah?iye|chahie|chaiye|pad(?:ta|ti|te|ega|egi|enge)|\w+n[aei] (?:hoga|hogi|honge))\b", re.I)
# "In which newspapers must it appear?" and "how must it be done?" do not ask whether something is needed
_WHICH_INDIC = re.compile(BEGINS + "(?:" + any_spelling(
    r"कौन|किस|किन|कैसे|कोणत|कसे|कशी|कसा|કયા|કઈ|કયો|કયું|કેવી|કોણ|কোন|কীভাবে|কিভাবে|কে|எந்த|எப்படி|யார்|ఎలా|ఎవరు|ಯಾವ(?!ಾಗ)|ಹೇಗೆ|ಯಾರು|ഏത|എങ്ങനെ|ആര്|ਕਿਹੜ|ਕਿਵੇਂ|ਕਿਸ|ਕੌਣ|କେଉଁ|କିପରି|କିଏ|kaun|kis|kin|kaise")
    + "|(?:ఏ|ఏయే)" + ENDS + ")", re.I)
HAS_DURATION = re.compile(r"\b(?:days?|months?|years?|hours?|weeks?|quarter\w*|half.?year\w*)\b", re.I)
HAS_AMOUNT = re.compile(r"per ?cent|%|crore|lakh|₹|\brupees\b|\bhundred\b|\blots?\b|\btimes\b|\bone.(?:third|fourth|half)\b|"
                        r"\b(?:at least|not (?:less|more) than) \w+", re.I)


# "Is it true that general corporate purposes can go up to 20%?" is not about what is true
_LEAD_IN = re.compile(r"^\W*(?:(?:please|pls|kindly|sir|madam|hello|hi)\b\W*)*(?:is it (?:true|correct|right|a fact) that|(?:i|we)(?:'ve| have)? (?:heard|read|was told|were told)(?: that)?|"
                      r"(?:my|our|the) (?:banker|ca|cs|lawyer|friend|consultant|adviser|advisor|auditor) (?:says|said|told (?:me|us))(?: that)?|"
                      r"(?:(?:can|could|will|would) you )?(?:tell|explain to|help) (?:me|us)(?: understand)?(?: (?:if|whether|about))?|(?:i|we) (?:want|would like|need) to (?:know|understand|ask)(?: (?:if|whether|about))?|"
                      r"do you know(?: (?:if|whether))?)\s+(?=\w)", re.I)


# ------------------------------------------------------------------ figures

_ONES = " one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" ")
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBERS = frozenset([*_ONES[1:], *_TENS, *"hundred thousand lakh lakhs crore crores rupees per cent percent".split()])
_MEASURED = re.compile(r"(?<![\w.,])(\d{1,6})(?!\w|[.,]\d)\s*(%|per\s*cent|percent|crores?|lakhs?|years?|months?|days?|times|lots?|directors?|allottees|shareholders)?", re.I)


@functools.lru_cache(maxsize=4096)
def spelled(figure: str) -> str:
    """The words for a number: the regulations say "fifteen per cent." and "twenty five", and mean 15% and 25. "" for
    one that nobody writes out."""
    n = int(figure) if figure.isdecimal() and len(figure) <= 6 else 0
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10 - 2] + (f" {_ONES[n % 10]}" if n % 10 else "")
    if n < 1000:
        return "hundred" if n == 100 else f"{_ONES[n // 100]} hundred" + (f" and {spelled(str(n % 100))}" if n % 100 else "")
    return f"{spelled(str(n // 1000))} thousand" if n % 1000 == 0 and n < 100_000 else ""


def _as_the_law_writes(text: str) -> list[str]:
    """Phrases to look for besides the digits: "15%" is also "fifteen per cent", and "3 years" "three years"."""
    out = []
    for m in _MEASURED.finditer(text):
        words, of = spelled(m[1]), re.sub(r"%|per\s*cent|percent", "per cent", (m[2] or "").lower())
        if words and of:
            out += [f"{words} {of}", f"{m[1]} {of}"]
        if words and (int(m[1]) >= 10 or int(m[1]) > 1 and of and of not in ("years", "months", "days")):
            out.append(words)
    return list(dict.fromkeys(out))


@functools.lru_cache(maxsize=4096)
def _written_out(figure: str) -> re.Pattern | None:
    """The same number in words, and not as a part of another: "five" is not in "twenty five" nor in "five hundred", and
    neither "two hundred" nor "fifty" in "two hundred and fifty"."""
    if not (words := spelled(figure)):
        return None
    n, ones = int(figure), "|".join(_ONES[1:10])
    larger = ["hundred ", "hundred and ", "thousand ", "thousand and "] if n < 100 else []
    before = "".join(f"(?<!{w})" for w in larger + [f"{w}{x}" for w in (_TENS if n < 10 else _ONES[2:10] if n == 100 else []) for x in " -"])
    after = r"(?![ -](?:hundred|thousand)\b)" if n < 100 else rf"(?! (?:and )?(?:{'|'.join([*_ONES[1:], *_TENS])})\b(?! (?:hundred|thousand)))" if n % 100 == 0 else ""
    if 20 <= n < 100 and n % 10 == 0:
        after += rf"(?![ -](?:{ones})\b)"
    return re.compile(rf"(?<!\w){before}{words.replace(' ', '[ -]+')}(?!\w){after}")


# ------------------------------------------------------------------ "What is a …?"

_WHAT_IS = re.compile(
    r"^\W*(?:(?:so|and|please|kindly|can you|could you|tell me|explain)\W+)*(?:what(?:'s|\s+is|\s+are|\s+does|\s+do)?|who(?:'s|\s+is|\s+are)|define|definition\s+of|"
    r"(?:the\s+)?meaning\s+of|explain|full\s+form\s+of)\s+(?:is\s+|are\s+)?(?:meant\s+by\s+|understood\s+by\s+|the\s+(?:meaning|definition|full\s+form)\s+of\s+)?"
    r"(?:the\s+term\s+)?(?:an?\s+|the\s+)?(?P<term>[^?.!,;:]{2,70}?)(?:\s+(?:means?|stands?\s+for|called))?(?:\s+(?:in|for|under)\s+(?:an?\s+|the\s+)?"
    r"(?:sme\s+)?(?:ipo|public\s+issue|icdr|sebi)(?:\s+regulations?)?)?\W*$", re.I)
_MEANING_LAST = re.compile(r"^\W*(?P<term>[^?.!,;:]{2,60}?)\s+(?:full\s+form|meaning|definition|means(?:\s+what)?|(?:stands?|short)\s+for(?:\s+what)?)\W*$", re.I)
_WHAT_IS_INDIC = re.compile(BEGINS + "(?:" + any_spelling(
    r"क्या|मतलब|अर्थ|परिभाषा|किसे|कौन|यानी|काय|म्हणजे|व्याख्या|कोण|શું|એટલે|અર્થ|વ્યાખ્યા|કોણ|কী|কি|মানে|অর্থ|সংজ্ঞা|কাকে|কে|কারা|என்ன|என்றால்|அர்த்தம்|பொருள்|வரையறை|யார்|"
    r"ఏమిటి|అంటే|అర్థం|నిర్వచనం|ఎవరు|ಏನು|ಎಂದರೆ|ಎಂದರೇನು|ಅರ್ಥ|ವ್ಯಾಖ್ಯಾನ|ಯಾರು|എന്താണ്|എന്ത്|എന്നാൽ|അർത്ഥം|നിർവചനം|ആരാണ്|ആര്|ਕੀ|ਮਤਲਬ|ਅਰਥ|ਪਰਿਭਾਸ਼ਾ|ਕੌਣ|ਕਿਸਨੂੰ|"
    r"କଣ|କ'ଣ|ମାନେ|ଅର୍ଥ|ସଂଜ୍ଞା|କିଏ|kya|matlab|arth|meaning|kaun|kise") + ")" + ENDS, re.I)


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
    for w, n in sorted(counts.items()):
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
    law: str = ""                                       # one of the laws held here, when the question names it
    subject: str = ""                                   # the question without the name of that law
    asks_change: bool = False                           # about proposals or decisions, not today's law
    perhaps_change: bool = False                        # so it is if one of the decided changes fits it
    paper: bool = False                                 # about what SEBI's consultation paper says, not what was decided on it
    expects: str = ""                                   # "duration", "amount", "name", "date", "place", or nothing in particular
    counted: tuple[str, ...] = ()                       # "how many directors" -> ("directors",)
    asked: str = ""                                     # as it was typed, when ``text`` has its slips mended
    means: tuple[str, ...] = ()                         # "what is a DRHP?" -> ways of writing the term whose meaning is asked
    defines: bool = False                               # it asks for the meaning; "promoter group" or "who is the promoter?" may not
    also: dict[tuple[str, ...], list[tuple[str, ...]]] = field(default_factory=dict)    # what these documents write for one of the ``units``
    figures: list[str] = field(default_factory=list)    # its numbers as the law writes them: "fifteen per cent"
    must: bool = False                                  # it asks what has to be done, in a language that says so with an ending

    @property
    def own_words(self) -> list[str]:
        """The content words the person actually used, without the synonyms added for searching."""
        if self.language != "en":
            return self.words
        words = tokens(self.subject or self.text)
        if "employees" in self.counted:                 # "how many people work for you" asks for employees, not for work
            words = ["employees" if w in _STAFF else w for w in words if w not in ("work", "works", "working", "employ", "employed", "payroll")]
        return [w for w in dict.fromkeys(words) if w not in _STOP and len(w) > 1]

    @property
    def units(self) -> list[tuple[str, ...]]:
        """The things asked about. A word in English; a whole glossary concept otherwise, so that
        राजस्व stands for "revenue from operations" and not for three separate words."""
        if self.language == "en":
            return [(w,) for w in self.own_words]
        out = [tuple(w for w in tokens(g) if w not in _STOP) for g in self.gloss]
        return [u for u in dict.fromkeys(out) if u] + [(w,) for w in self.unknown]

    def present(self, unit: tuple[str, ...], body: str) -> bool:
        """Does folded text speak of this thing, in the question's words or in those of the document?"""
        return present(unit, body) or any(present(other, body) for other in self.also.get(unit, ()))

    def learn(self, pairs) -> tuple[list[str], list[str]]:
        """Take in the abbreviations that the documents explain: ("ebo", "exclusive brand outlets"). Returns the short
        forms of what the question spells out, and the full words of what it abbreviates, to search for as well."""
        asked = [w for w in tokens(self.text) if w not in _STOP]
        shorts, longs = [], []
        for short, long in pairs:
            full = tuple(w for w in tokens(long) if w not in _STOP)
            if short in _STOP or len(full) < 2:
                continue
            if short in asked or short + "s" in asked:
                longs += full
                meant = [(u, full) for u in self.units if u[0] in (short, short + "s")]
            elif any(all(_kin(a, b) for a, b in zip(full, asked[i:])) for i in range(len(asked) - len(full) + 1)):
                shorts.append(short)
                meant = [(u, (short,)) for u in self.units if any(_kin(u[0], w) for w in full)]
            else:
                continue
            for unit, other in meant:
                if other not in self.also.setdefault(unit, []):
                    self.also[unit].append(other)
        return list(dict.fromkeys(shorts)), list(dict.fromkeys(longs))

    @property
    def specific(self) -> bool:
        return any(c not in _GENERIC for c in self.concepts)

    @property
    def daily(self) -> bool:
        """About a home loan, the insurance of a car: an everyday subject, and nothing that only a public issue has."""
        return bool(_everyday() & set(self.concepts)) and all(c in _everyday() or c in _GENERIC or c in _DAILY for c in self.concepts)

    @property
    def subjects(self) -> list[tuple[str, ...]]:
        """``units`` without those that only measure: of "is a newspaper advertisement compulsory", the first two."""
        measures = {tuple(w for w in tokens(m) if w not in _STOP) for m in _MEASURE}
        return [u for u in self.units if u not in measures]


# ------------------------------------------------------------------ glossary

@functools.lru_cache(maxsize=1)
def glossary() -> list[dict]:
    return json.loads((_DATA / "glossary.json").read_text("utf-8"))["terms"]


@functools.lru_cache(maxsize=1)
def _new_rules() -> re.Pattern:
    """"New rules" in ten languages, but not the rules for a new company."""
    rules = next(t for t in glossary() if t["en"] == "regulation")
    stems = "|".join(w for stems in rules.values() if isinstance(stems, list) for w in stems)
    return re.compile(BEGINS + "(?:" + any_spelling("नए|नये|नवीन|नवे|નવા|নতুন|புதிய|కొత్త|ಹೊಸ|പുതിയ|ਨਵੇਂ|ନୂଆ|ନୂତନ|naye|nae|naya") + r")\s+(?:"
                      + any_spelling(stems) + "|rules?|norms|regulations?|framework)", re.I)


@functools.lru_cache(maxsize=1)
def _everyday() -> frozenset[str]:
    """Subjects no securities law is about: they help to search a company's own files."""
    return frozenset(t["en"] for t in glossary() if t.get("everyday"))


@functools.lru_cache(maxsize=1)
def _either() -> dict[tuple[str, ...], list[list[str]]]:
    """Terms that have two names, as ``units`` has them: a paper that speaks of a lease need not speak of rent too."""
    return {tuple(w for w in tokens(t["en"]) if w not in _STOP): [[w for w in tokens(x) if w not in _STOP] for x in t["either"]]
            for t in glossary() if "either" in t}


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
    small = words[i] in _STOP_INDIC                     # ছাড়া, "without", is no discount (ছাড়), nor फिर, "again", a fee (फी)
    for stems, en in table.get(words[i][:2], []):
        if i + len(stems) <= len(words) and not (small and len(stems) == 1) and all(_stem(words[i + k], s, k == len(stems) - 1)
                                                for k, s in enumerate(stems)):
            return len(stems), en
    return None


_GLUED = tuple(one_spelling(e) for e in ("बद्दल", "विषयी", "संबंधी", "बाबत", "साठी", "मध्ये", "मधील", "मधून", "नुसार", "प्रमाणे", "पर्यंत", "पासून", "शिवाय", "बरोबर", "कडून", "वरील", "मुळे"))


def _stem(word: str, stem: str, last: bool) -> bool:
    if word == stem:
        return True
    if "\u0900" <= word[0] < "\u0980":                   # Marathi writes "about", "for" and "in" into the word: अंडररायटिंगबद्दल
        word = next((word[:-len(e)] for e in _GLUED if word.endswith(e) and len(word) - len(e) >= len(stem)), word)
    if word.isascii():                                  # Hindi in Latin letters: "banate" (makes) is not "ban"
        return len(stem) >= 4 and word.startswith(stem) and len(word) - len(stem) <= 3
    # Inflections are suffixes: प्रमोटर -> प्रमोटरों. A short stem must not swallow a long, different word. The southern
    # languages put whole phrases into the ending: ನ್ಯಾಯಾಲಯದಲ್ಲಿರುವ is "that is in the court".
    southern = 0x0B80 <= ord(word[0]) < 0x0D80
    return word.startswith(stem) and len(word) - len(stem) <= (3 if len(stem) < 4 else 12 if southern and len(stem) > 4 else 6)


# ------------------------------------------------------------------ recognising borrowed words by sound

_BASE = {0x0980, 0x0A00, 0x0A80, 0x0B00, 0x0B80, 0x0C00, 0x0C80, 0x0D00, 0x0900}
# Offsets within every Brahmic Unicode block line up, so one table reads nine scripts. Words arrive in ``one_spelling``:
# no long I or U, no dots under letters, a nasal before a consonant as 0x02.
_CONS = {0x15: "k", 0x16: "k", 0x17: "g", 0x18: "g", 0x1A: "c", 0x1B: "c", 0x1C: "j", 0x1D: "j", 0x1E: "n", 0x1F: "t", 0x20: "t", 0x21: "d",
         0x22: "d", 0x23: "n", 0x24: "t", 0x25: "t", 0x26: "d", 0x27: "d", 0x28: "n", 0x29: "n", 0x2A: "p", 0x2B: "f", 0x2C: "b", 0x2D: "b",
         0x2E: "n", 0x30: "r", 0x31: "r", 0x32: "l", 0x33: "l", 0x34: "l", 0x35: "v", 0x36: "s", 0x37: "s", 0x38: "s"}
_SIGNS = {0x3E: "a", 0x3F: "i", 0x41: "u", 0x43: "ri", 0x46: "e", 0x47: "e", 0x48: "ai", 0x4A: "o", 0x4B: "o", 0x4C: "au", 0x57: "au"}
_VOWELS = {0x05: "a", 0x06: "a", 0x07: "i", 0x09: "u", 0x0E: "e", 0x0F: "e", 0x10: "ai", 0x12: "o", 0x13: "o", 0x14: "au"}
_LATIN = [(re.compile(a), b) for a, b in (
    ("[ts]ion", "s*n"), ("ti(?=al)", "si"), ("ture", "C*r"), ("ight", "it"), ("^gu(?=[aei])", "g"), ("machin", "masin"),
    ("^(anchor|chem|mechan|scheme|techn)", lambda m: m[0].replace("ch", "k")),
    ("o[wu](?![aeiou])", "ou"), ("aw(?!a)", "au"), ("ew(?!a[rlt])", "eu"), ("wr", "r"), ("ph", "f"), ("sch", "sk"), ("sh", "s"), ("ch", "C"), ("ck", "k"),
    ("([kgtdbj])h", r"\1"), ("qu", "kv"), ("x", "ks"), ("z", "j"), ("w", "v"), ("q", "k"), ("c(?=[eiy])", "s"), ("g(?=[eiy])", "j"), ("c", "k"), ("C", "c"))]
_HARD = str.maketrans("gdbjcs", "ktpsss")               # Tamil writes K and G, T and D, P and B, S, CH and J alike


def _everywhere(*places: int) -> str:
    """The same letters in each of the nine scripts, as alternatives of a pattern."""
    return "|".join("".join(chr(b + x) for x in places) for b in sorted(_BASE))


_YAA = re.compile(f"(?:{_everywhere(0x4D, 0x2F)})(?={_everywhere(0x3E)})")                   # ব্যাংক is "bank"
_GZ = re.compile(_everywhere(0x17, 0x4D, 0x1C) + "|" + _everywhere(0x17, 0x4D, 0x1D))       # एग्जीक्यूटिव is "executive"
_Z = re.compile(_everywhere(0x1C) + "|" + _everywhere(0x1D))                                  # बिज़नेस, રિઝર્વ
# Letters that stand for another sound together: Tamil F and AU, Malayalam T, NT and ND, W in Bengali.
_JOINED = [("ஃப", "\u092b"), ("ஃ", ""), ("வுண", "ௌண"), ("ര്ര", "ട"), ("ന്ര", "ന്ട"), ("ംട", "ംഡ"), ("ওযা", "\u09b5া")]


def _syllables(word: str, hard: bool = False) -> list[list[str]]:
    """A word as consonants, each with the vowels that follow it; the first has the vowels it begins with. "~" is the vowel
    an Indian letter has when none is written: बोर्ड is [["", ""], ["b", "o"], ["r", ""], ["d", ""]]. A consonant that comes
    twice counts once, "|" between its vowels. The third is which of M and N it was, if that can be told. ``hard`` is for
    comparing with Tamil."""
    out = [["", "", ""]]

    def add(c: str, vowel: str, nasal: str = "") -> None:
        c = c.translate(_HARD) if hard else c
        if c == out[-1][0]:
            out[-1][1] += ("|" if out[-1][1].strip("|") and out[-1][1][-1] != "|" else "") + vowel
        else:
            out.append([c, vowel, nasal])
    if not word.isascii():
        for old, new in _JOINED:
            word = word.replace(old, new)
        word = _YAA.sub("", word)
        for i, ch in enumerate(word):
            base = ord(ch) & ~0x7F
            at = ord(ch) - base
            if base not in _BASE:
                continue
            if at in (0x02, 0x19):                      # a nasal; at the end of a word NG, as in লিস্টিং
                add("n", "", "?")
                if i == len(word) - 1 and (at == 0x19 or base in (0x0980, 0x0B00)):
                    add("g", "")
            elif c := _CONS.get(at, ""):
                add(c, "~", "m" if at == 0x2E else c)
            elif at in (0x2F, 0x5F):                    # Y and H are no consonants here, nor in an English word
                out[-1][1] += "i~"
            elif at == 0x39:
                out[-1][1] += "~"
            elif at in _SIGNS:
                out[-1][1] = out[-1][1].removesuffix("~") + _SIGNS[at]
            elif at in _VOWELS:
                out[-1][1] = out[-1][1].removesuffix("~") + _VOWELS[at]
            elif at == 0x4D:
                out[-1][1] = out[-1][1].removesuffix("~")
        out[-1][1] = out[-1][1].removesuffix("~")
        return out
    s = word.lower()
    for a, b in _LATIN:
        s = a.sub(b, s)
    for ch in s:
        if ch in "aeiouy*":
            out[-1][1] += ch
        elif ch.isalpha() and ch != "h":
            add(ch.replace("m", "n"), "", ch)
    if len(out) > 2 and out[-1][1] == "e" and len(out[-2][1]) == 1:      # "scale", "price": the silent E makes the vowel long
        out[-2][1] = out[-2][1].upper()
    return out


def sound(word: str, hard: bool = False) -> str:
    """Consonant skeleton. प्रॉफिट and "profit" both give "prft"."""
    return "".join(c for c, *_ in _syllables(word, hard))


# How the vowels of an English word are written in India: what is said, not what is spelt. Capitals are long.
_WRITTEN = {"a": "a e ai o", "e": "e i ai", "i": "i ai e", "o": "o a u au", "u": "u a iu i o", "y": "i ai", "*": "a o",
            "A": "e ai", "E": "i e", "I": "ai i", "O": "o", "U": "u iu", "Y": "ai",
            "ai": "e ai i", "ay": "e ai", "ei": "i e ai", "ey": "i e", "ea": "i e a ia ie", "ee": "i", "ie": "i e ai ia ie", "ia": "ia i ie ai aia",
            "io": "io ia i ai ie", "iu": "iu ia ie i", "oa": "o", "oo": "u o", "ou": "au a u o", "oi": "oi ai", "oy": "oi ai", "au": "o a au",
            "eu": "iu u", "ue": "u iu", "ui": "i u ai", "ua": "ua a iue ue", "uo": "o ua", "ye": "i ie", "ya": "ia", "yea": "i ia ie", "iou": "ia i",
            "eou": "ia i"}


def _unlike(indian: str, english: str, place: int, southern: bool, r: bool = False) -> float:
    """How badly the vowels after a consonant disagree, 0 to 1. ``place`` is 0 before the first consonant, 1 after it and
    -1 at the end of the word; ``r`` says that an R follows."""
    if "|" in indian or "|" in english:
        a, b = ([x for x in v.split("|") if x.strip("~")] if indian.count("|") != english.count("|") else v.split("|") for v in (indian, english))
        return max((_unlike(x, y, 2, southern) for x, y in zip(a, b)), default=0.0) if len(a) == len(b) else 1.0
    said = re.sub("i+", "i", indian.replace("i~", "i").replace("~i", "i"))
    ways = _WRITTEN.get(english, english).split()
    if place == -1 and english in ("", "e"):            # a silent E; బోర్డు, "board", ends in a vowel in the south
        return 0.0 if said in ("", "~") or said == "u" and southern or said == "e" and english else 0.7
    if said in ways or not said and not english or r and english == "e" and said == "a":            # সার্ভিস, ম্যানেজার
        return 0.0
    if said == "~":                                     # nothing written: a short vowel, or none where the letter is not the first
        return 0.1 if len(english) == 1 else 0.5 if english or southern or place == 1 else 0.05
    if not said or not english:
        return 0.3 if southern and said in ("i", "u") else 0.7              # புரோக்கர், "broker"
    first = re.match("ai|au|.", plain := said.replace("~", ""))
    return 0.0 if plain in ways else 0.3 if place and first and any(first[0] == re.match("ai|au|.", w)[0] for w in ways) else 1.0


# What nouns end in when they are declined, to find बोर्ड in बोर्डात and ব্যাংক in ব্যাংকের; also the English plural (डायरेक्टर्स).
_CASES = {base: sorted((one_spelling(w) for w in f"{words} {chr(base + 0x4D)}{chr(base + 0x38)}".split()), key=len, reverse=True) for base, words in {
    0x0900: "ों ें ो ियों ियाँ ा ाच ाचा ाची ाचे ाच्या चा ची चे च्या ला ाला ने ाने ना ांना नी ांनी त ात वर ावर मध्ये ामध्ये साठी ासाठी कडून ाकडून तील ातील ांचा ांची ांचे ांच्या",
    0x0980: "ের র ে কে তে য় ায় রা েরা দের েদের টি টা টির টার গুলি গুলো গুলির গুলোর",
    0x0A00: "ਾਂ ੀਆਂ ਾ ੇ ੋਂ", 0x0A80: "ના ની નું નો ને માં માંથી થી એ ે ો ોના ોની ોનું ોનો ોને ોમાં પર માટે",
    0x0B00: "ର ରେ ରୁ କୁ ଙ୍କ ଙ୍କର ଙ୍କୁ ଗୁଡ଼ିକ ଗୁଡ଼ିକର ମାନେ ମାନଙ୍କ ମାନଙ୍କର ଟି ଟିର ଏ େ",
    0x0B80: "கள் களை களின் களுக்கு களில் ை ின் ில் ுக்கு க்கு ால் ுடன் ுக்கான ுடைய ிடம் ாக",
    0x0C00: "లు ల లకు లను లో లోని లలో కు కి ను ని తో గా కోసం ుల ులు ులకు ులను ులో",
    0x0C80: "ಗಳು ಗಳ ಗಳನ್ನು ಗಳಿಗೆ ಗಳಲ್ಲಿ ನ ನಲ್ಲಿ ಗೆ ಯ ಅನ್ನು ನ್ನು ದ ಿನ ಿಗೆ ಿನಲ್ಲಿ ರು ರ ರಿಗೆ",
    0x0D00: "ുകൾ ുകളുടെ ുകളിൽ കൾ കളുടെ ുടെ യുടെ ിന്റെ ിൽ യിൽ ിന് യ്ക്ക് ക്ക് മാർ മാരുടെ മാർക്ക് ും ിനെ യെ ോട്"}.items()}


def _declined(word: str) -> list[str]:
    """The word, and what is left of it without the endings it can have."""
    ends = _CASES.get(ord(word[0]) & ~0x7F, ()) if word else ()
    return list(dict.fromkeys([word, *(word[:-len(e)] for e in ends if word.endswith(e) and len(word) - len(e) >= 3)]))


def _spelt(word: str) -> list[str]:
    """The word, and with letters taken for what else they can stand for: a Z that English writes S, X as GZ, V in Bengali
    and Odia, which have no letter for it, and D and T after N in Malayalam."""
    out = [word]
    out += [x for w in out for x in (w.replace("ভ", "\u09b5"), w.replace("ଭ", "\u0b35"), w.replace("ବ", "\u0b35"),
                                     w.replace("ന്ര", "ംഡ"), w.replace("ംട", "ന്ട")) if x != w]
    out += [re.sub(_Z, lambda m: chr((ord(m[0]) & ~0x7F) + 0x38), _GZ.sub(lambda m: "".join(chr((ord(m[0][0]) & ~0x7F) + x) for x in (0x15, 0x4D, 0x1C)), w))
            for w in out if _Z.search(w)]
    return out


def by_sound(word: str, vocabulary: dict[str, list[str]]) -> list[str]:
    """The English words that an Indian script spells out: बोर्ड is "board". The consonants must be the same and the vowels
    alike: मौसम, the weather, is no "omission", and पुलिस no "place"."""
    southern = any(0x0B80 <= ord(c) < 0x0D80 for c in word)
    tamil = any(0x0B80 <= ord(c) < 0x0C00 for c in word)
    for n_end, stem in enumerate(_declined(word)):
        found = []
        for n_spelt, spelt in enumerate(_spelt(stem)):
            said = _syllables(spelt, tamil)
            if len(said) - 1 + bool(said[0][1]) < 3:    # too short to tell: रात, the night, sounds like "route"
                continue
            key = "".join(c for c, *_ in said)
            for n, w in enumerate(vocabulary.get("ta:" + key if tamil else key, ())):
                other = _syllables(w, tamil)
                if len(other) != len(said):             # it is there for its singular
                    other = _syllables(w.removesuffix("s"), tamil)
                if len(other) != len(said) or bool(other[0][1]) != bool(said[0][1]) or any({a[2], b[2]} == {"m", "n"} for a, b in zip(said, other)):
                    continue
                off = [_unlike(a[1], b[1], -1 if i == len(said) - 1 else i, southern, key[i:i + 1] == "r") for i, (a, b) in enumerate(zip(said, other))]
                if n_end:
                    off.pop()
                score = sum(off) / (len(off) - (not said[0][1]) or 1) + 0.05 * bool(n_spelt)
                if score <= _ALIKE:
                    found.append((score, n, w))
        if found:
            return [w for _, _, w in sorted(found)[:2]]
    return []


_ALIKE = 0.18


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
              asks_change=_asks_change(text), perhaps_change=bool(_PERHAPS.search(text) and not re.search(r"\b(?:our|my)\b", text, re.I)), asked=asked if asked != text.strip() else "")
    q.law, q.subject = titled(q.text)
    q.subject = _LEAD_IN.sub("", q.subject)
    if _PAPER.search(q.subject):
        rest = _PAPER_SAYS.sub(" ", _PAPER.sub(" ", q.subject))
        q.paper, q.asks_change, q.subject = True, True, rest if set(tokens(rest)) - _STOP else q.subject
    words = tokens(q.subject if lang == "en" else text)
    gloss: list[str] = []
    if lang == "en":
        q.expects = "duration" if _DURATION.search(text) else "name" if _WHO.match(text) else "amount" if _AMOUNT.search(text) else \
            "name" if _NAME.search(text) else "date" if _DATE.search(text) else "place" if _PLACE.search(text) else ""
        if m := _COUNTED.search(text):
            q.counted = tuple(w.lower() for w in m.groups() if w and len(w) > 3 and w.lower() not in _STOP)
            if _STAFF & set(q.counted) and ({"staff", "workers"} & set(q.counted) or re.search(r"\b(?:work|employ|payroll)", text, re.I)):
                q.counted = ("employees",)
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
        q.figures = _as_the_law_writes(without(q.subject))
        q.english = text.strip()
        term = " ".join(tokens(m["term"] if (m := _WHAT_IS.match(text) or _MEANING_LAST.match(text)) else text))
        q.means, q.defines = (term, SYNONYMS[term]) if term in SYNONYMS else (term,), bool(m) and not _DEFINITE.match(text)
        if q.words and any(w in SYNONYMS for w in words):
            q.english += " (" + " ".join(dict.fromkeys(SYNONYMS[w] for w in words if w in SYNONYMS)) + ")"
        return q

    table = _phrases(lang)
    digits = in_digits(text)                            # पंद्रह प्रतिशत, pandrah percent
    words, shares = tokens(digits), set(re.findall(r"(\d+) ?%", fold(digits)))
    q.must = bool(_MUST_INDIC.search(text)) and not _WHICH_INDIC.search(text)
    i, how_many = 0, False
    while i < len(words):
        w = words[i]
        how_many = how_many or bool(_HOW_MUCH_INDIC.match(w))
        got = _match(words, i, table)
        if got:
            n, en = got
            if how_many and not q.counted and en not in _GENERIC:       # "how many per cent" counts nothing
                q.counted = tuple(x for x in tokens(en) if len(x) > 3)[:2]
            q.concepts.append(en)
            gloss.append(en)
            q.native += words[i:i + n]
            i += n
            continue
        i += 1
        if w in _STOP_INDIC or (lang == "hi-Latn" and w in _STOP_LATN) or w.isdigit() or len(w) < 2:
            if w.isdigit():
                gloss.append(f"{w} per cent" if w in shares else w)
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
    changing = {"change", "proposed"} & set(q.concepts) or _CHANGING_INDIC.search(text)
    if changing and ("regulation" in q.concepts or _YEAR_AHEAD.search(text)) or _new_rules().search(text):
        q.asks_change = True
    elif not _AS_IT_IS.search(text):
        ruled, sebi = "regulation" in q.concepts or re.search(rf"\b{_LAWS}\b", text, re.I), "SEBI Board" in q.concepts or re.search(r"\bsebi\b", text, re.I)
        q.perhaps_change = bool(ruled and _ALTERS & set(q.concepts) or sebi and _DECIDED.search(text) or _NO_LONGER.search(text))
    if _HOW_MUCH_INDIC.search(text):
        q.expects = "duration" if {"days", "months", "years", "period"} & set(q.concepts) else "amount"
    elif _NAME_INDIC.search(text):
        q.expects = "name"
    elif _DATE_INDIC.search(text):
        q.expects = "date"
    elif _PLACE_INDIC.search(text):
        q.expects = "place"
    q.words = [w for w in dict.fromkeys(tokens(q.english)) if w not in _STOP]
    q.figures = _as_the_law_writes(without(q.english))
    q.native = list(dict.fromkeys(q.native))
    if gloss and not q.unknown and not q.counted:
        q.means, q.defines = (q.english,), bool(_WHAT_IS_INDIC.search(text)) and q.expects != "name"
    return q


# What a word can end in and still be the same word. The shorter the stem, the fewer the endings: a "part" is not a
# "party", a "debt" not a "debtor" and a "sector" not a "section", though they begin alike.
_AFTER_THREE = frozenset(["", *"e s es d ed ing ings er ers al als able ation ment ments".split()])
_AFTER_FOUR = _AFTER_THREE | set("y ies ied ible ability ibility ication ications icant icants".split())
_ENDINGS = _AFTER_FOUR | set("""r rs or ors en ion ions tion tions ations ial ance ances ence ences ancy ency ant ants ent ents ity ities ive ives ly
ness ship ships ure ures ise ize ised ized ising izing isation ization ered ering ration rations ry""".split())


@functools.lru_cache(maxsize=200_000)
def _kin(a: str, b: str) -> bool:
    """The same word with another ending: "renewal" and "renew", but not "France" and "franchise" or "plan" and "plant"."""
    if a == b:
        return True
    shared = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    for n in range(shared, max(2, shared - 4), -1):
        ends = _ENDINGS if n > 4 else _AFTER_FOUR if n == 4 and len(a) > 4 < len(b) else _AFTER_THREE
        if all(w[n:] in ends or (w[n:n + 1] == w[n - 1] and w[n + 1:] in ends) for w in (a, b)):     # planned, allotted
            return True
    return False


@functools.lru_cache(maxsize=4096)
def _begins(word: str) -> re.Pattern:
    if word.isascii():                  # its first four letters, or a word of the first three: payment, pay
        return re.compile(rf"(?<!\w){word[:3]}(?:{word[3:4]}\w*)?(?!\w)" if len(word) > 3 else rf"(?<!\w){word}\w*")
    return re.compile(rf"(?<!\w){re.escape(word if len(word) <= 4 else word[:max(4, len(word) - 2)])}")


def _has(word: str, body: str) -> bool:
    if word.isdecimal() and (said := _written_out(word)) and said.search(body):
        return True
    found = _begins(word).finditer(body)
    return any(_kin(word, m.group()) for m in found) if word.isascii() else next(found, None) is not None


def _most(words: list[str] | tuple[str, ...], body: str) -> bool:
    return bool(words) and sum(_has(w, body) for w in words) >= 0.6 * len(words)


def present(word: str | tuple[str, ...], body: str) -> bool:
    """Does folded text contain this word or concept, an inflection of it, or what the law calls it?

    Most of a phrase must be there. Finding "tax" is not finding "earnings before interest,
    depreciation and tax"."""
    if isinstance(word, tuple):
        if word in _either():
            return any(_most(x, body) for x in _either()[word])
        if len(word) > 1:
            return _most(word, body)
        word = word[0]
    return _has(word, body) or any(_most([w for w in tokens(x) if w not in _STOP], body) for x in SYNONYMS.get(word, "").split(" / "))


def expand_to(words: list[str], lang: str) -> list[str]:
    """English keywords -> stems in another language, to search documents written in it."""
    have = set(words)
    out: list[str] = []
    for term in glossary():
        key = [w for w in tokens(term["en"]) if w not in _STOP]
        if key and sum(w in have for w in key) >= max(1, (len(key) + 1) // 2) and key[0] in have:
            out += term.get(lang, [])
    return list(dict.fromkeys(out))
