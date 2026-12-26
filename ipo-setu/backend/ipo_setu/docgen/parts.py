"""What both offer documents say in the same words, worked out from the company's record.

One rule holds for all of it: what nobody has said prints as [●]. "Nil", "none" and "not applicable" are statements too,
so they need an answer on record: a 0, an empty list, a "no".
"""
from __future__ import annotations

import re

from .. import boilerplate as legends, evidence, policy
from ..entries import listed, says
from ..model import PLACEHOLDER, Issuer, fmt_date_long, fmt_mn, fmt_num, fmt_pct, fmt_shares, say
from .docx_helpers import BODY_PT, COLOR_LINK, CONTENT_W_IN, _fill_cell, add_group_row, footnote, para, table, title_bar

AFTER_THE_ISSUE = "Assuming that all Equity Shares offered are subscribed and that none of them is allotted to the persons named."
CASES = ("criminal", "tax", "statutory_regulatory", "sebi_exchange_disciplinary_5yr", "material_civil")
_PLACES = {"manufacturing": "manufacturing facility", "warehouse": "warehouse", "office": "office"}
_YEARS = {1: "one year", 2: "two years", 3: "three years", 4: "four years", 5: "five years"}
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


def pieces(iss: Issuer) -> list[str]:
    """What the offer is made up of, in running text. A part nobody has spoken about yet is [●]."""
    fresh, sale = iss.has_fresh, iss.sellers

    def size_of(shares, mn) -> str:
        return f"of up to {fmt_shares(shares)} Equity Shares aggregating up to ₹ {fmt_mn(mn)} million by"
    out = [f"a fresh issue {size_of(iss.shares_of(iss.fresh), iss.amount_of(iss.fresh))} our Company (the “Fresh Issue”)"] if fresh or fresh is None and sale == [] else []
    out += [f"an offer for sale {size_of(*iss.sold())} {listed([say(s, 'sellerName') for s in sale])} (the “Offer for Sale”)"] if sale else []
    return out + ([PLACEHOLDER] if sale is None or fresh is None and sale or not out else [])


def allocation(iss: Issuer) -> tuple[str, str, str]:
    """In a book-built offer: the most for institutional buyers, the least for non-institutional and for individual investors."""
    if not iss.is_sme:
        return "50%", "15%", "35%"                      # Regulation 32(1)
    return tuple(f"{policy.share(i):.0%}" for i in ("institutional_share", "non_institutional_share", "individual_share"))


def general_purposes(iss: Issuer) -> list[str]:
    """How much of the money may stay without a named purpose, from the same register the checks use."""
    share = f"{policy.share('gcp_share' if iss.is_sme else 'main_gcp_share'):.0%} of the Gross Proceeds"
    if iss.is_sme:
        share += f" or ₹ {fmt_mn(policy.mn('gcp_ceiling'))} million, whichever is lower"
    first, second = ("Regulation 230(2)", "Regulation 230(3)") if iss.is_sme else ("Regulation 7(2)", "Regulation 7(3)")
    return [f"The amount to be utilised for general corporate purposes shall not exceed {share}, in compliance with {first} of the SEBI ICDR Regulations.",
            f"The amount for general corporate purposes together with the amount for acquisitions or investments whose target has not been identified shall not exceed "
            f"{policy.share('gcp_and_unidentified_share'):.0%} of the Gross Proceeds, and the amount for such unidentified acquisitions or investments alone shall not exceed "
            f"{policy.share('unidentified_share'):.0%} of the Gross Proceeds, in compliance with {second} of the SEBI ICDR Regulations."]


