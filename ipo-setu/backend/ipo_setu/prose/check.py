"""What is wrong with one sentence of the offer document?

An AI rarely writes nonsense. It writes a good sentence with one thing wrong in it, and each kind of wrong thing has a
check of its own:

    another name       "profit after tax of ₹1,423.56 million", where that is the revenue
    another period     last year's figure given as this year's; "respectively" in the wrong order
    another direction  "grew from 120 to 90"
    an invented thing  a customer, a place, a certificate that the company's data does not have
    a boast            "leading player" without a source: Schedule VI, Part A, instruction (a)
    a forecast         of revenue or profit: Schedule VI, Part A, item 10(B)(2)
    a happy ending     of a case still before a court: Schedule VI, Part A, item 5(E)
    a false denial     "there are no outstanding proceedings", where the data lists some
    a reason           "on account of a new plant", where the data says nothing of a plant
    no basis           something about the company that rests on nothing it has said

``why_not`` answers in words for the reader, or "". The figures themselves are the business of ``audit``.
"""
from __future__ import annotations

import functools
import re

from ..knowledge.textnorm import language
from .audit import TOKEN, bare, mentions
from .facts import CALLED, Fact, Sheet, Statement, vocabulary

# Names that exclude each other: a figure standing after one of them is read as that one.
_RIVALS = ["revenue", "pat", "pbt", "ebitda", "ebitdamargin", "patmargin", "networth", "borrowings", "debtequity", "receivables", "inventory", "payables",
           "cashflow", "ronw", "eps", "customers", "suppliers", "exports", "employees", "orderbook", "relatedparty"]
_SHARES = {"customers", "suppliers", "exports", "relatedparty"}         # told as a part of revenue or purchases, which are then named too
_CLAUSE = re.compile(r";|\bwhile\b|\bwhereas\b|\bcompared\b|\bagainst\b|\bas\s+against\b")


@functools.lru_cache(maxsize=512)
def _pattern(p: str) -> re.Pattern:
    return re.compile(p, re.I)


def why_not(text: str, sheet: Sheet, basis: list[Statement] | None = None, before: str = "", section: str = "") -> str:
    """The first thing wrong with a sentence that still carries its ``{{ids}}``. ``before`` is what the paragraph said up
    to here. ``basis`` is what a drafted sentence claims to rest on; None for a text that a person answers for."""
    tokens = [(m.start(), m.end(), f) for m in TOKEN.finditer(text) if (f := sheet.facts.get(m[1]))]
    return (_stray(text) or _name(text, tokens, sheet) or _period(text, tokens, sheet, before) or _direction(text, tokens, sheet)
            or _denial(text, sheet) or _boast(text, sheet, basis) or _forecast(text)
            or ("" if basis is None else _stranger(text, sheet) or _reason(text, tokens, sheet, basis) or _no_basis(text, tokens, basis, section)))


# ------------------------------------------------------------------ talk about the draft

_STRAY = re.compile(r"\bas\s+an\s+AI\b|\blanguage\s+model\b|\bfact\s*sheet\b|\bS\d{1,3}\b|\b(?:the|your)\s+(?:prompt|instructions?|statements?\s+provided|data\s+provided)\b|"
                    r"\bI(?:'m|\s+am|\s+cannot|\s+can't|\s+have)\b|\bhere\s+(?:is|are)\s+(?:the|a|your)\b|\blorem\s+ipsum\b|\bTODO\b|\bplaceholder\b|\[(?!●\])[^\]]{0,60}\]")


def _stray(text: str) -> str:
    if "{{" in TOKEN.sub("", text) or "}}" in TOKEN.sub("", text):
        return "a figure in it is not marked properly"
    if m := _STRAY.search(text):
        return f"it speaks about the drafting, not about the company (“{m.group().strip()}”)"
    if len(text) > 40 and language(TOKEN.sub("", text)) != "en":
        return "it is not in English, the language of the offer document"
    return ""


# ------------------------------------------------------------------ the right figure under the wrong name

