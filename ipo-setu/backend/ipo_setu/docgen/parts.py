"""What both offer documents say in the same words, worked out from the company's record.

One rule holds for all of it: what nobody has said prints as [●]. "Nil", "none" and "not applicable" are statements too,
so they need an answer on record: a 0, an empty list, a "no".
"""
from __future__ import annotations

import re

from .. import evidence
from ..entries import listed, says
from ..model import PLACEHOLDER, Issuer, fmt_date_long, fmt_mn, fmt_num, fmt_pct, fmt_shares, say
from .docx_helpers import CONTENT_W_IN, para, table, title_bar

AFTER_THE_ISSUE = "Assuming that all Equity Shares offered are subscribed and that none of them is allotted to the persons named."
CASES = ("criminal", "tax", "statutory_regulatory", "sebi_exchange_disciplinary_5yr", "material_civil")
_PLACES = {"manufacturing": "manufacturing facility", "warehouse": "warehouse", "office": "office"}
_CFO = re.compile(r"chief financial officer|\bcfo\b", re.I)


# ---------------------------------------------------------------- the offer

def size(shares: float | None, mn: float | None, face: str) -> str:
    return f"Up to {fmt_shares(shares)} Equity Shares of face value of ₹ {face} each aggregating up to ₹ {fmt_mn(mn)} million"


def offer(iss: Issuer) -> dict[str, str]:
    """The table on the cover: what kind of offer it is, its two parts and the whole."""
    fresh, sale = iss.has_fresh, None if iss.sellers is None else bool(iss.sellers)

    def part(there: bool | None, shares, mn) -> str:
        return PLACEHOLDER if there is None else size(shares, mn, iss.face_value) if there else "Not applicable"
    return {"type": {(True, True): "Fresh Issue and Offer for Sale", (True, False): "Fresh Issue", (False, True): "Offer for Sale"}.get((fresh, sale), PLACEHOLDER),
            "fresh": part(fresh, iss.shares_of(iss.fresh), iss.amount_of(iss.fresh)), "sale": part(sale, *iss.sold()), "total": size(*iss.whole_offer(), iss.face_value)}


def nothing_raised(iss: Issuer) -> str:
    """Where only existing shares are sold, the money goes to the sellers."""
    w = iss.offer_word
    return (f"The {w} consists only of the Offer for Sale. Our Company will not receive any proceeds from it: the proceeds, less the share "
            f"of the {w} expenses that they bear, go to the Selling Shareholders.")


def acquisition_costs(iss: Issuer) -> list[list[str]]:
    """What shares were bought for on average in the last year, eighteen months and three years, against the highest price."""
    said, (_, cap), out = iss.capital.get("periodWaca") or {}, iss.price_range(), []
    for key, label in (("last1Yr", "one year"), ("last18Mo", "eighteen months"), ("last3Yr", "three years")):
        row = said.get(key) or {}
        paid = row.get("waca")
        times = f"{cap / paid:.2f} times" if cap and isinstance(paid, (int, float)) and paid else "Not applicable" if isinstance(paid, str) or paid == 0 else PLACEHOLDER
        out.append([f"Last {label} preceding the date of the {iss.doc_name}", fmt_num(paid), times,
                    f"{fmt_num(row.get('rangeLow'))} – {fmt_num(row.get('rangeHigh'))}"])
    return out


def cost(iss: Issuer, seller: dict) -> str:
    """What a seller has paid per share on average: as stated for the sale, else as in the list of shareholders."""
    own = seller.get("wacaPerShare")
    return fmt_num(own if own is not None else iss.holder(seller.get("sellerName")).get("waca"))


# ---------------------------------------------------------------- the company

def address(a: dict | None) -> str:
    a = a or {}
    if not says(a):
        return PLACEHOLDER
    state = " ".join(str(a[k]) for k in ("state", "pincode") if a.get(k))
    return ", ".join(x for x in (say(a, "line1"), a.get("line2"), say(a, "city"), state or PLACEHOLDER, a.get("country") or "India") if x)


