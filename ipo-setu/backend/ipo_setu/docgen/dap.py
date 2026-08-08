"""Draft Abridged Prospectus builder: Issuer model -> DOCX per docs/FORMAT-BLUEPRINT.md.

Layout: front header block -> preamble (QR) -> 12 numbered sections -> closing legends.
Every price/allotment-dependent value renders as [●]. All derived metrics recomputed
from base data in model.derived() — nothing hand-copied.
"""
from __future__ import annotations

import re

from docx.shared import Inches, Pt

from .. import boilerplate as bp
from ..model import (PLACEHOLDER, Issuer, fmt_date_long, fmt_mn, fmt_num,
                     fmt_pct, fmt_shares, join_names)
from .docx_helpers import (BANNER_PT, BODY_PT, COLOR_LINK, CONTENT_W_IN, FONT, SMALL_PT,
                           add_group_row, footnote, heading, new_document,
                           page_break, para, qr_image, table, title_bar)
from .prospectus_bp import _draft, declaration as _declaration_text

XREF = "For further details, see “{chapter}” on page {pg} of the {doc}."


def build_dap(iss: Issuer, out_path: str, *, use_ai_narrative: bool = False) -> str:
    doc = new_document(iss)
    narr = None
    if use_ai_narrative:
        from ..ai import narrative as narrative_mod
        narr = narrative_mod.draft(iss)
    _header_block(doc, iss)
    page_break(doc)
    _preamble(doc, iss)
    _s1_business(doc, iss, narr)
    _s2_industry(doc, iss)
    _s3_promoters(doc, iss)
    _s4_objects(doc, iss)
    _s5_shareholding(doc, iss)
    _s6_financials(doc, iss)
    _s7_kpis(doc, iss)
    _s8_risks(doc, iss, narr)
    _s9_waca(doc, iss)
    _s10_board(doc, iss)
    _s11_auditor(doc, iss)
    _s12_litigation(doc, iss)
    _s13_declaration(doc, iss)
    _closing(doc, iss)
    doc.save(out_path)
    return out_path


def _ai_audit_footnote(doc, section: dict):
    a = (section or {}).get("audit") or {}
    if a.get("clean"):
        footnote(doc, f"[IPO Setu numeric audit: {a.get('sourced', 0)} figures traced to source; 0 unsourced.]",
                 italic=True)
    elif a:
        footnote(doc, f"[IPO Setu numeric audit: {a.get('verdict', '')}.]", italic=True)


def _xref(doc, chapter: str, iss: Issuer, pg: str = PLACEHOLDER):
    para(doc, XREF.format(chapter=chapter, pg=pg, doc=iss.doc_name), space_before=2)


def _sub(doc, text: str):
    para(doc, text, size=BODY_PT, bold=True, underline=True, align="left",
         space_before=4, space_after=2)


# ---------------------------------------------------------------- header block