def monitoring(iss: Issuer) -> str:
    """Whether a rating agency watches over the use of the money. The limit is the one the checks use."""
    rule, limit = ("Regulation 262", policy.mn("monitoring_threshold")) if iss.is_sme else ("Regulation 41", policy.mn("main_monitoring_threshold"))
    if iss.no_new_shares:
        return f"As our Company does not receive any proceeds from the {iss.offer_word}, no monitoring agency is to be appointed."
    raised = iss.amount_of(iss.fresh)
    if iss.objects.get("monitoringAgencyRequired") or raised is not None and raised > limit:
        return (f"A credit rating agency registered with SEBI will be appointed as the monitoring agency prior to the filing of the {iss.doc_name_final} with the RoC, in "
                f"accordance with {rule} of the SEBI ICDR Regulations.")
    if raised is None:
        return f"Whether a monitoring agency is to be appointed under {rule} of the SEBI ICDR Regulations depends on the size of the Fresh Issue, which is ₹ {PLACEHOLDER} million."
    return (f"As the size of the Fresh Issue does not exceed ₹ {fmt_mn(limit)} million, the appointment of a monitoring agency is not required under {rule} of the SEBI ICDR "
            "Regulations. The Audit Committee of our Company will monitor the utilisation of the Net Proceeds"
            + (", and a certificate of the Statutory Auditor on such utilisation will be submitted to the Stock Exchange along with each quarterly financial result until the "
               "Net Proceeds are fully utilised." if iss.is_sme else "."))


def lock_in(iss: Issuer) -> list[str]:
    w, least = iss.offer_word, f"{policy.share('promoter_contribution'):.0%}"
    if not iss.is_sme:
        return [f"Pursuant to Regulations 14 and 16 of the SEBI ICDR Regulations, at least {least} of the fully diluted post-{w} Equity Share capital of our Company held by our "
                "Promoters shall be locked in as minimum promoters' contribution for the period laid down in Regulation 16(1)(a), and the Promoters' holding in excess of it for the "
                "period laid down in Regulation 16(1)(b), in each case from the date of Allotment. Both periods are longer where the majority of the proceeds of the Fresh Issue is to "
                "be used for capital expenditure.",
                f"The entire pre-{w} capital held by persons other than our Promoters shall be locked in from the date of Allotment in accordance with Regulation 17 of the SEBI ICDR "
                "Regulations."]
    whole, half, others = (_YEARS[int(policy.value(i))] for i in ("promoter_lock_in_years", "excess_lock_in_years", "other_lock_in_years"))
    return [f"Pursuant to Regulations 236 and 238 of the SEBI ICDR Regulations, at least {least} of the fully diluted post-{w} Equity Share capital of our Company held by our Promoters "
            f"shall be locked in as minimum promoters' contribution for a period of {whole} from the date of commencement of commercial production or the date of Allotment, whichever is "
            f"later. Of the Promoters' holding in excess of the minimum promoters' contribution, 50% shall be locked in for a period of {half} and the remaining 50% for a period of one "
            "year from the date of Allotment.",
            f"Pursuant to Regulation 239 of the SEBI ICDR Regulations, the entire pre-{w} capital held by persons other than our Promoters shall be locked in for a period of {others} "
            "from the date of Allotment, except for the Equity Shares exempted by that regulation."]


def underwriting(iss: Issuer) -> str:
    w, final = iss.offer_word, iss.doc_name_final
    if not iss.is_sme:
        return (f"Our Company will enter into an underwriting agreement with the underwriters prior to the filing of the Prospectus with the RoC, in accordance with Regulation 40 of the "
                f"SEBI ICDR Regulations, and the details of the underwriting will be set out in the Prospectus.")
    names = [u["name"] for u in iss.intermediaries.get("underwriters") or [] if u.get("name")]
    return (f"The {w} shall be underwritten for {policy.share('underwriting_share'):.0%} of its size, and the Lead Manager shall underwrite at least "
            f"{policy.share('lead_manager_underwriting_share'):.0%} of the {w} on its own account, in accordance with Regulation 260 of the SEBI ICDR Regulations. "
            + (f"The {w} will be underwritten by {listed(names)}. " if names else "")
            + f"The underwriting agreement will be executed, and the number of Equity Shares underwritten by each underwriter set out, prior to the filing of the {final} with the RoC.")