def geography(iss: Issuer) -> str:
    g = iss.business.get("geographies") or {}
    if g.get("narrative"):
        return g["narrative"]
    where = [f"{g[k]} {one if g[k] == 1 else many}" for k, one, many in (("statesCount", "state", "states"), ("utCount", "union territory", "union territories")) if g.get(k)]
    best = [f"{s['state']} ({fmt_pct(s.get('revenueSharePct'))})" for s in g.get("topStatesByRevenue") or [] if s.get("state")]
    told = [f"We sell in {listed(where)} of India."] if where else []
    told += [f"The largest shares of our revenue from operations came from {listed(best)}."] if best else []
    return " ".join(told) or PLACEHOLDER


def facilities(iss: Issuer) -> list[str]:
    out = []
    for f in iss.business.get("facilities") or []:
        what = " ".join(x for x in (f.get("tenure"), _PLACES.get(f.get("kind"), "facility")) if x)
        out.append(f"We operate {'an' if what[0] in 'aeiou' else 'a'} {what} at {say(f, 'location')}{'; ' + f['detail'] if f.get('detail') else ''}.")
    return out or [PLACEHOLDER]


def promoter_bio(p: dict) -> str:
    """The profile as the company has written it, else put together from what is on record."""
    if p.get("bio"):
        return p["bio"]
    name = say(p, "name")
    if p.get("kind") in ("body_corporate", "llp"):
        c = p.get("corporateDetail") or {}
        return (f"{name} was incorporated on {fmt_date_long(c.get('incorporationDate'))}. Its registered office is located at "
                f"{say(c, 'registeredOffice')}. It is primarily engaged in {say(c, 'businessDescription')}.")
    who = p.get("pronoun") or name                      # not known: the name, never a guess
    posts = p.get("designations") or []
    bits = [f"{name} is one of our Promoters" + (f" and the {listed(posts)} of our Company" if posts else "")]
    bits.append(f"{who} holds {listed(p['qualifications']) if p.get('qualifications') else PLACEHOLDER}")
    if p.get("priorAssociations"):
        bits.append(f"Prior to joining our Company, {who if who == name else who.lower()} was associated with {listed(p['priorAssociations'])}")
    bits.append(f"{who} has over {int(p['experienceYears'])} years of experience in {p.get('experienceDomain') or PLACEHOLDER}"
                if p.get("experienceYears") else f"{who} has {PLACEHOLDER} years of experience")
    if p.get("associatedSince"):
        bits.append(f"{who} has been associated with our Company since {p['associatedSince']}")
    if p.get("responsibilities"):
        bits.append(f"{who} is responsible for {p['responsibilities']}")
    return " ".join(b if b.endswith(".") else b + "." for b in bits)


# ---------------------------------------------------------------- the accounts

def basis(iss: Issuer) -> str:
    return "Consolidated " if iss.financials.get("basis") == "consolidated" else ""


def standard(iss: Issuer, about: str) -> str:
    """The accounting standard on a subject, under the rules the company keeps its accounts by."""
    names = {"segments": ("Ind AS 108", "AS 17"), "related parties": ("Ind AS 24", "AS 18"), "earnings per share": ("Ind AS 33", "AS 20")}[about]
    return {"IndAS": names[0], "AS": names[1]}.get(iss.financials.get("gaap"), PLACEHOLDER)


def auditor(iss: Issuer) -> str:
    said = iss.financials.get("auditorQualifications") or {}
    what = f"qualifications of the Statutory Auditor which have not been given effect to in the Restated {basis(iss)}Financial Information"
    if not said.get("status"):
        return f"The {what} are {PLACEHOLDER}."
    return f"There are no {what}." if said["status"] == "none" else f"Except as stated in {say(said, 'detail')}, there are no {what}."


# ---------------------------------------------------------------- court cases

def cases(iss: Issuer, entity: str, direction: str, *category: str) -> str:
    """How many cases there are: a number, "Nil" or "NA" as recorded, and [●] as long as nobody has listed the cases."""
    rows = iss.legal.get("litigation")
    if rows is None:
        return PLACEHOLDER
    found = [r.get("count") for r in rows if r.get("entityClass") == entity and r.get("direction") == direction and (not category or r.get("category") in category)]
    if None in found:
        return PLACEHOLDER
    number = sum(c for c in found if isinstance(c, int))
    return str(number) if number else "NA" if found and set(found) == {"NA"} else "Nil"