def _header_block(doc, iss: Issuer):
    idn = iss.identity
    para(doc, idn.get("legalName", PLACEHOLDER).upper(), size=BANNER_PT, bold=True, align="center", space_after=1)
    para(doc, f"CORPORATE IDENTITY NUMBER: {idn.get('cin', PLACEHOLDER)}", size=BODY_PT, bold=True,
         align="center", space_after=3)

    # offices / contact table
    co = idn.get("corporateOffice")
    ro_text = _addr(idn.get("registeredOffice") or {})
    cp = idn.get("complianceOfficer") or {}
    contact = f"{cp.get('name', PLACEHOLDER)}\n{cp.get('designation', 'Company Secretary and Compliance Officer')}"
    emailtel = f"Email: {cp.get('email', idn.get('email', PLACEHOLDER))}\nTelephone: {cp.get('telephone', idn.get('telephone', PLACEHOLDER))}"
    website = idn.get("website", PLACEHOLDER)
    if co:
        table(doc,
              ["REGISTERED OFFICE", "CORPORATE OFFICE", "CONTACT PERSON", "EMAIL AND TELEPHONE", "WEBSITE"],
              [[ro_text, _addr(co), contact, (emailtel, {"color": COLOR_LINK}), (website, {"color": COLOR_LINK})]],
              widths_in=[1.6, 1.6, 1.4, 1.7, 1.1], size=BODY_PT - 0.5)
    else:
        table(doc,
              ["REGISTERED AND CORPORATE OFFICE", "CONTACT PERSON", "EMAIL AND TELEPHONE", "WEBSITE"],
              [[ro_text, contact, (emailtel, {"color": COLOR_LINK}), (website, {"color": COLOR_LINK})]],
              widths_in=[2.4, 1.6, 2.0, 1.4], size=BODY_PT - 0.5)

    para(doc, "OUR PROMOTERS: " + (join_names(iss.promoter_names).upper() or PLACEHOLDER),
         bold=True, align="center", space_before=3, space_after=3)

    # details of the offer
    title_bar(doc, f"DETAILS OF THE {iss.offer_word.upper()} TO THE PUBLIC")
    comp = iss.offer.get("components") or {}
    fi = comp.get("freshIssue")
    ofs_list = comp.get("offerForSale") or []
    fv = iss.face_value
    fi_cell = (_size_text(fi.get("shares"), fi.get("amountMn"), fv) if fi else "Not applicable")
    ofs_shares = sum(s.get("shares") or 0 for s in ofs_list) or None
    ofs_amt = sum(s.get("amountMn") or 0 for s in ofs_list) or None
    ofs_cell = _size_text(ofs_shares, ofs_amt, fv) if ofs_list else "Not applicable"
    # Total = whichever components are known. A fresh-issue-only offer has a known total.
    fi_amt = fi.get("amountMn") if fi else None
    tot_amt = ((fi_amt or 0) + (ofs_amt or 0)) if (fi_amt is not None or ofs_amt is not None) else None
    total_cell = _size_text(None, tot_amt, fv)
    offer_type = ("Fresh Issue and Offer for Sale" if (fi and ofs_list)
                  else "Fresh Issue" if fi else "Offer for Sale")
    table(doc,
          ["TYPE", "FRESH ISSUE SIZE", "OFFER FOR SALE SIZE", f"TOTAL {iss.offer_word.upper()} SIZE",
           "ELIGIBILITY AND SHARE RESERVATION"],
          [[offer_type, fi_cell, ofs_cell, total_cell, bp.eligibility_cell(iss)]],
          widths_in=[0.85, 1.25, 1.25, 1.25, 2.8], size=BODY_PT - 0.5)
    ppf = bp.pre_ipo_footnote(iss)

    # selling shareholders + WACA
    if ofs_list:
        title_bar(doc, "DETAILS OF THE SELLING SHAREHOLDERS, OFFER FOR SALE AND "
                       "WEIGHTED AVERAGE COST OF ACQUISITION")
        rows = [[s.get("sellerName", PLACEHOLDER), s.get("sellerType", PLACEHOLDER),
                 _size_text(s.get("shares"), s.get("amountMn"), fv),
                 fmt_num(s.get("wacaPerShare"))] for s in ofs_list]
        table(doc, ["NAME", "TYPE",
                    f"NUMBER OF EQUITY SHARES OFFERED/ AMOUNT (₹ IN MILLION)",
                    f"WEIGHTED AVERAGE COST OF ACQUISITION PER EQUITY SHARE OF FACE VALUE OF ₹ {fv} EACH (IN ₹)*"],
              rows, widths_in=[1.7, 1.5, 2.3, 1.9], size=BODY_PT - 0.5,
              align_cells=["left", "left", "left", "center"])
        footnote(doc, "* " + bp.cert_footnote(iss, "WACA"), italic=True)

    for bar, text in [
        (f"RISKS IN RELATION TO THE FIRST {iss.offer_word.upper()}", bp.risks_first_offer(iss)),
        ("GENERAL RISK", bp.general_risk(iss)),
        ("COMPANY'S AND SELLING SHAREHOLDERS' ABSOLUTE RESPONSIBILITY" if iss.has_ofs
         else "COMPANY'S ABSOLUTE RESPONSIBILITY", bp.absolute_responsibility(iss)),
        ("LISTING", bp.listing_para(iss)),
    ]:
        title_bar(doc, bar)
        para(doc, text, size=BODY_PT - 0.5, space_after=2)

    # intermediaries
    title_bar(doc, f"DETAILS OF THE {iss.lm_title}")
    _intermediary_table(doc, iss.intermediaries.get("leadManagers") or [{}])
    title_bar(doc, f"REGISTRAR TO THE {iss.offer_word.upper()}")
    _intermediary_table(doc, [iss.intermediaries.get("registrar") or {}])
    mm = iss.intermediaries.get("marketMaker")
    if mm and iss.is_sme:
        title_bar(doc, f"MARKET MAKER TO THE {iss.offer_word.upper()}")
        _intermediary_table(doc, [mm])

    # offer period
    w = iss.offer_word.upper()
    if iss.is_book_built:
        title_bar(doc, f"BID/{w} PERIOD")
        anchor = (iss.offer.get("reservations") or {}).get("anchorIntended")
        headers = ((["ANCHOR INVESTOR BIDDING DATE"] if anchor else [])
                   + [f"BID/{w} OPENS ON", f"BID/{w} CLOSES ON"])
        row = ([f"{PLACEHOLDER}*"] if anchor else []) + [PLACEHOLDER, f"{PLACEHOLDER}**^"]
        table(doc, headers, [row], size=BODY_PT - 0.5,
              widths_in=None, align_cells=["center"] * len(headers))
        if anchor:
            footnote(doc, f"* Our Company, in consultation with the {iss.lm_abbrev}, may consider participation by "
                          f"Anchor Investors, in accordance with the SEBI ICDR Regulations. The Anchor Investor "
                          f"Bidding Date shall be one Working Day prior to the Bid/{iss.offer_word} Opening Date.",
                     italic=True)
        footnote(doc, f"** Our Company, in consultation with the {iss.lm_abbrev}, may consider closing the "
                      f"Bid/{iss.offer_word} Period for QIBs one Working Day prior to the Bid/{iss.offer_word} "
                      f"Closing Date, in accordance with the SEBI ICDR Regulations.", italic=True)
        footnote(doc, f"^ UPI mandate end time and date shall be at 5:00 p.m. on the Bid/{iss.offer_word} "
                      f"Closing Date.", italic=True)
    else:
        title_bar(doc, f"{w} PROGRAMME")
        table(doc, [f"{w} OPENS ON", f"{w} CLOSES ON"], [[PLACEHOLDER, f"{PLACEHOLDER}^"]],
              size=BODY_PT - 0.5, align_cells=["center", "center"])
        footnote(doc, f"^ UPI mandate end time and date shall be at 5:00 p.m. on the {iss.offer_word} "
                      f"Closing Date.", italic=True)
    if ppf:
        footnote(doc, "# " + ppf, italic=True)


def _intermediary_table(doc, items: list[dict]):
    rows = [[it.get("name", PLACEHOLDER) + (f"\n(formerly {it['formerName']})" if it.get("formerName") else ""),
             it.get("contactPerson", PLACEHOLDER),
             (f"Email: {it.get('email', PLACEHOLDER)}\nTelephone: {it.get('telephone', PLACEHOLDER)}",
              {"color": COLOR_LINK})]
            for it in items]
    table(doc, ["NAME", "CONTACT PERSON", "EMAIL AND TELEPHONE"], rows,
          widths_in=[3.0, 1.6, 2.8], size=BODY_PT - 0.5)


