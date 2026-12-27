"""Draft Abridged Prospectus builder: Issuer model -> DOCX per docs/FORMAT-BLUEPRINT.md.

Layout: front header block -> preamble (QR) -> 12 numbered sections -> closing legends.
Every price/allotment-dependent value renders as [●]. All derived metrics recomputed
from base data in model.derived() — nothing hand-copied.
"""
from __future__ import annotations

from typing import Iterator

from docx.shared import Inches

from .. import boilerplate as bp
from .. import policy
from ..entries import listed
from ..model import (PLACEHOLDER, Issuer, fmt_date_long, fmt_mn, fmt_num,
                     fmt_pct, fmt_rupees, fmt_shares, join_names, say)
from . import parts
from .docx_helpers import (BANNER_PT, BODY_PT, COLOR_LINK, CONTENT_W_IN, SMALL_PT, _fill_cell,
                           add_group_row, asset_frame, draft_note, footnote, heading, new_document,
                           page_break, para, qr_beside, table, title_bar)
from .prospectus_bp import declaration as _declaration_text

XREF = "For further details, see “{chapter}” on page {pg} of the {doc}."


def build_dap(iss: Issuer, out_path: str, *, use_ai_narrative: bool = False, doc=None) -> str:
    """Write the abridged prospectus to `out_path`, or say it to `doc` (see preview.Record)."""
    doc = doc if doc is not None else new_document(iss)
    from ..ai import narrative as narrative_mod
    narr = narrative_mod.for_document(iss, use_ai_narrative)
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


def _xref(doc, chapter: str, iss: Issuer, pg: str = PLACEHOLDER):
    para(doc, XREF.format(chapter=chapter, pg=pg, doc=iss.doc_name), space_before=2)


def _sub(doc, text: str):
    para(doc, text, size=BODY_PT, bold=True, underline=True, align="left",
         space_before=4, space_after=2)


# ---------------------------------------------------------------- header block

def _header_block(doc, iss: Issuer):
    idn = iss.identity
    para(doc, iss.legal_name.upper(), size=BANNER_PT, bold=True, align="center", space_after=1)
    para(doc, f"CORPORATE IDENTITY NUMBER: {say(idn, 'cin')}", size=BODY_PT, bold=True,
         align="center", space_after=3)

    parts.contacts(doc, iss)
    para(doc, "OUR PROMOTERS: " + (join_names(iss.promoter_names).upper() or PLACEHOLDER),
         bold=True, align="center", space_before=3, space_after=3)

    # details of the offer
    title_bar(doc, f"DETAILS OF THE {iss.offer_word.upper()} TO THE PUBLIC")
    offer = parts.offer(iss)
    table(doc,
          ["TYPE", "FRESH ISSUE SIZE", "OFFER FOR SALE SIZE", f"TOTAL {iss.offer_word.upper()} SIZE",
           "ELIGIBILITY AND SHARE RESERVATION"],
          [[offer["type"], offer["fresh"], offer["sale"], offer["total"], bp.eligibility_cell(iss)]],
          widths_in=[0.85, 1.25, 1.25, 1.25, 2.8], size=BODY_PT - 0.5)
    ppf = bp.pre_ipo_footnote(iss)

    parts.selling_shareholders(doc, iss)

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
    if iss.is_sme:
        title_bar(doc, f"MARKET MAKER TO THE {iss.offer_word.upper()}")
        _intermediary_table(doc, [iss.intermediaries.get("marketMaker") or {}])

    parts.programme(doc, iss)
    if ppf:
        footnote(doc, "# " + ppf, italic=True)


def _intermediary_table(doc, items: list[dict]):
    rows = [[say(it, "name") + (f"\n(formerly {it['formerName']})" if it.get("formerName") else ""),
             say(it, "contactPerson"),
             (f"Email: {say(it, 'email')}\nTelephone: {say(it, 'telephone')}", {"color": COLOR_LINK})]
            for it in items]
    table(doc, ["NAME", "CONTACT PERSON", "EMAIL AND TELEPHONE"], rows,
          widths_in=[3.0, 1.6, 2.8], size=BODY_PT - 0.5)


