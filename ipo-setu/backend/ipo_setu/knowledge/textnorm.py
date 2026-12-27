"""Text normalisation and language identification for Indian filings.

Everything here is deterministic and dependency-free. It exists because the obvious
approach quietly fails on Indian documents:

* ``\\w`` tokenisers split Devanagari and Gujarati words at every vowel sign.
* Figures arrive as 12,34,567 / १२,३४,५६७ / ૧૨,૩૪,૫૬૭ — the same number three ways.
* "Rs.", "INR", "₹", "रु." and "રૂ." are one currency.
* Older Hindi and Gujarati PDFs use pre-Unicode fonts (Kruti Dev, LMG Arun). Their text layer
  *looks* populated but reads as Latin gibberish, so it must be recognised and re-read by OCR.
"""
from __future__ import annotations

import re
import unicodedata

# ------------------------------------------------------------------ scripts

# (first code point, last code point, script). The nine scheduled-language scripts that turn
# up in Indian company records; Latin is handled separately.
_BLOCKS = [
    (0x0900, 0x097F, "Deva"), (0xA8E0, 0xA8FF, "Deva"), (0x0980, 0x09FF, "Beng"),
    (0x0A00, 0x0A7F, "Guru"), (0x0A80, 0x0AFF, "Gujr"), (0x0B00, 0x0B7F, "Orya"),
    (0x0B80, 0x0BFF, "Taml"), (0x0C00, 0x0C7F, "Telu"), (0x0C80, 0x0CFF, "Knda"),
    (0x0D00, 0x0D7F, "Mlym"), (0x0600, 0x06FF, "Arab"),
]
_SCRIPT_LANG = {"Beng": "bn", "Guru": "pa", "Gujr": "gu", "Orya": "or", "Taml": "ta",
                "Telu": "te", "Knda": "kn", "Mlym": "ml", "Arab": "ur"}
LANGUAGE_NAMES = {
    "en": "English", "hi": "Hindi", "mr": "Marathi", "gu": "Gujarati", "bn": "Bengali",
    "ta": "Tamil", "te": "Telugu", "kn": "Kannada", "ml": "Malayalam", "pa": "Punjabi",
    "or": "Odia", "ur": "Urdu", "hi-Latn": "Hindi in Latin letters",
}

# Marathi and Hindi share a script; these function words separate them reliably.
_MARATHI = {"आहे", "आहेत", "आणि", "नाही", "होते", "केले", "केली", "यांनी", "मध्ये", "असून", "च्या", "झाली",
            "झाले", "करणे", "किंवा", "त्या", "सदर", "यांच्या", "कंपनीच्या", "साठी"}
_HINDI = {"है", "हैं", "और", "के", "की", "का", "में", "से", "को", "नहीं", "यह", "था", "थी", "द्वारा", "लिए",
          "किया", "गया", "कि", "पर", "एवं", "तथा", "क्या", "हो"}

