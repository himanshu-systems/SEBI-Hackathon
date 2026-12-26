"""What an entry of a list says nothing without.

A half-filled entry stays in the company's record: nobody should have to finish a director before the next one can be
begun. What it still lacks is printed as [●] and asked for by one check (CP-09), in words rather than field names.
"""
from __future__ import annotations

import re
from typing import Iterator, NamedTuple

#: The list, what one entry of it is called, and what the entry needs: field -> how to ask for it.
KEYS: dict[str, tuple[str, dict[str, str]]] = {
    "identity.formerNames": ("former name", {"name": "the name itself"}),
    "offer.components.offerForSale": ("seller", {"sellerName": "a name", "sellerType": "whether this is a promoter"}),
    "business.verticals": ("line of business", {"name": "a name"}),
    "business.strengths": ("strength", {"text": "a text"}),
    "business.strategies": ("strategy", {}),
    "business.glossary": ("term", {"term": "the term itself", "meaning": "an explanation"}),
    "business.riskFactors": ("risk factor", {"title": "a heading", "body": "a text"}),
    "riskFactors.top10": ("top risk factor", {"text": "a text"}),
    "business.facilities": ("place of business", {"location": "a location", "kind": "what it is used for"}),
    "business.geographies.topStatesByRevenue": ("state you sell in", {"state": "a name", "revenueSharePct": "its share of the revenue"}),
    "industry.marketFacts": ("fact on the market", {"fact": "the fact itself"}),
    "industry.peerCompanies": ("company to compare with", {"name": "a name"}),
    "financials.periods": ("period of the accounts", {"endDate": "its last day"}),
    "financials.kpis": ("performance indicator", {"name": "a name"}),
    "financials.contingentLiabilities": ("contingent liability", {"particulars": "a description"}),
    "financials.annexures": ("table of the notes on the accounts", {"title": "a title"}),
    "financials.mdnaFactors": ("factor that affects your results", {}),
    "financials.relatedParty.transactions": ("transaction with a related party", {"party": "the name of the party", "nature": "what it was for"}),
    "capitalStructure.holders": ("shareholder", {"name": "a name", "category": "whether this is a promoter, the promoter group or the public", "shares": "the number of shares"}),
    "capitalStructure.shareCapitalHistory": ("allotment", {"date": "a date", "shares": "the number of shares"}),
    "capitalStructure.corporateActions": ("change of the capital", {"kind": "what kind of change it was", "date": "a date"}),
    "capitalStructure.pledgedShares": ("pledge", {"holderName": "whose shares they are", "sharesPledged": "the number of shares", "pledgee": "who holds the pledge"}),
    "people.promoters": ("promoter", {"name": "a name", "kind": "whether this is a person or a company"}),
    "people.promoterGroup": ("member of the promoter group", {"name": "a name"}),
    "people.directors": ("director", {"name": "a name", "designation": "a designation"}),
    "people.kmp": ("key manager", {"name": "a name", "designation": "a designation"}),
    "people.seniorManagement": ("senior manager", {"name": "a name", "designation": "a designation"}),
    "people.committees": ("committee", {"name": "a name"}),
    "people.committees[].members": ("member", {"name": "a name"}),
    "people.groupCompanies": ("group company", {"name": "a name"}),
    "people.subsidiaries": ("subsidiary", {"name": "a name"}),
    "objects.items": ("use of the money", {"kind": "what kind of use it is", "particulars": "a description"}),
    "objects.issueExpenses": ("issue expense", {"particulars": "a description"}),
    "legal.litigation": ("line on court cases", {"entityClass": "whose cases these are", "direction": "whether they are by or against them", "category": "what kind of cases these are", "count": "how many there are"}),
    "legal.litigationDetails": ("case", {"entityClass": "whose case it is", "direction": "whether it is by or against them", "category": "what kind of case it is"}),
    "legal.governmentApprovals": ("approval", {"approval": "a name", "status": "whether you have it"}),
    "legal.keyRegulations": ("law that applies to you", {"name": "a name"}),
    "legal.articlesProvisions": ("article", {"heading": "a heading", "text": "a text"}),
    "business.epfEsicDetails.epfMonthlyData": ("month of provident fund dues", {"month": "the month"}),
    "business.epfEsicDetails.esicMonthlyData": ("month of state insurance dues", {"month": "the month"}),
    "intermediaries.leadManagers": ("lead manager", {"name": "a name"}),
    "intermediaries.underwriters": ("underwriter", {"name": "a name"}),
    "intermediaries.bankers": ("banker to the issue", {"name": "a name"}),
}

