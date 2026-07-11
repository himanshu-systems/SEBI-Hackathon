"""All validation rules. Constants and citations from research/00-REGULATORY-RULEBOOK.md.

Monetary constants are in ₹ million. Fiscal-only checks use periods with kind == 'fiscal'.
"""
from __future__ import annotations

import datetime as dt

from ..model import Issuer, fmt_mn, fmt_shares
from .engine import make, rule

# --- constants (₹ mn) -------------------------------------------------------
MAX_POST_ISSUE_PAIDUP = 250.0          # ₹25 cr — Reg 229 ICDR
MIN_OPERATING_PROFIT = 10.0            # ₹1 cr in 2 of 3 preceding FYs — Mar 2025 amendment
OFS_MAX_PCT_OF_ISSUE = 0.20            # Reg 230(1)
OFS_MAX_PCT_OF_HOLDING = 0.50          # Reg 230(1)
GCP_MAX_PCT = 0.15                     # SME GCP cap — 2025 amendment
GCP_MAX_ABS = 100.0                    # ₹10 cr
PRE_IPO_MAX_PCT_OF_FI = 0.20
MIN_TRACK_RECORD_YEARS = 3
BSE_MIN_NET_WORTH = 10.0               # ₹1 cr in each of preceding 2 FYs
BSE_MIN_NTA = 30.0                     # ₹3 cr last FY
TOL = 0.011                            # ₹ mn tolerance for arithmetic ties (rounding)


def _fiscals(iss: Issuer) -> list[dict]:
    return [p for p in iss.periods() if p.get("kind") == "fiscal"][:3]


# ============================================================== ELIGIBILITY

@rule("EL-01", "ELIGIBILITY", "Reg 229, Chapter IX, SEBI ICDR Regulations",
      "Post-issue paid-up capital ≤ ₹25 crore")
def el_paidup(iss, ):
    meta = el_paidup._meta
    if not iss.is_sme:
        return make(meta, "INFO", "Mainboard offer under Regulation 6(1) of the SEBI ICDR Regulations — the SME "
                    "post-issue paid-up capital cap (₹ 25 crore, Chapter IX) does not apply.")
    pre = iss.latest_period().get("equityShareCapitalMn")
    if pre is None:
        return make(meta, "RED", "Equity share capital for the latest period is missing.", ["financials.periods[0].equityShareCapitalMn"])
    if pre > MAX_POST_ISSUE_PAIDUP:
        return make(meta, "RED", f"Pre-issue paid-up capital ₹ {fmt_mn(pre)} mn already exceeds ₹ 250.00 mn — "
                                 f"not eligible for the SME platform.", ["financials.periods[0].equityShareCapitalMn"])
    fi = (iss.offer["components"].get("freshIssue") or {})
    floor = (iss.offer.get("priceBand") or {}).get("floor")
    fv = float(iss.offer["faceValue"])
    if fi.get("amountMn") and floor:
        new_shares = fi["amountMn"] * 1e6 / floor
        post = pre + new_shares * fv / 1e6
        sev = "GREEN" if post <= MAX_POST_ISSUE_PAIDUP else "RED"
        return make(meta, sev, f"Post-issue paid-up capital at floor price ₹ {floor}: ₹ {fmt_mn(post)} mn "
                               f"(limit ₹ 250.00 mn).")
    return make(meta, "AMBER",
                f"Pre-issue paid-up capital is ₹ {fmt_mn(pre)} mn. Post-issue capital cannot be computed until "
                f"the Price Band is fixed — ensure it remains ≤ ₹ 250.00 mn at the floor price (fresh issue of "
                f"₹ {fmt_mn(fi.get('amountMn'))} mn ÷ floor price × face value ₹ {fv:g} adds to capital).")


@rule("EL-02", "ELIGIBILITY", "Reg 229 ICDR (as amended w.e.f. March 8, 2025)",
      "Operating profit ≥ ₹1 crore in 2 of 3 preceding financial years")
def el_operating_profit(iss):
    meta = el_operating_profit._meta
    fiscals = _fiscals(iss)
    if len(fiscals) < 3:
        return make(meta, "RED", f"Only {len(fiscals)} full financial years provided — 3 required.",
                    ["financials.periods"])
    vals = []
    for p in fiscals:
        op = p.get("operatingProfitMn")
        if op is None:
            op = iss.derived(p).get("ebitdaMn")
        vals.append((p["periodId"], op))
    passing = [pid for pid, v in vals if v is not None and v >= MIN_OPERATING_PROFIT]
    detail = ", ".join(f"{pid}: ₹ {fmt_mn(v)} mn" for pid, v in vals)
    if len(passing) >= 2:
        return make(meta, "GREEN", f"Satisfied in {len(passing)} of 3 years ({detail}).")
    return make(meta, "RED", f"Operating profit (EBITDA) ≥ ₹ 10.00 mn achieved in only {len(passing)} of the 3 "
                             f"preceding financial years ({detail}). The issuer is not currently eligible.")