# ---------------------------------------------------------------- preamble

def _preamble(doc, iss: Issuer):
    para(doc, bp.preamble_title(iss), bold=True, align="center", space_after=8)
    p1, p2 = bp.preamble_paras(iss)
    qr_caption = bp.qr_caption(iss)
    buf = qr_image(doc, iss.offer.get("qrCodeUrl", ""), qr_caption)
    if buf is not None:
        # Real build only: qr_image() returns a buffer here, never under preview.py's
        # _StubDoc (its recorder only logs a note and returns None — see the `else`
        # below). A raw add_table is used, not the table() helper, because embedding
        # a picture into one specific cell isn't something table()'s text-only cell
        # API supports; that's safe here only because this branch never runs when
        # doc is a stub with no add_table method.
        t = doc.add_table(rows=1, cols=2)
        from .docx_helpers import _fill_cell, _set_table_borders  # internal reuse
        _set_table_borders(t)
        qr_cell, txt_cell = t.rows[0].cells
        qr_cell.width, txt_cell.width = Inches(1.7), Inches(CONTENT_W_IN - 1.7)
        qp = qr_cell.paragraphs[0]
        qp.alignment = 1  # center
        qp.add_run().add_picture(buf, width=Inches(1.15))
        cap = qr_cell.add_paragraph()
        cap.alignment = 1
        r = cap.add_run(qr_caption)
        r.font.size = Pt(SMALL_PT + 0.5)
        r.font.name = FONT
        _fill_cell(txt_cell, p1, size=BODY_PT, align="justify")
    else:
        # preview.py's stub: qr_image's recorder already logged qr_caption as its
        # own note block, so only p1 remains to render — through the one patchable
        # primitive available, so the text sequence still matches the real build's
        # (one string for the caption, then one for p1, either way).
        para(doc, p1, align="justify")
    para(doc, p2, space_before=6)


# ---------------------------------------------------------------- sections 1-12

def _s1_business(doc, iss: Issuer, narr: dict | None = None):
    b = iss.business
    heading(doc, "1. Summary of the primary business")
    if narr:
        bo = narr["sections"][0]
        for p in bo["paragraphs"]:
            para(doc, p["text"])
        _ai_audit_footnote(doc, bo)
    else:
        para(doc, b.get("overview", PLACEHOLDER))

    _sub(doc, "a. Business Overview – Products and Services")
    verticals = b.get("verticals") or []
    for v in verticals:
        if v.get("description"):
            para(doc, f"{v.get('name', PLACEHOLDER)}: {v['description']}")

    _sub(doc, "b. Industries Served and Typical Customers")
    txt = b.get("industriesServed", "")
    if b.get("customerClasses"):
        txt += (" Our customer base comprises " + ", ".join(b["customerClasses"]) + ".")
    para(doc, txt)

    _sub(doc, "c. Segment Reporting and Revenue Contribution")
    seg = b.get("segmentReporting") or {}
    periods = iss.periods()
    if seg.get("single"):
        para(doc, "Information reported to and evaluated regularly by the Chief Operating Decision Maker "
                  "(CODM) for the purposes of resource allocation and assessing performance focuses on the "
                  "business as a whole and accordingly, in the context of Operating Segment as defined under "
                  "Ind AS 108, there is a single reportable segment.")
    if len(verticals) > 1 and periods and any(v.get("revenueByPeriod") for v in verticals):
        headers = ["Business verticals"]
        for p in periods:
            headers += [f"{_pshort(p)}\nRevenue from Operations (₹ in million)",
                        f"{_pshort(p)}\nAs a % of Revenue from Operations"]
        rows = []
        for v in verticals:
            row = [v.get("name", PLACEHOLDER)]
            for p in periods:
                amt = (v.get("revenueByPeriod") or {}).get(p.get("periodId"))
                rev = p.get("revenueFromOperationsMn")
                row += [fmt_mn(amt), fmt_pct(amt / rev * 100) if (amt is not None and rev) else PLACEHOLDER]
            rows.append(row)
        total = ["Total"]
        for p in periods:
            total += [fmt_mn(p.get("revenueFromOperationsMn")), "100.00%"]
        rows.append([(c, {"bold": True}) if i == 0 else (c, {"bold": True}) for i, c in enumerate(total)])
        n = len(headers)
        table(doc, headers, rows, widths_in=[1.3] + [(CONTENT_W_IN - 1.3) / max(n - 1, 1)] * (n - 1),
              size=BODY_PT - 1, align_cells=["left"] + ["center"] * (n - 1))
    _xref(doc, "Restated Financial Information – Segment Information", iss)

    _sub(doc, "d. Key Geographies Served")
    para(doc, (b.get("geographies") or {}).get("narrative", PLACEHOLDER))

    _sub(doc, "e. Revenue Concentration Among Top 5 Customers")
    conc = b.get("customerConcentration") or {}
    if not conc.get("applicable", True):
        para(doc, "Not applicable.")
    else:
        by = conc.get("byPeriod") or {}
        headers = ["Customers"]
        for p in periods:
            headers += [f"{_pshort(p)}\nAmount (₹ in million)", f"{_pshort(p)}\n% of Revenue from Operations"]
        r5, r10 = ["Top five customers"], ["Top ten customers"]
        for p in periods:
            d = by.get(p.get("periodId")) or {}
            r5 += [fmt_mn(d.get("top5AmountMn")), fmt_pct(d.get("top5Pct"))]
            r10 += [fmt_mn(d.get("top10AmountMn")), fmt_pct(d.get("top10Pct"))]
        n = len(headers)
        table(doc, headers, [r5, r10],
              widths_in=[1.3] + [(CONTENT_W_IN - 1.3) / max(n - 1, 1)] * (n - 1),
              size=BODY_PT - 1, align_cells=["left"] + ["center"] * (n - 1))
    para(doc, "")

    _sub(doc, "f. Key Manufacturing and Other Facilities")
    fac_bits = [f"Our Registered Office is located at "
                f"{_addr(iss.identity.get('registeredOffice') or {}, oneline=True)}."]
    if iss.identity.get("corporateOffice"):
        fac_bits.append(f"Our Corporate Office is located at {_addr(iss.identity['corporateOffice'], oneline=True)}.")
    for f in (b.get("facilities") or []):
        fac_bits.append(f"We operate a {f.get('tenure', '')} {f.get('kind', 'facility')} at "
                        f"{f.get('location', PLACEHOLDER)}{('; ' + f['detail']) if f.get('detail') else ''}.")
    para(doc, " ".join(fac_bits))

    _sub(doc, "g. Business Strengths and Strategies")
    para(doc, "Strengths:", bold=True, align="left")
    for s in (b.get("strengths") or []):
        text = s.get("text", PLACEHOLDER) if isinstance(s, dict) else s
        if isinstance(s, dict) and s.get("sourcedClaim"):
            text += f" (Source: {iss.industry.get('reportSource', PLACEHOLDER)})"
        para(doc, "• " + text, align="left", space_after=1)
    para(doc, "Strategies:", bold=True, align="left", space_before=3)
    for s in (b.get("strategies") or []):
        para(doc, "• " + (s.get("text", PLACEHOLDER) if isinstance(s, dict) else s), align="left", space_after=1)
    _xref(doc, "Our Business – Competitive Strengths” and “Our Business – Our Strategies", iss)