def _name(text: str, tokens: list, sheet: Sheet) -> str:
    named = [(a, b, f) for a, b, f in tokens if f.measure not in ("period", "enddate")]
    if not named:
        return ""
    text = bare(text)
    rivals = [(m.start(), m.end(), r) for r in _RIVALS for m in _pattern(CALLED[r]).finditer(text)]
    if re.search(r"\brespectively\b", text, re.I):
        order = [r for _, _, r in _longest(rivals) if r in {f.measure for _, _, f in named}]
        told = [f.measure for _, _, f in named]
        listed = list(dict.fromkeys(order))
        if len(set(told)) > 1 and len(listed) == len(told) == len(set(told)):
            if listed != told:
                return "it gives the figures in another order than their names"
            return ""
    what = ""
    for a, b, f in named:
        told, what = what, f.of or f.measure                # "capacity utilisation of X, compared to Y": the name still holds
        own = [(m.start(), m.end()) for m in _pattern(sheet.called[what]).finditer(text)] if sheet.called.get(what) else [(0, 0)]
        if f.of and not _pattern(CALLED["cagr"] + r"|grew|grown|growth").search(text):
            return f"it does not say that {f.value} is a yearly growth rate"
        if not own:
            return f"it does not say that {f.value} is this: {f.label}"
        if n := re.search(r"\.top(\d+)\.", f.id):
            said = _top(text, a)
            if said != int(n[1]):
                return f"{f.value} is the share of the top {n[1]}, and the sentence does not say so"
        if what not in _RIVALS:
            if told != what and (other := _sibling(text, a, b, what, sheet)):
                return f"it gives {f.value} for something else than this: {f.label}{other}"
            continue
        clause = max([0, *(m.end() for m in _CLAUSE.finditer(text, 0, a))])
        ahead = [r for r in rivals if clause <= r[0] and r[1] <= a and not (what in _SHARES and r[2] == "revenue" and any(o[1] <= a for o in own))]
        if not ahead:
            ahead = [r for r in rivals if r[1] <= a and not (what in _SHARES and r[2] == "revenue")]
        if ahead:
            _, end, nearest = max(ahead, key=lambda r: (r[1], r[1] - r[0]))
            after = any(0 <= o[0] - b < 30 and not re.search(r"[,;.]", text[b:o[0]]) for o in own)
            if nearest != what and not after:
                return f"it gives {f.value} as {text[_start(rivals, end, nearest):end].strip()}, and that is this: {f.label}"
    return ""


def _sibling(text: str, a: int, b: int, what: str, sheet: Sheet) -> str:
    """Of several objects, cases or business lines, the words around the figure must fit its own best."""
    family = what.rsplit(".", 1)[0] + "."
    kin = [k for k in sheet.called if k.startswith(family)]
    if len(kin) < 2:
        return ""
    if best := _attached(text, a, b, what, kin, sheet):
        return best
    lo = max(0, text.rfind("\x00", 0, a) + 1, *(m.end() for m in re.finditer(r"[;:]", text[:a])))
    hi = min([len(text), b + 110, *(i for i in (text.find("\x00", b), text.find(";", b)) if i > 0)])
    best = ""
    for start, end in ((lo, a), (b, hi), (lo, hi)):         # "tax matters: 2", "2 tax matters"
        score = {k: sum(bool(_pattern(p).search(text, start, end)) for p in sheet.called[k].split("|") if p != "(?!)") for k in kin}
        first = max(score, key=lambda k: score[k])
        if score[what] and (score[first] <= score[what] or score[what] == len(sheet.called[what].split("|"))):
            return ""
        best = first if score[first] else best
    if not best:
        return ""
    told = next((f.label for f in sheet.facts.values() if f.measure == best), "")
    return f". The words fit this better: {told}" if told else ". The words fit another entry better"


