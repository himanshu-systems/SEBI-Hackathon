"""Eligibility and offer-structure rules: the ones that turn on a number in the regulations.

No limit is typed here. Each comes from ``policy`` by name, under the regime being asked about,
so the same rule answers "is this allowed today?" and "would it be allowed once the Board's
December 2026 decisions are notified?".
"""
from __future__ import annotations

import calendar
import datetime as dt
import re

from .. import clock, entries, policy
from ..entries import listed, says
from ..languages import regional_language
from ..model import fmt_date_long, fmt_shares, money
from .engine import make, rule, some

ICDR = "icdr-2018#"
SCRR = "scrr-1957#"


def crore(v: float) -> str:
    return f"₹{v:,g} crore"


def _offer(iss) -> tuple[float | None, list[dict], float]:
    """Fresh issue in ₹ mn (None if not stated), the sellers, and their total in ₹ mn."""
    sellers = [s for s in iss.sellers or [] if says(s)]
    return iss.amount_of(iss.fresh), sellers, sum(iss.amount_of(s) or 0 for s in sellers)


def _draft(iss) -> dt.date | None:
    d = (iss.offer.get("documentDates") or {}).get("draftDate")
    return dt.date.fromisoformat(d) if d else None


def _add_months(d: dt.date, n: int) -> dt.date:
    """The same day n months on. The last day of a month goes to the last day of a month."""
    m = d.month - 1 + n
    year, month = d.year + m // 12, m % 12 + 1
    last = calendar.monthrange(year, month)[1]
    at_end = d.day == calendar.monthrange(d.year, d.month)[1]
    return dt.date(year, month, last if at_end else min(d.day, last))


def _objects(iss) -> list[dict]:
    return [o for o in iss.objects.get("items") or [] if says(o)]


# ================================================================ ELIGIBILITY

@rule("EL-01", "ELIGIBILITY", "Reg 229(1) and (2), SEBI ICDR Regulations", "Size limit for the SME platform",
      ref=[ICDR + "Reg 229(2)", ICDR + "Reg 229(1)"], main=("Reg 6(1) ICDR", ICDR + "Reg 6(1)"))
def el_paidup(iss):
    meta = el_paidup._meta
    if not iss.is_sme:
        return make(meta, "INFO", "This is a Main Board offer, so the checks that only an SME issue needs are left out. Two things are not tested here, so have your merchant "
                                  "banker confirm them: what Regulation 6(1) asks of the last three years (net tangible assets, operating profit, net worth), and the least "
                                  "that must be offered to the public under Rule 19(2)(b) of the Securities Contracts (Regulation) Rules.")
    if policy.value("paid_up_cap") is None:
        return _market_value(iss, meta)
    cap = policy.mn("paid_up_cap")
    pre = iss.capital_now_mn()
    if pre is None:
        return make(meta, "NEEDS_INPUT", f"The number of shares there are today is needed to test the {money(cap)} limit on the paid-up "
                    "capital after the issue.", ["capitalStructure.sharesOutstanding", "offer.faceValue"])
    if pre > cap:
        return make(meta, "RED", f"Paid-up capital before the issue is already {money(pre)}, above the {money(cap)} limit "
                                 "for the SME platform.", ["capitalStructure.sharesOutstanding"])
    post, how = iss.capital_after_mn(), iss.new_shares()[1]
    if post is not None:
        return make(meta, "GREEN" if post <= cap else "RED",
                    f"Paid-up capital after the issue would be {money(post)}{' ' if how else ''}{how} (limit {money(cap)}).",
                    ["offer.components.freshIssue"])
    return make(meta, "AMBER", f"Paid-up capital before the issue is {money(pre)}. Capital after the issue depends on the "
                               f"number of new shares, which is not fixed yet. It must stay within {money(cap)}.",
                ["offer.components.freshIssue.shares"])


def _market_value(iss, meta):
    sme, either = policy.mn("sme_market_cap"), policy.mn("either_market_cap")
    pre = iss.capital.get("sharesOutstanding")
    fresh, _, _ = _offer(iss)
    new, _ = iss.new_shares()
    _, high = iss.price_range()
    if not high and fresh and new:
        high = fresh * 1e6 / new
    if not (pre and new is not None and high):
        return make(meta, "NEEDS_INPUT", "Shares outstanding, new shares and a price are needed to work out the market value "
                    "after the issue.", ["capitalStructure.sharesOutstanding", "offer.components.freshIssue.shares"])
    value = (pre + new) * high / 1e6
    said = f"At ₹{high:,.2f} a share the company would be worth about {money(value)} after the issue."
    if value <= sme:
        return make(meta, "GREEN", f"{said} Up to {crore(sme / 10)} the SME platform is the only choice, so this fits.")
    if value <= either:
        return make(meta, "GREEN", f"{said} Between {crore(sme / 10)} and {crore(either / 10)} either platform is open.")
    return make(meta, "RED", f"{said} Above {crore(either / 10)} the issue must go to the Main Board.")


