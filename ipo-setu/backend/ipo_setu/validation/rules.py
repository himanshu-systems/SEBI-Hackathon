"""Exchange criteria, consistency, completeness, evidence and exchange-review rules.

The rules that turn on a number in the SEBI regulations are in ``offer_rules``. Exchange criteria
here take their numbers from ``policy`` too. Fiscal-only checks use periods with kind == 'fiscal'.
"""
from __future__ import annotations

import datetime as dt
import re

from .. import blanks, clock, entries, policy, risks
from ..entries import listed, named, says
from ..languages import cin_codes
from ..model import fmt_date_long, fmt_shares, is_independent_director, money
from ..policy import replaced
from ..prose.check import boast
from ..prose.facts import sheet
from ..prose.section import SECTIONS, stored
from .engine import make, rule, some

TOL = 0.011                            # ₹ mn tolerance for arithmetic ties (rounding)

# What nobody has filled in yet is never a pass and never a fault: it is a question. A total from which a part is still
# missing can only be too small, so it may show that a limit is broken, or that a minimum is reached, and nothing else.


# ============================================================== ELIGIBILITY

@rule("EL-03", "ELIGIBILITY", "Reg 229(3) ICDR, with the exchange's own listing criteria",
      "Track record of at least 3 years",
      ref="icdr-2018#Reg 229(3)", main=False)
def el_track_record(iss):
    meta = el_track_record._meta
    inc = iss.identity.get("incorporationDate")
    draft = (iss.offer.get("documentDates") or {}).get("draftDate")
    if not inc:
        return make(meta, "NEEDS_INPUT", "The date of incorporation is needed to measure the 3-year track record. It is on the "
                    "Certificate of Incorporation.", ["identity.incorporationDate"])
    years = ((dt.date.fromisoformat(draft) if draft else clock.today())
             - dt.date.fromisoformat(inc)).days / 365.25
    if years < 0:
        return make(meta, "NEEDS_INPUT", f"The date of incorporation, {fmt_date_long(inc)}, lies after the date of the draft. One of the two must be wrong.",
                    ["identity.incorporationDate", "offer.documentDates.draftDate"])
    if years >= policy.value("track_record_years"):
        return make(meta, "GREEN", f"Track record of {years:.1f} years since incorporation on {inc}.")
    return make(meta, "RED", f"Only {years:.1f} years since incorporation — 3 years required (predecessor-entity "
                             f"track record may count subject to conditions; provide details if applicable).",
                ["identity.incorporationDate"])


@rule("EL-05", "ELIGIBILITY", "Reg 228(a) to (d) ICDR",
      "No debarment / wilful defaulter / fugitive economic offender",
      ref="icdr-2018#Reg 228", main=("Reg 5(1) ICDR", "icdr-2018#Reg 5(1)"))
def el_declarations(iss):
    meta = el_declarations._meta
    decl = (iss.legal.get("regulatoryDeclarations") or {})
    out = []
    # Regulation 228 reaches the promoter group as well, so its members are declared for separately. One finding
    # for all open questions about the same people keeps the report readable.
    for whom, one, declared in (
        ("the company, its promoters and its directors", "the company, a promoter or a director", {
            "debarredBySebi": "barred from the capital market by SEBI",
            "promoterDirectorOfDebarredCompany": "a promoter or director of another company that SEBI has barred",
            "wilfulDefaulter": "a wilful defaulter or fraudulent borrower",
            "fugitiveEconomicOffender": "a fugitive economic offender",
            "insolvencyProceedings": "in insolvency proceedings",
            "bifrReferred": "referred to the BIFR or the body that took its place"}),
        ("the members of the promoter group", "a member of the promoter group", {
            "promoterGroupWilfulDefaulter": "a wilful defaulter or fraudulent borrower",
            "promoterGroupFugitiveEO": "a fugitive economic offender",
            "promoterGroupDebarredBySebi": "barred from the capital market by SEBI"})):
        if missing := [k for k in declared if decl.get(k) is None]:
            out.append(make(meta, "NEEDS_INPUT", f"Answer yes or no for {whom}: is any of them {'; '.join(declared[k] for k in missing)}?",
                            [f"legal.regulatoryDeclarations.{k}" for k in missing]))
        if bad := [k for k in declared if decl.get(k)]:
            out.append(make(meta, "RED", f"It is recorded that {one} is {listed([declared[k] for k in bad])}. The company cannot file while "
                                         "that is so.", [f"legal.regulatoryDeclarations.{k}" for k in bad]))
    return out or make(meta, "GREEN", "It is on record for the company, its promoters, its promoter group and its directors that nobody is "
                                      "barred by SEBI, a wilful defaulter, a fugitive economic offender or in insolvency proceedings.")


@rule("EL-08", "ELIGIBILITY",
      citation="BSE SME / NSE Emerge issue-size norm (exchange criterion — confirm with the designated exchange)",
      title="Minimum issue size of ₹10 crore", ref="icdr-2018#Reg 229(3)", main=False)
def el_min_issue_size(iss):
    meta = el_min_issue_size._meta
    total, missing = iss.issue_size()
    norm = policy.mn("min_issue_size")
    if total < norm and (missing or not total):
        return make(meta, "NEEDS_INPUT", f"The size of the issue is not complete, so it cannot be compared with the usual minimum of {money(norm)}. "
                    f"Enter {listed(missing.values()) if missing else 'what the issue is to raise'}.", list(missing) or ["offer.components.freshIssue.amountMn"])
    if total >= norm:
        return make(meta, "GREEN", f"Issue size {money(total)} meets the {money(norm)} "
                                   f"indicative exchange minimum.")
    # Exchange practice rather than a codified ICDR threshold — flag, do not hard-block.
    return make(meta, "AMBER", f"Issue size {money(total)} is below the {money(norm)} "
                               f"size at or above which SME issues are ordinarily accepted. This is an "
                               f"exchange expectation rather than a codified ICDR threshold — confirm the current "
                               f"minimum with the designated stock exchange before filing.", ["offer.components"])


@rule("BSE-01", "ELIGIBILITY", "BSE SME listing criteria, which Reg 229(3) ICDR applies",
      "BSE SME: net worth and NTA thresholds",
      ref="icdr-2018#Reg 229(3)")
def bse_criteria(iss):
    if iss.offer.get("platform") not in ("BSE_SME", "BOTH_SME"):
        return None
    meta = bse_criteria._meta
    out = []
    fiscals = iss.fiscals()
    least, tangible = policy.mn("bse_net_worth"), policy.mn("bse_net_tangible_assets")
    if not fiscals:
        return make(meta, "NEEDS_INPUT", "No financial years are on record, so BSE's tests on net worth and net tangible assets could "
                    "not be run. They need the net worth of the last two years and the net tangible assets of the last one.",
                    ["financials.periods[*].netWorthMn", "financials.periods[0].netTangibleAssetsMn"])
    nws = [(p["periodId"], p.get("netWorthMn")) for p in fiscals[:2]]
    nw_gaps = [pid for pid, v in nws if v is None]
    if len(nws) < 2 or nw_gaps:
        why = []
        if nw_gaps:
            why.append(f"not provided for {', '.join(nw_gaps)}")
        if len(nws) < 2:
            why.append(f"only {len(nws)} of the preceding 2 FYs are on record")
        out.append(make(meta, "NEEDS_INPUT", f"Net worth is not on record for both of the preceding two financial years "
                        f"({'; '.join(why)}), so it could not be tested whether it was at least {money(least)} in each.",
                        ["financials.periods[*].netWorthMn"]))
    else:
        passed = all(v >= least for _, v in nws)
        out.append(make(meta, "GREEN" if passed else "RED", f"Net worth was {'at least' if passed else 'below'} {money(least)} in "
                        f"{'each' if passed else 'one or both'} of the preceding two financial years ("
                        + ", ".join(f"{pid}: {money(v)}" for pid, v in nws) + ").", ["financials.periods[*].netWorthMn"]))
    nta, year = fiscals[0].get("netTangibleAssetsMn"), fiscals[0]["periodId"]
    if nta is None:
        out.append(make(meta, "NEEDS_INPUT", f"The net tangible assets of {year} are not on record. BSE asks for at least {money(tangible)}.",
                        [f"financials.periods[{year}].netTangibleAssetsMn"]))
    else:
        out.append(make(meta, "GREEN" if nta >= tangible else "RED", f"Net tangible assets of {year} are {money(nta)} (at least {money(tangible)} needed).",
                        [f"financials.periods[{year}].netTangibleAssetsMn"]))
    return out