_AFTER = re.compile(r"\s+(?!and\b|or\b|but\b|while\b|whereas\b|compared\b)((?:[\w&/%'’-]+\s+){0,6}?[\w&/%'’-]+)(?=\s+(?:with|of|for|in|as|at|to|by|on|from|which|that|who|were|was|is|are|during|while|compared)\b|\s*[,.;:()\x00]|\s*$)", re.I)
_BEFORE = re.compile(r"((?:[\w&/%'’-]+\s+){0,7}[\w&/%'’-]+)\s*(?:\b(?:of|was|were|is|are|at|reached|to|with)|:)\s+(?:approximately\s+|about\s+|over\s+)?$", re.I)


def _attached(text: str, a: int, b: int, what: str, kin: list[str], sheet: Sheet) -> str:
    """ "78.40% machines", "utilisation of 86": the words that touch a figure name it, whatever stands further away."""
    for phrase in (_AFTER.match(text, b), _BEFORE.search(text[max(0, text.rfind("\x00", 0, a) + 1):a])):
        if not phrase or _pattern(sheet.called[what]).search(phrase[1]):
            continue
        names = {k: sheet.called[k] for k in kin if k != what} | ({r: CALLED[r] for r in _RIVALS} if what.startswith("kpi.") and phrase.re is _BEFORE else {})
        hits = {k: sum(bool(_pattern(p).search(phrase[1])) for p in v.split("|") if p != "(?!)") if k in kin else bool(_pattern(v).search(phrase[1])) for k, v in names.items()}
        if hits and max(hits.values()):
            return f". It stands beside “{phrase[1].strip()}”"
    return ""


def _longest(found: list) -> list:
    """Names in the order of the text, a longer one instead of the shorter ones inside it."""
    out = []
    for r in sorted(found, key=lambda r: (r[0], r[0] - r[1])):
        if not out or r[0] >= out[-1][1]:
            out.append(r)
    return out


def _start(rivals: list, end: int, name: str) -> int:
    return min(r[0] for r in rivals if r[1] == end and r[2] == name)


_TENS = {"five": 5, "ten": 10}


def _top(text: str, at: int) -> int:
    found = [m for m in re.finditer(r"\b(?:top|largest|biggest)\s+(five|ten|5|10)\b|\b(five|ten|5|10)\s+(?:largest|biggest|top)\b", text, re.I)]
    ahead = [m for m in found if m.end() <= at] or found
    if not ahead:
        return 0
    n = (ahead[-1][1] or ahead[-1][2]).lower()
    return _TENS.get(n) or int(n)


# ------------------------------------------------------------------ the right figure for the wrong period

_SAME = re.compile(r"\b(?:the\s+same|that|this|such|the\s+said|these|those)\s+(?:period|year|date|fiscal|financial\s+year|periods|years|fiscals)s?\b", re.I)


def _period(text: str, tokens: list, sheet: Sheet, before: str) -> str:
    dated = [(a, b, f) for a, b, f in tokens if f.period and f.measure not in ("period", "enddate")]
    here = mentions(text, sheet)
    names = {pid: sheet.facts[f"period.{pid}"].value for pid in sheet.periods}
    for _, _, f in tokens:
        if f.between and (told := {p for *_, p in here} | {p for *_, p in mentions(before, sheet)}) and not set(f.between) <= told:
            return f"{f.value} is the growth from {names[f.between[0]]} to {names[f.between[1]]}, and the sentence does not say so"
    if not dated:
        return ""
    if not here:
        earlier = [p for *_, p in mentions(before, sheet)]
        last = earlier if _SAME.search(text) else earlier[-1:]
        here = [(-1, -1, p) for p in dict.fromkeys(last)]
        if not here:
            return "it gives a figure without saying for which period"
    if any(p == "?" for *_, p in here):
        return "it names a period that your data has no figures for"
    order = [p for *_, p in here]
    if re.search(r"\brespectively\b", text, re.I) and len(set(order)) > 1:
        for measure in dict.fromkeys((f.measure, f.id.replace(f".{f.period}", "")) for _, _, f in dated):
            told = [f.period for _, _, f in dated if (f.measure, f.id.replace(f".{f.period}", "")) == measure]
            if len(told) == len(order) and told != order:
                return "it gives the figures in another order than the periods"
            if not set(told) <= set(order):
                return f"it gives a figure of {names[next(p for p in told if p not in order)]} without naming that period"
        return ""
    for a, b, f in dated:
        if len(set(order)) == 1:
            said = order[0]
        else:
            joined = [p for s, _, p in here if s >= b and re.fullmatch(r"\s*\(?\s*(?:,\s*)?(?:in|for|during|as\s+(?:on|at|of)|at|of)\s+(?:the\s+)?(?:year\s+ended\s+|period\s+ended\s+)?", text[b:s], re.I)]
            ahead = [p for _, e, p in here if 0 <= e <= a]
            after = [p for s, _, p in here if s >= b]
            said = joined[0] if joined else ahead[-1] if ahead else after[0] if after else order[-1]
        if said != f.period:
            return f"it gives the figure of {names.get(f.period, f.period)} as that of {names.get(said, said)}"
    return ""


