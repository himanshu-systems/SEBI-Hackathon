"""Full Draft (Red Herring) Prospectus builder — SEBI ICDR Schedule VI, Part A.

Produces a substantially-complete offer document: cover page, table of contents and
the ten statutory sections (~33 chapters), rendered from one Issuer Data Model. The
financial narrative chapters — Basis for Offer Price and Management's Discussion and
Analysis — are *computed* from the restated financials, not templated, so every ratio
and every period-over-period movement provably ties to the data. Price/allotment-
dependent values render ``[●]``.

Running text a person has accepted (`narrative` in the data) is printed with the figures of the
day. With `use_ai_narrative=True`, a section that has none is drafted (see ai/narrative.py) and
marked as a draft; without a key it is written from the data by plain rules.
"""
from __future__ import annotations

import re

from .. import boilerplate as dap_bp, policy
from ..entries import listed
from ..model import (PLACEHOLDER, Issuer, accountants, fmt_date_long, fmt_mn, fmt_num, fmt_pct,
                     fmt_rupees, fmt_shares, join_names, say)
from . import parts, prospectus_bp as pbp
from .docx_helpers import (BANNER_PT, BODY_PT, CHAPTER_TITLE_PT, COLOR_LINK,
                           CONTENT_W_IN, SMALL_PT, _fill_cell, _qr_png,
                           add_group_row, asset_frame, asset_image, draft_note, footnote,
                           fill_in_fields_on_opening, new_document, page_break, page_number_of, para,
                           recordable, table, title_bar)


# ==================================================================== public API

def build_prospectus(iss: Issuer, out_path: str, *, use_ai_narrative: bool = False, doc=None) -> str:
    """Write the offer document to `out_path`, or say it to `doc` (see preview.Record)."""
    if doc is None:
        doc = new_document(iss)
        doc.chapter_marks = {issue_title(iss, t): f"chapter_{n}" for t, n in CHAPTER_NUM.items()}
        fill_in_fields_on_opening(doc)
    from ..ai import narrative as narrative_mod
    narr = narrative_mod.for_document(iss, use_ai_narrative)

    _cover(doc, iss)
    _toc(doc, iss)

    _section(doc, "SECTION I: GENERAL")
    _ch_definitions(doc, iss)
    _ch_conventions(doc, iss)
    _ch_forward_looking(doc, iss)

    _section(doc, "SECTION II: RISK FACTORS")
    _ch_risk_factors(doc, iss, narr)

    _section(doc, "SECTION III: INTRODUCTION")
    _ch_the_offer(doc, iss)
    _ch_summary(doc, iss, narr)
    _ch_summary_contingent(doc, iss)
    _ch_summary_related_party(doc, iss)
    _ch_general_information(doc, iss)
    _ch_capital_structure(doc, iss)

    _section(doc, "SECTION IV: PARTICULARS OF THE OFFER")
    _ch_objects(doc, iss)
    _ch_basis_for_price(doc, iss)
    _ch_tax_benefits(doc, iss)

    _section(doc, "SECTION V: ABOUT THE COMPANY")
    _ch_industry(doc, iss, narr)
    _ch_business(doc, iss, narr)
    _ch_key_regulations(doc, iss)
    _ch_history(doc, iss)
    _ch_management(doc, iss)
    _ch_promoters(doc, iss)
    _ch_group_companies(doc, iss)
    _ch_dividend(doc, iss)

    _section(doc, "SECTION VI: FINANCIAL INFORMATION")
    _ch_restated_financials(doc, iss)
    _ch_other_financial(doc, iss)
    _ch_mdna(doc, iss)
    _ch_capitalisation(doc, iss)
    _ch_indebtedness(doc, iss)

    _section(doc, "SECTION VII: LEGAL AND OTHER INFORMATION")
    _ch_litigation(doc, iss)
    _ch_approvals(doc, iss)
    _ch_regulatory_disclosures(doc, iss)

    _section(doc, "SECTION VIII: OFFER RELATED INFORMATION")
    _ch_terms_of_offer(doc, iss)
    _ch_offer_structure(doc, iss)
    _ch_offer_procedure(doc, iss)
    _ch_foreign_ownership(doc, iss)

    _section(doc, "SECTION IX: MAIN PROVISIONS OF THE ARTICLES OF ASSOCIATION")
    _ch_articles(doc, iss)

    _section(doc, "SECTION X: OTHER INFORMATION")
    _ch_material_contracts(doc, iss)
    _ch_declaration(doc, iss)

    doc.save(out_path)
    return out_path


#: Sections and their chapters, in order.
OUTLINE = {
    "SECTION I: GENERAL": [
        "Definitions and Abbreviations",
        "Certain Conventions, Presentation of Financial, Industry and Market Data",
        "Forward-Looking Statements"],
    "SECTION II: RISK FACTORS": ["Risk Factors"],
    "SECTION III: INTRODUCTION": [
        "The Offer", "Summary of the Offer Document", "Summary of Contingent Liabilities",
        "Summary of Related Party Transactions", "General Information", "Capital Structure"],
    "SECTION IV: PARTICULARS OF THE OFFER": [
        "Objects of the Offer", "Basis for Offer Price", "Statement of Special Tax Benefits"],
    "SECTION V: ABOUT THE COMPANY": [
        "Industry Overview", "Our Business", "Key Regulations and Policies",
        "History and Certain Corporate Matters", "Our Management", "Our Promoters and Promoter Group",
        "Our Group Companies", "Dividend Policy"],
    "SECTION VI: FINANCIAL INFORMATION": [
        "Restated Financial Information", "Other Financial Information",
        "Management's Discussion and Analysis of Financial Position and Results of Operations",
        "Capitalisation Statement", "Financial Indebtedness"],
    "SECTION VII: LEGAL AND OTHER INFORMATION": [
        "Outstanding Litigation and Material Developments", "Government and Other Approvals",
        "Other Regulatory and Statutory Disclosures"],
    "SECTION VIII: OFFER RELATED INFORMATION": [
        "Terms of the Offer", "Offer Structure", "Offer Procedure",
        "Restrictions on Foreign Ownership of Indian Securities"],
    "SECTION IX: MAIN PROVISIONS OF THE ARTICLES OF ASSOCIATION": [
        "Main Provisions of the Articles of Association"],
    "SECTION X: OTHER INFORMATION": ["Material Contracts and Documents for Inspection", "Declaration"],
}

#: chapter title -> number. Numbers come from the order above and are written down nowhere else, so
#: the contents page, the chapters and the reviewer's checklist cannot number them differently.
CHAPTER_NUM = {t: n for n, t in enumerate((t for ts in OUTLINE.values() for t in ts), start=1)}

#: (title, chapter number, or None for a section heading)
TOC = [row for section, titles in OUTLINE.items() for row in [(section, None), *((t, CHAPTER_NUM[t]) for t in titles)]]


# ==================================================================== layout helpers

# --------------------------------------------------------------------- assets
#: Who to name on a placeholder frame, by asset source. Mirrors assets.SOURCES.
_ASSET_OWNER_LABEL = {
    "company": "the Company",
    "intermediary": "the appointed intermediary",
    "industry_report": "the industry research agency, with the report",
    "auto": "generated from the data in this document",
}


def _assets_for(iss: Issuer, asset_id: str) -> list:
    """Files the issuer has attached against one asset slot."""
    raw = (iss.d.get("assets") or {}).get(asset_id)
    if raw is None:
        return []
    return raw if isinstance(raw, list) else [raw]


def _asset_block(doc, iss: Issuer, asset_id: str, *, width_in: float = 3.0,
                 max_items: int | None = None):
    """Render one asset slot: the supplied images, or a named frame if there are none.

    Applicability and ownership come from ipo_setu.assets, so the document and the
    asset register cannot disagree about what belongs where.
    """
    from .. import assets as A

    spec = A.BY_ID.get(asset_id)
    if spec is None or not spec.is_applicable(iss):
        return
    files = _assets_for(iss, asset_id)
    if files:
        for f in (files[:max_items] if max_items else files):
            src = f.get("data") if isinstance(f, dict) else f
            cap = f.get("caption", "") if isinstance(f, dict) else ""
            asset_image(doc, src, cap, width_in=width_in)
        return
    if spec.source == "auto":
        # Nothing to collect: the chart is drawn from data already in the document.
        return
    owner = _ASSET_OWNER_LABEL.get(spec.source, "the Company")
    want = spec.expected_count(iss)
    label = spec.title if not want else f"{spec.title} ({want} expected)"
    asset_frame(doc, label, owner)


@recordable
def _section(doc, text: str):
    page_break(doc)
    para(doc, text, size=CHAPTER_TITLE_PT, bold=True, align="center", space_before=6, space_after=6, level=0)


#: Headings that carry the offer word. "Offer for Sale" is deliberately absent — OFS is the
#: standard term on both platforms and must not be rewritten.
_OFFER_HEADINGS = ("The Offer", "Objects of the Offer", "Basis for Offer Price",
                   "Terms of the Offer", "Offer Structure", "Offer Procedure",
                   "Summary of the Offer Document")


def issue_title(iss: Issuer, title: str) -> str:
    """Render a chapter title in the issuer's own vocabulary — SME filings say 'Issue'."""
    w = iss.offer_word
    if w == "Offer" or title not in _OFFER_HEADINGS:
        return title
    return title.replace("Offer", w)


def toc_for(iss: Issuer):
    return [(t if n is None else issue_title(iss, t), n) for t, n in TOC]


@recordable
def _chapter(doc, iss: Issuer, title: str):
    page_break(doc)
    n = CHAPTER_NUM[title]
    para(doc, f"{n}. {issue_title(iss, title).upper()}", size=CHAPTER_TITLE_PT, bold=True,
         align="center", space_before=2, space_after=6, level=1, mark=f"chapter_{n}")


def _sub(doc, text: str):
    para(doc, text, size=BODY_PT, bold=True, underline=True, align="left",
         space_before=6, space_after=2, level=2)


def _bullet(doc, text: str):
    para(doc, "• " + text, align="left", space_after=1)


def _intermediaries_table(doc, iss: Issuer, items: list[dict], *, show_reg: bool = True,
                          logo_asset_id: str | None = None):
    if logo_asset_id:
        _asset_block(doc, iss, logo_asset_id, width_in=1.4)
    rows = [[say(it, "name") + (f"\n(formerly {it['formerName']})" if it.get("formerName") else ""), say(it, "contactPerson"),
             (f"Email: {say(it, 'email')}\nTelephone: {say(it, 'telephone')}\nWebsite: {say(it, 'website')}", {"color": COLOR_LINK})]
            + ([say(it, "sebiRegistrationNo")] if show_reg else []) for it in items or [{}]]
    headers = ["Name", "Contact Person", "Email, Telephone and Website"] + (["SEBI Registration No."] if show_reg else [])
    widths = [2.4, 1.5, 2.3, 1.2] if show_reg else [3.0, 1.6, 2.8]
    table(doc, headers, rows, widths_in=widths, size=BODY_PT - 0.5)


def _periods_phrase(periods: list[dict]) -> str:
    labels = [p.get("phraseLabel") or p.get("label") or parts.short(p) for p in periods]
    if not labels:
        return PLACEHOLDER
    if len(labels) == 1:
        return labels[0]
    return ", ".join(labels[:-1]) + " and " + labels[-1]


# ==================================================================== cover + TOC

def _cover(doc, iss: Issuer):
    idn, w = iss.identity, iss.offer_word
    url = iss.offer.get("qrCodeUrl")
    if url:
        asset_image(doc, _qr_png(url), f"(Please scan this QR Code to view the {iss.doc_name})", width_in=0.9)
    else:
        asset_frame(doc, "QR code to the draft offer document", "the Company, once the draft is hosted")
    # Every reference filing opens with the issuer's mark; a cover without one reads
    # as a draft even when the text is complete.
    _asset_block(doc, iss, "logo.company", width_in=1.6)
    para(doc, iss.doc_name.upper(), size=12, bold=True, align="center", space_after=1)
    para(doc, f"Dated {pbp._draft(iss)}", size=BODY_PT, align="center", space_after=1)
    para(doc, f"(The {iss.doc_name} will be updated upon filing with the RoC)",
         size=BODY_PT - 0.5, italic=True, align="center", space_after=1)
    para(doc, "Please read Section 26 and 32 of the Companies Act, 2013", size=BODY_PT - 0.5,
         align="center", space_after=1)
    para(doc, f"100% Book Built {w}" if iss.is_book_built else f"Fixed Price {w}", size=BODY_PT - 0.5, bold=True, align="center", space_after=6)

    para(doc, iss.legal_name.upper(), size=BANNER_PT, bold=True, align="center", space_after=1)
    para(doc, f"CORPORATE IDENTITY NUMBER: {say(idn, 'cin')}", size=BODY_PT, bold=True,
         align="center", space_after=3)
    para(doc, f"Our Company was incorporated as {iss.first_name} on {fmt_date_long(idn.get('incorporationDate'))}. For details of "
              f"changes in the name and the registered office of our Company, see “History and Certain Corporate Matters”.",
         size=BODY_PT - 0.5, space_after=3)
    parts.contacts(doc, iss)
    para(doc, "OUR PROMOTERS: " + (join_names(iss.promoter_names).upper() or PLACEHOLDER),
         bold=True, align="center", space_before=3, space_after=3)

    # offer box
    title_bar(doc, f"THE {w.upper()}")
    shares, mn = iss.whole_offer()
    price, face = iss.issue_price, iss.offer.get("faceValue")
    premium = price - face if price and face else None
    box = (f"INITIAL PUBLIC {w.upper()} OF UP TO {fmt_shares(shares)} EQUITY SHARES OF "
           f"FACE VALUE OF ₹ {iss.face_value} EACH (THE “EQUITY SHARES”) OF {iss.legal_name.upper()} (THE “COMPANY” OR THE "
           f"“ISSUER”) FOR CASH AT A PRICE OF ₹ {fmt_rupees(price)} PER EQUITY SHARE (INCLUDING A SHARE PREMIUM OF "
           f"₹ {fmt_rupees(premium)} PER EQUITY SHARE) (THE “{w.upper()} PRICE”), AGGREGATING UP TO "
           f"₹ {fmt_mn(mn)} MILLION, COMPRISING {' AND '.join(parts.pieces(iss)).upper()}.")
    para(doc, box, size=BODY_PT - 0.5, align="justify", space_before=2, space_after=2)
    for line in pbp.cover_nature(iss):
        para(doc, line, size=BODY_PT - 0.5, bold=True, align="justify", space_after=2)
    parts.selling_shareholders(doc, iss)

    for bar, text in [
        (f"RISKS IN RELATION TO THE FIRST {w.upper()}", dap_bp.risks_first_offer(iss)),
        ("GENERAL RISKS", dap_bp.general_risk(iss)),
        ("COMPANY'S AND SELLING SHAREHOLDERS' ABSOLUTE RESPONSIBILITY" if iss.has_ofs
         else "COMPANY'S ABSOLUTE RESPONSIBILITY", dap_bp.absolute_responsibility(iss)),
        ("LISTING", dap_bp.listing_para(iss)),
    ]:
        title_bar(doc, bar)
        para(doc, text, size=BODY_PT - 0.5, space_after=2)

    title_bar(doc, f"{iss.lm_title}")
    _intermediaries_table(doc, iss, iss.intermediaries.get("leadManagers") or [],
                          logo_asset_id="logo.brlm")
    title_bar(doc, f"REGISTRAR TO THE {w.upper()}")
    _intermediaries_table(doc, iss, [iss.intermediaries.get("registrar") or {}],
                          logo_asset_id="logo.registrar")
    parts.programme(doc, iss)