def selling_shareholders(doc, iss: Issuer) -> None:
    """Who sells existing shares, how many, and what they have paid for them."""
    if not iss.sellers:
        return
    title_bar(doc, "DETAILS OF THE SELLING SHAREHOLDERS, OFFER FOR SALE AND WEIGHTED AVERAGE COST OF ACQUISITION")
    rows = [[say(s, "sellerName"), say(s, "sellerType"), size(iss.shares_of(s), iss.amount_of(s), iss.face_value), cost(iss, s)] for s in iss.sellers]
    table(doc, ["NAME", "TYPE", "NUMBER OF EQUITY SHARES OFFERED/ AMOUNT (₹ IN MILLION)",
                f"WEIGHTED AVERAGE COST OF ACQUISITION PER EQUITY SHARE OF FACE VALUE OF ₹ {iss.face_value} EACH (IN ₹)*"],
          rows, widths_in=[1.7, 1.5, 2.3, 1.9], size=BODY_PT - 0.5, align_cells=["left", "left", "left", "center"])
    footnote(doc, "* " + legends.cert_footnote(iss, "WACA"), italic=True)


def programme(doc, iss: Issuer) -> None:
    """When the offer opens and closes. Nobody knows the days before the price is fixed."""
    word, w = iss.offer_word, iss.offer_word.upper()
    mandate = f"^ UPI mandate end time and date shall be at 5:00 p.m. on the {'Bid/' if iss.is_book_built else ''}{word} Closing Date."
    if not iss.is_book_built:
        title_bar(doc, f"{w} PROGRAMME")
        table(doc, [f"{w} OPENS ON", f"{w} CLOSES ON"], [[PLACEHOLDER, f"{PLACEHOLDER}^"]], size=BODY_PT - 0.5, align_cells=["center", "center"])
        footnote(doc, mandate, italic=True)
        return
    title_bar(doc, f"BID/{w} PERIOD")
    anchor = (iss.offer.get("reservations") or {}).get("anchorIntended")
    headers = (["ANCHOR INVESTOR BIDDING DATE"] if anchor else []) + [f"BID/{w} OPENS ON", f"BID/{w} CLOSES ON"]
    table(doc, headers, [([f"{PLACEHOLDER}*"] if anchor else []) + [PLACEHOLDER, f"{PLACEHOLDER}**^"]], size=BODY_PT - 0.5, align_cells=["center"] * len(headers))
    if anchor:
        footnote(doc, f"* Our Company, in consultation with the {iss.lm_abbrev}, may consider participation by Anchor Investors, in accordance with the SEBI ICDR Regulations. The "
                      f"Anchor Investor Bidding Date shall be one Working Day prior to the Bid/{word} Opening Date.", italic=True)
    footnote(doc, f"** Our Company, in consultation with the {iss.lm_abbrev}, may consider closing the Bid/{word} Period for QIBs one Working Day prior to the Bid/{word} Closing Date, in "
                  "accordance with the SEBI ICDR Regulations.", italic=True)
    footnote(doc, mandate, italic=True)


def companies_act(iss: Issuer) -> str:
    """The act a company was incorporated under. Part of the 2013 act that governs it came into force on 1 April 2014."""
    since = str(iss.identity.get("incorporationDate") or "")
    return PLACEHOLDER if not since else "Companies Act, 1956" if since < "2014-04-01" else "Companies Act, 2013"


def report_paid_for(iss: Issuer) -> str:
    """Whether the company has paid for the industry report. The reader must know, so nobody may assume it."""
    paid = iss.industry.get("commissioned")
    return ("a report commissioned and paid for by our Company" if paid else "a report which is publicly available and was not commissioned by our Company" if paid is False
            else f"a report whose commissioning and payment by our Company is {PLACEHOLDER}")


def authority(iss: Issuer) -> str:
    """The two resolutions an issue rests on."""
    dates = iss.offer.get("documentDates") or {}
    return (f"The {iss.offer_word} has been authorised by a resolution of our Board dated {fmt_date_long(dates.get('boardApprovalDate'))} and by a special resolution of our "
            f"shareholders dated {fmt_date_long(dates.get('shareholderApprovalDate'))}.")


def nothing_raised(iss: Issuer) -> str:
    """Where only existing shares are sold, the money goes to the sellers."""
    w = iss.offer_word
    return (f"The {w} consists only of the Offer for Sale. Our Company will not receive any proceeds from it: the proceeds, less the share "
            f"of the {w} expenses that they bear, go to the Selling Shareholders.")


