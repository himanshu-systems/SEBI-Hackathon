"""Full Draft (Red Herring) Prospectus builder — SEBI ICDR Schedule VI, Part A.

Produces a substantially-complete offer document: cover page, table of contents and
the ten statutory sections (~33 chapters), rendered from one Issuer Data Model. The
financial narrative chapters — Basis for Offer Price and Management's Discussion and
Analysis — are *computed* from the restated financials, not templated, so every ratio
and every period-over-period movement provably ties to the data. Price/allotment-
dependent values render ``[●]``.

Optionally (`use_ai_narrative=True`) the Risk Factors and Our Business chapters are
drafted by the AI narrative engine under its numeric-audit guarantee; without a key,
the deterministic mock drafter is used, so the document builds offline.
"""
from __future__ import annotations

import re

from docx.shared import Inches, Pt

from .. import boilerplate as dap_bp
from ..model import (PLACEHOLDER, Issuer, fmt_date_long, fmt_mn, fmt_num, fmt_pct,
                     fmt_rupees, fmt_shares, join_names)
from ..validation.rules import MONITORING_THRESHOLD_MN
from . import prospectus_bp as pbp
from .docx_helpers import (BANNER_PT, BODY_PT, CHAPTER_TITLE_PT, COLOR_LINK,
                           CONTENT_W_IN, SMALL_PT,
                           add_group_row, asset_frame, asset_image, footnote,
                           new_document, page_break, para, qr_image, table, title_bar)


# ==================================================================== public API

def build_prospectus(iss: Issuer, out_path: str, *, use_ai_narrative: bool = False) -> str:
    doc = new_document(iss)
    ctx = {"ai": use_ai_narrative, "narr": None}
    if use_ai_narrative:
        from ..ai import narrative as narrative_mod
        ctx["narr"] = narrative_mod.draft(iss)

    _cover(doc, iss)
    _toc(doc, iss)

    _section(doc, "SECTION I: GENERAL")
    _ch_definitions(doc, iss)
    _ch_conventions(doc, iss)
    _ch_forward_looking(doc, iss)

    _section(doc, "SECTION II: RISK FACTORS")
    _ch_risk_factors(doc, iss, ctx)

    _section(doc, "SECTION III: INTRODUCTION")
    _ch_the_offer(doc, iss)
    _ch_summary(doc, iss)
    _ch_summary_contingent(doc, iss)
    _ch_summary_related_party(doc, iss)
    _ch_general_information(doc, iss)
    _ch_capital_structure(doc, iss)

    _section(doc, "SECTION IV: PARTICULARS OF THE OFFER")
    _ch_objects(doc, iss)
    _ch_basis_for_price(doc, iss)
    _ch_tax_benefits(doc, iss)

    _section(doc, "SECTION V: ABOUT THE COMPANY")
    _ch_industry(doc, iss, ctx)
    _ch_business(doc, iss, ctx)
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


# The canonical table of contents (chapter → is a numbered chapter under a section).
TOC = [
    ("SECTION I: GENERAL", None),
    ("Definitions and Abbreviations", 1), ("Certain Conventions, Presentation of Financial, Industry and Market Data", 2),
    ("Forward-Looking Statements", 3),
    ("SECTION II: RISK FACTORS", None), ("Risk Factors", 4),
    ("SECTION III: INTRODUCTION", None),
    ("The Offer", 5), ("Summary of the Offer Document", 6),
    ("Summary of Contingent Liabilities", 7), ("Summary of Related Party Transactions", 8),
    ("General Information", 9), ("Capital Structure", 10),
    ("SECTION IV: PARTICULARS OF THE OFFER", None),
    ("Objects of the Offer", 9), ("Basis for Offer Price", 10), ("Statement of Special Tax Benefits", 11),
    ("SECTION V: ABOUT THE COMPANY", None),
    ("Industry Overview", 12), ("Our Business", 13), ("Key Regulations and Policies", 14),
    ("History and Certain Corporate Matters", 15), ("Our Management", 16),
    ("Our Promoters and Promoter Group", 17), ("Our Group Companies", 18), ("Dividend Policy", 19),
    ("SECTION VI: FINANCIAL INFORMATION", None),
    ("Restated Financial Information", 20), ("Other Financial Information", 21),
    ("Management's Discussion and Analysis of Financial Position and Results of Operations", 22),
    ("Capitalisation Statement", 23), ("Financial Indebtedness", 24),
    ("SECTION VII: LEGAL AND OTHER INFORMATION", None),
    ("Outstanding Litigation and Material Developments", 25), ("Government and Other Approvals", 26),
    ("Other Regulatory and Statutory Disclosures", 27),
    ("SECTION VIII: OFFER RELATED INFORMATION", None),
    ("Terms of the Offer", 28), ("Offer Structure", 29), ("Offer Procedure", 30),
    ("Restrictions on Foreign Ownership of Indian Securities", 31),
    ("SECTION IX: MAIN PROVISIONS OF THE ARTICLES OF ASSOCIATION", None),
    ("Main Provisions of the Articles of Association", 31),
    ("SECTION X: OTHER INFORMATION", None),
    ("Material Contracts and Documents for Inspection", 32), ("Declaration", 33),
]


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


def _section(doc, text: str):
    page_break(doc)
    para(doc, text, size=CHAPTER_TITLE_PT, bold=True, align="center", space_before=6, space_after=6)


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


#: title -> chapter number, derived from TOC order. Chapters are numbered by position, so
#: inserting one cannot leave the body and the table of contents disagreeing.
CHAPTER_NUM = {t: i for i, (t, n) in enumerate((x for x in TOC if x[1] is not None), start=1)}


def _chapter(doc, iss: Issuer, title: str, num: int | None = None):
    page_break(doc)
    n = CHAPTER_NUM.get(title, num)
    para(doc, f"{n}. {issue_title(iss, title).upper()}", size=CHAPTER_TITLE_PT, bold=True,
         align="center", space_before=2, space_after=6)


def _sub(doc, text: str):
    para(doc, text, size=BODY_PT, bold=True, underline=True, align="left",
         space_before=6, space_after=2)


def _bullet(doc, text: str):
    para(doc, "• " + text, align="left", space_after=1)


def _intermediaries_table(doc, iss: Issuer, items: list[dict], *, show_reg: bool = True,
                          logo_asset_id: str | None = None):
    if logo_asset_id:
        _asset_block(doc, iss, logo_asset_id, width_in=1.4)
    rows = []
    for it in (items or [{}]):
        contact = it.get("contactPerson", PLACEHOLDER)
        et = f"Email: {it.get('email', PLACEHOLDER)}\nTelephone: {it.get('telephone', PLACEHOLDER)}"
        reg = it.get("sebiRegistrationNo", PLACEHOLDER)
        rows.append([it.get("name", PLACEHOLDER), contact, (et, {"color": COLOR_LINK})]
                    + ([reg] if show_reg else []))
    headers = ["Name", "Contact Person", "Email and Telephone"] + (["SEBI Registration No."] if show_reg else [])
    widths = [2.4, 1.5, 2.3, 1.2] if show_reg else [3.0, 1.6, 2.8]
    table(doc, headers, rows, widths_in=widths, size=BODY_PT - 0.5)


def _periods_phrase(periods: list[dict]) -> str:
    labels = [p.get("phraseLabel") or p.get("label") or _pshort(p) for p in periods]
    if not labels:
        return PLACEHOLDER
    if len(labels) == 1:
        return labels[0]
    return ", ".join(labels[:-1]) + " and " + labels[-1]


def _pshort(p: dict) -> str:
    return p.get("shortLabel") or p.get("periodId") or PLACEHOLDER


# ==================================================================== cover + TOC