# ---------------------------------------------------------------- preamble

def _preamble(doc, iss: Issuer):
    para(doc, bp.preamble_title(iss), bold=True, align="center", space_after=8)
    p1, p2 = bp.preamble_paras(iss)
    qr_caption = bp.qr_caption(iss)
    url = iss.offer.get("qrCodeUrl")
    if url:
        qr_beside(doc, url, qr_caption, p1)
    else:
        asset_frame(doc, "QR code to the draft offer document", "the Company, once the draft is hosted")
        para(doc, p1)
    para(doc, p2, space_before=6)


# ---------------------------------------------------------------- sections 1-12

def _s1_business(doc, iss: Issuer, narr: dict):
    b = iss.business
    heading(doc, "1. Summary of the primary business")
    if text := narr.get("business-overview"):       # written for the full document: here as much of it as there is room for
        room = policy.value("dap_business_words") - _words(_business_details, iss)
        for i, p in enumerate(text["paragraphs"]):
            room -= len(p["text"].split())
            if i and room < 0:
                break
            para(doc, p["text"])
        draft_note(doc, text)
    else:
        para(doc, say(b, "overview"))
    _business_details(doc, iss)


def _business_details(doc, iss: Issuer):
    b = iss.business
    _sub(doc, "a. Business Overview – Products and Services")
    for v in b.get("verticals") or [{}]:
        para(doc, f"{say(v, 'name')}: {say(v, 'description')}" if v else PLACEHOLDER)

    _sub(doc, "b. Industries Served and Typical Customers")
    para(doc, parts.customers(iss))

    _sub(doc, "c. Segment Reporting and Revenue Contribution")
    parts.segments(doc, iss)
    _xref(doc, "Restated Financial Information – Segment Information", iss)

    _sub(doc, "d. Key Geographies Served")
    para(doc, parts.geography(iss))

    _sub(doc, "e. Revenue Concentration Among Top 5 Customers")
    parts.concentration(doc, iss)
    para(doc, "")

    _sub(doc, "f. Key Manufacturing and Other Facilities")
    offices = [f"Our Registered Office is located at {parts.address(iss.identity.get('registeredOffice'))}."]
    if iss.identity.get("corporateOffice"):
        offices.append(f"Our Corporate Office is located at {parts.address(iss.identity['corporateOffice'])}.")
    para(doc, " ".join(offices + parts.facilities(iss)))

    _sub(doc, "g. Business Strengths and Strategies")
    para(doc, "Strengths:", bold=True, align="left")
    for s in (b.get("strengths") or [{}]):
        text = say(s, "text")
        if s.get("sourcedClaim"):
            text += f" (Source: {say(iss.industry, 'reportSource')})"
        para(doc, "• " + text, align="left", space_after=1)
    para(doc, "Strategies:", bold=True, align="left", space_before=3)
    for s in (b.get("strategies") or [PLACEHOLDER]):
        para(doc, "• " + (s or PLACEHOLDER), align="left", space_after=1)
    _xref(doc, "Our Business – Competitive Strengths” and “Our Business – Our Strategies", iss)


def _words(write, *args) -> int:
    """How much running text a part of the document has. Its headings, tables and references to the full document do not count."""
    from .preview import Record
    doc = Record()
    write(doc, *args)
    return sum(len(b["text"].split()) for b in doc.blocks()
               if b["kind"] == "para" and not b["bold"] and not b["text"].startswith(XREF.split(",")[0]))


def _length(value) -> int:
    """How many words were entered in a field, or in all the entries of a list."""
    if isinstance(value, (dict, list)):
        return sum(map(_length, value.values() if isinstance(value, dict) else value))
    return len(value.split()) if isinstance(value, str) else 0


_BUSINESS = {"overview": "the overview", "verticals": "what you sell", "facilities": "your facilities", "strengths": "your strengths", "strategies": "your strategies"}