@rule("EL-03", "ELIGIBILITY", "Reg 229 ICDR / exchange listing criteria",
      "Track record of at least 3 years")
def el_track_record(iss):
    meta = el_track_record._meta
    inc = iss.identity.get("incorporationDate")
    draft = (iss.offer.get("documentDates") or {}).get("draftDate")
    if not inc:
        return make(meta, "RED", "Incorporation date missing.", ["identity.incorporationDate"])
    years = ((dt.date.fromisoformat(draft) if draft else dt.date.today())
             - dt.date.fromisoformat(inc)).days / 365.25
    if years >= MIN_TRACK_RECORD_YEARS:
        return make(meta, "GREEN", f"Track record of {years:.1f} years since incorporation on {inc}.")
    return make(meta, "RED", f"Only {years:.1f} years since incorporation — 3 years required (predecessor-entity "
                             f"track record may count subject to conditions; provide details if applicable).")


@rule("EL-04", "ELIGIBILITY", "Reg 230(1) ICDR (as amended w.e.f. March 8, 2025)",
      "Offer-for-Sale caps: ≤20% of issue size; each seller ≤50% of holding")
def el_ofs_caps(iss):
    meta = el_ofs_caps._meta
    ofs = iss.offer["components"].get("offerForSale") or []
    if not ofs:
        return make(meta, "GREEN", "No Offer for Sale component — caps not applicable.")
    out = []
    holders = {h["name"]: h for h in iss.capital["holders"]}
    for s in ofs:
        h = holders.get(s["sellerName"])
        if not h:
            out.append(make(meta, "RED", f"Selling shareholder {s['sellerName']} not found in the shareholder "
                                         f"register.", ["capitalStructure.holders"]))
            continue
        if s.get("shares"):
            pct = s["shares"] / h["shares"]
            sev = "GREEN" if pct <= OFS_MAX_PCT_OF_HOLDING else "RED"
            out.append(make(meta, sev, f"{s['sellerName']} offers {fmt_shares(s['shares'])} of "
                                       f"{fmt_shares(h['shares'])} shares held ({pct:.2%}; limit 50%)."))
    fi_amt = (iss.offer["components"].get("freshIssue") or {}).get("amountMn")
    ofs_amt = sum(s.get("amountMn") or 0 for s in ofs)
    if ofs_amt and fi_amt:
        pct = ofs_amt / (fi_amt + ofs_amt)
        sev = "GREEN" if pct <= OFS_MAX_PCT_OF_ISSUE else "RED"
        out.append(make(meta, sev, f"OFS is {pct:.2%} of total issue size (limit 20%)."))
    else:
        out.append(make(meta, "AMBER", "OFS share of total issue size cannot be computed until pricing — ensure "
                                       "OFS ≤ 20% of total issue size at the Prospectus stage."))
    return out


@rule("EL-05", "ELIGIBILITY", "Reg 228 ICDR",
      "No debarment / wilful defaulter / fugitive economic offender")
def el_declarations(iss):
    meta = el_declarations._meta
    decl = (iss.legal.get("regulatoryDeclarations") or {})
    needed = ["debarredBySebi", "wilfulDefaulter", "fugitiveEconomicOffender",
              "insolvencyProceedings", "bifrReferred"]
    missing = [k for k in needed if k not in decl]
    if missing:
        return make(meta, "RED", f"Declarations not provided for: {', '.join(missing)}.",
                    [f"legal.regulatoryDeclarations.{k}" for k in missing])
    bad = [k for k in needed if decl.get(k)]
    if bad:
        return make(meta, "RED", f"Disqualifying declaration(s) true: {', '.join(bad)} — issuer is ineligible "
                                 f"until resolved.")
    return make(meta, "GREEN", "All Regulation 228 negative declarations confirmed false.")


@rule("EL-06", "ELIGIBILITY", "Exchange listing criteria (promoter stability)",
      "No change in promoters in the preceding year")
def el_promoter_change(iss):
    meta = el_promoter_change._meta
    changed = (iss.legal.get("regulatoryDeclarations") or {}).get("promoterChangeLastYear")
    if changed is None:
        return make(meta, "AMBER", "Confirmation of no promoter change in the preceding one year not provided.",
                    ["legal.regulatoryDeclarations.promoterChangeLastYear"])
    if changed:
        return make(meta, "RED", "Promoters changed within the preceding one year — cooling-off applies under "
                                 "exchange norms.")
    return make(meta, "GREEN", "No change in promoters in the preceding one year.")


@rule("EL-07", "ELIGIBILITY", "Reg 230 ICDR / exchange norms", "Functional website and demat readiness")
def el_website(iss):
    meta = el_website._meta
    if not iss.identity.get("website"):
        return make(meta, "RED", "Issuer website is required.", ["identity.website"])
    return make(meta, "GREEN", f"Website provided: {iss.identity['website']}.")