@rule("NSE-01", "ELIGIBILITY", "NSE Emerge eligibility criteria, which Reg 229(3) ICDR applies",
      "NSE Emerge: positive net worth",
      ref="icdr-2018#Reg 229(3)")
def nse_networth(iss):
    if iss.offer.get("platform") not in ("NSE_EMERGE", "BOTH_SME"):
        return None
    meta = nse_networth._meta
    nw = iss.latest_period().get("netWorthMn")
    if nw is None:
        return make(meta, "NEEDS_INPUT", "NSE Emerge asks for a positive net worth. The net worth of the latest period is not on record.",
                    ["financials.periods[0].netWorthMn"])
    sev = "GREEN" if nw > 0 else "RED"
    return make(meta, sev, f"Net worth as at the latest period: {money(nw)}.", ["financials.periods[0].netWorthMn"])


@rule("NSE-02", "ELIGIBILITY", "NSE Emerge criteria (FCFE, eff. Sep 1, 2024; computation revised Apr 2026)",
      "NSE Emerge: positive Free Cash Flow to Equity in 2 of 3 FYs",
      ref="icdr-2018#Reg 229(3)")
def nse_fcfe(iss):
    if iss.offer.get("platform") not in ("NSE_EMERGE", "BOTH_SME"):
        return None
    meta = nse_fcfe._meta
    fiscals = iss.fiscals()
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
                    f"Ask the statutory auditor to compute it for each year.",
                    ["financials.periods[*].fcfeMn"])
    passing = [pid for pid, v in vals if v > 0]
    detail = ", ".join(f"{pid}: {money(v)}" for pid, v in vals)
    sev = "GREEN" if len(passing) >= 2 else "RED"
    return make(meta, sev, f"Positive FCFE in {len(passing)} of 3 FYs ({detail}).", ["financials.periods[*].fcfeMn"])


# ============================================================== OFFER STRUCTURE

@rule("OS-09", "OFFER_STRUCTURE", "Standard Pre-IPO placement conditions (Rule 19(2)(b) SCRR interplay)",
      "Pre-IPO placement ≤ 20% of fresh issue")
def os_pre_ipo(iss):
    meta = os_pre_ipo._meta
    pp = iss.offer.get("preIpoPlacement") or {}
    if not pp.get("intended"):
        return None
    fi_amt = iss.amount_of(iss.fresh)
    cap = pp.get("capMn")
    if cap is None or fi_amt is None:
        missing = {"offer.preIpoPlacement.capMn": "the most it may raise"} if cap is None else {}
        missing |= {"offer.components.freshIssue.amountMn": "the amount of the fresh issue"} if fi_amt is None else {}
        return make(meta, "NEEDS_INPUT", f"A placement before the issue is planned. Enter {listed(missing.values())}, so that it can be compared "
                    f"with the limit of {policy.share('pre_ipo_share'):.0%} of the fresh issue.", list(missing))
    limit = policy.share("pre_ipo_share") * fi_amt
    sev = "GREEN" if cap <= limit else "RED"
    return make(meta, sev, f"The placement before the issue may raise {money(cap)}; the limit is {policy.share('pre_ipo_share'):.0%} of the fresh "
                           f"issue, {money(limit)}.", ["offer.preIpoPlacement.capMn"])


@rule("OS-13", "OFFER_STRUCTURE", "ICDR Schedule VI, Part A, item 9(B) and item 9(C) (requirement of funds and means of finance)",
      "The uses of the money add up to the fresh issue",
      ref=["icdr-2018#Schedule VI, Part A, item 9(B)", "icdr-2018#Schedule VI, Part A, item 9(C)"])
def os_objects_fit(iss):
    meta, at = os_objects_fit._meta, ["objects.items[*].amountMn"]
    fresh, uses = iss.amount_of(iss.fresh), [o for o in iss.uses_of_proceeds() if says(o)]
    if not fresh or not uses:
        return None                         # CP-01 asks for the uses, the rules on the size of the issue for its amount
    known, cost = sum(o.get("amountMn") or 0 for o in uses), iss.issue_expenses()[1]["amountMn"] or 0
    left, slack = fresh - known - cost, TOL * len(uses)
    if known > fresh + slack:
        return make(meta, "RED", f"The uses of the money add up to {money(known)}, more than the fresh issue of {money(fresh)}.", [*at, "offer.components.freshIssue.amountMn"])
    blank = [o for o in uses if o.get("amountMn") is None]
    if names := [str(o.get("particulars") or "an unnamed use") for o in blank if o.get("kind") != "general_corporate"]:
        return make(meta, "NEEDS_INPUT", f"Enter an amount for {listed(names[:6] + ([f'{len(names) - 6} more'] if len(names) > 6 else []))}. So far the uses add up to "
                                         f"{money(known)} of the {money(fresh)} the company raises.", at)
    said = f"The uses of the money add up to {money(known)}" + (f", and the issue itself costs {money(cost)}" if cost else "")
    if left < -slack:
        return make(meta, "AMBER", f"{said}. Together that is more than the fresh issue of {money(fresh)}. Lower an amount, or have "
                                   f"{'the sellers and the company' if iss.has_ofs else 'the company'} pay the cost from {'their' if iss.has_ofs else 'its'} own funds.",
                    [*at, "objects.issueExpenses"])
    if blank:
        return make(meta, "INFO", f"{said}. That leaves {money(left)} of the fresh issue of {money(fresh)} for general corporate purposes. The amount is fixed with the price.")
    if left > slack:
        return make(meta, "AMBER", f"{said}. That leaves {money(left)} of the fresh issue of {money(fresh)} without a use. Name what it is for"
                                   f"{'' if cost else ', or enter what the issue costs, if that is what it pays'}.", [*at, "objects.issueExpenses"])
    return make(meta, "GREEN", f"{said}. That is the whole fresh issue of {money(fresh)}.")


