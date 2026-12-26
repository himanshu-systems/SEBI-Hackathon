"""Boilerplate library for the full Draft (Red Herring) Prospectus — SEBI ICDR
Schedule VI, Part A.

Where the Draft Abridged Prospectus (``boilerplate.py``) is a salient-features
summary, the offer document itself carries the long-form statutory legends: the
definitions dictionary, presentation conventions, forward-looking disclaimer, the
SEBI / exchange disclaimer clauses, terms & procedure of the offer, the main
provisions of the articles and the declaration. Every block is issuer-slotted from
the model; anything determined only at pricing renders ``[●]``.

These functions return plain data (strings, lists, (heading, paras) tuples) so the
assembler in ``prospectus.py`` controls the actual DOCX styling.
"""
from __future__ import annotations

import re

from .. import boilerplate as dap_bp, policy
from ..entries import listed
from ..model import PLACEHOLDER, Issuer, accountants, fmt_date_long, fmt_mn, fmt_rupees, fmt_shares, say
from . import parts


# ==================================================================== cover page

def cover_nature(iss: Issuer) -> list[str]:
    """The italic 'nature of document / promoter / book-built' block under the box."""
    w = iss.offer_word
    start = f"This {w} is being made in accordance with {iss.eligibility_regulation} of the SEBI ICDR Regulations through the "
    lines = [
        f"THE {iss.doc_name.upper()} IS NOT AN OFFER DOCUMENT OR A PROSPECTUS AND WILL NOT "
        f"RESULT IN AN OFFER OR SALE OF THE EQUITY SHARES.",
    ]
    if not iss.is_book_built:
        return lines + [start + "Fixed Price Process."]
    institutions, others, small = parts.allocation(iss)
    return lines + [
        start + f"Book Building Process, in compliance with Regulation {'253(1)' if iss.is_sme else '32(1)'} of the SEBI ICDR Regulations, wherein not more than {institutions} of the "
        f"Net {w} shall be available for allocation to Qualified Institutional Buyers, not less than {others} shall be available for allocation to Non-Institutional Investors and not "
        f"less than {small} shall be available for allocation to {individual_category(iss)[0]}."]


# ==================================================================== definitions

def build_definitions(iss: Issuer) -> list[tuple[str, list[tuple[str, str]]]]:
    """Definitions & Abbreviations grouped by category → [(term, meaning)]."""
    idn, w, lm = iss.identity, iss.offer_word, iss.lm_abbrev
    office = parts.address(idn.get("registeredOffice"))
    leads = [say(l, "name") for l in iss.intermediaries.get("leadManagers") or [{}]]

    company = [
        ("“Our Company”, “the Company”, “the Issuer”",
         f"{iss.legal_name}, a company incorporated under the {parts.companies_act(iss)}, having its Registered Office at {office}."),
        ("“we”, “us”, “our”",
         "Unless the context otherwise indicates or implies, refers to our Company."),
        ("Articles / Articles of Association / AoA",
         "The articles of association of our Company, as amended from time to time."),
        ("Board / Board of Directors",
         "The board of directors of our Company, or a duly constituted committee thereof."),
        ("Memorandum / MoA",
         "The memorandum of association of our Company, as amended from time to time."),
        ("Promoters",
         f"The promoters of our Company, namely {listed(iss.promoter_names) if iss.promoter_names else PLACEHOLDER}. For "
         f"details, see “Our Promoters and Promoter Group”."),
        ("Registered Office", f"The registered office of our Company situated at {office}."),
        ("Statutory Auditor / Auditor",
         f"The statutory auditor of our Company, namely {accountants(iss.intermediaries.get('statutoryAuditor'))}."),
        ("Restated Financial Information",
         "The restated financial information of our Company comprising the restated statement of "
         "assets and liabilities, the restated statement of profit and loss, the restated "
         "statement of cash flows and the restated statement of changes in equity, together with "
         "the summary statement of significant accounting policies and other explanatory notes."),
    ]

    offer = [
        (f"“{w}” / “the {w}”",
         f"The initial public {w.lower()} of Equity Shares of face value of ₹ {iss.face_value} each of our Company, comprising {listed(parts.pieces(iss))}.")]
    if not iss.no_new_shares:
        offer.append(("Fresh Issue", f"The issue of up to {fmt_shares(iss.shares_of(iss.fresh))} new Equity Shares aggregating up to ₹ {fmt_mn(iss.amount_of(iss.fresh))} million by "
                                     "our Company."))
    if iss.sellers:
        shares, mn = iss.sold()
        offer += [("Offer for Sale", f"The offer for sale of up to {fmt_shares(shares)} Equity Shares aggregating up to ₹ {fmt_mn(mn)} million by the Selling Shareholders."),
                  ("Selling Shareholders", f"{listed([say(s, 'sellerName') for s in iss.sellers])}.")]
    floor, cap = iss.price_range()
    offer += [
        (f"{lm} / Lead Manager{'s' if len(leads) > 1 else ''}", f"The {dap_bp._lm_long(iss)} to the {w}, namely {listed(leads)}."),
        (f"Registrar / Registrar to the {w}", f"{say(iss.intermediaries.get('registrar'), 'name')}."),
        ("Net Proceeds",
         f"The proceeds of the Fresh Issue less our Company's share of the {w} expenses. For "
         f"details, see “Objects of the {w}”."),
        (("Draft Red Herring Prospectus / DRHP" if iss.is_book_built else "Draft Prospectus"),
         f"This {iss.doc_name} dated {_draft(iss)} issued in accordance with the SEBI ICDR "
         f"Regulations, which does not contain complete particulars of the price at which the "
         f"Equity Shares will be " + ("Allotted." if not iss.is_book_built else
         f"offered and the size of the {w}.")),
        ("Price Band" if iss.is_book_built else f"{w} Price",
         (f"The price band of a minimum price of ₹ {fmt_rupees(floor)} per Equity Share (Floor Price) "
          f"and the maximum price of ₹ {fmt_rupees(cap)} per Equity Share (Cap Price)."
          if iss.is_book_built else
          f"The price of ₹ {fmt_rupees(iss.issue_price)} per Equity Share at which the Equity Shares will be "
          f"Allotted, determined by our Company in consultation with the {lm}.")),
        ("QIBs / Qualified Institutional Buyers",
         "Qualified institutional buyers as defined under Regulation 2(1)(ss) of the SEBI ICDR "
         "Regulations."),
        ("ASBA / Application Supported by Blocked Amount",
         _worded(iss, "An application, whether physical or electronic, used by ASBA Bidders to make a Bid by "
         "authorising an SCSB to block the Bid Amount in the ASBA Account, and includes "
         "applications made by UPI Bidders using the UPI Mechanism.")),
    ]
    if iss.is_sme:
        offer.append(("Market Maker",
            f"{say(iss.intermediaries.get('marketMaker'), 'name')}, the market "
            f"maker appointed by our Company to fulfil the market making obligations under the SEBI "
            f"ICDR Regulations and the SME platform requirements."))

    abbrev = [
        ("AGM", "Annual General Meeting"), ("AS / Ind AS", "Accounting Standards / Indian Accounting Standards"),
        ("CAGR", "Compound Annual Growth Rate"), ("CDSL", "Central Depository Services (India) Limited"),
        ("CIN", "Corporate Identity Number"), ("DIN", "Director Identification Number"),
        ("EGM", "Extraordinary General Meeting"), ("EPS", "Earnings Per Share"),
        ("FEMA", "Foreign Exchange Management Act, 1999"), ("FY / Fiscal", "Financial Year"),
        ("GST", "Goods and Services Tax"), ("ICDR", "SEBI (Issue of Capital and Disclosure Requirements) Regulations, 2018"),
        ("NSDL", "National Securities Depository Limited"), ("P/E Ratio", "Price/Earnings Ratio"),
        ("RBI", "Reserve Bank of India"), ("RoC", say(idn, "rocOffice")), ("RoNW", "Return on Net Worth"),
        ("SCRR", "Securities Contracts (Regulation) Rules, 1957"), ("SEBI", "Securities and Exchange Board of India"),
        ("UPI", "Unified Payments Interface"),
    ]

    tech = _industry_terms(iss)
    groups = [("Company Related Terms", company), (f"{w} Related Terms", offer)]
    if tech:
        groups.append(("Industry / Technical Terms", tech))
    groups.append(("Conventional and General Terms / Abbreviations", abbrev))
    return groups