def _cover(doc, iss: Issuer):
    idn = iss.identity
    qr_caption = "(Please scan this QR Code to view the Draft Red Herring Prospectus)"
    buf = qr_image(doc, iss.offer.get("qrCodeUrl", ""), qr_caption)
    # qr_image returns a ready PNG buffer on a real build; preview.py's recorder
    # returns None (it only logs the caption as a note block, so the same text
    # must appear via asset_image's caption below, or the two paths disagree on
    # text content and tests/preview_matches_docx.py fails). Embedding still needs
    # a real add_picture call, which only exists on a real python-docx paragraph
    # run, not on anything preview.py can stub — so route through asset_image()
    # instead, which preview.py already patches (see its `patches` dict).
    if buf is not None:
        asset_image(doc, buf.getvalue(), qr_caption, width_in=0.9)
    # Every reference filing opens with the issuer's mark; a cover without one reads
    # as a draft even when the text is complete.
    _asset_block(doc, iss, "logo.company", width_in=1.6)
    para(doc, iss.doc_name.upper(), size=12, bold=True, align="center", space_after=1)
    para(doc, f"Dated {pbp._draft(iss)}", size=BODY_PT, align="center", space_after=1)
    para(doc, f"(The {iss.doc_name} will be updated upon filing with the RoC)",
         size=BODY_PT - 0.5, italic=True, align="center", space_after=1)
    para(doc, "Please read Section 26 and 32 of the Companies Act, 2013", size=BODY_PT - 0.5,
         align="center", space_after=1)
    mech = ("100% Book Built Offer" if iss.is_book_built else "Fixed Price Issue")
    para(doc, mech, size=BODY_PT - 0.5, bold=True, align="center", space_after=6)

    legal_name = idn.get("legalName", PLACEHOLDER)
    para(doc, legal_name.upper(), size=BANNER_PT, bold=True, align="center", space_after=1)
    para(doc, f"CORPORATE IDENTITY NUMBER: {idn.get('cin', PLACEHOLDER)}", size=BODY_PT, bold=True,
         align="center", space_after=3)
    inc = fmt_date_long(idn.get("incorporationDate"))
    para(doc, f"Our Company was incorporated as {(idn.get('formerNames') or [{}])[0].get('name', legal_name)} "
              f"on {inc}. For details of changes in the name and the registered office of our Company, see "
              f"“History and Certain Corporate Matters”.", size=BODY_PT - 0.5, space_after=3)

    ro = pbp.dap_addr(idn.get("registeredOffice") or {})
    cp = idn.get("complianceOfficer") or {}
    table(doc,
          ["REGISTERED OFFICE", "CONTACT PERSON", "EMAIL AND TELEPHONE", "WEBSITE"],
          [[ro, f"{cp.get('name', PLACEHOLDER)}\n{cp.get('designation', 'Company Secretary and Compliance Officer')}",
            (f"Email: {cp.get('email', idn.get('email', PLACEHOLDER))}\nTelephone: {cp.get('telephone', idn.get('telephone', PLACEHOLDER))}",
             {"color": COLOR_LINK}),
            (idn.get("website", PLACEHOLDER), {"color": COLOR_LINK})]],
          widths_in=[2.4, 1.6, 2.0, 1.4], size=BODY_PT - 0.5)

    para(doc, "OUR PROMOTERS: " + (join_names(iss.promoter_names).upper() or PLACEHOLDER),
         bold=True, align="center", space_before=3, space_after=3)

    # offer box
    title_bar(doc, f"THE {iss.offer_word.upper()}")
    comp = iss.offer.get("components") or {}
    fi = comp.get("freshIssue")
    ofs = comp.get("offerForSale") or []
    fv = iss.face_value
    box = (f"INITIAL PUBLIC {'OFFER' if iss.is_book_built else 'ISSUE'} OF UP TO {PLACEHOLDER} EQUITY SHARES OF "
           f"FACE VALUE OF ₹ {fv} EACH (THE “EQUITY SHARES”) OF {legal_name.upper()} (THE “COMPANY” OR THE "
           f"“ISSUER”) FOR CASH AT A PRICE OF ₹ {PLACEHOLDER} PER EQUITY SHARE (INCLUDING A SHARE PREMIUM OF "
           f"₹ {PLACEHOLDER} PER EQUITY SHARE) (THE “{iss.offer_word.upper()} PRICE”), AGGREGATING UP TO "
           f"₹ {PLACEHOLDER} MILLION")
    if fi:
        box += (f", COMPRISING A FRESH ISSUE OF UP TO {PLACEHOLDER} EQUITY SHARES AGGREGATING UP TO "
                f"₹ {fmt_mn(fi.get('amountMn'))} MILLION BY THE COMPANY (THE “FRESH ISSUE”)")
    if ofs:
        names = join_names([s.get("sellerName", PLACEHOLDER) for s in ofs])
        box += (f" AND AN OFFER FOR SALE OF UP TO {PLACEHOLDER} EQUITY SHARES BY {names.upper()} "
                f"(THE “OFFER FOR SALE”)")
    box += "."
    para(doc, box, size=BODY_PT - 0.5, align="justify", space_before=2, space_after=2)
    for line in pbp.cover_nature(iss):
        para(doc, line, size=BODY_PT - 0.5, bold=True, align="justify", space_after=2)

    for bar, text in [
        (f"RISKS IN RELATION TO THE FIRST {iss.offer_word.upper()}", dap_bp.risks_first_offer(iss)),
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
    title_bar(doc, f"REGISTRAR TO THE {iss.offer_word.upper()}")
    _intermediaries_table(doc, iss, [iss.intermediaries.get("registrar") or {}],
                          logo_asset_id="logo.registrar")


def _toc(doc, iss: Issuer):
    page_break(doc)
    para(doc, "TABLE OF CONTENTS", size=12, bold=True, align="center", space_after=6)
    t = table(doc, ["", "Page"], [], widths_in=[CONTENT_W_IN - 0.9, 0.9], size=BODY_PT)
    from .docx_helpers import _fill_cell
    for title, num in toc_for(iss):
        if num is None:
            add_group_row(t, title)
        else:
            cells = t.add_row().cells
            _fill_cell(cells[0], f"{num}. {title}", size=BODY_PT, align="left")
            _fill_cell(cells[1], PLACEHOLDER, size=BODY_PT, align="center")


# ==================================================================== SECTION I

def _ch_definitions(doc, iss: Issuer):
    _chapter(doc, iss, "Definitions and Abbreviations", 1)
    para(doc, "Unless the context otherwise indicates, requires or implies, the following terms shall have "
              "the meanings ascribed to them below in this offer document, and references to any statute, "
              "regulation, rules or guidelines shall include amendments thereto, from time to time.")
    from .docx_helpers import _fill_cell
    for group, terms in pbp.build_definitions(iss):
        _sub(doc, group)
        t = table(doc, ["Term", "Description"], [], widths_in=[2.1, CONTENT_W_IN - 2.1], size=BODY_PT - 0.5)
        for term, meaning in terms:
            cells = t.add_row().cells
            _fill_cell(cells[0], term, bold=True, size=BODY_PT - 0.5, align="left")
            _fill_cell(cells[1], meaning, size=BODY_PT - 0.5, align="justify")
    _glossary(doc, iss)


def _ch_conventions(doc, iss: Issuer):
    _chapter(doc, iss, "Certain Conventions, Presentation of Financial, Industry and Market Data", 2)
    for sub, paras in pbp.conventions(iss):
        _sub(doc, sub)
        for p in paras:
            para(doc, p)


def _ch_forward_looking(doc, iss: Issuer):
    _chapter(doc, iss, "Forward-Looking Statements", 3)
    for p in pbp.forward_looking(iss):
        para(doc, p)


# ==================================================================== SECTION II

def _ch_risk_factors(doc, iss: Issuer, ctx: dict):
    _chapter(doc, iss, "Risk Factors", 4)
    para(doc, f"An investment in equity shares involves a high degree of risk. Investors should carefully "
              f"consider all the information in the {iss.doc_name}, including the risks and uncertainties "
              f"described below, together with the “Restated Financial Information”, before making an "
              f"investment in the {iss.offer_word}. If any or a combination of the following risks were to "
              f"occur, our business, results of operations, financial condition and cash flows could suffer, "
              f"the trading price of the Equity Shares could decline, and investors may lose all or part of "
              f"their investment.")
    n = 1
    if ctx.get("ai") and ctx.get("narr"):
        _sub(doc, "Internal Risk Factors")
        rf = ctx["narr"]["sections"][1]  # risk-factors
        for p in rf["paragraphs"]:
            para(doc, f"{n}. {p['text']}", space_after=4)
            n += 1
        _audit_note(doc, rf)
    # The register carries the issuer's own filed risk factors and continues the same numbering,
    # so an AI-drafted opening set and the recorded register cannot double-number.
    n = _risk_register(doc, iss, n)
    if n == 1:
        top10 = ((iss.d.get("riskFactors") or {}).get("top10")) or []
        if top10:
            _sub(doc, "Internal Risk Factors")
            for i, rf in enumerate(top10, 1):
                para(doc, f"{i}. {rf.get('text', PLACEHOLDER)}", space_after=4)
        else:
            para(doc, f"For the top internal risk factors, see the summary at “Summary of the Offer Document”. "
                      f"[Risk factors to be finalised in the {iss.doc_name_final}.]")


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
            para(doc, f"{n}. {rf.get('title', PLACEHOLDER)}", bold=True, align="left", space_before=5,
                 space_after=2)
            for body in (rf.get("body") or []):
                para(doc, body, space_after=2)
            if rf.get("quantification"):
                # Exchanges reject risk factors that are not sized; keep the figure adjacent to the risk.
                para(doc, rf["quantification"], italic=True, size=BODY_PT - 0.5, space_after=3)
            n += 1
    return n


def _audit_note(doc, section: dict):
    a = section.get("audit") or {}
    if a.get("clean"):
        footnote(doc, f"[IPO Setu numeric audit: {a.get('sourced', 0)} figures in this section trace to the "
                      f"issuer data model; 0 unsourced.]", italic=True)
    else:
        footnote(doc, f"[IPO Setu numeric audit: {a.get('verdict', '')}. Review flagged figures before filing.]",
                 italic=True)


# ==================================================================== SECTION III

def _ch_the_offer(doc, iss: Issuer):
    _chapter(doc, iss, "The Offer", 5)
    w = iss.offer_word
    fv = iss.face_value
    comp = iss.offer.get("components") or {}
    fi = comp.get("freshIssue")
    ofs = comp.get("offerForSale") or []
    rows = [[f"{w} of Equity Shares",
             f"Up to {PLACEHOLDER} Equity Shares of face value of ₹ {fv} each, aggregating up to ₹ {PLACEHOLDER} million"]]
    if fi:
        rows.append(["of which:", ""])
        rows.append(["Fresh Issue",
                     f"Up to {PLACEHOLDER} Equity Shares aggregating up to ₹ {fmt_mn(fi.get('amountMn'))} million"])
    if ofs:
        rows.append(["Offer for Sale",
                     f"Up to {PLACEHOLDER} Equity Shares by the Selling Shareholders, aggregating up to ₹ {PLACEHOLDER} million"])
    rows.append(["", ""])
    if iss.is_book_built:
        rows += [
            ["A) QIB Portion", f"Not more than {PLACEHOLDER} Equity Shares (not more than 50% of the Net {w})"],
            ["B) Non-Institutional Portion", f"Not less than {PLACEHOLDER} Equity Shares (not less than 15% of the Net {w})"],
            ["C) Retail Portion", f"Not less than {PLACEHOLDER} Equity Shares (not less than 35% of the Net {w})"],
        ]
    else:
        rows += [["Allocation", f"Net {w} to the public, allocated in accordance with Regulation 253 of the SEBI ICDR Regulations"]]
    if iss.is_sme and (iss.intermediaries.get("marketMaker")):
        rows.append(["Market Maker Reservation Portion", f"Up to {PLACEHOLDER} Equity Shares"])
    rows += [
        ["Pre-Offer Equity Shares", f"{fmt_shares(iss.capital.get('sharesOutstanding'))} Equity Shares"],
        ["Post-Offer Equity Shares", f"{PLACEHOLDER} Equity Shares"],
        ["Use of Net Proceeds", "See “Objects of the Offer”. Our Company will not receive any proceeds from the Offer for Sale."
         if ofs else "See “Objects of the Offer”."],
    ]
    from .docx_helpers import _fill_cell
    t = table(doc, ["Particulars", "Details"], [], widths_in=[2.4, CONTENT_W_IN - 2.4], size=BODY_PT - 0.5)
    for a, b in rows:
        cells = t.add_row().cells
        _fill_cell(cells[0], a, bold=(b == "" or a.startswith(("A)", "B)", "C)"))), size=BODY_PT - 0.5, align="left")
        _fill_cell(cells[1], b, size=BODY_PT - 0.5, align="left")
    footnote(doc, f"The {w} is being made through the {'Book Building Process' if iss.is_book_built else 'Fixed Price Process'} "
                  f"in accordance with the SEBI ICDR Regulations. The {w} Price will be determined by our Company "
                  f"in consultation with the {iss.lm_abbrev}.", italic=True)


def _ch_summary(doc, iss: Issuer):
    _chapter(doc, iss, "Summary of the Offer Document", 6)
    para(doc, "The following is a general summary of certain disclosures included in this offer document and "
              "is neither exhaustive, nor purports to contain a summary of all the disclosures in this offer "
              "document, nor all details relevant to prospective investors.")
    _sub(doc, "Primary Business")
    para(doc, iss.business.get("overview", PLACEHOLDER))
    _sub(doc, "Summary of the Industry")
    para(doc, f"For an overview of the industry in which we operate, see “Industry Overview” (Source: "
              f"{iss.industry.get('reportSource', PLACEHOLDER)}).")
    _sub(doc, "Promoters")
    para(doc, f"Our Promoters are {join_names(iss.promoter_names) or PLACEHOLDER}.")
    _sub(doc, f"Summary of the {iss.offer_word}")
    para(doc, f"The {iss.offer_word} comprises a Fresh Issue aggregating up to "
              f"₹ {fmt_mn(((iss.offer.get('components') or {}).get('freshIssue') or {}).get('amountMn'))} million"
              + (" and an Offer for Sale." if iss.has_ofs else "."))
    _sub(doc, "Summary of Restated Financial Information")
    _fin_snapshot(doc, iss)
    _sub(doc, "Summary of Outstanding Litigation")
    para(doc, "A summary of outstanding litigation proceedings involving our Company, Promoters, Directors "
              "and Key Managerial Personnel is provided under “Outstanding Litigation and Material "
              "Developments”.")
    _sub(doc, "Related Party Transactions")
    para(doc, "For details of related party transactions, see the “Restated Financial Information – Related "
              "Party Transactions”.")


def _fin_snapshot(doc, iss: Issuer):
    periods = iss.periods()
    rows_spec = [("Revenue from operations", "revenueFromOperationsMn"),
                 ("Profit for the year/ period", "patMn"), ("Net Worth", "netWorthMn"),
                 ("Total Borrowings", "totalBorrowingsMn")]
    headers = ["Particulars (₹ in million)"] + [_pshort(p) for p in periods]
    rows = [[lbl] + [fmt_mn(p.get(k)) for p in periods] for lbl, k in rows_spec]
    n = len(headers)
    table(doc, headers, rows, widths_in=[2.6] + [(CONTENT_W_IN - 2.6) / max(n - 1, 1)] * (n - 1),
          size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * (n - 1))


def _ch_general_information(doc, iss: Issuer):
    _chapter(doc, iss, "General Information", 7)
    idn = iss.identity
    _sub(doc, "Registered Office of our Company")
    para(doc, pbp.dap_addr(idn.get("registeredOffice") or {}))
    para(doc, f"CIN: {idn.get('cin', PLACEHOLDER)} | Website: {idn.get('website', PLACEHOLDER)} | "
              f"Registrar of Companies: {idn.get('rocOffice', PLACEHOLDER)}")
    _sub(doc, "Board of Directors")
    from .docx_helpers import _fill_cell
    t = table(doc, ["S. No.", "Name", "Designation", "DIN"], [], widths_in=[0.6, 3.0, 2.4, 1.2], size=BODY_PT - 0.5)
    for i, d in enumerate(iss.people.get("directors") or [], 1):
        cells = t.add_row().cells
        for j, v in enumerate([f"{i}.", d.get("name", PLACEHOLDER), d.get("designation", PLACEHOLDER),
                               d.get("din", PLACEHOLDER)]):
            _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="center" if j in (0, 3) else "left")
    cp = idn.get("complianceOfficer") or {}
    _sub(doc, "Company Secretary and Compliance Officer")
    para(doc, f"{cp.get('name', PLACEHOLDER)}, {cp.get('designation', 'Company Secretary and Compliance Officer')}. "
              f"Email: {cp.get('email', PLACEHOLDER)}; Telephone: {cp.get('telephone', PLACEHOLDER)}.")
    _sub(doc, iss.lm_title.title())
    _intermediaries_table(doc, iss, iss.intermediaries.get("leadManagers") or [])
    _sub(doc, "Registrar to the " + iss.offer_word)
    _intermediaries_table(doc, iss, [iss.intermediaries.get("registrar") or {}])
    _sub(doc, "Statutory Auditor")
    sa = iss.intermediaries.get("statutoryAuditor") or {}
    para(doc, f"{sa.get('firmName', PLACEHOLDER)}, Chartered Accountants (Firm Registration No.: "
              f"{sa.get('frn', PLACEHOLDER)}; Peer Review Certificate No.: {sa.get('peerReviewCertNo', PLACEHOLDER)}).")
    _sub(doc, "Monitoring Agency")
    # Reg 262 threshold — reduced from ₹100 cr to ₹50 cr by the 2025 amendment. Kept in step with
    # validation.rules.MONITORING_THRESHOLD_MN so the document and the diligence report cannot disagree.
    fresh_issue = ((iss.offer.get("components") or {}).get("freshIssue") or {}).get("amountMn")
    req = iss.objects.get("monitoringAgencyRequired")
    if req is None and fresh_issue is not None:
        req = fresh_issue > MONITORING_THRESHOLD_MN
    if req:
        para(doc, "A monitoring agency will be appointed prior to the filing of the offer document with the RoC, "
                  "in accordance with Regulation 262 of the SEBI ICDR Regulations.")
    elif req is None:
        para(doc, f"The requirement to appoint a monitoring agency under Regulation 262 of the SEBI ICDR "
                  f"Regulations is {PLACEHOLDER}, pending determination of the Fresh Issue size.")
    else:
        para(doc, f"As the Fresh Issue size does not exceed ₹ {MONITORING_THRESHOLD_MN:,.2f} million, the appointment "
                  f"of a monitoring agency is not required under Regulation 262 of the SEBI ICDR Regulations. The "
                  f"Audit Committee of our Company will monitor the utilisation of the Net Proceeds, and a statutory "
                  f"auditor's certificate on such utilisation will be submitted to the Stock Exchange along with each "
                  f"half-yearly financial result until the Net Proceeds are fully utilised.")
    _sub(doc, "Green Shoe Option")
    para(doc, f"No green shoe option is contemplated in this {iss.offer_word}.")
    _sub(doc, "Credit Rating, IPO Grading and Debenture Trustee")
    para(doc, f"As the {iss.offer_word} is of Equity Shares, credit rating, IPO grading and the appointment of "
              f"a debenture trustee are not required.")
    _sub(doc, "Underwriting")
    para(doc, f"The {iss.offer_word} is 100% underwritten. The underwriting agreement will be finalised and "
              f"executed after the determination of the {iss.offer_word} Price but prior to the filing of the "
              f"{iss.doc_name_final} with the RoC. For an SME offer, the Lead Manager shall underwrite at least "
              f"15% of the {iss.offer_word} on its own account, in accordance with Regulation 260 of the SEBI "
              f"ICDR Regulations.")