@rule("CS-01", "CONSISTENCY", "Internal arithmetic tie", "Shareholder register sums to shares outstanding")
def cs_captable(iss):
    meta = cs_captable._meta
    holders = iss.capital.get("holders") or []
    total = sum(h.get("shares") or 0 for h in holders)
    declared = iss.capital.get("sharesOutstanding")
    if declared is None or not holders:
        need = []
        if declared is None:
            need.append("the total number of shares outstanding")
        if not holders:
            need.append("the register of shareholders (name, category and shares of each)")
        return make(meta, "NEEDS_INPUT",
                    "The register cannot be reconciled against shares outstanding until you provide "
                    + " and ".join(need) + ".",
                    ["capitalStructure.holders", "capitalStructure.sharesOutstanding"])
    if (unknown := [h.get("name") or f"shareholder {i + 1}" for i, h in enumerate(holders) if h.get("shares") is None]) and total <= declared:
        return make(meta, "NEEDS_INPUT", f"The number of shares is missing for {listed(unknown[:6])}{' and others' if len(unknown) > 6 else ''}, so the "
                    f"register could not be compared with the {fmt_shares(declared)} shares outstanding.", ["capitalStructure.holders[*].shares"])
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
    lines, known = iss.business.get("verticals") or [], [p for p in iss.periods() if p.get("revenueFromOperationsMn") is not None]
    if not known:
        return None
    if not lines:
        return make(meta, "NEEDS_INPUT", "Enter your lines of business with the revenue of each, so that they can be compared with the total "
                    "revenue. One line is enough if there is only one.", ["business.verticals"])
    out, missing = [], {}
    for p in known:
        pid, rev = p["periodId"], p["revenueFromOperationsMn"]
        vals = [(v.get("revenueByPeriod") or {}).get(pid) for v in lines]
        s = sum(v or 0 for v in vals)
        if None in vals and s <= rev + TOL:
            missing[pid] = [v.get("name") or f"line {i + 1}" for i, (v, amount) in enumerate(zip(lines, vals)) if amount is None]
        elif abs(s - rev) <= TOL:
            out.append(make(meta, "GREEN", f"{pid}: verticals sum to {money(s)} = revenue."))
        else:
            out.append(make(meta, "RED", f"{pid}: verticals sum to {money(s)} but revenue from "
                                         f"operations is {money(rev)}.", ["business.verticals", f"financials.periods[{pid}].revenueFromOperationsMn"]))
    if missing:
        out.append(make(meta, "NEEDS_INPUT", "Revenue is missing for " + "; ".join(f"{listed(names)} in {pid}" for pid, names in missing.items())
                        + ". Enter 0 where there was none.", ["business.verticals"]))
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
        if not fv:
            return make(meta, "NEEDS_INPUT", "The face value of a share is not given, so the share capital cannot be checked.", ["offer.faceValue"])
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
        stated = p.get("ebitdaMn") if p.get("operatingProfitMn") is None else p["operatingProfitMn"]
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
        fn = mapping.get(k.get("name"))
        if not fn:
            continue
        for p in iss.periods():
            kv = (k.get("byPeriod") or {}).get(p["periodId"])
            dv = fn(p, iss.derived(p))
            if kv is None or dv is None or isinstance(kv, str) or isinstance(dv, str):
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
        h = s.get("sellerName") and holders.get(s["sellerName"])
        if not h:
            continue  # EL-04 already asks for the seller's register entry
        checked += 1
        if not h.get("isSellingShareholder"):
            out.append(make(meta, "AMBER", f"{s['sellerName']} is in the OFS but not flagged as a selling "
                                           f"shareholder in the register."))
        if s.get("shares") and h.get("shares") is not None and s["shares"] > h["shares"]:
            out.append(make(meta, "RED", f"{s['sellerName']} offers {fmt_shares(s['shares'])} shares but holds "
                                         f"only {fmt_shares(h['shares'])}."))
        sw, hw = s.get("wacaPerShare"), h.get("waca")
        if isinstance(sw, (int, float)) and isinstance(hw, (int, float)) and abs(sw - hw) > 0.011:
            out.append(make(meta, "RED", f"{s['sellerName']}: WACA in offer table ({sw}) ≠ register ({hw})."))
    if out:
        return out
    if not checked:
        return None  # no seller could be matched to the register — EL-04 carries the ask
    sellers = (iss.offer.get("components") or {}).get("offerForSale") or []
    return make(meta, "GREEN", f"The selling shareholders agree with the shareholder register ({checked} of "
                               f"{len(sellers)} matched).")


@rule("CS-08", "CONSISTENCY", "Internal tie", "Exports split sums to revenue")
def cs_exports(iss):
    meta = cs_exports._meta
    out = []
    for p in iss.periods():
        d = ((iss.business.get("exports") or {}).get("byPeriod") or {}).get(p["periodId"])
        rev = p.get("revenueFromOperationsMn")
        if not d or rev is None:
            continue
        home, abroad = d.get("domesticMn"), d.get("exportMn")
        if home is None and abroad is None:
            continue
        s, at = (home or 0) + (abroad or 0), [f"business.exports.byPeriod.{p['periodId']}"]
        if abs(s - rev) <= TOL:
            out.append(make(meta, "GREEN", f"{p['periodId']}: domestic + export = {money(s)} = revenue."))
        elif None in (home, abroad) and s < rev:
            out.append(make(meta, "NEEDS_INPUT", f"{p['periodId']}: sales {'in India' if home is None else 'abroad'} are missing. The rest of the revenue "
                                                 f"would be {money(rev - s)}.", at))
        else:
            out.append(make(meta, "RED", f"{p['periodId']}: domestic + export = {money(s)} ≠ revenue "
                                         f"{money(rev)}.", at))
    return out


@rule("CS-09", "CONSISTENCY", "Registrar of Companies conventions", "CIN consistent with state and year")
def cs_cin(iss):
    meta = cs_cin._meta
    cin = iss.identity.get("cin")
    if not cin or len(cin) < 12:
        return make(meta, "NEEDS_INPUT",
                    "The Corporate Identity Number is needed before it can be cross-checked against the "
                    "registered-office state and the year of incorporation. Enter it exactly as printed on the "
                    "Certificate of Incorporation (21 characters).", ["identity.cin"])
    st = (iss.identity.get("registeredOffice") or {}).get("state")
    code, year = cin[6:8], cin[8:12]
    inc = iss.identity.get("incorporationDate", "")
    out, checked = [], []
    if codes := cin_codes(st):
        checked.append("registered-office state")
        if code not in codes:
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
                    f"registered-office state nor an incorporation date is on record to compare it against.",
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

@rule("CP-01", "COMPLETENESS", "ICDR Reg 246(3) and Schedule VI, Part E (draft abridged prospectus)",
      "All mandatory DAP content blocks present",
      ref=["icdr-2018#Reg 246(3)", "icdr-2018#Schedule VI, Part E"],
      main=("ICDR Reg 25(2) and Schedule VI, Part E (draft abridged prospectus)", ["icdr-2018#Reg 25(2)", "icdr-2018#Schedule VI, Part E"]))
def cp_dap_slots(iss):
    meta = cp_dap_slots._meta
    out = []

    def have(path):
        return len(named(iss.d, path))
    checks = [
        (says(iss.business.get("overview")), "Business overview (§1)", "business.overview"),
        (have("business.strengths") >= 3, "At least 3 business strengths (§1g)", "business.strengths"),
        (have("business.strategies") >= 3, "At least 3 strategies (§1g)", "business.strategies"),
        (have("business.facilities") >= 1, "Plants, offices and other premises", "business.facilities"),
        (says(iss.industry.get("summaryParagraphs")), "Industry summary (§2)", "industry.summaryParagraphs"),
        (says(iss.industry.get("reportSource")), "Named industry report source (§2)", "industry.reportSource"),
        (have("people.promoters") >= 1, "Promoter profiles (§3)", "people.promoters"),
        (have("objects.items") >= 1, "Objects of the offer (§4)", "objects.items"),
        (len(iss.fiscals()) >= 3, "Three fiscal years of restated financials (§6)", "financials.periods"),
        (have("financials.kpis") >= 1, "KPI disclosures (§7)", "financials.kpis"),
        (have("riskFactors.top10") == 10, "Exactly 10 top risk factors (§8)", "riskFactors.top10"),
        (have("capitalStructure.shareCapitalHistory") >= 1, "Every allotment of shares since the company was formed", "capitalStructure.shareCapitalHistory"),
        (says(iss.capital.get("periodWaca")), "Prices paid for shares in the last three years (§9)", "capitalStructure.periodWaca"),
        (have("people.directors") >= 3, "Board of directors (§10)", "people.directors"),
        (says(iss.offer.get("qrCodeUrl")), "QR code target URL (preamble)", "offer.qrCodeUrl"),
        (says((iss.offer.get("documentDates") or {}).get("draftDate")), "Draft document date", "offer.documentDates.draftDate"),
    ]
    # This rule is pure presence-detection: an absent block is an unanswered question, not a defect.
    missing = [(label, path) for ok, label, path in checks if not ok]
    for label, path in missing:
        out.append(make(meta, "NEEDS_INPUT", f"Not yet provided: {label}.", [path]))
    if not missing:
        out.append(make(meta, "GREEN", f"All {len(checks)} mandatory DAP content blocks present."))
    return out


@rule("CP-09", "COMPLETENESS", "ICDR Schedule VI, Part A, instruction (b) (all blank spaces of the draft are filled up before it is filed)",
      "Every entry that was begun is finished", ref="icdr-2018#Schedule VI, Part A, items (a) to (c)")
