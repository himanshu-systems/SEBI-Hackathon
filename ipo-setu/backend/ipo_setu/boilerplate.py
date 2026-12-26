"""Standard legend / boilerplate text library for the Draft Abridged Prospectus.

Wording follows the standardized format observed across post-March-2026 filings
(Pragyawan / REIL / SWARA) with SME and fixed-price variants per docs/FORMAT-BLUEPRINT.md.
Slots are filled from the Issuer model; anything price/allotment-dependent renders [●].
"""
from __future__ import annotations

from . import policy
from .model import PLACEHOLDER, Issuer, accountants, fmt_date_long, fmt_mn, fmt_num, say


def risks_first_offer(iss: Issuer) -> str:
    fv = iss.face_value
    w = iss.offer_word
    if iss.is_book_built:
        return (
            f"This being the first public issue of Equity Shares of our Company, there has been no formal market for "
            f"the Equity Shares of our Company. The face value of the Equity Shares is ₹ {fv} each. The Floor Price, "
            f"Cap Price and {w} Price, as determined by our Company, in consultation with the "
            f"{_lm_long(iss)} (“{iss.lm_abbrev}”), on the basis of the assessment of market demand for the Equity "
            f"Shares by way of the Book Building Process, in accordance with the SEBI ICDR Regulations, and as stated "
            f"in “Basis for {w} Price” on page {PLACEHOLDER} of the {iss.doc_name}, should not be taken to be "
            f"indicative of the market price of the Equity Shares after the Equity Shares are listed. No assurance "
            f"can be given regarding an active and/or sustained trading in the Equity Shares or regarding the price "
            f"at which the Equity Shares will be traded after listing."
        )
    return (
        f"This being the first public issue of Equity Shares of our Company, there has been no formal market for the "
        f"Equity Shares of our Company. The face value of the Equity Shares is ₹ {fv} each. The {w} Price, as "
        f"determined and justified by our Company, in consultation with the {_lm_long(iss)} (“{iss.lm_abbrev}”), as "
        f"stated in “Basis for {w} Price” on page {PLACEHOLDER} of the {iss.doc_name}, should not be taken to be "
        f"indicative of the market price of the Equity Shares after the Equity Shares are listed. No assurance can "
        f"be given regarding an active and/or sustained trading in the Equity Shares or regarding the price at which "
        f"the Equity Shares will be traded after listing."
    )


def general_risk(iss: Issuer) -> str:
    w = iss.offer_word
    return (
        f"Investment in equity and equity-related securities involve a degree of risk and investors should not "
        f"invest any funds in the {w} unless they can afford to take the risk of losing their investment. Investors "
        f"are advised to read the risk factors carefully before taking an investment decision in the {w}. For taking "
        f"an investment decision, investors must rely on their own examination of our Company and the {w}, including "
        f"the risks involved. The Equity Shares in the {w} have neither been recommended nor approved by the "
        f"Securities and Exchange Board of India (“SEBI”), nor does SEBI guarantee the accuracy or adequacy of the "
        f"contents of the {iss.doc_name}. Specific attention of the investors is invited to “Risk Factors” on page "
        f"{PLACEHOLDER} of the {iss.doc_name}."
    )


def absolute_responsibility(iss: Issuer) -> str:
    para = (
        f"Our Company, having made all reasonable inquiries, accepts responsibility for and confirms that the "
        f"{iss.doc_name} contains all information with regard to our Company and the {iss.offer_word}, which is "
        f"material in the context of the {iss.offer_word}, that the information contained in the {iss.doc_name} is "
        f"true and correct in all material aspects and is not misleading in any material respect, that the opinions "
        f"and intentions expressed herein are honestly held and that there are no other facts, the omission of which "
        f"makes the {iss.doc_name} as a whole or any of such information or the expression of any such opinions or "
        f"intentions misleading in any material respect."
    )
    if iss.has_ofs:
        para += (
            f" Further, each of the Selling Shareholders, severally and not jointly, accepts responsibility for and "
            f"confirms only such statements expressly and specifically made or confirmed by such Selling Shareholder "
            f"in the {iss.doc_name} solely in relation to itself and its respective portion of the Offered Shares, "
            f"and assumes responsibility that such statements are true and correct in all material respects and not "
            f"misleading in any material respect. No Selling Shareholder assumes responsibility for any other "
            f"statements, disclosures or undertakings in the {iss.doc_name}."
        )
    return para