def _s2_industry(doc, iss: Issuer):
    ind = iss.industry
    heading(doc, f"2. Summary of the Industry (Source: {ind.get('reportSource', PLACEHOLDER)})")
    for p in ind.get("summaryParagraphs", []):
        para(doc, p)
    _xref(doc, "Industry Overview", iss)


def _s3_promoters(doc, iss: Issuer):
    heading(doc, "3. Promoters")
    names = iss.promoter_names
    para(doc, f"The Promoter{'s' if len(names) > 1 else ''} of our Company "
              f"{'are' if len(names) > 1 else 'is'} {join_names(names) or PLACEHOLDER}.")
    for p in (iss.people.get("promoters") or []):
        para(doc, p.get("name", PLACEHOLDER), bold=True, align="left", space_before=3)
        para(doc, p.get("bio") or _compose_bio(p, iss))
    _xref(doc, "Our Promoters and Promoter Group” and “Our Management", iss)


def _s4_objects(doc, iss: Issuer):
    heading(doc, f"4. Objects of the {iss.offer_word}")
    para(doc, f"Our Company proposes to utilise the Net Proceeds towards funding the following objects:")
    rows = []
    for i, ob in enumerate(iss.objects.get("items") or [], 1):
        rows.append([f"{i}.", ob.get("particulars", PLACEHOLDER), ob.get("briefDescription", ""),
                     fmt_mn(ob.get("amountMn"))])
    rows.append(["", ("Net Proceeds", {"bold": True}), "", PLACEHOLDER])
    table(doc, ["Sr. No.", "Particulars", "Brief description", "Estimated amount to be funded from the Net Proceeds (₹ in million)"],
          rows, widths_in=[0.5, 1.9, 3.4, 1.6], size=BODY_PT - 0.5,
          align_cells=["center", "left", "left", "center"])
    gcp_cap = ("15% of the Gross Proceeds or ₹ 100.00 million, whichever is lower, in compliance with the SEBI "
               "ICDR Regulations" if iss.is_sme else
               "25% of the Gross Proceeds, in compliance with Regulation 7(2) of the SEBI ICDR Regulations")
    footnote(doc, f"(1) To be finalised upon determination of the {iss.offer_word} Price and updated in the "
                  f"Prospectus prior to filing with the RoC. The amount to be utilised for general corporate "
                  f"purposes shall not exceed {gcp_cap}.", italic=True)
    ppf = bp.pre_ipo_footnote(iss)
    if ppf:
        footnote(doc, "(2) " + ppf, italic=True)
    _xref(doc, f"Objects of the {iss.offer_word}", iss)