def _ch_capital_structure(doc, iss: Issuer):
    _chapter(doc, iss, "Capital Structure", 8)
    cap = iss.capital
    fv_num = iss.offer.get("faceValue")
    # Authorised share count and paid-up value are derived — each renders [●] until its inputs exist.
    auth_mn = cap.get("authorizedCapitalMn")
    shares_out = cap.get("sharesOutstanding")
    auth_shares = int(auth_mn * 1e6 / fv_num) if (auth_mn is not None and fv_num) else None
    paid_up_mn = (shares_out * fv_num / 1e6) if (shares_out is not None and fv_num is not None) else None
    _sub(doc, "Share Capital")
    rows = [
        ["A) AUTHORISED SHARE CAPITAL", ""],
        [f"{fmt_shares(auth_shares)} Equity Shares of face value ₹ {iss.face_value} each",
         fmt_mn(auth_mn)],
        ["B) ISSUED, SUBSCRIBED AND PAID-UP CAPITAL BEFORE THE " + iss.offer_word.upper(), ""],
        [f"{fmt_shares(shares_out)} Equity Shares of face value ₹ {iss.face_value} each",
         fmt_mn(paid_up_mn)],
        ["C) PRESENT " + iss.offer_word.upper() + " IN TERMS OF THIS OFFER DOCUMENT", ""],
        [f"Fresh Issue of up to {PLACEHOLDER} Equity Shares",
         fmt_mn(((iss.offer.get("components") or {}).get("freshIssue") or {}).get("amountMn"))],
        ["D) PAID-UP CAPITAL AFTER THE " + iss.offer_word.upper(), ""],
        [f"{PLACEHOLDER} Equity Shares of face value ₹ {iss.face_value} each", PLACEHOLDER],
        ["E) SECURITIES PREMIUM ACCOUNT", ""],
        ["Before the " + iss.offer_word, PLACEHOLDER], ["After the " + iss.offer_word, PLACEHOLDER],
    ]
    from .docx_helpers import _fill_cell
    t = table(doc, ["Particulars", "Aggregate value (₹ in million)"], [], widths_in=[CONTENT_W_IN - 2.0, 2.0], size=BODY_PT - 0.5)
    for a, b in rows:
        cells = t.add_row().cells
        _fill_cell(cells[0], a, bold=(b == ""), size=BODY_PT - 0.5, align="left")
        _fill_cell(cells[1], b, size=BODY_PT - 0.5, align="center")

    ca = cap.get("corporateActions") or []
    if ca:
        _sub(doc, "Notes to the Capital Structure — Changes in Capital")
        for c in ca:
            para(doc, f"• {fmt_date_long(c.get('date'))}: {c.get('detail', '')}", align="left", space_after=1)

    _share_capital_history(doc, iss)
    _sub(doc, f"Shareholding Pattern of our Company — Pre-{iss.offer_word} and Post-{iss.offer_word}")
    _shareholding_table(doc, iss)

    _sub(doc, "Details of Promoters' Contribution and Lock-in")
    lockin = "three years"
    para(doc, f"Pursuant to Regulations 236 and 238 of the SEBI ICDR Regulations, an aggregate of 20% of the "
              f"fully diluted post-{iss.offer_word} Equity Share capital of our Company held by our Promoters "
              f"shall be locked in for a period of {lockin} from the date of Allotment, and the Promoters' "
              f"shareholding in excess of 20% shall be locked in on a phased basis: 50% of such excess shall be "
              f"released after one year and the remaining 50% shall be released after two years from the date of Allotment. "
              f"The specific Equity Shares proposed to be locked in and the exact number will be finalised prior to filing of the "
              f"{iss.doc_name_final} with the RoC.")

    _pledged_shares(doc, iss)


def _pledged_shares(doc, iss: Issuer):
    """Encumbrance on Promoter/Promoter Group shareholding. Renders only when the issuer has
    actually addressed the question (the key is present, even as an empty list) — an absent
    key is a gap for CS-12 to flag, not a licence to assert 'none pledged' on the issuer's
    behalf."""
    cap = iss.capital
    if "pledgedShares" not in cap:
        return
    from .docx_helpers import _fill_cell
    _sub(doc, "Details of Shares Pledged by our Promoters and Promoter Group")
    pledges = cap.get("pledgedShares") or []
    if not pledges:
        para(doc, "As on the date of this " + iss.doc_name_final + ", none of the Equity Shares held by our "
                  "Promoters or Promoter Group are pledged or otherwise encumbered.", align="left")
        return
    headers = ["S. No.", "Name", "Equity Shares pledged", "Pledgee", "Date of pledge", "Status"]
    t = table(doc, headers, [], widths_in=[0.5, 2.0, 1.6, 2.0, 1.3, 1.1], size=BODY_PT - 1,
              align_cells=["center", "left"] + ["center"] * 4)
    for i, p in enumerate(pledges, 1):
        cells = t.add_row().cells
        vals = [f"{i}.", p.get("holderName", PLACEHOLDER), fmt_shares(p.get("sharesPledged")),
                p.get("pledgee", PLACEHOLDER),
                fmt_date_long(p.get("dateOfPledge")) if p.get("dateOfPledge") else PLACEHOLDER,
                (p.get("status") or PLACEHOLDER).capitalize()]
        for j, v in enumerate(vals):
            _fill_cell(cells[j], v, size=BODY_PT - 1, align="left" if j == 1 else "center")
    if any(p.get("purpose") for p in pledges):
        footnote(doc, "The purpose of each pledge is set out in “Our Promoters and Promoter Group”.",
                 italic=True)


def _shareholding_table(doc, iss: Issuer):
    from .docx_helpers import _fill_cell
    holders = iss.capital.get("holders") or []
    total = iss.capital.get("sharesOutstanding")
    headers = ["S. No.", "Name of the Shareholder",
               f"Pre-{iss.offer_word}: No. of Equity Shares", f"Pre-{iss.offer_word} (%)",
               f"Post-{iss.offer_word}: No. of Equity Shares*", "Post (%)*"]
    widths = [0.5, 2.4, 1.6, 1.1, 1.6, 0.9]
    t = table(doc, headers, [], widths_in=widths, size=BODY_PT - 1,
              align_cells=["center", "left"] + ["center"] * 4)
    for key, label in [("promoter", "Promoters"), ("promoter_group", "Promoter Group"),
                       ("public", "Public (Top 10 Shareholders)")]:
        grp = sorted([h for h in holders if h.get("category") == key], key=lambda h: -(h.get("shares") or 0))
        if key == "public":
            grp = grp[:10]
        if not grp:
            continue
        add_group_row(t, label)
        for i, h in enumerate(grp, 1):
            cells = t.add_row().cells
            sh = h.get("shares")
            vals = [f"{i}.", h.get("name", PLACEHOLDER), fmt_shares(sh),
                    fmt_pct(sh / total * 100) if (sh is not None and total) else PLACEHOLDER,
                    PLACEHOLDER, PLACEHOLDER]
            for j, v in enumerate(vals):
                _fill_cell(cells[j], v, size=BODY_PT - 1, align="left" if j == 1 else "center")
    footnote(doc, "* To be updated on finalisation of the Basis of Allotment.", italic=True)


# ==================================================================== SECTION IV

def _ch_objects(doc, iss: Issuer):
    _chapter(doc, iss, "Objects of the Offer", 9)
    w = iss.offer_word
    para(doc, f"Our Company proposes to utilise the Net Proceeds of the Fresh Issue towards the following "
              f"objects: (i) funding the objects set out below; and (ii) general corporate purposes "
              f"(collectively, the “Objects”). Our Company will not receive any proceeds from the Offer for "
              f"Sale." if iss.has_ofs else
              f"Our Company proposes to utilise the Net Proceeds of the Fresh Issue towards the objects set "
              f"out below.")
    from .docx_helpers import _fill_cell
    rows = []
    for i, ob in enumerate(iss.objects.get("items") or [], 1):
        rows.append([f"{i}.", ob.get("particulars", PLACEHOLDER), fmt_mn(ob.get("amountMn"))])
    t = table(doc, ["Sr. No.", "Particulars", "Estimated amount (₹ in million)"], [],
              widths_in=[0.6, CONTENT_W_IN - 2.6, 2.0], size=BODY_PT - 0.5)
    for r in rows:
        cells = t.add_row().cells
        for j, v in enumerate(r):
            _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="center" if j in (0, 2) else "left")
    cells = t.add_row().cells
    _fill_cell(cells[0], "", size=BODY_PT - 0.5)
    _fill_cell(cells[1], "Net Proceeds", bold=True, size=BODY_PT - 0.5, align="left")
    _fill_cell(cells[2], PLACEHOLDER, size=BODY_PT - 0.5, align="center")
    _objects_detail(doc, iss)
    _objects_schedule(doc, iss)
    _sub(doc, "Means of Finance")
    para(doc, f"The objects of the {w} are proposed to be entirely funded from the Net Proceeds. Accordingly, "
              f"our Company confirms that there is no requirement to make firm arrangements of finance under "
              f"Regulation 230(1)(e) of the SEBI ICDR Regulations through verifiable means towards at least "
              f"75% of the stated means of finance, excluding the amount to be raised through the Fresh Issue.")
    _sub(doc, "General Corporate Purposes")
    gcp_cap = ("15% of the Gross Proceeds or ₹ 100 million, whichever is lower" if iss.is_sme
               else "25% of the Gross Proceeds")
    para(doc, f"The amount to be utilised for general corporate purposes shall not exceed {gcp_cap}, in "
              f"compliance with the SEBI ICDR Regulations.")
    if iss.is_sme:
        para(doc, "Further, the amount deployed towards general corporate purposes together with any amount "
                  "deployed towards acquisitions or strategic investments for which the target remains "
                  "unidentified as on the date of this offer document shall not, in the aggregate, exceed 25% of "
                  "the Gross Proceeds, in compliance with the SEBI ICDR Regulations.")


    _sub(doc, f"Details of Fees Paid to the {iss.lm_title}")
    mb_fees = iss.objects.get("merchantBankerFees", {})
    if mb_fees:
        para(doc, (
            f"The total fees payable to the {iss.lm_title.lower()} in connection with this {iss.offer_word} "
            f"amount to ₹ {fmt_mn(mb_fees.get('totalFeeMn'))} million, comprising: "
            f"fixed fee of ₹ {fmt_mn(mb_fees.get('fixedFeeMn'))} million, "
            f"success fee of ₹ {fmt_mn(mb_fees.get('successFeeMn'))} million"
            f"{', and other fees of ₹ ' + fmt_mn(mb_fees.get('otherFeeMn')) + ' million' if mb_fees.get('otherFeeMn') else ''}. "
            f"{mb_fees.get('feeDescription', '')}"
        ))
    else:
        para(doc, f"The details of fees payable to the {iss.lm_title.lower()} are {PLACEHOLDER}.")

    _objects_standard_disclosures(doc, iss)
    _objects_expenses(doc, iss)
    _sub(doc, "Monitoring of Utilisation of Funds")
    para(doc, "The Audit Committee of our Company will monitor the utilisation of the Net Proceeds and our "
              "Company will disclose the utilisation of the Net Proceeds under a separate head in its balance "
              "sheet until such time as the Net Proceeds have been fully utilised.")