def listing_para(iss: Issuer) -> str:
    return (
        f"The Equity Shares offered through the {iss.doc_name_final} are proposed to be listed on "
        f"{iss.exchange_names}. For the purposes of the {iss.offer_word}, the Designated Stock Exchange shall be "
        f"{iss.designated_exchange}."
    )


def pre_ipo_footnote(iss: Issuer) -> str | None:
    pp = iss.offer.get("preIpoPlacement") or {}
    if not pp.get("intended"):
        return None
    cap = fmt_mn(pp.get("capMn"))
    return (
        f"Our Company, in consultation with the {iss.lm_abbrev}, may consider an issue of specified securities, as "
        f"may be permitted under applicable law, aggregating up to ₹ {cap} million, at its discretion, prior to "
        f"filing of the {iss.doc_name_final} with the RoC (“Pre-IPO Placement”). The Pre-IPO Placement, if "
        f"undertaken, will be at a price to be decided by our Company, in consultation with the {iss.lm_abbrev}. If "
        f"the Pre-IPO Placement is completed, the amount raised pursuant to the Pre-IPO Placement will be reduced "
        f"from the Fresh Issue, subject to compliance with Rule 19(2)(b) of the SCRR. The Pre-IPO Placement, if "
        f"undertaken, shall not exceed {policy.share('pre_ipo_share'):.0%} of the size of the Fresh Issue. Prior to the completion of the "
        f"{iss.offer_word}, our Company shall appropriately intimate the subscribers to the Pre-IPO Placement, prior "
        f"to allotment pursuant to the Pre-IPO Placement, that there is no guarantee that our Company may proceed "
        f"with the {iss.offer_word} or that the {iss.offer_word} may be successful and will result in listing of the "
        f"Equity Shares on the Stock Exchange. Further, relevant disclosures in relation to such intimation to the "
        f"subscribers to the Pre-IPO Placement (if undertaken) shall be appropriately made in the relevant sections "
        f"of the {iss.doc_name_final} and the Prospectus."
    )


def capital_after(iss: Issuer) -> str:
    """The paid-up capital after the issue against the most an SME may have. The comparison is made only where it holds:
    when the capital is unknown it is open, and when it is above the limit check EL-01 says so."""
    after, most = iss.capital_after_mn(), policy.mn("paid_up_cap")
    small = {"Regulation 229(1)": "is not more than ₹ 10 crore", "Regulation 229(2)": "is more than ₹ 10 crore and not more than ₹ 25 crore"}.get(iss.eligibility_regulation)
    return f"will be ₹ {fmt_num(None if after is None else after / 10)} crore" + (f", which {small}" if small and after is not None and after <= most else "")


def eligibility_cell(iss: Issuer) -> str:
    w = iss.offer_word
    if iss.is_sme:
        # From 1 July 2025 the SME platforms replaced the Retail Individual Investor category
        # with an Individual Investor category, whose minimum bid is two lots.
        cats = ("Qualified Institutional Buyers (“QIBs”), Non-Institutional Investors (“NIIs”) and "
                "Individual Investors (“IIs”)") if iss.is_book_built else "Individual Investors and other investors"
        return (
            f"This {w} is being made pursuant to {iss.eligibility_regulation} of Chapter IX of the Securities and Exchange Board of India "
            f"(Issue of Capital and Disclosure Requirements) Regulations, 2018, as amended (“SEBI ICDR "
            f"Regulations”), as our Company is an SME whose post-{w} paid-up capital {capital_after(iss)}. "
            f"For further details, see “Other Regulatory and Statutory Disclosures – Eligibility for the {w}” on "
            f"page {PLACEHOLDER} of the {iss.doc_name}. For details in relation to share allocation and reservation "
            f"among the Market Maker, {cats}, see “{w} Structure” on page {PLACEHOLDER} of the {iss.doc_name}."
        )
    return (
        f"This {w} is being made pursuant to Regulation 6(1) of the Securities and Exchange Board of India (Issue "
        f"of Capital and Disclosure Requirements) Regulations, 2018, as amended (“SEBI ICDR Regulations”). For "
        f"further details, see “Other Regulatory and Statutory Disclosures – Eligibility for the {w}” on page "
        f"{PLACEHOLDER} of the {iss.doc_name}. For details in relation to share allocation and reservation among "
        f"Qualified Institutional Bidders, Non-Institutional Investors and Retail Individual Investors, see "
        f"“{w} Structure” on page {PLACEHOLDER} of the {iss.doc_name}."
    )