def cp_unfinished(iss):
    meta, lists = cp_unfinished._meta, {}
    for u in entries.unfinished(iss.d):
        lists.setdefault(re.sub(r"\[\d+\]$", "", u.path), []).append(u)
    out = []
    for begun in lists.values():
        said = [f"{u.called} needs {listed(u.lacks.values())}" if u.lacks else f"{u.called} is empty: fill it in or remove it" for u in begun[:8]]
        out.append(make(meta, "NEEDS_INPUT", "; ".join(said) + (f"; and {len(begun) - 8} more" if len(begun) > 8 else "") + ".",
                        [f"{u.path}.{k}".rstrip(".") for u in begun for k in u.lacks or [""]]))
    ids = [p["periodId"] for p in iss.periods()]
    if twice := sorted({i for i in ids if ids.count(i) > 1}):
        out.append(make(meta, "NEEDS_INPUT", f"{listed(twice)} stands in the accounts more than once. Keep one of each.", ["financials.periods"]))
    if out:
        return out
    return make(meta, "GREEN", "Every entry in your lists has what it needs.") if any(entries.at(iss.d, path) for path in entries.KEYS) else None


@rule("CP-10", "COMPLETENESS", "ICDR Schedule VI, Part A, instruction (b) (all blank spaces of the draft are filled up before it is filed)",
      "Every blank of the documents is filled in", ref="icdr-2018#Schedule VI, Part A, items (a) to (c)")
def cp_blanks(iss):
    meta = cp_blanks._meta
    return [make(meta, "NEEDS_INPUT", said, fields) for said, fields in blanks.questions(iss)] or make(
        meta, "GREEN", "Every blank that can be filled in today is filled. What is still open in the documents depends on the price and the dates of the issue.")


@rule("CP-11", "COMPLETENESS", "ICDR Schedule VI, Part E, Annexure I, items 1 to 4 (longest summaries in the abridged prospectus)",
      "The summaries in the abridged prospectus keep to their length",
      ref=["icdr-2018#Schedule VI, Part E, Annexure I, item 1", "icdr-2018#Schedule VI, Part E, Annexure I, items 2 to 5"])
def cp_summary_lengths(iss):
    from ..docgen.dap import summaries          # it prints them, so it knows what counts
    meta, out = cp_summary_lengths._meta, []
    if not any(says(iss.business.get(k)) for k in ("overview", "strengths", "strategies")):
        return None                             # nothing to measure yet
    for what, words, limit, fields in summaries(iss):
        if words > (most := policy.value(limit)):
            tail = "" if len(fields) == 1 else f" (tables not counted). Its longest parts are {listed(fields.values())}"
            out.append(make(meta, "AMBER", f"{what} in the abridged prospectus has {words} words where the law allows {most:g}{tail}. Shorten {'them' if tail else 'it'}.", list(fields)))
    return out or make(meta, "GREEN", "The summaries of the business, the industry, the promoters and the objects keep to the length the law allows.")


@rule("CP-02", "COMPLETENESS", "ICDR Schedule VI, Part A, item 9(K)(3) (KPIs approved by the audit committee and certified)",
      "KPI certification and audit-committee approval",
      ref="icdr-2018#Schedule VI, Part A, item 9(K)(3)")
def cp_kpi_cert(iss):
    meta = cp_kpi_cert._meta
    if not named(iss.d, "financials.kpis"):
        return None                         # CP-01 asks for them
    kc = iss.financials.get("kpiCertification") or {}
    ca = iss.intermediaries.get("certifyingCA") or {}
    has_cert = any(c.get("purpose") == "KPI" for c in ca.get("certificates") or [])
    out = []
    if not has_cert:
        out.append(make(meta, "NEEDS_INPUT", "KPIs are disclosed but no certificate for them is on record. Enter the chartered accountant or "
                        "auditor who certified them, and the certificate.", ["intermediaries.certifyingCA.certificates"]))
    if not kc.get("auditCommitteeResolutionDate"):
        out.append(make(meta, "NEEDS_INPUT", "The date on which the Audit Committee approved the KPIs is not on record. It is required, along "
                                             "with confirmation that no other KPIs were shared with investors in the "
                                             "preceding three years.", ["financials.kpiCertification.auditCommitteeResolutionDate"]))
    # Both sub-checks emit a finding when their input is absent, so an empty `out` means both were verified.
    return out or make(meta, "GREEN", "KPI certificate and Audit Committee approval recorded.")


@rule("CP-03", "COMPLETENESS", "ICDR Reg 244 (lead manager, registrar and other intermediaries)",
      "Mandatory intermediaries appointed",
      ref=["icdr-2018#Reg 244(1)", "icdr-2018#Reg 244(4)", "icdr-2018#Reg 244(7)"],
      main=("ICDR Reg 23 (lead manager, registrar and other intermediaries)", ["icdr-2018#Reg 23(1)", "icdr-2018#Reg 23(4)", "icdr-2018#Reg 23(7)"]))
def cp_intermediaries(iss):
    meta = cp_intermediaries._meta
    out = []
    if not named(iss.d, "intermediaries.leadManagers"):
        out.append(make(meta, "NEEDS_INPUT", "Lead Manager not yet on record — enter the name and SEBI registration "
                        "number once appointed.", ["intermediaries.leadManagers"]))
    if not says((iss.intermediaries.get("registrar") or {}).get("name")):
        out.append(make(meta, "NEEDS_INPUT", "Registrar to the Offer not yet on record — enter the name and SEBI "
                        "registration number once appointed.", ["intermediaries.registrar"]))
    aud = iss.intermediaries.get("statutoryAuditor") or {}
    if not says(aud.get("peerReviewCertNo")):
        out.append(make(meta, "NEEDS_INPUT", "The number of the statutory auditor's peer-review certificate is not on record. Restated "
                                             "financials must be certified by a peer-reviewed auditor.",
                        ["intermediaries.statutoryAuditor.peerReviewCertNo"]))
    # Each sub-check emits a finding when its input is absent, so an empty `out` means all three were verified.
    return out or make(meta, "GREEN", "Lead manager, registrar and peer-reviewed auditor recorded.")


# ============================================================== ADVISORY

@rule("CS-14", "CONSISTENCY", "ICDR Schedule VI, Part A, item 12(A)(1) (pending litigations; only tax claims may be given in numbers)",
      "Every court case that is counted is described too", ref="icdr-2018#Schedule VI, Part A, item 12(A)")
def cs_cases_described(iss):
    meta, table = cs_cases_described._meta, iss.legal.get("litigation")
    if table is None:
        return None                                     # XD-01 asks for the cases
    def by_kind(rows):
        out: dict[tuple, list[dict]] = {}
        for r in rows:
            if all(kind := (r.get("category"), r.get("direction"), r.get("entityClass"))):
                out.setdefault(kind, []).append(r)
        return out
    lines, told = by_kind(table), by_kind(iss.legal.get("litigationDetails") or [])
    todo, wrong, unknown = [], [], False
    for kind in dict.fromkeys([*lines, *told]):
        counts, name, described = [r.get("count") for r in lines.get(kind, [])], blanks.kind_of_case(*kind), told.get(kind, [])
        if None in counts:
            unknown = True                              # CP-09 asks how many there are
            continue
        n = sum(c for c in counts if isinstance(c, int))
        if len(described) > n:
            wrong.append(f"{name}: you describe {len(described)}, the table counts {n or 'none'}")
        elif len(described) < n and kind[0] != "tax":
            todo.append(f"{name} ({n - len(described)} of {n})")
        elif described:
            table_mn, sums = [r.get("amountMn") for r in lines[kind]], [c.get("amountMn") for c in described]
            if len(described) == n and all(isinstance(a, (int, float)) for a in table_mn + sums) and abs(sum(table_mn) - sum(sums)) > TOL * n:
                wrong.append(f"{name}: the amounts you describe add up to {money(sum(sums))}, the table says {money(sum(table_mn))}")
    out, at = [], ["legal.litigationDetails", "legal.litigation"]
    if todo:
        out.append(make(meta, "NEEDS_INPUT", f"Some cases are counted but not described: {'; '.join(todo)}. Enter for each the court, the parties, what it is about and where it stands. "
                                             "Only tax claims may be given in numbers alone.", at))
    if wrong:
        out.append(make(meta, "AMBER", f"The table of court cases and their descriptions do not agree. {'; '.join(w[0].upper() + w[1:] for w in wrong)}.", at))
    return out or (make(meta, "GREEN", "The cases you describe are the cases the table counts.") if lines and not unknown else None)


