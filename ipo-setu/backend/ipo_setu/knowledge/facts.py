"""Search the company's own answers: the data model itself, said in words.

"What is our authorised capital?" is answered neither by the law nor by a file but by what the
company has already entered. Each value keeps its path, so the screen can open the field and show
who entered it and from which document it was read. A figure that was worked out has no path.
"""
from __future__ import annotations

import re
from collections.abc import Iterator

from .. import cache, clock
from . import query as Q
from .rank import AHEAD, fiscal_years, is_column_word, light
from .textnorm import fold

_SECTION = {"identity": "Company details", "offer": "The issue", "intermediaries": "Appointed intermediaries",
            "business": "Your business", "financials": "Restated financials", "capitalStructure": "Capital structure",
            "people": "Directors and promoters", "objects": "Objects of the issue", "legal": "Litigation and approvals"}
_LABEL = {"patMn": "profit after tax", "pbtMn": "profit before tax", "ebitdaMn": "EBITDA", "authorizedCapitalMn": "authorised capital",
          "waca": "average cost of acquisition", "cin": "CIN", "din": "DIN", "pan": "PAN", "frn": "firm registration number",
          "faceValue": "face value per share", "statesCount": "number of states", "legalName": "registered company name",
          "pctOfIssueSize": "share of the issue size", "pctOfTotalExpenses": "share of all issue expenses"}
_ALSO = {"revenueFromOperationsMn": "turnover sales", "totalBorrowingsMn": "debt loans", "cin": "corporate identity number",
         "din": "director identification number", "patMn": "net profit", "sharesOutstanding": "paid up issued", "incorporationDate": "incorporated established founded",
         "directors": "board", "legalName": "called"}
_SKIP = {"meta", "assets", "evidence", "industry", "kpis", "narrative", "facilities", "statements", "annexures", "articlesProvisions", "governmentApprovals",
         "kind", "category", "entityClass", "direction", "archetype"}
_NAMES = ("name", "legalName", "label", "periodId", "particulars", "party", "sellerName", "holderName", "firmName", "title", "approval", "term", "heading", "state")
_LISTS = {"periods", "holders", "items", "directors", "promoters", "kmp", "verticals"}          # said by the item's own name
_ITEM = {"holders": "shareholder", "verticals": "business vertical", "promoterGroup": "member of the promoter group", "groupCompanies": "group company",
         "subsidiaries": "subsidiary", "items": "object of the issue", "offerForSale": "selling shareholder",
         "pledgedShares": "shareholder with pledged shares", "formerNames": "former name", "keyRegulations": "law that applies to the business",
         "topStatesByRevenue": "state with the most revenue", "transactions": "related party", "peerCompanies": "listed peer"}
_COUNTS = {"directors", "promoters", "kmp", "leadManagers", "subsidiaries", "groupCompanies", "verticals"}     # no "holders": the public is one line there
_ADDRESS = ("line1", "line2", "line3", "city", "district", "state", "pincode", "pinCode", "country")
_MONEY = {"revenueByPeriod", "orderBook", "remunerationByPeriod"}
_ROLES = {"leadManagers": "lead manager", "registrar": "registrar to the issue", "marketMaker": "market maker", "underwriters": "underwriter",
          "statutoryAuditor": "statutory auditor", "certifyingCA": "certifying chartered accountant", "legalCounsel": "legal counsel", "bankers": "banker to the issue"}
_BANKER = {"lead manager": "merchantbanker brlm", "legal counsel": "lawyer advocate legal advisor"}
_APPROVAL = "government approval approvals licence licences license licenses registration registrations permit permits permission permissions clearance certificate certificates consent held hold have number issued granted"
# What people call an approval besides its name in the document
_APPROVAL_ALSO = (("goods and services tax", "gst gstin"), ("permanent account number", "pan"), ("tax deduction", "tan"), ("importer", "iec import export"), ("provident fund", "epf pf epfo"),
                  ("state insurance", "esi esic"), ("food safety", "fssai food"), ("fssai", "food safety"), ("pollution", "environment environmental"), ("consent to", "pollution environment environmental"),
                  ("trade mark", "brand logo"), ("factor", "factory plant"), ("small and medium", "msme udyam"), ("udyam", "msme"))