# ------------------------------------------------------------------ up or down

_UP = re.compile(r"\b(?:grew|grown|grow(?:s|ing)?|increas(?:e|ed|es|ing)|rose|risen|rising|improv(?:ed|ing|ement)|expand(?:ed|ing)|surged?|climbed|higher|up\s+from|doubled|tripled)\b", re.I)
_DOWN = re.compile(r"\b(?:declin(?:e|ed|es|ing)|decreas(?:e|ed|es|ing)|fell|fallen|falling|reduc(?:ed|tion)|dropped|lower|down\s+from|contracted|shrank|halved)\b", re.I)
_STEADY = re.compile(r"\b(?:consistent(?:ly)?|steady|steadily|continuous(?:ly)?|every\s+year|each\s+(?:year|fiscal|of)|year[\s-]on[\s-]year|sustained)\b", re.I)
_DOUBT = re.compile(r"\b(?:may|might|could|would|can|cannot|if|any|whether|unable|inability|failure|risk|no\s+assurance|not|to)\b", re.I)


def _direction(text: str, tokens: list, sheet: Sheet) -> str:
    groups: dict[str, list] = {}
    plain = bare(text)
    dated = [t for t in tokens if t[2].measure not in ("period", "enddate")]
    for x, y in zip(dated, dated[1:]):
        if x[2].measure == y[2].measure and x[2].period in sheet.periods and y[2].period in sheet.periods and re.search(r"\bfrom\s+$", plain[:x[0]], re.I) \
                and re.search(r"\bto\s+$", plain[:y[0]], re.I) and sheet.periods.index(x[2].period) > sheet.periods.index(y[2].period):
            return "it tells the change backwards, from the later period to the earlier one"
    for a, b, f in tokens:
        if f.period and f.raw is not None and f.measure not in ("period", "enddate"):
            groups.setdefault(f.id.replace(f".{f.period}", ""), []).append((a, b, f))
        if f.of and f.raw is not None and f.raw < 0 and _UP.search(text) and not _DOWN.search(text):
            return f"it speaks of growth, and the rate is {f.value}"
    end = 0
    for group in sorted(groups.values(), key=lambda g: g[0][0]):
        part = TOKEN.sub(" ", text[end:group[-1][1] + 40] if len(groups) == 1 else text[end:group[-1][1]])
        end = group[-1][1]
        if len(group) < 2:
            continue
        group = sorted(group, key=lambda g: sheet.periods.index(g[2].period) if g[2].period in sheet.periods else -1)
        first, last = group[0][2], group[-1][2]
        up, down = _UP.search(part), _DOWN.search(part)
        if up and not down and last.raw < first.raw and not (up.group().lower().startswith("improv") and group[0][2].measure in ("debtequity", "borrowings", "receivables")):
            return f"it speaks of a rise, and the figure went from {first.value} to {last.value}"
        if down and not up and last.raw > first.raw:
            return f"it speaks of a fall, and the figure went from {first.value} to {last.value}"
        if up and _STEADY.search(part) and any(y[2].raw < x[2].raw for x, y in zip(group, group[1:])):
            return "it speaks of steady growth, and the figure fell in between"
    if not groups and (_UP.search(text) or _DOWN.search(text)) and not _DOUBT.search(TOKEN.sub(" ", text)):
        for measure in ("revenue", "pat", "ebitda", "networth", "borrowings", "exports"):
            m = _pattern(CALLED[measure]).search(text)
            values = sheet.series(measure)
            if m and len(values) > 1:
                rising = [y > x for x, y in zip(values, values[1:])]
                if _UP.search(text) and not _DOWN.search(text) and (not all(rising) if _STEADY.search(text) else values[-1] <= values[0]):
                    return f"it speaks of growth of the {m.group().lower()}, and your figures do not show that"
                if _DOWN.search(text) and not _UP.search(text) and values[-1] >= values[0]:
                    return f"it speaks of a fall of the {m.group().lower()}, and your figures do not show that"
                break
    return ""