@rule("BSE-01", "ELIGIBILITY", "BSE SME listing criteria", "BSE SME: net worth and NTA thresholds")
def bse_criteria(iss):
    if iss.offer["platform"] not in ("BSE_SME", "BOTH_SME"):
        return None
    meta = bse_criteria._meta
    out = []
    fiscals = _fiscals(iss)
    nws = [(p["periodId"], p.get("netWorthMn")) for p in fiscals[:2]]
    if all(v is not None and v >= BSE_MIN_NET_WORTH for _, v in nws):
        out.append(make(meta, "GREEN", "Net worth ≥ ₹ 10.00 mn in each of the preceding 2 FYs ("
                        + ", ".join(f"{pid}: ₹ {fmt_mn(v)} mn" for pid, v in nws) + ")."))
    else:
        out.append(make(meta, "RED", "Net worth below ₹ 10.00 mn (₹1 crore) in one or both of the preceding "
                                     "two financial years."))
    nta = fiscals[0].get("netTangibleAssetsMn")
    if nta is None:
        out.append(make(meta, "AMBER", "Net Tangible Assets for the last FY not provided — BSE SME requires "
                                       "≥ ₹ 30.00 mn.", ["financials.periods[0].netTangibleAssetsMn"]))
    else:
        sev = "GREEN" if nta >= BSE_MIN_NTA else "RED"
        out.append(make(meta, sev, f"Net Tangible Assets ₹ {fmt_mn(nta)} mn (requirement ≥ ₹ 30.00 mn)."))
    return out


@rule("NSE-01", "ELIGIBILITY", "NSE Emerge eligibility criteria", "NSE Emerge: positive net worth")
def nse_networth(iss):
    if iss.offer["platform"] not in ("NSE_EMERGE", "BOTH_SME"):
        return None
    meta = nse_networth._meta
    nw = iss.latest_period().get("netWorthMn")
    if nw is None:
        return make(meta, "RED", "Net worth for latest period missing.", ["financials.periods[0].netWorthMn"])
    sev = "GREEN" if nw > 0 else "RED"
    return make(meta, sev, f"Net worth as at the latest period: ₹ {fmt_mn(nw)} mn.")


@rule("NSE-02", "ELIGIBILITY", "NSE Emerge criteria (FCFE, eff. Sep 1, 2024; computation revised Apr 2026)",
      "NSE Emerge: positive Free Cash Flow to Equity in 2 of 3 FYs")
def nse_fcfe(iss):
    if iss.offer["platform"] not in ("NSE_EMERGE", "BOTH_SME"):
        return None
    meta = nse_fcfe._meta
    fiscals = _fiscals(iss)
    vals = [(p["periodId"], p.get("fcfeMn")) for p in fiscals]
    if any(v is None for _, v in vals):
        return make(meta, "AMBER",
                    "FCFE not provided for all three FYs. NSE Emerge requires positive FCFE in at least 2 of 3 "
                    "preceding FYs, computed per NSE's revised methodology (April 2026), which includes proceeds "
                    "from issuance of capital as a positive component. Provide per-year FCFE (fcfeMn) computed by "
                    "the statutory auditor.", ["financials.periods[*].fcfeMn"])
    passing = [pid for pid, v in vals if v > 0]
    detail = ", ".join(f"{pid}: ₹ {fmt_mn(v)} mn" for pid, v in vals)
    sev = "GREEN" if len(passing) >= 2 else "RED"
    return make(meta, sev, f"Positive FCFE in {len(passing)} of 3 FYs ({detail}).")


# ============================================================== OFFER STRUCTURE

@rule("OS-01", "OFFER_STRUCTURE", "SEBI ICDR (Amendment) Regulations, 2025 — SME GCP cap",
      "General corporate purposes ≤ 15% of issue size or ₹10 crore (lower)")
def os_gcp(iss):
    meta = os_gcp._meta
    fi_amt = (iss.offer["components"].get("freshIssue") or {}).get("amountMn") or 0
    ofs_amt = sum(s.get("amountMn") or 0 for s in (iss.offer["components"].get("offerForSale") or []))
    issue_size = fi_amt + ofs_amt
    cap = min(GCP_MAX_PCT * issue_size, GCP_MAX_ABS) if issue_size else GCP_MAX_ABS
    gcp_items = [o for o in iss.objects["items"] if o["kind"] == "general_corporate"]
    if not gcp_items:
        return make(meta, "INFO", "No general corporate purposes object included.")
    amt = gcp_items[0].get("amountMn")
    if amt is None:
        return make(meta, "AMBER", f"GCP amount is [●] at draft stage. Based on the disclosed issue size of "
                                   f"₹ {fmt_mn(issue_size)} mn, GCP must not exceed ₹ {fmt_mn(cap)} mn at the "
                                   f"Prospectus stage.")
    sev = "GREEN" if amt <= cap else "RED"
    return make(meta, sev, f"GCP ₹ {fmt_mn(amt)} mn against a cap of ₹ {fmt_mn(cap)} mn.")