def _s5_shareholding(doc, iss: Issuer):
    heading(doc, f"5. Pre-{iss.offer_word} and Post-{iss.offer_word} shareholding of our Promoters, members of "
                 f"the Promoter Group and the top 10 Shareholders")
    para(doc, f"The aggregate shareholding of our Promoters, members of the Promoter Group and the top 10 "
              f"Shareholders (other than the Promoters and Promoter Group) as on the date of the {iss.doc_name} "
              f"and as at the date of Allotment is set forth below:")
    holders = iss.capital.get("holders") or []
    fv = iss.face_value
    bb = iss.is_book_built
    if bb:
        headers = ["S. No.", "Name of the Shareholder",
                   f"Pre-{iss.offer_word}: No. of Equity Shares of face value of ₹ {fv} each",
                   f"Pre-{iss.offer_word} shareholding (%)",
                   f"Post-{iss.offer_word} at the lower end of the Price Band (₹ {PLACEHOLDER}): No. of Equity Shares*",
                   "% of shareholding*",
                   f"Post-{iss.offer_word} at the upper end of the Price Band (₹ {PLACEHOLDER}): No. of Equity Shares*",
                   "% of shareholding*"]
        post_cells = [PLACEHOLDER] * 4
        widths = [0.4, 1.5, 1.1, 0.9, 1.1, 0.7, 1.1, 0.6]
    else:
        headers = ["S. No.", "Name of the Shareholder",
                   f"Pre-{iss.offer_word}: No. of Equity Shares of face value of ₹ {fv} each",
                   f"Pre-{iss.offer_word} shareholding (%)",
                   f"Post-{iss.offer_word}: No. of Equity Shares*", "% of shareholding*"]
        post_cells = [PLACEHOLDER] * 2
        widths = [0.5, 2.2, 1.5, 1.1, 1.3, 0.8]
    total = iss.capital.get("sharesOutstanding")
    t = table(doc, headers, [], widths_in=widths, size=BODY_PT - 1,
              align_cells=["center", "left"] + ["center"] * (len(headers) - 2))
    groups = [("promoter", "Promoters"), ("promoter_group", "Promoter Group"),
              ("public", "Top 10 Shareholders (other than the Promoters and Promoter Group)")]
    for key, label in groups:
        grp = sorted([h for h in holders if h.get("category") == key],
                     key=lambda h: -(h.get("shares") or 0))
        if key == "public":
            grp = grp[:10]
        if not grp:
            continue
        add_group_row(t, label)
        for i, h in enumerate(grp, 1):
            cells = t.add_row().cells
            sh = h.get("shares")
            vals = [f"{i}.", h.get("name", PLACEHOLDER), fmt_shares(sh),
                    fmt_pct(sh / total * 100) if (sh is not None and total) else PLACEHOLDER] + post_cells
            from .docx_helpers import _fill_cell
            for j, v in enumerate(vals):
                _fill_cell(cells[j], v, size=BODY_PT - 1,
                           align="left" if j == 1 else "center")
                cells[j].width = Inches(widths[j])
    footnote(doc, "* To be updated prior to filing of the Prospectus with the RoC, based on the actual "
                  "subscription and subject to finalisation of the Basis of Allotment.", italic=True)
    _xref(doc, "Capital Structure", iss)


def _s6_financials(doc, iss: Issuer):
    basis = "Consolidated " if iss.financials.get("basis") == "consolidated" else ""
    heading(doc, f"6. Summary of Restated {basis}Financial Information")
    periods = iss.periods()
    para(doc, f"The following details are derived from the Restated {basis}Financial Information as at and for "
              + _periods_phrase(periods) + ":")
    para(doc, "(₹ in million, unless otherwise stated)", italic=True, align="right", space_after=1, size=SMALL_PT + 0.5)
    # EPS is computed under Ind AS 33 only for an Ind AS filer; an issuer reporting under
    # Indian GAAP (the SME norm) computes it under AS 20 instead — mirrors the same
    # gaap branch prospectus_bp.conventions() uses for the DRHP's own Financial Data note.
    eps_standard = "Ind AS 33" if iss.financials.get("gaap") == "IndAS" else "AS 20"
    rows_spec = [
        ("Equity Share capital", lambda p, d: fmt_mn(p.get("equityShareCapitalMn"))),
        ("Net Worth(1)", lambda p, d: fmt_mn(p.get("netWorthMn"))),
        ("Revenue from operations", lambda p, d: fmt_mn(p.get("revenueFromOperationsMn"))),
        ("EBITDA(2)", lambda p, d: fmt_mn(d.get("ebitdaMn"))),
        ("Profit for the year/ period(3)", lambda p, d: fmt_mn(p.get("patMn"))),
        ("Basic earnings per share (in ₹)(4)", lambda p, d: fmt_num(d.get("basicEps"))),
        ("Diluted earnings per share (in ₹)(5)", lambda p, d: fmt_num(d.get("dilutedEps"))),
        ("Net Asset Value per Equity Share (in ₹)(6)", lambda p, d: fmt_num(d.get("navPerShare"))),
        ("Total Borrowings(7)", lambda p, d: fmt_mn(p.get("totalBorrowingsMn"))),
        ("Return on Net Worth (%)(8)", lambda p, d: fmt_num(d.get("ronwPct"))),
        ("Cash flow from/ (used in) operating activities", lambda p, d: fmt_mn(p.get("cashFlowOperatingMn"))),
        ("Cash flow from/ (used in) investing activities", lambda p, d: fmt_mn(p.get("cashFlowInvestingMn"))),
        ("Cash flow from/ (used in) financing activities", lambda p, d: fmt_mn(p.get("cashFlowFinancingMn"))),
    ]
    headers = ["Particulars"] + [_plabel(p) for p in periods]
    rows = []
    for label, fn in rows_spec:
        row = [label]
        for p in periods:
            row.append(fn(p, iss.derived(p)))
        rows.append(row)
    n = len(headers)
    table(doc, headers, rows, widths_in=[2.6] + [(CONTENT_W_IN - 2.6) / max(n - 1, 1)] * (n - 1),
          size=BODY_PT - 0.5, align_cells=["left"] + ["center"] * (n - 1))
    para(doc, "Notes:", bold=True, align="left", space_before=2)
    for note in [
        "(1) Net Worth means the aggregate value of the paid-up share capital and all reserves created out of the "
        "profits and securities premium account and debit or credit balance of profit and loss account, after "
        "deducting the aggregate value of the accumulated losses, deferred expenditure and miscellaneous "
        "expenditure not written off, but does not include reserves created out of revaluation of assets, "
        "write-back of depreciation and amalgamation, in accordance with Regulation 2(1)(hh) of the SEBI ICDR "
        "Regulations.",
        "(2) EBITDA is calculated as restated profit before tax plus finance costs and depreciation and "
        "amortisation expense, less other income.",
        "(3) Profit for the year/ period is the restated profit after tax as per the Restated Financial Information.",
        "(4) Basic earnings per share = restated profit for the year/ period attributable to equity shareholders "
        "divided by the weighted average number of Equity Shares outstanding during the year/ period, in "
        f"accordance with {eps_standard}.",
        "(5) Diluted earnings per share = restated profit for the year/ period attributable to equity shareholders "
        "divided by the weighted average number of Equity Shares outstanding during the year/ period, adjusted "
        f"for the effects of all dilutive potential Equity Shares, in accordance with {eps_standard}.",
        "(6) Net Asset Value per Equity Share = Net Worth divided by the number of Equity Shares outstanding at "
        "the end of the year/ period.",
        "(7) Total Borrowings is the sum of non-current and current borrowings.",
        "(8) Return on Net Worth is calculated as restated profit after tax as a percentage of Net Worth.",
    ]:
        footnote(doc, note)
    _xref(doc, "Restated Financial Information” and “Other Financial Information", iss)