# ------------------------------------------------------------------ denying what the data says

_NO = r"\b(?:no|not\s+(?:a\s+)?part(?:y|ies)\s+to(?:\s+any)?|not\s+(?:currently\s+)?(?:involved|engaged)\s+in(?:\s+any)?|free\s+(?:of|from)|without(?:\s+any)?|nor\s+any|neither)\b"
_NO_CASES = re.compile(rf"{_NO}(?P<kind>(?:\s+(?!proceeding|litigation|dispute|suit)[\w-]+){{0,6}}?)\s+(?:legal\s+)?(?:proceedings?|litigations?|disputes?|suits?)\b", re.I)
_KINDS = {"criminal": "criminal", "tax": "tax", "taxation": "tax", "civil": "material_civil", "regulatory": "statutory_regulatory", "statutory": "statutory_regulatory",
          "disciplinary": "sebi_exchange_disciplinary_5yr"}
_ALL_APPROVALS = re.compile(r"\b(?:obtained|received|hold|have|possess\w*)\s+all\b[^.;]{0,60}\b(?:approvals?|licen[cs]es?|consents?|permits?|clearances?)\b", re.I)
_NO_LOSS = re.compile(r"\b(?:no|not|never)\b[^.;]{0,40}\b(?:incurred|suffered|recorded|reported)?\s*(?:any\s+)?(?:net\s+)?loss(?:es)?\b|\bprofitable\s+in\s+(?:each|every|all)\b|\bconsistently\s+profitable\b", re.I)
_NO_OUTFLOW = re.compile(r"\bpositive\s+(?:operating\s+)?cash\s+flows?\b|\b(?:no|not|never)\b[^.;]{0,40}\bnegative\s+(?:operating\s+)?cash\s+flows?\b", re.I)
_NO_DEBT = re.compile(r"\bdebt[\s-]free\b|\bno\s+(?:outstanding\s+|long[\s-]term\s+)?(?:borrowings?|debts?|indebtedness)\b|\bzero[\s-]debt\b", re.I)


def _denial(text: str, sheet: Sheet) -> str:
    rows = [s for s in sheet.statements.values() if s.group == "legal"]
    if (m := _NO_CASES.search(text)) and not _DOUBT_MODAL.search(text) and not re.search(r"insolvency|bankruptcy|winding", m.group(), re.I):
        kinds = {_KINDS[w] for w in re.findall(r"[a-z]+", m["kind"].lower()) if w in _KINDS}
        words = {"criminal": "criminal", "tax": "tax", "material_civil": "civil", "statutory_regulatory": "regulatory", "sebi_exchange_disciplinary_5yr": "disciplinary"}
        found = [s for s in rows if s.label == "Outstanding litigation" and (not kinds or any(words[k] in s.text for k in kinds))]
        if found:
            return f"it denies proceedings that your data lists: {found[0].text}"
    if _ALL_APPROVALS.search(text) and (wait := [s for s in rows if s.label == "Approval not yet received"]):
        return f"it says that all approvals are there, and your data lists this one: {wait[0].text}"
    for pattern, measure, what in ((_NO_LOSS, "pat", "a loss"), (_NO_OUTFLOW, "cashflow", "a negative cash flow")):
        if pattern.search(text) and (bad := [f for f in sheet.facts.values() if f.measure == measure and f.raw is not None and f.raw < 0]):
            return f"your data shows {what}: {bad[0].label}, {bad[0].value}"
    if _NO_DEBT.search(text) and (debt := _latest(sheet, "borrowings")) and debt.raw:
        return f"your data shows borrowings: {debt.label}, {debt.value}"
    return ""