# Hinglish: Hindi typed in Latin letters. Only words that are not also English.
_HINGLISH = {
    "hai", "hain", "kya", "kaise", "kitna", "kitne", "kitni", "chahiye", "nahi", "nahin", "karna",
    "karne", "ke", "ki", "ka", "ko", "se", "mein", "hum", "hamari", "hamara", "humari", "kaun", "kab",
    "kahan", "kyun", "kyu", "liye", "aur", "agar", "lagta", "lagega", "milega", "hona", "hoga", "hogi",
    "wala", "wale", "zaroori", "zaruri", "paisa", "paise", "matlab", "batao", "sakte", "sakta", "sakti",
    "kitney", "dena", "lena", "kaunsa", "kaunse", "jaruri", "karein", "kare", "raha", "rahi", "abhi",
    "kaunsi", "kis", "kise", "kisko", "kiske", "kiska", "kiski", "kisi", "kiya", "karke", "karta", "karti", "karte", "karega",
    "karenge", "rahega", "rahegi", "rahenge", "honi", "hote", "hoti", "hota", "hue", "hui", "chahie", "chahte", "deni", "dene",
    "deta", "dete", "lene", "leni", "mera", "meri", "hamare", "apna", "apni", "apne", "uska", "uske", "unka", "unke", "iska",
    "iske", "iski", "kyon", "pehle", "baad", "tak", "saal", "mahine", "lekin", "yeh", "woh", "bhi", "bataiye", "samjhao", "jaise",
    "naye", "naya", "nayi", "niyam", "naam", "purana", "purani", "purane", "badlenge", "badlega", "badal", "kharid", "khareed", "paison",
    "jaye", "jaaye", "jayega", "jayegi", "jaana", "jata", "jati", "jate", "koi", "kuch", "zyada", "jyada", "sirf", "gaya", "gayi", "gaye", "milta", "milti",
    "kam", "kewal", "keval", "ek", "aap", "aapka", "aapki", "aapke", "aapko", "mujhe", "hume", "humein", "hamein", "isliye", "kyunki", "phir", "sabhi", "bina",
    "poora", "poori", "itna", "jitna", "bahut", "thoda", "diya", "liya", "rakhna", "rakhne", "rakhni", "rakhe", "rakhein", "rakhega", "hone", "upar", "neeche",
    "jiska", "jiske", "jiski", "jisme", "isme", "usme", "karni", "denge", "dega", "degi", "lenge", "honge", "hongi", "lagbhag", "taaki", "tabhi", "wapas",
    "padta", "padti", "padte", "padega", "padegi", "lagte", "lagti", "banta", "banna", "banne", "bante", "karo", "karun", "karwana", "yahan", "wahan",
}


def script_of(ch: str) -> str | None:
    cp = ord(ch)
    if cp < 0x0600:
        return "Latn" if ch.isalpha() else None
    for a, b, s in _BLOCKS:
        if a <= cp <= b:
            return s
    return None


def scripts(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for ch in text:
        s = script_of(ch)
        if s:
            out[s] = out.get(s, 0) + 1
    return out


def language(text: str) -> str:
    """Best guess at the language of a passage or a question. Never raises; 'en' when unsure."""
    sample = text[:6000]
    counts = scripts(sample)
    if not counts:
        return "en"
    top = max(counts, key=counts.get)
    total = sum(counts.values())
    # A Hindi certificate is full of Latin names and codes; a third of the letters is enough.
    for s, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        if s != "Latn" and n / total >= 0.3:
            top = s
            break
    if top == "Deva":
        words = set(re.findall(r"[\u0900-\u097F]+", sample))
        return "mr" if len(words & _MARATHI) > len(words & _HINDI) else "hi"
    if top in _SCRIPT_LANG:
        return _SCRIPT_LANG[top]
    words = re.findall(r"[a-z]+", sample.lower())
    if words:
        hits = sum(w in _HINGLISH for w in words)
        if hits >= 2 and hits / len(words) >= 0.18:
            return "hi-Latn"
    return "en"


# ------------------------------------------------------------------ normalisation

_INVISIBLE = dict.fromkeys([0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x00AD, 0x200E, 0x200F])
_PUNCT = {"\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u201c": '"', "\u201d": '"',
          "\u201e": '"', "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2010": "-", "\u2011": "-",
          "\u2026": "...", "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\u0964": ". ", "\u0965": ". "}
_PUNCT_T = str.maketrans(_PUNCT)
# The Indic abbreviations need both boundaries: "रु" also ends शुरु, and "રૂ" begins રૂપાંતર (conversion).
_RUPEE = re.compile(r"(?:₹|૱|\bINR\b|\bRs\b\.?|\bRe\b\.|"
                    r"(?<![\u0900-\u097F])(?:रुपये|रुपए|रुपया|रुपयों|रु|रू)(?:\.|(?![\u0900-\u097F]))|"
                    r"(?<![\u0A80-\u0AFF])(?:રૂપિયા|રૂ|રુ)(?:\.|(?![\u0A80-\u0AFF])))\s*", re.I)
_GROUPED = re.compile(r"(?<![\d,.])\d{1,3}(?:,\d{2,3})+(?!\d)(?!,\d)")


def ascii_digits(text: str) -> str:
    """१२३ / ૧૨૩ / 123 -> 123. Length-preserving, so character offsets survive."""
    if text.isascii():
        return text
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii()
                   and unicodedata.digit(c, None) is not None else c for c in text)