def _ch_basis_for_price(doc, iss: Issuer):
    _chapter(doc, iss, "Basis for Offer Price", 10)
    w = iss.offer_word
    para(doc, f"The {w} Price will be determined by our Company in consultation with the {iss.lm_abbrev} on "
              f"the basis of the assessment of market demand for the Equity Shares "
              + ("through the Book Building Process " if iss.is_book_built else "")
              + f"and on the basis of the qualitative and quantitative factors described below. The face value "
              f"of the Equity Shares is ₹ {iss.face_value} each and the {w} Price is ₹ {PLACEHOLDER} per Equity "
              f"Share, being {PLACEHOLDER} times the face value.")
    _sub(doc, "Qualitative Factors")
    for s in (iss.business.get("strengths") or []):
        _bullet(doc, s.get("text", PLACEHOLDER) if isinstance(s, dict) else s)
    _sub(doc, "Quantitative Factors")
    periods = iss.periods()
    fisc = [p for p in periods if p.get("kind") == "fiscal"]
    latest_fisc = fisc[0] if fisc else {}   # no full fiscal yet -> every fiscal figure renders [●]

    para(doc, "1. Basic and Diluted Earnings Per Share (“EPS”):", bold=True, align="left", space_before=4)
    headers = ["Particulars", "Basic EPS (₹)", "Diluted EPS (₹)", "Weight"]
    rows = []
    n = len(fisc)
    for i, p in enumerate(fisc):
        d = iss.derived(p)
        rows.append([_pshort(p), fmt_num(d.get("basicEps")), fmt_num(d.get("dilutedEps")), str(n - i)])
    wavg_basic = _weighted_avg(iss, lambda p: iss.derived(p).get("basicEps"))
    wavg_dil = _weighted_avg(iss, lambda p: iss.derived(p).get("dilutedEps"))
    rows.append([("Weighted Average", {"bold": True}), (fmt_num(wavg_basic), {"bold": True}),
                 (fmt_num(wavg_dil), {"bold": True}), ""])
    table(doc, headers, rows, widths_in=[3.2, 1.5, 1.5, 1.2], size=BODY_PT - 0.5,
          align_cells=["left", "center", "center", "center"])

    para(doc, f"2. Price/Earnings (“P/E”) ratio in relation to the {w} Price of ₹ {PLACEHOLDER}:", bold=True,
         align="left", space_before=4)
    para(doc, f"P/E ratio based on Basic EPS for the latest Fiscal ({_pshort(latest_fisc)}): {PLACEHOLDER}. "
              f"P/E ratio based on the Weighted Average EPS: {PLACEHOLDER}. The industry P/E ratio is "
              f"{PLACEHOLDER} (to be updated). For details of comparison with listed peers, see below.")

    para(doc, "3. Return on Net Worth (“RoNW”):", bold=True, align="left", space_before=4)
    rows = []
    for i, p in enumerate(fisc):
        rows.append([_pshort(p), fmt_pct(iss.derived(p).get("ronwPct")), str(n - i)])
    wavg_ronw = _weighted_avg(iss, lambda p: iss.derived(p).get("ronwPct"))
    rows.append([("Weighted Average", {"bold": True}), (fmt_pct(wavg_ronw), {"bold": True}), ""])
    table(doc, ["Particulars", "RoNW (%)", "Weight"], rows, widths_in=[3.6, 2.0, 1.2],
          size=BODY_PT - 0.5, align_cells=["left", "center", "center"])

    para(doc, "4. Net Asset Value (“NAV”) per Equity Share:", bold=True, align="left", space_before=4)
    d0 = iss.derived(latest_fisc)             # latest full fiscal (annual figures for peer comparison)
    latest = iss.latest_period()              # most recent period overall (a stub, if one exists)
    dL = iss.derived(latest)                  # NAV is point-in-time → use the latest available period
    para(doc, f"NAV per Equity Share as at {fmt_date_long(latest.get('endDate'))}: ₹ {fmt_num(dL.get('navPerShare'))}. "
              f"NAV per Equity Share after the {w}: ₹ {PLACEHOLDER}. {w} Price: ₹ {PLACEHOLDER}.")

    _sub(doc, "5. Comparison with Listed Industry Peers")
    peers = iss.industry.get("peerCompanies") or []
    from .docx_helpers import _fill_cell
    t = table(doc, ["Name of the Company", "Face Value (₹)", "P/E", "RoNW (%)", "NAV (₹)", "Revenue (₹ mn)"], [],
              widths_in=[2.8, 1.0, 0.9, 1.1, 1.0, 1.4], size=BODY_PT - 0.5)
    cells = t.add_row().cells
    ours = [f"{iss.identity.get('legalName', PLACEHOLDER)} (our Company)", iss.face_value, PLACEHOLDER,
            fmt_pct(d0.get("ronwPct")), fmt_num(dL.get("navPerShare")),
            fmt_mn(latest_fisc.get("revenueFromOperationsMn"))]
    for j, v in enumerate(ours):
        _fill_cell(cells[j], v, bold=(j == 0), size=BODY_PT - 0.5, align="left" if j == 0 else "center")
    for pc in peers:
        cells = t.add_row().cells
        for j, v in enumerate([pc.get("name", PLACEHOLDER), iss.face_value, fmt_num(pc.get("peRatio")),
                               PLACEHOLDER, PLACEHOLDER, PLACEHOLDER]):
            _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center")
    footnote(doc, "Peer P/E, RoNW and NAV to be updated based on the latest audited financials of the peers "
                  f"and the {iss.offer_word} Price. Peers have been selected on the basis of comparability of business.", italic=True)
    _sub(doc, f"6. The {w} Price")
    para(doc, f"The {w} Price of ₹ {PLACEHOLDER} has been determined by our Company in consultation with the "
              f"{iss.lm_abbrev}, and is justified based on the above qualitative and quantitative factors. For "
              f"our key performance indicators considered in determining the {w} Price, see “Other Financial "
              f"Information — Key Performance Indicators”.")


def _weighted_avg(iss: Issuer, metric):
    fisc = [p for p in iss.periods() if p.get("kind") == "fiscal"]
    n = len(fisc)
    num, den = 0.0, 0
    for i, p in enumerate(fisc):
        v = metric(p)
        if v is None:
            return None
        w = n - i
        num += v * w
        den += w
    return round(num / den, 2) if den else None


def _ch_tax_benefits(doc, iss: Issuer):
    _chapter(doc, iss, "Statement of Special Tax Benefits", 11)
    for p in pbp.special_tax_benefits(iss):
        para(doc, p)


# ==================================================================== SECTION V

def _ch_industry(doc, iss: Issuer, ctx: dict):
    _chapter(doc, iss, "Industry Overview", 12)
    ind = iss.industry
    para(doc, f"(Source: {ind.get('reportSource', PLACEHOLDER)} prepared by "
              f"{ind.get('reportProvider', PLACEHOLDER)})", italic=True, size=BODY_PT - 0.5)
    para(doc, f"The information in this section is derived from "
              f"{ind.get('reportSource', PLACEHOLDER)}, a report commissioned and paid for by our "
              f"Company for the purposes of the {iss.offer_word}. Neither our Company nor the "
              f"{iss.lm_title} has independently verified that information, and it should not be "
              f"relied upon as independent advice. See “Risk Factors”.")
    # The commissioned report's own text is quoted source material and always renders verbatim —
    # it is deliberately kept outside the AI numeric audit, whose job is to police figures the
    # drafter produced, not figures the report supplied.
    for p in ind.get("summaryParagraphs", []):
        para(doc, p)
    # 26-66 exhibits in the reference filings. They arrive with the commissioned
    # report, so the frame names the research agency rather than the Company.
    _asset_block(doc, iss, "chart.industry", width_in=4.6)
    narr = (ctx or {}).get("narr")
    if (ctx or {}).get("ai") and narr and len(narr.get("sections") or []) > 2:
        io_sec = narr["sections"][2]
        _sub(doc, "Our Position within the Industry")
        for p in io_sec["paragraphs"]:
            para(doc, p["text"] if isinstance(p, dict) else str(p))
        _audit_note(doc, io_sec)


def _ch_business(doc, iss: Issuer, ctx: dict):
    _chapter(doc, iss, "Our Business", 13)
    b = iss.business
    _sub(doc, "Overview")
    if ctx.get("ai") and ctx.get("narr"):
        bo = ctx["narr"]["sections"][0]
        for p in bo["paragraphs"]:
            para(doc, p["text"])
        _audit_note(doc, bo)
    else:
        para(doc, b.get("overview", PLACEHOLDER))
    _asset_block(doc, iss, "photo.product", width_in=4.2)
    _sub(doc, "Our Competitive Strengths")
    for s in (b.get("strengths") or []):
        _bullet(doc, s.get("text", PLACEHOLDER) if isinstance(s, dict) else s)
    _sub(doc, "Our Strategies")
    for s in (b.get("strategies") or []):
        _bullet(doc, s.get("text", PLACEHOLDER) if isinstance(s, dict) else s)
    _sub(doc, "Our Manufacturing Facilities")
    _asset_block(doc, iss, "photo.facility", width_in=4.2)
    _asset_block(doc, iss, "map.facilities", width_in=4.2)
    _sub(doc, "Our Manufacturing Process")
    _asset_block(doc, iss, "diagram.process", width_in=4.6)
    _sub(doc, "Our Products and Verticals")
    for v in (b.get("verticals") or []):
        if v.get("description"):
            para(doc, f"{v.get('name', PLACEHOLDER)}: {v['description']}")
    _sub(doc, "Manufacturing and Other Facilities")
    for f in (b.get("facilities") or []):
        para(doc, f"• {f.get('kind', 'Facility').title()} ({f.get('tenure', '')}) at {f.get('location', PLACEHOLDER)}"
                  f"{('; ' + f['detail']) if f.get('detail') else ''}.", align="left", space_after=1)
    emp = b.get("employees") or {}
    if emp:
        latest = iss.latest_period().get("periodId")
        _sub(doc, "Human Resources")
        para(doc, f"As on {fmt_date_long(iss.latest_period().get('endDate'))}, we had "
                  f"{fmt_shares(emp.get(latest))} employees.")
        
    epf_esic = b.get("epfEsicDetails") or {}
    if epf_esic.get("epfMonthlyData") or epf_esic.get("esicMonthlyData"):
        _sub(doc, "Details of Contributions to the Employees' Provident Fund (EPF) and the Employees' State "
                  "Insurance Corporation (ESIC)")
        from .docx_helpers import _fill_cell
        if epf_esic.get("epfMonthlyData"):
            _sub(doc, "EPF Details")
            t = table(doc, ["Month", "No. of Employees Registered", "Total Amount Deposited (₹)", "Delay (days)"], [], widths_in=[1.8, 1.8, 1.8, CONTENT_W_IN - 5.4], size=BODY_PT - 0.5)
            for r in epf_esic["epfMonthlyData"]:
                cells = t.add_row().cells
                vals = [r.get("month", PLACEHOLDER), fmt_num(r.get("employeesRegistered")), fmt_num(r.get("amountDepositedRs")), fmt_num(r.get("delayInDays"))]
                for j, v in enumerate(vals):
                    _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center")
        if epf_esic.get("esicMonthlyData"):
            _sub(doc, "ESIC Details")
            t = table(doc, ["Month", "No. of Employees Registered", "Total Amount Deposited (₹)", "Delay (days)"], [], widths_in=[1.8, 1.8, 1.8, CONTENT_W_IN - 5.4], size=BODY_PT - 0.5)
            for r in epf_esic["esicMonthlyData"]:
                cells = t.add_row().cells
                vals = [r.get("month", PLACEHOLDER), fmt_num(r.get("employeesRegistered")), fmt_num(r.get("amountDepositedRs")), fmt_num(r.get("delayInDays"))]
                for j, v in enumerate(vals):
                    _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center")