@rule("OS-02", "OFFER_STRUCTURE", "SEBI ICDR (Amendment) Regulations, 2025",
      "No repayment of promoter/promoter-group/related-party loans from proceeds")
def os_promoter_loans(iss):
    meta = os_promoter_loans._meta
    debt_objects = [o for o in iss.objects["items"] if o["kind"] in ("debt_repayment", "subsidiary_investment")]
    if not debt_objects:
        return make(meta, "GREEN", "Objects contain no borrowing-repayment component.")
    suspicious = [o for o in debt_objects
                  if any(w in (o.get("particulars", "") + o.get("briefDescription", "")).lower()
                         for w in ("promoter", "related part", "director"))]
    if suspicious:
        return make(meta, "RED", "A repayment object references promoters/related parties — repayment of loans "
                                 "from promoters, promoter group or related parties out of issue proceeds is "
                                 "prohibited for SME issues.")
    return make(meta, "AMBER", "Objects include borrowing repayment. Confirm (with lender certificates) that no "
                               "repaid facility is a loan from promoters, the promoter group or related parties, "
                               "directly or indirectly.")


@rule("OS-03", "OFFER_STRUCTURE", "Reg 236/238 ICDR", "Minimum promoter contribution 20% with lock-in")
def os_mpc(iss):
    meta = os_mpc._meta
    prom = sum(h["shares"] for h in iss.capital["holders"] if h["category"] == "promoter")
    ofs_prom = sum(s.get("shares") or 0 for s in (iss.offer["components"].get("offerForSale") or [])
                   if "Promoter" in s.get("sellerType", ""))
    pre_total = iss.capital["sharesOutstanding"]
    post_prom = prom - ofs_prom
    fi = iss.offer["components"].get("freshIssue") or {}
    floor = (iss.offer.get("priceBand") or {}).get("floor")
    if fi.get("amountMn") and floor:
        new_shares = fi["amountMn"] * 1e6 / floor
        post_total = pre_total + new_shares
        pct = post_prom / post_total
        sev = "GREEN" if pct >= 0.20 else "RED"
        return make(meta, sev, f"Promoters would hold {pct:.2%} post-issue at the floor price (minimum promoter "
                               f"contribution 20%, locked in per Reg 238 including phased release).")
    return make(meta, "AMBER", f"Promoters hold {fmt_shares(post_prom)} shares net of OFS "
                               f"({post_prom / pre_total:.2%} of pre-issue capital). Post-issue percentage depends "
                               f"on pricing — ensure ≥ 20% of post-issue capital is contributed and locked in.")


@rule("OS-04", "OFFER_STRUCTURE", "Reg 260 ICDR", "100% underwriting (≥15% by Lead Manager)")
def os_underwriting(iss):
    if not iss.is_sme:
        return None
    meta = os_underwriting._meta
    if iss.intermediaries.get("underwriters"):
        return make(meta, "AMBER", "Underwriters appointed. Ensure the underwriting agreement covers 100% of the "
                                   "issue and the Lead Manager underwrites at least 15% on its own account.")
    return make(meta, "RED", "SME issues must be 100% underwritten — no underwriters recorded.",
                ["intermediaries.underwriters"])


@rule("OS-05", "OFFER_STRUCTURE", "Reg 261 ICDR", "Market maker appointed (3-year obligation)")
def os_market_maker(iss):
    if not iss.is_sme:
        return None
    meta = os_market_maker._meta
    if iss.intermediaries.get("marketMaker"):
        return make(meta, "GREEN", f"Market maker appointed: {iss.intermediaries['marketMaker']['name']} "
                                   f"(compulsory market making for at least 3 years).")
    return make(meta, "RED", "Market maker is mandatory for SME issues — none recorded.",
                ["intermediaries.marketMaker"])


@rule("OS-09", "OFFER_STRUCTURE", "Standard Pre-IPO placement conditions (Rule 19(2)(b) SCRR interplay)",
      "Pre-IPO placement ≤ 20% of fresh issue")
def os_pre_ipo(iss):
    meta = os_pre_ipo._meta
    pp = iss.offer.get("preIpoPlacement") or {}
    if not pp.get("intended"):
        return None
    fi_amt = (iss.offer["components"].get("freshIssue") or {}).get("amountMn")
    cap = pp.get("capMn")
    if cap is None or fi_amt is None:
        return make(meta, "AMBER", "Pre-IPO placement intended but cap or fresh-issue amount missing.")
    sev = "GREEN" if cap <= PRE_IPO_MAX_PCT_OF_FI * fi_amt else "RED"
    return make(meta, sev, f"Pre-IPO placement cap ₹ {fmt_mn(cap)} mn vs 20% of fresh issue "
                           f"(₹ {fmt_mn(PRE_IPO_MAX_PCT_OF_FI * fi_amt)} mn).")


@rule("OS-13", "OFFER_STRUCTURE", "Objects vs issue size (Schedule VI deployment disclosure)",
      "Stated objects fit within fresh issue proceeds")