def _industry_terms(iss: Issuer) -> list[tuple[str, str]]:
    return [(say(v, "name"), v["description"]) for v in iss.business.get("verticals") or [] if v.get("description")][:6]


# ==================================================================== conventions

def conventions(iss: Issuer) -> list[tuple[str, list[str]]]:
    basis = say(iss.financials, "basis")
    gaap = {"IndAS": "Ind AS", "AS": "Indian GAAP"}.get(iss.financials.get("gaap"), PLACEHOLDER)
    return [
        ("Certain Conventions", [
            f"All references in the {iss.doc_name} to “India” are to the Republic of India, and all "
            f"references to the “U.S.”, “USA” or “United States” are to the United States of America.",
            "Unless otherwise specified, all references to a particular “Fiscal” or “Financial Year” "
            "are to the 12-month period ended March 31 of that year.",
        ]),
        ("Financial Data", [
            f"Our restated financial information has been derived from our {basis} financial "
            f"statements prepared in accordance with {gaap} and restated in accordance with the SEBI "
            f"ICDR Regulations and the Guidance Note on Reports in Company Prospectuses (Revised "
            f"2019) issued by the Institute of Chartered Accountants of India.",
            "Our Company's financial year commences on April 1 and ends on March 31 of the following "
            "year. In the offer document, any discrepancies in any table between the total and the "
            "sums of the amounts listed are due to rounding off.",
            "Unless otherwise stated, all figures in the offer document are presented in ₹ million.",
        ]),
        ("Currency and Units of Presentation", [
            "All references to “₹”, “Rs.”, “INR” or “Rupees” are to Indian Rupees. Except as "
            "otherwise specified, our Company has presented certain numerical information in this "
            "offer document in “million” units. One million represents 1,000,000 and ten million "
            "represents one crore.",
        ]),
        ("Industry and Market Data", [
            f"Unless stated otherwise, industry and market data used in the offer document has been "
            f"derived from the report titled {_industry_report(iss)}, {parts.report_paid_for(iss)}. Industry publications generally "
            f"state that the information contained therein has been obtained from sources believed "
            f"to be reliable but that their accuracy and completeness are not guaranteed and their "
            f"reliability cannot be assured.",
        ]),
    ]