@rule("AD-01", "ADVISORY", "ICDR Schedule VI, Part A, item 5(G) (subjects the risk factors shall cover wherever applicable)",
      "Risks shown by the company's own data are disclosed",
      ref="icdr-2018#Schedule VI, Part A, item 5(G)")
def ad_risk_coverage(iss):
    meta = ad_risk_coverage._meta
    due, said = [r for r in risks.applicable(iss) if r.ref], risks.recorded(iss)
    if not said:
        return make(meta, "NEEDS_INPUT", "No risk factors are on record. " + (
            f"Your own data shows {len(due)} that have to be disclosed: {'; '.join(r.title.lower() for r in due)}." if due
            else "Add them, the most material first."), ["riskFactors.top10", "business.riskFactors"])
    if not due:
        return make(meta, "NEEDS_INPUT", "The risk factors could not be compared with your data, because the data behind them is missing: "
                    "the share of the largest customers, the operating cash flow of each period, outstanding litigation and the approvals still awaited.",
                    ["business.customerConcentration", "financials.periods[*].cashFlowOperatingMn", "legal.litigation", "legal.governmentApprovals"])
    absent = [r for r in due if not re.search(r.covered, said, re.I)]
    return [make(meta, "AMBER", f"{r.title}: your data shows this risk, and none of your risk factors mentions it. {r.ref} requires it wherever it applies.",
                 ["riskFactors.top10", "business.riskFactors"]) for r in absent] or make(
        meta, "GREEN", f"All {len(due)} subjects that your own data calls for are among the risk factors: {'; '.join(r.title.lower() for r in due)}.")


@rule("AD-04", "ADVISORY", "ICDR Schedule VI, Part A, item 10(C) (key industry regulations)", "The laws you name are still in force",
      ref="icdr-2018#Schedule VI, Part A, item 10(C)")
def ad_laws_in_force(iss):
    meta, laws = ad_laws_in_force._meta, named(iss.d, "legal.keyRegulations")
    if not laws:
        return None
    old = list(dict.fromkeys(r for law in laws for r in replaced.replaced(str(law["name"]), iss.drafted_on())))
    if not old:
        return make(meta, "GREEN", f"None of the {len(laws)} laws you name is among the {replaced.count()} that we know another law has replaced.")
    new: dict[tuple, list[str]] = {}
    for r in old:
        new.setdefault((r.by, r.since), []).append(f"the {r.old}")
    said = [f"the {by}, in force since {fmt_date_long(since.isoformat())}, has replaced {listed(names)}" for (by, since), names in new.items()]
    return make(meta, "AMBER", f"The laws you name have changed: {'; '.join(said)}. Name the new law. Rules and schemes made under the old one may go on applying until new "
                               "ones are made, so let your legal counsel confirm the wording.", ["legal.keyRegulations"])


@rule("CS-13", "CONSISTENCY", "ICDR Schedule VI, Part A, instruction (a) (information shall be updated, and the basis of every statement disclosed)",
      "Accepted text still agrees with the data",
      ref="icdr-2018#Schedule VI, Part A, items (a) to (c)")
def cs_accepted_text(iss):
    meta = cs_accepted_text._meta
    if not iss.d.get("narrative"):
        return None
    facts, out, n = sheet(iss), [], 0
    for key, (name, title) in SECTIONS.items():
        text = stored(iss, key, facts)
        if not text:
            continue
        n += 1
        at = [f"narrative.{name}"]
        if gone := list(dict.fromkeys(text["audit"]["provenanceGaps"])):
            out.append(make(meta, "NEEDS_INPUT", f"{title}: the text uses {some(len(gone), 'figure')} that your data no longer has ({', '.join(gone[:5])}). They are printed as [●].", at))
        out += [make(meta, "AMBER", f"{title}: “{f['context']}” gives a figure that is not in your data.", at) for f in text["audit"]["findings"][:10]]
        out += [make(meta, "AMBER", f"{title}: “{x['text'][:200]}”: {x['why']}.", at) for x in text["toConfirm"][:10]]
    return out or (make(meta, "GREEN", f"Every figure in the {'text' if n == 1 else f'{n} texts'} you accepted comes from your data, and nothing in {'it' if n == 1 else 'them'} contradicts it.") if n else None)


@rule("AD-03", "ADVISORY", "ICDR Schedule VI, Part A, instruction (a) (terms such as “market leader” only with a source)",
      "Claims of rank or quality name their source",
      ref="icdr-2018#Schedule VI, Part A, items (a) to (c)")
def ad_claims(iss):
    meta, b = ad_claims._meta, iss.business
    texts = [("business.overview", b.get("overview"), False), ("business.industriesServed", b.get("industriesServed"), False)]
    texts += [(f"business.strengths[{i}]", s.get("text") if isinstance(s, dict) else s, isinstance(s, dict) and bool(s.get("sourcedClaim"))) for i, s in enumerate(b.get("strengths") or [])]
    texts += [(f"business.strategies[{i}]", s.get("text") if isinstance(s, dict) else s, False) for i, s in enumerate(b.get("strategies") or [])]
    texts = [(at, t, sourced) for at, t, sourced in texts if t]
    if not texts:
        return None
    claims = [(at, said) for at, t, sourced in texts if not sourced and (said := boast(t))]
    if not claims:
        return make(meta, "GREEN", "No claim of rank or quality stands without a source in the overview, the strengths and the strategies.")
    return make(meta, "AMBER", f"{some(len(claims), 'claim needs', 'claims need')} a source or should be left out: {'; '.join(f'“{said}”' for _, said in claims[:8])}. "
                "The regulations allow such terms only if a proper source that supports them is cited.", [at for at, _ in claims])


@rule("AD-02", "ADVISORY", "Companies Act 2013 s.149 / LODR board composition", "Board composition")
def ad_board(iss):
    meta, dirs = ad_board._meta, named(iss.d, "people.directors")
    if not dirs:
        return None                         # CP-01 asks for them
    indep = [d for d in dirs if is_independent_director(d.get("designation") or "")]
    if len(indep) >= 2:
        return make(meta, "GREEN", f"Board of {len(dirs)} includes {len(indep)} independent directors.")
    if unknown := [d["name"] for d in dirs if not says(d.get("designation"))]:
        return make(meta, "NEEDS_INPUT", f"Enter the designation of {listed(unknown)}, so that the independent directors can be counted.", ["people.directors"])
    return make(meta, "AMBER", f"Only {some(len(indep), 'independent director')} — verify board composition "
                               f"requirements applicable on listing.", ["people.directors"])


@rule("EL-13", "ELIGIBILITY", "BSE SME / NSE Emerge listing criteria (leverage, applied ex-financials)",
      "Leverage ratio not more than 3:1",
      ref="icdr-2018#Reg 229(3)", main=False)