def acquisition_costs(iss: Issuer) -> list[list[str]]:
    """What shares were bought for on average in the last year, eighteen months and three years, against the highest price."""
    said, (_, cap), out = iss.capital.get("periodWaca") or {}, iss.price_range(), []

    def span(row: dict) -> str:
        if isinstance(row.get("waca"), str) and row.get("rangeLow") is None and row.get("rangeHigh") is None:
            return "Not applicable"                     # nothing was bought, so there is no price
        return f"{fmt_num(row.get('rangeLow'))} – {fmt_num(row.get('rangeHigh'))}"
    for key, label in (("last1Yr", "one year"), ("last18Mo", "eighteen months"), ("last3Yr", "three years")):
        row = said.get(key) or {}
        paid = row.get("waca")
        times = f"{cap / paid:.2f} times" if cap and isinstance(paid, (int, float)) and paid else "Not applicable" if isinstance(paid, str) or paid == 0 else PLACEHOLDER
        out.append([f"Last {label} preceding the date of the {iss.doc_name}", fmt_num(paid), times, span(row)])
    return out


def paid_for_shares(doc, iss: Issuer) -> None:
    """What the promoters and the sellers have paid for their shares, and the average of all purchases of the last three years."""
    holders = [h for h in iss.capital.get("holders") or [] if h.get("category") == "promoter" or h.get("isSellingShareholder")] or [{}]
    rows = []
    for h in holders:
        bought = h.get("sharesAcquiredLast1Yr")
        rows.append([say(h, "name"), fmt_shares(h.get("shares")), fmt_num(h.get("waca")), "Nil" if bought == 0 else fmt_shares(bought), "NA" if bought == 0 else fmt_num(h.get("wacaLast1Yr"))])
    certified = legends.cert_footnote(iss, "WACA")
    table(doc, ["Name", f"Number of Equity Shares of face value of ₹ {iss.face_value} each held as on the date of the {iss.doc_name}",
                "Weighted average cost of acquisition per Equity Share (in ₹)*", "Number of Equity Shares acquired in the last one year",
                "Weighted average cost of acquisition per Equity Share acquired in the last one year (in ₹)*"],
          rows, widths_in=[1.5, 1.6, 1.4, 1.4, 1.5], size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * 4)
    footnote(doc, f"* {certified} The number of Equity Shares and weighted average cost of acquisition per Equity Share is calculated after giving effect to corporate actions, "
                  "including bonus issues and splits, if any.", italic=True)
    para(doc, "Weighted average cost of acquisition of all Equity Shares transacted in the one year, eighteen months and three years preceding the date of the "
              f"{iss.doc_name}:", space_before=5, bold=True, align="left")
    price = "Cap Price" if iss.is_book_built else f"{iss.offer_word} Price"
    table(doc, ["Period", "Weighted average cost of acquisition per Equity Share (in ₹)^", f"{price} is ‘X’ times the weighted average cost of acquisition*",
                "Range of acquisition price per Equity Share: lowest price – highest price (in ₹)^"],
          acquisition_costs(iss), widths_in=[2.6, 1.5, 1.6, 1.7], size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * 3)
    footnote(doc, f"* Subject to finalisation of the Basis of Allotment; to be updated upon finalisation of the {price}.", italic=True)
    footnote(doc, "^ " + certified, italic=True)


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


def contacts(doc, iss: Issuer) -> None:
    """The box on the cover: the offices, whom to ask, and how to reach them."""
    idn, officer = iss.identity, iss.officer
    there = [f"{say(officer, 'name')}\n{officer.get('designation') or 'Company Secretary and Compliance Officer'}",
             (f"Email: {say(officer, 'email')}\nTelephone: {say(officer, 'telephone')}", {"color": COLOR_LINK}), (say(idn, "website"), {"color": COLOR_LINK})]
    offices, headers, widths = [address(idn.get("registeredOffice"))], ["REGISTERED AND CORPORATE OFFICE"], [2.4, 1.6, 2.0, 1.4]
    if idn.get("corporateOffice"):
        offices, headers, widths = [*offices, address(idn["corporateOffice"])], ["REGISTERED OFFICE", "CORPORATE OFFICE"], [1.6, 1.6, 1.4, 1.7, 1.1]
    table(doc, headers + ["CONTACT PERSON", "EMAIL AND TELEPHONE", "WEBSITE"], [offices + there], widths_in=widths, size=BODY_PT - 0.5)