def forward_looking(iss: Issuer) -> list[str]:
    return [
        f"The {iss.doc_name} contains certain “forward-looking statements”. These forward-looking "
        f"statements can generally be identified by words or phrases such as “aim”, “anticipate”, "
        f"“believe”, “expect”, “estimate”, “intend”, “objective”, “plan”, “propose”, “project”, "
        f"“will”, “will continue”, “seek to”, “will pursue” or other words or phrases of similar "
        f"import.",
        "All forward-looking statements are subject to risks, uncertainties and assumptions about "
        "us that could cause actual results to differ materially from those contemplated by the "
        "relevant forward-looking statement. Important factors that could cause actual results to "
        "differ materially include, among others, general economic and political conditions in "
        "India, changes in laws and regulations relating to the industries in which we operate, our "
        "ability to successfully implement our strategies, and the other risks described under "
        f"“Risk Factors”.",
        f"By their nature, certain market risk disclosures are only estimates and could be "
        f"materially different from what actually occurs in the future. Neither our Company, our "
        f"Directors, the {iss.lm_abbrev}, nor any of their respective affiliates have any obligation "
        f"to update or otherwise revise any statements reflecting circumstances arising after the "
        f"date hereof, except as required under applicable law.",
    ]


# ==================================================================== tax / regulations

def special_tax_benefits(iss: Issuer) -> list[str]:
    w, on = iss.offer_word, f"as on the date of this {iss.doc_name}"
    start = "The special tax benefits available to our Company and its shareholders under the applicable tax laws in India are set out below"
    if parts.received(iss, "cert.tax-benefits"):
        start += f", as stated by {accountants(iss.intermediaries.get('statutoryAuditor'))}"
    said = iss.financials
    if "specialTaxBenefits" not in said:
        benefits = [f"Special tax benefits available to our Company and its shareholders: {PLACEHOLDER}."]
    elif said["specialTaxBenefits"]:
        benefits = [said["specialTaxBenefits"]]
    else:
        benefits = [f"Special tax benefits available to the Company: Our Company is not entitled to any special tax benefits under the applicable tax laws {on}, other than deductions "
                    "and allowances available in the ordinary course of business under the Income-tax Act, 2025.",
                    "Special tax benefits available to the shareholders: The shareholders of our Company are not entitled to any special tax benefits under the applicable tax laws "
                    f"{on}."]
    return [
        f"{start}. This statement is only intended to provide general information to "
        f"investors and is neither designed nor intended to be a substitute for professional tax "
        f"advice.",
        "IN VIEW OF THE INDIVIDUAL NATURE OF THE TAX CONSEQUENCES AND THE CHANGING TAX LAWS, EACH "
        "INVESTOR IS ADVISED TO CONSULT HIS OR HER OWN TAX ADVISOR WITH RESPECT TO THE SPECIFIC TAX "
        f"IMPLICATIONS ARISING OUT OF THEIR PARTICIPATION IN THE {w.upper()}.", *benefits]


def key_regulations(iss: Issuer) -> tuple[str, list[tuple[str, str]]]:
    """An overview for a company that has not listed its own. What only matters to a factory is named only for one."""
    intro = ("The following is an overview of certain relevant laws, regulations and policies in "
             "India which are applicable to the operations of our Company. The information detailed "
             "below has been obtained from publications available in the public domain. The "
             "description below may not be exhaustive and is only intended to provide general "
             "information to investors, and is neither designed nor intended to substitute for "
             "professional legal advice.")
    makes = any(f.get("kind") == "manufacturing" for f in iss.business.get("facilities") or [])
    regs = [
        ("The Companies Act, 2013", "Governs the incorporation, management and administration of "
         "companies in India, including provisions relating to prospectuses and public offers."),
        ("Labour laws", "The Code on Wages, 2019, the Industrial Relations Code, 2020, the Code on Social Security, 2020 and the Occupational Safety, Health and Working Conditions "
         "Code, 2020 bring together 29 earlier labour laws and have been in force since November 21, 2025. The earlier laws, and the rules, registrations and schemes under them, "
         "continue to apply as far as provisions of the Codes or the rules under them are not yet in force."),
        *([("Environmental legislation", "The Environment (Protection) Act, 1986, the Water "
            "(Prevention and Control of Pollution) Act, 1974 and the Air (Prevention and Control of "
            "Pollution) Act, 1981 require consents to establish and operate from the relevant State "
            "Pollution Control Board.")] if makes else []),
        ("Tax laws", "The Income-tax Act, 2025, which applies from April 1, 2026 in place of the Income-tax Act, 1961, and the Central Goods and Services Tax Act, 2017 with the allied "
         "State legislation on goods and services tax."),
        ("Foreign investment laws", "The Foreign Exchange Management Act, 1999 read with the "
         "Foreign Exchange Management (Non-debt Instruments) Rules, 2019 and the Consolidated FDI "
         "Policy, which govern foreign investment in Indian companies."),
        ("Intellectual property laws", "The Trade Marks Act, 1999, the Patents Act, 1970 and the "
         "Designs Act, 2000, which govern the protection of intellectual property."),
    ]
    return intro, regs


# ==================================================================== offer mechanics