def _s7_kpis(doc, iss: Issuer):
    heading(doc, "7. Summary of Key Performance Indicators")
    periods = iss.periods()
    para(doc, "The table below sets out our key financial and operational metrics for " + _periods_phrase(periods) + ":")
    kpis = iss.financials.get("kpis") or []
    headers = ["Particulars", "Units"] + [_pshort(p) for p in periods]
    rows = []
    groups = [("operational", "Operational KPIs"), ("financial-gaap", "Financial KPIs – GAAP Measures"),
              ("financial-nongaap", "Financial KPIs – Non-GAAP Measures")]
    n = len(headers)
    t = table(doc, headers, [], widths_in=[2.5, 0.9] + [(CONTENT_W_IN - 3.4) / max(n - 2, 1)] * (n - 2),
              size=BODY_PT - 0.5, align_cells=["left", "center"] + ["center"] * (n - 2))
    note_no = 0
    notes = []
    from .docx_helpers import _fill_cell
    for kind, label in groups:
        grp = [k for k in kpis if k.get("kind") == kind]
        if not grp:
            continue
        add_group_row(t, label)
        for k in grp:
            note_no += 1
            name = k.get("name", PLACEHOLDER)
            notes.append(f"({note_no}) {k.get('definition', name)}")
            cells = t.add_row().cells
            vals = [f"{name}({note_no})", k.get("unit", PLACEHOLDER)] + [
                fmt_num((k.get("byPeriod") or {}).get(p.get("periodId"))) for p in periods]
            for j, v in enumerate(vals):
                _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center")
    para(doc, "Notes:", bold=True, align="left", space_before=2)
    for nt in notes:
        footnote(doc, nt)
    kc = iss.financials.get("kpiCertification") or {}
    footnote(doc, bp.cert_footnote(iss, "KPI") + (
        f" The Audit Committee, pursuant to its resolution dated {fmt_date_long(kc.get('auditCommitteeResolutionDate'))}, "
        f"has confirmed that the Company has not disclosed any KPIs to any investors at any point of time during "
        f"the three years preceding the date of the {iss.doc_name}, other than as disclosed in this section."
        if kc.get("auditCommitteeResolutionDate") else ""), italic=True)
    _xref(doc, "Definitions and Abbreviations – Key Performance Indicators", iss)


def _s8_risks(doc, iss: Issuer, narr: dict | None = None):
    heading(doc, "8. Risk Factors")
    para(doc, f"The following are the top 10 internal risk factors as disclosed in the {iss.doc_name}:")
    if narr:
        rf = narr["sections"][1]
        for i, p in enumerate(rf["paragraphs"][:10], 1):
            para(doc, f"{i}. {p['text']}", space_after=3)
        _ai_audit_footnote(doc, rf)
    else:
        top10 = ((iss.d.get("riskFactors") or {}).get("top10")) or []
        for i, rf in enumerate(top10[:10], 1):
            para(doc, f"{i}. {rf.get('text', PLACEHOLDER)}", space_after=3)
    para(doc, f"For further details of the risks applicable to us, see “Risk Factors” on page {PLACEHOLDER} of "
              f"the {iss.doc_name}. Investors are advised to read the risk factors carefully before making an "
              f"investment decision in the {iss.offer_word}.", space_before=2)


def _s9_waca(doc, iss: Issuer):
    heading(doc, "9. The details of weighted average cost of acquisition of shares for Promoters and Selling "
                 "Shareholders")
    fv = iss.face_value
    holders = [h for h in (iss.capital.get("holders") or [])
               if h.get("category") == "promoter" or h.get("isSellingShareholder")]
    rows = [[h.get("name", PLACEHOLDER), fmt_shares(h.get("shares")), fmt_num(h.get("waca")),
             "Nil" if not h.get("sharesAcquiredLast1Yr") else fmt_shares(h["sharesAcquiredLast1Yr"]),
             fmt_num(h.get("wacaLast1Yr"))]
            for h in holders]
    table(doc, ["Name", f"Number of Equity Shares of face value of ₹ {fv} each held as on the date of the "
                        + iss.doc_name,
                f"Weighted average cost of acquisition per Equity Share (in ₹)*",
                "Number of Equity Shares acquired in the last one year",
                "Weighted average cost of acquisition per Equity Share acquired in the last one year (in ₹)*"],
          rows, widths_in=[1.5, 1.6, 1.4, 1.4, 1.5], size=BODY_PT - 0.5,
          align_cells=["left"] + ["center"] * 4)
    footnote(doc, "* " + bp.cert_footnote(iss, "WACA") + " The number of Equity Shares and weighted average "
             "cost of acquisition per Equity Share is calculated after giving effect to corporate actions, "
             "including bonus issues and splits, if any.", italic=True)

    para(doc, f"Weighted average cost of acquisition of all Equity Shares transacted in the one year, eighteen "
              f"months and three years preceding the date of the {iss.doc_name}:", space_before=5, bold=True,
         align="left")
    pw = iss.capital.get("periodWaca") or {}
    price_word = "Cap Price" if iss.is_book_built else f"{iss.offer_word} Price"
    rows = []
    for key, label in [("last1Yr", f"Last one year preceding the date of the {iss.doc_name}"),
                       ("last18Mo", f"Last eighteen months preceding the date of the {iss.doc_name}"),
                       ("last3Yr", f"Last three years preceding the date of the {iss.doc_name}")]:
        d = pw.get(key) or {}
        rng = (f"{fmt_num(d.get('rangeLow'))} – {fmt_num(d.get('rangeHigh'))}"
               if d else PLACEHOLDER)
        rows.append([label, fmt_num(d.get("waca")), PLACEHOLDER, rng])
    table(doc, ["Period", "Weighted average cost of acquisition per Equity Share (in ₹)^",
                f"{price_word} is ‘X’ times the weighted average cost of acquisition*",
                "Range of acquisition price per Equity Share: lowest price – highest price (in ₹)^"],
          rows, widths_in=[2.6, 1.5, 1.6, 1.7], size=BODY_PT - 0.5,
          align_cells=["left"] + ["center"] * 3)
    footnote(doc, "* Subject to finalisation of the Basis of Allotment; to be updated upon finalisation of the "
                  f"{price_word}.", italic=True)
    footnote(doc, "^ " + bp.cert_footnote(iss, "WACA"), italic=True)
    _xref(doc, "Capital Structure", iss)