def _toc(doc, iss: Issuer):
    page_break(doc)
    para(doc, "TABLE OF CONTENTS", size=12, bold=True, align="center", space_after=6)
    t = table(doc, ["", "Page"], [], widths_in=[CONTENT_W_IN - 0.9, 0.9], size=BODY_PT)
    for title, n in toc_for(iss):
        if n is None:
            add_group_row(t, title)
        else:
            cells = t.add_row().cells
            _fill_cell(cells[0], f"{n}. {title}", size=BODY_PT, align="left")
            page_number_of(cells[1], f"chapter_{n}")


# ==================================================================== SECTION I

def _ch_definitions(doc, iss: Issuer):
    _chapter(doc, iss, "Definitions and Abbreviations")
    para(doc, "Unless the context otherwise indicates, requires or implies, the following terms shall have "
              "the meanings ascribed to them below in this offer document, and references to any statute, "
              "regulation, rules or guidelines shall include amendments thereto, from time to time.")
    for group, terms in pbp.build_definitions(iss):
        _sub(doc, group)
        table(doc, ["Term", "Description"], [[(term, {"bold": True}), meaning] for term, meaning in terms],
              widths_in=[2.1, CONTENT_W_IN - 2.1], size=BODY_PT - 0.5, align_cells=["left", "justify"])
    _glossary(doc, iss)


def _ch_conventions(doc, iss: Issuer):
    _chapter(doc, iss, "Certain Conventions, Presentation of Financial, Industry and Market Data")
    for sub, paras in pbp.conventions(iss):
        _sub(doc, sub)
        for p in paras:
            para(doc, p)


def _ch_forward_looking(doc, iss: Issuer):
    _chapter(doc, iss, "Forward-Looking Statements")
    for p in pbp.forward_looking(iss):
        para(doc, p)


# ==================================================================== SECTION II

def _ch_risk_factors(doc, iss: Issuer, narr: dict):
    _chapter(doc, iss, "Risk Factors")
    para(doc, f"An investment in equity shares involves a high degree of risk. Investors should carefully "
              f"consider all the information in the {iss.doc_name}, including the risks and uncertainties "
              f"described below, together with the “Restated Financial Information”, before making an "
              f"investment in the {iss.offer_word}. If any or a combination of the following risks were to "
              f"occur, our business, results of operations, financial condition and cash flows could suffer, "
              f"the trading price of the Equity Shares could decline, and investors may lose all or part of "
              f"their investment.")
    text = narr.get("risk-factors")
    register = iss.business.get("riskFactors") or []
    top10 = (iss.d.get("riskFactors") or {}).get("top10") or []
    n = 1

    def drafted(n):
        for p in text["paragraphs"]:
            if p["topic"]:
                para(doc, f"{n}. {p['topic']}", bold=True, align="left", space_before=5, space_after=2)
            para(doc, p["text"] if p["topic"] else f"{n}. {p['text']}", space_after=4)
            n += 1
        draft_note(doc, text)
        return n

    if text and not text.get("adds") or not register and (top10 or text):
        _sub(doc, "Internal Risk Factors")
        if not text or text.get("adds"):                # the company's own words first
            for rf in top10:
                para(doc, f"{n}. {say(rf, 'text')}", space_after=4)
                n += 1
        if text:
            n = drafted(n)
    # The register carries the issuer's own filed risk factors and continues the same numbering.
    n = _risk_register(doc, iss, n)
    if register and text and text.get("adds"):
        _sub(doc, "Further Internal Risk Factors")
        n = drafted(n)
    if n == 1:
        para(doc, PLACEHOLDER)


RISK_CATEGORY_HEADS = [
    ("internal_business", "Risks Relating to our Business and Operations"),
    ("internal_financial", "Risks Relating to our Financial Condition"),
    ("internal_legal", "Risks Relating to Litigation, Regulation and Approvals"),
    ("internal_management", "Risks Relating to our Promoters, Management and Group"),
    ("external_industry", "Risks Relating to our Industry"),
    ("external_macro", "External Risks Relating to India and the Macroeconomic Environment"),
    ("offer_related", "Risks Relating to the {w} and the Equity Shares"),
]


def _risk_register(doc, iss: Issuer, start: int = 1) -> int:
    """Render the numbered risk-factor register, grouped as filings group it. Returns the next number."""
    items = iss.business.get("riskFactors") or []
    if not items:
        return start
    n = start
    by_cat: dict[str, list[dict]] = {}
    for rf in items:
        by_cat.setdefault(rf.get("category") or "internal_business", []).append(rf)
    for cat, head in RISK_CATEGORY_HEADS:
        group = by_cat.get(cat)
        if not group:
            continue
        _sub(doc, head.format(w=iss.offer_word))
        for rf in group:
            para(doc, f"{n}. {say(rf, 'title')}", bold=True, align="left", space_before=5,
                 space_after=2)
            for body in rf.get("body") or [PLACEHOLDER]:
                para(doc, body, space_after=2)
            if rf.get("quantification"):
                # Exchanges reject risk factors that are not sized; keep the figure adjacent to the risk.
                para(doc, rf["quantification"], italic=True, size=BODY_PT - 0.5, space_after=3)
            n += 1
    return n


# ==================================================================== SECTION III

def _ch_the_offer(doc, iss: Issuer):
    _chapter(doc, iss, "The Offer")
    w, offer = iss.offer_word, parts.offer(iss)
    rows = [[f"{w} of Equity Shares", offer["total"]], ["of which:", ""], ["Fresh Issue", offer["fresh"]], ["Offer for Sale", offer["sale"]]]
    if iss.is_sme:
        kept = (iss.offer.get("reservations") or {}).get("marketMakerPortionShares")
        rows.append(["Market Maker Reservation Portion", f"Up to {fmt_shares(kept)} Equity Shares"])
    if iss.is_book_built:
        qib, others, small = parts.allocation(iss)
        rows += [
            ["A) QIB Portion", f"Not more than {PLACEHOLDER} Equity Shares (not more than {qib} of the Net {w})"],
            ["B) Non-Institutional Portion", f"Not less than {PLACEHOLDER} Equity Shares (not less than {others} of the Net {w})"],
            [f"C) {'Individual Investor' if iss.is_sme else 'Retail'} Portion", f"Not less than {PLACEHOLDER} Equity Shares (not less than {small} of the Net {w})"],
        ]
    else:
        rows += [["Allocation", f"Net {w} to the public, allocated in accordance with Regulation {'253(3)' if iss.is_sme else '32(4)'} of the SEBI ICDR Regulations"]]
    rows += [
        [f"Pre-{w} Equity Shares", f"{fmt_shares(iss.capital.get('sharesOutstanding'))} Equity Shares"],
        [f"Post-{w} Equity Shares", f"{fmt_shares(iss.shares_after())} Equity Shares"],
        ["Use of Net Proceeds", f"See “Objects of the {w}”." + (" Our Company will not receive any proceeds from the Offer for Sale." if iss.has_ofs else "")],
    ]
    table(doc, ["Particulars", "Details"], [[(a, {"bold": not b or a[1] == ")"}), b] for a, b in rows],
          widths_in=[2.4, CONTENT_W_IN - 2.4], size=BODY_PT - 0.5)
    footnote(doc, parts.authority(iss), italic=True)
    footnote(doc, f"The {w} is being made through the {'Book Building Process' if iss.is_book_built else 'Fixed Price Process'} "
                  f"in accordance with the SEBI ICDR Regulations. The {w} Price will be determined by our Company "
                  f"in consultation with the {iss.lm_abbrev}.", italic=True)


def _ch_summary(doc, iss: Issuer, narr: dict):
    _chapter(doc, iss, "Summary of the Offer Document")
    w = iss.offer_word
    para(doc, "The following is a general summary of certain disclosures included in this offer document and "
              "is neither exhaustive, nor purports to contain a summary of all the disclosures in this offer "
              "document, nor all details relevant to prospective investors.")
    _sub(doc, "Primary Business")
    text = narr.get("business-overview")
    para(doc, text["paragraphs"][0]["text"] if text else say(iss.business, "overview"))
    _sub(doc, "Summary of the Industry")
    para(doc, (iss.industry.get("summaryParagraphs") or [PLACEHOLDER])[0])
    para(doc, f"For an overview of the industry in which we operate, see “Industry Overview” (Source: "
              f"{say(iss.industry, 'reportSource')}).")
    _sub(doc, "Promoters")
    para(doc, f"The Promoters of our Company are {listed(iss.promoter_names) if iss.promoter_names else PLACEHOLDER}.")
    _sub(doc, f"Summary of the {w}")
    para(doc, f"The {w} comprises {' and '.join(parts.pieces(iss))}.")
    _sub(doc, f"Objects of the {w}")
    if iss.no_new_shares:
        para(doc, parts.nothing_raised(iss))
    else:
        _uses_table(doc, iss)
    _sub(doc, "Summary of Restated Financial Information")
    _fin_snapshot(doc, iss)
    _sub(doc, "Summary of Outstanding Litigation")
    para(doc, "A summary of outstanding litigation proceedings involving our Company, Promoters, Directors "
              "and Key Managerial Personnel is provided under “Outstanding Litigation and Material "
              "Developments”.")
    _sub(doc, "Related Party Transactions")
    para(doc, "For details of related party transactions, see “Summary of Related Party Transactions”.")


def _uses_table(doc, iss: Issuer):
    """What the money is for, and how much of it. An amount that is still open leaves the total open too."""
    rows = [[f"{i}.", say(ob, "particulars"), fmt_mn(ob.get("amountMn"))] for i, ob in enumerate(iss.uses_of_proceeds() or [{}], 1)]
    rows.append(["", ("Net Proceeds", {"bold": True}), fmt_mn(iss.net_proceeds_mn())])
    table(doc, ["Sr. No.", "Particulars", "Estimated amount (₹ in million)"], rows,
          widths_in=[0.6, CONTENT_W_IN - 2.6, 2.0], size=BODY_PT - 0.5, align_cells=["center", "left", "center"])


def _fin_snapshot(doc, iss: Issuer):
    periods = iss.periods() or [{}]
    rows_spec = [("Revenue from operations", "revenueFromOperationsMn"),
                 ("Profit for the year/ period", "patMn"), ("Net Worth", "netWorthMn"),
                 ("Total Borrowings", "totalBorrowingsMn")]
    headers = ["Particulars (₹ in million)"] + [parts.short(p) for p in periods]
    rows = [[lbl] + [fmt_mn(p.get(k)) for p in periods] for lbl, k in rows_spec]
    n = len(headers)
    table(doc, headers, rows, widths_in=[2.6] + [(CONTENT_W_IN - 2.6) / max(n - 1, 1)] * (n - 1),
          size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * (n - 1))


def _ch_general_information(doc, iss: Issuer):
    _chapter(doc, iss, "General Information")
    idn, w = iss.identity, iss.offer_word
    _sub(doc, "Registered Office of our Company")
    para(doc, parts.address(idn.get("registeredOffice")))
    if idn.get("corporateOffice"):
        _sub(doc, "Corporate Office of our Company")
        para(doc, parts.address(idn["corporateOffice"]))
    para(doc, f"CIN: {say(idn, 'cin')} | Website: {say(idn, 'website')} | Registrar of Companies: {say(idn, 'rocOffice')}")
    _sub(doc, "Board of Directors")
    table(doc, ["S. No.", "Name and Designation", "DIN", "Address"],
          [[f"{i}.", f"{say(d, 'name')}\n{say(d, 'designation')}", say(d, "din"), say(d, "address")]
           for i, d in enumerate(iss.people.get("directors") or [{}], 1)],
          widths_in=[0.5, 2.6, 1.0, 3.3], size=BODY_PT - 0.5, align_cells=["center", "left", "center", "left"])
    officer = iss.officer
    _sub(doc, "Company Secretary and Compliance Officer")
    para(doc, f"{say(officer, 'name')}, {officer.get('designation') or 'Company Secretary and Compliance Officer'}. "
              f"Email: {say(officer, 'email')}; Telephone: {say(officer, 'telephone')}.")
    _sub(doc, iss.lm_title.title())
    _intermediaries_table(doc, iss, iss.intermediaries.get("leadManagers") or [])
    _sub(doc, "Registrar to the " + w)
    _intermediaries_table(doc, iss, [iss.intermediaries.get("registrar") or {}])
    if iss.is_sme:
        _sub(doc, "Market Maker")
        _intermediaries_table(doc, iss, [iss.intermediaries.get("marketMaker") or {}])
    _sub(doc, f"Legal Counsel to the {w}")
    _intermediaries_table(doc, iss, [iss.intermediaries.get("legalCounsel") or {}], show_reg=False)
    if iss.intermediaries.get("bankers"):
        _sub(doc, "Bankers")
        _intermediaries_table(doc, iss, iss.intermediaries["bankers"], show_reg=False)
    _sub(doc, "Statutory Auditor")
    sa = iss.intermediaries.get("statutoryAuditor") or {}
    para(doc, f"{accountants(sa)} (Firm Registration No.: {say(sa, 'frn')}; Peer Review Certificate No.: "
              f"{say(sa, 'peerReviewCertNo')}).")
    _sub(doc, "Monitoring Agency")
    para(doc, parts.monitoring(iss))
    _sub(doc, "Green Shoe Option")
    para(doc, f"No green shoe option is contemplated in this {w}.")
    _sub(doc, "Credit Rating, IPO Grading and Debenture Trustee")
    para(doc, f"As the {w} is of Equity Shares, credit rating, IPO grading and the appointment of "
              f"a debenture trustee are not required.")
    _sub(doc, "Underwriting")
    para(doc, parts.underwriting(iss))