# Symbol fonts keep their pictures in the private-use area, where no other font can show them.
_SYMBOLS = str.maketrans({"\uf0b7": "•", "\uf0a7": "▪", "\uf0d8": "➢", "\uf0fc": "✓", "\uf09f": "●", "\uf06c": "●", "\uf06e": "■",
                          "\uf0a8": "□", "\uf02d": "-", "\uf0e0": "→", "\uf02a": "*", "\uf020": " ", "\x02": "-"})


_LINE_ENDS = re.compile("\r\n?|[\x0b\x0c\x85\u2028\u2029]")
_UNPRINTABLE = re.compile("[\x00-\x08\x0e-\x1f\x7f-\x9f\u200b\u200e\u200f\u202a-\u202e\u2060-\u206f\ufeff\ufff9-\ufffb\ufffe\uffff"
                          "\ud800-\udfff\U000e0000-\U000e0fff]")


def printable(text: str) -> str:
    """The text without what a Word file, the database or a JSON reply cannot hold: control characters and halves of
    characters. Also without marks nobody can see, which can turn a line around or carry a hidden message to an AI.
    Joiners stay, because Indian scripts are written with them."""
    if text.isprintable() and text.isascii():
        return text
    return _UNPRINTABLE.sub("", _LINE_ENDS.sub("\n", text))


DRAWN = "-_=*~—–─━═"
_DRAWN_LINE = re.compile(rf"([{DRAWN}])\1{{7,}}")
_ONLY_DRAWN = re.compile(rf"[\s|+:.{DRAWN}]*([{DRAWN}])\1{{3}}[\s|+:.{DRAWN}]*")


def undrawn(line: str) -> str:
    """The line without borders typed with dashes, everything else at its place. They say nothing, and they part
    the figures of a table from the headings above them."""
    if not any(c * 4 in line for c in DRAWN):
        return line
    return " " * len(line) if _ONLY_DRAWN.fullmatch(line) else _DRAWN_LINE.sub(lambda m: " " * len(m.group()), line)


_WRAPPED = re.compile(r"(?<=\w)(?:\x02|-\n)\s*(?=[^\W\d_])")


def unwrapped(text: str) -> str:
    """Words that were parted at the end of a line are whole again: "sub-" and "section" are "sub-section"."""
    return _WRAPPED.sub("-", text)


# the rupee sign was typed as ` in a font of its own before Unicode had one
_OLD_RUPEE = re.compile(r"`(?=[\s.:]{0,2}(?:\d|(?:in )?(?:lakh|crore|million))(?![^\s`]*`))", re.I)


def clean(text: str) -> str:
    """Tidy extracted text for storage and display. Keeps the original script and wording."""
    if "`" in text:
        text = _OLD_RUPEE.sub("₹", text)
    if "\x02" in text or any("\uf000" <= c <= "\uf0ff" for c in text):
        text = text.translate(_SYMBOLS)
    text = unicodedata.normalize("NFC", text).translate(_INVISIBLE if text.isascii() else
                                                        {k: None for k in (0xFEFF, 0x00AD, 0x2060, 0x200B)})
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = "\n".join(map(undrawn, text.split("\n")))
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


_BAR = re.compile(r" *(?<!\S)\|(?!\S) *")


def cells_of(row: str) -> list[str]:
    """The cells of a table's row. An empty one keeps its place: "Loans |  | 14.75"."""
    return _BAR.split(row)


def is_row(text: str) -> bool:
    """Is this a row of a table, and not a line of text? A title over the rows stands alone and is none."""
    return bool(_BAR.search(text))