@rule("EL-02", "ELIGIBILITY", "Reg 229(6) ICDR", "Operating profit record", ref=ICDR + "Reg 229(6)", main=False)
def el_operating_profit(iss):
    meta = el_operating_profit._meta
    fiscals = iss.fiscals()
    if len(fiscals) < 3:
        return make(meta, "NEEDS_INPUT", f"Only {some(len(fiscals), 'full financial year is', 'full financial years are')} on record; the test looks at "
                    f"the 3 preceding financial years. Provide the missing ones with operating profit, or with profit "
                    f"before tax, finance costs, depreciation and other income so it can be worked out.",
                    ["financials.periods"])
    vals = []
    for p in fiscals:
        op = p.get("operatingProfitMn")
        vals.append((p["periodId"], op if op is not None else iss.derived(p).get("ebitdaMn")))
    unknown = [pid for pid, v in vals if v is None]
    detail = ", ".join(f"{pid}: {money(v)}" for pid, v in vals)
    ask = make(meta, "NEEDS_INPUT", f"Operating profit could not be computed for {', '.join(unknown)}, so this test has not "
               f"been run — it has not been failed ({detail}). For each of those years provide operating profit, or profit "
               f"before tax, finance costs, depreciation and other income.",
               ["financials.periods[*].operatingProfitMn", "financials.periods[*].pbtMn",
                "financials.periods[*].financeCostsMn", "financials.periods[*].depreciationAmortisationMn",
                "financials.periods[*].otherIncomeMn"])
    if policy.value("operating_profit") is None:
        if unknown:
            return ask
        need, mean = policy.mn("average_operating_profit"), sum(v for _, v in vals) / 3
        basis = "" if iss.financials.get("basis") == "consolidated" else (
            " The new test reads restated consolidated statements; these figures are standalone.")
        if mean >= need:
            return make(meta, "GREEN", f"Average operating profit over three years is {money(mean)}, against {money(need)} "
                                       f"needed ({detail}).{basis}")
        return make(meta, "AMBER", f"Average operating profit over three years is {money(mean)}, below the {money(need)} needed "
                    f"({detail}). The other route is a book-built issue with at least "
                    f"{policy.value('qib_route_share'):g}% allotted to institutional buyers.{basis}")
    need, years = policy.mn("operating_profit"), int(policy.value("operating_profit_years"))
    passing = [pid for pid, v in vals if v is not None and v >= need]
    if len(passing) >= years:
        return make(meta, "GREEN", f"Satisfied in {len(passing)} of 3 years ({detail}).")
    if unknown:
        return ask
    return make(meta, "RED", f"Operating profit (EBITDA) of at least {money(need)} was reached in only {len(passing)} of the "
                             f"3 preceding financial years ({detail}); {years} are needed. The issuer is not currently eligible.",
                ["financials.periods[*].operatingProfitMn"])


@rule("EL-04", "ELIGIBILITY", "Reg 230(1)(f) and (g) ICDR", "Limits on the offer for sale",
      ref=[ICDR + "Reg 230(1)(f)", ICDR + "Reg 230(1)(g)"], main=False)
def el_ofs_caps(iss):
    meta = el_ofs_caps._meta
    fresh, sellers, ofs = _offer(iss)
    if not sellers:
        listed = (iss.offer.get("components") or {}).get("offerForSale")
        if listed is None:
            return make(meta, "NEEDS_INPUT", "Say whether anybody sells existing shares in this issue, and who, or that nobody does.",
                        ["offer.components.offerForSale"])
        return None if listed else make(meta, "GREEN", "Nobody sells existing shares in this issue, so the limits on an offer for sale do not matter.")
        # an entry that was only begun is asked for by CP-09
    if policy.current().upcoming and any(c["id"] == "ofs" and not c["notified"] for c in policy.changes()):
        return make(meta, "AMBER", "Offers for sale move to a framework of their own, with a one-year holding requirement for "
                                   "sellers. SEBI's release does not state the limits, so they cannot be tested yet.")
    per_seller, per_issue = policy.share("ofs_seller_share"), policy.share("ofs_share")
    out = []
    holders = {h.get("name"): h for h in (iss.capital.get("holders") or [])}
    for i, s in enumerate((iss.offer.get("components") or {})["offerForSale"]):
        name = s.get("sellerName")
        if not name:
            continue                        # CP-09 asks who it is
        h, at = holders.get(name), [f"offer.components.offerForSale[{i}].shares"]
        if not h or not h.get("shares"):
            out.append(make(meta, "NEEDS_INPUT", f"{name} is selling but the shares they hold are not in the "
                            f"shareholder register, so the {per_seller:.0%}-of-holding limit could not be tested.",
                            ["capitalStructure.holders"]))
        elif s.get("shares") is None:
            out.append(make(meta, "NEEDS_INPUT", f"Enter how many shares {name} sells. At most {per_seller:.0%} of the {fmt_shares(h['shares'])} "
                                                 f"shares held may be sold, {fmt_shares(int(per_seller * h['shares']))}.", at))
        else:
            pct = s["shares"] / h["shares"]
            out.append(make(meta, "GREEN" if pct <= per_seller else "RED",
                            f"{name} offers {fmt_shares(s['shares'])} of {fmt_shares(h['shares'])} shares held "
                            f"({pct:.2%}; limit {per_seller:.0%}).", at))
    # All shares are sold at one price, so the share of the issue is the same in rupees and in numbers of shares.
    amounts, counts, new = [iss.amount_of(s) for s in sellers], [iss.shares_of(s) for s in sellers], iss.new_shares()[0]
    if fresh is not None and None not in amounts:
        part, whole, known = ofs, fresh + ofs, True
    elif new is not None and None not in counts:
        part, whole, known = sum(counts), new + sum(counts), True
    else:                                   # what is still missing can only make the sellers' part larger
        part, whole, known = ofs, (fresh or 0) + ofs, False
    if whole and (known or fresh is not None and part / whole > per_issue):
        out.append(make(meta, "GREEN" if part / whole <= per_issue else "RED",
                        f"The offer for sale is {'' if known else 'at least '}{part / whole:.2%} of the total issue (limit {per_issue:.0%}).", ["offer.components"]))
    else:
        out.append(make(meta, "AMBER", "The offer for sale's share of the issue cannot be computed until pricing. It must stay "
                                       f"within {per_issue:.0%} of the total issue.", ["offer.components"]))
    return out


@rule("EL-06", "ELIGIBILITY", "Reg 229(5) ICDR", "Promoters unchanged in the last year", ref=ICDR + "Reg 229(5)", main=False)
def el_promoter_change(iss):
    meta = el_promoter_change._meta
    decl = iss.legal.get("regulatoryDeclarations") or {}
    changed, when, at = decl.get("promoterChangeLastYear"), decl.get("promoterChangeDate"), ["legal.regulatoryDeclarations.promoterChangeLastYear"]
    if changed is None:
        return make(meta, "NEEDS_INPUT", "Say whether, in the last year, all promoters changed or a new promoter came to hold more than half the shares.", at)
    if when and _draft(iss) and changed != ((_draft(iss) - dt.date.fromisoformat(when)).days < 365):
        return make(meta, "NEEDS_INPUT", f"It is on record that the promoters {'changed' if changed else 'did not change'} within the last year, and also that they "
                                         f"changed on {fmt_date_long(when)}. One of the two must be wrong.", [*at, "legal.regulatoryDeclarations.promoterChangeDate"])
    if changed:
        return make(meta, "RED", "The promoters changed within the last year. After a complete change of promoters, or once a new "
                                 "promoter has acquired more than half the shares, the draft may be filed only when one year "
                                 "has passed.", [*at, "legal.regulatoryDeclarations.promoterChangeDate"])
    return make(meta, "GREEN", "No complete change of promoters, and no new promoter with more than half the shares, in the preceding one year.")