def at_stake(iss: Issuer, entity: str, *direction: str) -> str:
    """The amount in the cases, as far as it can be quantified. An amount nobody has given is not "Nil"."""
    rows = iss.legal.get("litigation")
    if rows is None:
        return PLACEHOLDER
    real = [r for r in rows if r.get("entityClass") == entity and (not direction or r.get("direction") in direction) and r.get("count") not in (0, "Nil", "NA")]
    amounts = [r.get("amountMn") for r in real]
    if None in amounts:
        return PLACEHOLDER
    known = [a for a in amounts if isinstance(a, (int, float))]
    return fmt_mn(sum(known)) if known else "Not Quantifiable" if "Not Quantifiable" in amounts else "Nil"


def group_company_cases(iss: Issuer) -> str:
    companies, sure = iss.people.get("groupCompanies"), iss.legal.get("groupCompanyLitigationStatement")
    start, impact = f"As on the date of the {iss.doc_name}, ", "which may have a material impact on our Company"
    if companies == []:
        return start + "our Company does not have any Group Companies."
    hit = [c for c in companies or [] if c.get("hasMaterialLitigation")]
    if hit or sure is False:
        return start + f"there are outstanding litigation proceedings involving {listed([say(c, 'name') for c in hit]) if hit else PLACEHOLDER}, {impact}."
    if sure or companies and all(c.get("hasMaterialLitigation") is False for c in companies):
        return start + f"there are no outstanding litigation proceedings involving our Group Companies {impact}."
    return start + f"the outstanding litigation proceedings involving our Group Companies {impact} are {PLACEHOLDER}."


# ---------------------------------------------------------------- evidence

def received(iss: Issuer, item: str) -> bool:
    """Whether a certificate, consent or other paper of the register is in hand."""
    return (evidence.recorded(iss).get(item) or {}).get("status") == "received"


# ---------------------------------------------------------------- the declaration

def signatures(doc, iss: Issuer) -> None:
    """A line to sign for every director, for the chief financial officer and for the company secretary. The filed copy
    says "Sd/-" there; a draft must not, because nobody has signed it yet."""
    directors = [(say(d, "name"), say(d, "designation"), d.get("din")) for d in iss.people.get("directors") or []]
    cfo = next((k for k in iss.people.get("kmp") or [] if _CFO.search(k.get("designation") or "")), None)
    secretary = iss.officer

    def block(name: str, post: str, extra: str | None = None) -> str:
        return "\n".join(["", "____________________________", f"({name})", post] + ([extra] if extra else []))

    half = [CONTENT_W_IN / 2, CONTENT_W_IN / 2]
    title_bar(doc, "To be signed by the Board of Directors of our Company")
    cells = [block(name, post, f"DIN: {din}" if din else None) for name, post, din in directors] or [block(PLACEHOLDER, "Director")]
    table(doc, [], [(cells[i:i + 2] + [""])[:2] for i in range(0, len(cells), 2)], widths_in=half)
    para(doc, "", space_after=4)
    title_bar(doc, "To be signed by the Chief Financial Officer and the Company Secretary & Compliance Officer of our Company")
    table(doc, [], [[block(say(cfo, "name"), "Chief Financial Officer"),
                     block(say(secretary, "name"), secretary.get("designation") or "Company Secretary and Compliance Officer",
                           f"Membership No. {secretary['membershipNumber']}" if secretary.get("membershipNumber") else None)]], widths_in=half)
    para(doc, "", space_after=4)
    para(doc, f"Date: {fmt_date_long((iss.offer.get('documentDates') or {}).get('draftDate'))}", bold=True, align="left", space_before=4, space_after=1)
    para(doc, f"Place: {say(iss.identity.get('registeredOffice'), 'city')}", bold=True, align="left", space_after=2)
