"""What the documents still print as [●] although somebody could fill it in today.

Three kinds of blanks are left alone here: what is known only once the price and the dates of the issue are fixed, what the
program works out from other answers, and what another check already asks for because a limit hangs on it. Everything else
stands in this file, so that no document has a blank nobody is asked about. ``tests/test_missing.py`` takes every value of
three companies away, one by one, and holds this file and the documents together.
"""
from __future__ import annotations

import re
from typing import Callable, Iterator, NamedTuple

from . import entries
from .entries import listed, named, says
from .model import Issuer, fmt_date_long

_CONTACT = {"contactPerson": "a contact person", "email": "an e-mail address", "telephone": "a telephone number", "website": "a website"}
_REGISTERED = _CONTACT | {"sebiRegistrationNo": "a SEBI registration number"}
_MONTH = {"employeesRegistered": "the number of employees", "amountDepositedRs": "the amount paid in", "delayInDays": "the delay in days (0 if none)"}

#: What the documents print of an entry besides what it says nothing without (that stands in ``entries.KEYS``).
ALSO: dict[str, dict[str, str]] = {
    "identity.formerNames": {"changedOn": "the day of the change"},
    "business.verticals": {"description": "a description"},
    "business.epfEsicDetails.epfMonthlyData": _MONTH,
    "business.epfEsicDetails.esicMonthlyData": _MONTH,
    "financials.kpis": {"unit": "a unit", "kind": "a word on whether it is an operational or a financial figure"},
    "financials.relatedParty.transactions": {"relationship": "a word on how the party is related to you"},
    "financials.contingentLiabilities": {},
    "capitalStructure.shareCapitalHistory": {"nature": "a word on what kind of allotment it was", "considerationKind": "a word on whether it was paid for in cash"},
    "capitalStructure.holders": {},
    "capitalStructure.pledgedShares": {"dateOfPledge": "a date", "status": "a word on whether the pledge still stands"},
    "people.directors": {"din": "a DIN", "dateOfBirth": "a date of birth", "address": "a home address", "occupation": "an occupation", "nationality": "a nationality",
                         "qualification": "the qualifications", "experience": "a short biography", "dateOfAppointment": "the day of appointment"},
    "people.promoters": {},
    "people.committees": {"members": "its members"},
    "people.committees[].members": {"role": "a role on the committee"},
    "people.subsidiaries": {"holdingPct": "the percentage you hold"},
    "objects.items": {},
    "objects.issueExpenses": {"amountMn": "an amount"},
    "legal.litigation": {},
    "legal.litigationDetails": {"parties": "the names of the parties", "status": "a word on where the case stands", "amountMn": "the amount involved (or that it cannot be quantified)"},
    "legal.governmentApprovals": {"authority": "the authority"},
    "industry.peerCompanies": {},
    "intermediaries.leadManagers": _REGISTERED,
    "intermediaries.bankers": _CONTACT,
}

#: What the question is about, in the reader's words, in the order the questions are put. The longest beginning that fits the
#: path counts. Each stands for one task of the worklist, so that a question goes to the one who can answer it.
TOPICS: tuple[tuple[str, str], ...] = (
    ("identity", "Your company"), ("identity.complianceOfficer", "Compliance officer"), ("identity.priorEntityType", "How the company began"),
    ("offer.documentDates", "Approval of the issue"), ("offer", "The issue"),
    ("business", "Your business"), ("business.epfEsicDetails", "Provident fund and state insurance"),
    ("people.directors", "Directors"), ("people.committees", "Board committees"), ("people", "Key managers"), ("people.promoters", "Promoters"),
    ("people.groupCompanies", "Subsidiaries and group companies"), ("people.subsidiaries", "Subsidiaries and group companies"),
    ("capitalStructure", "Share capital"), ("capitalStructure.shareCapitalHistory", "Earlier allotments"), ("capitalStructure.holders", "What promoters and sellers paid"),
    ("capitalStructure.periodWaca", "Prices paid for shares"), ("capitalStructure.pledgedShares", "Pledged shares"),
    ("objects", "Use of the money"),
    ("financials.periods", "Accounts"), ("financials", "Notes on the accounts"), ("financials.kpis", "Performance indicators"), ("financials.relatedParty", "Related parties"),
    ("legal", "Legal matters"), ("legal.litigation", "Court cases"), ("legal.litigationDetails", "Court cases"), ("legal.governmentApprovals", "Approvals"),
    ("legal.articlesProvisions", "Articles of Association"),
    ("industry", "Your market"), ("intermediaries", "Advisers"), ("intermediaries.statutoryAuditor", "Your auditors"), ("intermediaries.certifyingCA", "Your auditors"),
)