_PLACE = {"office": "office", "manufacturing": "manufacturing facility", "warehouse": "warehouse"}
_PLACE_ALSO = {"manufacturing": "factory factories plant unit units works", "warehouse": "godown storage", "office": "registered corporate"}
# What people call a figure besides its label in the documents
_CALLED = {"revenue": "turnover sales income", "borrowings": "debt loans owe owed bank banks", "employees": "staff workers people payroll work works working employ",
           "customers": "concentration dependence depend", "suppliers": "concentration dependence depend", "freshissue": "issue issued size offer offered raise raising sell sold",
           "shares": "paid up total", "orderbook": "orders hand",
           "incorporated": "founded established started registered", "allotment": "allotted issued", "authorised": "authorized", "pat": "net profit loss", "exports": "abroad overseas foreign"}
_CASES = "litigation litigations case cases proceeding proceedings dispute disputes lawsuit court legal pending"
_USES = "object objects issue use used proceeds money funds spend purpose utilisation"
_NOTHING = {"company", "issuer", "name", "names", "firm", "business", "latest", "current", "present", "today", "now", "give", "show", "tell", "list", "much", "many",
            "last", "recent", "year", "years"}


def facts(issuer: dict) -> list[dict]:
    return cache.memo("told", issuer, lambda: list(_facts(issuer)))


def _facts(issuer: dict) -> Iterator[dict]:
    known = set()
    for f in (*_figures(issuer), *_people(issuer), *_places(issuer), *_approvals(issuer)):
        known.add(f["path"])
        yield f
    for f in _values(issuer):
        if f["path"] not in known:
            yield f


def _fact(path: str, section: str, label: str, value, shown_: str, *, of: str = "", also: str = "", measure: str = "") -> dict:
    return {"path": path, "section": section, "label": label, "of": of, "value": value, "shown": shown_, "also": also, "measure": measure}


def _rows(node) -> list[tuple[int, dict]]:
    return [(i, x) for i, x in enumerate(node or []) if isinstance(x, dict)] if isinstance(node, list) else []


def _figures(issuer: dict) -> Iterator[dict]:
    """The figures as the documents print them, with their unit and period."""
    from ..model import Issuer, money
    from ..prose.facts import sheet
    money_ = issuer.get("financials") or {}
    periods = {p.get("periodId"): i for i, p in _rows(money_.get("periods"))}
    kpis = {(k.get("name") or "").strip(): i for i, k in _rows(money_.get("kpis"))}
    all_ = sheet(Issuer(issuer)).facts
    for f in all_.values():
        if f.measure in ("period", "enddate"):
            continue
        said = all_[f"period.{f.period}"].value if f"period.{f.period}" in all_ else f.period
        path = re.sub(r"\.periods\[([^\]]+)\]", lambda m: f".periods[{periods.get(m[1], m[1])}]", f.source)
        path = re.sub(r"^financials\.kpis\[(.+)\]\.([^.\]]+)$", lambda m: f"financials.kpis[{kpis.get(m[1], m[1])}].byPeriod.{m[2]}", path)
        worked = path.startswith("computed")
        kind = f.measure.split(".")[0]
        yield _fact("" if worked else path, "Worked out from your figures" if worked else _SECTION.get(path.split(".")[0], ""),
                    f.label.removesuffix(f", {said}") if said else f.label, f.raw if f.raw is not None else f.value,
                    money(f.raw) if f.raw is not None and f.value.startswith("₹") and f.value.endswith(" million") else f.value,
                    of=said, also={"litigation": _CASES, "objects": _USES}.get(kind, _CALLED.get(f.measure, "")), measure=f.measure)


