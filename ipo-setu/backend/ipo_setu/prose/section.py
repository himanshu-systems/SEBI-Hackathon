"""A whole section of running text: checked, filled in, and ready for the page or the screen.

A sentence of a draft that fails a check is left out, and the reader is told which and why. A sentence a person has
written or accepted is never removed: it is marked. Either way nothing goes wrong silently.

Text that was accepted is kept in the data under ``narrative``, with ids where its figures stand. The documents fill in
the figures of the day each time they are made, and the checks run again: when a new year turns growth into a fall,
"increased" is reported.
"""
from __future__ import annotations

import re

from ..figures import figures
from ..knowledge.textnorm import printable
from ..model import Issuer
from . import audit, check
from .facts import Sheet, Statement, sheet

SECTIONS = {"business-overview": ("businessOverview", "Summary of our Business"), "risk-factors": ("riskFactors", "Risk Factors"),
            "industry-overview": ("industryOverview", "Industry Overview")}
MOST_PARAGRAPHS, LONGEST = 80, 8000             # of a section; of a paragraph
# What the checks read. More is no running text, and a page of digits without a full stop must not keep the server busy.
MOST_FIGURES, SENTENCE, IN_ONE = 1500, 1500, 40         # figures in a section; characters of a sentence; figures in a sentence

_END = re.compile(r"(?<=[.!?])[”\"’)]?\s+(?=[A-Z“\"(\[{•])")
_NOT_END = re.compile(r"(?:\b(?:Rs|No|Nos|Ltd|Pvt|Co|Mr|Mrs|Ms|Dr|M/s|Smt|Shri|viz|i\.e|e\.g|etc|approx|Fig|Sec|Reg|Art|St|vs|Inc|Corp)|\b[A-Z])\.$")
_BACK = re.compile(r"^(?:This|These|Those|Such|It|They|Its|Their|Accordingly|Consequently|Therefore|As\s+a\s+result|The\s+(?:same|above|foregoing|latter))\b|\b(?:such|these|those)\s+(?!as\b)\w+", re.I)
_MARKUP = re.compile(r"\*\*|__|`|^\s*(?:#{1,6}|[-•*]|\(?\d{1,2}[.)]|\([a-z]\))\s+|\s*[\[(](?:S\d{1,3}(?:\s*[,;]\s*)?)+[\])]")


def sentences(text: str) -> list[str]:
    out, start = [], 0
    for m in _END.finditer(text):
        if not _NOT_END.search(text, max(start, m.start() - 12), m.start()):
            out.append(text[start:m.end()].strip())
            start = m.end()
    return [part for s in (*out, text[start:].strip()) if s for part in _cut(s)]


def _cut(sentence: str) -> list[str]:
    out = []
    while len(sentence) > SENTENCE and (at := sentence.rfind(" ", 1, SENTENCE)) > 0:
        out.append(sentence[:at])
        sentence = sentence[at + 1:]
    return [*out, sentence]


def tidy(text: str) -> str:
    """One paragraph without list marks, markdown, line breaks and characters nobody can see."""
    return audit.TOKEN.sub(r"{{\1}}", re.sub(r"\s+", " ", _MARKUP.sub("", printable(text).strip())).strip())


# ------------------------------------------------------------------ figures typed out

def tokenise(text: str, facts: Sheet) -> str:
    """A text whose typed figures are replaced by ids, wherever there is exactly one figure of the company they can be:
    same amount, called by its name, for the period the sentence is about. The rest stays as it is, for the audit."""
    out, last = [], 0
    for m in re.finditer(r"[^.!?]+(?:[.!?](?!\s+[A-Z“\"(\[{•])[^.!?]*)*[.!?]*\s*", text):
        out += [text[last:m.start()], _tokenise(m.group(), facts)]
        last = m.end()
    return "".join([*out, text[last:]])


def _tokenise(sentence: str, facts: Sheet) -> str:
    plain = audit.bare(sentence)
    typed = figures(plain)
    if not typed or len(typed) > IN_ONE or len(sentence) > SENTENCE:
        return sentence
    periods = audit.mentions(sentence, facts)
    swaps = []
    for f in typed:
        if any(a <= f.start and f.end <= b for a, b, _ in periods):
            continue
        start = f.start
        if sign := re.search(r"(?:₹|\b(?:Rs\.?|INR))\s*\(?$", plain[:start]):
            start = sign.start()
        fits = []
        for x in facts.by_amount.get((f.unit == "%", f.amount), []):
            test = sentence[:start] + "{{" + x.id + "}}" + sentence[f.end:]
            place = [(m.start(), m.end(), x) for m in audit.TOKEN.finditer(test) if m[1] == x.id and m.start() == start]
            if not check._name(test, place, facts) and not (periods and check._period(test, place, facts, "")):
                fits.append(x)
        if len(fits) == 1:
            end = f.end + (1 if plain[f.end:f.end + 1] == ")" and plain[start:f.start].endswith("(") else 0)
            swaps.append((start, end, "{{" + fits[0].id + "}}"))
    for a, b, token in reversed(swaps):
        sentence = sentence[:a] + token + sentence[b:]
    return sentence


# ------------------------------------------------------------------ putting a section together