_CASES = {"criminal": "criminal cases", "tax": "tax cases", "statutory_regulatory": "cases of authorities", "sebi_exchange_disciplinary_5yr": "disciplinary actions",
          "material_civil": "civil cases"}
_WHOSE = {"company": "the company", "kmp": "the key managers", "senior_management": "the senior managers", "group_companies": "the group companies"}
_CFO = re.compile(r"chief financial officer|\bcfo\b", re.I)


class Blank(NamedTuple):
    path: str           # people.directors[0].dateOfBirth
    what: str           # "a date of birth"; for the company itself a whole request: "enter the authorised share capital"
    who: str = ""       # the entry that needs it: "Ravi Shah"
    places: tuple[str, ...] = ()    # where one request is answered in several places


def kind_of_case(category: str, direction: str, whose: str) -> str:
    """For the reader: "criminal cases against the company"."""
    return f"{_CASES.get(category, 'cases')} {direction} {_WHOSE.get(whose, 'the ' + whose.replace('_', ' '))}"


def _some(names: list[str], most: int) -> str:
    return listed(names[:most] + ([f"{len(names) - most} more"] if len(names) > most else []))


def _lacks(entry: dict, **words: str) -> dict[str, str]:
    return {k: w for k, w in words.items() if not says(entry.get(k))}


def _name(period: dict) -> str:
    return period.get("shortLabel") or period["periodId"]


def _gaps(iss: Issuer, values: dict | None, periods: list[dict] | None = None) -> str:
    """The periods without a value, by name; empty when there are none."""
    names = [_name(p) for p in (iss.periods() if periods is None else periods) if (values or {}).get(p["periodId"]) in (None, "")]
    return listed(names) if names else ""


# ---------------------------------------------------------------- entries of lists: what depends on their other answers

def _allotment(iss: Issuer, h: dict) -> dict[str, str]:
    out = {} if h.get("considerationKind") in ("bonus", "other_than_cash") else _lacks(h, issuePrice="the price per share")
    split = any(a.get("kind") == "split" for a in iss.capital.get("corporateActions") or [])
    return out | (_lacks(h, faceValue="the face value a share had then") if split else {})


def _holder(iss: Issuer, h: dict) -> dict[str, str]:
    if h.get("category") != "promoter" and not h.get("isSellingShareholder"):
        return {}
    out = _lacks(h, waca="the average price paid per share (“Nil” if they were free)", sharesAcquiredLast1Yr="the number of shares bought in the last year (0 if none)")
    return out | (_lacks(h, wacaLast1Yr="the average price of the shares bought in the last year") if h.get("sharesAcquiredLast1Yr") else {})


def _director(iss: Issuer, d: dict) -> dict[str, str]:
    out, others = {}, d.get("otherDirectorships")
    if not d.get("termExpiry") and not d.get("retiresByRotation"):
        out["termExpiry"] = "the end of the term (or that the director retires by rotation)"
    if others is None or others and not says(others):
        out["otherDirectorships"] = "the other directorships (or that there are none)"
    if gaps := _gaps(iss, d.get("remunerationByPeriod"), [p for p in iss.periods() if iss.served(d, p)]):
        out["remunerationByPeriod"] = f"the pay in {gaps} (0 if none)"
    return out


def _promoter(iss: Issuer, p: dict) -> dict[str, str]:
    if says(p.get("bio")):
        return {}
    if p.get("kind") in ("body_corporate", "llp"):
        detail = _lacks(p.get("corporateDetail") or {}, incorporationDate="the day it was incorporated", registeredOffice="its registered office", businessDescription="a word on what it does")
        return {f"corporateDetail.{k}": w for k, w in detail.items()}
    return _lacks(p, qualifications="the qualifications", experienceYears="the years of experience", experienceDomain="the field of that experience")