def os_objects_fit(iss):
    meta = os_objects_fit._meta
    fi_amt = (iss.offer["components"].get("freshIssue") or {}).get("amountMn")
    if not fi_amt:
        return None
    known = sum(o.get("amountMn") or 0 for o in iss.objects["items"])
    if known > fi_amt + TOL:
        return make(meta, "RED", f"Quantified objects total ₹ {fmt_mn(known)} mn exceeds the fresh issue of "
                                 f"₹ {fmt_mn(fi_amt)} mn.")
    headroom = fi_amt - known
    return make(meta, "GREEN", f"Quantified objects ₹ {fmt_mn(known)} mn leave ₹ {fmt_mn(headroom)} mn headroom "
                               f"for GCP and issue expenses within the ₹ {fmt_mn(fi_amt)} mn fresh issue.")


# ============================================================== CONSISTENCY

@rule("CS-01", "CONSISTENCY", "Internal arithmetic tie", "Shareholder register sums to shares outstanding")
def cs_captable(iss):
    meta = cs_captable._meta
    total = sum(h["shares"] for h in iss.capital["holders"])
    declared = iss.capital["sharesOutstanding"]
    if total == declared:
        return make(meta, "GREEN", f"Register total {fmt_shares(total)} equals declared shares outstanding.")
    if total > declared:
        return make(meta, "RED", f"Listed holders {fmt_shares(total)} exceed declared shares outstanding "
                                 f"{fmt_shares(declared)} (over by {fmt_shares(total - declared)}) — the register "
                                 f"cannot hold more than the outstanding capital.",
                    ["capitalStructure.holders", "capitalStructure.sharesOutstanding"])
    # total < declared: the shareholding table lists the Promoters, Promoter Group and top public
    # shareholders; the balance is other public shareholders — expected in a real filing.
    residual = declared - total
    pct = residual / declared * 100
    sev = "GREEN" if pct <= 25 else "AMBER"
    return make(meta, sev, f"Listed holders (Promoters, Promoter Group and top public shareholders) hold "
                           f"{fmt_shares(total)} of {fmt_shares(declared)} shares outstanding; the residual "
                           f"{fmt_shares(residual)} ({pct:.2f}%) is held by other public shareholders."
                           + ("" if pct <= 25 else " Confirm this residual is intended."),
                ["capitalStructure.holders", "capitalStructure.sharesOutstanding"])


@rule("CS-02", "CONSISTENCY", "Internal arithmetic tie", "Vertical revenues sum to revenue from operations")
def cs_verticals(iss):
    meta = cs_verticals._meta
    out = []
    for p in iss.periods():
        rev = p.get("revenueFromOperationsMn")
        vals = [(v.get("revenueByPeriod") or {}).get(p["periodId"]) for v in iss.business["verticals"]]
        if rev is None or any(v is None for v in vals):
            continue
        s = sum(vals)
        if abs(s - rev) <= TOL:
            out.append(make(meta, "GREEN", f"{p['periodId']}: verticals sum to ₹ {fmt_mn(s)} mn = revenue."))
        else:
            out.append(make(meta, "RED", f"{p['periodId']}: verticals sum to ₹ {fmt_mn(s)} mn but revenue from "
                                         f"operations is ₹ {fmt_mn(rev)} mn."))
    return out


@rule("CS-03", "CONSISTENCY", "Internal arithmetic tie", "Share capital equals shares × face value")
def cs_capital_fv(iss):
    meta = cs_capital_fv._meta
    fv = float(iss.offer["faceValue"])
    out = []
    for p in iss.periods():
        cap, sh = p.get("equityShareCapitalMn"), p.get("sharesOutstandingEnd")
        if cap is None or sh is None:
            continue
        expected = sh * fv / 1e6
        if abs(expected - cap) <= TOL:
            out.append(make(meta, "GREEN", f"{p['periodId']}: {fmt_shares(sh)} × ₹ {fv:g} = ₹ {fmt_mn(cap)} mn."))
        else:
            out.append(make(meta, "RED", f"{p['periodId']}: {fmt_shares(sh)} shares × ₹ {fv:g} = "
                                         f"₹ {fmt_mn(expected)} mn ≠ stated capital ₹ {fmt_mn(cap)} mn."))
    return out


@rule("CS-04", "CONSISTENCY", "Internal arithmetic tie", "EBITDA stated equals derived formula")
def cs_ebitda(iss):
    meta = cs_ebitda._meta
    out = []
    for p in iss.periods():
        stated = p.get("operatingProfitMn") or p.get("ebitdaMn")
        needed = ("pbtMn", "financeCostsMn", "depreciationAmortisationMn", "otherIncomeMn")
        if stated is None or any(p.get(k) is None for k in needed):
            continue
        derived = p["pbtMn"] + p["financeCostsMn"] + p["depreciationAmortisationMn"] - p["otherIncomeMn"]
        if abs(derived - stated) <= TOL:
            out.append(make(meta, "GREEN", f"{p['periodId']}: EBITDA ₹ {fmt_mn(stated)} mn ties to PBT + finance "
                                           f"costs + D&A − other income."))
        else:
            out.append(make(meta, "RED", f"{p['periodId']}: stated EBITDA ₹ {fmt_mn(stated)} mn ≠ derived "
                                         f"₹ {fmt_mn(derived)} mn."))
    return out