def summaries(iss: Issuer) -> Iterator[tuple[str, int, str, dict[str, str]]]:
    """The summaries the law limits: what each is, how many words it has, the figure of the law, and the fields its words
    come from with what they are called, the longest first."""
    from ..ai import narrative as narrative_mod
    long = sorted((k for k in _BUSINESS if iss.business.get(k)), key=lambda k: -_length(iss.business[k]))
    yield ("The summary of your business", _words(_s1_business, iss, narrative_mod.for_document(iss, False)), "dap_business_words",
           {f"business.{k}": _BUSINESS[k] for k in long[:3]})
    yield "The summary of your industry", _words(_s2_industry, iss), "dap_industry_words", {"industry.summaryParagraphs": "the summary"}
    for i, p in enumerate(iss.people.get("promoters") or []):
        yield (f"The description of {say(p, 'name')}", _length(parts.promoter_bio(p)), "dap_promoter_words",
               {f"people.promoters[{i}]" + (".bio" if p.get("bio") else ""): "the description"})
    for i, ob in enumerate(iss.objects.get("items") or []):
        yield (f"The summary of the object “{say(ob, 'particulars')}”", _length(ob.get("briefDescription")), "dap_object_words",
               {f"objects.items[{i}].briefDescription": "the summary"})


def _s2_industry(doc, iss: Issuer):
    ind = iss.industry
    heading(doc, f"2. Summary of the Industry (Source: {say(ind, 'reportSource')})")
    for p in ind.get("summaryParagraphs") or [PLACEHOLDER]:
        para(doc, p)
    _xref(doc, "Industry Overview", iss)


def _s3_promoters(doc, iss: Issuer):
    heading(doc, "3. Promoters")
    names = iss.promoter_names
    para(doc, f"The Promoter{'s' if len(names) > 1 else ''} of our Company "
              f"{'are' if len(names) > 1 else 'is'} {listed(names) if names else PLACEHOLDER}.")
    for p in (iss.people.get("promoters") or []):
        para(doc, say(p, "name"), bold=True, align="left", space_before=3)
        para(doc, parts.promoter_bio(p))
    _xref(doc, "Our Promoters and Promoter Group” and “Our Management", iss)


def _s4_objects(doc, iss: Issuer):
    heading(doc, f"4. Objects of the {iss.offer_word}")
    if iss.no_new_shares:
        para(doc, parts.nothing_raised(iss))
        _xref(doc, f"Objects of the {iss.offer_word}", iss)
        return
    para(doc, f"Our Company proposes to utilise the Net Proceeds towards funding the following objects:")
    rows = [[f"{i}.", say(ob, "particulars"), say(ob, "briefDescription"), fmt_mn(ob.get("amountMn"))]
            for i, ob in enumerate(iss.uses_of_proceeds() or [{}], 1)]
    rows.append(["", ("Net Proceeds", {"bold": True}), "", fmt_mn(iss.net_proceeds_mn())])
    table(doc, ["Sr. No.", "Particulars", "Brief description", "Estimated amount to be funded from the Net Proceeds (₹ in million)"],
          rows, widths_in=[0.5, 1.9, 3.4, 1.6], size=BODY_PT - 0.5,
          align_cells=["center", "left", "left", "center"])
    footnote(doc, f"(1) To be finalised upon determination of the {iss.offer_word} Price and updated in the "
                  f"Prospectus prior to filing with the RoC. {parts.general_purposes(iss)[0]}", italic=True)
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
    w, low, high = iss.offer_word, *map(fmt_rupees, iss.price_range())
    headers = ["S. No.", "Name of the Shareholder",
               f"Pre-{w}: No. of Equity Shares of face value of ₹ {iss.face_value} each",
               f"Pre-{w} shareholding (%)"]
    if iss.is_book_built:
        headers += [f"Post-{w} at the lower end of the Price Band (₹ {low}): No. of Equity Shares*", "% of shareholding*",
                    f"Post-{w} at the upper end of the Price Band (₹ {high}): No. of Equity Shares*", "% of shareholding*"]
        widths = [0.4, 1.5, 1.1, 0.9, 1.1, 0.7, 1.1, 0.6]
    else:
        headers += [f"Post-{w}: No. of Equity Shares*", "% of shareholding*"]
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
        if key == "promoter" and not grp:
            grp = [{}]
        if not grp:
            continue
        add_group_row(t, label)
        for i, h in enumerate(grp, 1):
            cells = t.add_row().cells
            sh = h.get("shares")
            after = [iss.held_after(h, high=end) for end in ((False, True) if iss.is_book_built else (False,))]
            vals = [f"{i}.", say(h, "name"), fmt_shares(sh),
                    fmt_pct(sh / total * 100) if (sh is not None and total) else PLACEHOLDER]
            vals += [x for shares, pct in after for x in (fmt_shares(shares), fmt_pct(pct))]
            for j, v in enumerate(vals):
                _fill_cell(cells[j], v, size=BODY_PT - 1,
                           align="left" if j == 1 else "center")
                cells[j].width = Inches(widths[j])
    footnote(doc, f"* {parts.AFTER_THE_ISSUE} To be updated prior to filing of the Prospectus with the RoC, based on the actual "
                  "subscription and subject to finalisation of the Basis of Allotment.", italic=True)
    _xref(doc, "Capital Structure", iss)