def _ch_capital_structure(doc, iss: Issuer):
    _chapter(doc, iss, "Capital Structure")
    cap, w, face = iss.capital, iss.offer_word, iss.offer.get("faceValue")
    authorised = cap.get("authorizedCapitalMn")
    each = f"Equity Shares of face value of ₹ {iss.face_value} each"

    def row(label: str, shares, mn=None) -> list[str]:
        """A line of the table: the shares, what they are at face value, and what they raise."""
        return [label.format(fmt_shares(shares)), fmt_mn(None if shares is None or not face else shares * face / 1e6), mn or "–"]

    (whole, raised), offer = iss.whole_offer(), parts.offer(iss)
    now, after = cap.get("sharesOutstanding"), iss.shares_after()
    rows = [
        "A) AUTHORISED SHARE CAPITAL",
        [f"{fmt_shares(int(authorised * 1e6 / face) if authorised is not None and face else None)} {each}", fmt_mn(authorised), "–"],
        f"B) ISSUED, SUBSCRIBED AND PAID-UP CAPITAL BEFORE THE {w.upper()}",
        row("{} " + each, now),
        f"C) PRESENT {w.upper()} IN TERMS OF THIS {iss.doc_name.upper()}",
        row(f"{w} of up to {{}} " + each, whole, fmt_mn(raised))]
    for label, part, size in (("Fresh Issue", "fresh", (iss.shares_of(iss.fresh), iss.amount_of(iss.fresh))), ("Offer for Sale", "sale", iss.sold())):
        rows.append([f"of which {label}: Not applicable", "–", "–"] if offer[part] == "Not applicable"
                    else [f"of which {label}: {PLACEHOLDER}", PLACEHOLDER, PLACEHOLDER] if offer[part] == PLACEHOLDER
                    else row(f"of which {label} of up to {{}} Equity Shares", size[0], fmt_mn(size[1])))
    if iss.is_sme:
        kept = (iss.offer.get("reservations") or {}).get("marketMakerPortionShares")
        rows.append(row("of which reserved for the Market Maker: up to {} Equity Shares", kept, fmt_mn(kept * iss.issue_price / 1e6 if kept and iss.issue_price else None)))
    premium = cap.get("securitiesPremiumMn")
    new = iss.shares_of(iss.fresh)
    later = premium + new * (iss.issue_price - face) / 1e6 if None not in (premium, new, face, iss.issue_price) else None
    rows += [f"D) PAID-UP CAPITAL AFTER THE {w.upper()}*", row("{} " + each, after),
             "E) SECURITIES PREMIUM ACCOUNT", [f"Before the {w}", fmt_mn(premium), "–"], [f"After the {w}", fmt_mn(premium if iss.no_new_shares else later), "–"]]
    _sub(doc, "Share Capital")
    t = table(doc, ["Particulars", "Aggregate value at face value (₹ in million)", f"Aggregate value at {w} Price (₹ in million)"], [],
              widths_in=[CONTENT_W_IN - 3.4, 1.7, 1.7], size=BODY_PT - 0.5)
    for r in rows:
        if isinstance(r, str):
            add_group_row(t, r)
            continue
        for j, (cell, v) in enumerate(zip(t.add_row().cells, r)):
            _fill_cell(cell, v, size=BODY_PT - 0.5, align="center" if j else "left")
    footnote(doc, f"* Assuming that the {w} is subscribed in full.", italic=True)
    _capital_facts(doc, iss)

    ca = cap.get("corporateActions") or []
    if ca:
        _sub(doc, "Notes to the Capital Structure – Changes in Capital")
        for c in sorted(ca, key=lambda c: str(c.get("date") or "9")):
            _bullet(doc, f"{fmt_date_long(c.get('date'))}: {c.get('detail') or _CHANGES.get(c.get('kind'), PLACEHOLDER)}")

    _share_capital_history(doc, iss)
    _sub(doc, f"Shareholding Pattern of our Company – Pre-{w} and Post-{w}")
    _shareholding_table(doc, iss)
    _sub(doc, "Cost of Acquisition of our Promoters and the Selling Shareholders")
    parts.paid_for_shares(doc, iss)

    _sub(doc, "Details of Promoters' Contribution and Lock-in")
    for p in parts.lock_in(iss):
        para(doc, p)
    para(doc, f"The specific Equity Shares proposed to be locked in and their exact number will be finalised prior to the filing of the "
              f"{iss.doc_name_final} with the RoC.")

    _pledged_shares(doc, iss)


#: How a change of the capital is called where the company has not described it itself.
_CHANGES = {"bonus": "Bonus issue of Equity Shares", "split": "Change in the face value of the Equity Shares", "rights": "Rights issue of Equity Shares",
            "preferential": "Preferential allotment of Equity Shares", "esop": "Allotment under an employee stock option scheme", "buyback": "Buy-back of Equity Shares",
            "warrant": "Issue of warrants", "debenture": "Issue of debentures", "ncd": "Issue of non-convertible debentures"}


def _capital_facts(doc, iss: Issuer):
    """Three confirmations the law wants on the capital. Each is said only as the company has answered it."""
    cap, w = iss.capital, iss.offer_word

    def sentence(answer, yes: str, no: str, unknown: str) -> str:
        return unknown if answer is None else yes if answer else no
    partly = cap.get("partlyPaidShares")
    _bullet(doc, sentence(None if partly is None else not partly,
                          f"As on the date of the {iss.doc_name}, all Equity Shares of our Company are fully paid-up.",
                          f"As on the date of the {iss.doc_name}, there are partly paid-up Equity Shares of our Company, which have to be fully paid-up or forfeited before the {w}.",
                          f"Whether all Equity Shares of our Company are fully paid-up is {PLACEHOLDER}."))
    _bullet(doc, sentence(cap.get("allConvertiblesConverted"),
                          "There are no outstanding convertible securities or other rights which would entitle any person to receive Equity Shares of our Company, other than "
                          "employee stock options, if any.",
                          f"There are outstanding convertible securities of our Company, which have to be converted before the filing of the {iss.doc_name_final}.",
                          f"Outstanding convertible securities or other rights to receive Equity Shares of our Company: {PLACEHOLDER}."))
    _bullet(doc, sentence(cap.get("requiredHoldingsDematerialised"),
                          "The Equity Shares held by our Promoters, Promoter Group, Selling Shareholders, Directors, Key Managerial Personnel, Senior Management and the other "
                          "holders named in the SEBI ICDR Regulations are in dematerialised form.",
                          f"Some Equity Shares that have to be in dematerialised form are still held in physical form, and have to be dematerialised before the filing of the {iss.doc_name}.",
                          f"Whether all Equity Shares that have to be in dematerialised form are so held is {PLACEHOLDER}."))


def _pledged_shares(doc, iss: Issuer):
    """Encumbrance on Promoter/Promoter Group shareholding. An empty list says that nothing is pledged; without a list
    nobody has answered yet, and CS-12 asks."""
    pledges = iss.capital.get("pledgedShares")
    _sub(doc, "Details of Shares Pledged by our Promoters and Promoter Group")
    if pledges == []:
        para(doc, f"As on the date of the {iss.doc_name}, none of the Equity Shares held by our "
                  "Promoters or Promoter Group are pledged or otherwise encumbered.", align="left")
        return
    if pledges is None:
        para(doc, f"Equity Shares held by our Promoters or Promoter Group which are pledged or otherwise encumbered: {PLACEHOLDER}.", align="left")
        return
    table(doc, ["S. No.", "Name", "Equity Shares pledged", "Pledgee", "Date of pledge", "Status"],
          [[f"{i}.", say(p, "holderName"), fmt_shares(p.get("sharesPledged")), say(p, "pledgee"), fmt_date_long(p.get("dateOfPledge")), say(p, "status").capitalize()]
           for i, p in enumerate(pledges, 1)],
          widths_in=[0.5, 1.7, 1.4, 1.7, 1.2, 0.9], size=BODY_PT - 1, align_cells=["center", "left"] + ["center"] * 4)
    for p in pledges:
        if p.get("purpose"):
            footnote(doc, f"Purpose of the pledge by {say(p, 'holderName')}: {p['purpose']}", italic=True)


def _shareholding_table(doc, iss: Issuer):
    holders, w = iss.capital.get("holders") or [], iss.offer_word
    total = iss.capital.get("sharesOutstanding")
    headers = ["S. No.", "Name of the Shareholder",
               f"Pre-{w}: No. of Equity Shares", f"Pre-{w} (%)",
               f"Post-{w}: No. of Equity Shares*", f"Post-{w} (%)*"]
    widths = [0.5, 2.4, 1.4, 0.9, 1.4, 0.8]
    t = table(doc, headers, [], widths_in=widths, size=BODY_PT - 1,
              align_cells=["center", "left"] + ["center"] * 4)
    for key, label in [("promoter", "Promoters"), ("promoter_group", "Promoter Group"),
                       ("public", "Public (Top 10 Shareholders)")]:
        grp = sorted([h for h in holders if h.get("category") == key], key=lambda h: -(h.get("shares") or 0))
        if key == "public":
            grp = grp[:10]
        if key == "promoter":
            grp = grp or [{}]
        if not grp:
            continue
        add_group_row(t, label)
        for i, h in enumerate(grp, 1):
            sh, (kept, pct) = h.get("shares"), iss.held_after(h)
            vals = [f"{i}.", say(h, "name"), fmt_shares(sh),
                    fmt_pct(sh / total * 100) if (sh is not None and total) else PLACEHOLDER, fmt_shares(kept), fmt_pct(pct)]
            for j, (cell, v) in enumerate(zip(t.add_row().cells, vals)):
                _fill_cell(cell, v, size=BODY_PT - 1, align="left" if j == 1 else "center")
    footnote(doc, f"* {parts.AFTER_THE_ISSUE} To be updated on finalisation of the Basis of Allotment.", italic=True)


# ==================================================================== SECTION IV

def _ch_objects(doc, iss: Issuer):
    _chapter(doc, iss, "Objects of the Offer")
    w = iss.offer_word
    if iss.no_new_shares:
        para(doc, parts.nothing_raised(iss))
        para(doc, f"The objects of the {w} for our Company are to achieve the benefits of listing the Equity Shares on the Stock Exchange.")
        _fees(doc, iss)
        _objects_expenses(doc, iss)
        return
    para(doc, "Our Company proposes to utilise the Net Proceeds of the Fresh Issue towards the objects set out below (collectively, the “Objects”)."
              + (" Our Company will not receive any proceeds from the Offer for Sale." if iss.has_ofs else ""))
    _uses_table(doc, iss)
    _objects_detail(doc, iss)
    _objects_schedule(doc, iss)
    _sub(doc, "Means of Finance")
    para(doc, _means_of_finance(iss))
    items = iss.uses_of_proceeds()
    if not items or any(o.get("kind") in ("general_corporate", "inorganic_growth") for o in items):
        _sub(doc, "General Corporate Purposes and Unidentified Acquisitions")
        for p in parts.general_purposes(iss):
            para(doc, p)
    _fees(doc, iss)
    _objects_standard_disclosures(doc, iss)
    _objects_expenses(doc, iss)
    _sub(doc, "Monitoring of Utilisation of Funds")
    para(doc, "The Audit Committee of our Company will monitor the utilisation of the Net Proceeds and our "
              "Company will disclose the utilisation of the Net Proceeds under a separate head in its balance "
              "sheet until such time as the Net Proceeds have been fully utilised. See also “General Information – Monitoring Agency”.")


def _means_of_finance(iss: Issuer) -> str:
    other, firm = iss.objects.get("otherFinanceMn"), iss.objects.get("firmlyArrangedMn")
    rule, need = "Regulation 230(1)(e)" if iss.is_sme else "Regulation 7(1)(e)", f"{policy.share('firm_finance_share'):.0%}"
    beside = "sources other than the Net Proceeds and identifiable internal accruals"
    if other == 0:
        return (f"The Objects are proposed to be funded entirely from the Net Proceeds and identifiable internal accruals. Accordingly, there is no requirement to make firm "
                f"arrangements of finance through verifiable means under {rule} of the SEBI ICDR Regulations.")
    if other is None:
        return f"The amount that the Objects require from {beside} is ₹ {PLACEHOLDER} million."
    share = f" ({fmt_pct(firm / other * 100)})" if firm is not None else ""
    return (f"The Objects require ₹ {fmt_mn(other)} million from {beside}. Of this amount, ₹ {fmt_mn(firm)} million{share} has been firmly arranged through verifiable means. {rule} of "
            f"the SEBI ICDR Regulations requires firm arrangements for at least {need} of it.")


def _fees(doc, iss: Issuer):
    """What the lead managers are paid, in whatever form: the parts, and their sum where no total is stated."""
    _sub(doc, f"Details of Fees Payable to the {iss.lm_title.title()}")
    fees = iss.objects.get("merchantBankerFees") or {}
    known = [fees.get(k) for k in ("fixedFeeMn", "successFeeMn", "otherFeeMn")]
    total = fees.get("totalFeeMn")
    if total is None and None not in known:
        total = sum(known)
    if total is None and known == [None] * 3:
        para(doc, f"The fees payable to the {iss.lm_title.lower()} in connection with this {iss.offer_word} are ₹ {PLACEHOLDER} million.")
        return
    para(doc, f"The total fees payable to the {iss.lm_title.lower()} in connection with this {iss.offer_word} amount to ₹ {fmt_mn(total)} million, comprising a fixed fee of "
              f"₹ {fmt_mn(known[0])} million, a success fee of ₹ {fmt_mn(known[1])} million and other fees of ₹ {fmt_mn(known[2])} million. {fees.get('feeDescription') or ''}".strip())