def el_leverage(iss):
    meta = el_leverage._meta
    fiscals = iss.fiscals()
    if not fiscals:
        return make(meta, "NEEDS_INPUT", "No full financial year is on record, so the leverage ratio could not "
                    "be computed.", ["financials.periods"])
    p = fiscals[0]
    debt, nw = p.get("totalBorrowingsMn"), p.get("netWorthMn")
    at = [f"financials.periods[{p['periodId']}].totalBorrowingsMn", f"financials.periods[{p['periodId']}].netWorthMn"]
    if debt is None or nw is None:
        return make(meta, "NEEDS_INPUT", f"Total borrowings and/or net worth are not on record for {p['periodId']}, "
                    f"so the leverage ratio could not be computed.",
                    at)
    # Lending and finance businesses run structurally geared and the criterion is not applied to them;
    # we surface that rather than pass or fail such an issuer on a ratio that does not govern it.
    from .. import sectors as SEC
    lends = any(s.id == "nbfc" for s in SEC.detect(iss))
    if nw <= 0:
        return make(meta, "RED", f"Net worth is {money(nw)} as at {p['periodId']} — a negative or nil net "
                                 f"worth fails the exchange net-worth condition and makes the leverage ratio "
                                 f"meaningless.", at)
    ratio = debt / nw
    detail = (f"Total borrowings {money(debt)} against net worth {money(nw)} as at "
              f"{p['periodId']} — {ratio:.2f}:1.")
    leverage_limit = policy.value("leverage")
    if lends and iss.business.get("sectors") is not None:
        return make(meta, "INFO", f"{detail} The limit of {leverage_limit:.0f}:1 is not meant for companies that lend money, "
                                  f"which you say yours is: confirm the position with the stock exchange.")
    if ratio <= leverage_limit:
        return make(meta, "GREEN", f"{detail} Within the {leverage_limit:.0f}:1 exchange limit.")
    if lends:
        return make(meta, "AMBER", f"{detail} That is above the limit of {leverage_limit:.0f}:1. The limit is not meant for companies "
                                   f"that lend money, and your description reads as if yours was one: say so under the trades of "
                                   f"your company, and confirm the position with the stock exchange.", ["business.sectors", *at])
    return make(meta, "RED", f"{detail} This exceeds the {leverage_limit:.0f}:1 leverage limit applied by the SME "
                             f"platforms.", at)


# ============================================================== EVIDENCE
# A disclosure the issuer cannot back is where the exchange's observations come from. These rules
# read the evidence catalogue (ipo_setu/evidence.py) against what the issuer has actually obtained.
# Outstanding items are grouped by the party who has to sign, because that is how the work is
# actually chased — one request per professional, not one per line.

@rule("EV-01", "EVIDENCE", "ICDR Schedule V, Form A, item 2 (the draft agrees with the documents behind it)",
      "Certificates, consents and agreements backing the disclosures",
      ref="icdr-2018#Schedule V, Form A, item 2")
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
                              f"{some(len(later), 'paper is', 'papers are')} not due for the draft filing and tracked for "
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
                        f"{some(len(items), 'paper is', 'papers are')} still missing from {'third parties' if party == 'third_party' else 'the ' + ev.PARTIES.get(party, party)}: {titles}. "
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
                f"{some(len(bad), 'certificate is', 'certificates are')} recorded as received without a UDIN: "
                f"{'; '.join(s.spec.title for s in bad)}. A UDIN is what makes a professional "
                f"certificate verifiable on the ICAI/ICSI portal — record it before filing.",
                [f"evidence.certificates[{s.spec.id}].udin" for s in bad])


@rule("EV-03", "EVIDENCE", "ICDR Schedule VI, Part A, item 18 (documents open for inspection)",
      "Date of issue recorded for each item of evidence",
      ref="icdr-2018#Schedule VI, Part A, item 18")
def ev_dates(iss):
    meta = ev_dates._meta
    from .. import evidence as ev
    bad = [s for s in ev.assess(iss) if s.missing_date]
    if not bad:
        return None
    return make(meta, "AMBER",
                f"{some(len(bad), 'paper is', 'papers are')} recorded as received without a date: "
                f"{'; '.join(s.spec.title for s in bad)}. Several certificates must be current as at "
                f"the filing date, so the date is part of the evidence.",
                [f"evidence.certificates[{s.spec.id}].dateOfIssue" for s in bad])


@rule("EV-04", "EVIDENCE", "ICDR Reg 246(3); Schedule V, Form A and Form G",
      "Schedule V due diligence certificate accompanies the draft",
      ref=["icdr-2018#Reg 246(3)", "icdr-2018#Schedule V, Form A", "icdr-2018#Schedule V, Form G"],
      main=("ICDR Reg 25(2); Schedule V, Form A", ["icdr-2018#Reg 25(2)", "icdr-2018#Schedule V, Form A"]))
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
      "Aggregate litigation against the issuer measured against net worth",
      ref="icdr-2018#Schedule VI, Part A, item 12(A)")
def xd_litigation_vs_networth(iss):
    meta = xd_litigation_vs_networth._meta
    lit = iss.legal.get("litigation")
    if lit is None:
        return make(meta, "NEEDS_INPUT", "Nothing is on record about pending court cases, so they could not be measured "
                    "against net worth. That there are none is itself a disclosure: record it.",
                    ["legal.litigation"])
    against = [x for x in lit if x.get("direction") == "against" and x.get("count") not in (0, "Nil", "NA")]
    unsaid = [x for x in lit if says(x) and x.get("direction") is None]
    if not against and not unsaid:
        return make(meta, "GREEN", "It is on record that no case is pending against the company, its promoters or its directors.") if not lit or any(map(says, lit)) else None
    fiscals = iss.fiscals()
    nw = fiscals[0].get("netWorthMn") if fiscals else None
    if nw is None:
        return make(meta, "NEEDS_INPUT", "Net worth is not on record, so aggregate litigation could not be "
                    "measured against it.", ["financials.periods[*].netWorthMn"])
    amounts = [_amount(x.get("amountMn")) for x in against]
    unquantified = [x for x, a in zip(against, amounts) if a is None]
    total = sum(a for a in amounts if a is not None)
    note = ""
    if unquantified:
        note = (f" {some(len(unquantified), 'more matter is', 'more matters are')} not quantified and left out of this total — "
                f"the exchange treats unquantified exposure as a disclosure gap in its own right.")
    if nw <= 0 and against:
        return make(meta, "RED", f"Net worth is {money(nw)}, so any litigation exposure exceeds it.{note}", ["financials.periods[*].netWorthMn"])
    if unsaid and (nw <= 0 or total < nw):
        return make(meta, "NEEDS_INPUT", f"For {some(len(unsaid), 'line')} of the court cases it is not said whether they are by or against the person named, "
                    "so the exposure could not be measured against net worth.", ["legal.litigation"])
    pct = total / nw
    detail = (f"Aggregate litigation against the issuer, its promoters and directors is {money(total)} "
              f"against net worth of {money(nw)} ({pct:.0%}).")
    if pct >= 1.0:
        return make(meta, "RED", f"{detail} Litigation exceeding net worth is a published ground for exchange "
                                 f"observations. Disclose a specific action plan and the basis on which no "
                                 f"provision has been made.{note}", ["legal.litigation"])
    if pct >= 0.5:
        return make(meta, "AMBER", f"{detail} At more than half of net worth this ordinarily attracts a request "
                                   f"for an action plan and the basis for non-provision.{note}", ["legal.litigation"])
    return make(meta, "GREEN", f"{detail} Within the range the exchanges ordinarily accept without a specific "
                               f"action plan.{note}")


@rule("XD-02", "EXCHANGE_REVIEW", _XD_CITE,
      "Sudden spurt in revenue before filing is explained",
      ref="icdr-2018#Schedule VI, Part A, item 11")
def xd_revenue_spurt(iss):
    meta = xd_revenue_spurt._meta
    fiscals = iss.fiscals()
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
                f"Revenue more than doubled within a year before the filing — {'; '.join(spurts)}. A sudden "
                f"spurt in business before an issue is a published ground for exchange observations. Explain the "
                f"drivers specifically (new customers, new capacity, orders won) in “Management's Discussion and "
                f"Analysis”, and be prepared to evidence them.", ["financials.periods[*].revenueFromOperationsMn"])


@rule("XD-03", "EXCHANGE_REVIEW", _XD_CITE,
      "Trade receivables are supported by a collection strategy")
def xd_receivables(iss):
    meta = xd_receivables._meta
    fiscals = iss.fiscals()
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
                                 f"the expected credit loss allowance.", ["financials.periods[*].tradeReceivablesMn"])
    if dso > 120:
        return make(meta, "AMBER", f"{detail} Above roughly 120 days the exchanges ordinarily ask for the ageing "
                                   f"profile and a collection strategy.", ["financials.periods[*].tradeReceivablesMn"])
    return make(meta, "GREEN", f"{detail} Within the range the exchanges ordinarily accept.")