def _s6_financials(doc, iss: Issuer):
    basis = parts.basis(iss)
    heading(doc, f"6. Summary of Restated {basis}Financial Information")
    periods = iss.periods()
    para(doc, f"The following details are derived from the Restated {basis}Financial Information as at and for "
              + _periods_phrase(periods) + ":")
    para(doc, "(₹ in million, unless otherwise stated)", italic=True, align="right", space_after=1, size=SMALL_PT + 0.5)
    eps_standard = parts.standard(iss, "earnings per share")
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
    headers = ["Particulars", "Units"] + [parts.short(p) for p in periods]
    groups = {"operational": "Operational KPIs", "financial-gaap": "Financial KPIs – GAAP Measures",
              "financial-nongaap": "Financial KPIs – Non-GAAP Measures", None: f"KPIs – {PLACEHOLDER}"}
    n = len(headers)
    t = table(doc, headers, [], widths_in=[2.5, 0.9] + [(CONTENT_W_IN - 3.4) / max(n - 2, 1)] * (n - 2),
              size=BODY_PT - 0.5, align_cells=["left", "center"] + ["center"] * (n - 2))
    notes = []
    for kind, label in groups.items():
        grp = [k for k in kpis if (k.get("kind") if k.get("kind") in groups else None) == kind] or ([] if kpis or kind else [{}])
        if not grp:
            continue
        add_group_row(t, label)
        for k in grp:
            name = say(k, "name")
            notes.append(f"({len(notes) + 1}) {k.get('definition') or name}")
            cells = t.add_row().cells
            vals = [f"{name}({len(notes)})", say(k, "unit")] + [
                fmt_num((k.get("byPeriod") or {}).get(p.get("periodId"))) for p in periods]
            for j, v in enumerate(vals):
                _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="left" if j == 0 else "center")
    para(doc, "Notes:", bold=True, align="left", space_before=2)
    for nt in notes:
        footnote(doc, nt)
    kc = iss.financials.get("kpiCertification") or {}
    approved = kc.get("auditCommitteeResolutionDate")
    footnote(doc, bp.cert_footnote(iss, "KPI") + (
        f" The Audit Committee, pursuant to its resolution dated {fmt_date_long(approved)}, has confirmed that the Company has not disclosed any KPIs to any investors "
        f"at any point of time during the three years preceding the date of the {iss.doc_name}, other than as disclosed in this section." if approved else
        f" Approval of the KPIs by the Audit Committee, and its confirmation that no others were disclosed to investors in the last three years: {PLACEHOLDER}."), italic=True)
    _xref(doc, "Definitions and Abbreviations – Key Performance Indicators", iss)