def _ch_basis_for_price(doc, iss: Issuer):
    _chapter(doc, iss, "Basis for Offer Price")
    w, price, face, (floor, cap) = iss.offer_word, iss.issue_price, iss.offer.get("faceValue"), iss.price_range()
    para(doc, f"The {w} Price is determined by our Company in consultation with the {iss.lm_abbrev} on the basis of "
              + ("the assessment of market demand for the Equity Shares through the Book Building Process and of " if iss.is_book_built else "")
              + f"the qualitative and quantitative factors described below. The face value of the Equity Shares is ₹ {iss.face_value} each and the {w} Price is "
              f"₹ {fmt_rupees(price)} per Equity Share, being {fmt_num(price / face if price and face else None)} times the face value."
              + (f" The Floor Price is ₹ {fmt_rupees(floor)} and the Cap Price is ₹ {fmt_rupees(cap)} per Equity Share." if iss.is_book_built else ""))
    _sub(doc, "Qualitative Factors")
    for s in iss.business.get("strengths") or [{}]:
        _bullet(doc, say(s, "text"))
    _sub(doc, "Quantitative Factors")
    fisc = iss.fiscals()                      # full years only: a part of a year is not comparable
    year = fisc[0] if fisc else {}
    d0, n = iss.derived(year), len(fisc)

    para(doc, "1. Basic and Diluted Earnings Per Share (“EPS”):", bold=True, align="left", space_before=4)
    basic, diluted, returns = (_weighted_avg(iss, k) for k in ("basicEps", "dilutedEps", "ronwPct"))
    rows = [[parts.short(p), fmt_num(iss.derived(p).get("basicEps")), fmt_num(iss.derived(p).get("dilutedEps")), str(n - i)] for i, p in enumerate(fisc)]
    rows.append([(v, {"bold": True}) for v in ("Weighted Average", fmt_num(basic), fmt_num(diluted), "")])
    table(doc, ["Particulars", "Basic EPS (₹)", "Diluted EPS (₹)", "Weight"], rows, widths_in=[3.2, 1.5, 1.5, 1.2], size=BODY_PT - 0.5,
          align_cells=["left", "center", "center", "center"])

    def multiple(eps) -> str:
        return fmt_num(price / eps if price and eps and eps > 0 else None)
    para(doc, f"2. Price/Earnings (“P/E”) ratio in relation to the {w} Price of ₹ {fmt_rupees(price)} per Equity Share:", bold=True,
         align="left", space_before=4)
    table(doc, ["Particulars", "P/E ratio (number of times)"],
          [[f"Based on Basic EPS for {parts.short(year)}", multiple(d0.get("basicEps"))], [f"Based on Diluted EPS for {parts.short(year)}", multiple(d0.get("dilutedEps"))],
           ["Based on the weighted average Basic EPS", multiple(basic)]], widths_in=[4.6, 2.8], size=BODY_PT - 0.5, align_cells=["left", "center"])
    peers = iss.industry.get("peerCompanies")
    ratios = [p.get("peRatio") for p in peers or []]
    if peers != []:
        known = [r for r in ratios if isinstance(r, (int, float))] if ratios and None not in ratios else []
        para(doc, "Industry P/E ratio (of the listed peers named below):", bold=True, align="left", space_before=4)
        table(doc, ["Highest", "Lowest", "Average"], [[fmt_num(f(known) if known else None) for f in (max, min, lambda r: sum(r) / len(r))]],
              size=BODY_PT - 0.5, align_cells=["center"] * 3)

    para(doc, "3. Return on Net Worth (“RoNW”):", bold=True, align="left", space_before=4)
    rows = [[parts.short(p), fmt_pct(iss.derived(p).get("ronwPct")), str(n - i)] for i, p in enumerate(fisc)]
    rows.append([(v, {"bold": True}) for v in ("Weighted Average", fmt_pct(returns), "")])
    table(doc, ["Particulars", "RoNW (%)", "Weight"], rows, widths_in=[3.6, 2.0, 1.2],
          size=BODY_PT - 0.5, align_cells=["left", "center", "center"])

    para(doc, "4. Net Asset Value (“NAV”) per Equity Share:", bold=True, align="left", space_before=4)
    latest = iss.latest_period()              # what a share is worth on a day, so the last balance sheet counts
    para(doc, f"NAV per Equity Share as at {fmt_date_long(latest.get('endDate'))}: ₹ {fmt_num(iss.derived(latest).get('navPerShare'))}. "
              f"NAV per Equity Share after the {w}: ₹ {PLACEHOLDER}. {w} Price: ₹ {fmt_rupees(price)}.")

    _sub(doc, "5. Comparison with Listed Industry Peers")
    if peers == []:
        para(doc, "There are no listed companies in India whose business is comparable to that of our Company.")
    else:
        def line(name, who: dict, face, pe) -> list:
            return [name, face, pe, *(fmt_num(who.get(k)) for k in ("basicEps", "dilutedEps")), fmt_pct(who.get("ronwPct")), fmt_num(who.get("navPerShare")), fmt_mn(who.get("revenue"))]
        rows = [line((f"{iss.legal_name} (our Company)", {"bold": True}), d0 | {"revenue": year.get("revenueFromOperationsMn")}, iss.face_value, multiple(d0.get("basicEps")))]
        rows += [line(say(p, "name"), p | {"revenue": p.get("revenueMn")}, fmt_rupees(p.get("faceValue")), fmt_num(p.get("peRatio"))) for p in peers or [{}]]
        table(doc, ["Name of the Company", "Face Value (₹)", "P/E", "Basic EPS (₹)", "Diluted EPS (₹)", "RoNW (%)", "NAV (₹)", "Revenue (₹ mn)"], rows,
              widths_in=[1.9, 0.7, 0.7, 0.8, 0.8, 0.8, 0.7, 1.0], size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * 7)
        footnote(doc, f"The figures of our Company are those for {parts.short(year)}." + ("" if price else f" Its P/E ratio follows from the {w} Price."), italic=True)
    _sub(doc, "6. Weighted Average Cost of Acquisition")
    parts.paid_for_shares(doc, iss)
    _sub(doc, f"7. The {w} Price")
    if iss.is_book_built:
        para(doc, f"The Price Band, the Floor Price and the {w} Price {'have been' if price else 'will be'} determined by our Company in consultation with the {iss.lm_abbrev}, "
                  "on the basis of book-building.")
    else:
        para(doc, f"The {w} Price {'has been' if price else 'will be'} determined by our Company in consultation with the {iss.lm_abbrev} and justified by our Company in consultation "
                  f"with the {iss.lm_abbrev} on the basis of the above information.")
    para(doc, f"For the key performance indicators considered in determining the {w} Price, see “Other Financial Information – Key Performance Indicators”.")


def _weighted_avg(iss: Issuer, metric: str) -> float | None:
    """Of the last three years, the latest counting most. Open as long as one of them is."""
    values = [iss.derived(p).get(metric) for p in iss.fiscals()]
    n = len(values)
    if not values or None in values:
        return None
    return round(sum(v * (n - i) for i, v in enumerate(values)) / (n * (n + 1) / 2), 2)


def _ch_tax_benefits(doc, iss: Issuer):
    _chapter(doc, iss, "Statement of Special Tax Benefits")
    for p in pbp.special_tax_benefits(iss):
        para(doc, p)


# ==================================================================== SECTION V

def _ch_industry(doc, iss: Issuer, narr: dict):
    _chapter(doc, iss, "Industry Overview")
    ind = iss.industry
    report, by = say(ind, "reportSource"), say(ind, "reportProvider")
    para(doc, f"(Source: {report} prepared by {by})", italic=True, size=BODY_PT - 0.5)
    para(doc, f"The information in this section is derived from {report}, {parts.report_paid_for(iss)}. Neither our Company nor the "
              f"{iss.lm_title.title()} has independently verified that information, and it should not be "
              f"relied upon as independent advice. See “Risk Factors”.")
    # The commissioned report's own text is quoted source material and always renders verbatim —
    # it is deliberately kept outside the AI numeric audit, whose job is to police figures the
    # drafter produced, not figures the report supplied.
    for p in ind.get("summaryParagraphs") or [PLACEHOLDER]:
        para(doc, p)
    # 26-66 exhibits in the reference filings. They arrive with the commissioned
    # report, so the frame names the research agency rather than the Company.
    _asset_block(doc, iss, "chart.industry", width_in=4.6)
    if text := narr.get("industry-overview"):
        _sub(doc, "Our Position within the Industry")
        for p in text["paragraphs"]:
            para(doc, p["text"])
        draft_note(doc, text)


def _ch_business(doc, iss: Issuer, narr: dict):
    _chapter(doc, iss, "Our Business")
    b = iss.business
    _sub(doc, "Overview")
    if text := narr.get("business-overview"):
        for p in text["paragraphs"]:
            para(doc, p["text"])
        draft_note(doc, text)
    else:
        para(doc, say(b, "overview"))
    _asset_block(doc, iss, "photo.product", width_in=4.2)
    _sub(doc, "Our Competitive Strengths")
    for s in b.get("strengths") or [{}]:
        _bullet(doc, say(s, "text") + (f" (Source: {say(iss.industry, 'reportSource')})" if s.get("sourcedClaim") else ""))
    _sub(doc, "Our Strategies")
    for s in b.get("strategies") or [PLACEHOLDER]:
        _bullet(doc, s or PLACEHOLDER)
    _sub(doc, "Our Products and Verticals")
    for v in b.get("verticals") or [{}]:
        para(doc, f"{say(v, 'name')}: {say(v, 'description')}" if v else PLACEHOLDER)
    parts.segments(doc, iss)
    _sub(doc, "Our Facilities")
    for line in parts.facilities(iss):
        _bullet(doc, line)
    _asset_block(doc, iss, "photo.facility", width_in=4.2)
    _asset_block(doc, iss, "map.facilities", width_in=4.2)
    if any(f.get("kind") == "manufacturing" for f in b.get("facilities") or []):
        _sub(doc, "Our Manufacturing Process")
        _asset_block(doc, iss, "diagram.process", width_in=4.6)
    _sub(doc, "Our Customers and Markets")
    para(doc, parts.customers(iss))
    para(doc, parts.geography(iss))
    parts.concentration(doc, iss)
    _markets_and_orders(doc, iss)
    _sub(doc, "Human Resources")
    latest = iss.latest_period()
    para(doc, f"As on {fmt_date_long(latest.get('endDate'))}, we had {fmt_shares((b.get('employees') or {}).get(latest.get('periodId')))} employees.")
    if iss.is_sme:
        _provident_fund(doc, iss)


def _markets_and_orders(doc, iss: Issuer):
    """Sales abroad, dependence on suppliers and the order book, for a company that has recorded them."""
    b, periods = iss.business, iss.periods()
    abroad = (b.get("exports") or {}).get("byPeriod") or {}
    lines = [("Domestic sales (₹ in million)", {k: (v or {}).get("domesticMn") for k, v in abroad.items()}, fmt_mn),
             ("Export sales (₹ in million)", {k: (v or {}).get("exportMn") for k, v in abroad.items()}, fmt_mn),
             ("Purchases from our ten largest suppliers (% of purchases)", (b.get("supplierConcentration") or {}).get("top10PctByPeriod") or {}, fmt_pct),
             ("Order book (₹ in million)", b.get("orderBook") or {}, fmt_mn)]
    rows = [[label] + [show(values.get(p.get("periodId"))) for p in periods] for label, values, show in lines if any(v is not None for v in values.values())]
    if rows:
        _by_period(doc, "Particulars", periods, rows)
    if (b.get("exports") or {}).get("markets"):
        para(doc, f"Our export markets are {b['exports']['markets'].rstrip('.')}.")


def _by_period(doc, first: str, periods: list[dict], rows: list, width: float = 2.8):
    """A table with one column for every period."""
    n = len(periods)
    table(doc, [first] + [parts.short(p) for p in periods], rows, widths_in=[width] + [(CONTENT_W_IN - width) / max(n, 1)] * n,
          size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * n)


def _provident_fund(doc, iss: Issuer):
    """What was paid to the provident fund and the state insurance, month by month. Regulation 245(2) wants it from an SME."""
    dues = iss.business.get("epfEsicDetails") or {}
    _sub(doc, "Details of Contributions to the Employees' Provident Fund (EPF) and the Employees' State "
              "Insurance Corporation (ESIC)")
    for name, registered, months in (("EPF", dues.get("epfRegistered"), dues.get("epfMonthlyData")), ("ESIC", dues.get("esicRegistered"), dues.get("esicMonthlyData"))):
        if months:
            para(doc, f"{name} Details", bold=True, align="left", space_before=4, space_after=1)
            table(doc, ["Month", "No. of Employees Registered", "Total Amount Deposited (₹)", "Delay (days)"],
                  [[say(r, "month"), fmt_shares(r.get("employeesRegistered")), fmt_num(r.get("amountDepositedRs")),
                    PLACEHOLDER if r.get("delayInDays") is None else str(r["delayInDays"])] for r in months],
                  widths_in=[1.8, 1.8, 1.8, CONTENT_W_IN - 5.4], size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * 3)
        elif registered is False:
            para(doc, f"As on the date of the {iss.doc_name}, our Company is not registered under the law governing {name} contributions.")
        else:
            para(doc, f"{name} contributions deposited by our Company: {PLACEHOLDER}.")