def _latest(sheet: Sheet, measure: str) -> Fact | None:
    return next((f for p in reversed(sheet.periods) if (f := sheet.facts.get(f"{measure}.{p}"))), None)


# ------------------------------------------------------------------ boasts and forecasts

_BOAST = re.compile(
    r"\b(?:market|industry|segment|category|cost|technology)[\s-]+leader(?:s|ship)?\b|\bleading\s+(?:\w+\s+){0,3}?(?:player|company|supplier|manufacturer|provider|brand|exporter|producer|name|position|business|retailer|developer|\w+er|\w+or)s?\b|"
    r"\b(?:one\s+of|among(?:st)?)\s+(?:the|india's|our\s+region's)\s+(?:\w+\s+){0,2}?(?:leading|largest|biggest|best|top|first|fastest|finest|foremost|most)\b|"
    r"\b(?:the|india's|asia's|the\s+world's)\s+(?:\w+\s+)?(?:largest|biggest|best|fastest[\s-]growing|foremost|finest|most\s+(?:trusted|preferred|advanced|reliable|respected|recogni[sz]ed))\b|"
    r"\b(?:the\s+(?:only|first))\s+(?:\w+\s+){0,3}?(?:company|player|supplier|manufacturer|provider|brand|exporter|producer|retailer)\b|"
    r"\b(?:market|industry)\s+share\b|\bshare\s+(?:of|in)\s+(?:the|this|our)\s+(?:[\w-]+\s+){0,3}(?:market|industry)\b|\b(?:highest|largest)\s+(?:\w+\s+){0,2}?(?:share|volume|capacity|quality|number)\b|\bnumber\s+one\b|\bNo\.?\s*1\b|"
    r"\b(?:unmatched|unparalleled|unrivall?ed|unbeatable|pioneers?|dominant|world[\s-]class|best[\s-]in[\s-]class|state[\s-]of[\s-]the[\s-]art|cutting[\s-]edge|second\s+to\s+none|"
    r"premier|renowned|superior\s+quality|preferred\s+(?:[\w-]+\s+)?(?:supplier|partner|vendor|choice)|marquee|undisputed|exceptional|outstanding\s+quality)\b", re.I)
_OWN = re.compile(r"\b(?:we|our|us)\b|\bthe\s+Company\b", re.I)


def boast(text: str) -> str:
    """The words with which the company ranks or praises itself, "" if it does not."""
    for m in _BOAST.finditer(text):
        clause = text[max(0, *(e.end() for e in re.finditer(r"[.;!?]\s", text[:m.start()])), 0):m.start()]
        if not (_DOUBT_MODAL.search(clause) or re.search(r"\b(?:compet\w+|many\s+of\s+(?:our|whom))\b", clause, re.I)):
            return m.group().strip()
    return ""


def _boast(text: str, sheet: Sheet, basis: list[Statement] | None) -> str:
    m = _BOAST.search(text)
    if not m or (_DOUBT_MODAL.search(text) and not _OWN.search(text[:m.start()])) or re.search(r"\b(?:compet\w+|many\s+of\s+(?:our|whom))\b", text[:m.start()], re.I):
        return ""
    if not _OWN.search(text) and any(s.group == "industry" for s in basis or []):
        return ""                                           # the report speaks of the industry, not of the company
    root = re.sub(r"\W+", " ", m.group().lower()).split()[-1][:6]
    if any(s.proven and root in s.text.lower() and _BOAST.search(s.text) for s in (sheet.statements.values() if basis is None else basis)):
        return ""
    return f"“{m.group().strip()}” needs a source, and your data gives none (ICDR Schedule VI, Part A, instruction (a))"