def _ch_key_regulations(doc, iss: Issuer):
    _chapter(doc, iss, "Key Regulations and Policies", 14)
    supplied = iss.legal.get("keyRegulations") or []
    if supplied:
        para(doc, f"The following is an overview of the material laws, regulations and policies "
                  f"applicable to our business. The description is indicative and is not exhaustive, "
                  f"and is based on the law in force as at the date of the {iss.doc_name}.")
        for r in supplied:
            _sub(doc, r.get("name", PLACEHOLDER))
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
    _chapter(doc, iss, "History and Certain Corporate Matters", 15)
    idn = iss.identity
    _sub(doc, "Brief History of our Company")
    para(doc, f"Our Company was incorporated as "
              f"{(idn.get('formerNames') or [{}])[0].get('name', idn.get('legalName', PLACEHOLDER))} on "
              f"{fmt_date_long(idn.get('incorporationDate'))}, under the Companies Act, at "
              f"{idn.get('rocOffice', PLACEHOLDER)}. The Corporate Identity Number of our Company is "
              f"{idn.get('cin', PLACEHOLDER)}.")
    fns = idn.get("formerNames") or []
    if fns or idn.get("conversionToPublicDate"):
        _sub(doc, "Changes in the Name of our Company")
        for fn in fns:
            para(doc, f"• On {fmt_date_long(fn.get('changedOn'))}: {fn.get('reason', 'Change of name')} "
                      f"(from “{fn.get('name')}”).", align="left", space_after=1)
    _sub(doc, "Main Objects")
    para(doc, "The main objects of our Company, as set out in our Memorandum of Association, enable us to "
              "carry on our current business. For details, see our Memorandum of Association filed as a "
              "material document for inspection.")
    subs = iss.people.get("subsidiaries") or []
    prior_type = iss.identity.get("priorEntityType")
    if prior_type and prior_type != "none":
        _sub(doc, "Conversion from a Prior Entity")
        conv_date = iss.identity.get("conversionFromPriorEntityDate")
        # State the facts and the applicable test; whether the test is met is a finding of the diligence
        # report (EL-10), not something this document may assert on the issuer's behalf.
        para(doc, f"Our Company was originally constituted as a {prior_type} and was converted into a company "
                  f"on {fmt_date_long(conv_date)}. Under Regulation 229(4) of the SEBI ICDR Regulations, an "
                  f"issuer converted from a proprietorship, partnership or limited liability partnership must "
                  f"have completed at least one full financial year as a company before filing the draft offer "
                  f"document, and the operational track record of the prior entity may be taken into account "
                  f"for the purposes of the track-record requirement.")
    _sub(doc, "Subsidiaries")
    para(doc, f"As on the date of this offer document, our Company has "
              f"{('the following ' + str(len(subs)) + ' subsidiaries.') if subs else 'no subsidiaries.'}")


def _ch_management(doc, iss: Issuer):
    _chapter(doc, iss, "Our Management", 16)
    _sub(doc, "Board of Directors")
    from .docx_helpers import _fill_cell
    t = table(doc, ["S. No.", "Name, Designation and DIN", "Age", "Other Directorships"], [],
              widths_in=[0.5, 4.2, 0.7, 1.8], size=BODY_PT - 0.5)
    for i, d in enumerate(iss.people.get("directors") or [], 1):
        cells = t.add_row().cells
        info = (f"{d.get('name', PLACEHOLDER)}\n{d.get('designation', PLACEHOLDER)}\n"
                f"DIN: {d.get('din', PLACEHOLDER)}")
        for j, v in enumerate([f"{i}.", info, PLACEHOLDER, PLACEHOLDER]):
            _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="center" if j in (0, 2) else "left")
    _asset_block(doc, iss, "photo.directors", width_in=1.3)
    _director_bios(doc, iss)
    _director_remuneration(doc, iss)
    _sub(doc, "Organisation Structure")
    _asset_block(doc, iss, "diagram.orgchart", width_in=4.6)
    _sub(doc, "Corporate Governance")
    para(doc, "Our Company is in compliance with the corporate governance requirements, including with "
              "respect to the composition of the Board of Directors and the constitution of the Audit "
              "Committee, the Nomination and Remuneration Committee and the Stakeholders' Relationship "
              "Committee, as applicable under the Companies Act, 2013 and the SEBI Listing Regulations.")
    _board_committees(doc, iss)
    _sub(doc, "Key Managerial Personnel and Senior Management")
    kmp = (iss.people.get("kmp") or []) + (iss.people.get("seniorManagement") or [])
    for k in kmp:
        para(doc, f"• {k.get('name', PLACEHOLDER)}, {k.get('designation', PLACEHOLDER)}.",
             align="left", space_after=1)


def _ch_promoters(doc, iss: Issuer):
    _chapter(doc, iss, "Our Promoters and Promoter Group", 17)
    para(doc, f"The Promoter{'s' if len(iss.promoter_names) > 1 else ''} of our Company "
              f"{'are' if len(iss.promoter_names) > 1 else 'is'} "
              f"{join_names(iss.promoter_names) or PLACEHOLDER}.")
    _asset_block(doc, iss, "photo.promoters", width_in=1.3)
    for p in (iss.people.get("promoters") or []):
        _sub(doc, p.get("name", PLACEHOLDER))
        bio = p.get("bio")
        if not bio:
            desigs = p.get("designations") or []
            bio = (f"{p.get('name', PLACEHOLDER)} is one of our Promoters"
                   + (f" and the {join_names(desigs)} of our Company." if desigs else ".")
                   + (f" {p.get('pronoun', 'He')} has over {int(p['experienceYears'])} years of experience in "
                      f"{p.get('experienceDomain', 'the industry')}." if p.get("experienceYears") else ""))
        para(doc, bio)
    _sub(doc, "Interests of Promoters")
    para(doc, "Our Promoters are interested in our Company to the extent of their shareholding and any "
              "dividends, distributions or other benefits in respect thereof, and to the extent of their "
              "role in the promotion of our Company. For details, see “Capital Structure”.")


def _ch_group_companies(doc, iss: Issuer):
    _chapter(doc, iss, "Our Group Companies", 18)
    gc = iss.people.get("groupCompanies") or []
    if not gc:
        para(doc, "As on the date of this offer document, our Company does not have any group companies.")
        return
    para(doc, "The following are our group companies, identified in accordance with the applicable "
              "accounting standards and our materiality policy:")
    for g in gc:
        para(doc, f"• {g.get('name', PLACEHOLDER)}.", align="left", space_after=1)
    para(doc, "There are no outstanding litigation proceedings involving our Group Companies which may have "
              "a material impact on our Company, and none of our Group Companies has any business or other "
              "interest in our Company, except as disclosed in “Restated Financial Information — Related "
              "Party Transactions”.")