# ------------------------------------------------------------------ one spelling for words that are written in several ways

# कम्पनी is कंपनी, फण्ड is फंड, कर्ज़ is कर्ज, ऑफिस is ओफिस, সরকারী is সরকারি and ഷെയര് is ഷെയർ: both are right, and people and
# papers write both. The blocks of nine scripts line up, so most of this is said once, as places within a block.
_DEVA, _BENG, _GURU, _GUJR, _ORIYA, _TAMIL, _TELU, _KNDA, _MLYM = range(0x0900, 0x0D80, 0x80)
_ALL = (_DEVA, _BENG, _GURU, _GUJR, _ORIYA, _TAMIL, _TELU, _KNDA, _MLYM)
_STOP_SIGN = 0x4D                                       # virama: the consonant before it has no vowel
INDIAN = "\u0900-\u0963\u0966-\u0dff"                 # all but the full stops of Hindi and Bengali, । and ॥


def _table() -> dict[int, str]:
    out = {0x200C: "", 0x200D: ""}
    for b in _ALL:
        for long, short in ((0x40, 0x3F), (0x42, 0x41), (0x08, 0x07), (0x0A, 0x09)):
            out[b + long] = chr(b + short)
        out[b + 0x3C] = ""                              # the dot under a letter
        out[b + 0x01] = "" if b in (_BENG, _ORIYA) else chr(b + 0x02)
    for b in (_DEVA, _GUJR):                            # the vowels of "bank" and "office"
        out |= {b + 0x45: chr(b + 0x47), b + 0x49: chr(b + 0x4B), b + 0x0D: chr(b + 0x0F), b + 0x11: chr(b + 0x13)}
    out |= {0x0972: "ए", 0x0929: "न", 0x0931: "र", 0x0934: "ळ", 0x0A70: "ਂ", 0x0A71: "", 0x0A5C: "ਡ", 0x09CE: "ত্", 0x09F0: "র", 0x0B71: "ବ", 0x0B35: "ବ", 0x0B5F: "ଯ",
            0x0D31: "ര", 0x0D7A: "ണ്", 0x0D7B: "ന്", 0x0D7C: "ര്", 0x0D7D: "ല്", 0x0D7E: "ള്", 0x0D7F: "ക്"}
    return out


_SPELT = _table()
# A nasal before a consonant of its own row of the alphabet is written as a letter or as a dot; in borrowed words N also
# before others (पेमेन्ट, लाइसेन्स). Tamil has no dot, and in Bengali only NG changes.
_ROWS = [(b, nasal, first) for b in _ALL if b != _TAMIL for nasal, first in ((0x19, 0x15), (0x1E, 0x1A), (0x23, 0x1F), (0x2E, 0x2A),
                                                                             (0x28, 0x15), (0x28, 0x1A), (0x28, 0x1F), (0x28, 0x24), (0x28, 0x35))
         if b != _BENG or nasal == 0x19]
_NASAL = re.compile("|".join(f"{chr(b + n)}{chr(b + _STOP_SIGN)}(?=[{chr(b + a + (a == 0x35))}-{chr(b + a + 3)}])" for b, n, a in _ROWS))
_AT_END = re.compile(f"[{''.join(chr(b + _STOP_SIGN) for b in _ALL)}](?![{INDIAN}])")
_YE = re.compile("(?<=[\u0904-\u094c])य([ेि])(?=ं?(?![\u0900-\u097f]))")            # गये is गए, नयी is नई


# What \\b is for English. A vowel sign is no letter to a pattern, so \\b finds no end in "करोड़ में" and finds one inside नामांकन.
BEGINS = rf"(?<![\w{INDIAN}])"
ENDS = rf"(?![\w{INDIAN}])"


def _letters(text: str) -> str:
    return _NASAL.sub(lambda m: chr((ord(m[0][0]) & ~0x7F) + 0x02), text.translate(_SPELT).replace("अे", "ए"))