@rule("XD-04", "EXCHANGE_REVIEW", _XD_CITE,
      "Working capital object is proportionate to historical requirement",
      ref="icdr-2018#Schedule VI, Part A, item 9(A)(5)")
def xd_working_capital(iss):
    meta = xd_working_capital._meta
    wc = [o for o in (iss.objects.get("items") or []) if o.get("kind") == "working_capital"]
    if not wc:
        return None
    amt = sum(o.get("amountMn") or 0 for o in wc)
    if not amt or any(o.get("amountMn") is None for o in wc):
        return make(meta, "NEEDS_INPUT", "Money for working capital is asked for, and its amount is not on record. The estimate must be "
                    "supported by a chartered accountant's working showing the holding periods assumed for each element.", ["objects.items[*].amountMn"])
    fiscals = iss.fiscals()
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
                    f"historical figures. Set out the basis of the estimate.", ["objects.items"])
    ratio = amt / biggest
    detail = (f"Working capital object of {money(amt)} against the largest historical annual increase in "
              f"receivables of {money(biggest)} ({ratio:.1f}x).")
    if ratio > 3.0:
        return make(meta, "AMBER", f"{detail} A working capital estimate implying growth well beyond the "
                                   f"historical trend is a published ground for exchange observations. Support it "
                                   f"with the assumed holding periods and the order book underpinning it.", ["objects.items"])
    return make(meta, "GREEN", f"{detail} Proportionate to the historical requirement.")


@rule("XD-05", "EXCHANGE_REVIEW", _XD_CITE,
      "Each object states a specific purpose",
      ref="icdr-2018#Schedule VI, Part A, item 9(A)")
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
                f"{some(len(vague), 'object is', 'objects are')} stated without a specific description of purpose — "
                f"{'; '.join(vague)}. Objects expressed in general terms are a published ground for exchange "
                f"observations; state what will be bought or built, where, and to what capacity.",
                ["objects.items[*].briefDescription"])


@rule("XD-06", "EXCHANGE_REVIEW", _XD_CITE,
      "Capital expenditure objects set out concrete implementation steps",
      ref=["icdr-2018#Schedule VI, Part A, item 9(A)(9)", "icdr-2018#Schedule VI, Part A, item 9(E)"])
def xd_capex_detail(iss):
    meta = xd_capex_detail._meta
    capex = [o for o in (iss.objects.get("items") or []) if o.get("kind") == "capex"]
    if not capex:
        return None
    thin = [o for o in capex if not says(o.get("detail"))]
    if not thin:
        return make(meta, "GREEN", f"Every capital expenditure object ({len(capex)}) carries implementation detail.")
    names = "; ".join(str(o.get("particulars") or "one without a description") for o in thin)
    return make(meta, "AMBER",
                f"{len(thin)} of {some(len(capex), 'capital expenditure object')} without implementation detail — "
                f"{names}. The exchanges ask for the location, the capacity being added, the quotations relied on "
                f"and the deployment schedule; capex objects without concrete steps are a published defect.",
                ["objects.items[*].detail"])


@rule("XD-07", "EXCHANGE_REVIEW", _XD_CITE,
      "Approvals required for the proposed activities are in place",
      ref="icdr-2018#Schedule VI, Part A, item 12(B)")
def xd_approvals(iss):
    meta = xd_approvals._meta
    approvals = [a for a in iss.legal.get("governmentApprovals") or [] if says(a)]
    expanding = any(o.get("kind") in ("capex", "inorganic_growth") for o in (iss.objects.get("items") or []))
    if not approvals:
        return make(meta, "NEEDS_INPUT", "No government or statutory approvals are on record. The exchanges check "
                    "that every licence and clearance needed for the existing and the proposed activities is held "
                    "or applied for.", ["legal.governmentApprovals"])
    def called(which):
        return "; ".join(a.get("approval") or "one without a name" for a in which)

    pending = [a for a in approvals if a.get("status") == "applied"]
    missing = [a for a in approvals if a.get("status") == "not_yet_applied"]
    unsaid = [a for a in approvals if a.get("status") is None]
    over = [a for a in approvals if a.get("status") == "obtained" and (a.get("validUntil") or "9") < clock.today().isoformat()]
    out, at = [], ["legal.governmentApprovals"]
    if missing:
        out.append(make(meta, "RED",
                        f"{some(len(missing), 'approval has', 'approvals have')} not yet been applied for — "
                        f"{called(missing)}. Missing licences or clearances "
                        f"for the proposed activities are a published ground for exchange observations.", at))
    if over:
        out.append(make(meta, "AMBER", f"{some(len(over), 'approval has', 'approvals have')} run out: " + "; ".join(
            f"{a.get('approval') or 'one without a name'} on {fmt_date_long(a['validUntil'])}" for a in over)
            + ". Enter the renewed one, or that you have applied for it.", at))
    if unsaid:
        out.append(make(meta, "NEEDS_INPUT", f"Say whether you have, have applied for or still have to apply for: {called(unsaid)}.", at))
    if pending:
        tail = (" The objects include capital expenditure or an acquisition, so the exchange will ask whether the "
                "proposed activity can lawfully commence on the timeline disclosed." if expanding else "")
        out.append(make(meta, "AMBER" if expanding else "INFO",
                        f"{some(len(pending), 'approval is', 'approvals are')} applied for but not yet obtained — "
                        f"{called(pending)}.{tail}", at))
    if not out:
        return make(meta, "GREEN", f"All {len(approvals)} recorded approvals are obtained.")
    return out


@rule("XD-10", "EXCHANGE_REVIEW", _XD_CITE,
      "Related-party transactions are proportionate and at arm's length",
      ref="icdr-2018#Schedule VI, Part A, item 6(D)")
def xd_related_party(iss):
    meta = xd_related_party._meta
    rp = iss.financials.get("relatedParty") or {}
    fiscals = iss.fiscals()
    if rp.get("transactions") == [] and not says(rp.get("byPeriod")):
        return make(meta, "GREEN", "It is on record that there were no transactions with related parties in the periods presented.")
    if not says(rp):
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
                                         f"reported revenue is arm's length third-party business.", ["financials.relatedParty.byPeriod"]))
        elif pct >= 0.10:
            out.append(make(meta, "AMBER", f"{detail} Above roughly 10% the exchanges ask for the commercial "
                                           f"rationale and the basis on which the pricing was determined.", ["financials.relatedParty.byPeriod"]))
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
            out.append(make(meta, "RED", negative_msg, [f"financials.relatedParty.{key}"]))
    return out


@rule("CS-11", "CONSISTENCY", "Internal arithmetic tie",
      "Related-party totals tie to the itemised transactions")
def cs_related_party_tie(iss):
    meta = cs_related_party_tie._meta
    rp = iss.financials.get("relatedParty") or {}
    stated, txns = rp.get("byPeriod") or {}, rp.get("transactions") or []
    if not stated or not any(says(t) for t in txns):
        return None
    bad, missing = [], []
    for pid, total in stated.items():
        amounts = [(t.get("byPeriod") or {}).get(pid) for t in txns]
        derived = sum(a or 0.0 for a in amounts)
        if None in amounts and derived < total - TOL:
            missing.append(f"{listed([t.get('party') or t.get('nature') or f'transaction {i + 1}' for i, (t, a) in enumerate(zip(txns, amounts)) if a is None])} in {pid} "
                           f"({money(total - derived)} of {money(total)} is not explained yet)")
        elif abs(derived - total) > TOL:
            bad.append(f"{pid}: itemised {money(derived)} vs stated {money(total)}")
    if missing and not bad:
        return make(meta, "NEEDS_INPUT", f"Amounts of transactions with related parties are missing: {'; '.join(missing)}. Enter 0 where there was none.",
                    ["financials.relatedParty.transactions"])
    if bad:
        return make(meta, "RED", f"The related-party totals do not tie to the itemised transactions — "
                                 f"{'; '.join(bad)}.",
                    ["financials.relatedParty.byPeriod", "financials.relatedParty.transactions"])
    return make(meta, "GREEN", f"Related-party totals tie to the {some(len(txns), 'itemised transaction')} across "
                               f"{some(len(stated), 'period')}.")


