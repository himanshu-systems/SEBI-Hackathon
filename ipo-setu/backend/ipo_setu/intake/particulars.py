"""Everything about the company that is not a financial figure: who it is, who owns it, who runs it,
what the money is for, what it is being sued for and which licences it holds.

Indian corporate papers carry their own anchors. A CIN, a DIN and a PIN code have fixed shapes,
"1,50,00,000 equity shares of ₹10 each" states a capital without any doubt about units, and the
ICDR summary of litigation is one prescribed table. Each reader below starts from such an anchor.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from ..knowledge.readers import Page
from ..knowledge.textnorm import cells_of, is_row
from . import periods
from .facts import Fact, same_name
from .tables import IN_MILLION, Row, Table, amount, printed, unit_in, unit_of

STATES = {"AN": "Andaman and Nicobar Islands", "AP": "Andhra Pradesh", "AR": "Arunachal Pradesh", "AS": "Assam", "BR": "Bihar", "CH": "Chandigarh",
          "CT": "Chhattisgarh", "CG": "Chhattisgarh", "DL": "Delhi", "DN": "Dadra and Nagar Haveli and Daman and Diu", "GA": "Goa",
          "GJ": "Gujarat", "HP": "Himachal Pradesh", "HR": "Haryana", "JH": "Jharkhand", "JK": "Jammu and Kashmir", "KA": "Karnataka",
          "KL": "Kerala", "LA": "Ladakh", "MH": "Maharashtra", "ML": "Meghalaya", "MN": "Manipur", "MP": "Madhya Pradesh", "MZ": "Mizoram",
          "NL": "Nagaland", "OR": "Odisha", "OD": "Odisha", "PB": "Punjab", "PY": "Puducherry", "RJ": "Rajasthan", "SK": "Sikkim",
          "TN": "Tamil Nadu", "TG": "Telangana", "TS": "Telangana", "TR": "Tripura", "UP": "Uttar Pradesh", "UR": "Uttarakhand",
          "UT": "Uttarakhand", "WB": "West Bengal"}
_STATE = re.compile(r"\b(" + "|".join(sorted({*STATES.values(), "New Delhi", "Orissa", "Pondicherry"}, key=len, reverse=True)) + r")\b", re.I)
CIN = re.compile(r"\b([LU])\s?(\d{5})\s?([A-Z]{2})\s?((?:19|20)\d\d)\s?(PLC|PTC|GOI|SGC|OPC|NPL|FLC|FTC|GAP|GAT|ULL|ULT)\s?(\d{6})\b")
_DIN = re.compile(r"(?<!\d)([01]\d{7})(?!\d)")
_COMPANY = re.compile(r"((?:[A-Z][\w&'’.()-]*\s+){1,8}?(?:LIMITED|Limited|LTD\.?|Ltd\.?))(?!\s+Liability)")
_FORMERLY = re.compile(r"(?:formerly|previously|erstwhile)\s*(?:known\s+as|named)?\s*[:\-]?\s*[\"'“‘]?\s*(?:M/s\.?\s*)?((?:[A-Z][\w&'’.-]*\s+){1,8}?(?:LIMITED|Limited|LTD\.?|Ltd\.?|LLP))", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_SITE = re.compile(r"\b(?:https?://)?(www\.[\w-]+(?:\.[\w-]+)+)", re.I)
_PHONE = re.compile(r"(?:tel(?:ephone)?|phone|contact|mobile)[\w\s./]*[:\-]\s*(\+?[\d][\d\s()/-]{7,16}\d)", re.I)
_SHARES = re.compile(r"(\d[\d,]{3,})\s*(?:\([^)]{3,80}\)\s*)?(?:fully\s+paid[- ]up\s+)?(?:equity\s+)?shares?\s+(?:having\s+|with\s+)?(?:of\s+)?(?:a\s+)?(?:face\s+value\s+)?(?:of\s+)?"
                     r"(?:₹|rs\.?|inr)\s*\.?\s*(\d+(?:\.\d+)?)", re.I)
_PERSON = r"(?:(?:Mr|Mrs|Ms|Miss|Dr|Shri|Smt|CS|CA)\.?\s+)?[A-Z][a-zA-Z.'’-]*(?:\s+[A-Z][a-zA-Z.'’-]*){0,4}"
_ROLE = re.compile(r"\b((?:chairman|chairperson|chairwoman)?\s*(?:cum|and|&)?\s*(?:(?:joint |deputy )?managing director|whole[- ]?time director|executive director(?! *-? *independent)|"
                   r"non[- ]?executive\s*,?\s*(?:and |& )?(?:non[- ]?independent|independent)?\s*(?:woman )?(?:director|chairman)|"
                   r"(?:additional |nominee |independent |woman |professional )*director)(?:\s*(?:cum|and|&)\s*(?:chairman|chairperson|chief (?:executive|financial) officer|ceo|cfo))?)", re.I)
_KMP = re.compile(r"\b(chief financial officer|chief executive officer|company secretary(?:\s*(?:and|&|cum)\s*compliance officer)?|chief operating officer|chief technology officer)\b", re.I)


@dataclass
class Text:
    page: int
    kind: str
    raw: str            # as stored, cells joined by " | "

    @property
    def text(self) -> str:
        return "   ".join(cells_of(self.raw))


def texts(pages: Iterable[Page]) -> list[Text]:
    return [Text(p.number, b.kind, b.text) for p in pages for b in p.blocks if b.text.strip()]


def _quote(t: Text, a: int, b: int) -> str:
    """The sentence around a match; a whole row, because a row is one statement."""
    if t.kind == "row" or len(t.raw) <= 260:
        return t.raw
    s = t.raw
    lo = max((m.end() for m in re.finditer(r"[.;:]\s+", s[:a])), default=0)
    hi = next((m.start() + 1 for m in re.finditer(r"[.;](?=\s|$)", s) if m.start() >= b), len(s))
    return s[max(lo, a - 200):min(hi, b + 200)].strip()


def _first(ts: list[Text], rx: str, kind: str, field: str, value=lambda m: m.group(1).strip(), weight: int = 2, flags: int = re.I) -> list[Fact]:
    out = []
    for t in ts:
        for m in re.finditer(rx, t.text, flags):
            v = value(m)
            if v:
                out.append(Fact(kind, field, v, m.group(1).strip() if m.groups() else str(v), t.page, _quote(t, m.start(), m.end()), weight=weight))
    return out


# ------------------------------------------------------------------ identity

def identity(ts: list[Text]) -> list[Fact]:
    out: list[Fact] = []
    cins = [(t, m) for t in ts for m in CIN.finditer(t.text)]
    ours = ""
    if cins:
        count = Counter("".join(m.groups()) for _, m in cins)
        first = "".join(cins[0][1].groups())
        ours = max(count, key=lambda c: (count[c] + 2 * (c == first)))
        out += [Fact("identity", "cin", ours, m.group(0), t.page, _quote(t, *m.span()), weight=3) for t, m in cins if "".join(m.groups()) == ours]
    names = _names(ts, [t for t, m in cins if "".join(m.groups()) == ours])
    now = {same_name(f.value) for f in names if f.weight == max(n.weight for n in names)}
    for t in ts:
        for m in _FORMERLY.finditer(t.text):
            name = _case(re.sub(r"\s+", " ", m.group(1)))
            if same_name(name) not in now or len(now) > 1:
                out.append(Fact("identity", "formerName", name, m.group(1), t.page, _quote(t, *m.span()), of=name, weight=3))
        if m := re.match(r"\s*former names?\s*[:\-]\s*(.+?(?:limited|ltd\.?|llp))", t.text, re.I):
            out.append(Fact("identity", "formerName", _case(m.group(1).strip()), m.group(1), t.page, t.raw, of=m.group(1).strip(), weight=3))
    before = {same_name(f.value) for f in out if f.field == "formerName"}
    out += [f for f in names if same_name(f.value) not in before] or names
    year = next((int(f.value[8:12]) for f in out if f.field == "cin"), None)
    began = _dated(ts, "incorporationDate", r"date of incorporation|originally incorporated|certificate of incorporation|incorporated (?:as|on|under)", r"fresh|conver|consequent|subsequent")
    out += [f for f in began if year is None or f.value.startswith(str(year))] or began       # the CIN holds the year
    out += _dated(ts, "conversionToPublicDate", r"date of conversion|fresh certificate of incorporation|limited company:", r"resolution|name of (?:our|the) company was changed")
    out += _office(ts)
    out += _contact(ts, next((f.value for f in out if f.field == "legalName"), ""))
    state = "|".join(re.escape(x) for x in sorted(set(STATES.values()) | {"New Delhi"}, key=len, reverse=True))
    out += _first(ts, rf"(Registrar of Companies,\s*(?:[A-Z][a-z]+,\s*)?(?:{state})(?:\s*(?:,|and|&)\s*(?:{state}))*)", "identity", "rocOffice", flags=0)
    return _one_state(out)


def _one_state(facts: list[Fact]) -> list[Fact]:
    """"Registrar of Companies, Manesar, Haryana" and "…, Haryana" are one office."""
    rocs = [f for f in facts if f.field == "rocOffice"]
    for f in rocs:
        f.value = min((g.value for g in rocs if g.value.split(",")[-1] == f.value.split(",")[-1]), key=len)
    return facts


def _names(ts: list[Text], near: list[Text]) -> list[Fact]:
    """The company's own name stands beside its own CIN, or behind a label that says so."""
    out = []
    for t in ts:
        if m := re.match(r"\s*(?:legal name|name of (?:the )?(?:company|issuer))\b[^:\-]{0,20}[:\-]\s*(.+?(?:limited|ltd\.?))\s*$", t.text, re.I):
            out.append(Fact("identity", "legalName", _case(m.group(1)), m.group(1), t.page, t.raw, weight=4))
    index = {id(t): i for i, t in enumerate(ts)}
    for t in near[:3]:
        i = index[id(t)]
        for u in (t, *reversed(ts[max(0, i - 4):i])):
            text = _FORMERLY.sub(" ", u.text)
            if u is not t and u.kind == "row" and is_row(u.raw):           # a line of somebody's table
                continue
            if not re.match(r"\s*former", text, re.I) and (m := _COMPANY.search(text)) and not _INSTITUTION.search(m.group(1)):
                name = re.sub(r"^(?:for|of|by|the)\s+", "", m.group(1), flags=re.I)
                out.append(Fact("identity", "legalName", _case(name), name, u.page, u.raw if len(u.raw) < 260 else name, weight=3))
                break
    return out