def one_spelling(text: str) -> str:
    """The text with every Indian word in one spelling. For matching only, never for display."""
    if text.isascii() or not any("\u0900" <= c <= "\u0dff" for c in text):
        return text
    return _AT_END.sub("", _YE.sub(lambda m: "ए" if m[1] == "े" else "इ", _letters(text)))


def _ways() -> dict[str, str]:
    """For a letter as ``one_spelling`` writes it, a pattern for all it is written with."""
    out: dict[str, list[str]] = {}
    for code, to in _SPELT.items():
        if len(to) == 1 and (code & 0x7F) not in (0x01, 0x3C):
            out.setdefault(to, [to]).append(chr(code))
    made = {to: f"[{''.join(dict.fromkeys(ways))}]" for to, ways in out.items()}
    for b in _ALL:
        for at in range(0x15, 0x3A):                    # a letter may carry a dot, and some with a dot have a code of their own
            c = chr(b + at)
            own = "".join(chr(x) for x in range(b + 0x58, b + 0x60) if len(d := unicodedata.normalize("NFD", chr(x))) > 1 and d[0] == c)
            made[c] = f"(?:{made.get(c, c)}{chr(b + 0x3C)}?{f'|[{own}]' if own else ''})"
        if b != _TAMIL:
            nasals = "".join(chr(b + n) for n in (0x19, 0x1E, 0x23, 0x28, 0x2E))
            made[chr(b + 0x02)] = f"(?:[{chr(b + 0x01)}{chr(b + 0x02)}{'ੰ' if b == _GURU else 'ൺൻ' if b == _MLYM else ''}]|[{nasals}]{chr(b + _STOP_SIGN)}{_JOINER})"
        made[chr(b + _STOP_SIGN)] = chr(b + _STOP_SIGN) + _JOINER
    for own, two in ((x, _SPELT[ord(x)]) for x in "ৎൺൻർൽൾൿ"):                # letters without a vowel that have a code of their own
        made[two] = f"(?:{made[two[0]]}{two[1]}{_JOINER}|{own})"
    return made


_JOINER = "[\u200c\u200d]?"
_WAYS = _ways()
_A_WORD = re.compile("[\u0900-\u0dff][\u0900-\u0dff\u200c\u200d]*")
_NOT_WORDS = re.compile(r"\[[^\]]*[\u0900-\u0963\u0966-\u0dff]|[\u0900-\u0dff][?*+{]")


def any_spelling(pattern: str) -> str:
    """The pattern, with every Indian word in it matching all its spellings. For text as it was written, whose places
    matter; where they do not, ``one_spelling`` on both sides is simpler."""
    assert not _NOT_WORDS.search(pattern), f"write whole words as alternatives, no sets of letters and no repeated letter: {pattern}"

    def word(m: re.Match) -> str:
        s = _letters(unicodedata.normalize("NFKC", m[0]))
        base = ord(s[0]) & ~0x7F
        end = f"(?:{chr(base + _STOP_SIGN)}{_JOINER})?"
        s, out = s.removesuffix(chr(base + _STOP_SIGN)), []
        last = _YE_END.search(s) if base == _DEVA else None
        for i, c in enumerate(s if not last else s[:last.start()]):
            at, after = ord(c) - base, s[i + 1:i + 2]
            if after and c + after in _WAYS:
                out.append(_WAYS[c + after])
            elif s[i - 1:i + 1] in _WAYS and i:
                continue
            else:
                way = _WAYS.get(c, c)
                if i == len(s) - 1 and (two := c + chr(base + _STOP_SIGN)) in _WAYS:
                    way = f"(?:{way}|{_WAYS[two]})"     # the ৎ that ends অর্থাৎ, the ൽ that ends a Malayalam word
                if base in (_BENG, _ORIYA) and at < 0x4D and after not in _SIGNS:
                    way += chr(base + 0x01) + "?"       # পাঁচ, also without its moon
                if base == _GURU and i and 0x15 <= at < 0x3A:
                    way = "\u0a71?" + way               # ਲੱਖ, also without the sign that doubles
                out.append(way)
        return "".join(out) + (f"(?:ए|य{_WAYS['े']})" if last and last[1] in ("ए", "ये") else "(?:[इई]|य[िी])" if last else "") + \
            (_WAYS["\u0902"] if last and last[2] else "") + end
    return _A_WORD.sub(word, pattern)