_FUTURE = re.compile(
    r"\b(?:expect(?:s|ed)?|anticipat\w+|project(?:s|ed)|forecast\w*|estimat\w+|target(?:s|ed|ing)?|aim(?:s|ed|ing)?|will|shall|plans?|confident|set\s+to|poised\s+to|likely\s+to|on\s+track)\b"
    r"[^.;]{0,90}?\b(?:revenues?|turnover|sales|profits?|profitability|EBITDA|PAT|margins?|earnings|returns?|growth|share\s+price|dividends?)\b", re.I)
_UNSURE = re.compile(r"\b(?:cannot|no\s+assurance|not\s+(?:be\s+)?able|may\s+not|might\s+not|could\s+not|there\s+can\s+be\s+no|not\s+assure|adverse\w*|declin\w+|reduc\w+|loss\w*|fail\w*|decreas\w+|fluctuat\w+|affect\w*|impact\w*)\b", re.I)
_PROMISE = re.compile(r"\bguarante\w+\b|\bassured\s+returns?\b|\brisk[\s-]free\b|\bmultibagger\b|\b(?:will|shall)\s+(?:benefit|reward)\s+(?:the\s+)?(?:investors|shareholders)\b|\bgood\s+investment\b", re.I)
_WIN = re.compile(r"\b(?:confident|expect\w*|believ\w+|hope\w*|likely|certain|sure|optimistic)\b[^.;]{0,120}\b(?:favou?r\w*|succeed\w*|success\w*|win|won|dismiss\w*|positive\s+outcome|resolved\s+in\s+our)\b", re.I)
_CASE = re.compile(r"\b(?:proceedings?|litigations?|cases?|suits?|disputes?|matters?|appeals?|court|tribunal)\b", re.I)


def _forecast(text: str) -> str:
    plain = TOKEN.sub(" ", text)
    if m := _PROMISE.search(plain):
        return f"it promises something to investors (“{m.group()}”)"
    if (m := _WIN.search(plain)) and _CASE.search(plain):
        return "it speculates on a good outcome of a legal matter (ICDR Schedule VI, Part A, item 5(E))"
    if (m := _FUTURE.search(plain)) and not _UNSURE.search(plain) and not re.search(r"\b(?:net|issue|offer|gross)\s+proceeds\b|\brepay|\butili[sz]", plain, re.I):
        return "it forecasts the company's results (ICDR Schedule VI, Part A, item 10(B)(2))"
    return ""


# ------------------------------------------------------------------ things nobody told it

_NAME = re.compile(r"(?<![\w{.])[A-Z][\w&’'-]*(?:\.[A-Z]\w*)*")
_HOUSE = frozenset("ebitda ronw cagr drhp rhp sme msme brlm kmp kmps lakh lakhs crore crores disruptions logistics e-commerce cybersecurity downtime geopolitical epidemic pandemics covid-19 inr usd ebit capex opex".split())


def _stranger(text: str, sheet: Sheet) -> str:
    """A name the company's data does not have: a customer, a place, a scheme, a certificate."""
    plain = TOKEN.sub(lambda m: " " * len(m[0]), text)
    known = vocabulary()
    for m in _NAME.finditer(plain):
        word = re.sub(r"[’']s$|[’']$", "", m.group()).lower()
        parts = [w for w in re.split(r"[^\w]+", word) if w]
        if all(w in sheet.words or w in known or w in _HOUSE or w.rstrip("s") in sheet.words or w.rstrip("s") in known or len(w) == 1 for w in parts):
            continue
        if m.start() == 0 and not re.match(r"\s+[A-Z]|[’']s\b|\s+(?:is|are|was|were|has|have|had|buys?|sells?|suppl\w+)\b", plain[m.end():]):
            continue                                        # an ordinary word at the start of the sentence
        return f"it names “{m.group()}”, which is not in your data"
    return ""


