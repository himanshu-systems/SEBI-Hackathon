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

from ..model import Issuer, PLACEHOLDER, fmt_date_long, fmt_mn, join_names

# The abridged-prospectus legends are reused verbatim on the cover / disclaimers.
from .. import boilerplate as dap_bp


# ==================================================================== cover page

def cover_offer_type(iss: Issuer) -> str:
    comp = iss.offer.get("components") or {}
    fi, ofs = comp.get("freshIssue"), (comp.get("offerForSale") or [])
    if fi and ofs:
        return "FRESH ISSUE AND OFFER FOR SALE"
    return "FRESH ISSUE" if fi else "OFFER FOR SALE"


def cover_nature(iss: Issuer) -> list[str]:
    """The italic 'nature of document / promoter / book-built' block under the box."""
    w = iss.offer_word
    lines = [
        f"THE {iss.doc_name.upper()} IS NOT AN OFFER DOCUMENT OR A PROSPECTUS AND WILL NOT "
        f"RESULT IN AN OFFER OR SALE OF THE EQUITY SHARES.",
    ]
    if iss.is_book_built:
        # The SME platforms replaced Retail Individual Investors with an Individual Investor
        # category from 1 July 2025; mainboard is unchanged.
        cat = "Individual Investors" if iss.is_sme else "Retail Individual Investors"
        lines.append(
            f"This {w} is being made in accordance with {iss.eligibility_regulation} of the SEBI ICDR "
            f"Regulations through the Book Building Process, in compliance with Regulation "
            f"{'253(1)' if iss.is_sme else '32(1)'} of the SEBI ICDR Regulations, wherein not more than 50% of the Net {w} shall be available "
            f"for allocation to Qualified Institutional Buyers, not less than 15% shall be "
            f"available for allocation to Non-Institutional Investors and not less than 35% "
            f"shall be available for allocation to {cat}.")
    else:
        lines.append(
            f"This {w} is being made in accordance with {iss.eligibility_regulation} of the SEBI ICDR "
            f"Regulations through the Fixed Price Process.")
    return lines


# ==================================================================== definitions