_INSTITUTION = re.compile(r"\b(?:bse|nse|stock exchange|bank|depositor(?:y|ies)|nsdl|cdsl|registrar|exchange of india)\b", re.I)
_SMALL = {"of", "and", "for", "the", "in", "to", "or", "by", "on", "at", "with", "from"}


def _case(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip(" '\"“”‘’")
    if not name.isupper():
        return name
    return " ".join(w.lower() if i and w.lower() in _SMALL else w if len(w) <= 2 or not re.search(r"[AEIOUY]", w) else w.capitalize()
                    for i, w in enumerate(name.split()))


def _dated(ts: list[Text], field: str, rx: str, unless: str | None) -> list[Fact]:
    out = []
    for t in ts:
        for m in re.finditer(rx, t.text, re.I):
            after = t.text[m.start():m.start() + 330]
            stop = re.search(r"(?<!No)(?<!Ltd)\.\s+(?=[A-Z])", after)
            after = after[:stop.start()] if stop else after
            found = periods.dates(after)
            if not found or (unless and re.search(unless, after[:found[0][0]], re.I)) or not 1900 < found[0][2].year < 2040:
                continue
            a, b, d = found[0]
            if a > 260:
                continue
            labelled = len(t.text) < 120
            out.append(Fact("identity", field, d.isoformat(), after[a:b], t.page, _quote(t, m.start(), m.start() + b), weight=4 if labelled else 2))
            break
    return out


def _office(ts: list[Text]) -> list[Fact]:
    out = []
    for i, t in enumerate(ts):
        m = re.search(r"\bregistered office(?:\s+of (?:the|our) company)?(?:\s+(?:address|is (?:situated|located) at))?\s*[:\-]?\s*", t.text, re.I)
        if not m or re.search(r"chang|shift|jurisdiction", t.text[:m.start()][-60:], re.I):
            continue
        rest = t.text[m.end():]
        quote, page = t.raw, t.page
        if len(rest) < 25:                                  # a heading, with the address on the lines under it
            for u in ts[i + 1:i + 5]:
                if u.page != t.page or re.match(r"\s*\d\.\s+[A-Z ]+$|.*\b(?:website|telephone)\s*:", u.text, re.I):
                    break
                rest, quote = f"{rest} {u.text}", f"{quote}\n{u.raw}"
                if re.search(r"\b[1-9]\d{5}\b", u.text):
                    break
        if (a := address(rest)):
            shown = a.pop("shown")
            out.append(Fact("identity", "registeredOffice", a, shown, page, quote if len(quote) < 400 else shown, weight=3 if len(rest) < 200 else 2))
    pins = Counter(f.value["pincode"] for f in out)
    ours = pins.most_common(1)[0][0] if pins else None
    for f in out:                                           # the registered office of a bank or of the other side in a case
        if f.value["pincode"] != ours and pins[ours] >= 2 * pins[f.value["pincode"]] + 1:
            f.weight = 0
    return out


def address(text: str) -> dict | None:
    """Line, city, State and PIN code. Nothing is returned without a PIN code and a State."""
    pin = re.search(r"\b([1-9]\d{2}\s?\d{3})\b", text[:330])
    if not pin:
        return None
    end = pin.end() + (len(m.group(0)) if (m := re.match(r"\s*,?\s*india\b", text[pin.end():], re.I)) else 0)
    lead = re.match(r"(?:[^\d,]{0,90}?\b(?:at|is|are|address)\b|[^\d,]{0,60}?:)\s*(?=\S)", text)           # "of the Company is situated at"
    if lead:
        text, end, pin = text[lead.end():], end - lead.end(), re.search(r"\b([1-9]\d{2}\s?\d{3})\b", text[lead.end():])
    whole = re.sub(r"\s+", " ", text[:end]).strip(" ,.-:")
    body = re.sub(r"\bindia\b|" + re.escape(pin.group(1)), " ", text[:pin.end()], flags=re.I)
    states = list(_STATE.finditer(body))
    if not states:
        return None
    parts = [p.strip(" .-–") for p in re.split(r",|\s[-–]\s", re.sub(r"\s+", " ", body[:states[-1].start()])) if p.strip(" .-–")]
    state = states[-1].group(1).title().replace(" And ", " and ")
    if not parts:
        return None
    city = parts.pop() if len(parts) > 1 else ("New Delhi" if "delhi" in state.lower() else "")
    return {"line1": ", ".join(parts), "city": city, "state": "Delhi" if state == "New Delhi" else state,
            "pincode": pin.group(1).replace(" ", ""), "shown": whole}


_OTHERS = re.compile(r"sebi|bse|nse|mca\.gov|registrar|rta|investor|scores|\bipo@|mbd@|nsdl|cdsl|rbi", re.I)


def _contact(ts: list[Text], name: str) -> list[Fact]:
    """The company's own addresses, told from its advisers' by the words of its name."""
    words = [w for w in re.findall(r"[a-z]{4,}", name.lower()) if w not in ("limited", "private", "india", "international", "industries")]
    def own(s: str) -> bool:
        host = re.sub(r"[^a-z]", "", s.lower().split("@")[-1].removeprefix("www."))
        return any(w[:6] in host for w in words) if words else not _OTHERS.search(s)
    out = []
    for t in ts:
        for m in _SITE.finditer(t.text):
            if own(m.group(1)) and "@" not in t.text[max(0, m.start() - 1):m.start()]:
                out.append(Fact("identity", "website", m.group(1).lower(), m.group(1), t.page, _quote(t, *m.span())))
        mine = [m for m in _EMAIL.finditer(t.text) if own(m.group(0))]
        for m in mine:
            who = re.search(r"cfo|director|\bmd@", m.group(0), re.I)
            out.append(Fact("identity", "email", m.group(0).lower(), m.group(0), t.page, _quote(t, *m.span()), weight=1 if who else 3 if re.search(r"compliance|cs@|secretar", m.group(0), re.I) else 2))
            if (p := _PHONE.search(t.text)) and abs(p.start() - m.start()) < 160:
                out.append(Fact("identity", "telephone", re.sub(r"\s+", " ", p.group(1)), p.group(1), t.page, _quote(t, *p.span())))
        for m in re.finditer(rf"({_PERSON})\s*,?\s*(?:\(|is the |as the |-)?\s*(Company Secretary\s*(?:and|&|cum)\s*(?:the\s+)?Compliance Officer)", t.text):
            who = m.group(1).strip()
            if _is_person(_strip_title(who)):
                out.append(Fact("identity", "complianceOfficer", {"name": _strip_title(who), "designation": "Company Secretary and Compliance Officer"},
                                m.group(0), t.page, _quote(t, *m.span()), weight=3))
    keep = Counter(f.value for f in out if f.field in ("website", "email", "telephone"))
    for f in out:                                           # the address used most is the one to print
        if f.field in ("website", "email", "telephone"):
            f.weight = f.weight * 100 + keep[f.value]
    best = {n: max((f.weight for f in out if f.field == n), default=0) for n in ("website", "email", "telephone")}
    out = [f for f in out if f.field not in best or f.value == next(g.value for g in out if g.field == f.field and g.weight == best[f.field])]
    for f in out:
        f.weight = min(f.weight, 3)
    return out


def _strip_title(n: str) -> str:
    return re.sub(r"^(?:Mr|Mrs|Ms|Miss|Dr|Shri|Smt|CS|CA)\.?\s+", "", re.sub(r"\s+", " ", n)).strip(" ,.-")


# ------------------------------------------------------------------ share capital

_AUTHORISED = r"authori[sz]ed\s+(?:equity\s+)?(?:share\s+)?capital"
_PAID_UP = r"issued,?\s*subscribed\s*(?:and|&)\s*(?:fully\s+)?paid[- ]*up|paid[- ]up\s+(?:equity\s+)?(?:share\s+)?capital"


def capital(ts: list[Text], tables: list[Table]) -> list[Fact]:
    """Authorised and paid-up capital from "N equity shares of ₹F each": shares times face value needs no unit."""
    out: list[Fact] = []
    for i, t in enumerate(ts):
        said = list(re.finditer(f"({_AUTHORISED})|({_PAID_UP})", t.text, re.I))
        if not said or re.search(r"after\s+(?:the|this)\s+(?:issue|offer)|increase|incorporated with|from\s+₹|clause|divided into\b.*\bto\b", t.text, re.I):
            continue
        for k, m in enumerate(said):
            end = said[k + 1].start() if k + 1 < len(said) else len(t.text)
            found, u = _SHARES.search(t.text[:end], m.end()), t
            for u2 in ts[i + 1:i + 3] if not found and k == len(said) - 1 else []:
                if u2.page - t.page > 1 or re.search(r"after the|authori[sz]ed|issued,|present issue|upto", u2.text, re.I):
                    break
                if found := _SHARES.search(u2.text):
                    u = u2
                    break
            if not found:
                continue
            n, face = int(found.group(1).replace(",", "")), Decimal(found.group(2))
            w = 4 if t.kind == "heading" or found.start() - m.end() < 90 else 2
            quote = _quote(t, m.start(), found.end()) if u is t else f"{t.raw}\n{u.raw}" if len(t.raw) + len(u.raw) < 400 else _quote(u, *found.span())
            if m.group(1):
                out.append(Fact("capital", "authorizedCapitalMn", _money(n * face), found.group(0), u.page, quote, weight=w))
            else:
                out += [Fact("capital", "sharesOutstanding", n, found.group(0), u.page, quote, weight=w),
                        Fact("capital", "faceValue", _money(face, 1), found.group(0), u.page, quote, weight=w)]
    return out + holders(tables) + history(tables)


def _money(v: Decimal, per: int = 10 ** 6) -> Decimal:
    v = v / per
    return v.quantize(Decimal("0.0001")).normalize() if v else Decimal(0)


class _Named:
    """A table whose columns are asked for by heading, the label columns included."""

    def __init__(self, t: Table):
        self.names = [*t.leads, *t.heads] if t.leads else [t.lead, *(t.apart or t.heads)]
        self.rows: list[tuple[Row, list[str]]] = []
        for r in t.rows:
            parts = (r.parts + [""] * len(t.leads))[:len(t.leads)] if t.leads else [r.label]
            self.rows.append((r, [*parts, *((c or "") for c in r.cells)]))

    def col(self, rx: str, unless: str = "") -> int | None:
        for i, name in enumerate(self.names):
            bare = re.sub(r"\([^)]*\)?", " ", name)          # "Shares held (face value of ₹10 each)" is not a face value
            if re.search(rx, bare, re.I) and not (unless and re.search(unless, bare, re.I)):
                return i
        return None


def _at(row: list[str], i: int | None) -> str:
    return row[i].strip() if i is not None and i < len(row) else ""


_CATEGORY = [("promoter_group", re.compile(r"promoters?['’]?s?\s*(?:group|relative)|group of promoter", re.I)), ("promoter", re.compile(r"\bpromoters?\b", re.I)),
             ("public", re.compile(r"\bpublic\b|non[- ]promoter", re.I))]
_HELD = r"shares?\s*held|(?:no|nos|number)\b\.?s?\s*(?:of\s*)?[^%]{0,40}\bshares\b|^\W*(?:equity\s+)?shares\W*$|shareholding$"
_NOT_HELD = r"%|holders|folio|price|cumul|allot|pledge|lock|post[- ]?(?:issue|offer)|voting|warrant|convert|partly|underlying|demat|as a "
_GROUP = re.compile(r"\btotal\b|individuals?\b.*(?:family|holding|capital)|\bgovernment|institution|\bany other|^category|bodies corporate|\btrusts?\b|"
                    r"\bforeign\b|^\W*indian\W*$|^\W*(?:the )?public\W*$|promoters?\s*(?:&|and)\s*promoters?|^\W*promoters?(?: group)?\W*$|nbfc|mutual fund|"
                    r"beginning|\bend of\b|allotment|bonus|increase|incorporat", re.I)


def _category(text: str) -> str:
    return "either" if re.search(r"promoters?\s*(?:&|and)\s*(?:the\s+)?promoters?", text, re.I) else next((c for c, rx in _CATEGORY if rx.search(text)), "")


def holders(tables: list[Table]) -> list[Fact]:
    """Who holds how many shares. A filing lists holders for several dates: only today's list counts."""
    out: list[Fact] = []
    section = ""
    for t in tables:
        n = _Named(t)
        who, held = n.col(r"\bname\b|share\s?holder|\bmember|promoter", r"no\b|number|%"), n.col(_HELD, _NOT_HELD)
        around = f"{t.title} {t.lead}"
        if not t.continued:
            section = ""
        section = _category((t.caption or t.title).split(":")[-1][-48:]) or section
        if who is None or held is None or who == held or n.col(r"nature|\bdate\b|allot|transfer") is not None \
                or re.search(r"\b(?:year|days?|months?)s?\s+prior|weighted|average cost|peer|listed compan", around, re.I):
            continue
        kind = n.col(r"category|\btype\b", r"share\s?holder")
        today = bool(re.search(r"as on (?:the )?date", around, re.I))
        for r, row in n.rows:
            if r.heading:
                section = _category(r.label) or section
                continue
            shares = amount(_at(row, held))
            label = re.sub(r"^\(?(?:\d{1,3}|[a-z])[.)]\s*|^\d{1,3}\s+", "", (r.parts[0] if not t.leads and r.parts else _at(row, who)))
            said = _category(_at(row, kind)) or (_category(" ".join(r.parts[1:])) if not t.leads else "")
            if not said and (m := re.search(r"\s(promoter group|promoter|public)$", label, re.I)):
                label, said = label[:m.start()], _category(m.group(1))
            if shares is None or shares != shares.to_integral() or shares < 1 or _GROUP.search(label) and not re.match(r"other public", label, re.I) \
                    or not re.search(r"[A-Za-z]{2}", label) or len(label) > 90:
                continue
            pct = next((c for i, c in enumerate(row) if i != held and "%" in c), "")
            out.append(Fact("capital", "holders", {"name": _strip_title(label), "category": said or section, "shares": int(shares)},
                            f"{_at(row, held)} shares{f' ({pct})' if pct else ''}", t.page, r.quote, of=label, weight=3 + today))
    return _sorted_out(out)


def _sorted_out(found: list[Fact]) -> list[Fact]:
    """The category of each holder, put together from every list. "Promoters and promoter group" says one of the two."""
    said: dict[str, set[str]] = {}
    for f in found:
        said.setdefault(same_name(f.value["name"]), set()).add(f.value["category"])
    insiders = any(c & {"promoter", "promoter_group", "either"} for c in said.values())
    for f in found:
        c = said[same_name(f.value["name"])] - {""}
        f.value["category"] = next((x for x in ("promoter", "promoter_group", "public") if x in c), None) or ("promoter_group" if "either" in c else "")
        if not f.value["category"] and insiders:
            f.value["category"], f.problem = "public", "Taken as public: the documents do not name this holder among the promoters or their group."
    return found


def history(tables: list[Table]) -> list[Fact]:
    """The build-up of share capital, one allotment a row."""
    out = []
    for t in tables:
        n = _Named(t)
        when, nature = n.col(r"\bdate\b"), n.col(r"nature|reason|particulars|type of allotment")
        count = n.col(r"(?:no|nos|number)\b\.?s?\s*(?:of\s*)?.{0,24}shares|shares\s*(?:allotted|issued)", r"cumul|price|value|total|post|pre\b|%")
        if when is None or nature is None or count is None or re.search(r"name of (?:the )?promoter|build[- ]?up of (?:the )?promoter|authori[sz]ed", f"{t.title[-200:]} {t.lead}", re.I):
            continue
        price, face = n.col(r"(?:issue|allotment|transfer).{0,12}price|\bprice\b"), n.col(r"face")
        paid = n.col(r"consideration", r"price|value")
        for r, row in n.rows:
            shares = amount(_at(row, count)) if not r.heading else None
            if not shares or shares != shares.to_integral() or shares < 1:
                continue
            dates = periods.dates(_at(row, when))
            first = bool(re.search(r"incorporation", _at(row, when), re.I))
            if not dates and not first:
                continue
            said = _at(row, nature)
            if when == nature and dates:                    # both printed in one column
                said = said[:dates[0][0]] + said[dates[0][1]:]
            said = re.sub(r"\s+", " ", said).strip(" ,-|")
            bonus = bool(re.search(r"bonus", said, re.I))
            how = _at(row, paid)
            item: dict = {"date": dates[0][2].isoformat() if dates else None, "shares": int(shares), "nature": said or None,
                          "considerationKind": "bonus" if bonus else "other_than_cash" if re.search(r"other than cash|swap|gift", f"{how} {said}", re.I) else "cash"}
            for key, i in (("issuePrice", price), ("faceValue", face)):
                if (v := amount(_at(row, i))) and not (bonus and key == "issuePrice"):
                    item[key] = v
            out.append(Fact("capital", "shareCapitalHistory", item, f"{_at(row, count)} shares", t.page, r.quote, of=f"{item['date'] or 'incorporation'} {int(shares)}",
                            weight=3 if said else 2))
    return out


# ------------------------------------------------------------------ board and key people

_CARD = {"din": r"DIN(?: No\.?)?", "designation": r"(?:Current )?Designation", "age": r"Age", "born": r"(?:Date of Birth|DOB)", "father": r"Father(?:[’']?s)? Name",
         "pan": r"PAN(?: No\.?)?", "nationality": r"Nationality", "address": r"(?:Residential )?Address", "experience": r"Experience", "occupation": r"Occupation",
         "qualification": r"(?:Educational )?Qualifications?", "termExpiry": r"Date of expiration of current term|Term expires on", "term": r"Period of directorship|(?:Current )?Term",
         "dateOfAppointment": r"(?:Original )?Date of (?:original |first )?(?:appointment|joining)", "other": r"Other Directorships?"}
_LABELS = re.compile(r"(?<![\w-])(?:" + "|".join(f"(?P<{k}>{rx})" for k, rx in _CARD.items()) + r")\s*(?::|(?<=DIN)\s*-)\s*")


def people(ts: list[Text], tables: list[Table], company: str = "") -> list[Fact]:
    gone = _left_office(tables)
    out = _board_tables(tables) + _cards(ts)
    out += _officers(ts, tables, company)
    for f in out:
        if f.field == "kmp" and same_name(f.value["name"]) in gone.get(_office_of(f.value["designation"]), set()):
            f.weight = 0
    return out


def _office_of(role: str) -> str:
    return next((k for k, rx in (("secretary", r"secretary"), ("cfo", r"financial"), ("ceo", r"executive officer")) if re.search(rx, role, re.I)), role.lower())


def _board_tables(tables: list[Table]) -> list[Fact]:
    out = []
    for t in tables:
        n = _Named(t)
        din, name, role = n.col(r"\bDIN\b|director identification"), n.col(r"\bname\b"), n.col(r"designation|category|position|\bstatus\b")
        if din is None or name is None or role is None or len({din, name, role}) < 3 or re.search(r"\bother\b.{0,30}directorship|group compan|disqualif", t.lead, re.I):
            continue
        since, home = n.col(r"date of (?:original )?(?:joining|appointment)|appointed"), n.col(r"address")
        for r, row in n.rows:
            m, who = _DIN.search(_at(row, din).replace(" ", "")), _strip_title(_at(row, name))
            office = _ROLE.search(_at(row, role))
            if not m or not office or not _is_person(who):
                continue
            when = periods.dates(_at(row, since))
            out.append(_director(who, m.group(1), _at(row, role) if len(_at(row, role)) < 70 else office.group(1), when[0][2].isoformat() if when else None,
                                 t.page, r.quote, 4, {"address": _at(row, home) or None}))
    return out


def _cards(ts: list[Text]) -> list[Fact]:
    """The long form of a director: name, then DIN:, Designation:, Age:, Address: and the rest."""
    out: list[Fact] = []
    i = 0
    while i < len(ts):
        t = ts[i]
        i += 1
        text = "\n".join(cells_of(t.raw))
        m = re.search(r"\bDIN\s*(?:No\.?)?\s*[:\-]?\s*([01]\d{7})(?!\d)", text)
        if t.kind == "row" and not m and (p := _DIN.search(text)) and (r := _ROLE.search(t.text)):      # one line of a table without borders
            left = [_strip_title(re.sub(r"^\W*\d{1,2}[.)]?\s*", "", x)) for x in re.split(r"\s{3,}|\n", _ROLE.sub("\n", text.replace(p.group(1), "\n"), count=1))]
            who, when = next((x for x in left if _is_person(x)), None), periods.dates(text)
            if who:
                out.append(_director(who, p.group(1), r.group(1), when[0][2].isoformat() if when else None, t.page, t.raw, 3))
            continue
        if not m:
            continue
        before = [x for x in (_strip_title(x) for x in re.split(r"\n|\s{3,}", text[:m.start()])) if x]
        name = next((x for x in reversed(before) if _is_person(x)), None) or \
            next((x for u in reversed(ts[max(0, i - 3):i - 1]) if u.page >= t.page - 1 and _is_person(x := _strip_title(re.split(r"\s{3,}", u.text)[0]))), None)
        card = text[m.start():]
        while i < len(ts) and ts[i].page - t.page <= 1 and not re.search(r"\bDIN\b", ts[i].text) and _LABELS.search(ts[i].text) and len(card) < 3000:
            card += "\n" + "\n".join(cells_of(ts[i].raw))
            i += 1
        said = _labelled(card)
        role = _ROLE.search(said.get("designation", ""))
        if not name or not role:
            continue
        when = periods.dates(said.get("dateOfAppointment", ""))
        ends = periods.dates(said.get("termExpiry", ""))
        age = re.match(r"\D{0,3}(\d{2})\b", said.get("age", ""))
        born = periods.dates(said.get("born", ""))
        more = {"age": int(age.group(1)) if age else None, "dateOfBirth": born[0][2].isoformat() if born and born[0][0] < 4 else None,
                "occupation": said.get("occupation"), "nationality": said.get("nationality"), "address": said.get("address"), "qualification": said.get("qualification"),
                "experience": said.get("experience"), "termExpiry": ends[0][2].isoformat() if ends and ends[0][0] < 4 else None,
                "otherDirectorships": [x.strip(" .") for x in re.split(r"[•▪●➢]\s*|\n", "".join(re.findall(r"[•▪●➢].*", card))) if len(x.strip()) > 3] or None}
        out.append(_director(name, m.group(1), role.group(1), when[0][2].isoformat() if when else None, t.page, t.raw[:600], 3, more))
    return out


def _labelled(card: str) -> dict[str, str]:
    found = list(_LABELS.finditer(card))
    out: dict[str, str] = {}
    for m, after in zip(found, [*found[1:], None]):
        value = card[m.end():after.start() if after else len(card)].split("\n")[0 if m.lastgroup in ("nationality", "age") else slice(None)]
        text = re.sub(r"\s+", " ", value if isinstance(value, str) else " ".join(value)).strip(" .,;-")
        out.setdefault(m.lastgroup or "", re.split(r"\s*[•▪●➢]", text)[0])
    return out


def _left_office(tables: list[Table]) -> dict[str, set[str]]:
    """People the filing says have stopped: "Changes in our key managerial personnel"."""
    last: dict[tuple[str, str], tuple[str, bool]] = {}
    for t in tables:
        around = f"{t.title} {t.lead} {' '.join(t.heads)}"
        if not re.search(r"changes? in|cessation|resign|leaving|reason", around, re.I):
            continue
        for r, row in _Named(t).rows:
            who = next((x for x in map(_strip_title, row) if _is_person(x)), None)
            offices = {_office_of(m.group(1)) for m in _KMP.finditer(r.quote)}
            days = periods.dates(r.quote)
            if not who or not offices or not days:
                continue
            ended = bool(re.search(r"cessation|ceased|resign|vacat|till\b|completion of (?:tenure|term)", r.quote, re.I))
            day = max(d for _, _, d in days).isoformat()
            for o in offices:
                if day >= last.get((same_name(who), o), ("", False))[0]:
                    last[same_name(who), o] = day, ended
    out: dict[str, set[str]] = {}
    for (who, office), (_, ended) in last.items():
        if ended:
            out.setdefault(office, set()).add(who)
    return out


def _officers(ts: list[Text], tables: list[Table], company: str) -> list[Fact]:
    out = []

    def add(name: str, role: str, page: int, quote: str, weight: int) -> None:
        role = re.sub(r"\s+", " ", role).title().replace(" And ", " and ").replace("&", "and").replace(" Cum ", " cum ")
        out.append(Fact("people", "kmp", {"name": name, "designation": role}, role, page, quote, of=f"{_office_of(role)} {name}", weight=weight))
    first_word = re.escape(company.split()[0]) if company else r"\Z"
    for t in tables:
        names = [h for h in (*t.leads, *t.heads) if h]
        for r in t.rows if names and all(_KMP.search(h) and len(h) < 70 for h in names) else []:
            for head, cell in zip([*t.leads, *t.heads], [*r.parts, *r.cells]):      # the office as a heading, the person under it
                m = _KMP.search(head)
                who = re.match(rf"((?:(?:Mr|Mrs|Ms|CS|CA|Dr)\.?\s+)?[A-Z][\w.]*(?:\s+[A-Z][\w.]*){{0,3}}?)(?=\s+{first_word}\b|\s*[,(|]|\s+(?:Address|Tel|E-?mail)\b|\s*$)", cell or "", re.I if company.isupper() else 0)
                if m and who and _is_person(_strip_title(who.group(1))):
                    add(_strip_title(who.group(1)), m.group(1), t.page, r.quote[:500], 3)
    for t in ts:
        if re.search(r"w\.?e\.?f|with effect|\btill\b|resign|cessation|changes? in|appointment as|ceased|former|previous|chief financial officer.*chief financial officer", t.text, re.I):
            continue                    # who held the office when is another question
        for m in _KMP.finditer(t.text):
            name = None
            if t.kind == "row" and len(t.text) < 200:
                name = next((x for c in re.split(r"\s{3,}", t.text) if _is_person(x := _strip_title(re.sub(r"^\W*\d{1,2}[.)]?\s*", "", c)))), None)
            if not name:
                before = re.search(rf"({_PERSON})\s*,?\s*(?:\(|is (?:the|our)|as (?:the|our)|the|our|[-–:])?\s*$", t.text[:m.start()])
                name = _strip_title(before.group(1)) if before else None
            if name and _is_person(name) and len(name.split()) > 1:
                add(name, m.group(1), t.page, _quote(t, *m.span()), 3 if t.kind == "row" else 2)
    return out


def _is_person(x: str) -> bool:
    return bool(re.fullmatch(r"[A-Z][A-Za-z.'’]*(?:\s+[A-Z][A-Za-z.'’]*){0,4}", x)) and len(x) > 2 and not re.search(
        r"\b(?:directors?|limited|private|name|company|din|designation|officers?|secretary|board|committee|chair\w*|details|page|road|nagar|india|address|nil|none|ceo|cfo|cs|"
        r"appointment|promoters?|group|issuer?|act|rules?|regulations?|compliance|manager|registrar|key|managerial|personnel|total|our|the|whole|time|managing|executive|"
        r"independent|chief|financial|statutory|auditors?|sr|no|date|age|years?|public|shareholders?|equity|shares?)\b", x, re.I)


def _director(name: str, din: str, role: str, when: str | None, page: int, quote: str, weight: int, more: dict | None = None) -> Fact:
    role = re.sub(r"(?<=[Nn]on)-?\s+(?=[A-Z])", "-", re.sub(r"\s+", " ", role)).strip(" ,.-")
    role = role if not role.isupper() else role.title()
    value = {"name": name, "designation": role, "din": din, "dateOfAppointment": when} | {k: v for k, v in (more or {}).items() if v}
    return Fact("people", "directors", value, f"{role}, DIN {din}", page, quote, of=din, weight=weight)


# ------------------------------------------------------------------ objects of the issue

_PURPOSES = [
    ("general_corporate", r"general corporate"), ("issue_expenses", r"(?:issue|offer)(?: related)? expenses"),
    ("debt_repayment", r"re-?pay|pre-?pay|\bloans?\b|borrowing|indebted"), ("working_capital", r"working capital"),
    ("subsidiary_investment", r"subsidiar"), ("inorganic_growth", r"acqui(?:sition|ring) of (?:a |the )?(?:business|compan)|inorganic"),
    ("capex", r"capital expenditure|plant|machiner|equipment|setting up|construction|civil work|factory|outlet|expansion|purchase of|solar|building")]
_USES = re.compile(r"(?:objects|proceeds) (?:of|from) (?:the|this|our) (?:issue|offer|fresh)|net proceeds|utili[sz]ation of (?:the )?(?:funds|proceeds)|objects", re.I)


def objects(ts: list[Text], tables: list[Table]) -> list[Fact]:
    """What the money is for. A filing repeats the list: the fullest one is taken and the others are compared with it."""
    pages = {t.page for t in ts if _USES.search(t.text)}
    lists: list[tuple[tuple, list[Fact]]] = []
    at = {(t.page, t.raw): i for i, t in enumerate(ts)}
    single: list[Fact] = []
    for t in tables:
        if t.page not in pages and t.page - 1 not in pages or not t.unit:
            continue
        rows = [(r, _pick(_PURPOSES, r.label)) for r in t.rows if not r.heading]
        found = []
        for r, k in rows:
            v = printed(r.cells[0])
            if not k or v is None and k != "general_corporate" or v is not None and v < 0:
                continue
            words = re.sub(r"^\(?\d{1,2}[.)]?\s*", "", r.label).strip(" -*#")
            item = {"kind": k, "particulars": (_case(words.replace("--", "–")) if words.isupper() else words), "amountMn": _money(v * IN_MILLION[t.unit], 1) if v else None}
            i = at.get((t.page, r.quote))
            about = ts[i + 1] if i is not None and i + 1 < len(ts) else None
            if about and about.kind == "para" and len(about.text) > 60 and not about.text.startswith("*") and len(rows) == 1:
                item["briefDescription"] = about.raw
            found.append(Fact("objects", "items", item, f"{r.cells[0]} {t.unit}".strip() if v else "[●]", t.page, r.quote, of=k + same_name(words)[:90], weight=3))
        kinds = {f.value["kind"] for f in found}
        listed = "general_corporate" in kinds and len(kinds) > 1
        if len(rows) == 1:
            single += found
        elif listed or len(kinds) > 1 and _USES.search(f"{t.title[-300:]} {t.lead} {' '.join(t.heads)}"):
            lists.append(((listed, len(found), -t.page), found))
    if single and (not lists or len(single) > max(len(f) for _, f in lists)):      # each object under a line of its own
        lists.append(((True, len(single), 0), single))
    if not lists:
        return []
    lists.sort(key=lambda x: x[0], reverse=True)
    best = lists[0][1]
    out = list(best)
    for _, others in lists[1:]:
        for f in others:
            same = [g for g in best if g.value["kind"] == f.value["kind"]]
            twin = next((g for g in same if g.of == f.of), None) or next((g for g in same if g.value["amountMn"] == f.value["amountMn"]), None) or (same[0] if len(same) == 1 else None)
            if twin:
                f.of, f.weight = twin.of, 2
                out.append(f)
    return out


# ------------------------------------------------------------------ litigation and approvals

_WHO = [("promoters", r"promoter(?!.{0,20}other than)"), ("subsidiaries", r"subsidiar"), ("group_companies", r"group compan"), ("kmp", r"\bkmps?\b|key manag"),
        ("senior_management", r"senior manag"), ("directors", r"director"), ("company", r"compan|issuer")]
_WHAT = [("criminal", r"criminal"), ("sebi_exchange_disciplinary_5yr", r"disciplinary|sebi or stock"), ("tax", r"\btax"),
         ("statutory_regulatory", r"statutory|regulatory"), ("material_civil", r"civil|material")]
_CASE = r"(?:case|appeal|complaint|suit|petition|reference)\s*(?:no|number)\b"


def legal(ts: list[Text], tables: list[Table]) -> list[Fact]:
    return _summary(tables) + _matters(ts) + _approval_tables(tables) + _approvals(ts) + _materiality(ts)


def _materiality(ts: list[Text]) -> list[Fact]:
    out = []
    for t in ts:
        m = re.search(r"materiality policy[^.]{0,120}?\bboard\b(?: (?:of directors )?on [\w ,]{6,24}\)?)?", t.text, re.I)
        rule = re.search(r"[^.]*\b(?:material(?:ity)?)\b[^.]*?\b\d+(?:\.\d+)?\s*(?:%|per cent)[^.]*\.", t.text[m.end():] if m else "", re.I)
        when = periods.dates(t.text[m.start():m.end()]) if m else []
        if rule:
            row = {"civilThresholdDescription": re.sub(r"\s+", " ", rule.group(0)).strip(" )")}
            if when:
                row["boardResolutionDate"] = when[0][2].isoformat()
            out.append(Fact("legal", "materialityPolicy", row, rule.group(0).strip()[:80], t.page, _quote(t, m.end(), m.end() + rule.end()), weight=3))
    return out


def _pick(options: list[tuple[str, str]], text: str) -> str | None:
    return next((k for k, rx in options if re.search(rx, text, re.I)), None)


def _party(text: str) -> str | None:
    """Whose cases a row is about. "Directors (other than Promoters)" are the directors."""
    return _pick(_WHO, re.sub(r"\(?\bother than\b.*", "", text, flags=re.I))


def _summary(tables: list[Table]) -> list[Fact]:
    """The table ICDR prescribes: a row for each party, a column for each kind of proceeding."""
    out = []
    for t in tables:
        what = [None if re.search(r"aggregate|amount", h, re.I) else _pick(_WHAT, h) for h in t.heads]
        if sum(w is not None for w in what) < 3:
            continue
        total = next((j for j, h in enumerate(t.heads) if re.search(r"aggregate|amount", h, re.I)), None)
        who = "company"
        for r in t.rows:
            who = _party(r.label) or who
            way = "by" if re.search(r"\bby\b", r.label, re.I) else "against" if re.search(r"against", r.label, re.I) else None
            if r.heading or not way:
                continue
            counts = [(w, amount(r.cells[j])) for j, w in enumerate(what) if w]
            live = [(w, n) for w, n in counts if n]
            whole = amount(r.cells[total]) if total is not None else None
            unit = unit_of(t, total) if total is not None else None
            for w, n in live:
                row = {"entityClass": who, "direction": way, "category": w, "count": int(n), "amountMn": None}
                problem = ""
                if whole and unit:
                    if len(live) == 1:
                        row["amountMn"] = _money(whole * IN_MILLION[unit], 1)
                    else:
                        problem = f"The table gives one amount for all kinds of case together: {r.cells[total]} {unit}."
                out.append(Fact("legal", "litigation", row, f"{int(n)} matter{'s' if n != 1 else ''}", t.page, r.quote, of=f"{who} {way} {w}", weight=4, problem=problem))
    return out


_ABOUT = re.compile(r"(?:litigations?|proceedings?|cases?|matters?|suits?)\b[^.:]{0,40}?\b(by|against|involving|filed by)\s+(?:the\s+|our\s+)?((?:[\w\s]){4,40})", re.I)
_KIND = re.compile(r"^\W*(?:\(?\w{1,4}[.)]\s*)*(criminal|civil|tax|material civil|(?:actions?|outstanding actions?) by (?:statutory|regulatory)|disciplinary|other (?:pending|material)|material|statutory|direct tax|indirect tax)\b[^.]{0,80}$", re.I)
_VERSUS = re.compile(r"\b(?:vs?\.?|versus)\b", re.I)
_DETAIL = {"forum": r"Court(?: Name)?|Forum|Authority|Before", "caseNumber": rf"{_CASE}\.?|C\.?\s?C\.? No\.?", "cnr": r"CNR No", "filedOn": r"Filed on|Date of filing|Filing date",
           "brief": r"Brief(?: facts?)?(?: of the case)?|Facts?(?: of the case)?", "status": r"(?:Current )?(?:stage|status)(?: of the case)?", "next": r"Next date(?: of hearing)?",
           "parties": r"Part(?:y|ies)", "amount": r"Amount(?: involved)?(?: \([^)]*\))?"}
_DETAILS = re.compile(r"(?<![\w-])(?:" + "|".join(f"(?P<{k}>{rx})" for k, rx in _DETAIL.items()) + r")(?:\s*:|(?<=CNR No)\.?\s*:?)\s*", re.I)


def _matters(ts: list[Text]) -> list[Fact]:
    """The chapter on litigation: headings that say whose cases follow and of what kind, then the cases.
    A heading may give the number of matters itself: "Tax proceedings (2 matters)"."""
    out: list[Fact] = []
    who = way = what = None
    title = ""
    case: list[Text] = []
    inside = False
    told: dict[tuple, list[Fact]] = {}

    def close() -> None:
        nonlocal case
        if case and who and what:
            f = _case_of(case, title, {"entityClass": who, "direction": way or "against", "category": what})
            if f:
                told.setdefault((who, way or "against", what), []).append(f)
        case = []
    for t in ts:
        text = t.text.strip()
        short = len(text) < 260 and not _DETAILS.match(text)
        counted = re.search(r"\((\d{1,3})\s*(?:matters?|cases?|proceedings?)\)", text[:200])
        m = _ABOUT.search(text) if short or counted else None
        if m and m.start() < 60 and _party(m.group(2)) and not re.match(r"\W*there (?:is|are)", text, re.I):
            close()
            who, way, inside = _party(m.group(2)), None if m.group(1).lower() == "involving" else m.group(1).lower().split()[-1], True
            what = _pick(_WHAT, text[m.end(1):]) or _pick(_WHAT, text[:m.start(1)]) or (what if re.match(r"\W*\w[.)]", text) else None)
            if n := counted:
                own = text[n.end():]
                out.append(Fact("legal", "litigation", {"entityClass": who, "direction": way or "against", "category": what, "count": int(n.group(1)), "amountMn": None,
                                                        "description": re.sub(r"\s+", " ", own).strip(" .:") or None}, text[:n.end()].strip(), t.page, _quote(t, m.start(), n.end()),
                                of=f"{who} {way or 'against'} {what}", weight=3))
            title = ""
            continue
        if re.search(r"\b(?:disposed|settled|closed|concluded|withdrawn)\b.{0,40}(?:proceedings|cases|matters|litigations?)", text, re.I) and short:
            close()
            inside = False                  # what is over is not outstanding
            continue
        if inside and short and (k := _KIND.match(text)):
            close()
            what = _pick(_WHAT, k.group(1)) or what
            continue
        if not inside:
            continue
        if _VERSUS.search(text) and len(text) < 260 and not _DETAILS.search(text):
            close()
            title = re.sub(r"^\W*\d{1,3}[.)]\s*", "", text)
            continue
        if re.search(rf"\b{_CASE}", text, re.I) and re.search(rf"\b{_CASE}", " ".join(x.text for x in case), re.I):
            close()
        if case or re.search(rf"\b{_CASE}|\bcourt(?: name)?\s*:", text, re.I):
            case.append(t)
        if len(case) > 60:
            close()
    close()
    for (who, way, what), cases in told.items():
        out += cases
        amounts = [c.value["amountMn"] for c in cases]
        heading = next((f for f in out if f.field == "litigation" and f.of == f"{who} {way} {what}"), None)
        if heading:
            heading.value["amountMn"] = sum(amounts) if None not in amounts and len(cases) == heading.value["count"] else None
        else:
            f = cases[0]
            out.append(Fact("legal", "litigation", {"entityClass": who, "direction": way, "category": what, "count": len(cases),
                                                    "amountMn": sum(amounts) if None not in amounts else None}, f"{len(cases)} described", f.page, f.quote,
                            of=f"{who} {way} {what}", how="added", weight=2))
    return [f for f in out if f.value.get("category")]


def _case_of(body: list[Text], title: str, base: dict) -> Fact | None:
    text = "\n".join(" ".join(cells_of(re.sub(rf"^({_CASE}\.?|[A-Z][\w ]{{2,24}}?):? \| ", r"\1: ", t.raw, flags=re.I))) for t in body)
    found = list(_DETAILS.finditer(text))
    said: dict[str, str] = {}
    for m, after in zip(found, [*found[1:], None]):
        said.setdefault(m.lastgroup or "", re.sub(r"\s+", " ", text[m.end():after.start() if after else len(text)]).strip(" .;|"))
    number = said.get("caseNumber", "")
    if not number:
        return None
    whole = re.match(r".{0,90}?\d[\w.]*\s?/\s?(?:19|20)\d\d(?!\d)(?:/[\w-]+)*|.{0,60}?\d[\w/.-]*", number)       # text may follow without a break
    if not whole:
        return None
    number = whole.group(0).strip(" .,")
    value = None
    if money := re.search(r"(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(?:/-)?\s*(lakhs?|lacs?|crores?|million)?", said.get("amount", ""), re.I):
        unit = unit_in(f"in {money.group(2)}") if money.group(2) else "rupee"
        if any(ch.isdigit() for ch in money.group(1)):
            value = _money(Decimal(money.group(1).replace(",", "")) * IN_MILLION[unit or "rupee"], 1)
    when = periods.dates(said.get("filedOn", ""))
    row = base | {"caseNumber": number, "forum": said.get("forum"), "parties": said.get("parties") or title or None, "filedOn": when[0][2].isoformat() if when else None,
                  "amountMn": value, "brief": (said.get("brief") or "")[:1200] or None, "status": (said.get("status") or "")[:300] or None}
    at = next((t for t in body if number[:12] in t.raw), body[0])
    return Fact("legal", "litigationDetails", {k: v for k, v in row.items() if v is not None or k == "amountMn"}, number, at.page, at.raw[:900], of=number, weight=3)


_LICENCE = [("incorporation", r"incorporation|conversion|listing|board|resolution|isin"), ("tax", r"\btax\b|gst|goods and services|permanent account|\bpan\b|\btan\b|professional tax"),
            ("labour", r"provident|esi|employees|labour|shops? (?:and|&) establishment|gratuity"), ("environment", r"pollution|environment|consent to|fire|hazardous"),
            ("intellectual_property", r"trade ?mark|patent|copyright|design reg"), ("business_specific", r"licen[cs]e|udyam|msme|factory|importer|iec|bis|fssai|iso|drug|registration|certificate")]
_STATUS = re.compile(r"\b(obtained|valid|applied(?: for)?|under process|pending|not (?:yet )?applied|not obtained)\s*$", re.I)


_NUMBERED = re.compile(r"[A-Z0-9][A-Z0-9/ .-]{5,40}")


def _approval_tables(tables: list[Table]) -> list[Fact]:
    """The chapter on government approvals: what, number, who gave it, from when, until when."""
    out = []
    names: list[str] = []
    for t in tables:
        n = _Named(t)
        if n.col(r"licen[cs]e|registration|approval|certificate|trade\s?mark|permission") is None:
            if not (names and t.leads and len(names) == len(n.names) and t.title and re.search(r"approval|licen|registration|certif", t.title, re.I)):
                names = []
                continue
            n.names = names                 # the next section of the same chapter, printed without its headings
        issued, until, giver = n.col(r"date of (?:issue|registration|grant)|issued? (?:date|on)"), n.col(r"expir|valid|renewal"), n.col(r"authority|issued by|department")
        number = n.col(r"(?:registration|licen[cs]e|certificate|application|reference|trade\s?mark)[\s/\w.]*\bno\b|\bnumber\b")
        what = n.col(r"nature|description|particulars|type|name of|licen[cs]e|approval", r"\bno\b|number|date")
        if number is None or issued is None and until is None or giver is None and until is None:
            continue
        names = n.names
        for r, row in n.rows:
            label = _at(row, what) if what is not None else ""
            mark = re.search(r"trade\s?mark", " ".join(n.names), re.I)
            given = re.sub(r"\s+", "" if re.fullmatch(r"[A-Z0-9 /.-]+", _at(row, number)) else " ", _at(row, number))
            if r.heading or not any(ch.isdigit() for ch in given):
                continue
            label = label or (f"Trade mark {given}" if mark else r.label)
            from_, to = periods.dates(_at(row, issued)), periods.dates(_at(row, until))
            item = {"approval": label, "category": "intellectual_property" if mark else _pick(_LICENCE, label) or "business_specific", "status": "obtained",
                    "registrationNumber": given}
            if re.search(r"applied|pending|under process|objected|opposed", " ".join(row), re.I):
                item["status"] = "applied"
            for k, v in (("authority", _at(row, giver)), ("issuedOn", from_[0][2].isoformat() if from_ else ""), ("validUntil", to[0][2].isoformat() if to else "")):
                if v and v != "-":
                    item[k] = v
            out.append(Fact("legal", "governmentApprovals", item, given, t.page, r.quote, of=f"{item['category']} {given}", weight=3))    # PAN and import code share a number
    return out


def _approvals(ts: list[Text]) -> list[Fact]:
    """A plain list with a status against each: "Goods and Services Tax registration | … | Obtained"."""
    out = []
    inside = 0
    for i, t in enumerate(ts):
        if re.search(r"\bapprovals?\b|\blicen[cs]es?\b", t.text, re.I) and (t.kind == "heading" or re.search(r"\bstatus\b", t.text, re.I)):
            inside = i
        if t.kind != "row" or not inside or i - inside > 60:
            continue
        raw = re.sub(r"(?<=[a-z])(?=(?:Obtained|Applied|Pending|Valid)\b)", " | ", t.raw)          # printed without a gap
        m = _STATUS.search(raw)
        cells = cells_of(raw)
        if not m or len(cells) < 2 or not _pick(_LICENCE, cells[0]) or re.match(r"approval\b", cells[0], re.I):
            continue
        s = m.group(1).lower()
        row = {"approval": cells[0], "category": _pick(_LICENCE, cells[0]),
               "status": "not_yet_applied" if s.startswith("not") else "applied" if re.match(r"applied|under|pending", s) else "obtained"}
        who = re.sub(_STATUS, "", " ".join(cells[1:])).strip(" |")
        if who:
            row["authority"] = who
        number = re.compile(re.escape(cells[0].split(" registration")[0].split(",")[0][:28]) + r"[^.\n]{0,60}?(?:--|:)\s*(?:GSTIN|PAN|IEC|No\.?|Code|Registration No\.?)?\s*:?\s*([A-Z0-9][A-Z0-9/-]{7,24})\b[^.]{0,30}?(?:issued\s+(?:on\s+)?)?", re.I)
        for u in ts[i + 1:i + 40]:
            if len(u.text) > 60 and (n := number.search(u.text)) and any(ch.isdigit() for ch in n.group(1)):
                row["registrationNumber"] = n.group(1)
                if d := periods.dates(u.text[n.end(1):n.end(1) + 40]):
                    row["issuedOn"] = d[0][2].isoformat()
                break
        out.append(Fact("legal", "governmentApprovals", row, m.group(1), t.page, t.raw, of=f"{row['category']} {row.get('registrationNumber') or same_name(cells[0])}", weight=3))
    return out