def terms_of_offer(iss: Issuer) -> list[tuple[str, list[str]]]:
    w = iss.offer_word
    fv = iss.face_value
    return [
        ("Ranking of Equity Shares", [
            f"The Equity Shares being offered and Allotted in the {w} shall be subject to the "
            f"provisions of the Companies Act, 2013, the SEBI ICDR Regulations, the Memorandum and "
            f"Articles of Association, and shall rank pari passu in all respects with the existing "
            f"Equity Shares of our Company, including in respect of dividends and other corporate "
            f"benefits, if any, declared by our Company after the date of Allotment."]),
        ("Mode of Payment of Dividend", [
            "Any dividend declared by our Company after the date of Allotment (pursuant to the "
            "transfer of Equity Shares) will be paid to the Allottees, in accordance with the "
            "provisions of the Companies Act, 2013, the SEBI Listing Regulations and the Articles "
            "of Association."]),
        (f"Face Value and {w} Price", [
            f"The face value of each Equity Share is ₹ {fv} and the {w} Price is ₹ {fmt_rupees(iss.issue_price)} per Equity Share. "
            + (f"The Price Band and the {w} Price are determined by our Company in consultation with the {iss.lm_abbrev}. The Price Band shall be announced at least "
               f"{policy.value('price_band_notice_days'):g} Working Days prior to the Bid/{w} Opening Date." if iss.is_book_built
               else f"The {w} Price is determined by our Company in consultation with the {iss.lm_abbrev}.")]),
        ("Rights of the Equity Shareholders", [
            "Subject to applicable laws, rules, regulations and guidelines and the Articles of "
            "Association, the equity shareholders shall have the right to receive dividends, to "
            "attend general meetings and exercise voting rights, to vote on a poll in proportion to "
            "their shareholding, and to receive offers for rights shares and be allotted bonus "
            "shares, if announced."]),
        ("Minimum Subscription", _minimum_subscription(iss)),
        ("Market Lot and Trading Lot", [
            f"The Equity Shares shall be Allotted only in dematerialised form. The trading of the "
            f"Equity Shares shall happen in the minimum contract size as decided by the "
            f"{'Designated Stock Exchange' if iss.is_sme else 'Stock Exchanges'}, in accordance with "
            f"the SEBI ICDR Regulations."]),
    ]


def individual_category(iss: Issuer) -> tuple[str, str]:
    """Name of the individual-bidder category, and its abbreviation.

    With effect from 1 July 2025 the SME platforms replaced the Retail Individual Investor
    category with an Individual Investor category, whose minimum bid is two lots. Mainboard
    issues are unaffected, so this branches on platform rather than being renamed everywhere.
    """
    return ("Individual Investors", "IIs") if iss.is_sme else ("Retail Individual Investors", "RIIs")


#: A fixed-price issue has applicants and applications; bids and bidders belong to book building.
_BIDS = [(re.compile(a), b) for a, b in (
    (r"\b([Aa]) Bid cum Application Form", r"\1n Application Form"), (r"Bid cum Application Form", "Application Form"), (r"\b([Aa]) (individual )?Bidder", r"\1n \2Applicant"),
    (r"Bidder", "Applicant"), (r"\b([Aa]) Bid\b", r"\1n Application"), (r"\bBid(s?)\b", r"Application\1"), (r"\bbid for\b", "applied for"), (r"\bbidding\b", "application"),
    (r"\bBidding Process\b", "Application Process"), (r"\bMethod of Bidding\b", "Method of Application"))]


def _worded(iss: Issuer, text: str) -> str:
    if not iss.is_book_built:
        text = text.replace("Who Can Bid", "Who Can Apply").replace("the price bid,", f"the {iss.offer_word} Price,")
        for pattern, word in _BIDS:
            text = pattern.sub(word, text)
    return text