@rule("CS-05", "CONSISTENCY", "Internal arithmetic tie", "Customer concentration amounts tie to percentages")
def cs_concentration(iss):
    meta = cs_concentration._meta
    conc = (iss.business.get("customerConcentration") or {})
    if not conc.get("applicable", True):
        return None
    out = []
    for p in iss.periods():
        d = (conc.get("byPeriod") or {}).get(p["periodId"])
        rev = p.get("revenueFromOperationsMn")
        if not d or rev is None:
            continue
        for k_amt, k_pct, label in [("top5AmountMn", "top5Pct", "top 5"), ("top10AmountMn", "top10Pct", "top 10")]:
            amt, pct = d.get(k_amt), d.get(k_pct)
            if amt is None or pct is None:
                continue
            implied = pct / 100 * rev
            if abs(implied - amt) <= max(TOL, rev * 0.0002):
                out.append(make(meta, "GREEN", f"{p['periodId']} {label}: ₹ {fmt_mn(amt)} mn ties to {pct}% of "
                                               f"revenue."))
            else:
                out.append(make(meta, "RED", f"{p['periodId']} {label}: ₹ {fmt_mn(amt)} mn stated but {pct}% of "
                                             f"revenue is ₹ {fmt_mn(implied)} mn."))
        t5, t10 = d.get("top5Pct"), d.get("top10Pct")
        if t5 is not None and t10 is not None and t5 > t10:
            out.append(make(meta, "RED", f"{p['periodId']}: top-5 share {t5}% exceeds top-10 share {t10}%."))
    return out


@rule("CS-06", "CONSISTENCY", "Internal arithmetic tie", "KPI values duplicating financials must match")
def cs_kpi_ties(iss):
    meta = cs_kpi_ties._meta
    out = []
    mapping = {
        "Revenue from operations": lambda p, d: p.get("revenueFromOperationsMn"),
        "Profit after tax": lambda p, d: p.get("patMn"),
        "EBITDA": lambda p, d: d.get("ebitdaMn"),
        "EBITDA Margin": lambda p, d: d.get("ebitdaMarginPct"),
        "Return on Net Worth": lambda p, d: d.get("ronwPct"),
        "Debt to Equity Ratio": lambda p, d: d.get("debtEquity"),
    }
    for k in iss.financials.get("kpis") or []:
        fn = mapping.get(k["name"])
        if not fn:
            continue
        for p in iss.periods():
            kv = k["byPeriod"].get(p["periodId"])
            dv = fn(p, iss.derived(p))
            if kv is None or dv is None or isinstance(kv, str):
                continue
            if abs(kv - dv) <= 0.021:
                out.append(make(meta, "GREEN", f"KPI '{k['name']}' {p['periodId']} = {kv} ties to financials."))
            else:
                out.append(make(meta, "RED", f"KPI '{k['name']}' {p['periodId']} = {kv} but financials imply "
                                             f"{round(dv, 2)}."))
    return out


@rule("CS-07", "CONSISTENCY", "Internal tie", "OFS sellers exist in register with matching WACA and holdings")
def cs_ofs_register(iss):
    meta = cs_ofs_register._meta
    out = []
    holders = {h["name"]: h for h in iss.capital["holders"]}
    for s in iss.offer["components"].get("offerForSale") or []:
        h = holders.get(s["sellerName"])
        if not h:
            continue  # EL-04 already reports missing seller
        if not h.get("isSellingShareholder"):
            out.append(make(meta, "AMBER", f"{s['sellerName']} is in the OFS but not flagged as a selling "
                                           f"shareholder in the register."))
        if s.get("shares") and s["shares"] > h["shares"]:
            out.append(make(meta, "RED", f"{s['sellerName']} offers {fmt_shares(s['shares'])} shares but holds "
                                         f"only {fmt_shares(h['shares'])}."))
        sw, hw = s.get("wacaPerShare"), h.get("waca")
        if isinstance(sw, (int, float)) and isinstance(hw, (int, float)) and abs(sw - hw) > 0.011:
            out.append(make(meta, "RED", f"{s['sellerName']}: WACA in offer table ({sw}) ≠ register ({hw})."))
    return out or make(meta, "GREEN", "OFS sellers consistent with the shareholder register.")