def _s8_risks(doc, iss: Issuer, narr: dict):
    heading(doc, "8. Risk Factors")
    para(doc, f"The following are the top 10 internal risk factors as disclosed in the {iss.doc_name}:")
    text = narr.get("risk-factors")
    told = [] if text and not text.get("adds") else [say(r, "text") for r in (iss.d.get("riskFactors") or {}).get("top10") or []]
    own = len(told)
    told += [p["text"] for p in text["paragraphs"]] if text else []
    for i, risk in enumerate(told[:10] or [PLACEHOLDER], 1):
        para(doc, f"{i}. {risk}", space_after=3)
    if text and own < min(10, len(told)):
        draft_note(doc, text)
    para(doc, f"For further details of the risks applicable to us, see “Risk Factors” on page {PLACEHOLDER} of "
              f"the {iss.doc_name}. Investors are advised to read the risk factors carefully before making an "
              f"investment decision in the {iss.offer_word}.", space_before=2)


def _s9_waca(doc, iss: Issuer):
    heading(doc, "9. The details of weighted average cost of acquisition of shares for Promoters and Selling "
                 "Shareholders")
    parts.paid_for_shares(doc, iss)
    _xref(doc, "Capital Structure", iss)


def _s10_board(doc, iss: Issuer):
    heading(doc, "10. Board of Directors and Key Managerial Personnel")
    para(doc, "The names and designations of the members of the Board of Directors and the Key Managerial "
              "Personnel are set forth below:")
    t = table(doc, ["S. No.", "Name", "Designation"], [], widths_in=[0.6, 2.6, 4.2],
              size=BODY_PT - 0.5, align_cells=["center", "left", "left"])
    directors = iss.people.get("directors") or []
    nominated_by = [d["nomineeOf"] for d in directors if d.get("nomineeOf")]
    for label, people in (("Board of Directors", directors),
                          ("Key Managerial Personnel (other than our Executive Directors)", iss.people.get("kmp") or [])):
        add_group_row(t, label)
        for i, d in enumerate(people or [{}], 1):
            cells = t.add_row().cells
            stars = ("*" if d.get("isKmp") else "") + ("**" if d.get("nomineeOf") else "")
            for j, v in enumerate([f"{i}.", say(d, "name") + stars, say(d, "designation")]):
                _fill_cell(cells[j], v, size=BODY_PT - 0.5, align="center" if j == 0 else "left")
    if any(d.get("isKmp") for d in directors):
        footnote(doc, "* Also a Key Managerial Personnel.", italic=True)
    if nominated_by:
        footnote(doc, f"** Nominee director of {listed(nominated_by)}.", italic=True)
    _xref(doc, "Our Management", iss)


def _s11_auditor(doc, iss: Issuer):
    heading(doc, "11. Auditor Qualifications")
    para(doc, parts.auditor(iss))


def _s12_litigation(doc, iss: Issuer):
    heading(doc, "12. Summary table of outstanding litigations")
    para(doc, f"A summary of outstanding litigation proceedings involving our Company, "
              f"{'Subsidiaries, ' if iss.people.get('subsidiaries') else ''}Directors, Promoters, Key Managerial "
              f"Personnel and Senior Management as on the date of the {iss.doc_name}, in accordance with the "
              f"SEBI ICDR Regulations and the Materiality Policy, is provided below:")
    parts.litigation(doc, iss)
    para(doc, parts.group_company_cases(iss), space_before=3)
    _xref(doc, "Outstanding Litigation and Material Developments", iss)


def _s13_declaration(doc, iss: Issuer):
    heading(doc, "13. Declaration")
    for p in _declaration_text(iss):
        para(doc, p)
    parts.signatures(doc, iss)


def _closing(doc, iss: Issuer):
    para(doc, "", space_after=4)
    for legend in bp.closing_legends(iss):
        para(doc, legend, bold=True, space_after=6)


# ---------------------------------------------------------------- small utils


def _plabel(p: dict) -> str:
    return p.get("label") or p.get("shortLabel") or p.get("periodId") or PLACEHOLDER


def _periods_phrase(periods: list[dict]) -> str:
    labels = [p.get("phraseLabel") or _plabel(p) for p in periods]
    if not labels:
        return PLACEHOLDER
    if len(labels) == 1:
        return labels[0]
    return ", ".join(labels[:-1]) + " and " + labels[-1]