def _object(iss: Issuer, o: dict) -> dict[str, str]:
    if iss.no_new_shares or o.get("kind") == "issue_expenses":
        return {}                                       # not among the uses of the net proceeds
    out = _lacks(o, briefDescription="a short description")
    # OS-13 asks for the amounts as soon as the size of the fresh issue is known
    return out | (_lacks(o, amountMn="an amount") if not iss.amount_of(iss.fresh) and o.get("kind") != "general_corporate" else {})


def _case_line(iss: Issuer, r: dict) -> dict[str, str]:
    return {} if r.get("count") in (None, 0, "Nil", "NA") else _lacks(r, amountMn="the amount involved (or that it cannot be quantified)")


def _approval(iss: Issuer, a: dict) -> dict[str, str]:
    if a.get("status") in (None, "applied", "not_yet_applied"):
        return {}                                       # there is no number and no date before it is granted
    out = _lacks(a, registrationNumber="the registration number", issuedOn="the day of issue")
    return out if "validUntil" in a else out | {"validUntil": "the day it ends (or that it has no end)"}


def _peer(iss: Issuer, p: dict) -> dict[str, str]:
    out = _lacks(p, faceValue="the face value of a share", basicEps="the basic EPS", dilutedEps="the diluted EPS", ronwPct="the return on net worth",
                 navPerShare="the net asset value per share", revenueMn="the revenue")
    # a company that makes a loss has no P/E ratio
    return out | (_lacks(p, peRatio="the P/E ratio") if p.get("basicEps") is None or p["basicEps"] > 0 else {})


def _by_period(what: str) -> Callable[[Issuer, dict], dict[str, str]]:
    return lambda iss, e: {"byPeriod": f"{what} for {gaps}"} if (gaps := _gaps(iss, e.get("byPeriod"))) else {}


_DEPENDS: dict[str, Callable[[Issuer, dict], dict[str, str]]] = {
    "capitalStructure.shareCapitalHistory": _allotment, "capitalStructure.holders": _holder, "people.directors": _director, "people.promoters": _promoter,
    "objects.items": _object, "legal.litigation": _case_line, "legal.governmentApprovals": _approval, "industry.peerCompanies": _peer,
    "financials.kpis": _by_period("a value"), "financials.relatedParty.transactions": _by_period("an amount (0 if none)"),
    "financials.contingentLiabilities": _by_period("an amount (0 if none)"),
}


def _who(path: str, e: dict, i: int) -> str:
    """How the entry is called in a sentence."""
    if path == "capitalStructure.shareCapitalHistory" and e.get("date"):
        return f"the allotment of {fmt_date_long(e['date'])}"
    if path == "legal.litigation" and e.get("category") and e.get("entityClass"):
        return f"the {kind_of_case(e['category'], e.get('direction') or 'against', e['entityClass'])}"
    if path == "legal.litigationDetails" and says(e.get("caseNumber")):
        return str(e["caseNumber"])
    if path.endswith("MonthlyData") and says(e.get("month")):
        return str(e["month"])
    if path == "industry.marketFacts":
        return ""
    return entries.called(path, e, i)


def _of_entries(iss: Issuer) -> Iterator[Blank]:
    for path, fields in ALSO.items():
        more = _DEPENDS.get(path)
        for where, some in entries.lists(iss.d, path):
            for i, e in enumerate(some):
                if not isinstance(e, dict) or not says(e):
                    continue                            # an empty entry: CP-09 asks to fill it in or to remove it
                for k, what in (_lacks(e, **fields) | (more(iss, e) if more else {})).items():
                    yield Blank(f"{where}[{i}].{k}", what, _who(path, e, i))


# ---------------------------------------------------------------- the company itself

def _identity(iss: Issuer) -> Iterator[Blank]:
    idn, officer = iss.identity, iss.officer
    if idn.get("formerNames") is None:
        yield Blank("identity.formerNames", "say whether the company ever had another name, and which")
    for k, word in (("email", "e-mail address"), ("telephone", "telephone number")):
        if not says(officer.get(k)):
            yield Blank(f"identity.complianceOfficer.{k}", f"enter the {word} of the compliance officer, or of the company")
    office = idn.get("corporateOffice") or {}
    if says(office):
        missing = _lacks(office, line1="street", city="city") | ({} if office.get("state") or office.get("pincode") else {"state": "state"})
        for k, word in missing.items():
            yield Blank(f"identity.corporateOffice.{k}", f"enter the {word} of the corporate office")