def _s10_board(doc, iss: Issuer):
    heading(doc, "10. Board of Directors and Key Managerial Personnel")
    para(doc, "The names and designations of the members of the Board of Directors and the Key Managerial "
              "Personnel are set forth below:")
    t = table(doc, ["S. No.", "Name", "Designation"], [], widths_in=[0.6, 2.6, 4.2],
              size=BODY_PT - 0.5, align_cells=["center", "left", "left"])
    add_group_row(t, "Board of Directors")
    from .docx_helpers import _fill_cell
    kmp_star = False
    for i, d in enumerate(iss.people.get("directors") or [], 1):
        cells = t.add_row().cells
        name = d.get("name", PLACEHOLDER) + ("*" if d.get("isKmp") else "") + ("**" if d.get("nomineeOf") else "")
        kmp_star = kmp_star or d.get("isKmp", False)
        for j, v in enumerate([f"{i}.", name, d.get("designation", PLACEHOLDER)]):
            _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="center" if j == 0 else "left")
    add_group_row(t, "Key Managerial Personnel (other than our Executive Directors)")
    for i, k in enumerate(iss.people.get("kmp") or [], 1):
        cells = t.add_row().cells
        for j, v in enumerate([f"{i}.", k.get("name", PLACEHOLDER), k.get("designation", PLACEHOLDER)]):
            _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="center" if j == 0 else "left")
    if kmp_star:
        footnote(doc, "* Also a Key Managerial Personnel.", italic=True)
    for d in (iss.people.get("directors") or []):
        if d.get("nomineeOf"):
            footnote(doc, f"** Nominee director of {d['nomineeOf']}.", italic=True)
            break
    _xref(doc, "Our Management", iss)


def _s11_auditor(doc, iss: Issuer):
    heading(doc, "11. Auditor Qualifications")
    aq = iss.financials.get("auditorQualifications") or {"status": "none"}
    basis = "Consolidated " if iss.financials.get("basis") == "consolidated" else ""
    if aq.get("status") == "none":
        para(doc, f"There are no qualifications of the Statutory Auditor which have not been given effect to in "
                  f"the Restated {basis}Financial Information.")
    else:
        para(doc, f"Except as stated in {aq.get('detail', PLACEHOLDER)}, there are no qualifications of the "
                  f"Statutory Auditor which have not been given effect to in the Restated {basis}Financial "
                  f"Information.")


def _s12_litigation(doc, iss: Issuer):
    heading(doc, "12. Summary table of outstanding litigations")
    para(doc, f"A summary of outstanding litigation proceedings involving our Company, "
              f"{'Subsidiaries, ' if iss.people.get('subsidiaries') else ''}Directors, Promoters, Key Managerial "
              f"Personnel and Senior Management as on the date of the {iss.doc_name}, in accordance with the "
              f"SEBI ICDR Regulations and the Materiality Policy, is provided below:")
    lits = iss.legal.get("litigation") or []

    def agg(entity, direction, category):
        matches = [l for l in lits if l.get("entityClass") == entity and l.get("direction") == direction
                   and l.get("category") == category]
        if not matches:
            return "Nil" if category != "sebi_exchange_disciplinary_5yr" or entity == "promoters" else "NA"
        counts = [l.get("count") for l in matches]
        if all(isinstance(c, str) for c in counts):
            return counts[0]
        return str(sum(c for c in counts if isinstance(c, int)))

    def amt(entity, direction):
        matches = [l for l in lits if l.get("entityClass") == entity and l.get("direction") == direction]
        vals = [l.get("amountMn") for l in matches if l.get("amountMn") is not None]
        nums = [v for v in vals if isinstance(v, (int, float))]
        if any(v == "Not Quantifiable" for v in vals):
            return "Not Quantifiable"
        return fmt_mn(sum(nums)) if nums else "Nil"

    entity_classes = [("company", "Company")]
    if iss.people.get("subsidiaries"):
        entity_classes.append(("subsidiaries", "Subsidiaries"))
    entity_classes += [("directors", "Directors (other than our Promoters)"),
                       ("promoters", "Promoters"),
                       ("kmp", "Key Managerial Personnel (other than our Promoters and Directors)"),
                       ("senior_management", "Senior Management")]
    headers = ["Name of entity", "Criminal proceedings", "Tax proceedings",
               "Statutory or regulatory proceedings",
               "Disciplinary actions including penalty imposed by SEBI or the Stock Exchanges against our "
               "Promoters in the last five years, including outstanding actions",
               "Material civil litigations#", "Aggregate amount involved (₹ in million)*"]
    cats = ["criminal", "tax", "statutory_regulatory", "sebi_exchange_disciplinary_5yr", "material_civil"]
    n = len(headers)
    t = table(doc, headers, [], widths_in=[1.35, 0.85, 0.8, 0.95, 1.6, 0.95, 0.9],
              size=BODY_PT - 1, align_cells=["left"] + ["center"] * (n - 1))
    from .docx_helpers import _fill_cell
    for key, label in entity_classes:
        add_group_row(t, label)
        for direction, dl in [("by", "By"), ("against", "Against")]:
            cells = t.add_row().cells
            who = {"company": "our Company", "subsidiaries": "our Subsidiaries",
                   "directors": "our Directors", "promoters": "our Promoters",
                   "kmp": "our KMP", "senior_management": "our Senior Management"}[key]
            vals = [f"{dl} {who}"] + [
                ("NA" if (direction == "by" and c != "criminal") else agg(key, direction, c)) for c in cats
            ] + [amt(key, direction)]
            for j, v in enumerate(vals):
                _fill_cell(cells[j], v, size=BODY_PT - 1, align="left" if j == 0 else "center")
    footnote(doc, "* To the extent quantifiable.", italic=True)
    footnote(doc, "# In accordance with the Materiality Policy.", italic=True)
    if iss.legal.get("groupCompanyLitigationStatement", True):
        para(doc, f"As on the date of the {iss.doc_name}, there are no outstanding litigation proceedings "
                  f"involving our Group Companies which may have a material impact on our Company.",
             space_before=3)
    _xref(doc, "Outstanding Litigation and Material Developments", iss)