@rule("CS-15", "CONSISTENCY", "Internal arithmetic tie", "Fees and costs of the issue add up")
def cs_cost_of_the_issue(iss):
    """What the merchant banker is paid against its parts, and the cost of the issue against its items. A part that nobody
    has given yet can only make the sum larger."""
    meta = cs_cost_of_the_issue._meta
    fees = iss.objects.get("merchantBankerFees") or {}
    out, agree = [], []
    for what, total, parts, at in (
            ("fees of the merchant banker", fees.get("totalFeeMn"), [fees.get(k) for k in ("fixedFeeMn", "successFeeMn", "otherFeeMn")],
             ["objects.merchantBankerFees.totalFeeMn"]),
            ("cost of the issue", iss.objects.get("issueExpensesMn"), [e.get("amountMn") for e in iss.objects.get("issueExpenses") or [] if says(e)],
             ["objects.issueExpensesMn", "objects.issueExpenses"])):
        known = [p for p in parts if p is not None]
        if total is None or not known:
            continue
        whole = sum(known)
        if whole > total + TOL or (len(known) == len(parts) and whole < total - TOL):
            out.append(make(meta, "RED", f"The {what}: the total is given as {money(total)}, but the parts add up to {money(whole)}.", at))
        elif len(known) == len(parts):
            agree.append(what)
    return out or (make(meta, "GREEN", f"The parts add up to the total: {listed(agree)}.") if agree else None)


@rule("CS-12", "COMPLETENESS", "ICDR Schedule VI, Part A, item 8(B)(h) (pledged shares of each promoter)",
      "Promoter shareholding pledge status disclosed",
      ref="icdr-2018#Schedule VI, Part A, item 8(B)(h)")
def cs_pledge_disclosed(iss):
    meta = cs_pledge_disclosed._meta
    pledges = iss.capital.get("pledgedShares")
    if pledges is None:
        return make(meta, "NEEDS_INPUT",
                    "A real filing states affirmatively whether any Promoter or Promoter Group "
                    "shareholding is pledged or otherwise encumbered, even to say none is. This has "
                    "not been recorded either way: enter the pledges, or that there are none.",
                    ["capitalStructure.pledgedShares"])
    if pledges and not (pledges := [p for p in pledges if says(p)]):
        return None                         # an entry was begun, and CP-09 asks for the rest of it
    if not pledges:
        return make(meta, "GREEN", "No Promoter or Promoter Group shares are recorded as pledged.")
    subsisting = [p for p in pledges if (p.get("status") or "subsisting") == "subsisting"]
    if not subsisting:
        return make(meta, "GREEN", f"{some(len(pledges), 'pledge')} recorded, all released.")
    return make(meta, "AMBER",
                f"{some(len(subsisting), 'pledge')} of Promoter/Promoter Group shares recorded as "
                f"subsisting. This is a required Capital Structure disclosure and typically also a "
                f"standalone risk factor — confirm it is addressed in Risk Factors.",
                ["capitalStructure.pledgedShares", "riskFactors"])


@rule("XD-12", "EXCHANGE_REVIEW", _XD_CITE,
      "Technical terms used in the document are defined",
      ref="icdr-2018#Schedule VI, Part A, item 3")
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
                                   f"narrative" + (f"; {some(n, 'term is', 'terms are')} defined in the glossary." if n
                                                   else "."))
    return make(meta, "AMBER",
                f"{some(len(undefined), 'technical term appears', 'technical terms appear')} in the narrative without a definition: "
                f"{', '.join(undefined)}. Technical terms left undefined in the Definitions chapter "
                f"are a published ground for exchange observations. Explain each in one sentence.",
                ["business.glossary"])


@rule("CP-05", "COMPLETENESS", "Companies Act 2013 s.26; ICDR Schedule VI, Part A, item 1 and item 7 (cover page and general information)",
      "Core issuer particulars are on record",
      ref=["icdr-2018#Schedule VI, Part A, item 1", "icdr-2018#Schedule VI, Part A, item 7"])
def cp_identity_particulars(iss):
    meta = cp_identity_particulars._meta
    idn = iss.identity or {}
    addr = idn.get("registeredOffice") or {}
    co = idn.get("complianceOfficer") or {}
    missing = []
    if not says(idn.get("legalName")):
        missing.append(("identity.legalName", "the full name of the company"))
    if not str(idn.get("cin") or "").strip():
        missing.append(("identity.cin", "the Corporate Identity Number"))
    if not str(idn.get("incorporationDate") or "").strip():
        missing.append(("identity.incorporationDate", "the date of incorporation"))
    if not str(idn.get("rocOffice") or "").strip():
        missing.append(("identity.rocOffice", "the Registrar of Companies with which the issuer is registered"))
    # The registered office appears on the cover page, so a partial address is itself a defect.
    addr_gaps = [said for k, said in (("line1", "street"), ("city", "city"), ("state", "state"), ("pincode", "PIN code")) if not str(addr.get(k) or "").strip()]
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

@rule("SEC-01", "EXCHANGE_REVIEW", "ICDR Schedule VI, Part A, item 10(C) and item 12(B) (industry regulations and government approvals), with the sector's own statutes",
      "Sector licences and approvals identified",
      ref=["icdr-2018#Schedule VI, Part A, item 10(C)", "icdr-2018#Schedule VI, Part A, item 12(B)"])
def sec_licences(iss):
    meta = sec_licences._meta
    from .. import sectors as SEC

    detected, chosen = SEC.detect(iss), iss.business.get("sectors") is not None
    if not detected and not chosen:
        return make(meta, "NEEDS_INPUT",
                    "We could not tell from your business description which trade the company is in, so we "
                    "cannot tell you which approvals the offer document must list. Choose your trades, or say "
                    "in the business overview what the company makes or which service it provides.",
                    ["business.sectors", "business.overview"])

    required = SEC.required_approvals(iss)
    # SEC.declared_approval_ids matches an explicit id where the record carries one, else a
    # number-format match (GSTIN/PAN/TAN/EPF) — deliberately not a free-text title match, since a
    # false "already declared" here would silently hide a genuinely missing approval (see
    # sectors.py assumption 4). A recorded approval whose number format isn't recognised, or whose
    # id was never tagged, still reads as missing — under-crediting is the safe direction to err in.
    declared = SEC.declared_approval_ids(iss)
    missing = [(sec, ap) for sec, ap in required
               if ap.mandatory and ap.id.lower() not in declared]
    names = ", ".join(x.label for x in detected) or "none of the trades that need a licence of their own"
    how = f"Trades you chose: {names}." if chosen else (
        f"From your description we take the company to be in: {names}. If that is not right, choose the trades yourself.")

    if not missing:
        return make(meta, "GREEN", f"{how} Every approval that is needed there is on record.")

    shown = "; ".join(f"{ap.title} ({ap.authority})" for _, ap in missing[:6])
    more = f", and {len(missing) - 6} more" if len(missing) > 6 else ""
    return make(meta, "NEEDS_INPUT",
                f"{how} A filing in this trade is expected to list {len(missing)} more approval{'s' if len(missing) > 1 else ''}: "
                f"{shown}{more}. Each needs its number, issuing authority, date of issue and validity.",
                ["legal.governmentApprovals"] + ([] if chosen else ["business.sectors"]))


@rule("SEC-02", "ADVISORY", "ICDR Schedule VI, Part A, item 5 (risk factors), read against the sector",
      "Sector risk themes addressed in the risk factors",
      ref="icdr-2018#Schedule VI, Part A, item 5")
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
                f"Your risk factors do not touch {some(len(absent), 'theme')} that filings in this sector normally address"
                f": {', '.join(absent[:8])}"
                f"{'...' if len(absent) > 8 else ''}. These are prompts, not defects — omit "
                f"any that genuinely does not apply to you.",
                ["riskFactors"])