_DOUBT_MODAL = re.compile(r"\b(?:may|might|could|would|cannot|can|if|unless|no\s+assurance|not\s+assure|any\s+(?:\w+\s+){0,4}?(?:failure|inability|delay|loss|downturn|disruption|adverse|change|decline|reduction|increase|"
                          r"deterioration|default|breach|shortage|interruption|non[\s-]compliance|outcome|negative)|the\s+loss\s+of|(?:is|are)\s+(?:subject|exposed|susceptible|vulnerable)\s+to|exposes?\s+us)\b", re.I)
_RISKY = re.compile(r"\b(?:depend(?:s|ent|ence)?|rel(?:y|ies|iant)|require[sd]?|need|subject|sensitive|compet\w+|essential|important|critical)\b", re.I)
_NEGATED = re.compile(r"\b(?:no|not|never|none|neither|nor|without)\b", re.I)
_COMMON = frozenset(w[:6] for w in "company business operations operate operating products product services service which have been from with that this these those their there also including include includes such "
                    "other various certain through across under over between during period periods fiscal financial year years india indian ended respect respectively based basis comprise comprises comprising "
                    "engaged primarily principally well both each more than most into while where when will would could further addition additionally offer issue equity shares proceeds net propose proposed towards "
                    "revenue contributed constituted represented recorded reported stood amounted aggregate aggregating total compared against previous corresponding".split())


_CAUSE = re.compile(r"\b(?:on\s+account\s+of|due\s+to|owing\s+to|because(?:\s+of)?|driven\s+by|attributable\s+to|attributed\s+to|as\s+a\s+result\s+of|resulting\s+from|resulted\s+from|led\s+by|"
                    r"supported\s+by|aided\s+by|thanks\s+to|following|backed\s+by|reflecting|reflects?|on\s+the\s+back\s+of)\b", re.I)


def _reason(text: str, tokens: list, sheet: Sheet, basis: list[Statement]) -> str:
    """Why a figure moved is for the company to say. A model likes to supply it."""
    plain = bare(text).replace("\x00", " ")
    m = _CAUSE.search(plain)
    if not m or _DOUBT_MODAL.search(plain) or (not tokens and not _UP.search(plain) and not _DOWN.search(plain)):
        return ""
    given = plain[m.end():]
    for _, _, f in tokens:
        if p := sheet.called.get(f.of or f.measure):
            given = _pattern(p).sub(" ", given)
    words = {w[:6] for w in re.findall(r"[^\W\d_]{4,}", given.lower())} - _COMMON
    have = {w[:6] for s in basis for w in re.findall(r"[^\W\d_]{4,}", s.text.lower())}
    return f"it gives a reason that your data does not (“{m.group()} …”)" if words and len(words & have) < 0.5 * len(words) else ""


def _no_basis(text: str, tokens: list, basis: list[Statement], section: str) -> str:
    plain = TOKEN.sub(" ", text)
    if _DOUBT_MODAL.search(plain):
        return ""
    if _NEGATED.search(plain) and not any(_NEGATED.search(s.text) for s in basis) and re.search(r"\b(?:we|our)\b", plain, re.I) and not tokens:
        return "it says that something is not so, and your data does not say that"
    if basis or [t for t in tokens if t[2].measure not in ("period", "enddate")]:
        return ""
    if section == "risk-factors" and _RISKY.search(plain):
        return ""
    return "it states something that rests on nothing in your data"


def far_from(text: str, basis: list[Statement]) -> bool:
    """Whether a sentence says much that the statements it names do not: worth a second look by a person."""
    said = {w[:6] for w in re.findall(r"[^\W\d_]{4,}", TOKEN.sub(" ", text).lower())} - _COMMON
    have = {w[:6] for s in basis for w in re.findall(r"[^\W\d_]{4,}", s.text.lower())}
    return bool(basis) and len(said) >= 5 and len(said & have) < 0.34 * len(said) and not _DOUBT_MODAL.search(text)