def _ch_key_regulations(doc, iss: Issuer):
    _chapter(doc, iss, "Key Regulations and Policies")
    supplied = iss.legal.get("keyRegulations") or []
    if supplied:
        para(doc, f"The following is an overview of the material laws, regulations and policies "
                  f"applicable to our business. The description is indicative and is not exhaustive, "
                  f"and is based on the law in force as at the date of the {iss.doc_name}.")
        for r in supplied:
            _sub(doc, say(r, "name"))
            if r.get("description"):
                para(doc, r["description"], space_after=1)
            if r.get("applicability"):
                para(doc, f"Applicability to our Company: {r['applicability']}", space_after=2)
        return
    intro, regs = pbp.key_regulations(iss)
    para(doc, intro)
    for name, desc in regs:
        para(doc, f"{name}: {desc}", space_after=2)


def _ch_history(doc, iss: Issuer):
    _chapter(doc, iss, "History and Certain Corporate Matters")
    idn = iss.identity
    _sub(doc, "Brief History of our Company")
    para(doc, f"Our Company was incorporated as {iss.first_name} on {fmt_date_long(idn.get('incorporationDate'))}, under the {parts.companies_act(iss)}, and is "
              f"registered with the {say(idn, 'rocOffice')}. The Corporate Identity Number of our Company is {say(idn, 'cin')}.")
    former, public = idn.get("formerNames"), idn.get("conversionToPublicDate")
    _sub(doc, "Changes in the Name of our Company")
    if former is None and not public:
        para(doc, f"The changes in the name of our Company since its incorporation are {PLACEHOLDER}.")
    elif not former and not public:
        para(doc, "The name of our Company has not changed since its incorporation.")
    former = sorted(former or [], key=lambda f: str(f.get("changedOn") or "9"))
    names = [say(f, "name") for f in former] + [iss.legal_name]
    for f, old, new in zip(former, names, names[1:]):
        _bullet(doc, f"{fmt_date_long(f.get('changedOn'))}: from “{old}” to “{new}”" + (f" ({f['reason']})." if f.get("reason") else "."))
    if public and not any(f.get("changedOn") == public and "public" in str(f.get("reason") or "").lower() for f in former):
        _bullet(doc, f"{fmt_date_long(public)}: conversion of our Company into a public limited company.")
    _sub(doc, "Main Objects")
    para(doc, "The main objects of our Company are set out in our Memorandum of Association, which is available for inspection. See “Material Contracts and Documents "
              "for Inspection”.")
    before = {"proprietorship": "sole proprietorship", "partnership": "partnership firm", "llp": "limited liability partnership"}.get(idn.get("priorEntityType"))
    if before:
        _sub(doc, "Conversion from a Prior Entity")
        # State the facts and the applicable test; whether the test is met is a finding of the diligence
        # report (EL-10), not something this document may assert on the issuer's behalf.
        text = f"The business of our Company was originally carried on by a {before}, which was converted into a company on {fmt_date_long(idn.get('conversionFromPriorEntityDate'))}."
        if iss.is_sme:
            years = policy.value("conversion_years")
            text += (f" Under Regulation 229(4) of the SEBI ICDR Regulations, an issuer converted from a proprietorship, partnership or limited liability partnership must have "
                     f"completed at least {'one full financial year' if years == 1 else f'{years:g} full financial years'} as a company before filing the draft offer document, and "
                     "the operational track record of the prior entity may be taken into account for the purposes of the track-record requirement.")
        para(doc, text)
    _sub(doc, "Subsidiaries")
    subs = iss.people.get("subsidiaries")
    start = f"As on the date of this {iss.doc_name}, our Company"
    if subs:
        para(doc, f"{start} has the following {'subsidiary' if len(subs) == 1 else 'subsidiaries'}:")
        for s in subs:
            _bullet(doc, f"{say(s, 'name')} ({fmt_pct(s.get('holdingPct'))} held by our Company)")
    else:
        para(doc, f"{start} does not have any subsidiaries." if subs == [] else f"The subsidiaries of our Company as on the date of this {iss.doc_name} are {PLACEHOLDER}.")


def _ch_management(doc, iss: Issuer):
    _chapter(doc, iss, "Our Management")
    _sub(doc, "Board of Directors")
    rows = []
    for i, d in enumerate(iss.people.get("directors") or [{}], 1):
        term = (f"until {fmt_date_long(d['termExpiry'])}" if d.get("termExpiry") else "liable to retire by rotation" if d.get("retiresByRotation") else PLACEHOLDER)
        info = [say(d, "name"), say(d, "designation") + (f" (nominee of {d['nomineeOf']})" if d.get("nomineeOf") else ""), f"DIN: {say(d, 'din')}",
                f"Date of birth: {fmt_date_long(d.get('dateOfBirth'))}", f"Address: {say(d, 'address')}", f"Occupation: {say(d, 'occupation')}",
                f"Nationality: {say(d, 'nationality')}", f"Director since: {fmt_date_long(d.get('dateOfAppointment'))}", f"Term: {term}"]
        others, age = d.get("otherDirectorships"), iss.age_of(d)
        rows.append([f"{i}.", "\n".join(info), PLACEHOLDER if age is None else str(age),
                     "\n".join(o for o in others if o) or PLACEHOLDER if others else "Nil" if others == [] else PLACEHOLDER])
    table(doc, ["S. No.", "Name, designation, DIN, date of birth, address, occupation, nationality and term", "Age (years)", "Other directorships"], rows,
          widths_in=[0.5, 4.0, 0.7, 2.2], size=BODY_PT - 0.5, align_cells=["center", "left", "center", "left"])
    _asset_block(doc, iss, "photo.directors", width_in=1.3)
    _director_bios(doc, iss)
    _director_remuneration(doc, iss)
    _sub(doc, "Organisation Structure")
    _asset_block(doc, iss, "diagram.orgchart", width_in=4.6)
    _sub(doc, "Corporate Governance")
    rules = "the Companies Act, 2013 and, to the extent applicable, the SEBI Listing Regulations"
    if parts.received(iss, "cert.corporate-governance"):
        para(doc, "Our Company is in compliance with the corporate governance requirements, including with "
                  "respect to the composition of the Board of Directors and the constitution of its committees, "
                  f"under {rules}.")
    else:
        para(doc, f"Compliance of our Company with the requirements on the composition of the Board of Directors and the constitution of its committees under {rules}: {PLACEHOLDER}.")
    _board_committees(doc, iss)
    _sub(doc, "Key Managerial Personnel and Senior Management")
    for line in dict.fromkeys(f"{say(k, 'name')}, {say(k, 'designation')}." for k in (iss.people.get("kmp") or [{}]) + (iss.people.get("seniorManagement") or [])):
        _bullet(doc, line)


def _ch_promoters(doc, iss: Issuer):
    _chapter(doc, iss, "Our Promoters and Promoter Group")
    many = len(iss.promoter_names) > 1
    para(doc, f"The Promoter{'s' if many else ''} of our Company {'are' if many else 'is'} {listed(iss.promoter_names) if iss.promoter_names else PLACEHOLDER}.")
    _asset_block(doc, iss, "photo.promoters", width_in=1.3)
    for p in iss.people.get("promoters") or [{}]:
        _sub(doc, say(p, "name"))
        para(doc, parts.promoter_bio(p))
    group = [g for g in iss.people.get("promoterGroup") or [] if g.get("name")]
    if group:
        _sub(doc, "Promoter Group")
        for g in group:
            _bullet(doc, g["name"] + (f" ({g['relationship']})" if g.get("relationship") else ""))
    _sub(doc, "Interests of Promoters")
    para(doc, "Our Promoters are interested in our Company to the extent of their shareholding and any "
              "dividends, distributions or other benefits in respect thereof, and to the extent of their "
              "role in the promotion of our Company. For details, see “Capital Structure”.")


def _ch_group_companies(doc, iss: Issuer):
    _chapter(doc, iss, "Our Group Companies")
    companies = iss.people.get("groupCompanies")
    if companies:
        para(doc, "The following are our Group Companies, identified in accordance with the applicable accounting standards and our Materiality Policy:")
        for g in companies:
            _bullet(doc, f"{say(g, 'name')}" + (f" ({g['relationship']})" if g.get("relationship") else ""))
    elif companies is None:
        para(doc, f"Our Group Companies, identified in accordance with the applicable accounting standards and our Materiality Policy, are {PLACEHOLDER}.")
        return
    para(doc, parts.group_company_cases(iss))
    if companies:
        para(doc, "For the transactions of our Company with its Group Companies, see “Summary of Related Party Transactions”.")


def _ch_dividend(doc, iss: Issuer):
    _chapter(doc, iss, "Dividend Policy")
    para(doc, "The declaration and payment of dividends, if any, will be recommended by our Board of "
              "Directors and approved by our shareholders, at their discretion, subject to the provisions of "
              "the Articles of Association and applicable law, including the Companies Act, 2013. "
              "The amount of future dividend payments, if any, will depend on our profits, "
              "capital requirements, contractual obligations and overall financial condition.")


# ==================================================================== SECTION VI

def _fin_summary_table(doc, iss: Issuer):
    periods = iss.periods()
    rows_spec = [
        ("Equity Share capital", lambda p, d: fmt_mn(p.get("equityShareCapitalMn"))),
        ("Net Worth", lambda p, d: fmt_mn(p.get("netWorthMn"))),
        ("Revenue from operations", lambda p, d: fmt_mn(p.get("revenueFromOperationsMn"))),
        ("EBITDA", lambda p, d: fmt_mn(d.get("ebitdaMn"))),
        ("Profit for the year/ period", lambda p, d: fmt_mn(p.get("patMn"))),
        ("Basic EPS (₹)", lambda p, d: fmt_num(d.get("basicEps"))),
        ("Diluted EPS (₹)", lambda p, d: fmt_num(d.get("dilutedEps"))),
        ("Net Asset Value per Equity Share (₹)", lambda p, d: fmt_num(d.get("navPerShare"))),
        ("Total Borrowings", lambda p, d: fmt_mn(p.get("totalBorrowingsMn"))),
        ("Return on Net Worth (%)", lambda p, d: fmt_num(d.get("ronwPct"))),
    ]
    headers = ["Particulars (₹ in million, unless stated)"] + [parts.short(p) for p in periods]
    rows = [[lbl] + [fn(p, iss.derived(p)) for p in periods] for lbl, fn in rows_spec]
    n = len(headers)
    table(doc, headers, rows, widths_in=[2.8] + [(CONTENT_W_IN - 2.8) / max(n - 1, 1)] * (n - 1),
          size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * (n - 1))


INDENT_PREFIX = ("", "    ", "        ")


def _schedule(doc, sched: dict, iss: Issuer):
    """Render one restated statement or note: particulars × period columns.

    Values are looked up by periodId, so a schedule need not carry every period — a missing
    cell renders ``[●]`` exactly as a price-dependent value does, never as a zero. A line
    without any value is a heading and gets no cells at all.
    """
    periods = iss.periods()
    note = sched.get("note")
    _sub(doc, f"Annexure {note} — {sched['title']}" if note else sched["title"])
    para(doc, f"({sched.get('unit') or '₹ in million'}, unless otherwise stated)", italic=True, align="right", size=SMALL_PT + 0.5,
         space_after=1)
    rows = []
    for r in sched.get("rows") or []:
        vals = {k: v for k, v in (r.get("values") or {}).items() if v not in (None, "")}
        cells = [INDENT_PREFIX[max(0, min(2, int(r.get("indent") or 0)))] + str(r.get("particulars") or PLACEHOLDER)]
        for p in periods:
            v = vals.get(p.get("periodId"))
            cells.append("" if not vals else PLACEHOLDER if v is None else fmt_mn(v) if isinstance(v, (int, float)) else str(v))
        rows.append([(c, {"bold": True}) for c in cells] if r.get("emphasis") or not vals else cells)
    _by_period(doc, "Particulars", periods, rows, width=2.9)
    for fn in sched.get("footnotes") or []:
        footnote(doc, fn)


def _ch_restated_financials(doc, iss: Issuer):
    _chapter(doc, iss, "Restated Financial Information")
    what = f"Restated {parts.basis(iss)}Financial Information"
    statements = iss.financials.get("statements") or {}
    # The restated primary statements and their notes, where supplied. These are the bulk of a real
    # offer document; each renders from data, so nothing here is drafted or inferred.
    full = [{**statements[k], "title": statements[k].get("title") or label}
            for k, label in (("balanceSheet", "Restated Statement of Assets and Liabilities"),
                             ("profitAndLoss", "Restated Statement of Profit and Loss"),
                             ("cashFlow", "Restated Statement of Cash Flows")) if (statements.get(k) or {}).get("rows")]
    notes = iss.financials.get("annexures") or []
    para(doc, f"The {what} of our Company as at and for {_periods_phrase(iss.periods())} is presented in this section, beginning with a summary."
              + ("" if full else f" The statement of assets and liabilities, the statement of profit and loss, the statement of cash flows and the accompanying notes are {PLACEHOLDER}."))
    para(doc, f"The examination report of the Statutory Auditor on the {what} is annexed to this {iss.doc_name}." if parts.received(iss, "cert.restated-examination")
         else f"The examination report of the Statutory Auditor on the {what} is {PLACEHOLDER}.")
    para(doc, "(₹ in million, unless otherwise stated)", italic=True, align="right", size=SMALL_PT + 0.5)
    _fin_summary_table(doc, iss)
    para(doc, parts.auditor(iss), space_before=3)
    for sched in full:
        page_break(doc)
        _schedule(doc, sched, iss)
    if notes:
        page_break(doc)
        _sub(doc, f"Notes to the {what}")
        para(doc, f"The notes below form an integral part of the {what}. A figure that is still open is shown as {PLACEHOLDER}.")
        for i, sched in enumerate(notes):
            if i:
                para(doc, "", space_after=2)
            _schedule(doc, sched, iss)