def _ch_dividend(doc, iss: Issuer):
    _chapter(doc, iss, "Dividend Policy", 19)
    para(doc, "The declaration and payment of dividends, if any, will be recommended by our Board of "
              "Directors and approved by our shareholders, at their discretion, subject to the provisions of "
              "the Articles of Association and applicable law, including the Companies Act, 2013. Our Company "
              "has adopted a formal dividend distribution policy in accordance with the SEBI Listing "
              "Regulations. The amount of future dividend payments, if any, will depend on our profits, "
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
    headers = ["Particulars (₹ in million, unless stated)"] + [_pshort(p) for p in periods]
    rows = [[lbl] + [fn(p, iss.derived(p)) for p in periods] for lbl, fn in rows_spec]
    n = len(headers)
    table(doc, headers, rows, widths_in=[2.8] + [(CONTENT_W_IN - 2.8) / max(n - 1, 1)] * (n - 1),
          size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * (n - 1))


INDENT_PREFIX = ("", "    ", "        ")


def _schedule(doc, sched: dict, iss: Issuer):
    """Render one restated statement or note: particulars × period columns.

    Values are looked up by periodId, so a schedule need not carry every period — a missing
    cell renders ``[●]`` exactly as a price-dependent value does, never as a zero.
    """
    periods = iss.periods()
    note = sched.get("note")
    _sub(doc, f"Annexure {note} — {sched['title']}" if note else sched["title"])
    unit = sched.get("unit") or "₹ mn"
    para(doc, f"({unit}, unless otherwise stated)", italic=True, align="right", size=SMALL_PT + 0.5,
         space_after=1)
    headers = ["Particulars"] + [_pshort(p) for p in periods]
    rows = []
    for r in (sched.get("rows") or []):
        vals = r.get("values") or {}
        indent = max(0, min(2, int(r.get("indent") or 0)))
        cells = [INDENT_PREFIX[indent] + str(r.get("particulars", ""))]
        for p in periods:
            v = vals.get(p.get("periodId"))
            cells.append(fmt_mn(v) if isinstance(v, (int, float)) else (str(v) if v else PLACEHOLDER))
        if r.get("emphasis"):
            cells = [(c, {"bold": True}) for c in cells]
        rows.append(cells)
    n = len(headers)
    table(doc, headers, rows, widths_in=[2.9] + [(CONTENT_W_IN - 2.9) / max(n - 1, 1)] * (n - 1),
          size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * (n - 1))
    for fn in (sched.get("footnotes") or []):
        footnote(doc, fn)


def _ch_restated_financials(doc, iss: Issuer):
    _chapter(doc, iss, "Restated Financial Information", 20)
    basis = "Consolidated " if iss.financials.get("basis") == "consolidated" else ""
    para(doc, f"The Restated {basis}Financial Information of our Company as at and for "
              + _periods_phrase(iss.periods()) + f", together with the examination report of the Statutory "
              f"Auditor thereon, is set out in this section. The summary of the Restated {basis}Financial "
              f"Information is presented below; the complete Restated Financial Information, including the "
              f"statement of assets and liabilities, the statement of profit and loss, the statement of cash "
              f"flows, the statement of changes in equity and the accompanying notes, is annexed to this "
              f"offer document.")
    para(doc, "(₹ in million, unless otherwise stated)", italic=True, align="right", size=SMALL_PT + 0.5)
    _fin_summary_table(doc, iss)
    aq = iss.financials.get("auditorQualifications") or {"status": "none"}
    para(doc, ("There are no audit qualifications, reservations, adverse remarks or emphasis of matter which "
               "have not been given effect to in the Restated Financial Information."
               if aq.get("status") == "none" else
               f"Except as stated in {aq.get('detail', PLACEHOLDER)}, there are no audit qualifications which "
               f"have not been given effect to in the Restated Financial Information."), space_before=3)

    # The restated primary statements and their notes, where supplied. These are the bulk of a real
    # offer document; each renders from data, so nothing here is drafted or inferred.
    stmts = iss.financials.get("statements") or {}
    for key, label in (("balanceSheet", "Restated Statement of Assets and Liabilities"),
                       ("profitAndLoss", "Restated Statement of Profit and Loss"),
                       ("cashFlow", "Restated Statement of Cash Flows")):
        sched = stmts.get(key)
        if sched and sched.get("rows"):
            page_break(doc)
            sched = {**sched, "title": sched.get("title") or label}
            _schedule(doc, sched, iss)

    annexures = iss.financials.get("annexures") or []
    if annexures:
        page_break(doc)
        _sub(doc, "Notes to the Restated Financial Information")
        para(doc, f"The notes below form an integral part of the Restated Financial Information and have been "
                  f"examined by our Statutory Auditor. Where a note is not applicable to a period, the "
                  f"corresponding cell is shown as {PLACEHOLDER}.")
        for i, sched in enumerate(annexures):
            if i:
                para(doc, "", space_after=2)
            _schedule(doc, sched, iss)


def _ch_other_financial(doc, iss: Issuer):
    _chapter(doc, iss, "Other Financial Information", 21)
    _sub(doc, "Accounting Ratios")
    periods = iss.periods()
    rows_spec = [
        ("Basic EPS (₹)", lambda d, p: fmt_num(d.get("basicEps"))),
        ("Diluted EPS (₹)", lambda d, p: fmt_num(d.get("dilutedEps"))),
        ("Return on Net Worth (%)", lambda d, p: fmt_num(d.get("ronwPct"))),
        ("Net Asset Value per Equity Share (₹)", lambda d, p: fmt_num(d.get("navPerShare"))),
        ("EBITDA (₹ in million)", lambda d, p: fmt_mn(d.get("ebitdaMn"))),
        ("EBITDA Margin (%)", lambda d, p: fmt_num(d.get("ebitdaMarginPct"))),
    ]
    headers = ["Particulars"] + [_pshort(p) for p in periods]
    rows = [[lbl] + [fn(iss.derived(p), p) for p in periods] for lbl, fn in rows_spec]
    n = len(headers)
    table(doc, headers, rows, widths_in=[2.8] + [(CONTENT_W_IN - 2.8) / max(n - 1, 1)] * (n - 1),
          size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * (n - 1))
    kpis = iss.financials.get("kpis") or []
    if kpis:
        _sub(doc, "Key Performance Indicators")
        headers = ["KPI", "Unit"] + [_pshort(p) for p in periods]
        rows = [[k.get("name", PLACEHOLDER), k.get("unit", "")]
                + [fmt_num((k.get("byPeriod") or {}).get(p.get("periodId"))) for p in periods]
                for k in kpis]
        n = len(headers)
        table(doc, headers, rows, widths_in=[2.6, 0.9] + [(CONTENT_W_IN - 3.5) / max(n - 2, 1)] * (n - 2),
              size=BODY_PT - 0.5, align_cells=["left", "center"] + ["center"] * (n - 2))
    _sub(doc, "Related Party Transactions and Contingent Liabilities")
    para(doc, "For details of related party transactions and contingent liabilities, see the notes to the "
              "Restated Financial Information annexed to this offer document.")


def _ch_mdna(doc, iss: Issuer):
    _chapter(doc, iss, "Management's Discussion and Analysis of Financial Position and Results of Operations", 22)
    para(doc, "The following discussion of our financial position and results of operations should be read "
              "together with the Restated Financial Information. This discussion contains forward-looking "
              "statements that involve risks and uncertainties, and reflects our current view with respect to "
              "future events and financial performance.")
    _sub(doc, "Significant Factors Affecting our Results of Operations")
    for f in (iss.financials.get("mdnaFactors") or
              ["general economic conditions in India and the sectors we serve",
               "the prices of our principal raw materials and our ability to pass on price increases",
               "our ability to retain existing customers and add new customers",
               "capacity utilisation and operating efficiencies at our facilities",
               "changes in the regulatory and taxation regime applicable to us"]):
        _bullet(doc, f)
    _sub(doc, "Results of Operations")
    fisc = [p for p in iss.periods() if p.get("kind") == "fiscal"]
    for cur, prev in zip(fisc, fisc[1:]):
        para(doc, _mdna_compare(iss, cur, prev), space_after=3)
    _mdna_discussion(doc, iss)
    _sub(doc, "Summary Comparison")
    headers = ["Particulars (₹ in million)"] + [_pshort(p) for p in fisc]
    metrics = [("Revenue from operations", "revenueFromOperationsMn"),
               ("EBITDA", None), ("Profit for the year", "patMn")]
    rows = []
    for lbl, key in metrics:
        row = [lbl]
        for p in fisc:
            row.append(fmt_mn(iss.derived(p).get("ebitdaMn")) if key is None else fmt_mn(p.get(key)))
        rows.append(row)
    n = len(headers)
    table(doc, headers, rows, widths_in=[3.0] + [(CONTENT_W_IN - 3.0) / max(n - 1, 1)] * (n - 1),
          size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * (n - 1))
    _sub(doc, "Liquidity and Capital Resources")
    latest = fisc[0] if fisc else {}
    para(doc, f"Our primary sources of liquidity are cash flows from operating activities, borrowings and the "
              f"proceeds of equity issuances. For {_pshort(latest)}, our net cash generated from operating "
              f"activities was ₹ {fmt_mn(latest.get('cashFlowOperatingMn'))} million, net cash used in "
              f"investing activities was ₹ {fmt_mn(latest.get('cashFlowInvestingMn'))} million, and net cash "
              f"from financing activities was ₹ {fmt_mn(latest.get('cashFlowFinancingMn'))} million.")
    _sub(doc, "Capital Expenditure")
    para(doc, "Our historical capital expenditure has primarily been towards the acquisition of plant and "
              "machinery and the expansion of our facilities. We expect our capital expenditure to increase "
              "in line with the objects of the Offer. For details, see “Objects of the Offer”.")


def _mdna_compare(iss: Issuer, cur: dict, prev: dict) -> str:
    def chg(a, b):
        if a is None or b is None or b == 0:
            return None
        return (a - b) / abs(b) * 100
    dc, dp = iss.derived(cur), iss.derived(prev)
    rev_c, rev_p = cur.get("revenueFromOperationsMn"), prev.get("revenueFromOperationsMn")
    pat_c, pat_p = cur.get("patMn"), prev.get("patMn")
    eb_c, eb_p = dc.get("ebitdaMn"), dp.get("ebitdaMn")
    rc = chg(rev_c, rev_p)
    pc = chg(pat_c, pat_p)

    def dir_word(x):
        return "increased" if (x is not None and x >= 0) else "decreased"
    parts = [f"{_pshort(cur)} compared to {_pshort(prev)}:"]
    if rc is not None:
        parts.append(f"Revenue from operations {dir_word(rc)} by {fmt_pct(abs(rc))} to "
                     f"₹ {fmt_mn(rev_c)} million in {_pshort(cur)} from ₹ {fmt_mn(rev_p)} million in "
                     f"{_pshort(prev)}, primarily on account of higher sales volumes and the expansion of our "
                     f"operations.")
    if pc is not None:
        parts.append(f"Profit for the year {dir_word(pc)} by {fmt_pct(abs(pc))} to ₹ {fmt_mn(pat_c)} million "
                     f"from ₹ {fmt_mn(pat_p)} million.")
    if eb_c is not None and eb_p is not None:
        parts.append(f"EBITDA was ₹ {fmt_mn(eb_c)} million (EBITDA margin of "
                     f"{fmt_pct(dc.get('ebitdaMarginPct'))}), compared to ₹ {fmt_mn(eb_p)} million "
                     f"(margin of {fmt_pct(dp.get('ebitdaMarginPct'))}) in the previous Fiscal.")
    return " ".join(parts)


def _ch_capitalisation(doc, iss: Issuer):
    _chapter(doc, iss, "Capitalisation Statement", 23)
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
    t = table(doc, ["Particulars (₹ in million)", f"Pre-{iss.offer_word} (as at {_pshort(latest)})",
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
    _chapter(doc, iss, "Financial Indebtedness", 24)
    latest = iss.latest_period()
    para(doc, f"As at {fmt_date_long(latest.get('endDate'))}, our total borrowings (comprising non-current and "
              f"current borrowings) were ₹ {fmt_mn(latest.get('totalBorrowingsMn'))} million, as per the "
              f"Restated Financial Information. Our financing arrangements contain customary covenants, "
              f"including restrictions that require us to obtain the consent of our lenders for certain "
              f"corporate actions. For further details of our financing arrangements, see the notes to the "
              f"Restated Financial Information.")


# ==================================================================== SECTION VII

def _ch_litigation(doc, iss: Issuer):
    _chapter(doc, iss, "Outstanding Litigation and Material Developments", 25)
    para(doc, f"A summary of outstanding litigation proceedings involving our Company, Directors, Promoters "
              f"and Key Managerial Personnel as on the date of the {iss.doc_name}, determined in accordance "
              f"with the SEBI ICDR Regulations and our Materiality Policy, is set out below.")
    lits = iss.legal.get("litigation") or []

    def count(entity, direction):
        return sum(l["count"] for l in lits if l.get("entityClass") == entity and l.get("direction") == direction
                   and isinstance(l.get("count"), int))

    def amt(entity):
        vals = [l.get("amountMn") for l in lits if l.get("entityClass") == entity]
        nums = [v for v in vals if isinstance(v, (int, float))]
        return fmt_mn(sum(nums)) if nums else "Nil"

    from .docx_helpers import _fill_cell
    t = table(doc, ["Nature of proceedings", "By our Company", "Against our Company",
                    "Aggregate amount involved (₹ in million)*"], [],
              widths_in=[3.0, 1.5, 1.6, 1.3], size=BODY_PT - 0.5)
    for entity, label in [("company", "Company"), ("directors", "Directors"),
                          ("promoters", "Promoters"), ("kmp", "Key Managerial Personnel")]:
        cells = t.add_row().cells
        vals = [label, str(count(entity, "by")), str(count(entity, "against")), amt(entity)]
        for j, v in enumerate(vals):
            _fill_cell(cells[j], v, bold=(j == 0), size=BODY_PT - 0.5, align="left" if j == 0 else "center")
    footnote(doc, "* To the extent quantifiable. For details of each proceeding, see the detailed disclosures "
                  "in this section.", italic=True)
    _litigation_detail(doc, iss)
    para(doc, "There are no material developments since the date of the last balance sheet included in the "
              "Restated Financial Information which are likely to materially and adversely affect the trading "
              "or profitability of our Company, or the value of our assets or our ability to pay our "
              "liabilities, other than as disclosed in this offer document.", space_before=3)


def _ch_approvals(doc, iss: Issuer):
    _chapter(doc, iss, "Government and Other Approvals", 26)
    para(doc, "Our Company has obtained the necessary consents, licences, permissions, registrations and "
              "approvals from the relevant governmental and statutory authorities that are material for "
              "carrying on our business. The following is an indicative list of material approvals:")
    _approvals_tables(doc, iss)
    para(doc, "Certain approvals may have expired in the ordinary course and our Company has either made, or "
              "is in the process of making, applications for their renewal.", space_before=3)


def _ch_regulatory_disclosures(doc, iss: Issuer):
    _chapter(doc, iss, "Other Regulatory and Statutory Disclosures", 27)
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
    _chapter(doc, iss, "Terms of the Offer", 28)
    for sub, paras in pbp.terms_of_offer(iss):
        _sub(doc, sub)
        for p in paras:
            para(doc, p)


def _ch_offer_structure(doc, iss: Issuer):
    _chapter(doc, iss, "Offer Structure", 29)
    w = iss.offer_word
    cat, _ = pbp.individual_category(iss)
    if iss.is_book_built:
        from .docx_helpers import _fill_cell
        t = table(doc, ["Particulars", "QIBs", "Non-Institutional Investors", cat], [],
                  widths_in=[1.9, 1.7, 1.9, 1.9], size=BODY_PT - 0.5)
        rows = [
            ["Number of Equity Shares available for allocation*", "Not more than " + PLACEHOLDER,
             "Not less than " + PLACEHOLDER, "Not less than " + PLACEHOLDER],
            ["Percentage of Net " + w + " available for allocation", "Not more than 50%",
             "Not less than 15%", "Not less than 35%"],
            ["Mode of Bidding", "ASBA (mandatory)", "ASBA (mandatory)", "ASBA including UPI"],
        ]
        if iss.is_sme:
            rows.append(["Minimum Bid", "Such number of Equity Shares exceeding two Lots",
                         "Such number of Equity Shares exceeding two Lots", "Two Lots"])
        for r in rows:
            cells = t.add_row().cells
            for j, v in enumerate(r):
                _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center")
        footnote(doc, f"* Subject to valid Bids being received at or above the {iss.offer_word} Price. Allocation to all "
                      "categories shall be made in accordance with the SEBI ICDR Regulations.", italic=True)
        if iss.is_sme:
            footnote(doc, "Bids at the Cut-off Price are not available to any category, and a Bid once "
                          "submitted may not be modified or cancelled. See “Offer Procedure”.", italic=True)
    else:
        para(doc, f"This being a Fixed Price {w}, allocation in the net {w} to the public category shall be "
                  f"made in accordance with Regulation 253 of the SEBI ICDR Regulations. At least 50% of the "
                  f"net {w} shall be available for allocation to {cat} and the remainder to other investors.")
    if iss.is_sme and iss.intermediaries.get("marketMaker"):
        _sub(doc, "Market Making")
        para(doc, f"The Equity Shares of our Company are proposed to be listed on {pbp._exchange_short(iss)}, "
                  f"with market making by {iss.intermediaries['marketMaker'].get('name', PLACEHOLDER)} for a "
                  f"minimum period of three years from the date of listing, in accordance with the SEBI ICDR "
                  f"Regulations and the SME platform requirements.")


def _ch_offer_procedure(doc, iss: Issuer):
    _chapter(doc, iss, "Offer Procedure", 30)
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
            _sub(doc, f"Article {num} — {a.get('heading', PLACEHOLDER)}" if num
                 else a.get("heading", PLACEHOLDER))
            para(doc, a.get("text", PLACEHOLDER))
        return
    intro, arts = pbp.articles_of_association(iss)
    para(doc, intro)
    footnote(doc, "The following is a summary. Provide legal.articlesProvisions to reproduce the "
                  "articles as adopted, which is what a filing carries.", italic=True)
    for name, desc in arts:
        _sub(doc, name)
        para(doc, desc)


# ==================================================================== SECTION X

def _ch_material_contracts(doc, iss: Issuer):
    _chapter(doc, iss, "Material Contracts and Documents for Inspection", 32)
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
    _chapter(doc, iss, "Declaration", 33)
    for p in pbp.declaration(iss):
        para(doc, p)
    _declaration_table(doc, iss)


#: Matches "Chief Financial Officer" or a bare "CFO" in a KMP's free-text designation.
#: people.kmp has no dedicated CFO flag (schema.json:340 — just {name, designation}),
#: so this is the only way to single one out for the reference's CFO+CS signature group.
_CFO_RE = re.compile(r"chief financial officer|\bcfo\b", re.IGNORECASE)


def _declaration_table(doc, iss: Issuer):
    """The reference's own signature convention: 'Sd/-', a blank line, the signatory's
    '(Name)', designation, and DIN or membership number — never a scanned signature
    image. Grouped exactly as the reference groups it: the Board of Directors in one
    bordered block, the CFO and Company Secretary in a second."""
    directors = [(d.get("name", PLACEHOLDER), d.get("designation", PLACEHOLDER), d.get("din"))
                 for d in (iss.people.get("directors") or [])]
    cfo = next((k for k in (iss.people.get("kmp") or [])
                if _CFO_RE.search(k.get("designation", ""))), None)
    cs = iss.identity.get("complianceOfficer") or {}
    if not directors and not cfo and not cs.get("name"):
        para(doc, f"The signatories to this declaration are {PLACEHOLDER}.")
        return

    def block(nm: str, desig: str, extra: str | None = None) -> str:
        lines = ["Sd/-", "____________________________", f"({nm})", desig]
        if extra:
            lines.append(extra)
        return "\n".join(lines)

    if directors:
        title_bar(doc, "Signed by the Board of Directors of our Company")
        pairs = [directors[i:i + 2] for i in range(0, len(directors), 2)]
        rows = []
        for pair in pairs:
            row = [block(nm, desig, f"DIN: {din}" if din else None) for nm, desig, din in pair]
            if len(pair) == 1:
                row.append("")
            rows.append(row)
        table(doc, [], rows, widths_in=[CONTENT_W_IN / 2, CONTENT_W_IN / 2])
        para(doc, "", space_after=4)

    if cfo or cs.get("name"):
        title_bar(doc, "Signed by the Chief Financial Officer and Company Secretary "
                       "& Compliance Officer of our Company")
        cfo_cell = (block(cfo.get("name", PLACEHOLDER), cfo.get("designation", "Chief Financial Officer"))
                    if cfo else "")
        cs_extra = f"Membership No. {cs['membershipNumber']}" if cs.get("membershipNumber") else None
        cs_cell = (block(cs.get("name", PLACEHOLDER),
                         cs.get("designation", "Company Secretary and Compliance Officer"), cs_extra)
                   if cs.get("name") else "")
        table(doc, [], [[cfo_cell, cs_cell]], widths_in=[CONTENT_W_IN / 2, CONTENT_W_IN / 2])
        para(doc, "", space_after=4)

    city = (iss.identity.get("registeredOffice") or {}).get("city", PLACEHOLDER)
    para(doc, f"Date: {pbp._draft(iss)}", bold=True, align="left", space_before=4, space_after=1)
    para(doc, f"Place: {city}", bold=True, align="left", space_after=2)


# The three chapters the real SME filings carry in Section III / Section VIII and this
# generator did not. Each is short in a real filing (1-3 pages) but its absence is structural.

def _ch_summary_contingent(doc, iss: Issuer):
    _chapter(doc, iss, "Summary of Contingent Liabilities")
    para(doc, f"The following is a summary of our contingent liabilities as at "
              f"{_latest_label(iss)}, as certified by our Statutory Auditor and derived from the "
              f"Restated Financial Information. For details, see “Restated Financial Information”.")
    sched = _find_annexure(iss, "contingent")
    if sched and sched.get("rows"):
        _schedule(doc, {**sched, "note": None}, iss)
    else:
        para(doc, f"The summary of contingent liabilities is {PLACEHOLDER}. Provide the "
                  f"contingent-liability note under financials.annexures so it can be summarised here.")
    para(doc, "Save as disclosed above, our Company does not have any other contingent liabilities "
              "which have not been provided for.", space_before=3)


def _ch_summary_related_party(doc, iss: Issuer):
    _chapter(doc, iss, "Summary of Related Party Transactions")
    rp = iss.financials.get("relatedParty") or {}
    txns, by_period = rp.get("transactions") or [], rp.get("byPeriod") or {}
    para(doc, f"The following is a summary of the related-party transactions entered into by our "
              f"Company during the periods covered by the Restated Financial Information, as "
              f"determined in accordance with Ind AS 24 — Related Party Disclosures.")
    if txns:
        periods = iss.periods()
        headers = ["Party", "Relationship", "Nature of transaction"] + [_pshort(p) for p in periods]
        rows = []
        for x in txns:
            vals = x.get("byPeriod") or {}
            rows.append([x.get("party", PLACEHOLDER), x.get("relationship", PLACEHOLDER),
                         x.get("nature", PLACEHOLDER)]
                        + [fmt_mn(vals.get(p["periodId"])) if vals.get(p["periodId"]) is not None
                           else PLACEHOLDER for p in periods])
        if by_period:
            rows.append([("Total", {"bold": True}), ("", {"bold": True}), ("", {"bold": True})]
                        + [(fmt_mn(by_period.get(p["periodId"])), {"bold": True}) for p in periods])
        n = len(headers)
        w_first = 4.2
        table(doc, headers, rows,
              widths_in=[1.5, 1.3, 1.4] + [(CONTENT_W_IN - w_first) / max(n - 3, 1)] * (n - 3),
              size=BODY_PT - 0.5,
              align_cells=["left", "left", "left"] + ["center"] * (n - 3))
        armslength = rp.get("armsLengthConfirmed")
        if armslength:
            para(doc, "All related-party transactions were entered into on an arm's length basis and "
                      "in the ordinary course of business, and were approved by the Audit Committee.",
                 space_before=3)
        elif armslength is None:
            para(doc, f"Confirmation that the transactions were on an arm's length basis is "
                      f"{PLACEHOLDER}.", space_before=3)
    else:
        para(doc, f"The summary of related-party transactions is {PLACEHOLDER}. Provide "
                  f"financials.relatedParty.transactions so this summary can be rendered.")


def _ch_foreign_ownership(doc, iss: Issuer):
    _chapter(doc, iss, "Restrictions on Foreign Ownership of Indian Securities")
    w = iss.offer_word
    para(doc, "Foreign investment in Indian securities is regulated by the Foreign Exchange "
              "Management Act, 1999 and the rules and regulations made thereunder, and by the "
              "consolidated foreign direct investment policy issued by the Department for Promotion "
              "of Industry and Internal Trade. Under the present policy, foreign direct investment "
              "in our Company is permitted up to 100% under the automatic route, subject to "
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
              f"prescribed for them under applicable law. Our Company and the {iss.lm_title} do not "
              f"accept any responsibility for compliance by a Bidder with the laws applicable to "
              f"that Bidder.")


def _latest_label(iss: Issuer) -> str:
    ps = iss.periods()
    return (ps[0].get("shortLabel") or ps[0].get("periodId")) if ps else PLACEHOLDER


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
    """Biography, terms and other directorships for each director."""
    dirs = iss.people.get("directors") or []
    rich = [d for d in dirs if any(d.get(k) for k in
                                   ("experience", "qualification", "otherDirectorships", "address"))]
    if not rich:
        return
    _sub(doc, "Brief Profiles of our Directors")
    for d in dirs:
        name = d.get("name", PLACEHOLDER)
        para(doc, f"{name}, {d.get('designation', PLACEHOLDER)}", bold=True, align="left",
             space_before=5, space_after=1)
        bits = []
        if d.get("age") is not None:
            bits.append(f"aged {d['age']} years")
        if d.get("nationality"):
            bits.append(f"{d['nationality']} national")
        if d.get("din"):
            bits.append(f"DIN {d['din']}")
        if d.get("dateOfAppointment"):
            bits.append(f"appointed to the Board on {fmt_date_long(d['dateOfAppointment'])}")
        if d.get("termExpiry"):
            bits.append(f"holding office until {fmt_date_long(d['termExpiry'])}")
        if bits:
            para(doc, f"{name} is {', '.join(bits)}.", space_after=1)
        if d.get("address"):
            para(doc, f"Address: {d['address']}", size=BODY_PT - 0.5, space_after=1)
        if d.get("qualification"):
            para(doc, f"Qualifications: {d['qualification']}", space_after=1)
        if d.get("experience"):
            para(doc, d["experience"], space_after=1)
        od = d.get("otherDirectorships") or []
        para(doc, ("Other directorships: " + "; ".join(od) + "."
                   if od else "Other directorships: Nil."), space_after=2)


def _director_remuneration(doc, iss: Issuer):
    dirs = [d for d in (iss.people.get("directors") or []) if d.get("remunerationByPeriod")]
    if not dirs:
        return
    from .docx_helpers import _fill_cell
    _sub(doc, "Remuneration of our Directors")
    periods = iss.periods()
    headers = ["Name", "Designation"] + [_pshort(p) for p in periods]
    n = len(headers)
    t = table(doc, headers, [], widths_in=[2.0, 1.8] + [(CONTENT_W_IN - 3.8) / max(n - 2, 1)] * (n - 2),
              size=BODY_PT - 0.5)
    for d in dirs:
        rem = d.get("remunerationByPeriod") or {}
        cells = t.add_row().cells
        vals = [d.get("name", PLACEHOLDER), d.get("designation", PLACEHOLDER)] + [
            fmt_mn(rem.get(p["periodId"])) if rem.get(p["periodId"]) is not None else PLACEHOLDER
            for p in periods]
        for j, v in enumerate(vals):
            _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j < 2 else "center")
    footnote(doc, "(₹ in million.) Remuneration is as approved by the Board and, where required, by "
                  "the shareholders.")


def _board_committees(doc, iss: Issuer):
    committees = iss.people.get("committees") or []
    if not committees:
        return
    from .docx_helpers import _fill_cell
    _sub(doc, "Committees of the Board")
    for c in committees:
        para(doc, c.get("name", PLACEHOLDER), bold=True, align="left", space_before=4, space_after=1)
        if c.get("constitutedOn"):
            para(doc, f"Constituted on {fmt_date_long(c['constitutedOn'])}.", space_after=1)
        members = c.get("members") or []
        if members:
            t = table(doc, ["Name", "Role"], [], widths_in=[CONTENT_W_IN - 2.0, 2.0],
                      size=BODY_PT - 0.5)
            for m in members:
                cells = t.add_row().cells
                for j, v in enumerate([m.get("name", PLACEHOLDER), m.get("role", PLACEHOLDER)]):
                    _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left")
        if c.get("terms"):
            para(doc, f"Terms of reference: {c['terms']}", size=BODY_PT - 0.5, space_before=2)


def _share_capital_history(doc, iss: Issuer):
    """The build-up of equity share capital since incorporation."""
    hist = iss.capital.get("shareCapitalHistory") or []
    if not hist:
        return
    from .docx_helpers import _fill_cell
    _sub(doc, "Share Capital History of our Company")
    headers = ["Date of allotment", "No. of Equity Shares", "Face value (₹)", "Issue price (₹)",
               "Nature of consideration", "Nature of allotment", "Cumulative No. of Equity Shares"]
    t = table(doc, headers, [], widths_in=[1.0, 1.0, 0.7, 0.7, 1.1, 1.7, 1.0], size=BODY_PT - 1)
    KIND = {"cash": "Cash", "other_than_cash": "Other than cash", "bonus": "Bonus"}
    for h in hist:
        cells = t.add_row().cells
        vals = [fmt_date_long(h.get("date")) if h.get("date") else PLACEHOLDER,
                fmt_shares(h.get("shares")) if h.get("shares") is not None else PLACEHOLDER,
                fmt_num(h.get("faceValue")) if h.get("faceValue") is not None else PLACEHOLDER,
                fmt_num(h.get("issuePrice")) if h.get("issuePrice") is not None else "NA",
                KIND.get(h.get("considerationKind"), PLACEHOLDER),
                h.get("nature", PLACEHOLDER),
                fmt_shares(h.get("cumulativeShares")) if h.get("cumulativeShares") is not None
                else PLACEHOLDER]
        for j, v in enumerate(vals):
            _fill_cell(cells[j], str(v), size=BODY_PT - 1, align="left" if j in (4, 5) else "center")
    footnote(doc, "The above allotments have been certified by an independent chartered accountant. "
                  "See “Material Contracts and Documents for Inspection”.")


LIT_CATEGORY_LABEL = {
    "criminal": "Criminal proceedings",
    "tax": "Tax proceedings",
    "statutory_regulatory": "Actions by statutory or regulatory authorities",
    "sebi_exchange_disciplinary_5yr": "Disciplinary action by SEBI or a stock exchange",
    "material_civil": "Other material civil litigation",
}
LIT_ENTITY_LABEL = {
    "company": "Litigation involving our Company", "subsidiaries": "Litigation involving our Subsidiaries",
    "directors": "Litigation involving our Directors", "promoters": "Litigation involving our Promoters",
    "kmp": "Litigation involving our Key Managerial Personnel",
    "senior_management": "Litigation involving our Senior Management",
    "group_companies": "Litigation involving our Group Companies",
}


def _litigation_detail(doc, iss: Issuer):
    """Case-by-case narrative — where a real filing spends five to nine pages."""
    items = iss.legal.get("litigationDetails") or []
    if not items:
        return
    _sub(doc, "Details of Outstanding Litigation")
    by_entity: dict[str, list[dict]] = {}
    for x in items:
        by_entity.setdefault(x.get("entityClass") or "company", []).append(x)
    n = 1
    for entity, group in by_entity.items():
        _sub(doc, LIT_ENTITY_LABEL.get(entity, entity.replace("_", " ").title()))
        by_cat: dict[str, list[dict]] = {}
        for x in group:
            by_cat.setdefault(x.get("category") or "material_civil", []).append(x)
        for cat, cases in by_cat.items():
            direction = {x.get("direction") for x in cases}
            head = LIT_CATEGORY_LABEL.get(cat, cat)
            if direction == {"by"}:
                head += " initiated by our Company"
            elif direction == {"against"}:
                head += " against our Company"
            para(doc, head, bold=True, align="left", space_before=4, space_after=1)
            for c in cases:
                amt = c.get("amountMn")
                amt_s = (f"₹ {fmt_mn(amt)} million" if isinstance(amt, (int, float))
                         else (str(amt) if amt else "not quantifiable"))
                lead = []
                if c.get("caseNumber"):
                    lead.append(c["caseNumber"])
                if c.get("forum"):
                    lead.append(f"pending before the {c['forum']}")
                if c.get("filedOn"):
                    lead.append(f"filed on {fmt_date_long(c['filedOn'])}")
                para(doc, f"{n}. {c.get('parties', PLACEHOLDER)}"
                          + (f" ({', '.join(lead)})" if lead else ""), bold=True, align="left",
                     space_before=3, space_after=1)
                if c.get("brief"):
                    para(doc, c["brief"], space_after=1)
                para(doc, f"Amount involved: {amt_s}. Status: {c.get('status', PLACEHOLDER)}.",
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
        _sub(doc, f"{_pshort(cur)} compared with {_pshort(prev)}")
        for r in items:
            name = str(r["particulars"]).strip()
            vals = r.get("values") or {}
            x, y = vals.get(a), vals.get(b)
            if x is None or y is None:
                continue
            pct = _pct_move(x, y)
            direction = ("increased" if x > y else "decreased" if x < y else "remained unchanged")
            delta = abs(x - y)
            sentence = (f"{name} {direction} from ₹ {fmt_mn(y)} million in {_pshort(prev)} to "
                        f"₹ {fmt_mn(x)} million in {_pshort(cur)}")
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
    items = iss.objects.get("items") or []
    detailed = [o for o in items
                if o.get("briefDescription") or (o.get("detail") or {})]
    if not detailed:
        return
    _sub(doc, "Details of the Objects")
    for i, ob in enumerate(items, 1):
        if not (ob.get("briefDescription") or (ob.get("detail") or {})):
            continue
        para(doc, f"{i}. {ob.get('particulars', PLACEHOLDER)}", bold=True, align="left",
             space_before=5, space_after=1)
        if ob.get("amountMn") is not None:
            para(doc, f"Estimated amount: ₹ {fmt_mn(ob['amountMn'])} million.", space_after=1)
        if ob.get("briefDescription"):
            para(doc, ob["briefDescription"], space_after=1)
        det = ob.get("detail") or {}
        for key, label in _DETAIL_LABEL.items():
            if det.get(key):
                para(doc, f"{label}: {det[key]}", space_after=1)
        sched = det.get("deploymentScheduleMn") or {}
        if sched:
            from .docx_helpers import _fill_cell
            t = table(doc, ["Financial year", "Amount proposed to be deployed (₹ in million)"], [],
                      widths_in=[2.2, CONTENT_W_IN - 2.2], size=BODY_PT - 0.5)
            for fy in sorted(sched):
                cells = t.add_row().cells
                for j, v in enumerate([fy.replace("FY", "Fiscal "), fmt_mn(sched[fy])]):
                    _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center")
            total = sum(sched.values())
            if ob.get("amountMn") is not None and abs(total - ob["amountMn"]) > 0.011:
                footnote(doc, f"The deployment schedule totals ₹ {fmt_mn(total)} million against a "
                              f"stated object amount of ₹ {fmt_mn(ob['amountMn'])} million; these must "
                              f"be reconciled before filing.", italic=True)


def _objects_schedule(doc, iss: Issuer):
    """Year-wise deployment across every object that carries a schedule."""
    items = iss.objects.get("items") or []
    with_sched = [o for o in items if (o.get("detail") or {}).get("deploymentScheduleMn")]
    if not with_sched:
        return
    years = sorted({fy for o in with_sched for fy in o["detail"]["deploymentScheduleMn"]})
    from .docx_helpers import _fill_cell
    _sub(doc, "Schedule of Deployment of the Net Proceeds")
    headers = ["Particulars"] + [y.replace("FY", "Fiscal ") for y in years] + ["Total"]
    n = len(headers)
    t = table(doc, headers, [], widths_in=[3.0] + [(CONTENT_W_IN - 3.0) / max(n - 1, 1)] * (n - 1),
              size=BODY_PT - 0.5)
    col_tot = {y: 0.0 for y in years}
    for o in with_sched:
        s = o["detail"]["deploymentScheduleMn"]
        cells = t.add_row().cells
        vals = [o.get("particulars", PLACEHOLDER)[:70]]
        for y in years:
            vals.append(fmt_mn(s[y]) if y in s else "—")
            col_tot[y] += s.get(y, 0.0)
        vals.append(fmt_mn(sum(s.values())))
        for j, v in enumerate(vals):
            _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center")
    cells = t.add_row().cells
    tot = [("Total", {"bold": True})] + [(fmt_mn(col_tot[y]), {"bold": True}) for y in years] \
        + [(fmt_mn(sum(col_tot.values())), {"bold": True})]
    for j, (v, props) in enumerate(tot):
        _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center", **props)


def _objects_standard_disclosures(doc, iss: Issuer):
    w = iss.offer_word
    o = iss.objects
    _sub(doc, "Appraisal of the Objects")
    appraiser = o.get("appraisedBy")
    para(doc, (f"The objects of the {w} have been appraised by {appraiser}."
               if appraiser else
               f"None of the objects of the {w} has been appraised by any bank, financial institution "
               f"or other independent agency. The estimates have been made by our management on the "
               f"basis of quotations and internal assessments, and may be subject to revision."))
    _sub(doc, "Interim Use of the Net Proceeds")
    para(doc, o.get("interimUse") or
         (f"Pending utilisation for the purposes described above, our Company will deposit the Net "
          f"Proceeds only in scheduled commercial banks included in the Second Schedule to the Reserve "
          f"Bank of India Act, 1934. Our Company confirms that it will not use the Net Proceeds for any "
          f"investment in the equity markets."))
    _sub(doc, "Bridge Financing Facilities")
    bf = o.get("bridgeFinancing")
    para(doc, (bf if bf else
               f"Our Company has not raised any bridge loan against the Net Proceeds as at the date of "
               f"the {iss.doc_name}."))


def _objects_expenses(doc, iss: Issuer):
    rows = iss.objects.get("issueExpenses") or []
    if not rows:
        return
    from .docx_helpers import _fill_cell
    _sub(doc, f"{iss.offer_word} Expenses")
    t = table(doc, ["Particulars", "Estimated amount (₹ in million)",
                    "% of total expenses", f"% of {iss.offer_word.lower()} size"], [],
              widths_in=[CONTENT_W_IN - 4.2, 1.6, 1.3, 1.3], size=BODY_PT - 0.5)
    tot = 0.0
    for r in rows:
        cells = t.add_row().cells
        amt = r.get("amountMn")
        tot += amt or 0.0
        vals = [r.get("particulars", PLACEHOLDER),
                fmt_mn(amt) if amt is not None else PLACEHOLDER,
                fmt_num(r.get("pctOfTotalExpenses")) if r.get("pctOfTotalExpenses") is not None else PLACEHOLDER,
                fmt_num(r.get("pctOfIssueSize")) if r.get("pctOfIssueSize") is not None else PLACEHOLDER]
        for j, v in enumerate(vals):
            _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center")
    cells = t.add_row().cells
    for j, v in enumerate(["Total estimated expenses", fmt_mn(tot), "100.00", PLACEHOLDER]):
        _fill_cell(cells[j], v, bold=True, size=BODY_PT - 0.5, align="left" if j == 0 else "center")
    footnote(doc, "Expenses are exclusive of applicable taxes. The break-up has been certified by an "
                  "independent chartered accountant.")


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
    from .docx_helpers import _fill_cell
    grouped: dict[str, list[dict]] = {}
    for a in approvals:
        grouped.setdefault(a.get("category") or "business_specific", []).append(a)
    rich = any(a.get("authority") or a.get("registrationNumber") for a in approvals)
    n = 1
    for cat, group in grouped.items():
        _sub(doc, APPROVAL_CATEGORY_LABEL.get(cat, cat.replace("_", " ").capitalize()))
        headers = (["S. No.", "Approval / Licence", "Issuing authority", "Registration no.",
                    "Issued on", "Valid until", "Status"] if rich
                   else ["S. No.", "Approval / Licence", "Status"])
        widths = ([0.5, 1.9, 1.6, 1.2, 0.9, 0.9, 0.8] if rich
                  else [0.6, CONTENT_W_IN - 2.1, 1.5])
        t = table(doc, headers, [], widths_in=widths, size=BODY_PT - 1)
        for a in group:
            cells = t.add_row().cells
            base = [f"{n}.", a.get("approval", PLACEHOLDER)]
            if rich:
                base += [a.get("authority", PLACEHOLDER), a.get("registrationNumber", PLACEHOLDER),
                         fmt_date_long(a["issuedOn"]) if a.get("issuedOn") else PLACEHOLDER,
                         fmt_date_long(a["validUntil"]) if a.get("validUntil")
                         else "Valid until cancelled"]
            base.append((a.get("status") or PLACEHOLDER).replace("_", " ").title())
            for j, v in enumerate(base):
                _fill_cell(cells[j], str(v), size=BODY_PT - 1,
                           align="left" if j in (1, 2) else "center")
            n += 1
    pending = [a for a in approvals if a.get("status") in ("applied", "not_yet_applied")]
    if pending:
        _sub(doc, "Approvals Applied for but Not Yet Received")
        for a in pending:
            _bullet(doc, f"{a.get('approval', PLACEHOLDER)} — "
                         f"{(a.get('status') or '').replace('_', ' ')}.")


def _glossary(doc, iss: Issuer):
    """Technical and industry terms. Undefined technical terms are a published ground for
    exchange observations, so this renders as its own labelled block."""
    terms = iss.business.get("glossary") or []
    if not terms:
        return
    from .docx_helpers import _fill_cell
    _sub(doc, "Technical and Industry Related Terms")
    t = table(doc, ["Term", "Description"], [], widths_in=[1.9, CONTENT_W_IN - 1.9],
              size=BODY_PT - 0.5)
    for g in sorted(terms, key=lambda x: str(x.get("term", "")).lower()):
        cells = t.add_row().cells
        for j, v in enumerate([g.get("term", PLACEHOLDER), g.get("meaning", PLACEHOLDER)]):
            _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left")