@rule("CS-08", "CONSISTENCY", "Internal tie", "Exports split sums to revenue")
def cs_exports(iss):
    meta = cs_exports._meta
    out = []
    for p in iss.periods():
        d = ((iss.business.get("exports") or {}).get("byPeriod") or {}).get(p["periodId"])
        rev = p.get("revenueFromOperationsMn")
        if not d or rev is None:
            continue
        s = (d.get("domesticMn") or 0) + (d.get("exportMn") or 0)
        if abs(s - rev) <= TOL:
            out.append(make(meta, "GREEN", f"{p['periodId']}: domestic + export = ₹ {fmt_mn(s)} mn = revenue."))
        else:
            out.append(make(meta, "RED", f"{p['periodId']}: domestic + export = ₹ {fmt_mn(s)} mn ≠ revenue "
                                         f"₹ {fmt_mn(rev)} mn."))
    return out


@rule("CS-09", "CONSISTENCY", "Registrar of Companies conventions", "CIN consistent with state and year")
def cs_cin(iss):
    meta = cs_cin._meta
    cin = iss.identity["cin"]
    state_codes = {"Gujarat": "GJ", "Maharashtra": "MH", "Delhi": "DL", "Tamil Nadu": "TN",
                   "Karnataka": "KA", "Telangana": "TG", "West Bengal": "WB", "Uttar Pradesh": "UP",
                   "Rajasthan": "RJ", "Madhya Pradesh": "MP", "Haryana": "HR"}
    st = iss.identity["registeredOffice"].get("state")
    code, year = cin[6:8], cin[8:12]
    out = []
    if st in state_codes and state_codes[st] != code:
        out.append(make(meta, "AMBER", f"CIN state code '{code}' does not match registered office state {st} — "
                                       f"verify (may be explained by office relocation)."))
    inc = iss.identity.get("incorporationDate", "")
    if inc and inc[:4] != year:
        out.append(make(meta, "AMBER", f"CIN year '{year}' differs from incorporation year {inc[:4]}."))
    return out or make(meta, "GREEN", f"CIN consistent with registered-office state and incorporation year.")


@rule("CS-10", "CONSISTENCY", "Diligence prompt", "Net-worth movement explained by PAT and capital events")
def cs_networth_roll(iss):
    meta = cs_networth_roll._meta
    out = []
    ps = [p for p in iss.periods() if p.get("kind") == "fiscal"]
    for newer, older in zip(ps, ps[1:]):
        nw1, nw0, pat = newer.get("netWorthMn"), older.get("netWorthMn"), newer.get("patMn")
        if None in (nw1, nw0, pat):
            continue
        gap = nw1 - nw0 - pat
        if abs(gap) <= TOL:
            out.append(make(meta, "GREEN", f"{newer['periodId']}: net-worth movement fully explained by PAT."))
        else:
            out.append(make(meta, "INFO", f"{newer['periodId']}: net worth moved ₹ {fmt_mn(nw1 - nw0)} mn vs PAT "
                                          f"₹ {fmt_mn(pat)} mn — difference ₹ {fmt_mn(gap)} mn should be "
                                          f"explained by capital raises, dividends or OCI (e.g. recorded "
                                          f"corporate actions)."))
    return out


# ============================================================== COMPLETENESS

@rule("CP-01", "COMPLETENESS", "Abridged prospectus format (Reg 34(1) ICDR; Feb 2022 circular; 2026 amendment)",
      "All mandatory DAP content blocks present")
def cp_dap_slots(iss):
    meta = cp_dap_slots._meta
    out = []
    checks = [
        (bool(iss.business.get("overview")), "Business overview (§1)", "business.overview"),
        (len(iss.business.get("strengths") or []) >= 3, "At least 3 business strengths (§1g)", "business.strengths"),
        (len(iss.business.get("strategies") or []) >= 3, "At least 3 strategies (§1g)", "business.strategies"),
        (bool(iss.industry.get("summaryParagraphs")), "Industry summary (§2)", "industry.summaryParagraphs"),
        (bool(iss.industry.get("reportSource")), "Named industry report source (§2)", "industry.reportSource"),
        (len(iss.people.get("promoters") or []) >= 1, "Promoter profiles (§3)", "people.promoters"),
        (len(iss.objects.get("items") or []) >= 1, "Objects of the offer (§4)", "objects.items"),
        (len(_fiscals(iss)) >= 3, "Three fiscal years of restated financials (§6)", "financials.periods"),
        (bool(iss.financials.get("kpis")), "KPI disclosures (§7)", "financials.kpis"),
        (len(((iss.d.get("riskFactors") or {}).get("top10")) or []) == 10, "Exactly 10 top risk factors (§8)",
         "riskFactors.top10"),
        (bool(iss.capital.get("periodWaca")), "Period WACA table (§9)", "capitalStructure.periodWaca"),
        (len(iss.people.get("directors") or []) >= 3, "Board of directors (§10)", "people.directors"),
        (bool(iss.offer.get("qrCodeUrl")), "QR code target URL (preamble)", "offer.qrCodeUrl"),
        (bool((iss.offer.get("documentDates") or {}).get("draftDate")), "Draft document date", "offer.documentDates.draftDate"),
    ]
    missing = [(label, path) for ok, label, path in checks if not ok]
    for label, path in missing:
        out.append(make(meta, "RED", f"Missing/insufficient: {label}.", [path]))
    if not missing:
        out.append(make(meta, "GREEN", f"All {len(checks)} mandatory DAP content blocks present."))
    return out