def _ch_other_financial(doc, iss: Issuer):
    _chapter(doc, iss, "Other Financial Information")
    _sub(doc, "Accounting Ratios")
    periods = iss.periods()
    d = [iss.derived(p) for p in periods]
    _by_period(doc, "Particulars", periods, [[label] + [show(x.get(key)) for x in d] for label, key, show in (
        ("Basic EPS (₹)", "basicEps", fmt_num), ("Diluted EPS (₹)", "dilutedEps", fmt_num), ("Return on Net Worth (%)", "ronwPct", fmt_num),
        ("Net Asset Value per Equity Share (₹)", "navPerShare", fmt_num), ("EBITDA (₹ in million)", "ebitdaMn", fmt_mn), ("EBITDA Margin (%)", "ebitdaMarginPct", fmt_num))])
    _sub(doc, "Key Performance Indicators")
    n = len(periods)
    table(doc, ["KPI", "Unit"] + [parts.short(p) for p in periods],
          [[say(k, "name"), say(k, "unit")] + [_kpi((k.get("byPeriod") or {}).get(p.get("periodId"))) for p in periods] for k in iss.financials.get("kpis") or [{}]],
          widths_in=[2.6, 0.9] + [(CONTENT_W_IN - 3.5) / max(n, 1)] * n, size=BODY_PT - 0.5, align_cells=["left", "center"] + ["center"] * n)
    _sub(doc, "Related Party Transactions and Contingent Liabilities")
    para(doc, "See “Summary of Related Party Transactions” and “Summary of Contingent Liabilities”.")


def _kpi(v) -> str:
    return fmt_num(v) if v is None or isinstance(v, (int, float)) else str(v)


def _ch_mdna(doc, iss: Issuer):
    _chapter(doc, iss, "Management's Discussion and Analysis of Financial Position and Results of Operations")
    para(doc, "The following discussion of our financial position and results of operations should be read "
              "together with the Restated Financial Information. This discussion contains forward-looking "
              "statements that involve risks and uncertainties, and reflects our current view with respect to "
              "future events and financial performance.")
    _sub(doc, "Significant Factors Affecting our Results of Operations")
    makes = any(f.get("kind") == "manufacturing" for f in iss.business.get("facilities") or [])
    for f in (iss.financials.get("mdnaFactors") or
              ["general economic conditions in India and the sectors we serve"]
              + (["the prices of our principal raw materials and our ability to pass on price increases"] if makes else [])
              + ["our ability to retain existing customers and add new customers"]
              + (["capacity utilisation and operating efficiencies at our facilities"] if makes else [])
              + ["changes in the regulatory and taxation regime applicable to us"]):
        _bullet(doc, f or PLACEHOLDER)
    _sub(doc, "Results of Operations")
    fisc = iss.fiscals()
    for cur, prev in zip(fisc, fisc[1:]):
        para(doc, _mdna_compare(iss, cur, prev), space_after=3)
    _mdna_discussion(doc, iss)
    _sub(doc, "Summary Comparison")
    _by_period(doc, "Particulars (₹ in million)", fisc or [{}], [[label] + [fmt_mn(get(p)) for p in fisc or [{}]] for label, get in (
        ("Revenue from operations", lambda p: p.get("revenueFromOperationsMn")), ("EBITDA", lambda p: iss.derived(p).get("ebitdaMn")),
        ("Profit for the year", lambda p: p.get("patMn")))], width=3.0)
    _sub(doc, "Liquidity and Capital Resources")
    latest = fisc[0] if fisc else {}

    def flow(key: str, what: str) -> str:
        mn = latest.get(key)
        return f"net cash {'generated from' if mn is None or mn >= 0 else 'used in'} {what} activities was ₹ {fmt_mn(None if mn is None else abs(mn))} million"
    para(doc, f"For {parts.short(latest)}, our {flow('cashFlowOperatingMn', 'operating')}, {flow('cashFlowInvestingMn', 'investing')} and {flow('cashFlowFinancingMn', 'financing')}.")
    if any(o.get("kind") == "capex" for o in iss.uses_of_proceeds()):
        _sub(doc, "Capital Expenditure")
        para(doc, f"For the capital expenditure proposed to be funded from the Net Proceeds, see “Objects of the {iss.offer_word}”.")


def _mdna_compare(iss: Issuer, cur: dict, prev: dict) -> str:
    """How a year differs from the one before. The movement is arithmetic; the reason is the company's to give."""
    now, then = parts.short(cur), parts.short(prev)
    said = [f"{now} compared to {then}:"]

    def move(what: str, a, b) -> str | None:
        if a is None or b is None:
            return None
        change = "remained unchanged at" if a == b else ("increased" if a > b else "decreased") + (f" by {fmt_pct(abs(a - b) / abs(b) * 100)}" if b else "") + " to"
        return f"{what} {change} ₹ {fmt_mn(a)} million in {now} from ₹ {fmt_mn(b)} million in {then}" if a != b else f"{what} {change} ₹ {fmt_mn(a)} million"
    if revenue := move("Revenue from operations", cur.get("revenueFromOperationsMn"), prev.get("revenueFromOperationsMn")):
        said.append(revenue + ".")
        if not _mdna_line_items(iss):                    # else the reason stands with the line itself, below
            said.append((iss.financials.get("mdnaNotes") or {}).get("Revenue from operations") or f"The reason for this movement is {PLACEHOLDER}.")
    if profit := move("Profit for the year", cur.get("patMn"), prev.get("patMn")):
        said.append(profit + ".")
    a, b = iss.derived(cur), iss.derived(prev)
    if a.get("ebitdaMn") is not None and b.get("ebitdaMn") is not None:
        said.append(f"EBITDA was ₹ {fmt_mn(a['ebitdaMn'])} million (EBITDA margin of {fmt_pct(a.get('ebitdaMarginPct'))}), compared to "
                    f"₹ {fmt_mn(b['ebitdaMn'])} million (margin of {fmt_pct(b.get('ebitdaMarginPct'))}) in the previous Fiscal.")
    return " ".join(said) if len(said) > 1 else f"{said[0]} {PLACEHOLDER}"


def _ch_capitalisation(doc, iss: Issuer):
    _chapter(doc, iss, "Capitalisation Statement")
    latest = iss.latest_period()
    d = iss.derived(latest)
    para(doc, f"The following table sets forth our capitalisation as at {fmt_date_long(latest.get('endDate'))}, "
              f"derived from the Restated Financial Information, and as adjusted to give effect to the "
              f"{iss.offer_word}. This table should be read together with “Financial Indebtedness”, "
              f"“Management's Discussion and Analysis…” and the Restated Financial Information.")
    borrow = latest.get("totalBorrowingsMn")
    nw = latest.get("netWorthMn")
    esc = latest.get("equityShareCapitalMn")
    de = d.get("debtEquity")
    other = (nw - esc) if (nw is not None and esc is not None) else None
    rows = [
        ["Total Borrowings (A)", fmt_mn(borrow), PLACEHOLDER],
        ["Total Equity:", "", ""],
        ["  Equity Share capital", fmt_mn(esc), PLACEHOLDER],
        ["  Other equity", fmt_mn(other), PLACEHOLDER],
        ["Total Equity (B)", fmt_mn(nw), PLACEHOLDER],
        ["Total Borrowings / Total Equity (A/B)", (fmt_num(de) + " times") if de is not None else PLACEHOLDER, PLACEHOLDER],
    ]
    from .docx_helpers import _fill_cell
    t = table(doc, ["Particulars (₹ in million)", f"Pre-{iss.offer_word} (as at {parts.short(latest)})",
                    f"As adjusted for the {iss.offer_word}*"], [],
              widths_in=[3.4, 2.0, 2.0], size=BODY_PT - 0.5)
    for a, b, c in rows:
        cells = t.add_row().cells
        _fill_cell(cells[0], a, bold=a.startswith("Total") or a.endswith(":"), size=BODY_PT - 0.5, align="left")
        _fill_cell(cells[1], b, size=BODY_PT - 0.5, align="center")
        _fill_cell(cells[2], c, size=BODY_PT - 0.5, align="center")
    footnote(doc, f"* The as-adjusted column will be updated on determination of the {iss.offer_word} Price and "
                  f"the finalisation of the Basis of Allotment.", italic=True)


def _ch_indebtedness(doc, iss: Issuer):
    _chapter(doc, iss, "Financial Indebtedness")
    latest = iss.latest_period()
    on, owed = fmt_date_long(latest.get("endDate")), latest.get("totalBorrowingsMn")
    if owed == 0:
        para(doc, f"As at {on}, our Company did not have any borrowings, as per the Restated Financial Information.")
        return
    para(doc, f"As at {on}, our total borrowings (comprising non-current and current borrowings) were ₹ {fmt_mn(owed)} million, as per the "
              "Restated Financial Information." + (" For the terms of our borrowings, see the notes to the Restated Financial Information." if _find_annexure(iss, "borrowing") else ""))


# ==================================================================== SECTION VII

def _ch_litigation(doc, iss: Issuer):
    _chapter(doc, iss, "Outstanding Litigation and Material Developments")
    w = iss.legal.get("materialityPolicy") or {}
    para(doc, f"This section sets out the outstanding proceedings involving our Company, {'our Subsidiaries, ' if iss.people.get('subsidiaries') else ''}our Directors, our Promoters, "
              f"our Key Managerial Personnel and our Senior Management as on the date of the {iss.doc_name}, determined in accordance with the SEBI ICDR Regulations and the policy "
              "of our Board on the materiality of civil proceedings (the “Materiality Policy”).")
    para(doc, f"Materiality Policy, adopted by our Board on {fmt_date_long(w.get('boardResolutionDate'))}: {say(w, 'civilThresholdDescription')}")
    _sub(doc, "Summary of Outstanding Litigation")
    parts.litigation(doc, iss)
    para(doc, parts.group_company_cases(iss), space_before=3)
    _litigation_detail(doc, iss)
    _sub(doc, "Material Developments since the Date of the Last Balance Sheet")
    since = "since the date of the last balance sheet included in the Restated Financial Information which"
    effect = "materially and adversely affect the trading or profitability of our Company, the value of our assets or our ability to pay our liabilities"
    if "materialDevelopments" not in iss.legal:
        para(doc, f"The developments {since} may {effect} are {PLACEHOLDER}.")
    else:
        para(doc, iss.legal["materialDevelopments"] or f"There have been no developments {since} are likely to {effect}.")


def _ch_approvals(doc, iss: Issuer):
    _chapter(doc, iss, "Government and Other Approvals")
    para(doc, "The consents, licences, permissions, registrations and approvals from governmental and statutory authorities that are material for carrying on our business are "
              "set out below.")
    _approvals_tables(doc, iss)


def _ch_regulatory_disclosures(doc, iss: Issuer):
    _chapter(doc, iss, "Other Regulatory and Statutory Disclosures")
    for sub, paras in pbp.other_regulatory_disclosures(iss):
        _sub(doc, sub)
        for p in paras:
            para(doc, p)
            
    _sub(doc, "Wilful Defaulters, Fraudulent Borrowers and Fugitive Economic Offenders")
    _regulatory_negative_declarations(doc, iss)


# Each statement below is a representation the issuer makes to the exchange and to investors, so it is
# rendered only where the corresponding declaration is affirmatively on record. Where a declaration has
# not been given, the sentence renders as [●] rather than asserting a clean record by default.
_NEGATIVE_DECLARATIONS = (
    (("wilfulDefaulter", "promoterGroupWilfulDefaulter"),
     "has been declared a ‘wilful defaulter’ or a ‘fraudulent borrower’ by any bank or financial institution "
     "or consortium thereof, in accordance with the guidelines issued by the Reserve Bank of India"),
    (("fugitiveEconomicOffender", "promoterGroupFugitiveEO"),
     "has been declared a ‘fugitive economic offender’ under Section 12 of the Fugitive Economic Offenders "
     "Act, 2018"),
    (("debarredBySebi", "promoterGroupDebarredBySebi"),
     "is debarred from accessing the capital market by the Securities and Exchange Board of India or any "
     "other regulatory authority"),
)


def _regulatory_negative_declarations(doc, iss: Issuer):
    decl = iss.legal.get("regulatoryDeclarations") or {}
    subject = ("our Company, our Promoters, our Directors and the members of our Promoter Group")
    for keys, predicate in _NEGATIVE_DECLARATIONS:
        values = [decl.get(k) for k in keys]
        if any(v is None for v in values):
            para(doc, f"The declaration as to whether any of {subject} {predicate} is {PLACEHOLDER}.")
        elif any(values):
            # An affirmative disclosure is itself a required disclosure — never suppress it.
            para(doc, f"One or more of {subject} {predicate}. For details of the consequent eligibility "
                      f"implications, see “Risk Factors” and “Our Promoters and Promoter Group”.")
        else:
            para(doc, f"None of {subject} {predicate}.")
    # Regulation 228 separately reaches promoters/directors who hold those offices in a debarred company.
    assoc = decl.get("promoterDirectorOfDebarredCompany")
    if assoc is None:
        para(doc, f"The declaration as to whether any of our Promoters or Directors is a promoter or director "
                  f"of any other company which is debarred from accessing the capital market by the Securities "
                  f"and Exchange Board of India is {PLACEHOLDER}.")
    elif assoc:
        para(doc, "One or more of our Promoters or Directors is a promoter or director of another company which "
                  "is debarred from accessing the capital market by the Securities and Exchange Board of India.")
    else:
        para(doc, "None of our Promoters or Directors is a promoter or director of any other company which is "
                  "debarred from accessing the capital market by the Securities and Exchange Board of India.")


# ==================================================================== SECTION VIII

def _ch_terms_of_offer(doc, iss: Issuer):
    _chapter(doc, iss, "Terms of the Offer")
    for sub, paras in pbp.terms_of_offer(iss):
        _sub(doc, sub)
        for p in paras:
            para(doc, p)