def build(key: str, paragraphs: list[dict], facts: Sheet, *, drafted: bool, by: dict, lead: str = "") -> dict:
    """``paragraphs`` is [{topic, text}] or [{topic, sentences: [{text, basis}]}] with ids for figures.

    ``drafted``: an AI wrote it, so what fails is left out. Otherwise a person answers for it, and it is marked."""
    title = SECTIONS[key][1]
    out, left, look, findings, gaps, used, seen = [], [], [], [], [], {}, set()
    counts = {"sourced": 0, "unsourced": 0, "benign": 0}
    read = 0
    for p in paragraphs[:MOST_PARAGRAPHS]:
        kept, before, broken = [], "", False
        for s in p.get("sentences") or [{"text": x, "basis": None} for x in sentences(tidy(p.get("text") or "")[:LONGEST])]:
            raw = tidy(s.get("text") or "")[:LONGEST]
            if len(raw) < 3:
                continue
            read += len(figures(audit.bare(raw))) + len(audit.TOKEN.findall(raw))
            if read > MOST_FIGURES:
                (left if drafted else look).append({"text": audit.fill(raw, facts.facts)[0][:300], "why": UNREAD})
                if not drafted:
                    kept.append((raw, None))
                continue
            raw = tokenise(raw, facts)
            basis = [facts.statements[i] for i in dict.fromkeys(s.get("basis") or []) if i in facts.statements] if drafted else None
            why = _wrong(raw, facts, basis, before, key, s.get("basis") or [] if drafted else [], seen if drafted else set())
            if drafted and not why and broken and _BACK.search(audit.bare(raw)):
                why = "it refers to a sentence that was left out"
            shown = audit.fill(raw, facts.facts)[0]
            if why and drafted and not s.get("own"):
                broken = True
                left.append({"text": shown, "why": why, **({"planted": True} if s.get("planted") else {})})
                continue
            if why:
                look.append({"text": shown, "why": why})
            elif drafted and check.far_from(raw, basis):
                look.append({"text": shown, "why": "it says more than the parts of your data it was drawn from. Please confirm it", "basis": [b.label for b in basis]})
            seen.add(_plain(raw))
            kept.append((raw, basis))
            before += " " + raw
        if not kept:
            continue
        raw = " ".join(k[0] for k in kept)
        rendered, spans, missing = audit.fill(raw, facts.facts)
        rests = None if not drafted else [s for _, basis in kept for s in basis or []]
        a = audit.audit(rendered, spans, facts, rests) if read <= MOST_FIGURES else {**dict.fromkeys(counts, 0), "findings": []}
        topic = tidy(p.get("topic") or "")[:80]
        if figures(topic) or check._BOAST.search(topic):
            topic = ""
        out.append({"topic": topic, "text": rendered, "raw": raw, "segments": audit.segments(rendered, spans, a["findings"])})
        for k in counts:
            counts[k] += a[k]
        findings += [{**f, "paragraph": topic} for f in a["findings"]]
        gaps += missing
        for s in spans:
            one = used.setdefault(s["factId"], {k: s[k] for k in ("factId", "value", "label", "source")} | {"count": 0})
            one["count"] += 1
    flagged = [x for x in look if not drafted or "basis" not in x]
    return {"section": key, "title": title, "paragraphs": out, "provenance": sorted(used.values(), key=lambda u: -u["count"]),
            "audit": {**counts, "provenanceGaps": gaps, "clean": not (findings or gaps or flagged), "verdict": audit.verdict(len(findings), len(gaps), len(flagged)), "findings": findings},
            "leftOut": left, "toConfirm": look, "generatedBy": by}


UNREAD = f"it was not checked: the section has more than {MOST_FIGURES:,} figures. Put them into a table"


def _plain(raw: str) -> str:
    return re.sub(r"\W+", " ", raw.lower()).strip()


def _wrong(raw: str, facts: Sheet, basis: list[Statement] | None, before: str, key: str, named: list[str], seen: set[str]) -> str:
    if why := check.why_not(raw, facts, basis, before, key):
        return why
    rendered, spans, missing = audit.fill(raw, facts.facts)
    if missing and basis is not None:
        return "it uses a figure that is not in your data"
    if basis is None:
        return ""                                       # its figures are marked one by one
    if len(re.findall(r"[^\W\d_]{2,}", audit.bare(raw))) < 3:
        return "it is not a sentence"
    if unknown := [i for i in named if i not in facts.statements and i not in facts.facts]:
        return f"it names a source that does not exist ({unknown[0][:40]})"
    if found := audit.audit(rendered, spans, facts, basis)["findings"]:
        return f"“{found[0]['literal']}” is not in the part of your data it was drawn from" if basis else f"“{found[0]['literal']}” is not in your data"
    if _plain(raw) in seen and not check._DOUBT_MODAL.search(raw):      # "may adversely affect …" is said of every risk
        return "it is said already"
    return ""


# ------------------------------------------------------------------ text that was accepted

def stored(iss: Issuer, key: str, facts: Sheet | None = None) -> dict | None:
    """The accepted text of a section with the figures of today, or None if none was accepted."""
    kept = (iss.d.get("narrative") or {}).get(SECTIONS[key][0]) or {}
    if not kept.get("paragraphs"):
        return None
    by = {"provider": kept.get("draftedBy") or "written by hand", "live": False, "accepted": True, **{k: kept[k] for k in ("acceptedBy", "acceptedAt") if kept.get(k)}}
    return build(key, kept["paragraphs"], facts or sheet(iss), drafted=False, by=by)