_SIGNS = {chr(b + at) for b in _ALL for at in (*range(0x3E, 0x4E), 0x57)}
_YE_END = re.compile("(?<=[\u0904-\u094c])(ए|ये|इ|यि)(ं?)$")
_IZE = re.compile(r"\b\w{3,}(?:i|ly)z(?=e[drs]?\b|ers\b|ing\b|ations?\b|able\b)", re.I)     # Authorized = authorised


def fold(text: str) -> str:
    """Canonical form for *matching*: search tokens, quote checks, duplicate checks.

    Not for display. Case, width, joiners, quote styles, digit script, digit grouping and the
    spelling of currencies and of Indian words are all made one, so the same fact written two ways compares equal.
    """
    text = unicodedata.normalize("NFKC", text).translate(_INVISIBLE).translate(_PUNCT_T)
    text = ascii_digits(text)
    text = _RUPEE.sub("rs ", text)
    text = _GROUPED.sub(lambda m: m.group().replace(",", ""), text)
    text = re.sub(r"(?<=\d)\s*(?:per\s*cent\.?|percent|%|प्रतिशत|ટકા|टक्के)", " %", text, flags=re.I)
    text = _IZE.sub(lambda m: m.group().replace("z", "s").replace("Z", "S"), text)
    return re.sub(r"\s+", " ", one_spelling(text)).strip().casefold()


def fold_lines(text: str) -> str:
    """``fold``, keeping the line breaks: in a table a line is a fact."""
    return "\n".join(map(fold, text.split("\n")))


# ------------------------------------------------------------------ unreadable text layers

# Pre-Unicode Indian fonts: glyphs drawn over Latin code points. Name fragments, lower case.
LEGACY_FONTS = ("krutidev", "kruti dev", "kruti_dev", "devlys", "chanakya", "walkman-chanakya", "agra",
                "shusha", "susha", "dv-tt", "dvtt", "dvbw", "dv_me", "shree-dev", "shree-guj", "shreedev",
                "shreeguj", "shree7", "shree0", "lmg-arun", "lmg arun", "gopika", "bhasha bharti",
                "bhashabharti", "akruti", "aps-", "krishna", "saral", "terafont", "ismgirija",
                "gujrati saral", "harikrishna", "sulekha", "bamini", "tam-", "baraha", "nudi", "aakar")


def is_legacy_font(name: str) -> bool:
    n = name.lower().split("+")[-1]
    return any(k in n for k in LEGACY_FONTS)


# What Kruti Dev text looks like when read as Latin: भारत सरकार -> "Hkkjr ljdkj". Real English
# has vowels in most words; this does not.
_KRUTI = re.compile(r"\b(?:Hkkjr|ljdkj|dEiuh|izek.k|i=|Jh|esa|dk|ds|dh|gS|vkSj|fnukad|jkT;)\b")


def unreadable(text: str) -> str | None:
    """Why this text layer cannot be trusted, or None when it reads as real language."""
    t = text.strip()
    if len(t) < 40:
        return None
    n = len(t)
    bad = sum(1 for c in t if c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF or
              (unicodedata.category(c) == "Cc" and c not in "\n\t\r"))
    if bad / n > 0.05:
        return "the font has no usable character map"
    if len(_KRUTI.findall(t)) >= 3:
        return "the page uses a pre-Unicode Hindi font"
    letters = [w for w in re.findall(r"[A-Za-z]{4,}", t)]
    if len(letters) >= 25 and not any(s != "Latn" for s in scripts(t)):
        vowelless = sum(1 for w in letters if not re.search(r"[aeiouyAEIOUY]", w) and not w.isupper())
        if vowelless / len(letters) > 0.4:
            return "the text layer does not read as any language"
    return None
