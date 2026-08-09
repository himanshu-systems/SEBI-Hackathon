"""All validation rules. Constants and citations from research/00-REGULATORY-RULEBOOK.md.

Monetary constants are in ₹ million. Fiscal-only checks use periods with kind == 'fiscal'.
"""
from __future__ import annotations

import datetime as dt
import re

from ..model import Issuer, money, fmt_mn, fmt_shares, is_independent_director
from .engine import make, rule

# --- constants (₹ mn) -------------------------------------------------------
MAX_POST_ISSUE_PAIDUP = 250.0          # ₹25 cr — Reg 229 ICDR
MIN_OPERATING_PROFIT = 10.0            # ₹1 cr in 2 of 3 preceding FYs — Reg 229(6), gazette Mar 8, 2025
OFS_MAX_PCT_OF_ISSUE = 0.20            # Reg 230(1) — OFS ≤ 20% of total issue size
OFS_MAX_PCT_OF_HOLDING = 0.50          # Reg 230(1) — each seller ≤ 50% of pre-issue holding
GCP_MAX_PCT = 0.15                     # SME GCP cap — 2025 amendment (15% or ₹10 cr, lower)
GCP_MAX_ABS = 100.0                    # ₹10 cr
MONITORING_THRESHOLD_MN = 500.0        # ₹50 cr fresh issue — Reg 262, reduced from ₹100 cr by 2025 amendment
MIN_ISSUE_SIZE_MN = 100.0              # ₹10 cr — exchange norm (BSE SME / NSE Emerge), not an ICDR mandate
CONVERSION_MIN_FULL_FYS = 1            # Reg 229(4) — 1 full FY as a company after conversion
PROMOTER_CHANGE_COOLOFF_YEARS = 1      # exchange norm — 1 yr from complete promoter change / >50% acquisition
MIN_ALLOTTEES_SME = 200                # Reg 268(1) — raised from 50
MIN_APPLICATION_VALUE_MN = 0.2         # ₹2 lakh — SME minimum application (two lots)
MAX_LEVERAGE = 3.0                     # debt : equity — exchange criterion, ex-financials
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
        return make(meta, "NEEDS_INPUT", "Equity share capital as at the latest period is needed before the ₹ 250.00 mn "
                    "post-issue cap can be tested. Provide equityShareCapitalMn (₹ mn) for the latest period from the "
                    "audited balance sheet.", ["financials.periods[0].equityShareCapitalMn"])
    if pre > MAX_POST_ISSUE_PAIDUP:
        return make(meta, "RED", f"Pre-issue paid-up capital {money(pre)} already exceeds ₹ 250.00 mn — "
                                 f"not eligible for the SME platform.", ["financials.periods[0].equityShareCapitalMn"])
    fi = ((iss.offer.get("components") or {}).get("freshIssue") or {})
    floor = (iss.offer.get("priceBand") or {}).get("floor")
    fv = float(iss.offer.get("faceValue") or 0)
    if fi.get("amountMn") and floor:
        new_shares = fi["amountMn"] * 1e6 / floor
        post = pre + new_shares * fv / 1e6
        sev = "GREEN" if post <= MAX_POST_ISSUE_PAIDUP else "RED"
        return make(meta, sev, f"Post-issue paid-up capital at floor price ₹{floor}: {money(post)} "
                               f"(limit ₹ 250.00 mn).")
    return make(meta, "AMBER",
                f"Pre-issue paid-up capital is {money(pre)}. Post-issue capital cannot be computed until "
                f"the Price Band is fixed — ensure it remains ≤ ₹ 250.00 mn at the floor price (fresh issue of "
                f"{money(fi.get('amountMn'))} ÷ floor price × face value ₹{fv:g} adds to capital).")


@rule("EL-02", "ELIGIBILITY", "Reg 229(6) ICDR (as amended w.e.f. March 8, 2025)",
      "Operating profit ≥ ₹1 crore in 2 of 3 preceding financial years")
def el_operating_profit(iss):
    meta = el_operating_profit._meta
    fiscals = _fiscals(iss)
    if len(fiscals) < 3:
        return make(meta, "NEEDS_INPUT", f"Only {len(fiscals)} full financial year(s) are on record; the test looks at "
                    f"the 3 preceding financial years. Provide the remaining year(s) under financials.periods "
                    f"(kind 'fiscal') with operatingProfitMn, or pbtMn, financeCostsMn, "
                    f"depreciationAmortisationMn and otherIncomeMn so operating profit can be derived.",
                    ["financials.periods"])
    vals = []
    for p in fiscals:
        op = p.get("operatingProfitMn")
        if op is None:
            op = iss.derived(p).get("ebitdaMn")
        vals.append((p["periodId"], op))
    passing = [pid for pid, v in vals if v is not None and v >= MIN_OPERATING_PROFIT]
    unknown = [pid for pid, v in vals if v is None]
    detail = ", ".join(f"{pid}: {money(v)}" for pid, v in vals)
    if len(passing) >= 2:
        return make(meta, "GREEN", f"Satisfied in {len(passing)} of 3 years ({detail}).")
    if unknown:
        return make(meta, "NEEDS_INPUT", f"Operating profit could not be computed for {', '.join(unknown)}, so this "
                    f"test has not been run — it has not been failed ({detail}). For each of those years provide "
                    f"operatingProfitMn, or provide pbtMn, financeCostsMn, depreciationAmortisationMn and "
                    f"otherIncomeMn and operating profit (EBITDA) will be derived from them.",
                    ["financials.periods[*].operatingProfitMn", "financials.periods[*].pbtMn",
                     "financials.periods[*].financeCostsMn", "financials.periods[*].depreciationAmortisationMn",
                     "financials.periods[*].otherIncomeMn"])
    return make(meta, "RED", f"Operating profit (EBITDA) ≥ {money(MIN_OPERATING_PROFIT)} achieved in only {len(passing)} of the 3 "
                             f"preceding financial years ({detail}). The issuer is not currently eligible.")


@rule("EL-03", "ELIGIBILITY", "Reg 229 ICDR / exchange listing criteria",
      "Track record of at least 3 years")
def el_track_record(iss):
    meta = el_track_record._meta
    inc = iss.identity.get("incorporationDate")
    draft = (iss.offer.get("documentDates") or {}).get("draftDate")
    if not inc:
        return make(meta, "NEEDS_INPUT", "Date of incorporation is needed to measure the 3-year track record. Provide "
                    "identity.incorporationDate (YYYY-MM-DD, per the Certificate of Incorporation).",
                    ["identity.incorporationDate"])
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
    ofs = (iss.offer.get("components") or {}).get("offerForSale") or []
    if not ofs:
        return make(meta, "GREEN", "No Offer for Sale component — caps not applicable.")
    out = []
    holders = {h.get("name"): h for h in (iss.capital.get("holders") or [])}
    for s in ofs:
        h = holders.get(s["sellerName"])
        if not h:
            out.append(make(meta, "NEEDS_INPUT", f"Selling shareholder {s['sellerName']} is not yet in the shareholder "
                            f"register, so the 50%-of-holding cap could not be tested. Add {s['sellerName']} to "
                            f"capitalStructure.holders with the pre-issue shares held (the register may legitimately "
                            f"be partial at draft stage).", ["capitalStructure.holders"]))
            continue
        if s.get("shares"):
            pct = s["shares"] / h["shares"]
            sev = "GREEN" if pct <= OFS_MAX_PCT_OF_HOLDING else "RED"
            out.append(make(meta, sev, f"{s['sellerName']} offers {fmt_shares(s['shares'])} of "
                                       f"{fmt_shares(h['shares'])} shares held ({pct:.2%}; limit "
                                       f"{OFS_MAX_PCT_OF_HOLDING:.0%})."))
    fi_amt = ((iss.offer.get("components") or {}).get("freshIssue") or {}).get("amountMn")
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
    out = []
    if missing:
        out.append(make(meta, "NEEDS_INPUT", f"Regulation 228 negative declarations are not yet on record. Confirm true/false "
                    f"for each of: {', '.join(missing)} (legal.regulatoryDeclarations) — for the issuer, its promoters "
                    f"and its directors.", [f"legal.regulatoryDeclarations.{k}" for k in missing]))
    bad = [k for k in needed if decl.get(k)]
    if bad:
        out.append(make(meta, "RED", f"Disqualifying declaration(s) true: {', '.join(bad)} — issuer is ineligible "
                                 f"until resolved."))

    # Regulation 228 reaches the promoter GROUP as well as the promoters and directors, so those members are
    # declared separately. Collapsed into one finding per severity to keep the report readable.
    pg_labels = {
        "promoterGroupWilfulDefaulter": "a wilful defaulter or fraudulent borrower",
        "promoterGroupFugitiveEO": "a fugitive economic offender",
        "promoterGroupDebarredBySebi": "debarred from accessing the capital market by SEBI",
    }
    pg_missing = [k for k in pg_labels if decl.get(k) is None]
    pg_bad = [k for k in pg_labels if decl.get(k)]
    if pg_missing:
        out.append(make(meta, "NEEDS_INPUT",
                        f"Regulation 228 also reaches members of the promoter group. Confirm true/false for each of: "
                        f"{', '.join(pg_missing)} — i.e. whether any promoter group member is "
                        f"{', or '.join(pg_labels[k] for k in pg_missing)}.",
                        [f"legal.regulatoryDeclarations.{k}" for k in pg_missing]))
    if pg_bad:
        out.append(make(meta, "RED",
                        f"A member of the promoter group is declared to be "
                        f"{', and '.join(pg_labels[k] for k in pg_bad)} — the issuer is ineligible until resolved."))

    if not out:
        return make(meta, "GREEN", "All Regulation 228 negative declarations confirmed false for the issuer, its "
                                   "promoters, its promoter group and its directors.")
    return out