def offer_procedure(iss: Issuer) -> list[tuple[str, list[str]]]:
    """The Offer Procedure chapter, as (sub-heading, paragraphs).

    The SME bidding rules that took effect on 1 July 2025 are encoded here: no cut-off price
    bidding in any category, no modification or cancellation of bids, a two-lot minimum for
    Individual Investors and a 4:00 p.m. close on the final day. These are conditions of the
    bidding platform, not of pricing, so they are stated even at draft stage.
    """
    w = iss.offer_word
    cat, abbr = individual_category(iss)
    sme = iss.is_sme
    blocks: list[tuple[str, list[str]]] = []

    blocks.append(("General", [
        f"All Bidders are required to make their Bids only through the Application Supported by Blocked "
        f"Amount (“ASBA”) process, by providing details of the bank account in which the corresponding Bid "
        f"Amount will be blocked by the Self-Certified Syndicate Banks (“SCSBs”) or, in the case of UPI "
        f"Bidders, by the Sponsor Bank under the UPI Mechanism. The Bid Amount is blocked in the Bidder's "
        f"own account and is debited only upon Allotment; it is not transferred to our Company at the time "
        f"of bidding."
        + (" Anchor Investors are not permitted to participate through the ASBA process."
           if iss.is_book_built and (iss.offer.get("reservations") or {}).get("anchorIntended") else ""),
        f"The {w} Procedure is subject to change in accordance with the SEBI ICDR Regulations, the SEBI "
        f"Master Circular for Issue of Capital and Disclosure Requirements and the operating instructions "
        f"issued by the Stock Exchange. Bidders are advised to read the General Information Document for "
        f"Investing in Public Issues, available on the websites of the {iss.lm_abbrev}, the Registrar and "
        f"the Stock Exchange, and to make their own judgement before submitting a Bid.",
    ]))

    if sme:                                             # a fixed price has no cut-off
        terms = ["the Retail Individual Investor category has been replaced by the Individual Investor category, and a Bid by an Individual Investor must be for a minimum of two "
                 f"Lots, above ₹ {fmt_shares(policy.value('min_application') * 100_000)};",
                 *(["Bids at the Cut-off Price are not available to any category of Bidder;"] if iss.is_book_built else []),
                 "once submitted, a Bid may not be modified or cancelled by any category of Bidder;",
                 f"on the {w} Closing Date the bidding window closes at 4:00 p.m. for all categories; and",
                 "a UPI mandate must be accepted by the Bidder by 5:00 p.m. on that date, failing which the Bid will not be considered."]
        blocks.append(("Revised Bidding Process for SME Issues", [
            f"With effect from July 1, 2025 the Stock Exchanges revised the bidding process for issues on their SME platforms. As specified by them, the following apply to this {w}, and "
            f"Bidders should note them before submitting a Bid:",
            *(f"({letter}) {term}" for letter, term in zip("abcde", terms)),
            f"Because a Bid may not be modified or cancelled{' and the Cut-off Price is unavailable' if iss.is_book_built else ''}, a Bidder must decide the "
            f"{'price and quantity' if iss.is_book_built else 'quantity'} before submitting the Bid.",
        ]))

    blocks.append(("Who Can Bid", [
        f"Bids may be made by {cat} (“{abbr}”), Non-Institutional Investors (“NIIs”) and Qualified "
        f"Institutional Buyers (“QIBs”) as defined in the SEBI ICDR Regulations, in each case who are "
        f"eligible to invest under all applicable laws, rules, regulations and guidelines.",
        f"Bidders are advised to ensure that any Bid is within the investment limits or maximum number of "
        f"Equity Shares that can be held by them under applicable law. Our Company, the {iss.lm_abbrev} and "
        f"the Registrar are not liable for any amendment, modification or change in applicable law "
        f"occurring after the date of the {iss.doc_name}.",
    ]))

    blocks.append(("Method of Bidding and the UPI Mechanism", [
        f"A Bidder must submit a duly completed Bid cum Application Form to a Designated Intermediary, "
        f"specifying the {'price and the ' if iss.is_book_built else ''}number of Equity Shares bid for, together with the details of the "
        f"bank account or UPI ID in which the Bid Amount is to be blocked. The Designated Intermediary "
        f"uploads the Bid on the electronic bidding platform of the Stock Exchange.",
        f"An individual Bidder applying through the UPI Mechanism must use a UPI ID created with a bank "
        f"that appears on the list of Self-Certified Syndicate Banks eligible to act as an issuer bank for "
        f"the UPI Mechanism, published on the website of SEBI. The Sponsor Bank initiates a mandate request "
        f"on the Bidder, who must accept it in the UPI application in order to authorise the blocking of "
        f"funds. The UPI Mechanism is available for applications up to ₹ 5,00,000; an application exceeding "
        f"that amount must be made through ASBA otherwise than through the UPI Mechanism.",
        f"It is the Bidder's responsibility to ensure that sufficient funds are available in the account at "
        f"the time of blocking, and that the mandate is accepted within the time specified. A Bid in "
        f"respect of which the Bid Amount is not blocked is liable to be rejected.",
    ]))

    lot_note = (f"A Bid by an Individual Investor must be for a minimum of two Lots. Bids by NIIs and QIBs "
                f"may be for more than two Lots, in multiples of one Lot."
                if sme else
                f"Bids must be for a minimum of one Lot and in multiples of one Lot thereafter.")
    blocks.append(("Bid Lot and Bid Amount", [
        f"The Bid Lot{' and the Price Band' if iss.is_book_built else ''} will "
        f"be decided by our Company in consultation with the {iss.lm_abbrev} and advertised in the "
        f"newspapers in which the pre-{w} advertisement is published"
        + (f", at least {policy.value('price_band_notice_days'):g} Working Days before the {w} Opening Date" if iss.is_book_built else "") + f". {lot_note}",
        f"The Bid Amount is the number of Equity Shares bid for multiplied by the price bid, and is the "
        f"amount blocked in the Bidder's account."
        + ("" if sme else " Where a Bidder revises a Bid upwards, the incremental Bid Amount is blocked; a downward revision does not release the amount already blocked until "
                          "finalisation of the Basis of Allotment."),
    ]))

    blocks.append(("Grounds for Technical Rejection", [
        f"A Bid is liable to be rejected on technical grounds, including where: the Bid cum Application "
        f"Form is incomplete or not signed; the PAN is not provided or does not match depository records; "
        f"the demat account details do not match, or the account is inactive or closed; the Bid Amount is "
        f"not blocked, or the UPI mandate is not accepted within the time specified; the Bid is submitted "
        f"without a valid bank account or UPI ID; the Bid is for less than the minimum Bid Lot; or the Bid "
        f"is made by a person not eligible to invest under applicable law."
        + (" A Bid at the Cut-off Price will be rejected, that facility not being available."
           if sme and iss.is_book_built else ""),
        f"Bidders are advised to retain the acknowledgement slip issued by the Designated Intermediary; it "
        f"is the only evidence of submission of the Bid.",
    ]))

    blocks.append(("Basis of Allotment", [
        f"The Basis of Allotment will be finalised by our Company and the Registrar in consultation with "
        f"the Designated Stock Exchange, in accordance with the SEBI ICDR Regulations. Allotment will be "
        f"made in dematerialised form only.",
        f"In the event of over-subscription, Allotment will be made within each category as laid down in the SEBI ICDR Regulations, "
        f"subject to the minimum Allotment being not less than the minimum application size. Where the "
        f"number of Equity Shares available in a category is less than the minimum Allotment, Allotment "
        f"within that category will be made by draw of lots, in the presence of a representative of the "
        f"Designated Stock Exchange."
        + f" Allotment is further subject to there being not less than {fmt_shares(policy.value('min_allottees')) if sme else '1,000'} Allottees, failing which no Allotment will be made "
          f"and the entire application money will be refunded.",
    ]))

    late = f"Regulation {'269(3)' if sme else '50(3)'} of the SEBI ICDR Regulations"
    blocks.append(("Unblocking, Refunds and Listing", [
        f"Upon finalisation of the Basis of Allotment, the Registrar will instruct the SCSBs and the "
        f"Sponsor Bank to unblock the Bid Amount to the extent Equity Shares are not Allotted, and to "
        f"transfer the amount corresponding to the Equity Shares Allotted to the public issue account. "
        f"Where no Allotment is made, the entire Bid Amount is unblocked.",
        f"Our Company will procure the listing and commencement of trading of the Equity Shares on the "
        f"Stock Exchange within the timeline prescribed by SEBI, being three Working Days from the {w} "
        f"Closing Date. If our Company fails to make Allotment, unblock the Bid Amounts or list the Equity "
        f"Shares within the prescribed period, our Company shall be liable to pay interest at the rate "
        f"of fifteen per cent. per annum, in accordance with {late}.",
        f"Bidders may contact the Registrar or our Company Secretary and Compliance Officer in the event of "
        f"any pre-{w} or post-{w} related grievance, including non-Allotment, non-unblocking of the Bid "
        f"Amount or non-receipt of the Allotment advice.",
    ]))

    blocks.append(("Restrictions on Transfer and Offers Outside India", [
        "The Equity Shares have not been and will not be registered under the U.S. Securities Act of 1933, "
        "as amended, or any state securities laws in the United States, and may not be offered or sold "
        "within the United States except pursuant to an exemption from, or in a transaction not subject "
        "to, the registration requirements of the U.S. Securities Act and applicable state securities laws.",
        "The Equity Shares are being offered and sold only outside the United States in offshore "
        "transactions in reliance on Regulation S under the U.S. Securities Act and in accordance with the "
        "applicable laws of the jurisdiction in which those offers and sales occur.",
    ]))

    return [(_worded(iss, title), [_worded(iss, p) for p in paras]) for title, paras in blocks]