def _offer(iss: Issuer) -> Iterator[Blank]:
    dates = iss.offer.get("documentDates") or {}
    if not dates.get("boardApprovalDate"):
        yield Blank("offer.documentDates.boardApprovalDate", "enter the day on which the board approved the issue")
    if not dates.get("shareholderApprovalDate"):
        yield Blank("offer.documentDates.shareholderApprovalDate", "enter the day on which the shareholders approved it by special resolution")
    if iss.offer.get("platform") in ("BOTH_SME", "MAINBOARD") and not iss.offer.get("designatedStockExchange"):
        yield Blank("offer.designatedStockExchange", "choose which of the two exchanges is the designated one")
    if iss.no_new_shares and iss.sellers == []:
        yield Blank("offer.components.freshIssue.amountMn", "enter how much the company raises, or who sells shares: so far nothing is on offer")
    if not iss.is_sme:                                  # limits hang on these answers for an SME, so EL-04 and EL-10 ask
        sellers = (iss.offer.get("components") or {}).get("offerForSale")
        if sellers is None:
            yield Blank("offer.components.offerForSale", "say whether anybody sells existing shares in this issue, and who, or that nobody does")
        for i, s in enumerate(sellers or []):
            if s.get("sellerName") and s.get("shares") is None:
                yield Blank(f"offer.components.offerForSale[{i}].shares", f"enter how many shares {s['sellerName']} sells")
        before = iss.identity.get("priorEntityType")
        if not before:
            yield Blank("identity.priorEntityType", "say whether the company was converted from a proprietorship, partnership or LLP")
        elif before != "none" and not iss.identity.get("conversionFromPriorEntityDate"):
            yield Blank("identity.conversionFromPriorEntityDate", "enter the day on which it became a company")


def _business(iss: Issuer) -> Iterator[Blank]:
    b, periods = iss.business, iss.periods()
    lines = b.get("verticals") or []
    single = (b.get("segmentReporting") or {}).get("single")
    if single is None:
        yield Blank("business.segmentReporting.single", "say whether the accounts treat the business as one segment")
    elif not single and not (len(lines) > 1 and any(v.get("revenueByPeriod") for v in lines)):
        yield Blank("business.verticals", "enter each segment as a line of business, with its revenue")
    if not says(b.get("industriesServed")) and not says(b.get("customerClasses")):
        yield Blank("business.industriesServed", "describe whom you sell to")
    where = b.get("geographies") or {}
    if not says(where.get("narrative")) and not where.get("statesCount") and not where.get("utCount") and not named(iss.d, "business.geographies.topStatesByRevenue"):
        yield Blank("business.geographies", "say in how many states you sell, and which matter most")
    if (b.get("customerConcentration") or {}).get("applicable") is not False:
        gaps = [_name(p) for p in periods if any(iss.concentration(p).get(k) is None for k in ("top5AmountMn", "top5Pct", "top10AmountMn", "top10Pct"))]
        if gaps:
            yield Blank("business.customerConcentration.byPeriod", f"enter the revenue from your five and your ten largest customers in {listed(gaps)}")
    if periods and _gaps(iss, b.get("employees"), periods[:1]):
        yield Blank("business.employees", f"enter the number of employees at the end of {_name(periods[0])}")
    abroad = (b.get("exports") or {}).get("byPeriod") or {}
    for path, values, what in (
            ("business.exports.byPeriod", {k: 0 for k, v in abroad.items() if says(v) and None not in (v.get("domesticMn"), v.get("exportMn"))} if says(abroad) else None,
             "the sales in India and abroad"),
            ("business.supplierConcentration.top10PctByPeriod", (b.get("supplierConcentration") or {}).get("top10PctByPeriod"), "the share of the ten largest suppliers"),
            ("business.orderBook", b.get("orderBook"), "the order book")):
        if (says(values) or values == {}) and (gaps := _gaps(iss, values)):
            yield Blank(path, f"enter {what} for {gaps}{' too' if says(values) else ''}")
    if iss.is_sme:
        dues = b.get("epfEsicDetails") or {}
        for short, name in (("epf", "provident fund (EPF)"), ("esic", "state insurance (ESIC)")):
            if not dues.get(f"{short}MonthlyData") and dues.get(f"{short}Registered") is not False:
                yield Blank(f"business.epfEsicDetails.{short}MonthlyData", f"enter what was paid to the {name} month by month, or that the company is not registered there")