def short(p: dict) -> str:
    """A period in a few words: "Fiscal 2025"."""
    return p.get("shortLabel") or p.get("periodId") or PLACEHOLDER


def customers(iss: Issuer) -> str:
    b = iss.business
    served = [b["industriesServed"]] if b.get("industriesServed") else []
    if classes := [c for c in b.get("customerClasses") or [] if c]:
        served.append(f"Our customer base comprises {', '.join(classes)}.")
    return " ".join(served) or PLACEHOLDER


def segments(doc, iss: Issuer) -> None:
    """The reportable segments, and the revenue of each vertical where there is more than one."""
    verticals = iss.business.get("verticals") or []
    single = (iss.business.get("segmentReporting") or {}).get("single")
    periods = iss.periods()
    split = len(verticals) > 1 and any(v.get("revenueByPeriod") for v in verticals)
    if single:
        para(doc, "Information reported to and evaluated regularly by the Chief Operating Decision Maker "
                  "(CODM) for the purposes of resource allocation and assessing performance focuses on the "
                  "business as a whole and accordingly, in the context of Operating Segment as defined under "
                  f"{standard(iss, 'segments')}, there is a single reportable segment.")
    elif single is None or not split:
        para(doc, f"The reportable segments of our Company are {PLACEHOLDER}.")
    if not split or not periods:
        return
    headers = ["Business verticals"]
    for p in periods:
        headers += [f"{short(p)}\nRevenue from Operations (₹ in million)", f"{short(p)}\nAs a % of Revenue from Operations"]
    rows = []
    for v in verticals:
        row = [say(v, "name")]
        for p in periods:
            amt, rev = (v.get("revenueByPeriod") or {}).get(p.get("periodId")), p.get("revenueFromOperationsMn")
            row += [fmt_mn(amt), fmt_pct(amt / rev * 100) if amt is not None and rev else PLACEHOLDER]
        rows.append(row)
    total = ["Total"]
    for p in periods:
        rev = p.get("revenueFromOperationsMn")
        total += [fmt_mn(rev), "100.00%" if rev else PLACEHOLDER]
    rows.append([(c, {"bold": True}) for c in total])
    n = len(headers)
    table(doc, headers, rows, widths_in=[1.3] + [(CONTENT_W_IN - 1.3) / max(n - 1, 1)] * (n - 1),
          size=BODY_PT - 1, align_cells=["left"] + ["center"] * (n - 1))


def concentration(doc, iss: Issuer) -> None:
    """How much of the revenue comes from the largest customers."""
    if (iss.business.get("customerConcentration") or {}).get("applicable") is False:
        para(doc, "Not applicable.")
        return
    headers, five, ten = ["Customers"], ["Top five customers"], ["Top ten customers"]
    for p in iss.periods():
        headers += [f"{short(p)}\nAmount (₹ in million)", f"{short(p)}\n% of Revenue from Operations"]
        d = iss.concentration(p)
        five += [fmt_mn(d.get("top5AmountMn")), fmt_pct(d.get("top5Pct"))]
        ten += [fmt_mn(d.get("top10AmountMn")), fmt_pct(d.get("top10Pct"))]
    n = len(headers)
    table(doc, headers, [five, ten], widths_in=[1.3] + [(CONTENT_W_IN - 1.3) / max(n - 1, 1)] * (n - 1),
          size=BODY_PT - 1, align_cells=["left"] + ["center"] * (n - 1))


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
    years = p.get("experienceYears")
    bits.append(f"{who} has {PLACEHOLDER} years of experience" if years is None
                else f"{who} has {'less than one year' if years < 1 else 'over one year' if years < 2 else f'over {int(years)} years'} of experience in {p.get('experienceDomain') or PLACEHOLDER}")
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


