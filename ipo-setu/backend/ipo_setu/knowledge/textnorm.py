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


def clean(text: str) -> str:
    """Tidy extracted text for storage and display. Keeps the original script and wording."""
    if "\x02" in text or any("\uf000" <= c <= "\uf0ff" for c in text):
        text = text.translate(_SYMBOLS)
    text = unicodedata.normalize("NFC", text).translate(_INVISIBLE if text.isascii() else
                                                        {k: None for k in (0xFEFF, 0x00AD, 0x2060, 0x200B)})
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = "\n".join(map(undrawn, text.split("\n")))
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


_IZE = re.compile(r"\b\w{3,}(?:i|ly)z(?=e[drs]?\b|ers\b|ing\b|ations?\b|able\b)", re.I)     # Authorized = authorised


def fold(text: str) -> str:
    """Canonical form for *matching*: search tokens, quote checks, duplicate checks.

    Not for display. Case, width, joiners, quote styles, digit script, digit grouping and
    currency spelling are all removed, so the same fact written two ways compares equal.
    """
    text = unicodedata.normalize("NFKC", text).translate(_INVISIBLE).translate(_PUNCT_T)
    text = ascii_digits(text)
    text = _RUPEE.sub("rs ", text)
    text = _GROUPED.sub(lambda m: m.group().replace(",", ""), text)
    text = re.sub(r"(?<=\d)\s*(?:per\s*cent\.?|percent|%|प्रतिशत|ટકા|टक्के)", " %", text, flags=re.I)
    text = _IZE.sub(lambda m: m.group().replace("z", "s").replace("Z", "S"), text)
    return re.sub(r"\s+", " ", text).strip().casefold()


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