@rule("EL-07", "ELIGIBILITY", "Exchange listing criteria; Reg 247(1) ICDR (the draft is hosted there)", "Functional website",
      ref=ICDR + "Reg 247(1)", main=("Reg 26(1) ICDR (the draft is hosted there)", ICDR + "Reg 26(1)"))
def el_website(iss):
    meta = el_website._meta
    site = iss.identity.get("website")
    if not site:
        return make(meta, "NEEDS_INPUT", "Issuer website address not yet provided. The draft must be hosted on it for public "
                    "comments.", ["identity.website"])
    return make(meta, "GREEN", f"Website provided: {site}.")


@rule("EL-10", "ELIGIBILITY", "Reg 229(4) ICDR", "Time as a company after converting from a firm or LLP",
      ref=ICDR + "Reg 229(4)", main=False)
def el_conversion_cooloff(iss):
    meta = el_conversion_cooloff._meta
    prior = iss.identity.get("priorEntityType")
    if not prior:
        return make(meta, "NEEDS_INPUT", "Say whether the company was converted from a proprietorship, partnership or LLP. "
                    "If it was, a waiting period applies before it can file.", ["identity.priorEntityType"])
    prior = {"partnership": "partnership firm", "llp": "limited liability partnership"}.get(prior, prior)
    if prior == "none":
        return make(meta, "GREEN", "Issuer was not converted from a proprietorship, partnership or LLP.")
    when = iss.identity.get("conversionFromPriorEntityDate")
    if not when:
        return make(meta, "NEEDS_INPUT", f"The company was converted from a {prior}, but the date is not on record. It is on the "
                    f"fresh Certificate of Incorporation.", ["identity.conversionFromPriorEntityDate"])
    conv = dt.date.fromisoformat(when)
    quarters = policy.value("conversion_quarters")
    if quarters:
        start = conv
        while start.day != 1 or start.month not in (1, 4, 7, 10):
            start = (start.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        month = start.month - 1 + 3 * int(quarters)
        ready, need = dt.date(start.year + month // 12, month % 12 + 1, 1) - dt.timedelta(days=1), "four completed quarters"
    else:
        # The financial year runs 1 April to 31 March. A conversion part-way through means that year is not
        # a *full* one as a company, so the count starts from the next.
        fy = dt.date(conv.year if conv.month >= 4 else conv.year - 1, 4, 1)
        first = fy if conv <= fy else dt.date(fy.year + 1, 4, 1)
        ready, need = dt.date(first.year + int(policy.value("conversion_years")), 3, 31), "one full financial year"
    draft = _draft(iss)
    if not draft:
        return make(meta, "AMBER", f"Converted from a {prior} on {when}; {need} as a company ends on {ready:%d %B %Y}. "
                    f"File on or after that date.", ["offer.documentDates.draftDate"])
    if draft >= ready:
        return make(meta, "GREEN", f"Converted from a {prior} on {when}; {need} as a company was completed on "
                                   f"{ready:%d %B %Y}, before the draft filing date.")
    return make(meta, "RED", f"Converted from a {prior} on {when}. The company completes {need} only on {ready:%d %B %Y}, after "
                             f"the draft filing date of {draft:%d %B %Y}.", ["identity.conversionFromPriorEntityDate", "offer.documentDates.draftDate"])


@rule("EL-11", "ELIGIBILITY", "Reg 229(5) ICDR", "One year since a complete change of promoters", ref=ICDR + "Reg 229(5)",
      main=False)
def el_promoter_change_cooloff(iss):
    meta = el_promoter_change_cooloff._meta
    decl = iss.legal.get("regulatoryDeclarations") or {}
    when = decl.get("promoterChangeDate")
    if not when:
        # EL-06 already asks whether a change occurred; this one speaks once there is a date to measure
        if decl.get("promoterChangeLastYear"):
            return make(meta, "NEEDS_INPUT", "A change of promoters in the last year has been stated, but not its date, so the "
                        "waiting period could not be measured.", ["legal.regulatoryDeclarations.promoterChangeDate"])
        return None
    changed, draft, need = dt.date.fromisoformat(when), _draft(iss), policy.value("promoter_change_years")
    if not draft:
        return make(meta, "AMBER", f"Promoters changed on {when}; the draft filing date is not on record, so the waiting period "
                    f"could not be measured.", ["offer.documentDates.draftDate"])
    years = (draft - changed).days / 365.25
    if years >= need:
        return make(meta, "GREEN", f"Promoters changed on {when}; {years:.1f} years have passed by the draft filing date "
                                   f"({need:g} needed).")
    return make(meta, "RED", f"Promoters changed on {when}; only {years:.1f} years have passed by the draft filing date. A complete "
                             f"change, or a new promoter acquiring more than half the shares, needs {need:g} year.",
                ["legal.regulatoryDeclarations.promoterChangeDate", "offer.documentDates.draftDate"])


@rule("EL-12", "ELIGIBILITY", "Reg 228(e) ICDR", "No outstanding convertible securities", ref=ICDR + "Reg 228",
      main=("Reg 5(2) ICDR", ICDR + "Reg 5(2)"))
def el_convertibles(iss):
    meta = el_convertibles._meta
    status = iss.capital.get("allConvertiblesConverted")
    if status is None:
        return make(meta, "NEEDS_INPUT", "Confirm whether any convertible securities, warrants or other rights to receive shares "
                    "are outstanding.", ["capitalStructure.allConvertiblesConverted"])
    if status:
        return make(meta, "GREEN", "All convertible securities confirmed converted.")
    return make(meta, "RED", "Convertible securities are outstanding. The company cannot file while anyone holds a right to receive "
                             "its shares. Two exceptions: employee stock options, and fully paid securities that must convert "
                             "before the red herring prospectus (or prospectus) is filed.", ["capitalStructure.allConvertiblesConverted"])


#: The holders whose shares must be in demat form, in the order the regulation lists them.
DEMAT_HOLDERS = ("promoters", "promoter group", "selling shareholders", "directors", "key managerial personnel",
                 "senior management", "institutional buyers", "employees", "holders of superior-rights shares",
                 "regulated financial entities")


@rule("EL-14", "ELIGIBILITY", "Reg 230(1)(d) ICDR", "Shares held in demat form", ref=ICDR + "Reg 230(1)(d)",
      main=("Reg 7(1)(c) ICDR", ICDR + "Reg 7(1)(c)"))
def el_demat(iss):
    meta = el_demat._meta
    named = {str(p.get("name", "")).strip().lower() for k in ("directors", "kmp", "seniorManagement", "promoters", "promoterGroup")
             for p in (iss.people.get(k) or [])}
    covered = [h for h in (iss.capital.get("holders") or []) if h.get("category") in ("promoter", "promoter_group")
               or h.get("isSellingShareholder") or str(h.get("name", "")).strip().lower() in named]
    paper = [h.get("name", "unnamed holder") for h in covered if h.get("dematerialised") is False]
    if paper:
        return make(meta, "RED", f"Shares held by {', '.join(paper)} are not in demat form. They must be converted before the draft "
                                 f"is filed.", ["capitalStructure.holders"])
    if iss.capital.get("requiredHoldingsDematerialised"):
        return make(meta, "GREEN", "The company confirms that every holding the regulation lists is in demat form.")
    if iss.capital.get("requiredHoldingsDematerialised") is False:
        return make(meta, "RED", "Some holdings the regulation lists are still in paper form. They must be converted before the draft "
                                 "is filed.", ["capitalStructure.requiredHoldingsDematerialised"])
    return make(meta, "NEEDS_INPUT", "Confirm that shares are in demat form for all of these holders: "
                + ", ".join(DEMAT_HOLDERS) + ". Until October 2025 the rule named only the promoters, so older checklists "
                "miss the others.", ["capitalStructure.requiredHoldingsDematerialised"])


@rule("EL-15", "ELIGIBILITY", "Reg 230(1)(c) ICDR", "No partly paid shares", ref=ICDR + "Reg 230(1)(c)",
      main=("Reg 7(1)(d) ICDR", ICDR + "Reg 7(1)(d)"))
def el_partly_paid(iss):
    meta = el_partly_paid._meta
    partly = iss.capital.get("partlyPaidShares")
    if partly is None:
        return make(meta, "NEEDS_INPUT", "Confirm that every existing share is fully paid up.", ["capitalStructure.partlyPaidShares"])
    if partly:
        return make(meta, "RED", "Some shares are partly paid. They must be fully paid up or forfeited before filing.",
                    ["capitalStructure.partlyPaidShares"])
    return make(meta, "GREEN", "All existing shares are fully paid up.")


# ============================================================ OFFER STRUCTURE

@rule("OS-01", "OFFER_STRUCTURE", "Reg 230(2) ICDR", "Limit on general corporate purposes", ref=ICDR + "Reg 230(2)",
      main=("Reg 7(2) ICDR", ICDR + "Reg 7(2)"))
def os_gcp(iss):
    meta = os_gcp._meta
    items = [o for o in _objects(iss) if o.get("kind") == "general_corporate"]
    if not items:                           # without any object CP-01 asks for them
        return make(meta, "INFO", "No general corporate purposes object included.") if _objects(iss) else None
    fresh, _, ofs = _offer(iss)
    part, ceiling = (policy.share("gcp_share"), policy.mn("gcp_ceiling")) if iss.is_sme else (policy.share("main_gcp_share"), None)
    rule_text = f"{part:.0%} of the amount the company raises" + (f" or {money(ceiling)}, whichever is less" if ceiling else "")
    if fresh is None:
        return make(meta, "NEEDS_INPUT", f"The size of the fresh issue is needed to work out the limit ({rule_text}).",
                    ["offer.components.freshIssue.amountMn"])
    # "the amount being raised by the issuer": money from an offer for sale goes to the sellers
    cap = min(part * fresh, ceiling) if ceiling else part * fresh
    apart = " Money from the offer for sale goes to the sellers and does not count." if ofs else ""
    amounts = [o.get("amountMn") for o in items]
    total = sum(a or 0 for a in amounts)
    if None in amounts and total <= cap:
        others = [o.get("amountMn") for o in iss.uses_of_proceeds() if o.get("kind") != "general_corporate"]
        left = None if None in others else fresh - sum(others) - (iss.issue_expenses()[1]["amountMn"] or 0)
        if left is not None and left > cap + 1e-9:
            return make(meta, "AMBER", f"{money(left)} of the fresh issue is not needed for the other uses you name, and general corporate purposes may take at most "
                                       f"{money(cap)} of it ({rule_text}). Say what the rest is for, or raise less.{apart}", ["objects.items[*].amountMn"])
        return make(meta, "AMBER", f"The amount for general corporate purposes is not fixed yet. On a fresh issue of {money(fresh)} it "
                                   f"must not exceed {money(cap)} ({rule_text}).{apart}", ["objects.items[*].amountMn"])
    return make(meta, "GREEN" if total <= cap + 1e-9 else "RED",
                f"General corporate purposes {money(total)} against a limit of {money(cap)} ({rule_text}).{apart}", ["objects.items[*].amountMn"])


_CLOSE = re.compile(r"\b(?:promoters?|promoter group|related part(?:y|ies)|directors?)\b")
#: "loans from our promoters", "borrowings availed from directors", "unsecured loan given by the promoter", "promoter loans"
_OWED = re.compile(r"\b(?:loans?|borrowings?|advances?|deposits?|debts?|dues)\b[^.;]{0,60}?\b(?:from|of|by|to)\s+(?:\w+\s+){0,3}?(?:promoters?|related part(?:y|ies)|directors?)\b"
                   r"|\b(?:promoters?|related[- ]party|directors?)(?:'s?|’s?)?\s+(?:unsecured\s+|secured\s+)?(?:loans?|borrowings?|advances?|deposits?)\b")
#: "none of these loans is from a promoter", "guaranteed by our promoters": no loan from them
_DENIED = re.compile(r"\b(?:no|not|none|nor|neither|never|without|other than|except|guarante\w*|unrelated)\b")


@rule("OS-02", "OFFER_STRUCTURE", "Reg 230(1)(h) ICDR", "No repayment of loans from promoters or related parties",
      ref=ICDR + "Reg 230(1)(h)", main=False)
def os_promoter_loans(iss):
    meta = os_promoter_loans._meta
    items = _objects(iss)
    debt = [o for o in items if o.get("kind") in ("debt_repayment", "subsidiary_investment")]
    if not debt:                            # without objects, or without the kind of one of them, CP-01 and CP-09 ask
        return make(meta, "GREEN", "Objects contain no borrowing-repayment component.") if items and all(o.get("kind") for o in items) else None
    at, barred = ["objects.items"], ("Issue money cannot repay, directly or indirectly, a loan taken from a promoter, the promoter group or a "
                                     "related party.")
    close = [str(p["name"]).strip() for k in ("promoters", "promoterGroup", "directors", "groupCompanies") for p in iss.people.get(k) or [] if says(p.get("name"))]
    owed_to, lenders = "; ".join(str((o.get("detail") or {}).get("lenders") or "") for o in debt), []
    for n in sorted(set(close), key=len, reverse=True):      # "Manoj" is not named by "Manoj Saini"
        if re.search(name := rf"(?<!\w){re.escape(n)}(?!\w)", owed_to, re.I):
            lenders.append(n)
            owed_to = re.sub(name, "", owed_to, flags=re.I)
    if lenders:
        return make(meta, "RED", f"{listed(lenders)} {'is' if len(lenders) == 1 else 'are'} named among the lenders to be repaid. {barred}", at)
    said = [x.strip() for o in debt for x in re.split(r"(?<=[.;])\s+", _obj_text(o)) if _CLOSE.search(x)]
    if owed := [x for x in said if _OWED.search(x) and not _DENIED.search(x)]:
        return make(meta, "RED", f"An object repays a loan from a promoter or a related party: “{owed[0][:200]}”. {barred}", at)
    return make(meta, "AMBER", "Objects include repayment of borrowings. Confirm with lender certificates that none of these loans "
                               "came from a promoter, the promoter group or a related party, directly or indirectly.", at)


@rule("OS-03", "OFFER_STRUCTURE", "Reg 236(1) and 238 ICDR", "Promoters' holding after the issue, and its lock-in",
      ref=[ICDR + "Reg 236(1)", ICDR + "Reg 238"], main=("Reg 14(1) and 16(1) ICDR", [ICDR + "Reg 14(1)", ICDR + "Reg 16(1)"]))
def os_mpc(iss):
    meta = os_mpc._meta
    need = policy.share("promoter_contribution")
    holders, at = [h for h in iss.capital.get("holders") or [] if says(h)], ["capitalStructure.holders"]
    promoters = [h for h in holders if h.get("category") == "promoter"]
    total = iss.capital.get("sharesOutstanding")
    if not promoters:
        return make(meta, "NEEDS_INPUT", f"No holder in the shareholder register is marked as a promoter, so the {need:.0%} minimum "
                    "could not be tested.", ["capitalStructure.holders"])
    if not total:
        return make(meta, "NEEDS_INPUT", "The number of shares outstanding is not on record, so the promoters' percentage could not "
                    "be computed.", ["capitalStructure.sharesOutstanding"])
    names = {h.get("name") for h in promoters if h.get("name")}
    selling = [s for s in _offer(iss)[1] if s.get("sellerType") == "Promoter Selling Shareholder" or s.get("sellerName") in names]
    held = sum(h.get("shares") or 0 for h in promoters) - sum(s.get("shares") or 0 for s in selling)
    years = policy.value("promoter_lock_in_years")
    new, how = iss.new_shares()
    if new is not None:
        pct = held / (total + new)
        # What the register leaves open may only add to the promoters' holding, a promoter's sale only take from it.
        less = [s.get("sellerName") or "a selling promoter" for s in selling if s.get("shares") is None]
        open_ = max(0, total - sum(h.get("shares") or 0 for h in holders)) + sum(h.get("shares") or 0 for h in holders if h.get("category") is None)
        if pct < need <= (held + open_) / (total + new):
            return make(meta, "NEEDS_INPUT", f"Promoters would hold {pct:.2%} after the issue, below the {need:.0%} needed, but the register does not say who holds "
                        f"{fmt_shares(open_)} of the shares, or whether they are a promoter. Enter that, or “Other public shareholders” if no promoter holds them.", at)
        if pct >= need and less:
            return make(meta, "NEEDS_INPUT", f"Enter how many shares {listed(less)} sells, so that it can be tested whether the promoters keep {need:.0%}.",
                        ["offer.components.offerForSale"])
        excess = max(0.0, pct - need)
        longest = policy.value("excess_lock_in_years")
        split = (f"half for {longest:g} years and half for 1 year" if longest and longest > 1 else "all of it for 1 year")
        return make(meta, "GREEN" if pct >= need else "RED",
                    f"Promoters would hold {pct:.2%} after the issue {how} (at least {need:.0%} needed)." + (
                        f" That {need:.0%} is locked in for {years:g} years" + (f" and the remaining {excess:.2%} is locked in too, {split}." if excess else ".") if iss.is_sme else ""), at)
    return make(meta, "AMBER", f"Promoters hold {fmt_shares(held)} shares net of any sale ({held / total:.2%} of the capital before "
                               f"the issue). They must still hold {need:.0%} after it, which depends on the number of new shares.",
                ["offer.components.freshIssue.shares"])


@rule("OS-04", "OFFER_STRUCTURE", "Reg 260(1) and (2) ICDR", "Underwriting", ref=[ICDR + "Reg 260(1)", ICDR + "Reg 260(2)"], main=False)
def os_underwriting(iss):
    meta = os_underwriting._meta
    whole, lead = policy.value("underwriting_share"), policy.value("lead_manager_underwriting_share")
    if whole is None:
        return make(meta, "INFO", "Underwriting stops being compulsory. Instead at least "
                                  f"{policy.value('minimum_subscription'):g}% of the issue must be subscribed.")
    if entries.named(iss.d, "intermediaries.underwriters"):
        return make(meta, "AMBER", f"Underwriters appointed. Check that the agreement covers {whole:g}% of the issue and that the "
                                   f"lead manager underwrites at least {lead:g}% on its own account.", ["intermediaries.underwriters"])
    return make(meta, "NEEDS_INPUT", f"No underwriter is on record yet. An SME issue must be {whole:g}% underwritten, at least "
                f"{lead:g}% by the lead manager on its own account.", ["intermediaries.underwriters"])


@rule("OS-05", "OFFER_STRUCTURE", "Reg 261(1) ICDR", "Market maker", ref=ICDR + "Reg 261(1)", main=False)
def os_market_maker(iss):
    meta = os_market_maker._meta
    years = policy.value("market_making_years")
    if years is None:
        return make(meta, "INFO", "Compulsory market making ends, from a date SEBI will set in a separate circular.")
    maker = (iss.intermediaries.get("marketMaker") or {}).get("name")
    if says(maker):
        return make(meta, "GREEN", f"Market maker appointed: {maker} (compulsory for at least {years:g} years).")
    return make(meta, "NEEDS_INPUT", f"No market maker is on record yet. One is compulsory for an SME issue, for at least {years:g} "
                "years after listing.", ["intermediaries.marketMaker"])


@rule("OS-06", "OFFER_STRUCTURE", "Rule 19(2)(b), Securities Contracts (Regulation) Rules", "Least that must be offered to the public",
      ref=SCRR + "Rule 19(2)(b)", main=False)
def os_public_offer(iss):
    meta = os_public_offer._meta
    need = policy.share("public_offer_share")
    total = iss.capital.get("sharesOutstanding")
    fresh, sellers, _ = _offer(iss)
    new, _ = iss.new_shares()
    if new is None or not total or any(s.get("shares") is None for s in sellers):
        return make(meta, "NEEDS_INPUT", f"At least {need:.0%} of the shares that will exist after the issue must be offered to the "
                    "public. Shares outstanding and the number of shares on offer are needed to test this.",
                    [at for at, open_ in (("capitalStructure.sharesOutstanding", not total), ("offer.components.freshIssue.shares", new is None),
                                          ("offer.components.offerForSale", any(s.get("shares") is None for s in sellers))) if open_])
    offered = (new or 0) + sum(s["shares"] for s in sellers)
    if not offered:
        return make(meta, "NEEDS_INPUT", "No shares are on offer yet.", ["offer.components"])
    after = total + (new or 0)
    kept = (iss.offer.get("reservations") or {}).get("marketMakerPortionShares") or 0
    gross, net = offered / after, (offered - kept) / after
    said = f"The offer is {gross:.2%} of the shares after the issue"
    if gross < need:
        short = (need * after - offered) / (1 - need) if new else need * after - offered
        return make(meta, "RED", f"{said}; at least {need:.0%} must be offered. About {fmt_shares(round(short + 0.5))} more shares are "
                                 "needed.", ["offer.components"])
    if net < need:
        return make(meta, "AMBER", f"{said}, but {net:.2%} once the market maker's portion is set aside. Exchanges look at the net "
                                   f"offer, which should also reach {need:.0%}.", ["offer.components", "offer.reservations.marketMakerPortionShares"])
    return make(meta, "GREEN", f"{said}" + (f", {net:.2%} without the market maker's portion" if kept else "")
                + f" (at least {need:.0%} needed).")


@rule("OS-07", "OFFER_STRUCTURE", "Reg 268(1) and 267(2) ICDR", "Enough room for the minimum number of allottees",
      ref=[ICDR + "Reg 268(1)", ICDR + "Reg 267(2)"], main=False)
def os_min_allottees(iss):
    meta = os_min_allottees._meta
    size, missing = iss.issue_size()
    need, smallest = int(policy.value("min_allottees")), policy.mn("min_application")
    if not size:
        return make(meta, "NEEDS_INPUT", f"Issue size is not on record, so it could not be tested whether the offer can reach {need} "
                    "allottees.", ["offer.components"])
    # Allotment happens after the issue, but an issue can be too small to ever reach the minimum. That much
    # is testable now, and cannot be fixed after filing.
    room = size / smallest
    each = f"at ₹{smallest * 10:g} lakh each"
    if missing and room < need * 2:
        return make(meta, "NEEDS_INPUT", f"Enter {listed(missing.values())}, so that it can be tested whether the issue has room for {need} allottees.", list(missing))
    if room < need:
        return make(meta, "RED", f"An issue of {money(size)} has room for at most {room:.0f} applicants {each}, so the minimum of "
                                 f"{need} allottees cannot be met. Increase the issue size.", ["offer.components"])
    if room < need * 2:
        return make(meta, "AMBER", f"An issue of {money(size)} has room for at most {room:.0f} applicants {each}, against a minimum of "
                                   f"{need}. The margin is thin: a few larger bids could leave too few allottees.", ["offer.components"])
    return make(meta, "GREEN", f"An issue of {money(size)} has room for up to {room:.0f} applicants {each}, comfortably above the "
                               f"minimum of {need} allottees.")


def _obj_text(obj: dict) -> str:
    return " ".join(str(obj.get(k) or "") for k in ("particulars", "briefDescription", "detail")).lower()


def is_unidentified_acquisition(obj: dict) -> bool:
    return obj.get("kind") == "inorganic_growth" and any(
        phrase in _obj_text(obj) for phrase in ("unidentified", "to be identified", "not identified"))


@rule("OS-17", "OFFER_STRUCTURE", "Reg 230(3) ICDR", "Limit on acquisitions not yet identified", ref=ICDR + "Reg 230(3)",
      main=("Reg 7(3) ICDR", ICDR + "Reg 7(3)"))
def os_gcp_plus_unidentified(iss):
    meta = os_gcp_plus_unidentified._meta
    items = _objects(iss)
    vague = [o for o in items if is_unidentified_acquisition(o)]
    alone, both = policy.share("unidentified_share"), policy.share("gcp_and_unidentified_share")
    if not items:
        return None                         # CP-01 asks for them
    if not vague:
        return make(meta, "INFO", "Every acquisition or investment object names its target, so only the limit on general corporate "
                                  f"purposes applies. If a target is left open, a {alone:.0%} limit on that object and a {both:.0%} "
                                  "limit on the two together come into play.")
    fresh, _, _ = _offer(iss)
    if fresh is None:
        return make(meta, "NEEDS_INPUT", "The size of the fresh issue is not on record, so the limits on unidentified acquisitions "
                    "could not be tested.", ["offer.components.freshIssue.amountMn"])
    open_ = ", ".join(o.get("particulars") or "one object" for o in vague)
    general = [o for o in items if o.get("kind") == "general_corporate"]
    a, b = [o.get("amountMn") for o in vague], [o.get("amountMn") for o in general]
    limits = (f"{money(alone * fresh)} for the acquisition ({alone:.0%} of the amount raised) and {money(both * fresh)} together with "
              f"general corporate purposes ({both:.0%})")
    unknown, a, b = None in a or None in b, [x or 0 for x in a], [x or 0 for x in b]
    over, at = [], ["objects.items[*].amountMn"]
    if sum(a) > alone * fresh + 1e-9:
        over.append(f"the acquisition alone is {money(sum(a))}")
    if sum(a) + sum(b) > both * fresh + 1e-9:
        over.append(f"with general corporate purposes it is {money(sum(a) + sum(b))}")
    if over:
        return make(meta, "RED", f"The target is not identified for {open_}, and {' and '.join(over)}. The limits are {limits}. Naming "
                                 "the target, with details, removes them.", at)
    if unknown:
        return make(meta, "AMBER", f"The target is not identified for {open_}, and not every amount is fixed. The limits are {limits}.", at)
    return make(meta, "GREEN", f"Unidentified acquisitions of {money(sum(a))}, or {money(sum(a) + sum(b))} with general corporate "
                               f"purposes, are within the limits: {limits}.")


@rule("OS-18", "OFFER_STRUCTURE", "Reg 262(1) and (5) ICDR", "Monitoring agency",
      ref=[ICDR + "Reg 262(1)", ICDR + "Reg 262(5)"], main=("Reg 41(1) ICDR", ICDR + "Reg 41(1)"))
def os_monitoring_agency(iss):
    meta = os_monitoring_agency._meta
    fresh, _, _ = _offer(iss)
    appointed = iss.objects.get("monitoringAgencyRequired")
    if fresh is None:
        return make(meta, "NEEDS_INPUT", "The size of the fresh issue is not on record, so it could not be tested whether a "
                    "monitoring agency is needed.", ["offer.components.freshIssue.amountMn"])
    limit = policy.mn("monitoring_threshold" if iss.is_sme else "main_monitoring_threshold")
    if fresh > limit:
        why = f"A fresh issue of {money(fresh)} is above {money(limit)}" if limit else "Every issue needs one whatever its size"
        if appointed is None:
            return make(meta, "NEEDS_INPUT", f"{why}, so a credit rating agency must monitor how the money is used. Say whether one is being appointed.",
                        ["objects.monitoringAgencyRequired"])
        if not appointed:
            return make(meta, "RED", f"{why}, so a credit rating agency must monitor how the money is used, and none is on record.",
                        ["objects.monitoringAgencyRequired"])
        return make(meta, "GREEN", f"{why}, and a monitoring agency is recorded as required.")
    if appointed:
        return make(meta, "GREEN", f"A fresh issue of {money(fresh)} is within {money(limit)}, so a monitoring agency is optional. One is "
                                   "being appointed.")
    return make(meta, "INFO", f"A fresh issue of {money(fresh)} is within {money(limit)}, so no monitoring agency is needed." + (
        " Instead the statutory auditor certifies the use of the money with every quarterly result until it is all spent." if iss.is_sme else ""))


@rule("OS-19", "OFFER_STRUCTURE", "Reg 262(6) ICDR", "Auditor's certificate on working capital", ref=ICDR + "Reg 262(6)", main=False)
def os_working_capital_certificate(iss):
    meta = os_working_capital_certificate._meta
    amounts = [o.get("amountMn") for o in (iss.objects.get("items") or []) if o.get("kind") == "working_capital"]
    limit = policy.mn("working_capital_certificate")
    if not amounts or None in amounts or sum(amounts) <= limit:
        return None
    return make(meta, "INFO", f"{money(sum(amounts))} is for working capital, above {money(limit)}. After listing, the statutory auditor "
                              "must certify its use with every quarterly result, in the format used in the offer document. Agree this "
                              "with the auditor now.")


@rule("OS-20", "OFFER_STRUCTURE", "Reg 230(1)(e) ICDR", "Money for the project beyond the issue", ref=ICDR + "Reg 230(1)(e)",
      main=("Reg 7(1)(e) ICDR", ICDR + "Reg 7(1)(e)"))
def os_firm_finance(iss):
    meta = os_firm_finance._meta
    # "project" is every object money is raised for (Explanation to Reg 230 and to Reg 7); general purposes are no project
    if iss.no_new_shares or not any(says(o) and o.get("kind") != "general_corporate" for o in iss.uses_of_proceeds()):
        return None
    need = policy.share("firm_finance_share")
    other, firm = iss.objects.get("otherFinanceMn"), iss.objects.get("firmlyArrangedMn")
    if other is None:
        return make(meta, "NEEDS_INPUT", "Say how much money your plans need from anywhere other than this issue and the company's own accruals, such as "
                    f"a bank loan, or 0 if none. If they need any, {need:.0%} of it must be firmly arranged before filing.",
                    ["objects.otherFinanceMn"])
    if not other:
        return make(meta, "GREEN", "Your plans are paid for entirely from the issue and internal accruals, so no outside finance has to be arranged first.")
    if firm is None:
        return make(meta, "NEEDS_INPUT", f"Your plans need {money(other)} from other sources. State how much is firmly arranged; at "
                    f"least {money(need * other)} ({need:.0%}) must be.", ["objects.firmlyArrangedMn"])
    return make(meta, "GREEN" if firm >= need * other else "RED",
                f"{money(firm)} of the {money(other)} needed from other sources is firmly arranged ({firm / other:.0%}; at least "
                f"{need:.0%} needed).", ["objects.firmlyArrangedMn", "objects.otherFinanceMn"])


@rule("OS-21", "OFFER_STRUCTURE", "Reg 250(2) and (3) ICDR", "Price band", ref=[ICDR + "Reg 250(2)", ICDR + "Reg 250(3)"],
      main=("Reg 29(2) and (3) ICDR", [ICDR + "Reg 29(2)", ICDR + "Reg 29(3)"]))
def os_price_band(iss):
    meta = os_price_band._meta
    low, high = iss.price_range()
    face = iss.offer.get("faceValue")
    if not low:
        return None
    if face and low < face:
        return make(meta, "RED", f"The price of ₹{low:g} is below the face value of ₹{face:g}.", ["offer.priceBand"])
    top = policy.share("price_band_cap")
    if high and high > low * top + 1e-9:
        return make(meta, "RED", f"The band runs from ₹{low:g} to ₹{high:g}, {high / low:.0%} of the floor. The top may be at most "
                                 f"{top:.0%} of the floor, ₹{low * top:g}.", ["offer.priceBand.cap"])
    return make(meta, "GREEN", f"The band of ₹{low:g} to ₹{high or low:g} is within {top:.0%} of the floor and not below face value.")


# =============================================================== COMPLETENESS

@rule("CP-04", "COMPLETENESS", "Reg 261(4) ICDR", "Market maker's portion", ref=ICDR + "Reg 261(4)", main=False)
def cp_mm_portion(iss):
    if policy.value("market_making_years") is None:
        return None
    meta = cp_mm_portion._meta
    need = policy.share("market_maker_inventory_share")
    kept = (iss.offer.get("reservations") or {}).get("marketMakerPortionShares")
    if not kept:
        return make(meta, "AMBER", f"The market maker's portion is not set yet. By practice it is at least {need:.0%} of the issue.",
                    ["offer.reservations.marketMakerPortionShares"])
    new, sold, at = iss.new_shares()[0], [s.get("shares") for s in _offer(iss)[1]], ["offer.reservations.marketMakerPortionShares"]
    offered = (new or 0) + sum(s or 0 for s in sold)
    if new is None or None in sold or not offered:
        return make(meta, "AMBER", f"The market maker's portion is {fmt_shares(kept)} shares. Once the number of shares on offer is fixed, check that this is at "
                                   f"least {need:.0%} of them, as is the practice.", at)
    return make(meta, "GREEN" if kept >= need * offered - 1 else "AMBER",
                f"The market maker's portion is {fmt_shares(kept)} shares, {kept / offered:.2%} of the issue (at least {need:.0%} by practice).", at)


@rule("CP-06", "COMPLETENESS", "Reg 245(5) ICDR", "Accounts recent enough when the issue opens", ref=ICDR + "Reg 245(5)",
      main=("Reg 24(5) ICDR", ICDR + "Reg 24(5)"))
def cp_accounts_age(iss):
    meta = cp_accounts_age._meta
    end = iss.latest_period().get("endDate")
    if not end:
        return None
    last = dt.date.fromisoformat(end)
    limit, draft = _add_months(last, int(policy.value("financials_age_months"))), _draft(iss)
    said = f"The latest accounts are to {last:%d %B %Y}, so the issue must open by {limit:%d %B %Y}"
    if (draft or clock.today()) > limit:
        return make(meta, "AMBER", f"{said}, which {f'is before the draft date of {draft:%d %B %Y}' if draft else 'has passed'}. Audited accounts to a later "
                                   "date are needed before the final offer document.", ["financials.periods"])
    comments = policy.value("comment_days")
    if draft and (limit - draft).days < comments + 45:
        return make(meta, "AMBER", f"{said}. That is {(limit - draft).days} days after the draft date, and public comments alone take "
                                   f"{comments:g}. Plan for a further audited period.", ["financials.periods"])
    return make(meta, "GREEN", f"{said}.")


@rule("CP-07", "COMPLETENESS", "Reg 247(2) ICDR", "Newspaper announcement in three languages", ref=ICDR + "Reg 247(2)",
      main=("Reg 26(2) ICDR", ICDR + "Reg 26(2)"))
def cp_announcement(iss):
    meta = cp_announcement._meta
    office = iss.identity.get("registeredOffice") or {}
    state = office.get("state")
    days = policy.value("announcement_days")
    if not state:
        return make(meta, "NEEDS_INPUT", f"Within {days:g} working days of filing, the draft must be announced in an English, a Hindi and "
                    "a regional-language newspaper. The state of the registered office decides the third language.",
                    ["identity.registeredOffice.state"])
    language = regional_language(state)
    third = f"a {language} paper read in {office.get('city') or state}" if language else f"a regional-language paper read in {state}"
    if language == "Hindi":
        third += " (Hindi is also the regional language there, so check with the lead manager whether one paper can serve as both)"
    return make(meta, "INFO", f"Within {days:g} working days of filing, announce the draft in an English national daily, a Hindi national "
                              f"daily and {third}. Drafts of all three can be generated with the documents.")


@rule("CP-08", "COMPLETENESS", "Reg 244(8) ICDR", "Compliance officer qualified as a company secretary", ref=ICDR + "Reg 244(8)",
      main=("Reg 23(8) ICDR", ICDR + "Reg 23(8)"))
def cp_compliance_officer(iss):
    meta = cp_compliance_officer._meta
    officer = iss.identity.get("complianceOfficer") or {}
    if not officer.get("name"):
        return None                         # asked for with the other company particulars (CP-05)
    if officer.get("membershipNumber"):
        return make(meta, "GREEN", f"{officer['name']} holds ICSI membership {officer['membershipNumber']}.")
    return make(meta, "NEEDS_INPUT", f"Record {officer['name']}'s ICSI membership number. The compliance officer must be qualified as a "
                "company secretary.", ["identity.complianceOfficer.membershipNumber"])