def litigation(doc, iss: Issuer) -> None:
    """The table of all proceedings in the form of Schedule VI: who, by or against whom, what kind, how much."""
    entities = [("company", "Company", "our Company"), ("subsidiaries", "Subsidiaries", "our Subsidiaries"),
                ("directors", "Directors (other than our Promoters)", "our Directors"), ("promoters", "Promoters", "our Promoters"),
                ("kmp", "Key Managerial Personnel (other than our Promoters and Directors)", "our KMP"),
                ("senior_management", "Senior Management", "our Senior Management")]
    headers = ["Name of entity", "Criminal proceedings", "Tax proceedings",
               "Statutory or regulatory proceedings",
               "Disciplinary actions including penalty imposed by SEBI or the Stock Exchanges against our "
               "Promoters in the last five years, including outstanding actions",
               "Material civil litigations#", "Aggregate amount involved (₹ in million)*"]
    t = table(doc, headers, [], widths_in=[1.35, 0.85, 0.8, 0.95, 1.6, 0.95, 0.9],
              size=BODY_PT - 1, align_cells=["left"] + ["center"] * (len(headers) - 1))

    def number(entity: str, direction: str, category: str) -> str:
        # nobody can bring tax, regulatory or disciplinary proceedings himself, and only promoters are asked about the exchanges
        asked = direction == "against" or category in ("criminal", "material_civil")
        asked = asked and (category != "sebi_exchange_disciplinary_5yr" or entity == "promoters")
        said = cases(iss, entity, direction, category)
        return said if asked or said not in ("Nil", PLACEHOLDER) else "NA"

    for key, label, who in entities:
        if key == "subsidiaries" and not iss.people.get("subsidiaries"):
            continue
        add_group_row(t, label)
        for direction in ("by", "against"):
            vals = [f"{direction.capitalize()} {who}"] + [number(key, direction, c) for c in CASES] + [at_stake(iss, key, direction)]
            for j, (cell, v) in enumerate(zip(t.add_row().cells, vals)):
                _fill_cell(cell, v, size=BODY_PT - 1, align="left" if j == 0 else "center")
    footnote(doc, "* To the extent quantifiable.", italic=True)
    footnote(doc, "# In accordance with the Materiality Policy.", italic=True)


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


def consents(iss: Issuer) -> list[str]:
    """Who has agreed in writing to act or to be named, and whose consent is still to come: as the register of papers says."""
    w = iss.offer_word
    who = {"consent.directors-promoters": "our Directors, our Promoters, the members of our Promoter Group and our Key Managerial Personnel",
           "consent.compliance-officer": "our Company Secretary and Compliance Officer", "consent.auditor": "the Statutory Auditor",
           "consent.intermediaries": f"the {iss.lm_title.title()}, the Registrar to the {w}, the Bankers to the {w}{', the Market Maker' if iss.is_sme else ''} and the Underwriters",
           "consent.legal-advisor": f"the Legal Counsel to the {w}", "consent.company-bankers": "the Bankers to our Company",
           "consent.industry-expert": "the agency that prepared the industry report", "consent.lenders": "the lenders of our Company",
           "consent.issue-banks": "the banks and other intermediaries that handle the application money"}
    states = [s for s in evidence.assess(iss) if s.spec.kind == "consent" and s.status != "not_applicable"]

    def names(chosen: list) -> str:
        return "; ".join(who[s.spec.id] for s in chosen)
    have = [s for s in states if s.status == "received"]
    out = [f"The following have given their consent in writing to act in their respective capacities or to be named in this {iss.doc_name}: {names(have)}."] if have else []
    for stage, when in (("drhp", f"filing of this {iss.doc_name}"), ("rhp", f"filing of the {iss.doc_name_final} with the RoC")):
        if todo := [s for s in states if s.status != "received" and s.spec.stage == stage]:
            out.append(f"The consents of the following will be obtained prior to the {when}: {names(todo)}.")
    return out + [f"The consents will be filed with the RoC along with the {iss.doc_name_final}, as required under the Companies Act, 2013."]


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