_CFO_RE = re.compile(r"chief financial officer|\bcfo\b", re.IGNORECASE)


def _s13_declaration(doc, iss: Issuer):
    heading(doc, "13. Declaration")
    for p in _declaration_text(iss):
        para(doc, p)
    _declaration_table(doc, iss)


def _declaration_table(doc, iss: Issuer):
    """The reference's own signature convention: 'Sd/-', a blank line, the signatory's
    '(Name)', designation, and DIN or membership number — never a scanned signature
    image. This is a deliberate near-duplicate of prospectus.py's function of the same
    name, not an oversight: preview.py's live-preview test only ever monkey-patches
    para/table/title_bar on the module that calls them, so a version centralized in
    docx_helpers.py would silently bypass that patch. See this plan's Global
    Constraints and every other duplicated dap.py/prospectus.py pair (_addr/dap_addr,
    _intermediary_table/_intermediaries_table) for the same reason."""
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
    para(doc, f"Date: {_draft(iss)}", bold=True, align="left", space_before=4, space_after=1)
    para(doc, f"Place: {city}", bold=True, align="left", space_after=2)


def _closing(doc, iss: Issuer):
    para(doc, "", space_after=4)
    for legend in bp.closing_legends(iss):
        para(doc, legend, bold=True, space_after=6)


# ---------------------------------------------------------------- small utils

def _addr(a: dict, oneline: bool = False) -> str:
    a = a or {}
    if not a:
        return PLACEHOLDER
    parts = [a.get("line1"), a.get("line2"), a.get("city"),
             f"{a.get('state', '')} {a.get('pincode', '')}".strip(), a.get("country", "India")]
    return ", ".join(x for x in parts if x)


def _size_text(shares, amount_mn, fv: str) -> str:
    sh = fmt_shares(shares) if shares else PLACEHOLDER
    amt = fmt_mn(amount_mn) if amount_mn else PLACEHOLDER
    return (f"Up to {sh} Equity Shares of face value of ₹ {fv} each aggregating up to "
            f"₹ {amt} million")


def _pshort(p: dict) -> str:
    return p.get("shortLabel") or p.get("periodId") or PLACEHOLDER


def _plabel(p: dict) -> str:
    return p.get("label") or p.get("shortLabel") or p.get("periodId") or PLACEHOLDER


def _periods_phrase(periods: list[dict]) -> str:
    labels = [p.get("phraseLabel") or _plabel(p) for p in periods]
    if not labels:
        return PLACEHOLDER
    if len(labels) == 1:
        return labels[0]
    return ", ".join(labels[:-1]) + " and " + labels[-1]


def _compose_bio(p: dict, iss: Issuer) -> str:
    pr = p.get("pronoun", "He")
    name = p.get("name", PLACEHOLDER)
    bits = []
    desigs = p.get("designations") or []
    if desigs:
        bits.append(f"{name} is one of our Promoters and the {join_names(desigs)} of our Company.")
    else:
        bits.append(f"{name} is one of our Promoters.")
    if p.get("kind") in ("body_corporate", "llp"):
        cd = p.get("corporateDetail") or {}
        return (f"{name} was incorporated on {fmt_date_long(cd.get('incorporationDate'))}. Its registered "
                f"office is located at {cd.get('registeredOffice', PLACEHOLDER)}. It is primarily engaged in "
                f"{cd.get('businessDescription', PLACEHOLDER)}.")
    if p.get("qualifications"):
        bits.append(f"{pr} holds " + join_names(p["qualifications"]).replace(" AND ", " and ") + ".")
    if p.get("priorAssociations"):
        bits.append(f"Prior to joining our Company, {pr.lower()} was associated with "
                    + join_names(p["priorAssociations"]).replace(" AND ", " and ") + ".")
    if p.get("experienceYears"):
        bits.append(f"{pr} has over {int(p['experienceYears'])} years of experience in "
                    f"{p.get('experienceDomain', 'the industry')}.")
    if p.get("associatedSince"):
        bits.append(f"{pr} has been associated with our Company since {p['associatedSince']}.")
    if p.get("responsibilities"):
        bits.append(f"{pr} is responsible for {p['responsibilities']}.")
    return " ".join(bits)