@rule("CP-02", "COMPLETENESS", "Feb 2022 circular (KPI substantiation) / Nov 2022 KPI framework",
      "KPI certification and audit-committee approval")
def cp_kpi_cert(iss):
    meta = cp_kpi_cert._meta
    if not iss.financials.get("kpis"):
        return None
    kc = iss.financials.get("kpiCertification") or {}
    ca = iss.intermediaries.get("certifyingCA") or {}
    has_cert = any(c.get("purpose") == "KPI" for c in ca.get("certificates", []))
    out = []
    if not has_cert:
        out.append(make(meta, "RED", "KPIs disclosed but no CA/auditor KPI certificate recorded.",
                        ["intermediaries.certifyingCA.certificates"]))
    if not kc.get("auditCommitteeResolutionDate"):
        out.append(make(meta, "AMBER", "Audit Committee approval date for KPIs not recorded — required, along "
                                       "with confirmation that no other KPIs were shared with investors in the "
                                       "preceding three years.", ["financials.kpiCertification"]))
    return out or make(meta, "GREEN", "KPI certificate and Audit Committee approval recorded.")


@rule("CP-03", "COMPLETENESS", "Reg 246 ICDR / exchange checklists", "Mandatory intermediaries appointed")
def cp_intermediaries(iss):
    meta = cp_intermediaries._meta
    out = []
    if not iss.intermediaries.get("leadManagers"):
        out.append(make(meta, "RED", "Lead Manager not appointed.", ["intermediaries.leadManagers"]))
    if not iss.intermediaries.get("registrar"):
        out.append(make(meta, "RED", "Registrar not appointed.", ["intermediaries.registrar"]))
    aud = iss.intermediaries.get("statutoryAuditor") or {}
    if not aud.get("peerReviewCertNo"):
        out.append(make(meta, "AMBER", "Statutory auditor peer-review certificate number not recorded — restated "
                                       "financials must be certified by a peer-reviewed auditor.",
                        ["intermediaries.statutoryAuditor.peerReviewCertNo"]))
    return out or make(meta, "GREEN", "Lead manager, registrar and peer-reviewed auditor recorded.")


@rule("CP-04", "COMPLETENESS", "SME exchange norms (market making inventory)", "Market maker portion determined")
def cp_mm_portion(iss):
    if not iss.is_sme:
        return None
    meta = cp_mm_portion._meta
    if (iss.offer.get("reservations") or {}).get("marketMakerPortionShares"):
        return make(meta, "GREEN", "Market maker reservation portion specified.")
    return make(meta, "AMBER", "Market maker reservation portion not yet specified — required in the offer "
                               "structure before filing.", ["offer.reservations.marketMakerPortionShares"])


# ============================================================== ADVISORY

@rule("AD-01", "ADVISORY", "Risk factor adequacy (Schedule VI)", "Data-implied risks covered in top-10")
def ad_risk_coverage(iss):
    meta = ad_risk_coverage._meta
    top10 = " ".join(rf["text"].lower() for rf in ((iss.d.get("riskFactors") or {}).get("top10") or []))
    out = []
    conc = (iss.business.get("customerConcentration") or {}).get("byPeriod") or {}
    latest = conc.get(iss.latest_period()["periodId"]) or {}
    if (latest.get("top10Pct") or 0) > 50 and "customer" not in top10:
        out.append(make(meta, "AMBER", f"Top-10 customers contribute {latest['top10Pct']}% of revenue but no "
                                       f"customer-concentration risk factor found."))
    neg_cf = [p["periodId"] for p in iss.periods() if (p.get("cashFlowOperatingMn") or 0) < 0]
    if neg_cf and "cash flow" not in top10:
        out.append(make(meta, "AMBER", f"Negative operating cash flows in {', '.join(neg_cf)} but no cash-flow "
                                       f"risk factor found."))
    lit = iss.legal.get("litigation") or []
    if lit and "proceeding" not in top10 and "litigation" not in top10 and "legal" not in top10:
        out.append(make(meta, "AMBER", "Outstanding litigation exists but no litigation risk factor found."))
    return out or make(meta, "GREEN", "Data-implied risk archetypes are covered in the top-10 risk factors.")


@rule("AD-02", "ADVISORY", "Companies Act 2013 s.149 / LODR board composition", "Board composition")
def ad_board(iss):
    meta = ad_board._meta
    dirs = iss.people["directors"]
    indep = [d for d in dirs if "independent" in d["designation"].lower()]
    out = []
    if len(indep) < 2:
        out.append(make(meta, "AMBER", f"Only {len(indep)} independent director(s) — verify board composition "
                                       f"requirements applicable on listing."))
    else:
        out.append(make(meta, "GREEN", f"Board of {len(dirs)} includes {len(indep)} independent directors."))
    return out