def _people(issuer: dict) -> Iterator[dict]:
    """Who holds which office: "independent director" is a value in the data, and what people ask for."""
    people = issuer.get("people") or {}
    for group, office in (("directors", "director"), ("kmp", "key managerial personnel"), ("seniorManagement", "senior management"), ("promoters", "promoter")):
        for i, p in _rows(people.get(group)):
            if p.get("name"):
                held = p.get("designation") or ", ".join(p.get("designations") or [])
                label, of = (office, held) if group == "promoters" else (held or office, "")
                yield _fact(f"people.{group}[{i}].name", _SECTION["people"], label, p["name"], p["name"], of=of,
                            also=office + (" board" if group == "directors" else "") + (" chief financial officer" if held.upper() == "CFO" else ""))
    for i, c in _rows(people.get("committees")):
        for j, p in _rows(c.get("members")):
            if p.get("name"):
                role = p.get("role") or "member"
                yield _fact(f"people.committees[{i}].members[{j}].name", _SECTION["people"], role, p["name"], p["name"], of=c.get("name") or "",
                            also="member members" + (" chair chairs chairman chairperson heads" if "chair" in role.lower() else ""))
    for key, office in _ROLES.items():
        node = (issuer.get("intermediaries") or {}).get(key)
        for i, p in enumerate(node if isinstance(node, list) else [node]):
            field = next((k for k in ("name", "firmName", "legalName") if p.get(k)), "") if isinstance(p, dict) else ""
            name = p[field] if field else p if isinstance(p, str) else ""
            if name:
                yield _fact(f"intermediaries.{key}" + (f"[{i}]" if isinstance(node, list) else "") + (f".{field}" if field else ""), _SECTION["intermediaries"],
                            office, name, name, also=_BANKER.get(office, ""))


def _places(issuer: dict) -> Iterator[dict]:
    for i, f in _rows((issuer.get("business") or {}).get("facilities")):
        if f.get("location"):
            kind = f.get("kind") or ""
            yield _fact(f"business.facilities[{i}]", _SECTION["business"], _PLACE.get(kind, "facility"), f,
                        f["location"] + (f" ({f['tenure']})" if f.get("tenure") else "") + (f": {f['detail']}" if f.get("detail") else ""),
                        also=f"facility facilities premises location address leased owned rent {_PLACE_ALSO.get(kind, '')}", measure="place")


def _approvals(issuer: dict) -> Iterator[dict]:
    """Each licence by its name, with its number and how long it runs."""
    from ..model import fmt_date_long
    for i, a in _rows((issuer.get("legal") or {}).get("governmentApprovals")):
        if not (name := a.get("approval")):
            continue
        until, low = str(a.get("validUntil") or ""), name.lower()
        said = [f"No. {a['registrationNumber']}" if a.get("registrationNumber") else "", f"issued on {fmt_date_long(a['issuedOn'])}" if a.get("issuedOn") else "",
                (f"ran out on {fmt_date_long(until)}" if (over := until < clock.today().isoformat()) else f"valid until {fmt_date_long(until)}") if until else "",
                {"applied": "applied for", "not_yet_applied": "not applied for yet"}.get(a.get("status"), "")]
        yield _fact(f"legal.governmentApprovals[{i}]", _SECTION["legal"], name, a, ", ".join(x for x in said if x) or "Held", of=a.get("authority") or "", measure="approval",
                    also=" ".join([_APPROVAL, *(more for part, more in _APPROVAL_ALSO if part in low), *(["valid validity expire expires expiry renew renewal"] if until else []),
                                   *(["expired lapsed"] if until and over else [])]))