def preamble_title(iss: Issuer) -> str:
    return ("IN THE NATURE OF DRAFT ABRIDGED PROSPECTUS - MEMORANDUM CONTAINING SALIENT FEATURES OF THE "
            + iss.doc_name.upper())


def qr_caption(iss: Issuer) -> str:
    return (f"Please scan this QR code to view the {iss.doc_name} and the Draft Abridged Prospectus")


def preamble_paras(iss: Issuer) -> list[str]:
    lm_sites = " and ".join(
        say(lm, "website")
        for lm in (iss.intermediaries.get("leadManagers") or [{}])) or PLACEHOLDER
    exch_sites = {
        "BSE_SME": "BSE Limited at www.bseindia.com",
        "NSE_EMERGE": "National Stock Exchange of India Limited at www.nseindia.com",
        "BOTH_SME": "BSE Limited and National Stock Exchange of India Limited at www.bseindia.com and www.nseindia.com, respectively",
        "MAINBOARD": "National Stock Exchange of India Limited and BSE Limited at www.nseindia.com and www.bseindia.com, respectively",
    }.get(iss.offer.get("platform"), PLACEHOLDER)
    p1 = (
        f"The following is a general summary of certain disclosures in the {iss.doc_name} and the terms of the "
        f"{iss.offer_word} and it is not exhaustive, nor does it purport to contain a summary of all the disclosures "
        f"in the {iss.doc_name} or all details relevant to prospective investors. This summary should be read in "
        f"conjunction with, and is qualified in its entirety by, the more detailed information appearing elsewhere "
        f"in the {iss.doc_name}, which is available at the websites of SEBI at www.sebi.gov.in, {exch_sites}, the "
        f"Company at {say(iss.identity, 'website')} and the {iss.lm_abbrev} at {lm_sites}."
    )
    p2 = (
        f"References below to page numbers are to page numbers of the {iss.doc_name} dated "
        f"{fmt_date_long((iss.offer.get('documentDates') or {}).get('draftDate'))}. Unless otherwise specified all capitalised terms used herein and not specifically "
        f"defined bear the same meaning as ascribed to them in the {iss.doc_name}."
    )
    return [p1, p2]


def closing_legends(iss: Issuer) -> list[str]:
    return [
        (
            "The Equity Shares offered in the "
            f"{iss.offer_word} have not been and will not be registered under the U.S. Securities Act of 1933, as "
            "amended (the “U.S. Securities Act”) or any state securities laws in the United States, and unless so "
            "registered, may not be offered or sold within the United States, except pursuant to an exemption from, "
            "or in a transaction not subject to, the registration requirements of the U.S. Securities Act and in "
            "accordance with any applicable U.S. state securities laws. Accordingly, the Equity Shares are being "
            "offered and sold outside the United States in ‘offshore transactions’ as defined in and in reliance on "
            "Regulation S under the U.S. Securities Act and the applicable laws of the jurisdictions where such "
            "offers and sales are made."
        ),
        (
            "The Equity Shares have not been and will not be registered, listed or otherwise qualified in any other "
            "jurisdiction outside India and may not be offered or sold, and applications may not be made by persons "
            "in any such jurisdiction, except in compliance with the applicable laws of such jurisdiction."
        ),
    ]


def cert_footnote(iss: Issuer, purpose: str = "WACA") -> str:
    ca = iss.intermediaries.get("certifyingCA") or {}
    frn_txt = f" (FRN: {ca['frn']})" if ca.get("frn") else ""
    papers = [c for c in ca.get("certificates") or [] if c.get("date")]
    date = next((c["date"] for c in papers if c.get("purpose") == purpose), None) or next((c["date"] for c in papers), None)
    return (f"As certified by {accountants(ca)}{frn_txt}, pursuant to their certificate dated "
            f"{fmt_date_long(date)}.")


# ------------------------------------------------------------------ helpers

def _lm_long(iss: Issuer) -> str:
    n = len(iss.intermediaries.get("leadManagers") or [])
    if iss.is_book_built:
        return "book running lead manager" + ("s" if n > 1 else "")
    return "lead manager" + ("s" if n > 1 else "")