def _ch_offer_structure(doc, iss: Issuer):
    _chapter(doc, iss, "Offer Structure")
    w = iss.offer_word
    cat, _ = pbp.individual_category(iss)
    if iss.is_book_built:
        institutions, others, small = parts.allocation(iss)
        t = table(doc, ["Particulars", "QIBs", "Non-Institutional Investors", cat], [],
                  widths_in=[1.9, 1.7, 1.9, 1.9], size=BODY_PT - 0.5)
        rows = [
            ["Number of Equity Shares available for allocation*", "Not more than " + PLACEHOLDER,
             "Not less than " + PLACEHOLDER, "Not less than " + PLACEHOLDER],
            [f"Percentage of Net {w} available for allocation", f"Not more than {institutions}", f"Not less than {others}", f"Not less than {small}"],
            ["Mode of Bidding", "ASBA (mandatory)", "ASBA (mandatory)", "ASBA including UPI"],
        ]
        if iss.is_sme:
            rows.append(["Minimum Bid", "Such number of Equity Shares exceeding two Lots",
                         "Such number of Equity Shares exceeding two Lots", "Two Lots"])
        for r in rows:
            cells = t.add_row().cells
            for j, v in enumerate(r):
                _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center")
        footnote(doc, f"* Subject to valid Bids being received at or above the {w} Price. Allocation to all "
                      "categories shall be made in accordance with the SEBI ICDR Regulations.", italic=True)
        if iss.is_sme:
            footnote(doc, f"As specified by the Stock Exchange, Bids at the Cut-off Price are not available to any category, and a Bid once submitted may not be modified or cancelled. See "
                          f"“{w} Procedure”.", italic=True)
    else:
        para(doc, f"This being a Fixed Price {w}, allocation in the net {w} to the public category shall be "
                  f"made in accordance with Regulation {'253(3)' if iss.is_sme else '32(4)'} of the SEBI ICDR Regulations. At least 50% of the "
                  f"net {w} shall be available for allocation to {cat} and the remainder to other investors.")
    if iss.is_sme and iss.intermediaries.get("marketMaker"):
        _sub(doc, "Market Making")
        para(doc, f"The Equity Shares of our Company are proposed to be listed on {pbp._exchange_short(iss)}, "
                  f"with market making by {say(iss.intermediaries['marketMaker'], 'name')} for a "
                  f"minimum period of {policy.value('market_making_years'):g} years from the date of listing, in accordance with Regulation 261 of the SEBI ICDR "
                  f"Regulations and the requirements of the SME platform.")


def _ch_offer_procedure(doc, iss: Issuer):
    _chapter(doc, iss, "Offer Procedure")
    for sub, paras in pbp.offer_procedure(iss):
        _sub(doc, sub)
        for p in paras:
            para(doc, p)


# ==================================================================== SECTION IX

def _ch_articles(doc, iss: Issuer):
    _chapter(doc, iss, "Main Provisions of the Articles of Association")
    provisions = iss.legal.get("articlesProvisions") or []
    if provisions:
        # Filings reproduce the articles as adopted rather than summarising them, so where the
        # issuer has supplied its own text it is rendered verbatim and the generic summary is
        # not used — a paraphrase of a company's articles would be a misstatement.
        para(doc, f"The following are the main provisions of our Articles of Association, as adopted, "
                  f"which are material to the {iss.offer_word}. Capitalised terms used in this section "
                  f"have the meaning given to them in our Articles of Association. For the full text, "
                  f"see “Material Contracts and Documents for Inspection”.")
        for a in provisions:
            num = str(a.get("articleNumber") or "").strip()
            _sub(doc, f"Article {num} — {say(a, 'heading')}" if num else say(a, "heading"))
            para(doc, say(a, "text"))
        return
    para(doc, f"The main provisions of our Articles of Association, as adopted, are {PLACEHOLDER}. Until they are inserted, the subjects they have to cover are outlined below; the "
              "outline is general and is not taken from the articles of our Company.")
    for name, desc in pbp.articles_of_association(iss):
        _sub(doc, name)
        para(doc, desc)


# ==================================================================== SECTION X

def _ch_material_contracts(doc, iss: Issuer):
    _chapter(doc, iss, "Material Contracts and Documents for Inspection")
    para(doc, "The following contracts (not being contracts entered into in the ordinary course of business "
              "carried on by our Company or entered into more than two years before the date of this offer "
              "document) which are or may be deemed material have been entered into, or will be entered into, "
              "by our Company. Copies of these contracts and the documents for inspection referred to below "
              "may be inspected at the Registered Office between 10:00 a.m. and 5:00 p.m. on all Working Days "
              f"from the date of the offer document until the Bid/{iss.offer_word} Closing Date.")
    # Composed from the evidence register, so this chapter lists what the issuer actually holds and
    # marks what is still to be executed — rather than asserting a standard list regardless.
    from .. import evidence as ev
    states = [s for s in ev.assess(iss) if s.status != "not_applicable"]

    def _emit(kinds: tuple[str, ...], heading: str, empty: str):
        items = [s for s in states if s.spec.kind in kinds]
        _sub(doc, heading)
        if not items:
            para(doc, empty)
            return
        for s in items:
            text = s.spec.title.rstrip(".") + "."
            if s.status != "received":
                text += " (To be executed prior to filing.)" if s.spec.kind == "agreement" \
                    else " (To be obtained prior to filing.)"
            elif s.record.get("dateOfIssue"):
                text += f" Dated {fmt_date_long(s.record['dateOfIssue'])}."
            _bullet(doc, text)

    _emit(("agreement",), f"Material Contracts to the {iss.offer_word}",
          f"The material contracts to the {iss.offer_word} are {PLACEHOLDER}.")
    _emit(("document", "consent"), "Material Documents for Inspection",
          f"The material documents for inspection are {PLACEHOLDER}.")
    _emit(("certificate",), "Certificates and Reports Relied Upon",
          f"The certificates and reports relied upon are {PLACEHOLDER}.")
    para(doc, "Any of the contracts or documents listed above may be amended or modified at any time if so "
              "required in the interest of our Company, or if required by the other parties, without "
              "reference to the shareholders, subject to compliance with the Companies Act, 2013 and other "
              "applicable law.", space_before=4)


def _ch_declaration(doc, iss: Issuer):
    _chapter(doc, iss, "Declaration")
    for p in pbp.declaration(iss):
        para(doc, p)
    parts.signatures(doc, iss)


# The three chapters the real SME filings carry in Section III / Section VIII and this
# generator did not. Each is short in a real filing (1-3 pages) but its absence is structural.

def _ch_summary_contingent(doc, iss: Issuer):
    _chapter(doc, iss, "Summary of Contingent Liabilities")
    own, note = iss.financials.get("contingentLiabilities"), _find_annexure(iss, "contingent")
    on = parts.short(iss.latest_period())
    if own == [] and not note:
        para(doc, f"As at the end of {on}, our Company did not have any contingent liabilities, as per the Restated Financial Information.")
        return
    para(doc, f"The following is a summary of our contingent liabilities, derived from the Restated {parts.basis(iss)}Financial Information. For details, see “Restated Financial "
              "Information”.")
    if own:
        _by_period(doc, "Particulars (₹ in million)", iss.periods(),
                   [[say(c, "particulars")] + [fmt_mn((c.get("byPeriod") or {}).get(p.get("periodId"))) for p in iss.periods()] for c in own])
    elif note and note.get("rows"):
        _schedule(doc, {**note, "note": None}, iss)
    else:
        para(doc, f"The contingent liabilities of our Company are {PLACEHOLDER}.")


def _ch_summary_related_party(doc, iss: Issuer):
    _chapter(doc, iss, "Summary of Related Party Transactions")
    rp = iss.financials.get("relatedParty") or {}
    deals, periods, totals = rp.get("transactions"), iss.periods(), iss.related_totals()
    standard = f"determined in accordance with {parts.standard(iss, 'related parties')}"
    if deals == []:
        para(doc, f"Our Company did not enter into any related party transactions, {standard}, during the periods covered by the Restated Financial Information.")
        return
    para(doc, f"The following is a summary of the related party transactions entered into by our Company during the periods covered by the Restated Financial Information, {standard}.")
    rows = [[say(x, "party"), say(x, "relationship"), say(x, "nature")] + [fmt_mn((x.get("byPeriod") or {}).get(p.get("periodId"))) for p in periods] for x in deals or [{}]]
    rows.append([(v, {"bold": True}) for v in ["Total", "", ""] + [fmt_mn(totals.get(p.get("periodId"))) for p in periods]])
    n = len(periods)
    table(doc, ["Party", "Relationship", "Nature of transaction"] + [f"{parts.short(p)} (₹ in million)" for p in periods], rows,
          widths_in=[1.5, 1.3, 1.4] + [(CONTENT_W_IN - 4.2) / max(n, 1)] * n, size=BODY_PT - 0.5, align_cells=["left"] * 3 + ["center"] * n)

    def confirmed(answer, yes: str, no: str, open_: str) -> str:
        return yes if answer else open_ if answer is None else no
    para(doc, confirmed(rp.get("armsLengthConfirmed"), "The related party transactions were entered into on an arm's length basis and in the ordinary course of business.",
                        "Not all of the related party transactions were entered into on an arm's length basis and in the ordinary course of business.",
                        f"Confirmation that the related party transactions were on an arm's length basis and in the ordinary course of business is {PLACEHOLDER}.")
         + " " + confirmed(rp.get("auditCommitteeApproved"), "They were approved by the Audit Committee.", "Not all of them were approved by the Audit Committee.",
                           f"Approval by the Audit Committee is {PLACEHOLDER}."), space_before=3)


def _ch_foreign_ownership(doc, iss: Issuer):
    _chapter(doc, iss, "Restrictions on Foreign Ownership of Indian Securities")
    w = iss.offer_word
    para(doc, "Foreign investment in Indian securities is regulated by the Foreign Exchange "
              "Management Act, 1999 and the rules and regulations made thereunder, and by the "
              "consolidated foreign direct investment policy issued by the Department for Promotion "
              "of Industry and Internal Trade. Under the present policy, foreign direct investment "
              "in our Company is permitted up to the limit and by the route laid down for our activities, subject to "
              "compliance with the pricing guidelines and the reporting requirements prescribed by "
              "the Reserve Bank of India.")
    para(doc, "An entity of a country which shares a land border with India, or where the beneficial "
              "owner of an investment into India is situated in or is a citizen of any such country, "
              "may invest only under the Government route. A transfer of ownership of an existing or "
              "future foreign direct investment which results in the beneficial ownership falling "
              "within the above restriction also requires Government approval.")
    para(doc, f"The Equity Shares have not been and will not be registered under the U.S. Securities "
              f"Act of 1933, as amended, and may not be offered or sold within the United States "
              f"except pursuant to an exemption from, or in a transaction not subject to, the "
              f"registration requirements of the U.S. Securities Act. Accordingly, the Equity Shares "
              f"in this {w} are being offered and sold only outside the United States in offshore "
              f"transactions in reliance on Regulation S under the U.S. Securities Act.")
    para(doc, f"Bidders are advised to ensure that any Bid is within the investment limits "
              f"prescribed for them under applicable law. Our Company and the {iss.lm_title.lower()} do not "
              f"accept any responsibility for compliance by a Bidder with the laws applicable to "
              f"that Bidder.")


def _find_annexure(iss: Issuer, keyword: str):
    """Locate an annexure by keyword in its title, so a summary chapter can reuse a filed note
    rather than restating figures that would then be free to drift."""
    for a in (iss.financials.get("annexures") or []):
        if keyword.lower() in str(a.get("title", "")).lower():
            return a
    return None


# ---------------------------------------------------------------- deep renderers
# These three chapters previously emitted a fixed template regardless of how much the issuer
# supplied — 147, 394 and 146 words against real-filing weights of ~9,000, ~4,100 and ~3,700.
# Each now expands with the data, which is what makes the document's length a function of the
# issuer's own disclosure rather than of the generator.

def _director_bios(doc, iss: Issuer):
    """What each director has learned and done. Address, DIN and term stand in the table before."""
    _sub(doc, "Brief Profiles of our Directors")
    for d in iss.people.get("directors") or [{}]:
        para(doc, f"{say(d, 'name')}, {say(d, 'designation')}", bold=True, align="left",
             space_before=5, space_after=1)
        para(doc, f"Qualifications: {say(d, 'qualification')}", space_after=1)
        para(doc, say(d, "experience"), space_after=2)


def _director_remuneration(doc, iss: Issuer):
    _sub(doc, "Remuneration of our Directors")
    periods = iss.periods()

    def paid(d: dict, p: dict) -> str:
        mn = (d.get("remunerationByPeriod") or {}).get(p.get("periodId"))
        return "NA" if mn is None and not iss.served(d, p) else fmt_mn(mn)
    rows = [[f"{say(d, 'name')}\n{say(d, 'designation')}"] + [paid(d, p) for p in periods] for d in iss.people.get("directors") or [{}]]
    _by_period(doc, "Name and designation (₹ in million)", periods, rows, width=3.2)


def _board_committees(doc, iss: Issuer):
    _sub(doc, "Committees of the Board")
    committees = iss.people.get("committees") or []
    if not committees:
        para(doc, f"The committees of our Board are {PLACEHOLDER}.")
    for c in committees:
        para(doc, say(c, "name"), bold=True, align="left", space_before=4, space_after=1)
        if c.get("constitutedOn"):
            para(doc, f"Constituted on {fmt_date_long(c['constitutedOn'])}.", space_after=1)
        table(doc, ["Name", "Role"], [[say(m, "name"), say(m, "role")] for m in c.get("members") or [{}]], widths_in=[CONTENT_W_IN - 2.0, 2.0], size=BODY_PT - 0.5)
        if c.get("terms"):
            para(doc, f"Terms of reference: {c['terms']}", size=BODY_PT - 0.5, space_before=2)


def _share_capital_history(doc, iss: Issuer):
    """The build-up of equity share capital since incorporation, oldest allotment first."""
    _sub(doc, "Share Capital History of our Company")
    headers = ["Date of allotment", "No. of Equity Shares", "Face value (₹)", "Issue price (₹)",
               "Nature of consideration", "Nature of allotment", "Cumulative No. of Equity Shares"]
    paid = {"cash": "Cash", "other_than_cash": "Other than cash", "bonus": "Bonus"}
    split = any(a.get("kind") == "split" for a in iss.capital.get("corporateActions") or [])
    rows = []
    for h in iss.allotments() or [{}]:
        face = h.get("faceValue") if h.get("faceValue") is not None or split else iss.offer.get("faceValue")      # it has never changed
        free = h.get("considerationKind") in ("bonus", "other_than_cash") and h.get("issuePrice") is None
        rows.append([fmt_date_long(h.get("date")), fmt_shares(h.get("shares")), fmt_rupees(face), "NA" if free else fmt_num(h.get("issuePrice")),
                     paid.get(h.get("considerationKind"), PLACEHOLDER), say(h, "nature"), fmt_shares(h.get("cumulativeShares"))])
    table(doc, headers, rows, widths_in=[1.0, 1.0, 0.7, 0.8, 1.1, 1.8, 1.0], size=BODY_PT - 1, align_cells=["center"] * 4 + ["left"] * 2 + ["center"])