def _values(issuer: dict) -> Iterator[dict]:
    """Everything else that was entered, by the name of its field."""
    periods = {p["periodId"]: p.get("shortLabel") or p.get("label") or p["periodId"] for _, p in _rows((issuer.get("financials") or {}).get("periods")) if p.get("periodId")}
    promoters = {h.get("name") for _, h in _rows((issuer.get("capitalStructure") or {}).get("holders")) if "promoter" in str(h.get("category")).lower()}

    def leaf(v, path: str, section: str, trail: list[str], when: str) -> dict:
        keys = [t for t in trail if not t.startswith("\0")]
        also = _ALSO.get(keys[-1], "")
        if len(trail) > 2 and trail[-2].startswith("\0") and keys[-1] in _NAMES:            # the item's own name: "business vertical: Men's wear"
            return _fact(path, section, _ITEM.get(keys[-2]) or re.sub(r"s$", "", say(keys[-2])), v, shown(v), of=_of(trail[:-2]), also=say(keys[-2]))
        if "holders" in keys and _of(trail) in promoters:
            also += " promoter promoters held hold holding"
        parent = [say(k) for k in keys[-2:-1] if k not in _LISTS]
        return _fact(path, section, " ".join([*parent, say(keys[-1])]), v, shown(v, keys[-1], bool(when)), of=", ".join(x for x in (_of(trail), when) if x), also=also)

    def walk(node, path: str, section: str, trail: list[str], when: str = "") -> Iterator[dict]:
        if isinstance(node, dict):
            if "city" in node and any(node.get(k) for k in _ADDRESS):
                yield _fact(path, section, say(trail[-1]) if trail else "address", node, ", ".join(str(node[k]) for k in _ADDRESS if node.get(k)), of=_of(trail), also="address")
                node = {k: v for k, v in node.items() if k not in _ADDRESS}
            by_period = bool(node) and set(node) <= set(periods)
            for k, v in node.items():
                if k not in _SKIP:
                    yield from walk(v, f"{path}.{k}", section, trail if by_period else [*trail, k], periods[k] if by_period else when)
        elif isinstance(node, list):
            if trail and trail[-1] in _COUNTS and node and isinstance(node[0], dict):
                yield _fact(path, section, f"number of {say(trail[-1])}", len(node), str(len(node)), also=_ALSO.get(trail[-1], ""), measure="number")
            for i, v in enumerate(node):
                name = periods.get(v.get("periodId")) or next((str(v[n]) for n in _NAMES if v.get(n)), "") if isinstance(v, dict) else ""
                yield from walk(v, f"{path}[{i}]", section, [*trail, f"\0{name}"], when)
        elif node not in (None, "") and any(not t.startswith("\0") for t in trail) and len(str(node)) <= 400:
            yield leaf(node, path, section, trail, when)
    for top, node in issuer.items():
        if top not in _SKIP:
            yield from walk(node, top, _SECTION.get(top, top), [])


def _of(trail: list[str]) -> str:
    return next((t[1:] for t in reversed(trail) if t.startswith("\0") and t[1:]), "")


def say(key: str) -> str:
    if key in _LABEL:
        return _LABEL[key]
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", re.sub(r"(?:Mn|Rs)$", "", re.sub(r"ByPeriod$", "", key)).replace("Pct", " percent")).lower()


def shown(v, key: str = "", by_period: bool = False) -> str:
    from ..model import fmt_date_long, grouped, money
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, (int, float)):
        if key.endswith("Mn") or by_period and key in _MONEY:
            return money(v)
        if "Pct" in key or key.startswith("pct"):
            return f"{v:g}%"
        return grouped(v, 0 if isinstance(v, int) else 2)
    return fmt_date_long(v) if re.fullmatch(r"\d{4}-\d\d-\d\d", str(v)) else str(v)


# ------------------------------------------------------------------ searching