# ============================================================ regulatory disclosures

def _minimum_subscription(iss: Issuer) -> list[str]:
    w = iss.offer_word
    fewest = fmt_shares(policy.value("min_allottees")) if iss.is_sme else "1,000"        # main board: Regulation 49(1)
    few = f"Our Company shall not make an Allotment if the number of prospective allottees is less than {fewest}, in accordance with Regulation {'268(1)' if iss.is_sme else '49(1)'} of the SEBI ICDR Regulations."
    if iss.is_sme:
        return [f"The {w} shall be underwritten for {policy.share('underwriting_share'):.0%} of its size and shall not be restricted to a minimum subscription level, in accordance with "
                f"Regulation 260(1) of the SEBI ICDR Regulations.", few]
    if iss.no_new_shares:
        return [few]
    return ["The minimum subscription to be received shall be at least 90% of the Fresh Issue, in accordance with Regulation 45(1) of the SEBI ICDR Regulations. If it is not received, "
            f"all application monies received shall be refunded to the applicants forthwith, but not later than four days from the closure of the {w}.", few]


def other_regulatory_disclosures(iss: Issuer) -> list[tuple[str, list[str]]]:
    w, lm, where = iss.offer_word, iss.lm_abbrev, _exchange_short(iss)
    blocks: list[tuple[str, list[str]]] = [("Authority for the " + w, [parts.authority(iss)])]

    # Whether the issuer meets the conditions is what the certificate of eligibility says. Until it is in hand the
    # draft states the provision and the figures, and leaves the confirmation open.
    sure = parts.received(iss, "cert.eligibility")
    if iss.is_sme:
        elig = (f"The {w} is being made in accordance with {iss.eligibility_regulation} and other applicable provisions of Chapter IX of the SEBI ICDR Regulations. Our post-{w} paid-up "
                f"capital {dap_bp.capital_after(iss)}. "
                + (f"Our Company satisfies the applicable eligibility criteria of {where} and is in compliance with the conditions specified in Regulation 230 of the SEBI ICDR "
                   "Regulations, to the extent applicable." if sure else
                   f"Confirmation that our Company satisfies the eligibility criteria of {where} and the conditions specified in Regulation 230 of the SEBI ICDR Regulations: {PLACEHOLDER}."))
    else:
        elig = (f"The {w} is being made in accordance with Regulation 6(1) of the SEBI ICDR Regulations. "
                + ("Our Company satisfies the conditions laid down there." if sure else f"Confirmation that our Company satisfies the conditions laid down there: {PLACEHOLDER}."))
    # The Regulation 228 negative declarations are rendered once, from the recorded declarations, under
    # "Wilful Defaulters, Fraudulent Borrowers and Fugitive Economic Offenders" below — they are not
    # restated here, so the document cannot assert a clean record that the data does not support.
    blocks.append(("Eligibility for the " + w, [
        elig,
        f"For the confirmations required under Regulation {'228' if iss.is_sme else '5'} of the SEBI ICDR Regulations in respect of "
        f"our Company, our Promoters, the members of our Promoter Group and our Directors, see "
        f"“Wilful Defaulters, Fraudulent Borrowers and Fugitive Economic Offenders” below."]))

    if iss.is_sme:
        # An SME draft offer document is filed with the STOCK EXCHANGE for in-principle approval,
        # not with SEBI; SEBI receives the final offer document with the due diligence certificate.
        # The exchange disclaimer is therefore the primary disclaimer for an SME issue.
        blocks.append((f"Disclaimer Clause of {where}", [
            f"The {iss.doc_name} will be submitted to {where} for its in-principle approval for the "
            f"listing of the Equity Shares on {where}. {where} will scrutinise the {iss.doc_name}, "
            f"and our Company shall carry out such changes to "
            f"the {iss.doc_name} as may be required by {where} prior to the filing of the "
            f"{iss.doc_name_final} with the RoC.",
            f"IT IS TO BE DISTINCTLY UNDERSTOOD THAT SUBMISSION OF THE {iss.doc_name.upper()} TO "
            f"{where.upper()} SHOULD NOT IN ANY WAY BE DEEMED OR CONSTRUED THAT THE SAME HAS BEEN "
            f"CLEARED OR APPROVED BY {where.upper()}. {where.upper()} DOES NOT IN ANY MANNER "
            f"WARRANT, CERTIFY OR ENDORSE THE CORRECTNESS OR COMPLETENESS OF ANY OF THE CONTENTS "
            f"OF THE {iss.doc_name.upper()}, NOR DOES IT WARRANT THAT THE EQUITY SHARES WILL BE "
            f"LISTED OR WILL CONTINUE TO BE LISTED ON {where.upper()}, NOR DOES IT TAKE ANY "
            f"RESPONSIBILITY FOR THE FINANCIAL OR OTHER SOUNDNESS OF OUR COMPANY, ITS PROMOTERS, "
            f"ITS MANAGEMENT OR ANY SCHEME OR PROJECT OF OUR COMPANY. THE DISCLAIMER CLAUSE AS "
            f"INTIMATED BY {where.upper()} TO OUR COMPANY, POST SCRUTINY OF THE "
            f"{iss.doc_name.upper()}, SHALL BE INCLUDED IN THE {iss.doc_name_final.upper()} PRIOR "
            f"TO FILING WITH THE ROC.",
        ]))
        blocks.append((f"Filing of the {iss.doc_name}", [
            f"THE {iss.doc_name.upper()} IS NOT BEING FILED WITH SEBI. This {w} being made under Chapter IX of the SEBI ICDR Regulations, the {iss.doc_name} is filed "
            f"with {where}, together with the due diligence certificate of the {lm}, in accordance with Regulation 246(3) of the SEBI ICDR Regulations.",
            f"A copy of the {iss.doc_name_final} shall be filed with SEBI through the {lm} immediately upon its filing with the RoC, in accordance with Regulation 246(1) of the SEBI ICDR "
            f"Regulations. SEBI shall not issue any observation on it, in terms of Regulation 246(2). A copy of the "
            f"Prospectus shall be filed with the RoC in accordance with Section 26 of the Companies "
            f"Act, 2013.",
        ]))
    else:
        blocks.append(("Disclaimer Clause of SEBI", [
            f"IT IS TO BE DISTINCTLY UNDERSTOOD THAT SUBMISSION OF THE {iss.doc_name.upper()} TO SEBI "
            f"SHOULD NOT IN ANY WAY BE DEEMED OR CONSTRUED THAT THE SAME HAS BEEN CLEARED OR APPROVED "
            f"BY SEBI. SEBI DOES NOT TAKE ANY RESPONSIBILITY EITHER FOR THE FINANCIAL SOUNDNESS OF ANY "
            f"SCHEME OR THE PROJECT FOR WHICH THE {w.upper()} IS PROPOSED TO BE MADE, OR FOR THE "
            f"CORRECTNESS OF THE STATEMENTS MADE OR OPINIONS EXPRESSED IN THE {iss.doc_name.upper()}. "
            + (f"THE {lm.upper()}, HAS CERTIFIED THAT THE DISCLOSURES MADE IN THE "
               f"{iss.doc_name.upper()} ARE GENERALLY ADEQUATE AND ARE IN CONFORMITY WITH THE SEBI "
               f"ICDR REGULATIONS.")]))
        blocks.append((f"Disclaimer Clause of the {where}", [
            f"As required, a copy of the {iss.doc_name} will be submitted to the "
            f"{where}. The disclaimer clause as intimated by the "
            f"{where} to our Company, post scrutiny of the {iss.doc_name}, shall be "
            f"included in the {iss.doc_name_final} prior to filing with the RoC."]))

    blocks.append(("Listing", [
        f"An application will be made to {'' if iss.is_sme else 'the '}{where} for permission to deal in and "
        f"for an official quotation of the Equity Shares. {iss.designated_exchange} shall be the "
        f"Designated Stock Exchange with which the Basis of Allotment will be finalised.",
        f"If our Company fails to obtain listing or trading permission from the Stock Exchange, it shall refund through verifiable means the entire monies received within four days of "
        f"receipt of intimation from the Stock Exchange rejecting the application for listing. Any money not repaid within that time bears interest at the rate of fifteen per cent. per "
        f"annum, in accordance with Regulation {'272(2)' if iss.is_sme else '53(2)'} of the SEBI ICDR Regulations."]))
    blocks.append(("Consents", parts.consents(iss)))
    blocks.append(("Price Information of Past Issues Handled by the " + lm, [
        f"The price information and the track record of the past issues handled by the {lm} shall "
        f"be disclosed in the {iss.doc_name_final} as required under the SEBI ICDR Regulations and "
        f"the SEBI Master Circular."]))
    blocks.append(("Stock Market Data of Equity Shares", [
        f"This being the first public {w.lower()} of the Equity "
        f"Shares of our Company, no stock market data is available for the Equity Shares."]))
    signed = parts.received(iss, "agr.registrar")
    blocks.append(("Mechanism for Redressal of Investor Grievances", [
        f"The agreement between the Registrar to the {w} and our Company {'provides' if signed else 'will provide'} for retention of "
        f"records with the Registrar to the {w} for a period of at least eight years from the last "
        "date of despatch of the letters of Allotment, or demat credit, or unblocking of the ASBA "
        "Account, as the case may be, to enable the investors to approach the Registrar to the "
        f"{w} for redressal of their grievances. Investors can contact the Company Secretary and "
        f"Compliance Officer or the Registrar to the {w} in case of any pre-{w} or post-{w} "
        "related problems."]))
    return blocks