#: One party each: what it is called, and the field with its name. Without a name nobody has been appointed.
PARTIES = {"registrar": ("registrar", "name"), "marketMaker": ("market maker", "name"), "legalCounsel": ("legal counsel", "name"),
           "statutoryAuditor": ("statutory auditor", "firmName"), "certifyingCA": ("certifying chartered accountant", "firmName")}

_NAMES = {"name", "sellerName", "holderName", "approval", "term", "party", "title", "location", "state", "particulars"}
_WHOLE_YEAR = re.compile(r"FY\d{4}")          # ends on 31 March


class Unfinished(NamedTuple):
    path: str               # people.directors[3], or intermediaries.registrar
    called: str             # "Ravi Shah (director)", or "Director 4" while there is no name
    lacks: dict[str, str]   # field -> how to ask for it; empty when nothing at all is filled in


def says(value) -> bool:
    """Something is filled in: 0 and "no" are answers, an empty text or an empty group is not."""
    if isinstance(value, dict):
        return any(map(says, value.values()))
    if isinstance(value, (list, tuple)):
        return any(map(says, value))
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def at(data, path: str):
    for key in path.split("."):
        data = data.get(key) if isinstance(data, dict) else None
    return data


def named(data: dict, path: str) -> list:
    """The entries that say at least the first thing asked for. Nobody has been appointed as long as there is no name."""
    first = next(iter(KEYS[path][1]), None)
    return [e for e in at(data, path) or [] if says(e.get(first) if isinstance(e, dict) else e)]


def lists(data: dict, path: str) -> Iterator[tuple[str, list]]:
    """The list itself, or one for every entry around it: people.committees[0].members, people.committees[1].members …"""
    outer, _, inner = path.partition("[].")
    if not inner:
        yield path, at(data, path) or []
        return
    for i, entry in enumerate(at(data, outer) or []):
        yield f"{outer}[{i}].{inner}", at(entry, inner) or []


def _name(path: str, entry: dict) -> str:
    return next((str(entry[k]).strip()[:80] for k in KEYS[path][1] if k in _NAMES and says(entry.get(k))), "")


def called(path: str, entry: dict, i: int) -> str:
    """An entry by its name, or "Director 4" as long as it has none."""
    what = KEYS[path][0]
    return _name(path, entry) or f"{what[0].upper()}{what[1:]} {i + 1}"


def unfinished(data: dict) -> Iterator[Unfinished]:
    for path, (what, needs) in KEYS.items():
        for where, entries in lists(data, path):
            for i, entry in enumerate(entries):
                got = entry if isinstance(entry, dict) else {"": entry}
                lacks = {k: how for k, how in (needs or {"": "a text"}).items() if not says(got.get(k))}
                if path == "financials.periods" and _WHOLE_YEAR.fullmatch(str(got.get("periodId"))):
                    lacks = {}
                if lacks:
                    yield Unfinished(f"{where}[{i}]", called(path, got, i) + (f" ({what})" if _name(path, got) else ""),
                                     lacks if says({k: v for k, v in got.items() if k != "periodId"}) or path == "financials.periods" else {})
    for key, (what, name) in PARTIES.items():
        party = at(data, f"intermediaries.{key}")
        if says(party) and not says(party.get(name)):
            yield Unfinished(f"intermediaries.{key}", f"The {what}", {name: "a name"})


def listed(words) -> str:
    """a, b and c"""
    *some, last = words
    return f"{', '.join(some)} and {last}" if some else last