def search(issuer: dict, q: Q.Query, k: int = 6) -> list[dict]:
    """The answers that fit the whole question. A half match is worse than none here."""
    asked = [u for u in _units(q) if not is_column_word(u) and not light(u) and not set(u) <= _NOTHING]
    if not asked or q.refs or q.foreign:
        return []
    years = fiscal_years(fold(q.text), loose=True)
    measure, named = _measure(q)
    found = []
    for n, f in enumerate(facts(issuer)):
        words, also = _words(f"{f['label']} {f['of']}"), _words(f["also"])
        fits = [_fits(u, words, also, f["measure"] == measure and named) for u in asked]
        if not min(fits):
            continue
        if q.counted and (isinstance(f["value"], bool) or not isinstance(f["value"], (int, float))
                          or not any(_fits((c,), words, also, f["measure"] == measure and named) for c in q.counted)):
            continue
        if years and not years & fiscal_years(fold(f"{f['label']} | {f['of']} | {f['shown']}"), loose=True):
            continue                                                        # nobody said that it is the figure of that year
        label = [x for x in _words(f["label"]) if x != "number"]
        extra = sum(not any(_same(w, x) for u in asked for w in u) for x in label) if f["measure"] != "approval" and (not measure or f["measure"] != measure) else 0
        score = sum(fits) / len(fits) / (1 + 0.15 * min(extra, 3 if f["measure"].startswith(("objects", "litigation")) else 9))
        score += 0.4 if fold(f["label"]) in fold(q.text) else 0.0           # "profit after tax" is not the profit before it
        score += 0.3 if q.expects == "name" and _is_name(f) or q.expects == "place" and f["measure"] == "place" else 0.0
        score += 0.6 if q.counted and f["measure"] == "number" else 0.0
        found.append((-round(score, 3), n, f))
    found.sort(key=lambda x: x[:2])
    if q.expects == "name":                                                 # "which banks" is not answered by how much is owed to them
        found = [x for x in found if not isinstance(x[2]["value"], (int, float))]
    if q.expects == "name" and found and _is_name(found[0][2]):
        found = [x for x in found if _is_name(x[2])]
    best, out, said = -found[0][0] if found else 0, [], set()
    for s, _, f in found:
        once = f["shown"] if _is_name(f) else (f["shown"], f["of"])
        # The figure or office asked for leaves no room for things that share a word with it
        if once not in said and -s >= max(0.4, 0.8 * best) and len(out) < (12 if _is_name(f) or f["measure"] == "approval" else k):
            said.add(once)
            out.append({**{x: v for x, v in f.items() if x not in ("also", "measure")}, "score": -s})
    return out


def _is_name(f: dict) -> bool:
    return isinstance(f["value"], str) and f["path"].lower().endswith("name")


def _measure(q: Q.Query) -> tuple[str, set[str]]:
    """The figure asked for, by any of the names a filing gives it, and the question's words that name it."""
    from ..prose.facts import CALLED
    text, best = q.text if q.language == "en" else q.english, ("", "")
    for measure, pattern in CALLED.items():
        for m in re.finditer(rf"\b(?:{pattern})\b", text, re.I) if pattern else ():
            if len(m.group()) > len(best[1]):
                best = (measure, m.group())
    if best[0] == "allotment" and AHEAD.search(text):               # shares that will be issued, not those that were
        best = ("freshissue", best[1])
    return best[0], set(_words(best[1]))


def _words(text: str) -> list[str]:
    """What means one thing is one word here: "non-independent" is no "independent", a merchant banker no bank, a trade mark no trade."""
    return Q.tokens(re.sub(r"\btrade[- ]?marks?\b", "trademark", re.sub(r"\bmerchant bank(?:er|ers|ing)?\b", "merchantbanker", re.sub(r"\bnon[- ](?=\w)", "non", fold(text)))))


def _units(q: Q.Query) -> list[tuple[str, ...]]:
    return [(w,) for w in dict.fromkeys(_words(q.text)) if w not in Q._STOP and len(w) > 1] if q.language == "en" else [
        tuple(_words(" ".join(u))) or u for u in q.units]


def _fits(unit: tuple[str, ...], words: list[str], also: list[str], named) -> float:
    """How well a fact's words say one thing asked for. The parts of a term must all be there."""
    if named and named & set(unit):
        return 1.0
    return min(max([_same(w, x) for x in words] + [float(_same(w, x) == 1) for x in also], default=0.0) for w in [w for w in unit if w not in Q._STOP] or unit)


def _same(a: str, b: str) -> float:
    """The same word: 1 as it stands or in the plural, less with another ending ("auditor", "audit")."""
    return 1.0 if a == b or a.rstrip("s") == b.rstrip("s") else 0.6 if min(len(a), len(b)) >= 5 and Q._kin(a, b) else 0.0