def _people(iss: Issuer) -> Iterator[Blank]:
    p, companies = iss.people, iss.people.get("groupCompanies")
    if p.get("subsidiaries") is None:
        yield Blank("people.subsidiaries", "say whether the company has subsidiaries, and which")
    if companies is None:
        yield Blank("people.groupCompanies", "say whether there are group companies, and which")
    if not named(iss.d, "people.committees"):
        yield Blank("people.committees", "enter the committees of the board with their members")
    managers = named(iss.d, "people.kmp")
    if not managers:
        yield Blank("people.kmp", "name the key managers: the managing director or chief executive, the chief financial officer and the company secretary")
    elif not any(_CFO.search(str(m.get("designation") or "")) for m in managers):
        yield Blank("people.kmp", "name the chief financial officer, who has to sign the document")


def _capital(iss: Issuer) -> Iterator[Blank]:
    cap = iss.capital
    if cap.get("authorizedCapitalMn") is None:
        yield Blank("capitalStructure.authorizedCapitalMn", "enter the authorised share capital")
    if cap.get("securitiesPremiumMn") is None:
        yield Blank("capitalStructure.securitiesPremiumMn", "enter the balance of the securities premium account (0 if there is none)")
    steps = iss.allotments()
    if any(s.get("cumulativeShares") is None for s in steps) and all(s.get("shares") is not None for s in steps):
        yield Blank("capitalStructure.shareCapitalHistory[*].cumulativeShares",
                    "shares were split or bought back in between, so enter how many shares there were after each later allotment")
    prices = cap.get("periodWaca") or {}
    if says(prices):                                    # CP-01 asks while there is nothing at all
        for key, when in (("last1Yr", "the last year"), ("last18Mo", "the last eighteen months"), ("last3Yr", "the last three years")):
            row = prices.get(key) or {}
            missing = _lacks(row, waca="the average price") | ({} if isinstance(row.get("waca"), str) else _lacks(row, rangeLow="the lowest price", rangeHigh="the highest price"))
            for k, what in missing.items():
                yield Blank(f"capitalStructure.periodWaca.{key}.{k}", what, f"the table on shares bought in {when}")


def _objects(iss: Issuer) -> Iterator[Blank]:
    o = iss.objects
    if not iss.no_new_shares:
        if "appraisedBy" not in o:
            yield Blank("objects.appraisedBy", "say whether a bank or another independent agency has appraised the plans")
        if "bridgeFinancing" not in o:
            yield Blank("objects.bridgeFinancing", "say whether you have borrowed in advance against the money from the issue")
    if not named(iss.d, "objects.issueExpenses"):
        yield Blank("objects.issueExpenses", "enter what the issue will cost, item by item")
    fees = o.get("merchantBankerFees") or {}
    for k, what in _lacks(fees, fixedFeeMn="fixed fee", successFeeMn="success fee", otherFeeMn="other fees").items():
        yield Blank(f"objects.merchantBankerFees.{k}", f"enter the {what} of the lead manager (0 if none)")