def articles_of_association(iss: Issuer) -> list[tuple[str, str]]:
    """The subjects the articles of a public company cover, in general words, until its own articles are inserted."""
    return [
        ("Share Capital", "The authorised share capital of the company is stated in the capital clause of "
         "the Memorandum of Association. The Company may from time to time by ordinary resolution "
         "increase its share capital by such sum, to be divided into shares of such amount, as may "
         "be specified in the resolution."),
        ("Alteration of Capital", "The Company may by ordinary resolution alter the conditions of "
         "its Memorandum to consolidate, sub-divide, convert or cancel its shares, subject to the "
         "provisions of the Companies Act, 2013."),
        ("Lien", "The Company shall have a first and paramount lien upon all the shares registered "
         "in the name of each member for all monies called or payable at a fixed time in respect of "
         "such shares."),
        ("Transfer and Transmission of Shares", "Subject to the provisions of the Act and the SEBI "
         "Listing Regulations, the Board may decline to register the transfer of shares in the "
         "circumstances specified in the Articles. Transmission shall be governed by the applicable "
         "provisions of the Act."),
        ("Board of Directors", "Unless otherwise determined by the Company in general meeting, the "
         "number of Directors shall not be less than three and not more than fifteen, subject to "
         "the provisions of the Act."),
        ("Borrowing Powers", "Subject to the provisions of the Act, the Board may from time to time "
         "raise or borrow monies for the purposes of the Company, subject to the limits approved by "
         "the shareholders under Section 180(1)(c) of the Companies Act, 2013."),
        ("Dividends and Reserves", "The Company in general meeting may declare dividends, but no "
         "dividend shall exceed the amount recommended by the Board. The Board may from time to time "
         "set aside such sums as reserves out of the profits of the Company."),
        ("Winding Up", "Subject to the applicable provisions of the Act, if the Company is wound up, "
         "the surplus assets shall be distributed among the members in proportion to the capital "
         "paid up at the commencement of the winding up."),
    ]