@rule("EL-06", "ELIGIBILITY", "BSE SME / NSE Emerge listing criteria (promoter stability, 1-year norm)",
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
        return make(meta, "NEEDS_INPUT", "Issuer website address not yet provided — a functional website is required "
                    "before filing. Provide identity.website.", ["identity.website"])
    return make(meta, "GREEN", f"Website provided: {iss.identity.get("website", "")}.")


@rule("EL-08", "ELIGIBILITY",
      citation="BSE SME / NSE Emerge issue-size norm (exchange criterion — confirm with the designated exchange)",
      title="Minimum issue size of ₹10 crore")
def el_min_issue_size(iss):
    meta = el_min_issue_size._meta
    if not iss.is_sme:
        return make(meta, "INFO", "Not applicable to mainboard issues.")
    comp = iss.offer.get("components") or {}
    fi = ((comp.get("freshIssue") or {}).get("amountMn") or 0)
    ofs_amt = sum((s.get("amountMn") or 0) for s in (comp.get("offerForSale") or []))
    total = fi + ofs_amt
    if not total:
        return make(meta, "NEEDS_INPUT", "Issue size is not yet on record, so the minimum-size norm could not be "
                    "tested. Provide the fresh issue amount and any Offer for Sale amounts under offer.components.",
                    ["offer.components"])
    if total >= MIN_ISSUE_SIZE_MN:
        return make(meta, "GREEN", f"Issue size {money(total)} meets the {money(MIN_ISSUE_SIZE_MN)} "
                                   f"indicative exchange minimum.")
    # Exchange practice rather than a codified ICDR threshold — flag, do not hard-block.
    return make(meta, "AMBER", f"Issue size {money(total)} is below the {money(MIN_ISSUE_SIZE_MN)} "
                               f"size at or above which SME issues are ordinarily accepted. This is an "
                               f"exchange expectation rather than a codified ICDR threshold — confirm the current "
                               f"minimum with the designated stock exchange before filing.")


@rule("EL-10", "ELIGIBILITY", "Reg 229(4) ICDR — converted entity must complete 1 full FY as a company",
      "Cooling-off for entity converted from proprietorship/partnership/LLP")
def el_conversion_cooloff(iss):
    meta = el_conversion_cooloff._meta
    if "priorEntityType" not in iss.identity:
        return make(meta, "NEEDS_INPUT", "Confirm whether the issuer was converted from a proprietorship, "
                    "partnership or LLP. A converted entity must have completed at least one full financial year "
                    "as a company before filing (Reg 229(4)); its earlier operational track record may still count "
                    "towards the 3-year test.", ["identity.priorEntityType"])
    prior = iss.identity.get("priorEntityType") or "none"
    if prior == "none":
        return make(meta, "GREEN", "Issuer was not converted from a proprietorship, partnership or LLP.")
    conv_date = iss.identity.get("conversionFromPriorEntityDate")
    if not conv_date:
        return make(meta, "NEEDS_INPUT", f"Issuer was converted from a {prior}, but the date of conversion is not on "
                    f"record, so the Reg 229(4) one-full-financial-year test could not be run. Provide "
                    f"identity.conversionFromPriorEntityDate (per the fresh Certificate of Incorporation).",
                    ["identity.conversionFromPriorEntityDate"])
    conv = dt.date.fromisoformat(conv_date)
    # The Indian FY runs 1 April – 31 March. A mid-year conversion means the FY already in progress is not a
    # *full* financial year as a company, so the count starts from the next FY to begin.
    fy_start = dt.date(conv.year if conv.month >= 4 else conv.year - 1, 4, 1)
    first_full_fy_start = fy_start if conv <= fy_start else dt.date(fy_start.year + 1, 4, 1)
    eligible_after = dt.date(first_full_fy_start.year + CONVERSION_MIN_FULL_FYS, 3, 31)
    draft = (iss.offer.get("documentDates") or {}).get("draftDate")
    if not draft:
        return make(meta, "AMBER", f"Issuer was converted from a {prior} on {conv_date}; the first full financial "
                    f"year as a company ends {eligible_after:%d %B %Y}. The draft filing date is not on record, so "
                    f"elapsed time could not be measured — ensure filing occurs on or after that date.",
                    ["offer.documentDates.draftDate"])
    ref_date = dt.date.fromisoformat(draft)
    if ref_date >= eligible_after:
        return make(meta, "GREEN", f"Converted from a {prior} on {conv_date}; one full financial year as a company "
                                   f"completed on {eligible_after:%d %B %Y}, before the draft filing date.")
    return make(meta, "RED", f"Converted from a {prior} on {conv_date}. One full financial year as a company is "
                             f"not completed until {eligible_after:%d %B %Y}, which is after the draft filing date "
                             f"of {ref_date:%d %B %Y} — the issuer is not yet eligible under Reg 229(4).")


@rule("EL-11", "ELIGIBILITY",
      citation="BSE SME / NSE Emerge norm — 1 year from a complete promoter change or >50% acquisition",
      title="Cooling-off after complete change of promoters or >50% acquisition")
def el_promoter_change_cooloff(iss):
    meta = el_promoter_change_cooloff._meta
    decl = iss.legal.get("regulatoryDeclarations") or {}
    change_date = decl.get("promoterChangeDate")
    if not change_date:
        # EL-06 already asks whether a change occurred; only add a finding once a date is on record,
        # or where the issuer has affirmed a change but withheld the date.
        if decl.get("promoterChangeLastYear"):
            return make(meta, "NEEDS_INPUT", "A change of promoters in the preceding year has been affirmed, but the "
                        "date of that change is not on record, so the one-year cooling-off could not be measured. "
                        "Provide legal.regulatoryDeclarations.promoterChangeDate.",
                        ["legal.regulatoryDeclarations.promoterChangeDate"])
        return None
    changed = dt.date.fromisoformat(change_date)
    draft = (iss.offer.get("documentDates") or {}).get("draftDate")
    if not draft:
        return make(meta, "AMBER", f"Promoters changed on {change_date}; the draft filing date is not on record, so "
                    f"the one-year cooling-off could not be measured.", ["offer.documentDates.draftDate"])
    ref = dt.date.fromisoformat(draft)
    years = (ref - changed).days / 365.25
    if years >= PROMOTER_CHANGE_COOLOFF_YEARS:
        return make(meta, "GREEN", f"Promoters changed on {change_date}; {years:.1f} years elapsed by the draft "
                                   f"filing date ({PROMOTER_CHANGE_COOLOFF_YEARS} required).")
    return make(meta, "RED", f"Promoters changed on {change_date}; only {years:.1f} years elapsed by the draft "
                             f"filing date. A complete change of promoters, or an acquisition of more than 50% of "
                             f"the shareholding, requires one year to elapse before the draft may be filed.")


@rule("EL-12", "ELIGIBILITY",
      citation="Reg 5(2) ICDR read with Chapter IX — outstanding convertibles converted before filing",
      title="All outstanding convertible securities converted before DRHP (except ESOPs)")
def el_convertibles(iss):
    meta = el_convertibles._meta
    if not iss.is_sme:
        return make(meta, "INFO", "Already required for mainboard under Reg 5(2).")
    status = iss.capital.get("allConvertiblesConverted")
    if status is None:
        return make(meta, "NEEDS_INPUT",
                     "Confirm whether all convertible securities have been converted.",
                     ["capitalStructure.allConvertiblesConverted"])
    if status:
        return make(meta, "GREEN", "All convertible securities confirmed converted.")
    return make(meta, "RED",
                 "Outstanding convertible securities exist. Must be converted before DRHP filing (ESOPs excepted).")


@rule("BSE-01", "ELIGIBILITY", "BSE SME listing criteria", "BSE SME: net worth and NTA thresholds")
def bse_criteria(iss):
    if iss.offer.get("platform") not in ("BSE_SME", "BOTH_SME"):
        return None
    meta = bse_criteria._meta
    out = []
    fiscals = _fiscals(iss)
    if not fiscals:
        return make(meta, "NEEDS_INPUT", "No financial years are on record, so the BSE SME net-worth and Net Tangible "
                    "Asset tests could not be run. Provide financials.periods (kind 'fiscal') with netWorthMn for the "
                    "preceding 2 FYs and netTangibleAssetsMn for the last FY.",
                    ["financials.periods[*].netWorthMn", "financials.periods[0].netTangibleAssetsMn"])
    nws = [(p["periodId"], p.get("netWorthMn")) for p in fiscals[:2]]
    nw_gaps = [pid for pid, v in nws if v is None]
    if len(nws) < 2 or nw_gaps:
        why = []
        if nw_gaps:
            why.append(f"not provided for {', '.join(nw_gaps)}")
        if len(nws) < 2:
            why.append(f"only {len(nws)} of the preceding 2 FYs are on record")
        out.append(make(meta, "NEEDS_INPUT", f"Net worth is not on record for both of the preceding 2 FYs "
                        f"({'; '.join(why)}), so the ₹1 crore net-worth test could not be run. Provide "
                        f"netWorthMn (₹ mn) for each of those years.", ["financials.periods[*].netWorthMn"]))
    elif all(v >= BSE_MIN_NET_WORTH for _, v in nws):
        out.append(make(meta, "GREEN", "Net worth ≥ ₹ 10.00 mn in each of the preceding 2 FYs ("
                        + ", ".join(f"{pid}: {money(v)}" for pid, v in nws) + ")."))
    else:
        out.append(make(meta, "RED", "Net worth below ₹1 crore in one or both of the preceding "
                                     "two financial years ("
                        + ", ".join(f"{pid}: {money(v)}" for pid, v in nws) + ")."))
    nta = fiscals[0].get("netTangibleAssetsMn")
    if nta is None:
        out.append(make(meta, "AMBER", "Net Tangible Assets for the last FY not provided — BSE SME requires "
                                       "≥ ₹ 30.00 mn.", ["financials.periods[0].netTangibleAssetsMn"]))
    else:
        sev = "GREEN" if nta >= BSE_MIN_NTA else "RED"
        out.append(make(meta, sev, f"Net Tangible Assets {money(nta)} (requirement ≥ ₹ 30.00 mn)."))
    return out


@rule("NSE-01", "ELIGIBILITY", "NSE Emerge eligibility criteria", "NSE Emerge: positive net worth")
def nse_networth(iss):
    if iss.offer.get("platform") not in ("NSE_EMERGE", "BOTH_SME"):
        return None
    meta = nse_networth._meta
    nw = iss.latest_period().get("netWorthMn")
    if nw is None:
        return make(meta, "NEEDS_INPUT", "Net worth as at the latest period is needed for the NSE Emerge positive "
                    "net-worth test. Provide netWorthMn (₹ mn) for the latest period.",
                    ["financials.periods[0].netWorthMn"])
    sev = "GREEN" if nw > 0 else "RED"
    return make(meta, sev, f"Net worth as at the latest period: {money(nw)}.")


@rule("NSE-02", "ELIGIBILITY", "NSE Emerge criteria (FCFE, eff. Sep 1, 2024; computation revised Apr 2026)",
      "NSE Emerge: positive Free Cash Flow to Equity in 2 of 3 FYs")
def nse_fcfe(iss):
    if iss.offer.get("platform") not in ("NSE_EMERGE", "BOTH_SME"):
        return None
    meta = nse_fcfe._meta
    fiscals = _fiscals(iss)
    vals = [(p["periodId"], p.get("fcfeMn")) for p in fiscals]
    gaps = [pid for pid, v in vals if v is None]
    if len(vals) < 3 or gaps:
        why = []
        if gaps:
            why.append(f"not provided for {', '.join(gaps)}")
        if len(vals) < 3:
            why.append(f"only {len(vals)} of the 3 preceding FYs are on record")
        return make(meta, "NEEDS_INPUT",
                    f"Free Cash Flow to Equity is not on record for all 3 preceding FYs ({'; '.join(why)}), so "
                    f"this test has not been run. NSE Emerge requires "
                    f"positive FCFE in at least 2 of 3 preceding FYs, computed per NSE's revised methodology "
                    f"(April 2026), which includes proceeds from issuance of capital as a positive component. "
                    f"Provide per-year FCFE (fcfeMn, ₹ mn) computed by the statutory auditor.",
                    ["financials.periods[*].fcfeMn"])
    passing = [pid for pid, v in vals if v > 0]
    detail = ", ".join(f"{pid}: {money(v)}" for pid, v in vals)
    sev = "GREEN" if len(passing) >= 2 else "RED"
    return make(meta, sev, f"Positive FCFE in {len(passing)} of 3 FYs ({detail}).")


# ============================================================== OFFER STRUCTURE

@rule("OS-01", "OFFER_STRUCTURE", "SEBI ICDR (Amendment) Regulations, 2025 — SME GCP cap",
      "General corporate purposes ≤ 15% of issue size or ₹10 crore (lower)")
def os_gcp(iss):
    meta = os_gcp._meta
    fi_amt = ((iss.offer.get("components") or {}).get("freshIssue") or {}).get("amountMn") or 0
    ofs_amt = sum(s.get("amountMn") or 0 for s in ((iss.offer.get("components") or {}).get("offerForSale") or []))
    issue_size = fi_amt + ofs_amt
    cap = min(GCP_MAX_PCT * issue_size, GCP_MAX_ABS) if issue_size else GCP_MAX_ABS
    gcp_items = [o for o in (iss.objects.get("items") or []) if o.get("kind") == "general_corporate"]
    if not gcp_items:
        return make(meta, "INFO", "No general corporate purposes object included.")
    amt = gcp_items[0].get("amountMn")
    if amt is None:
        return make(meta, "AMBER", f"GCP amount is [●] at draft stage. Based on the disclosed issue size of "
                                   f"{money(issue_size)}, GCP must not exceed {money(cap)} at the "
                                   f"Prospectus stage.")
    sev = "GREEN" if amt <= cap else "RED"
    return make(meta, sev, f"GCP {money(amt)} against a cap of {money(cap)}.")


@rule("OS-02", "OFFER_STRUCTURE", "SEBI ICDR (Amendment) Regulations, 2025",
      "No repayment of promoter/promoter-group/related-party loans from proceeds")
def os_promoter_loans(iss):
    meta = os_promoter_loans._meta
    debt_objects = [o for o in (iss.objects.get("items") or []) if o.get("kind") in ("debt_repayment", "subsidiary_investment")]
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
    prom_holders = [h for h in (iss.capital.get("holders") or []) if h.get("category") == "promoter"]
    pre_total = iss.capital.get("sharesOutstanding")
    if not prom_holders:
        return make(meta, "NEEDS_INPUT", "No holder in the shareholder register is tagged as a promoter, so the 20% "
                    "minimum promoter contribution could not be tested. Provide each promoter's pre-issue "
                    "shareholding under capitalStructure.holders with category 'promoter'.",
                    ["capitalStructure.holders"])
    if not pre_total:
        return make(meta, "NEEDS_INPUT", "Pre-issue shares outstanding are not on record, so the promoters' "
                    "percentage holding could not be computed. Provide capitalStructure.sharesOutstanding.",
                    ["capitalStructure.sharesOutstanding"])
    prom = sum(h.get("shares") or 0 for h in prom_holders)
    ofs_prom = sum(s.get("shares") or 0 for s in ((iss.offer.get("components") or {}).get("offerForSale") or [])
                   if "Promoter" in s.get("sellerType", ""))
    post_prom = prom - ofs_prom
    fi = (iss.offer.get("components") or {}).get("freshIssue") or {}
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
    return make(meta, "NEEDS_INPUT", "No underwriter is on record yet. SME issues must be 100% underwritten (≥15% by "
                "the Lead Manager on its own account) before filing — record each underwriter under "
                "intermediaries.underwriters once appointed.", ["intermediaries.underwriters"])


@rule("OS-05", "OFFER_STRUCTURE", "Reg 261 ICDR", "Market maker appointed (3-year obligation)")
def os_market_maker(iss):
    if not iss.is_sme:
        return None
    meta = os_market_maker._meta
    if iss.intermediaries.get("marketMaker"):
        return make(meta, "GREEN", f"Market maker appointed: {(iss.intermediaries.get("marketMaker") or {}).get("name", "[●]")} "
                                   f"(compulsory market making for at least 3 years).")
    return make(meta, "NEEDS_INPUT", "No market maker is on record yet. A market maker is mandatory for an SME issue "
                "(compulsory market making for at least 3 years) — provide intermediaries.marketMaker (name and SEBI "
                "registration number) once appointed.", ["intermediaries.marketMaker"])


@rule("OS-09", "OFFER_STRUCTURE", "Standard Pre-IPO placement conditions (Rule 19(2)(b) SCRR interplay)",
      "Pre-IPO placement ≤ 20% of fresh issue")
def os_pre_ipo(iss):
    meta = os_pre_ipo._meta
    pp = iss.offer.get("preIpoPlacement") or {}
    if not pp.get("intended"):
        return None
    fi_amt = ((iss.offer.get("components") or {}).get("freshIssue") or {}).get("amountMn")
    cap = pp.get("capMn")
    if cap is None or fi_amt is None:
        return make(meta, "AMBER", "Pre-IPO placement intended but cap or fresh-issue amount missing.")
    sev = "GREEN" if cap <= PRE_IPO_MAX_PCT_OF_FI * fi_amt else "RED"
    return make(meta, sev, f"Pre-IPO placement cap {money(cap)} vs 20% of fresh issue "
                           f"({money(PRE_IPO_MAX_PCT_OF_FI * fi_amt)}).")


@rule("OS-13", "OFFER_STRUCTURE", "Objects vs issue size (Schedule VI deployment disclosure)",
      "Stated objects fit within fresh issue proceeds")
def os_objects_fit(iss):
    meta = os_objects_fit._meta
    fi_amt = ((iss.offer.get("components") or {}).get("freshIssue") or {}).get("amountMn")
    if not fi_amt:
        return None
    items = (iss.objects.get("items") or [])
    known = sum(o["amountMn"] for o in items if o.get("amountMn") is not None)
    unquantified = [o for o in items if o.get("amountMn") is None]
    if known > fi_amt + TOL:
        return make(meta, "RED", f"Quantified objects total {money(known)} exceeds the fresh issue of "
                                 f"{money(fi_amt)}.")
    headroom = fi_amt - known
    # GCP and issue expenses are the balancing figures fixed at the Prospectus stage — being [●] now is
    # draft-stage indeterminacy. Any other object without an amount is data the issuer has yet to supply.
    balancing = [o for o in unquantified if o.get("kind") in ("general_corporate", "issue_expenses")]
    pending = [o for o in unquantified if o not in balancing]
    if pending:
        names = ", ".join(o.get("particulars") or o.get("kind") or "unnamed object" for o in pending)
        return make(meta, "NEEDS_INPUT", f"{len(pending)} object(s) carry no amount yet ({names}), so the "
                    f"{money(headroom)} apparent headroom against the {money(fi_amt)} fresh issue is not "
                    f"a real surplus and the fit could not be confirmed. Provide amountMn (₹ mn) for each of those "
                    f"objects.", ["objects.items[*].amountMn"])
    if balancing:
        return make(meta, "AMBER", f"Quantified objects total {money(known)} against a fresh issue of "
                    f"{money(fi_amt)}. The {money(headroom)} balance is not free headroom — it is the "
                    f"unquantified "
                    + " and ".join(dict.fromkeys(o.get("kind", "").replace("_", " ") for o in balancing))
                    + f", which is fixed at the Prospectus stage.")
    return make(meta, "GREEN", f"Quantified objects {money(known)} leave {money(headroom)} headroom "
                               f"for GCP and issue expenses within the {money(fi_amt)} fresh issue.")


def _obj_text(obj: dict) -> str:
    """All free text on an object, lower-cased — objects carry 'particulars', 'briefDescription' and 'detail'."""
    return " ".join(str(obj.get(k) or "") for k in ("particulars", "briefDescription", "detail")).lower()


def _is_unidentified_acquisition(obj: dict) -> bool:
    return obj.get("kind") == "inorganic_growth" and any(
        phrase in _obj_text(obj) for phrase in ("unidentified", "to be identified", "yet to be identified"))


@rule("OS-17", "OFFER_STRUCTURE", "SEBI ICDR (Amendment) Regulations, 2025 — combined GCP + unidentified acquisitions",
      "General corporate purposes plus unidentified acquisitions ≤ 25% of issue size")
def os_gcp_plus_unidentified(iss):
    meta = os_gcp_plus_unidentified._meta
    items = iss.objects.get("items") or []
    unidentified = [o for o in items if _is_unidentified_acquisition(o)]
    gcp_items = [o for o in items if o.get("kind") == "general_corporate"]
    if not unidentified:
        return make(meta, "INFO", "No object is stated as an unidentified acquisition, so only the standalone GCP cap "
                                  "(OS-01) applies. Any acquisition target that remains unidentified at the "
                                  "Prospectus stage brings this combined 25% cap into play.")
    comp = iss.offer.get("components") or {}
    fi_amt = ((comp.get("freshIssue") or {}).get("amountMn") or 0)
    ofs_amt = sum(s.get("amountMn") or 0 for s in (comp.get("offerForSale") or []))
    issue_size = fi_amt + ofs_amt
    if not issue_size:
        return make(meta, "NEEDS_INPUT", "Issue size is not on record, so the combined 25% cap could not be tested.",
                    ["offer.components"])
    named = ", ".join(o.get("particulars") or o.get("kind") or "unnamed object" for o in unidentified)
    amounts = [o.get("amountMn") for o in unidentified + gcp_items]
    if any(a is None for a in amounts):
        return make(meta, "AMBER", f"Object(s) stated as an unidentified acquisition ({named}) are present alongside "
                    f"general corporate purposes, but not every amount is quantified at draft stage. Their combined "
                    f"total must not exceed {money(0.25 * issue_size)} (25% of the {money(issue_size)} "
                    f"issue size) at the Prospectus stage.")
    combined = sum(amounts)
    cap = 0.25 * issue_size
    if combined <= cap:
        return make(meta, "GREEN", f"General corporate purposes plus unidentified acquisitions total "
                                   f"{money(combined)} against a cap of {money(cap)} (25% of issue size).")
    return make(meta, "RED", f"General corporate purposes plus unidentified acquisitions ({named}) total "
                             f"{money(combined)}, exceeding the {money(cap)} cap (25% of the "
                             f"{money(issue_size)} issue size).")


@rule("OS-18", "OFFER_STRUCTURE", "Reg 262 ICDR (threshold reduced to ₹50 crore by the 2025 amendment)",
      "Monitoring agency where fresh issue exceeds ₹50 crore")
def os_monitoring_agency(iss):
    meta = os_monitoring_agency._meta
    fi_amt = (((iss.offer.get("components") or {}).get("freshIssue") or {}).get("amountMn"))
    req = iss.objects.get("monitoringAgencyRequired")
    if fi_amt is None:
        return make(meta, "NEEDS_INPUT", "Fresh issue size is not on record, so the Regulation 262 monitoring-agency "
                    "threshold could not be tested.", ["offer.components.freshIssue.amountMn"])
    over = fi_amt > MONITORING_THRESHOLD_MN
    if over and not req:
        return make(meta, "RED", f"The fresh issue of {money(fi_amt)} exceeds {money(MONITORING_THRESHOLD_MN)} "
                    f"so a credit rating agency must be appointed to monitor the use of proceeds under "
                    f"Regulation 262, but objects.monitoringAgencyRequired is not set. Appoint a monitoring agency "
                    f"and record it.", ["objects.monitoringAgencyRequired"])
    if over:
        return make(meta, "GREEN", f"Fresh issue of {money(fi_amt)} exceeds {money(MONITORING_THRESHOLD_MN)} "
                                   f"and a monitoring agency is recorded as required.")
    if req:
        return make(meta, "GREEN", f"Fresh issue of {money(fi_amt)} is within the {money(MONITORING_THRESHOLD_MN)} "
                                   f"threshold; a monitoring agency is being appointed voluntarily.")
    return make(meta, "INFO", f"Fresh issue of {money(fi_amt)} is within the {money(MONITORING_THRESHOLD_MN)} "
                              f"Regulation 262 threshold, so a monitoring agency is not required. A "
                              f"statutory auditor's certificate on the utilisation of proceeds must instead be "
                              f"submitted to the exchange with each half-yearly result until the proceeds are fully "
                              f"utilised.")


# ============================================================== CONSISTENCY

@rule("CS-01", "CONSISTENCY", "Internal arithmetic tie", "Shareholder register sums to shares outstanding")
def cs_captable(iss):
    meta = cs_captable._meta
    holders = iss.capital.get("holders") or []
    total = sum(h.get("shares") or 0 for h in holders)
    declared = iss.capital.get("sharesOutstanding")
    if declared is None or not holders:
        need = []
        if declared is None:
            need.append("the total number of Equity Shares outstanding (capitalStructure.sharesOutstanding)")
        if not holders:
            need.append("the shareholder register (capitalStructure.holders — name, category and shares held)")
        return make(meta, "NEEDS_INPUT",
                    "The register cannot be reconciled against shares outstanding until you provide "
                    + " and ".join(need) + ".",
                    ["capitalStructure.holders", "capitalStructure.sharesOutstanding"])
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
        vals = [(v.get("revenueByPeriod") or {}).get(p["periodId"]) for v in (iss.business.get("verticals") or [])]
        if rev is None or any(v is None for v in vals):
            continue
        s = sum(vals)
        if abs(s - rev) <= TOL:
            out.append(make(meta, "GREEN", f"{p['periodId']}: verticals sum to {money(s)} = revenue."))
        else:
            out.append(make(meta, "RED", f"{p['periodId']}: verticals sum to {money(s)} but revenue from "
                                         f"operations is {money(rev)}."))
    return out


@rule("CS-03", "CONSISTENCY", "Internal arithmetic tie", "Share capital equals shares × face value")
def cs_capital_fv(iss):
    meta = cs_capital_fv._meta
    fv = float(iss.offer.get("faceValue") or 0)
    out = []
    for p in iss.periods():
        cap, sh = p.get("equityShareCapitalMn"), p.get("sharesOutstandingEnd")
        if cap is None or sh is None:
            continue
        expected = sh * fv / 1e6
        if abs(expected - cap) <= TOL:
            out.append(make(meta, "GREEN", f"{p['periodId']}: {fmt_shares(sh)} × ₹{fv:g} = {money(cap)}."))
        else:
            out.append(make(meta, "RED", f"{p['periodId']}: {fmt_shares(sh)} shares × ₹{fv:g} = "
                                         f"{money(expected)} ≠ stated capital {money(cap)}."))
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
            out.append(make(meta, "GREEN", f"{p['periodId']}: EBITDA {money(stated)} ties to PBT + finance "
                                           f"costs + D&A − other income."))
        else:
            out.append(make(meta, "RED", f"{p['periodId']}: stated EBITDA {money(stated)} ≠ derived "
                                         f"{money(derived)}."))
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
                out.append(make(meta, "GREEN", f"{p['periodId']} {label}: {money(amt)} ties to {pct}% of "
                                               f"revenue."))
            else:
                out.append(make(meta, "RED", f"{p['periodId']} {label}: {money(amt)} stated but {pct}% of "
                                             f"revenue is {money(implied)}."))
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
    checked = 0
    holders = {h.get("name"): h for h in (iss.capital.get("holders") or [])}
    for s in (iss.offer.get("components") or {}).get("offerForSale") or []:
        h = holders.get(s["sellerName"])
        if not h:
            continue  # EL-04 already asks for the seller's register entry
        checked += 1
        if not h.get("isSellingShareholder"):
            out.append(make(meta, "AMBER", f"{s['sellerName']} is in the OFS but not flagged as a selling "
                                           f"shareholder in the register."))
        if s.get("shares") and s["shares"] > h["shares"]:
            out.append(make(meta, "RED", f"{s['sellerName']} offers {fmt_shares(s['shares'])} shares but holds "
                                         f"only {fmt_shares(h['shares'])}."))
        sw, hw = s.get("wacaPerShare"), h.get("waca")
        if isinstance(sw, (int, float)) and isinstance(hw, (int, float)) and abs(sw - hw) > 0.011:
            out.append(make(meta, "RED", f"{s['sellerName']}: WACA in offer table ({sw}) ≠ register ({hw})."))
    if out:
        return out
    if not checked:
        return None  # no seller could be matched to the register — EL-04 carries the ask
    return make(meta, "GREEN", f"OFS seller(s) reconciled to the shareholder register ({checked} of "
                               f"{len((iss.offer.get("components") or {}).get('offerForSale') or [])} matched).")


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
            out.append(make(meta, "GREEN", f"{p['periodId']}: domestic + export = {money(s)} = revenue."))
        else:
            out.append(make(meta, "RED", f"{p['periodId']}: domestic + export = {money(s)} ≠ revenue "
                                         f"{money(rev)}."))
    return out


@rule("CS-09", "CONSISTENCY", "Registrar of Companies conventions", "CIN consistent with state and year")
def cs_cin(iss):
    meta = cs_cin._meta
    cin = iss.identity.get("cin")
    if not cin or len(cin) < 12:
        return make(meta, "NEEDS_INPUT",
                    "The Corporate Identity Number is needed before it can be cross-checked against the "
                    "registered-office state and the year of incorporation. Provide identity.cin exactly as "
                    "printed on the Certificate of Incorporation (21 characters).", ["identity.cin"])
    state_codes = {"Gujarat": "GJ", "Maharashtra": "MH", "Delhi": "DL", "Tamil Nadu": "TN",
                   "Karnataka": "KA", "Telangana": "TG", "West Bengal": "WB", "Uttar Pradesh": "UP",
                   "Rajasthan": "RJ", "Madhya Pradesh": "MP", "Haryana": "HR"}
    st = (iss.identity.get("registeredOffice") or {}).get("state")
    code, year = cin[6:8], cin[8:12]
    inc = iss.identity.get("incorporationDate", "")
    out, checked = [], []
    if st in state_codes:
        checked.append("registered-office state")
        if state_codes[st] != code:
            out.append(make(meta, "AMBER", f"CIN state code '{code}' does not match registered office state {st} — "
                                           f"verify (may be explained by office relocation)."))
    if inc:
        checked.append("incorporation year")
        if inc[:4] != year:
            out.append(make(meta, "AMBER", f"CIN year '{year}' differs from incorporation year {inc[:4]}."))
    if out:
        return out
    if not checked:
        need = [p for p, v in (("identity.registeredOffice.state", st), ("identity.incorporationDate", inc)) if not v]
        return make(meta, "NEEDS_INPUT", f"CIN {cin} could not be cross-checked — neither a recognised "
                    f"registered-office state nor an incorporation date is on record to compare it against. "
                    f"Provide {' and '.join(need) or 'identity.registeredOffice.state'}.",
                    need or ["identity.registeredOffice.state"])
    return make(meta, "GREEN", f"CIN consistent with the {' and '.join(checked)}.")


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
            out.append(make(meta, "INFO", f"{newer['periodId']}: net worth moved {money(nw1 - nw0)} vs PAT "
                                          f"{money(pat)} — difference {money(gap)} should be "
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
    # This rule is pure presence-detection: an absent block is an unanswered question, not a defect.
    missing = [(label, path) for ok, label, path in checks if not ok]
    for label, path in missing:
        out.append(make(meta, "NEEDS_INPUT", f"Not yet provided: {label}. Supply {path}.", [path]))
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
        out.append(make(meta, "NEEDS_INPUT", "KPIs are disclosed but no CA/auditor KPI certificate is on record. "
                        "Provide the certifying CA and a certificate with purpose 'KPI' under "
                        "intermediaries.certifyingCA.certificates.", ["intermediaries.certifyingCA.certificates"]))
    if not kc.get("auditCommitteeResolutionDate"):
        out.append(make(meta, "AMBER", "Audit Committee approval date for KPIs not recorded — required, along "
                                       "with confirmation that no other KPIs were shared with investors in the "
                                       "preceding three years.", ["financials.kpiCertification"]))
    # Both sub-checks emit a finding when their input is absent, so an empty `out` means both were verified.
    return out or make(meta, "GREEN", "KPI certificate and Audit Committee approval recorded.")


@rule("CP-03", "COMPLETENESS", "Reg 246 ICDR / exchange checklists", "Mandatory intermediaries appointed")
def cp_intermediaries(iss):
    meta = cp_intermediaries._meta
    out = []
    if not iss.intermediaries.get("leadManagers"):
        out.append(make(meta, "NEEDS_INPUT", "Lead Manager not yet on record — provide the name and SEBI registration "
                        "number under intermediaries.leadManagers once appointed.", ["intermediaries.leadManagers"]))
    if not iss.intermediaries.get("registrar"):
        out.append(make(meta, "NEEDS_INPUT", "Registrar to the Offer not yet on record — provide the name and SEBI "
                        "registration number under intermediaries.registrar once appointed.",
                        ["intermediaries.registrar"]))
    aud = iss.intermediaries.get("statutoryAuditor") or {}
    if not aud.get("peerReviewCertNo"):
        out.append(make(meta, "AMBER", "Statutory auditor peer-review certificate number not recorded — restated "
                                       "financials must be certified by a peer-reviewed auditor.",
                        ["intermediaries.statutoryAuditor.peerReviewCertNo"]))
    # Each sub-check emits a finding when its input is absent, so an empty `out` means all three were verified.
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
    rfs = (iss.d.get("riskFactors") or {}).get("top10") or []
    if not rfs:
        return make(meta, "NEEDS_INPUT", "No risk factors are on record, so the risks implied by the issuer's own "
                    "numbers could not be cross-checked against the top-10. Provide riskFactors.top10.",
                    ["riskFactors.top10"])
    top10 = " ".join(rf["text"].lower() for rf in rfs)
    out, checked = [], []
    conc = (iss.business.get("customerConcentration") or {}).get("byPeriod") or {}
    latest = conc.get(iss.latest_period()["periodId"]) or {}
    if latest.get("top10Pct") is not None:
        checked.append("customer concentration")
        if latest["top10Pct"] > 50 and "customer" not in top10:
            out.append(make(meta, "AMBER", f"Top-10 customers contribute {latest['top10Pct']}% of revenue but no "
                                           f"customer-concentration risk factor found."))
    cf_periods = [p for p in iss.periods() if p.get("cashFlowOperatingMn") is not None]
    if cf_periods:
        checked.append("operating cash flows")
        neg_cf = [p["periodId"] for p in cf_periods if p["cashFlowOperatingMn"] < 0]
        if neg_cf and "cash flow" not in top10:
            out.append(make(meta, "AMBER", f"Negative operating cash flows in {', '.join(neg_cf)} but no cash-flow "
                                           f"risk factor found."))
    lit = iss.legal.get("litigation")
    if lit is not None:
        checked.append("litigation")
        if lit and "proceeding" not in top10 and "litigation" not in top10 and "legal" not in top10:
            out.append(make(meta, "AMBER", "Outstanding litigation exists but no litigation risk factor found."))
    if out:
        return out
    if not checked:
        return make(meta, "NEEDS_INPUT", "No customer-concentration, operating cash-flow or litigation data is on "
                    "record, so the top-10 risk factors could not be cross-checked against the issuer's own numbers. "
                    "Provide business.customerConcentration, cashFlowOperatingMn per period and legal.litigation.",
                    ["business.customerConcentration", "financials.periods[*].cashFlowOperatingMn",
                     "legal.litigation"])
    return make(meta, "GREEN", f"Risk archetypes implied by the {', '.join(checked)} data are covered in the top-10 "
                               f"risk factors.")


@rule("AD-02", "ADVISORY", "Companies Act 2013 s.149 / LODR board composition", "Board composition")
def ad_board(iss):
    meta = ad_board._meta
    dirs = (iss.people.get("directors") or [])
    indep = [d for d in dirs if is_independent_director(d.get("designation", ""))]
    out = []
    if len(indep) < 2:
        out.append(make(meta, "AMBER", f"Only {len(indep)} independent director(s) — verify board composition "
                                       f"requirements applicable on listing."))
    else:
        out.append(make(meta, "GREEN", f"Board of {len(dirs)} includes {len(indep)} independent directors."))
    return out


@rule("EL-13", "ELIGIBILITY", "BSE SME / NSE Emerge listing criteria (leverage, applied ex-financials)",
      "Leverage ratio not more than 3:1")
def el_leverage(iss):
    meta = el_leverage._meta
    fiscals = _fiscals(iss)
    if not fiscals:
        return make(meta, "NEEDS_INPUT", "No full financial year is on record, so the leverage ratio could not "
                    "be computed.", ["financials.periods"])
    p = fiscals[0]
    debt, nw = p.get("totalBorrowingsMn"), p.get("netWorthMn")
    if debt is None or nw is None:
        return make(meta, "NEEDS_INPUT", f"Total borrowings and/or net worth are not on record for {p['periodId']}, "
                    f"so the leverage ratio could not be computed.",
                    ["financials.periods[*].totalBorrowingsMn", "financials.periods[*].netWorthMn"])
    # Lending and finance businesses run structurally geared and the criterion is not applied to them;
    # we surface that rather than pass or fail such an issuer on a ratio that does not govern it.
    text = " ".join(str(iss.business.get(k) or "") for k in ("overview", "industriesServed")).lower()
    financial = any(w in text for w in ("nbfc", "non-banking financial", "lending", "microfinance",
                                        "housing finance", "banking"))
    if nw <= 0:
        return make(meta, "RED", f"Net worth is {money(nw)} as at {p['periodId']} — a negative or nil net "
                                 f"worth fails the exchange net-worth condition and makes the leverage ratio "
                                 f"meaningless.")
    ratio = debt / nw
    detail = (f"Total borrowings {money(debt)} against net worth {money(nw)} as at "
              f"{p['periodId']} — {ratio:.2f}:1.")
    if financial:
        return make(meta, "INFO", f"{detail} The 3:1 leverage criterion is applied excluding financial-sector "
                                  f"issuers, and this issuer appears to be one — confirm the position with the "
                                  f"designated stock exchange.")
    if ratio <= MAX_LEVERAGE:
        return make(meta, "GREEN", f"{detail} Within the {MAX_LEVERAGE:.0f}:1 exchange limit.")
    return make(meta, "RED", f"{detail} This exceeds the {MAX_LEVERAGE:.0f}:1 leverage limit applied by the SME "
                             f"platforms.")


@rule("OS-07", "OFFER_STRUCTURE", "Reg 268(1) ICDR — minimum number of allottees (raised from 50)",
      "Offer can achieve the minimum of 200 allottees")
def os_min_allottees(iss):
    meta = os_min_allottees._meta
    if not iss.is_sme:
        return make(meta, "INFO", "Chapter IX minimum of 200 allottees does not apply; a mainboard issue is "
                                  "subject to its own minimum under Regulation 49.")
    comp = iss.offer.get("components") or {}
    fi = ((comp.get("freshIssue") or {}).get("amountMn") or 0)
    ofs = sum(s.get("amountMn") or 0 for s in (comp.get("offerForSale") or []))
    issue_size = fi + ofs
    if not issue_size:
        return make(meta, "NEEDS_INPUT", "Issue size is not on record, so it could not be tested whether the "
                    "offer can reach 200 allottees.", ["offer.components"])
    # Allotment is a post-issue fact, but the offer can be structurally incapable of reaching 200
    # allottees: at the SME minimum application of ₹2 lakh, a small issue simply cannot be spread
    # that widely. That much is testable now, and a failure here cannot be fixed after filing.
    capacity = issue_size / MIN_APPLICATION_VALUE_MN
    if capacity < MIN_ALLOTTEES_SME:
        return make(meta, "RED",
                    f"An issue of {money(issue_size)} can be allotted to at most {capacity:.0f} applicants "
                    f"at the ₹{MIN_APPLICATION_VALUE_MN * 10:.0f} lakh minimum application size, so the "
                    f"{MIN_ALLOTTEES_SME}-allottee minimum under Regulation 268(1) cannot be met. Increase the "
                    f"issue size.")
    if capacity < MIN_ALLOTTEES_SME * 2:
        return make(meta, "AMBER",
                    f"An issue of {money(issue_size)} allows at most {capacity:.0f} applicants at the "
                    f"minimum application size, against the {MIN_ALLOTTEES_SME}-allottee minimum under "
                    f"Regulation 268(1). The margin is thin — the offer will fail if applications skew towards "
                    f"larger bids, and allotment cannot be completed below the minimum.")
    return make(meta, "GREEN",
                f"An issue of {money(issue_size)} can be spread across up to {capacity:.0f} applicants at "
                f"the minimum application size, comfortably above the {MIN_ALLOTTEES_SME}-allottee minimum. "
                f"Reaching it remains a condition of allotment.")

# ============================================================== EVIDENCE
# A disclosure the issuer cannot back is where the exchange's observations come from. These rules
# read the evidence catalogue (ipo_setu/evidence.py) against what the issuer has actually obtained.
# Outstanding items are grouped by the party who has to sign, because that is how the work is
# actually chased — one request per professional, not one per line.

@rule("EV-01", "EVIDENCE", "ICDR Schedule V/VI — disclosures must be supported",
      "Certificates, consents and agreements backing the disclosures")
def ev_outstanding(iss):
    meta = ev_outstanding._meta
    from .. import evidence as ev
    states = ev.assess(iss)
    applicable = [s for s in states if s.status != "not_applicable"]
    if not applicable:
        return None
    # Only chase what is owed for the DRAFT. Items that fall due with the RHP, or that can only
    # exist after the draft is filed, are reported separately rather than as a gap.
    due = [s for s in applicable if s.due_now]
    later = [s for s in applicable if not s.due_now and s.status != "received"]
    outstanding = [s for s in due if s.status in ("not_started", "requested")]
    out_later = []
    if later:
        out_later.append(make(meta, "INFO",
                              f"{len(later)} item(s) are not due for the draft filing and are tracked for "
                              f"later: {'; '.join(x.spec.title for x in later)}."))
    if not outstanding:
        return [make(meta, "GREEN", f"All {len(due)} certificates, consents, agreements and source "
                                    f"documents due for the draft filing are recorded as received.")] + out_later
    by_party: dict[str, list] = {}
    for s in outstanding:
        by_party.setdefault(s.spec.party, []).append(s)
    out = []
    for party, items in sorted(by_party.items(), key=lambda kv: -len(kv[1])):
        titles = "; ".join(f"{s.spec.title}" + (" (requested)" if s.status == "requested" else "")
                           for s in items)
        chapters = sorted({c for s in items for c in s.spec.backs})
        out.append(make(meta, "NEEDS_INPUT",
                        f"{len(items)} item(s) outstanding from the {ev.PARTIES.get(party, party)}: {titles}. "
                        f"These support: {', '.join(chapters) if chapters else 'the offer document generally'}.",
                        [f"evidence.{s.spec.kind}s[{s.spec.id}]" for s in items]))
    return out + out_later


@rule("EV-02", "EVIDENCE", "ICAI / ICSI UDIN requirement",
      "UDIN recorded for each professional certificate")
def ev_udin(iss):
    meta = ev_udin._meta
    from .. import evidence as ev
    bad = [s for s in ev.assess(iss) if s.missing_udin]
    if not bad:
        return None
    return make(meta, "AMBER",
                f"{len(bad)} certificate(s) are recorded as received but carry no UDIN: "
                f"{'; '.join(s.spec.title for s in bad)}. A UDIN is what makes a professional "
                f"certificate verifiable on the ICAI/ICSI portal — record it before filing.",
                [f"evidence.certificates[{s.spec.id}].udin" for s in bad])


@rule("EV-03", "EVIDENCE", "ICDR Schedule VI — dated supporting documents",
      "Date of issue recorded for each item of evidence")
def ev_dates(iss):
    meta = ev_dates._meta
    from .. import evidence as ev
    bad = [s for s in ev.assess(iss) if s.missing_date]
    if not bad:
        return None
    return make(meta, "AMBER",
                f"{len(bad)} item(s) are recorded as received but undated: "
                f"{'; '.join(s.spec.title for s in bad)}. Several certificates must be current as at "
                f"the filing date, so the date is part of the evidence.",
                [f"evidence.certificates[{s.spec.id}].dateOfIssue" for s in bad])


@rule("EV-04", "EVIDENCE", "ICDR Schedule V; Reg 246(3)",
      "Schedule V due diligence certificate accompanies the draft")
def ev_due_diligence(iss):
    meta = ev_due_diligence._meta
    from .. import evidence as ev
    st = {s.spec.id: s for s in ev.assess(iss)}.get("cert.due-diligence")
    if st is None:
        return None
    if st.status == "received":
        return make(meta, "GREEN", "The Schedule V due diligence certificate is recorded as issued by the "
                                   "Lead Manager.")
    return make(meta, "NEEDS_INPUT",
                "The due diligence certificate in the Schedule V format is not yet on record. It is filed "
                "with the draft offer document and the draft is not a valid filing without it — this is the "
                "Lead Manager's own deliverable and cannot be prepared by the issuer.",
                ["evidence.certificates[cert.due-diligence]"])


@rule("EV-05", "EVIDENCE", "Diligence prompt", "Evidence coverage")
def ev_coverage(iss):
    meta = ev_coverage._meta
    from .. import evidence as ev
    s = ev.summary(iss)
    if not s["applicable"]:
        return None
    return make(meta, "INFO",
                f"Evidence coverage {s['pctComplete']:.0f}% — {s['received']} of {s['dueNow']} items due for "
                f"the draft filing are received, {s['requested']} requested, {s['outstanding']} not yet "
                f"started. A further {s['later']} fall due with the RHP or after filing, and "
                f"{s['total'] - s['applicable']} are not applicable to this offer.")


# ======================================================= EXCHANGE REVIEW (XD-*)
# BSE publishes the defects it sends observations on, and rejection carries a six-month
# cooling-off. These rules check what the exchange actually rejects filings for, rather than
# what the regulation says — which is the difference between passing the law and passing review.
# Source: BSE guidance to merchant bankers on preparation of offer documents.

_XD_CITE = "BSE guidance to merchant bankers — published defects in offer documents"


def _amount(v) -> float | None:
    """Litigation amounts may be a number or one of 'Nil' / 'Not Quantifiable' / 'NA'."""
    if isinstance(v, (int, float)):
        return float(v)
    return 0.0 if str(v).strip().lower() == "nil" else None


@rule("XD-01", "EXCHANGE_REVIEW", _XD_CITE,
      "Aggregate litigation against the issuer measured against net worth")
def xd_litigation_vs_networth(iss):
    meta = xd_litigation_vs_networth._meta
    lit = iss.legal.get("litigation") or []
    if not lit:
        return make(meta, "NEEDS_INPUT", "No litigation schedule is on record, so exposure could not be measured "
                    "against net worth. A nil return is itself a disclosure — record it explicitly.",
                    ["legal.litigation"])
    fiscals = _fiscals(iss)
    nw = fiscals[0].get("netWorthMn") if fiscals else None
    if nw is None:
        return make(meta, "NEEDS_INPUT", "Net worth is not on record, so aggregate litigation could not be "
                    "measured against it.", ["financials.periods[*].netWorthMn"])
    against = [x for x in lit if x.get("direction") == "against"]
    amounts = [_amount(x.get("amountMn")) for x in against]
    unquantified = [x for x, a in zip(against, amounts) if a is None]
    total = sum(a for a in amounts if a is not None)
    note = ""
    if unquantified:
        note = (f" A further {len(unquantified)} matter(s) are not quantified and are excluded from this total — "
                f"the exchange treats unquantified exposure as a disclosure gap in its own right.")
    if nw <= 0:
        return make(meta, "RED", f"Net worth is {money(nw)}, so any litigation exposure exceeds it.{note}")
    pct = total / nw
    detail = (f"Aggregate litigation against the issuer, its promoters and directors is {money(total)} "
              f"against net worth of {money(nw)} ({pct:.0%}).")
    if pct >= 1.0:
        return make(meta, "RED", f"{detail} Litigation exceeding net worth is a published ground for exchange "
                                 f"observations. Disclose a specific action plan and the basis on which no "
                                 f"provision has been made.{note}")
    if pct >= 0.5:
        return make(meta, "AMBER", f"{detail} At more than half of net worth this ordinarily attracts a request "
                                   f"for an action plan and the basis for non-provision.{note}")
    return make(meta, "GREEN", f"{detail} Within the range the exchanges ordinarily accept without a specific "
                               f"action plan.{note}")


@rule("XD-02", "EXCHANGE_REVIEW", _XD_CITE,
      "Sudden spurt in revenue before filing is explained")
def xd_revenue_spurt(iss):
    meta = xd_revenue_spurt._meta
    fiscals = _fiscals(iss)
    if len(fiscals) < 2:
        return None
    rows = [(p["periodId"], p.get("revenueFromOperationsMn")) for p in fiscals]
    if any(v is None for _, v in rows):
        return make(meta, "NEEDS_INPUT", "Revenue from operations is not on record for every year presented, so "
                    "year-on-year growth could not be tested.",
                    ["financials.periods[*].revenueFromOperationsMn"])
    spurts = []
    for (cur_id, cur), (prev_id, prev) in zip(rows, rows[1:]):
        if prev and prev > 0 and (cur - prev) / prev > 1.0:
            g = (cur - prev) / prev
            spurts.append(f"{prev_id} to {cur_id}: {money(prev)} to {money(cur)} ({g:.0%})")
    if not spurts:
        return make(meta, "GREEN", "No year-on-year revenue growth above 100% in the years presented.")
    return make(meta, "AMBER",
                f"Revenue more than doubled in the period(s) preceding the filing — {'; '.join(spurts)}. A sudden "
                f"spurt in business before an issue is a published ground for exchange observations. Explain the "
                f"drivers specifically (new customers, new capacity, orders won) in “Management's Discussion and "
                f"Analysis”, and be prepared to evidence them.")


@rule("XD-03", "EXCHANGE_REVIEW", _XD_CITE,
      "Trade receivables are supported by a collection strategy")
def xd_receivables(iss):
    meta = xd_receivables._meta
    fiscals = _fiscals(iss)
    if not fiscals:
        return None
    p = fiscals[0]
    tr, rev = p.get("tradeReceivablesMn"), p.get("revenueFromOperationsMn")
    if tr is None or not rev:
        return make(meta, "NEEDS_INPUT", "Trade receivables and/or revenue are not on record, so days of sales "
                    "outstanding could not be computed.",
                    ["financials.periods[*].tradeReceivablesMn", "financials.periods[*].revenueFromOperationsMn"])
    dso = tr / rev * 365
    detail = (f"Trade receivables of {money(tr)} on revenue of {money(rev)} as at {p['periodId']} — "
              f"{dso:.0f} days of sales outstanding.")
    if dso > 180:
        return make(meta, "RED", f"{detail} Receivables at this level are a published ground for exchange "
                                 f"observations. Disclose the ageing, the collection strategy and the basis for "
                                 f"the expected credit loss allowance.")
    if dso > 120:
        return make(meta, "AMBER", f"{detail} Above roughly 120 days the exchanges ordinarily ask for the ageing "
                                   f"profile and a collection strategy.")
    return make(meta, "GREEN", f"{detail} Within the range the exchanges ordinarily accept.")


@rule("XD-04", "EXCHANGE_REVIEW", _XD_CITE,
      "Working capital object is proportionate to historical requirement")
def xd_working_capital(iss):
    meta = xd_working_capital._meta
    wc = [o for o in (iss.objects.get("items") or []) if o.get("kind") == "working_capital"]
    if not wc:
        return None
    amt = sum(o.get("amountMn") or 0 for o in wc)
    if not amt:
        return make(meta, "AMBER", "A working capital object is included but not quantified at draft stage. The "
                    "estimate must be supported by a chartered accountant's working showing the holding periods "
                    "assumed for each element.")
    fiscals = _fiscals(iss)
    tr = [p.get("tradeReceivablesMn") for p in fiscals]
    if len(tr) < 2 or any(v is None for v in tr):
        return make(meta, "NEEDS_INPUT", "Trade receivables are not on record for consecutive years, so the "
                    "working capital object could not be compared with the historical requirement.",
                    ["financials.periods[*].tradeReceivablesMn"])
    # The largest annual increase in receivables is a conservative proxy for the incremental
    # working capital the business has actually consumed in a year.
    steps = [a - b for a, b in zip(tr, tr[1:])]
    biggest = max(steps) if steps else 0
    if biggest <= 0:
        return make(meta, "AMBER", f"A working capital object of {money(amt)} is proposed, but receivables "
                    f"did not grow in the years presented, so the incremental requirement is not evident from the "
                    f"historical figures. Set out the basis of the estimate.")
    ratio = amt / biggest
    detail = (f"Working capital object of {money(amt)} against the largest historical annual increase in "
              f"receivables of {money(biggest)} ({ratio:.1f}x).")
    if ratio > 3.0:
        return make(meta, "AMBER", f"{detail} A working capital estimate implying growth well beyond the "
                                   f"historical trend is a published ground for exchange observations. Support it "
                                   f"with the assumed holding periods and the order book underpinning it.")
    return make(meta, "GREEN", f"{detail} Proportionate to the historical requirement.")


@rule("XD-05", "EXCHANGE_REVIEW", _XD_CITE, "Each object states a specific purpose")
def xd_vague_objects(iss):
    meta = xd_vague_objects._meta
    items = iss.objects.get("items") or []
    if not items:
        return None
    vague = []
    for o in items:
        # These two are defined by regulation rather than by narrative, and are capped elsewhere.
        if o.get("kind") in ("general_corporate", "issue_expenses"):
            continue
        if len(str(o.get("briefDescription") or "").strip()) < 80:
            vague.append(o.get("particulars") or o.get("kind") or "unnamed object")
    if not vague:
        return make(meta, "GREEN", f"All {len(items)} objects state a specific purpose.")
    return make(meta, "AMBER",
                f"{len(vague)} object(s) are stated without a specific description of purpose — "
                f"{'; '.join(vague)}. Objects expressed in general terms are a published ground for exchange "
                f"observations; state what will be bought or built, where, and to what capacity.",
                ["objects.items[*].briefDescription"])


@rule("XD-06", "EXCHANGE_REVIEW", _XD_CITE,
      "Capital expenditure objects set out concrete implementation steps")
def xd_capex_detail(iss):
    meta = xd_capex_detail._meta
    capex = [o for o in (iss.objects.get("items") or []) if o.get("kind") == "capex"]
    if not capex:
        return None
    thin = [o for o in capex if not (o.get("detail") or {})]
    if not thin:
        return make(meta, "GREEN", f"All {len(capex)} capital expenditure object(s) carry implementation detail.")
    names = "; ".join(str(o.get("particulars") or o.get("kind")) for o in thin)
    return make(meta, "AMBER",
                f"{len(thin)} of {len(capex)} capital expenditure object(s) carry no implementation detail — "
                f"{names}. The exchanges ask for the location, the capacity being added, the quotations relied on "
                f"and the deployment schedule; capex objects without concrete steps are a published defect.",
                ["objects.items[*].detail"])


@rule("XD-07", "EXCHANGE_REVIEW", _XD_CITE,
      "Approvals required for the proposed activities are in place")
def xd_approvals(iss):
    meta = xd_approvals._meta
    approvals = iss.legal.get("governmentApprovals") or []
    expanding = any(o.get("kind") in ("capex", "inorganic_growth") for o in (iss.objects.get("items") or []))
    if not approvals:
        return make(meta, "NEEDS_INPUT", "No government or statutory approvals are on record. The exchanges check "
                    "that every licence and clearance needed for the existing and the proposed activities is held "
                    "or applied for.", ["legal.governmentApprovals"])
    pending = [a for a in approvals if a.get("status") == "applied"]
    missing = [a for a in approvals if a.get("status") == "not_yet_applied"]
    out = []
    if missing:
        out.append(make(meta, "RED",
                        f"{len(missing)} approval(s) have not yet been applied for — "
                        f"{'; '.join(str(a.get('approval', '')) for a in missing)}. Missing licences or clearances "
                        f"for the proposed activities are a published ground for exchange observations."))
    if pending:
        tail = (" The objects include capital expenditure or an acquisition, so the exchange will ask whether the "
                "proposed activity can lawfully commence on the timeline disclosed." if expanding else "")
        out.append(make(meta, "AMBER" if expanding else "INFO",
                        f"{len(pending)} approval(s) are applied for but not yet obtained — "
                        f"{'; '.join(str(a.get('approval', '')) for a in pending)}.{tail}"))
    if not out:
        return make(meta, "GREEN", f"All {len(approvals)} recorded approvals are obtained.")
    return out


@rule("XD-10", "EXCHANGE_REVIEW", _XD_CITE,
      "Related-party transactions are proportionate and at arm's length")
def xd_related_party(iss):
    meta = xd_related_party._meta
    rp = iss.financials.get("relatedParty") or {}
    fiscals = _fiscals(iss)
    if not rp:
        return make(meta, "NEEDS_INPUT",
                    "Related-party transactions are not on record as structured data, so they could not be "
                    "measured against revenue. The exchanges test the proportion and ask whether the "
                    "transactions were at arm's length and approved by the Audit Committee.",
                    ["financials.relatedParty"])
    by_period = rp.get("byPeriod") or {}
    out = []

    # Proportion — a large related-party share of revenue is a published ground for observations.
    worst = None
    for p in fiscals:
        pid = p["periodId"]
        total, rev = by_period.get(pid), p.get("revenueFromOperationsMn")
        if total is None or not rev:
            continue
        pct = total / rev
        if worst is None or pct > worst[1]:
            worst = (pid, pct, total, rev)
    if worst is None:
        out.append(make(meta, "NEEDS_INPUT",
                        "Related-party totals are not recorded for the years presented, so the proportion of "
                        "revenue could not be computed.", ["financials.relatedParty.byPeriod"]))
    else:
        pid, pct, total, rev = worst
        detail = (f"Related-party transactions peak at {money(total)} in {pid}, being {pct:.2%} of "
                  f"revenue from operations of {money(rev)}.")
        if pct >= 0.25:
            out.append(make(meta, "RED", f"{detail} At this level the exchanges ordinarily question whether the "
                                         f"reported revenue is arm's length third-party business."))
        elif pct >= 0.10:
            out.append(make(meta, "AMBER", f"{detail} Above roughly 10% the exchanges ask for the commercial "
                                           f"rationale and the basis on which the pricing was determined."))
        else:
            out.append(make(meta, "GREEN", f"{detail} A proportion the exchanges ordinarily accept."))

    # Arm's length and Audit Committee approval are assertions, so they must be on record as such.
    ASSERTIONS = (
        ("armsLengthConfirmed",
         "Confirmation that every related-party transaction in the periods presented was on an arm's "
         "length basis is not on record.",
         "It is recorded that one or more related-party transactions were NOT on an arm's length basis. "
         "This must be disclosed with the commercial rationale and the basis of pricing; the exchanges "
         "treat a non-arm's-length transaction as material."),
        ("auditCommitteeApproved",
         "Confirmation that the related-party transactions were approved by the Audit Committee is not "
         "on record.",
         "It is recorded that the related-party transactions were NOT approved by the Audit Committee. "
         "Approval is required under the Listing Regulations and its absence will attract observations."),
    )
    for key, missing_msg, negative_msg in ASSERTIONS:
        v = rp.get(key)
        if v is None:
            out.append(make(meta, "NEEDS_INPUT", missing_msg, [f"financials.relatedParty.{key}"]))
        elif not v:
            out.append(make(meta, "RED", negative_msg))
    return out


@rule("CS-11", "CONSISTENCY", "Internal arithmetic tie",
      "Related-party totals tie to the itemised transactions")
def cs_related_party_tie(iss):
    meta = cs_related_party_tie._meta
    rp = iss.financials.get("relatedParty") or {}
    stated, txns = rp.get("byPeriod") or {}, rp.get("transactions") or []
    if not stated or not txns:
        return None
    bad = []
    for pid, total in stated.items():
        derived = sum((t.get("byPeriod") or {}).get(pid, 0.0) for t in txns)
        if abs(derived - total) > TOL:
            bad.append(f"{pid}: itemised {money(derived)} vs stated {money(total)}")
    if bad:
        return make(meta, "RED", f"The related-party totals do not tie to the itemised transactions — "
                                 f"{'; '.join(bad)}.",
                    ["financials.relatedParty.byPeriod", "financials.relatedParty.transactions"])
    return make(meta, "GREEN", f"Related-party totals tie to the {len(txns)} itemised transactions across "
                               f"{len(stated)} period(s).")


@rule("CS-12", "COMPLETENESS", "ICDR Schedule VI (Capital Structure) — details of shares pledged",
      "Promoter shareholding pledge status disclosed")
def cs_pledge_disclosed(iss):
    meta = cs_pledge_disclosed._meta
    if "pledgedShares" not in iss.capital:
        return make(meta, "NEEDS_INPUT",
                    "A real filing states affirmatively whether any Promoter or Promoter Group "
                    "shareholding is pledged or otherwise encumbered, even to say none is. This has "
                    "not been recorded either way. Record capitalStructure.pledgedShares — an empty "
                    "list confirms none.",
                    ["capitalStructure.pledgedShares"])
    pledges = iss.capital.get("pledgedShares") or []
    if not pledges:
        return make(meta, "GREEN", "No Promoter or Promoter Group shares are recorded as pledged.")
    subsisting = [p for p in pledges if (p.get("status") or "subsisting") == "subsisting"]
    if not subsisting:
        return make(meta, "GREEN", f"{len(pledges)} pledge(s) recorded, all released.")
    return make(meta, "AMBER",
                f"{len(subsisting)} pledge(s) of Promoter/Promoter Group shares are recorded as "
                f"subsisting. This is a required Capital Structure disclosure and typically also a "
                f"standalone risk factor — confirm it is addressed in Risk Factors.",
                ["capitalStructure.pledgedShares", "riskFactors"])


@rule("XD-12", "EXCHANGE_REVIEW", _XD_CITE,
      "Technical terms used in the document are defined")
def xd_undefined_terms(iss):
    meta = xd_undefined_terms._meta
    prose = " ".join(str(x) for x in [
        iss.business.get("overview") or "",
        iss.business.get("industriesServed") or "",
        " ".join(str(v.get("name", "")) for v in (iss.business.get("verticals") or [])),
        " ".join(str(s.get("text", s) if isinstance(s, dict) else s)
                 for s in (iss.business.get("strengths") or [])),
        " ".join(str(o.get("briefDescription") or "") for o in (iss.objects.get("items") or [])),
    ])
    if not prose.strip():
        return None
    defined = {str(g.get("term", "")).strip().lower()
               for g in (iss.business.get("glossary") or [])}
    # Acronyms and unit-like tokens are what the exchange picks up on: an all-caps run of 2-6
    # letters, or a letter-digit machine designation. Common English and regulatory acronyms
    # are excluded because they are defined in the Abbreviations block already.
    COMMON = {"SEBI", "ICDR", "DRHP", "RHP", "IPO", "SME", "BSE", "NSE", "GST", "PAN", "CIN",
              "MOA", "AOA", "ROC", "KMP", "QIB", "NII", "RII", "ASBA", "UPI", "EPF", "ESIC",
              "MSME", "INR", "USD", "CEO", "CFO", "MD", "AND", "THE", "FOR", "OUR", "LLP",
              "EBITDA", "PAT", "PBT", "NAV", "EPS", "ROCE", "RONW", "FY", "IT", "HR", "OEM"}
    found = {m for m in re.findall(r"\b[A-Z]{2,6}\b", prose)} - COMMON
    undefined = sorted(x for x in found if x.lower() not in defined)
    if not undefined:
        n = len(defined)
        return make(meta, "GREEN", f"No undefined technical acronym found in the business and objects "
                                   f"narrative" + (f"; {n} term(s) are defined in the glossary." if n
                                                   else "."))
    return make(meta, "AMBER",
                f"{len(undefined)} technical term(s) appear in the narrative but are not defined: "
                f"{', '.join(undefined)}. Technical terms left undefined in the Definitions chapter "
                f"are a published ground for exchange observations. Add them to business.glossary.",
                ["business.glossary"])


@rule("CP-05", "COMPLETENESS", "Companies Act 2013 s.26; ICDR Schedule VI (cover page and General Information)",
      "Core issuer particulars are on record")
def cp_identity_particulars(iss):
    meta = cp_identity_particulars._meta
    idn = iss.identity or {}
    addr = idn.get("registeredOffice") or {}
    co = idn.get("complianceOfficer") or {}
    missing = []
    if not str(idn.get("cin") or "").strip():
        missing.append(("identity.cin", "the Corporate Identity Number"))
    if not str(idn.get("incorporationDate") or "").strip():
        missing.append(("identity.incorporationDate", "the date of incorporation"))
    if not str(idn.get("rocOffice") or "").strip():
        missing.append(("identity.rocOffice", "the Registrar of Companies with which the issuer is registered"))
    # The registered office appears on the cover page, so a partial address is itself a defect.
    addr_gaps = [k for k in ("line1", "city", "state", "pincode") if not str(addr.get(k) or "").strip()]
    if addr_gaps:
        missing.append(("identity.registeredOffice",
                        f"the registered office address (missing {', '.join(addr_gaps)}), which is "
                        f"printed on the cover page"))
    if not str(co.get("name") or "").strip():
        missing.append(("identity.complianceOfficer.name",
                        "the name of the Company Secretary and Compliance Officer, who is the "
                        "contact for investor grievances"))
    if not missing:
        return make(meta, "GREEN", "Core issuer particulars — CIN, date of incorporation, RoC, registered "
                                   "office and compliance officer — are all on record.")
    return make(meta, "NEEDS_INPUT",
                "The following core particulars are not yet on record: "
                + "; ".join(d for _, d in missing) + ".",
                [f for f, _ in missing])


# ---------------------------------------------------------------- sector licensing
# The approvals chapter is the one place where "what is required" depends entirely on
# what the company does. ipo_setu.sectors holds that map; these rules apply it.

@rule("SEC-01", "EXCHANGE_REVIEW",
      "Government approvals — ICDR Schedule VI (Part A) read with the sector's own statutes",
      "Sector licences and approvals identified")
def sec_licences(iss):
    meta = sec_licences._meta
    from .. import sectors as SEC

    detected = SEC.detect(iss)
    if not detected:
        return make(meta, "NEEDS_INPUT",
                    "We could not tell from your business description which licensing regime "
                    "applies, so we cannot tell you which approvals the offer document must "
                    "list. Describe what the company actually does — what it makes, or which "
                    "service it provides — in the business overview.",
                    ["business.overview", "business.verticals"])

    required = SEC.required_approvals(iss)
    # SEC.declared_approval_ids matches an explicit id where the record carries one, else a
    # number-format match (GSTIN/PAN/TAN/EPF) — deliberately not a free-text title match, since a
    # false "already declared" here would silently hide a genuinely missing approval (see
    # sectors.py assumption 4). A recorded approval whose number format isn't recognised, or whose
    # id was never tagged, still reads as missing — under-crediting is the safe direction to err in.
    declared = SEC.declared_approval_ids(iss)
    missing = [(sec, ap) for sec, ap in required
               if ap.mandatory and ap.id.lower() not in declared]
    names = ", ".join(x.label for x in detected)

    if not missing:
        return make(meta, "GREEN",
                    f"Every approval the {names} regime requires has been recorded.")

    shown = "; ".join(f"{ap.title} ({ap.authority})" for _, ap in missing[:6])
    more = f", and {len(missing) - 6} more" if len(missing) > 6 else ""
    return make(meta, "NEEDS_INPUT",
                f"Read as {names}. {len(missing)} approval(s) a filing in this sector is "
                f"expected to list have not been recorded: {shown}{more}. Each needs its "
                f"number, issuing authority, date of issue and validity.",
                ["legal.governmentApprovals"])


@rule("SEC-02", "ADVISORY",
      "Risk factor adequacy (Schedule VI), read against the sector",
      "Sector risk themes addressed in the risk factors")
def sec_risks(iss):
    meta = sec_risks._meta
    from .. import sectors as SEC

    detected = SEC.detect(iss)
    if not detected:
        return make(meta, "INFO",
                    "Sector not identified, so sector-specific risk themes could not be "
                    "checked.")

    themes = {t for x in detected for t in x.risk_themes}
    if not themes:
        return None

    def _texts(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("title", "text", "body", "category") and isinstance(v, str):
                    yield v
                else:
                    yield from _texts(v)
        elif isinstance(node, list):
            for v in node:
                yield from _texts(v)

    hay = " ".join(_texts(iss.d.get("riskFactors"))).lower()
    hay += " " + " ".join(_texts((iss.d.get("business") or {}).get("riskFactors"))).lower()

    def covered(theme):
        words = [w for w in theme.lower().split() if len(w) > 4]
        return bool(words) and any(w in hay for w in words)

    absent = sorted(t for t in themes if not covered(t))
    if not absent:
        return make(meta, "GREEN",
                    f"All {len(themes)} risk themes typical of this sector are touched by "
                    f"the risk factors.")
    return make(meta, "AMBER",
                f"{len(absent)} risk theme(s) that filings in this sector normally address "
                f"are not visible in your risk factors: {', '.join(absent[:8])}"
                f"{'...' if len(absent) > 8 else ''}. These are prompts, not defects — omit "
                f"any that genuinely does not apply to you.",
                ["riskFactors"])