def _accounts(iss: Issuer) -> Iterator[Blank]:
    f, periods = iss.financials, iss.periods()
    for p in periods:
        d = iss.derived(p)
        out = _lacks(p, equityShareCapitalMn="the share capital", netWorthMn="the net worth", revenueFromOperationsMn="the revenue from operations", patMn="the profit after tax",
                     totalBorrowingsMn="the borrowings (0 if none)", cashFlowOperatingMn="the cash flow from operations", cashFlowInvestingMn="the cash flow from investing",
                     cashFlowFinancingMn="the cash flow from financing")
        if d["ebitdaMn"] is None:
            out |= _lacks(p, pbtMn="the profit before tax", financeCostsMn="the finance costs (0 if none)", depreciationAmortisationMn="the depreciation (0 if none)",
                          otherIncomeMn="the other income (0 if none)")
        if d["basicEps"] is None:
            out |= _lacks(p, weightedAvgShares="the weighted average number of shares")
        elif d["dilutedEps"] is None:                   # shares may still come out of options or convertible securities
            out |= _lacks(p, dilutedEps="the diluted earnings per share")
        if d["navPerShare"] is None:
            out |= _lacks(p, sharesOutstandingEnd="the number of shares at the end")
        for k, what in out.items():
            yield Blank(f"financials.periods[{p['periodId']}].{k}", what, _name(p))
    if not f.get("basis"):
        yield Blank("financials.basis", "say whether the accounts are consolidated or of the company alone")
    if not f.get("gaap"):
        yield Blank("financials.gaap", "say whether the accounts follow Ind AS or Indian GAAP")
    remarks = f.get("auditorQualifications") or {}
    if not remarks.get("status"):
        yield Blank("financials.auditorQualifications.status", "say whether the auditor made remarks that the accounts have not been corrected for")
    elif remarks["status"] != "none" and not says(remarks.get("detail")):
        yield Blank("financials.auditorQualifications.detail", "describe the auditor's remarks")
    if not says(f.get("mdnaFactors")):
        yield Blank("financials.mdnaFactors", "name what your results depend on most, such as the price of a raw material")
    if "specialTaxBenefits" not in f:
        yield Blank("financials.specialTaxBenefits", "enter the special tax benefits your auditor certifies, or that there are none")
    if f.get("contingentLiabilities") is None and not any("contingent" in str(a.get("title", "")).lower() for a in f.get("annexures") or []):
        yield Blank("financials.contingentLiabilities", "list the contingent liabilities, or say that there are none")
    deals = f.get("relatedParty") or {}
    if deals.get("transactions") is None:
        yield Blank("financials.relatedParty.transactions", "list the transactions with related parties, or say that there were none")
    elif deals["transactions"]:
        for k, what in (("armsLengthConfirmed", "were at arm's length and in the ordinary course of business"), ("auditCommitteeApproved", "were approved by the audit committee")):
            if deals.get(k) is None:
                yield Blank(f"financials.relatedParty.{k}", f"say whether they {what}")
    if moved := _unexplained(iss):
        yield Blank("financials.mdnaNotes", f"give the reason why these changed from year to year: {_some(moved, 8)}",
                    places=tuple(f"financials.mdnaNotes[{line}]" for line in moved))
    statements = f.get("statements") or {}
    sheets = [(f"financials.statements.{k}", statements.get(k), name) for k, name in
              (("balanceSheet", "Statement of assets and liabilities"), ("profitAndLoss", "Statement of profit and loss"), ("cashFlow", "Statement of cash flows"))]
    if not any((s or {}).get("rows") for _, s, _ in sheets):
        yield Blank("financials.statements", "take over the full statements from the accounts you upload")
    for path, sheet, name in sheets + [(f"financials.annexures[{i}]", a, "Note") for i, a in enumerate(f.get("annexures") or [])]:
        rows = [r.get("values") or {} for r in (sheet or {}).get("rows") or []]
        n = sum(v.get(p["periodId"]) in (None, "") for v in rows if says(v) for p in periods)
        if n:
            yield Blank(path, f"{n} figure{'s' if n > 1 else ''} (0 or “–” if there is nothing to state)", f"“{sheet.get('title') or name}”")


def _unexplained(iss: Issuer) -> list[str]:
    """The lines whose movement from one year to the next the documents print without a reason."""
    reasons, years = iss.financials.get("mdnaNotes") or {}, iss.fiscals()
    lines = [(name, v) for name, v, own in iss.result_lines() if own] if iss.result_lines() else [
        ("Revenue from operations", {p["periodId"]: p.get("revenueFromOperationsMn") for p in years})]
    pairs = [(a["periodId"], b["periodId"]) for a, b in zip(years, years[1:])]
    return [name for name, v in lines if not says(reasons.get(name)) and any(None not in (v.get(a), v.get(b)) and v[a] != v[b] for a, b in pairs)]