def build_definitions(iss: Issuer) -> list[tuple[str, list[tuple[str, str]]]]:
    """Definitions & Abbreviations grouped by category → [(term, meaning)]."""
    idn = iss.identity
    name = idn.get("legalName", PLACEHOLDER)
    w = iss.offer_word
    lm = iss.lm_abbrev
    reg = "Registrar of Companies" + (f", {idn['rocOffice'].split(',')[-1].strip()}"
                                      if idn.get("rocOffice") else "")

    company = [
        ("“Our Company”, “the Company”, “the Issuer”",
         f"{name}, a company incorporated under the Companies Act, "
         f"{'1956' if (idn.get('incorporationDate','9999') < '2013') else '2013'}, having its "
         f"Registered Office at {dap_addr(idn.get('registeredOffice') or {})}."),
        ("“we”, “us”, “our”",
         "Unless the context otherwise indicates or implies, refers to our Company."),
        ("Articles / Articles of Association / AoA",
         "The articles of association of our Company, as amended from time to time."),
        ("Board / Board of Directors",
         "The board of directors of our Company, or a duly constituted committee thereof."),
        ("Memorandum / MoA",
         "The memorandum of association of our Company, as amended from time to time."),
        ("Promoters",
         f"The promoters of our Company, namely {join_names(iss.promoter_names) or PLACEHOLDER}. For "
         f"details, see “Our Promoters and Promoter Group”."),
        ("Registered Office",
         f"The registered office of our Company situated at "
         f"{dap_addr(idn.get('registeredOffice') or {})}."),
        ("Statutory Auditor / Auditor",
         f"The statutory auditor of our Company, namely "
         f"{(iss.intermediaries.get('statutoryAuditor') or {}).get('firmName', PLACEHOLDER)}, "
         f"Chartered Accountants."),
        ("Restated Financial Information",
         "The restated financial information of our Company comprising the restated statement of "
         "assets and liabilities, the restated statement of profit and loss, the restated "
         "statement of cash flows and the restated statement of changes in equity, together with "
         "the summary statement of significant accounting policies and other explanatory notes."),
    ]

    offer = [
        (f"“{w}” / “the {w}”",
         f"The {'initial public offer' if iss.is_book_built else 'initial public issue'} of "
         f"Equity Shares of face value of ₹ {iss.face_value} each of our Company " +
         ("comprising the Fresh Issue and the Offer for Sale." if iss.has_ofs
          else "comprising the Fresh Issue.")),
        ("Fresh Issue",
         f"The fresh issue of Equity Shares aggregating up to ₹ "
         f"{fmt_mn(((iss.offer.get('components') or {}).get('freshIssue') or {}).get('amountMn'))} "
         f"million by our Company, as described in “The {w}”."),
        (f"{lm} / Lead Manager",
         f"The {dap_bp._lm_long(iss)} to the {w}, namely "
         f"{', '.join(l.get('name', PLACEHOLDER) for l in (iss.intermediaries.get('leadManagers') or [])) or PLACEHOLDER}."),
        (f"Registrar / Registrar to the {w}",
         f"{(iss.intermediaries.get('registrar') or {}).get('name', PLACEHOLDER)}."),
        ("Net Proceeds",
         f"The proceeds of the Fresh Issue less our Company's share of the {w} expenses. For "
         f"details, see “Objects of the {w}”."),
        (("Draft Red Herring Prospectus / DRHP" if iss.is_book_built else "Draft Prospectus"),
         f"This {iss.doc_name} dated {_draft(iss)} issued in accordance with the SEBI ICDR "
         f"Regulations, which does not contain complete particulars of the price at which the "
         f"Equity Shares will be " + ("Allotted." if not iss.is_book_built else
         f"offered and the size of the {w}.")),
        ("Price Band" if iss.is_book_built else f"{w} Price",
         (f"The price band of a minimum price of ₹ {PLACEHOLDER} per Equity Share (Floor Price) "
          f"and the maximum price of ₹ {PLACEHOLDER} per Equity Share (Cap Price)."
          if iss.is_book_built else
          f"The price of ₹ {PLACEHOLDER} per Equity Share at which the Equity Shares will be "
          f"Allotted, to be determined by our Company in consultation with the {lm}.")),
        ("QIBs / Qualified Institutional Buyers",
         "Qualified institutional buyers as defined under Regulation 2(1)(ss) of the SEBI ICDR "
         "Regulations."),
        ("ASBA / Application Supported by Blocked Amount",
         "An application, whether physical or electronic, used by ASBA Bidders to make a Bid by "
         "authorising an SCSB to block the Bid Amount in the ASBA Account, and includes "
         "applications made by UPI Bidders using the UPI Mechanism."),
    ]
    if iss.is_sme:
        offer.append(("Market Maker",
            f"{(iss.intermediaries.get('marketMaker') or {}).get('name', PLACEHOLDER)}, the market "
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
        ("RBI", "Reserve Bank of India"), ("RoC", reg), ("RoNW", "Return on Net Worth"),
        ("SCRR", "Securities Contracts (Regulation) Rules, 1957"), ("SEBI", "Securities and Exchange Board of India"),
        ("UPI", "Unified Payments Interface"),
    ]

    tech = _industry_terms(iss)
    groups = [("Company Related Terms", company), ("Offer Related Terms", offer)]
    if tech:
        groups.append(("Industry / Technical Terms", tech))
    groups.append(("Conventional and General Terms / Abbreviations", abbrev))
    return groups


def _industry_terms(iss: Issuer) -> list[tuple[str, str]]:
    terms = []
    for v in (iss.business.get("verticals") or []):
        if v.get("description"):
            terms.append((v.get("name", PLACEHOLDER), v["description"]))
    return terms[:6]


# ==================================================================== conventions

def conventions(iss: Issuer) -> list[tuple[str, list[str]]]:
    basis = "consolidated" if iss.financials.get("basis") == "consolidated" else "standalone"
    gaap = "Ind AS" if iss.financials.get("gaap") == "IndAS" else "Indian GAAP"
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
            f"derived from the report titled {_industry_report(iss)} commissioned and paid for by "
            f"our Company for the purposes of the {iss.offer_word}. Industry publications generally "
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
    auditor = (iss.intermediaries.get("statutoryAuditor") or {}).get("firmName", PLACEHOLDER)
    return [
        f"The statement of special tax benefits available to our Company and its shareholders "
        f"under the applicable tax laws in India, prepared by {auditor}, Chartered Accountants, is "
        f"set out below. This statement is only intended to provide general information to "
        f"investors and is neither designed nor intended to be a substitute for professional tax "
        f"advice.",
        "IN VIEW OF THE INDIVIDUAL NATURE OF THE TAX CONSEQUENCES AND THE CHANGING TAX LAWS, EACH "
        "INVESTOR IS ADVISED TO CONSULT HIS OR HER OWN TAX ADVISOR WITH RESPECT TO THE SPECIFIC TAX "
        "IMPLICATIONS ARISING OUT OF THEIR PARTICIPATION IN THE OFFER.",
        "Special tax benefits available to the Company: Our Company is not entitled to any special "
        "tax benefits under the applicable tax laws as on the date of this offer document, other "
        "than deductions and allowances available in the ordinary course of business under the "
        "Income-tax Act, 1961.",
        "Special tax benefits available to the shareholders: The shareholders of our Company are "
        "not entitled to any special tax benefits under the applicable tax laws as on the date of "
        "this offer document.",
    ]


def key_regulations(iss: Issuer) -> tuple[str, list[tuple[str, str]]]:
    intro = ("The following is an overview of certain relevant laws, regulations and policies in "
             "India which are applicable to the operations of our Company. The information detailed "
             "below has been obtained from publications available in the public domain. The "
             "description below may not be exhaustive and is only intended to provide general "
             "information to investors, and is neither designed nor intended to substitute for "
             "professional legal advice.")
    regs = [
        ("The Companies Act, 2013", "Governs the incorporation, management and administration of "
         "companies in India, including provisions relating to prospectuses and public offers."),
        ("The Factories Act, 1948", "Regulates labour and safety in factories, including provisions "
         "relating to health, safety, welfare, working hours and employment of workers."),
        ("Environmental legislation", "The Environment (Protection) Act, 1986, the Water "
         "(Prevention and Control of Pollution) Act, 1974 and the Air (Prevention and Control of "
         "Pollution) Act, 1981 require consents to establish and operate from the relevant State "
         "Pollution Control Board."),
        ("Labour and industrial laws", "Including the Code on Wages, 2019, the Employees' Provident "
         "Funds and Miscellaneous Provisions Act, 1952, the Employees' State Insurance Act, 1948 "
         "and the Payment of Gratuity Act, 1972."),
        ("The Goods and Services Tax regime", "The Central Goods and Services Tax Act, 2017 and "
         "allied State legislation governing the levy and collection of GST."),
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
            f"The face value of each Equity Share is ₹ {fv} and the {w} Price is ₹ {PLACEHOLDER} "
            f"per Equity Share. The {w} Price and the {'Price Band' if iss.is_book_built else 'Offer Price'} "
            f"shall be determined by our Company in consultation with the {iss.lm_abbrev} and "
            f"advertised at least two Working Days prior to the Bid/{w} Opening Date."]),
        ("Rights of the Equity Shareholders", [
            "Subject to applicable laws, rules, regulations and guidelines and the Articles of "
            "Association, the equity shareholders shall have the right to receive dividends, to "
            "attend general meetings and exercise voting rights, to vote on a poll in proportion to "
            "their shareholding, and to receive offers for rights shares and be allotted bonus "
            "shares, if announced."]),
        ("Minimum Subscription", [
            f"If our Company does not receive the minimum subscription of 90% of the Fresh Issue, or "
            f"subscription level falls below 90% after the {w} Closing Date on account of "
            f"withdrawal of applications, or after technical rejections, or if the listing or "
            f"trading approval is not obtained, our Company shall forthwith refund the entire "
            f"subscription amount received in accordance with applicable law."]),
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
        + ("" if not sme else " Anchor Investors, where applicable, are not permitted to participate through "
                             "the ASBA process."),
        f"The {w} Procedure is subject to change in accordance with the SEBI ICDR Regulations, the SEBI "
        f"Master Circular for Issue of Capital and Disclosure Requirements and the operating instructions "
        f"issued by the Stock Exchange. Bidders are advised to read the General Information Document for "
        f"Investing in Public Issues, available on the websites of the {iss.lm_abbrev}, the Registrar and "
        f"the Stock Exchange, and to make their own judgement before submitting a Bid.",
    ]))

    if sme:
        blocks.append(("Revised Bidding Process for SME Issues", [
            f"With effect from 1 July 2025 the SME platforms of the Stock Exchanges revised the bidding "
            f"process applicable to issues on those platforms. The following apply to this {w} and Bidders "
            f"should note them before submitting a Bid:",
            f"(a) the Retail Individual Investor category has been replaced by the Individual Investor "
            f"category, and a Bid by an Individual Investor must be for a minimum of two Lots;",
            f"(b) Bids at the Cut-off Price are not available to any category of Bidder;",
            f"(c) once submitted, a Bid may not be modified or cancelled by any category of Bidder;",
            f"(d) on the {w} Closing Date the bidding window closes at 4:00 p.m. for all categories; and",
            f"(e) a UPI mandate must be accepted by the Bidder within the time specified by the Sponsor "
            f"Bank, failing which the Bid will not be considered.",
            f"Because a Bid may not be modified or cancelled and the Cut-off Price is unavailable, a Bidder "
            f"must decide the price and quantity before submitting the Bid.",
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
        f"specifying the price and the number of Equity Shares bid for, together with the details of the "
        f"bank account or UPI ID in which the Bid Amount is to be blocked. The Designated Intermediary "
        f"uploads the Bid on the electronic bidding platform of the Stock Exchange.",
        f"An individual Bidder applying through the UPI Mechanism must use a UPI ID created with a bank "
        f"that appears on the list of Self-Certified Syndicate Banks eligible to act as an issuer bank for "
        f"the UPI Mechanism, published on the website of SEBI. The Sponsor Bank initiates a mandate request "
        f"on the Bidder, who must accept it in the UPI application in order to authorise the blocking of "
        f"funds. The UPI Mechanism is available for applications up to ₹ 500,000; an application exceeding "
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
        f"The Bid Lot and the price band or the {'Offer' if not iss.is_book_built else 'Floor'} Price will "
        f"be decided by our Company in consultation with the {iss.lm_abbrev} and advertised in the "
        f"newspapers in which the pre-{w} advertisement is published, at least two Working Days before the "
        f"{w} Opening Date. {lot_note}",
        f"The Bid Amount is the number of Equity Shares bid for multiplied by the price bid, and is the "
        f"amount blocked in the Bidder's account. Where a Bidder revises a Bid upwards, the incremental Bid "
        f"Amount is blocked; a downward revision does not release the amount already blocked until "
        f"finalisation of the Basis of Allotment."
        + (" Bids in this Offer may not be revised." if sme else ""),
    ]))

    blocks.append(("Grounds for Technical Rejection", [
        f"A Bid is liable to be rejected on technical grounds, including where: the Bid cum Application "
        f"Form is incomplete or not signed; the PAN is not provided or does not match depository records; "
        f"the demat account details do not match, or the account is inactive or closed; the Bid Amount is "
        f"not blocked, or the UPI mandate is not accepted within the time specified; the Bid is submitted "
        f"without a valid bank account or UPI ID; the Bid is for less than the minimum Bid Lot; or the Bid "
        f"is made by a person not eligible to invest under applicable law."
        + (" A Bid at the Cut-off Price will be rejected, that facility not being available in this Offer."
           if sme else ""),
        f"Bidders are advised to retain the acknowledgement slip issued by the Designated Intermediary; it "
        f"is the only evidence of submission of the Bid.",
    ]))

    blocks.append(("Basis of Allotment", [
        f"The Basis of Allotment will be finalised by our Company and the Registrar in consultation with "
        f"the Designated Stock Exchange, in accordance with the SEBI ICDR Regulations. Allotment will be "
        f"made in dematerialised form only.",
        f"In the event of over-subscription, Allotment will be made on a proportionate basis within each "
        f"category, subject to the minimum Allotment being not less than the minimum Bid Lot. Where the "
        f"number of Equity Shares available in a category is less than the minimum Allotment, Allotment "
        f"within that category will be made by draw of lots, in the presence of a representative of the "
        f"Designated Stock Exchange."
        + (f" Allotment is further subject to Allotment being made to not less than 200 Allottees, failing "
           f"which the entire application money will be refunded." if sme else ""),
    ]))

    blocks.append(("Unblocking, Refunds and Listing", [
        f"Upon finalisation of the Basis of Allotment, the Registrar will instruct the SCSBs and the "
        f"Sponsor Bank to unblock the Bid Amount to the extent Equity Shares are not Allotted, and to "
        f"transfer the amount corresponding to the Equity Shares Allotted to the public issue account. "
        f"Where no Allotment is made, the entire Bid Amount is unblocked.",
        f"Our Company will procure the listing and commencement of trading of the Equity Shares on the "
        f"Stock Exchange within the timeline prescribed by SEBI, being three Working Days from the {w} "
        f"Closing Date. If our Company fails to make Allotment, unblock the Bid Amounts or list the Equity "
        f"Shares within the prescribed period, our Company shall be liable to pay interest at the rate "
        f"prescribed under applicable law.",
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

    return blocks


# ============================================================ regulatory disclosures

def other_regulatory_disclosures(iss: Issuer) -> list[tuple[str, list[str]]]:
    w = iss.offer_word
    lm = iss.lm_abbrev
    blocks: list[tuple[str, list[str]]] = []

    if iss.is_sme:
        capital = {"Regulation 229(1)": "is not more than ₹ 10 crore",
                   "Regulation 229(2)": "is more than ₹ 10 crore and not more than ₹ 25 crore"}.get(
                       iss.eligibility_regulation, f"will be {PLACEHOLDER}, which is not more than ₹ 25 crore,")
        elig = (
            f"Our Company is eligible for the {w} in accordance with {iss.eligibility_regulation} and other "
            f"applicable provisions of Chapter IX of the SEBI ICDR Regulations, as our post-{w} paid-up "
            f"capital {capital} and we satisfy the applicable eligibility criteria of the "
            f"{_exchange_short(iss)}. Our Company confirms that it is in compliance with the "
            f"conditions specified in Regulation 230 of the SEBI ICDR Regulations, to the extent "
            f"applicable.")
    else:
        elig = (f"Our Company is eligible for the {w} in accordance with Regulation 6(1) of the "
                f"SEBI ICDR Regulations.")
    # The Regulation 228 negative declarations are rendered once, from the recorded declarations, under
    # "Wilful Defaulters, Fraudulent Borrowers and Fugitive Economic Offenders" below — they are not
    # restated here, so the document cannot assert a clean record that the data does not support.
    blocks.append(("Eligibility for the " + w, [
        elig,
        f"For the confirmations required under Regulation 228 of the SEBI ICDR Regulations in respect of "
        f"our Company, our Promoters, the members of our Promoter Group and our Directors, see "
        f"“Wilful Defaulters, Fraudulent Borrowers and Fugitive Economic Offenders” below."]))

    if iss.is_sme:
        # An SME draft offer document is filed with the STOCK EXCHANGE for in-principle approval,
        # not with SEBI; SEBI receives the final offer document with the due diligence certificate.
        # The exchange disclaimer is therefore the primary disclaimer for an SME issue.
        exch = _exchange_short(iss)
        blocks.append((f"Disclaimer Clause of {exch}", [
            f"The {iss.doc_name} has been submitted to {exch} for its in-principle approval for the "
            f"listing of the Equity Shares on {exch}. {exch} shall scrutinise the {iss.doc_name} "
            f"and issue its observations thereon, and our Company shall carry out such changes to "
            f"the {iss.doc_name} as may be required by {exch} prior to the filing of the "
            f"{iss.doc_name_final} with the RoC.",
            f"IT IS TO BE DISTINCTLY UNDERSTOOD THAT SUBMISSION OF THE {iss.doc_name.upper()} TO "
            f"{exch.upper()} SHOULD NOT IN ANY WAY BE DEEMED OR CONSTRUED THAT THE SAME HAS BEEN "
            f"CLEARED OR APPROVED BY {exch.upper()}. {exch.upper()} DOES NOT IN ANY MANNER "
            f"WARRANT, CERTIFY OR ENDORSE THE CORRECTNESS OR COMPLETENESS OF ANY OF THE CONTENTS "
            f"OF THE {iss.doc_name.upper()}, NOR DOES IT WARRANT THAT THE EQUITY SHARES WILL BE "
            f"LISTED OR WILL CONTINUE TO BE LISTED ON {exch.upper()}, NOR DOES IT TAKE ANY "
            f"RESPONSIBILITY FOR THE FINANCIAL OR OTHER SOUNDNESS OF OUR COMPANY, ITS PROMOTERS, "
            f"ITS MANAGEMENT OR ANY SCHEME OR PROJECT OF OUR COMPANY. THE DISCLAIMER CLAUSE AS "
            f"INTIMATED BY {exch.upper()} TO OUR COMPANY, POST SCRUTINY OF THE "
            f"{iss.doc_name.upper()}, SHALL BE INCLUDED IN THE {iss.doc_name_final.upper()} PRIOR "
            f"TO FILING WITH THE ROC.",
        ]))
        blocks.append((f"Filing of the {iss.doc_name}", [
            f"THE {iss.doc_name.upper()} IS NOT BEING FILED WITH SEBI. This {w} being an issue on "
            f"{exch} in terms of Chapter IX of the SEBI ICDR Regulations, the {iss.doc_name} has "
            f"been filed with {exch} and not with SEBI, and SEBI shall not issue any observations "
            f"on the {iss.doc_name}.",
            f"A copy of the {iss.doc_name_final}, along with the due diligence certificate of the "
            f"{lm}, shall be furnished to SEBI in accordance with Regulation 246 of the SEBI ICDR "
            f"Regulations at the time of filing of the {iss.doc_name_final}, and a copy of the "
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

        blocks.append((f"Disclaimer Clause of the {_exchange_short(iss)}", [
            f"As required, a copy of the {iss.doc_name} will be submitted to the "
            f"{_exchange_short(iss)}. The disclaimer clause as intimated by the "
            f"{_exchange_short(iss)} to our Company, post scrutiny of the {iss.doc_name}, shall be "
            f"included in the {iss.doc_name_final} prior to filing with the RoC."]))

    blocks.append(("Listing", [
        f"An application will be made to the {_exchange_short(iss)} for permission to deal in and "
        f"for an official quotation of the Equity Shares. {_designated(iss)} shall be the "
        f"Designated Stock Exchange with which the Basis of Allotment will be finalised. If the "
        f"permissions to deal in and for an official quotation of the Equity Shares are not granted "
        f"by the Stock Exchange, our Company shall forthwith repay, without interest, all monies "
        f"received from the applicants in pursuance of the {iss.doc_name}, in accordance with "
        f"applicable law."]))

    blocks.append(("Consents", [
        "Consents in writing of our Directors, our Company Secretary and Compliance Officer, our "
        "Chief Financial Officer, the Statutory Auditor, the legal counsel, the Lead Manager, the "
        "Registrar to the Offer, the Bankers to the Company and the Market Maker (in the case of an "
        "SME offer) to act in their respective capacities have been obtained and shall be filed "
        "along with a copy of the offer document with the RoC as required under the Companies Act, "
        "2013, and such consents shall not be withdrawn up to the time of delivery of the offer "
        "document for registration with the RoC."]))

    blocks.append(("Price Information of Past Issues Handled by the " + lm, [
        f"The price information and the track record of the past issues handled by the {lm} shall "
        f"be disclosed in the {iss.doc_name_final} as required under the SEBI ICDR Regulations and "
        f"the SEBI Master Circular."]))

    blocks.append(("Stock Market Data of Equity Shares", [
        f"This being the first public {('offer' if iss.is_book_built else 'issue')} of the Equity "
        f"Shares of our Company, no stock market data is available for the Equity Shares."]))

    blocks.append(("Mechanism for Redressal of Investor Grievances", [
        "The agreement between the Registrar to the Offer and our Company provides for retention of "
        "records with the Registrar to the Offer for a period of at least eight years from the last "
        "date of despatch of the letters of Allotment, or demat credit, or unblocking of the ASBA "
        "Account, as the case may be, to enable the investors to approach the Registrar to the "
        "Offer for redressal of their grievances. Investors can contact the Company Secretary and "
        "Compliance Officer or the Registrar to the Offer in case of any pre-Offer or post-Offer "
        "related problems."]))

    return blocks


def articles_of_association(iss: Issuer) -> tuple[str, list[tuple[str, str]]]:
    intro = (f"The following is a summary of certain provisions of our Articles of Association. Each "
             f"provision below is numbered as per the corresponding article of our Articles of "
             f"Association and this summary does not purport to be complete or to constitute legal "
             f"advice. Capitalised terms used in this section have the meaning given to them in the "
             f"Articles of Association.")
    arts = [
        ("Share Capital", "The authorised share capital of our Company is as stated in Clause V of "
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
    return intro, arts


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
        "Signed by the Directors, the Chief Financial Officer and the Company Secretary and "
        "Compliance Officer of our Company.",
    ]


# ==================================================================== helpers

def dap_addr(a: dict) -> str:
    a = a or {}
    if not a:
        return PLACEHOLDER
    parts = [a.get("line1"), a.get("line2"), a.get("city"),
             f"{a.get('state', '')} {a.get('pincode', '')}".strip(), a.get("country", "India")]
    return ", ".join(x for x in parts if x)


def _draft(iss: Issuer) -> str:
    return fmt_date_long((iss.offer.get("documentDates") or {}).get("draftDate"))


def _industry_report(iss: Issuer) -> str:
    ind = iss.industry
    prov = ind.get("reportProvider", ind.get("reportSource", PLACEHOLDER))
    return f"“{ind.get('reportSource', 'the Industry Report')}” prepared by {prov}"


def _exchange_short(iss: Issuer) -> str:
    return {
        "BSE_SME": "BSE SME", "NSE_EMERGE": "NSE Emerge",
        "BOTH_SME": "BSE SME and NSE Emerge", "MAINBOARD": "Stock Exchanges",
    }.get(iss.offer.get("platform"), PLACEHOLDER)


def _designated(iss: Issuer) -> str:
    p = iss.offer.get("platform")
    if p == "BSE_SME":
        return "BSE Limited"
    if p == "NSE_EMERGE":
        return "National Stock Exchange of India Limited"
    return PLACEHOLDER