def declaration(iss: Issuer) -> list[str]:
    return [
        f"We hereby certify and declare that all relevant provisions of the Companies Act, 2013, "
        f"and the guidelines, rules or regulations issued by the Government of India or the "
        f"guidelines, rules or regulations issued by the Securities and Exchange Board of India, "
        f"established under Section 3 of the Securities and Exchange Board of India Act, 1992, as "
        f"the case may be, have been complied with and no statement made in the {iss.doc_name} is "
        f"contrary to the provisions of the Companies Act, 2013, the Securities Contracts "
        f"(Regulation) Act, 1956, the Securities and Exchange Board of India Act, 1992, or the "
        f"rules, regulations or guidelines issued thereunder, as the case may be.",
        f"We further certify that all the statements and disclosures made in the {iss.doc_name} are "
        f"true and correct and do not omit disclosure of any material fact which may make the "
        f"statements made therein, in light of the circumstances under which they were made, "
        f"misleading, and that the {iss.doc_name} does not contain any misstatements.",
    ]


# ==================================================================== helpers

def _draft(iss: Issuer) -> str:
    return fmt_date_long((iss.offer.get("documentDates") or {}).get("draftDate"))


def _industry_report(iss: Issuer) -> str:
    return f"“{say(iss.industry, 'reportSource')}” prepared by {say(iss.industry, 'reportProvider')}"


def _exchange_short(iss: Issuer) -> str:
    return {
        "BSE_SME": "BSE SME", "NSE_EMERGE": "NSE Emerge",
        "BOTH_SME": "BSE SME and NSE Emerge", "MAINBOARD": "Stock Exchanges",
    }.get(iss.offer.get("platform"), PLACEHOLDER)