def _legal(iss: Issuer) -> Iterator[Blank]:
    legal, companies = iss.legal, iss.people.get("groupCompanies")
    policy = legal.get("materialityPolicy") or {}
    if not says(policy.get("civilThresholdDescription")):
        yield Blank("legal.materialityPolicy.civilThresholdDescription", "enter from what amount on the board regards a civil case as material")
    if not policy.get("boardResolutionDate"):
        yield Blank("legal.materialityPolicy.boardResolutionDate", "enter the day on which the board decided on that policy")
    if "materialDevelopments" not in legal:
        yield Blank("legal.materialDevelopments", "describe what has changed for the company since the last balance sheet, or say that nothing material has")
    sure, marked = legal.get("groupCompanyLitigationStatement"), [c for c in companies or [] if c.get("hasMaterialLitigation")]
    if companies and not marked and sure is None and not all(c.get("hasMaterialLitigation") is False for c in companies):
        yield Blank("legal.groupCompanyLitigationStatement", "say whether a group company has a court case that could affect your company")
    elif companies and not marked and sure is False:
        yield Blank("people.groupCompanies[*].hasMaterialLitigation", "mark the group company that has a court case which could affect yours")
    if legal.get("keyRegulations") is None:
        yield Blank("legal.keyRegulations", "name the laws that apply especially to your trade, or say that there are none besides those every company follows")
    if not named(iss.d, "legal.articlesProvisions"):
        yield Blank("legal.articlesProvisions", "copy the main provisions from your Articles of Association")


def _advisers(iss: Issuer) -> Iterator[Blank]:
    parties = iss.intermediaries
    for key, fields in (("registrar", _REGISTERED), ("marketMaker", _REGISTERED if iss.is_sme else {}), ("legalCounsel", _CONTACT)):
        party = parties.get(key) or {}
        for k, what in (_lacks(party, **fields) if says(party) else {}).items():
            yield Blank(f"intermediaries.{key}.{k}", what, str(party.get("name") or f"the {entries.PARTIES[key][0]}"))
    if not says(parties.get("legalCounsel")):
        yield Blank("intermediaries.legalCounsel", "name the legal counsel to the issue")
    auditor, accountant = parties.get("statutoryAuditor") or {}, parties.get("certifyingCA") or {}
    if not says(auditor):
        yield Blank("intermediaries.statutoryAuditor.firmName", "name the statutory auditor")
    if not says(auditor.get("frn")):
        yield Blank("intermediaries.statutoryAuditor.frn", "enter the firm registration number of the statutory auditor")
    if not says(accountant):
        yield Blank("intermediaries.certifyingCA.firmName", "name the chartered accountant who certifies the prices paid for shares and the performance indicators")
    elif not any(c.get("date") for c in accountant.get("certificates") or []):
        yield Blank("intermediaries.certifyingCA.certificates", "enter the date of the accountant's certificate")


def _market(iss: Issuer) -> Iterator[Blank]:
    market = iss.industry
    if not says(market.get("reportProvider")):
        yield Blank("industry.reportProvider", "name the agency that wrote the industry report")
    if market.get("commissioned") is None:
        yield Blank("industry.commissioned", "say whether your company ordered and paid for the industry report")
    if market.get("peerCompanies") is None:
        yield Blank("industry.peerCompanies", "name the listed companies yours can be compared with, or say that there are none")


def blanks(iss: Issuer) -> Iterator[Blank]:
    yield from _of_entries(iss)
    for part in (_identity, _offer, _business, _people, _capital, _objects, _accounts, _legal, _advisers, _market):
        yield from part(iss)


def _topic(path: str) -> str:
    """The longest beginning in TOPICS that ends where a step of the path ends."""
    return max(((start, topic) for start, topic in TOPICS if path.startswith(start) and path[len(start):len(start) + 1] in ("", ".", "[")), key=lambda t: len(t[0]))[1]


def questions(iss: Issuer) -> list[tuple[str, list[str]]]:
    """One question per subject: what to say, in one piece, and the fields it fills."""
    topics: dict[str, list[Blank]] = {}
    for b in blanks(iss):
        topics.setdefault(_topic(b.path), []).append(b)
    out = []
    for topic in dict.fromkeys(t for _, t in TOPICS if t in topics):
        needs: dict[str, list[str]] = {}                # who -> what
        for b in topics[topic]:
            needs.setdefault(b.who, []).append(b.what)
        own = needs.pop("", [])
        alike: dict[tuple[str, ...], list[str]] = {}    # what -> everybody who lacks just that
        for who, what in needs.items():
            alike.setdefault(tuple(what), []).append(who)
        said = [f"{_some(who, 6)} {'need' if len(who) > 1 else 'needs'} {listed(what)}" for what, who in alike.items()]
        out.append((f"{topic}: {'; '.join(own + said[:10])}{f'; and {len(said) - 10} more' if len(said) > 10 else ''}.", [p for b in topics[topic] for p in b.places or (b.path,)]))
    return out