LIT_CATEGORY_LABEL = {
    "criminal": "Criminal proceedings",
    "tax": "Tax proceedings",
    "statutory_regulatory": "Actions by statutory or regulatory authorities",
    "sebi_exchange_disciplinary_5yr": "Disciplinary action by SEBI or a stock exchange",
    "material_civil": "Other material civil litigation",
}
LIT_ENTITY = {"company": "our Company", "subsidiaries": "our Subsidiaries", "directors": "our Directors", "promoters": "our Promoters",
              "kmp": "our Key Managerial Personnel", "senior_management": "our Senior Management", "group_companies": "our Group Companies"}


def _litigation_detail(doc, iss: Issuer):
    """Case-by-case narrative — where a real filing spends five to nine pages."""
    items = iss.legal.get("litigationDetails") or []
    if not items:
        return
    _sub(doc, "Details of Outstanding Litigation")
    n = 1
    for entity in dict.fromkeys(x.get("entityClass") for x in items):
        whose = LIT_ENTITY.get(entity, PLACEHOLDER)
        _sub(doc, f"Litigation involving {whose}")
        group = [x for x in items if x.get("entityClass") == entity]
        for cat, direction in dict.fromkeys((x.get("category"), x.get("direction")) for x in group):
            side = {"by": "initiated by", "against": "against"}.get(direction)
            para(doc, f"{LIT_CATEGORY_LABEL.get(cat, PLACEHOLDER)} {f'{side} {whose}' if side else PLACEHOLDER}", bold=True, align="left", space_before=4, space_after=1)
            for c in group:
                if (c.get("category"), c.get("direction")) != (cat, direction):
                    continue
                amt = c.get("amountMn")
                lead = [c["caseNumber"]] if c.get("caseNumber") else []
                if c.get("forum"):
                    lead.append(f"pending before the {c['forum']}")
                if c.get("filedOn"):
                    lead.append(f"filed on {fmt_date_long(c['filedOn'])}")
                para(doc, f"{n}. {say(c, 'parties')}" + (f" ({', '.join(lead)})" if lead else ""), bold=True, align="left",
                     space_before=3, space_after=1)
                if c.get("brief"):
                    para(doc, c["brief"], space_after=1)
                para(doc, f"Amount involved: {f'₹ {fmt_mn(amt)} million' if isinstance(amt, (int, float)) else amt or PLACEHOLDER}. Status: {say(c, 'status').rstrip('.')}.",
                     size=BODY_PT - 0.5, space_after=2)
                n += 1
    footnote(doc, "Amounts stated are as claimed and are not an admission of liability. Matters that "
                  "are not quantifiable are disclosed as such.")


# ------------------------------------------------------- MD&A line-item discussion
# A filed MD&A walks the restated profit and loss line by line and explains each movement.
# The movement is arithmetic and is computed here; the *reason* is the issuer's, and comes from
# financials.mdnaNotes. Where no reason is on record the movement is still stated and the
# explanation renders as a placeholder — never invented.

#: Rows that are subtotals or headings rather than discussable line items.
_MDNA_SKIP = ("expenses", "tax expense", "total expenses (before finance costs and depreciation)")


def _mdna_line_items(iss: Issuer) -> list[dict]:
    pl = ((iss.financials.get("statements") or {}).get("profitAndLoss") or {}).get("rows") or []
    out = []
    for r in pl:
        name = str(r.get("particulars", "")).strip()
        if not name or not (r.get("values") or {}):
            continue
        if name.lower() in _MDNA_SKIP:
            continue
        out.append(r)
    return out


def _pct_move(cur, prev):
    if prev in (None, 0) or cur is None:
        return None
    return (cur - prev) / abs(prev)


def _mdna_discussion(doc, iss: Issuer):
    items = _mdna_line_items(iss)
    fisc = [p for p in iss.periods() if p.get("kind") == "fiscal"]
    if not items or len(fisc) < 2:
        return
    notes = iss.financials.get("mdnaNotes") or {}
    for cur, prev in zip(fisc, fisc[1:]):
        a, b = cur["periodId"], prev["periodId"]
        _sub(doc, f"{parts.short(cur)} compared with {parts.short(prev)}")
        for r in items:
            name = str(r["particulars"]).strip()
            vals = r.get("values") or {}
            x, y = vals.get(a), vals.get(b)
            if x is None or y is None:
                continue
            pct = _pct_move(x, y)
            direction = ("increased" if x > y else "decreased" if x < y else "remained unchanged")
            delta = abs(x - y)
            sentence = (f"{name} {direction} from ₹ {fmt_mn(y)} million in {parts.short(prev)} to "
                        f"₹ {fmt_mn(x)} million in {parts.short(cur)}")
            if pct is not None and x != y:
                sentence += f", a change of ₹ {fmt_mn(delta)} million or {abs(pct):.2%}"
            sentence += "."
            note = notes.get(name)
            if note:
                sentence += " " + note
            else:
                sentence += f" The reason for this movement is {PLACEHOLDER}."
            para(doc, sentence, space_after=2)


# ------------------------------------------------------------- Objects detail
# A filed Objects chapter gives each object its own sub-section: what it is, how the amount was
# arrived at, and when it will be spent — followed by the standard disclosures on deployment,
# interim use, appraisal, bridge financing and issue expenses.

_DETAIL_LABEL = {
    "location": "Location", "capacityAdded": "Capacity to be added",
    "basisOfEstimate": "Basis of the estimate", "lenders": "Lenders",
    "fiscalYearsFunded": "Financial years funded",
}


def _objects_detail(doc, iss: Issuer):
    _sub(doc, "Details of the Objects")
    for i, ob in enumerate(iss.uses_of_proceeds() or [{}], 1):
        para(doc, f"{i}. {say(ob, 'particulars')}", bold=True, align="left",
             space_before=5, space_after=1)
        para(doc, f"Estimated amount: ₹ {fmt_mn(ob.get('amountMn'))} million.", space_after=1)
        para(doc, say(ob, "briefDescription"), space_after=1)
        det = ob.get("detail") or {}
        for key, label in _DETAIL_LABEL.items():
            if det.get(key):
                para(doc, f"{label}: {det[key]}", space_after=1)
        sched = {fy: mn for fy, mn in (det.get("deploymentScheduleMn") or {}).items() if mn is not None}
        if sched:
            table(doc, ["Financial year", "Amount proposed to be deployed (₹ in million)"], [[_fiscal(fy), fmt_mn(sched[fy])] for fy in sorted(sched)],
                  widths_in=[2.2, CONTENT_W_IN - 2.2], size=BODY_PT - 0.5, align_cells=["left", "center"])
            total = sum(sched.values())
            if ob.get("amountMn") is not None and abs(total - ob["amountMn"]) > 0.011:
                footnote(doc, f"[Check before filing: the deployment schedule adds up to ₹ {fmt_mn(total)} million, the amount of the object is ₹ {fmt_mn(ob['amountMn'])} million.]",
                         italic=True)


def _fiscal(fy: str) -> str:
    return re.sub(r"^FY\s*(?=\d)", "Fiscal ", fy)


def _objects_schedule(doc, iss: Issuer):
    """Year-wise deployment across every object that carries a schedule."""
    plans = [(o, {fy: mn for fy, mn in ((o.get("detail") or {}).get("deploymentScheduleMn") or {}).items() if mn is not None}) for o in iss.uses_of_proceeds()]
    plans = [(o, s) for o, s in plans if s]
    if not plans:
        return
    years = sorted({fy for _, s in plans for fy in s})
    _sub(doc, "Schedule of Deployment of the Net Proceeds")
    rows = [[say(o, "particulars")] + [fmt_mn(s[y]) if y in s else "–" for y in years] + [fmt_mn(sum(s.values()))] for o, s in plans]
    sums = [sum(s.get(y, 0) for _, s in plans) for y in years]
    rows.append([(v, {"bold": True}) for v in ["Total"] + [fmt_mn(v) for v in sums] + [fmt_mn(sum(sums))]])
    n = len(years) + 1
    table(doc, ["Particulars (₹ in million)"] + [_fiscal(y) for y in years] + ["Total"], rows, widths_in=[3.0] + [(CONTENT_W_IN - 3.0) / n] * n,
          size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * n)


def _objects_standard_disclosures(doc, iss: Issuer):
    """Three statements the law wants on the use of the money. Only a recorded answer is printed as one."""
    w, o = iss.offer_word, iss.objects
    _sub(doc, "Appraisal of the Objects")
    para(doc, f"Whether the Objects have been appraised by a bank, financial institution or other independent agency is {PLACEHOLDER}." if "appraisedBy" not in o
         else f"The Objects have been appraised by {o['appraisedBy']}." if o["appraisedBy"]
         else "None of the Objects has been appraised by any bank, financial institution or other independent agency. The estimates have been made by our management and may be "
              "subject to revision.")
    _sub(doc, "Interim Use of the Net Proceeds")
    para(doc, o.get("interimUse") or
         (f"Pending utilisation for the purposes described above, our Company will deposit the Net "
          f"Proceeds only in scheduled commercial banks included in the Second Schedule to the Reserve "
          f"Bank of India Act, 1934. Our Company confirms that it will not use the Net Proceeds for any "
          f"investment in the equity markets."))
    _sub(doc, "Bridge Financing Facilities")
    para(doc, f"Bridge loans raised by our Company against the proceeds of the {w}: {PLACEHOLDER}." if "bridgeFinancing" not in o
         else o["bridgeFinancing"] or f"Our Company has not raised any bridge loan against the Net Proceeds as at the date of the {iss.doc_name}.")


def _objects_expenses(doc, iss: Issuer):
    _sub(doc, f"{iss.offer_word} Expenses")
    rows, total = iss.issue_expenses()

    def line(name: str, r: dict) -> list[str]:
        return [name, fmt_mn(r.get("amountMn")), fmt_num(r.get("pctOfTotalExpenses")), fmt_num(r.get("pctOfIssueSize"))]
    table(doc, ["Particulars", "Estimated amount (₹ in million)",
                "% of total expenses", f"% of {iss.offer_word} size"],
          [line(say(r, "particulars"), r) for r in rows or [{}]] + [[(v, {"bold": True}) for v in line("Total estimated expenses", total)]],
          widths_in=[CONTENT_W_IN - 4.2, 1.6, 1.3, 1.3], size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * 3)
    footnote(doc, "Expenses are exclusive of applicable taxes." + (" The break-up has been certified by an independent chartered accountant."
                                                                   if parts.received(iss, "cert.issue-expenses") else ""))


APPROVAL_CATEGORY_LABEL = {
    "incorporation": "Approvals relating to incorporation and constitution",
    "tax": "Tax-related approvals and registrations",
    "labour": "Approvals and registrations under labour legislation",
    "environment": "Environmental consents and clearances",
    "business_specific": "Approvals specific to our business operations",
    "intellectual_property": "Intellectual property registrations",
}


def _approvals_tables(doc, iss: Issuer):
    """Approvals grouped by category, with the issuing authority, registration number and
    validity — the detail an exchange checks against the activities actually carried on."""
    approvals = iss.legal.get("governmentApprovals") or []
    if not approvals:
        para(doc, f"The material approvals held by our Company are {PLACEHOLDER}.")
        return
    n = 1
    for cat in dict.fromkeys(a.get("category") or "business_specific" for a in approvals):
        _sub(doc, APPROVAL_CATEGORY_LABEL.get(cat, cat.replace("_", " ").capitalize()))
        rows = []
        for a in approvals:
            if (a.get("category") or "business_specific") != cat:
                continue
            row, status = [f"{n}.", say(a, "approval"), say(a, "authority")], a.get("status")
            if status in ("applied", "not_yet_applied"):               # there is no number and no date before it is granted
                row += ["–"] * 3
            else:
                until = "Valid until cancelled" if "validUntil" in a and a["validUntil"] is None else fmt_date_long(a.get("validUntil"))
                row += [say(a, "registrationNumber"), fmt_date_long(a.get("issuedOn")), until]
            rows.append(row + [_APPROVAL_STATUS.get(status, PLACEHOLDER)])
            n += 1
        table(doc, ["S. No.", "Approval / Licence", "Issuing authority", "Registration no.", "Issued on", "Valid until", "Status"], rows,
              widths_in=[0.4, 1.7, 1.5, 1.2, 0.9, 0.9, 0.8], size=BODY_PT - 1, align_cells=["center", "left", "left"] + ["center"] * 4)
    today = iss.drafted_on().isoformat()
    for title, some, end in (
            ("Approvals that have Expired", [a for a in approvals if a.get("validUntil") and str(a["validUntil"]) < today], lambda a: f"valid until {fmt_date_long(a['validUntil'])}"),
            ("Approvals Applied for but Not Yet Received", [a for a in approvals if a.get("status") == "applied"], lambda a: "application made"),
            ("Approvals Required but Not Yet Applied for", [a for a in approvals if a.get("status") == "not_yet_applied"], lambda a: "application to be made")):
        if some:
            _sub(doc, title)
            for a in some:
                _bullet(doc, f"{say(a, 'approval')}: {end(a)}.")


_APPROVAL_STATUS = {"obtained": "Obtained", "applied": "Applied for", "not_yet_applied": "To be applied for"}


def _glossary(doc, iss: Issuer):
    """Technical and industry terms. Undefined technical terms are a published ground for
    exchange observations, so this renders as its own labelled block."""
    terms = [g for g in iss.business.get("glossary") or [] if g.get("term") or g.get("meaning")]
    if terms:
        _sub(doc, "Technical and Industry Related Terms")
        table(doc, ["Term", "Description"], [[say(g, "term"), say(g, "meaning")] for g in sorted(terms, key=lambda g: str(g.get("term") or "").lower())],
              widths_in=[1.9, CONTENT_W_IN - 1.9], size=BODY_PT - 0.5, align_cells=["left", "left"])
