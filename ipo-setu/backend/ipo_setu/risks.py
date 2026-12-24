"""The risks this company's own data shows, as Schedule VI wants them disclosed.

ICDR Schedule VI, Part A, item 5(G) lists subjects that "shall necessarily be disclosed wherever applicable". Many of
them can be read off the data: a loss, a negative cash flow, a few customers that carry the revenue, an approval still
awaited. ``applicable`` finds those, the check of the risk factors asks for the ones that are missing, and the draft
without an AI is written from them. Item 5(F) wants them in descending order of materiality, each with its financial
implication or a statement that it cannot be quantified, and that is how ``texts`` gives them.

Nothing is assumed: a subject the data says nothing about is not on the list.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from . import clock
from .model import Issuer
from .prose.facts import Sheet, sheet

ITEM = "Schedule VI, Part A, item 5(G)"
HARM = "may adversely affect our business, results of operations, financial condition and cash flows"
UNSIZED = "The financial implication of this risk cannot be quantified."


@dataclass(frozen=True)
class Risk:
    key: str
    title: str
    text: str                   # with {{ids}} for its figures
    weight: float               # how material, for the order
    ref: str = ""               # the item that requires it; "" where nothing more than prudence does
    covered: str = ""           # words by which a text shows that it deals with this


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _token(*parts) -> str:
    return "{{" + ".".join(map(str, parts)) + "}}"


def applicable(iss: Issuer, facts: Sheet | None = None) -> list[Risk]:
    """Subjects this company has to disclose or would do well to, the most material first."""
    s = facts or sheet(iss)
    f = s.facts
    b, law, objects = iss.business, iss.legal, iss.objects.get("items") or []
    recent = list(reversed(s.fiscals))[:3]
    latest = next((p for p in reversed(s.periods) if f"revenue.{p}" in f), "")
    offer = iss.offer_word
    out: list[Risk] = []

    def add(key, title, text, weight, ref="", covered=""):
        out.append(Risk(key, title, text if "{{" in text and re.search(r"\{\{(?!period|enddate)", text) else f"{text} {UNSIZED}", weight, ref, covered))

    def series(measure, pids):
        """ "of A, B and C in Fiscal 2026, Fiscal 2025 and Fiscal 2024, respectively" """
        return f"{_and([_token(measure, p) for p in pids])} in {_and([_token('period', p) for p in pids])}" + (", respectively" if len(pids) > 1 else "")

    if lost := [p for p in recent if (x := f.get(f"pat.{p}")) and x.raw < 0]:
        add("losses", "Losses in the last three financial years", f"We have incurred losses after tax of {series('pat', lost)}. If we incur losses in the future, this {HARM}, and the "
            "trading price of the Equity Shares could decline.", 100, f"{ITEM}(7)", r"\bloss(?:es)?\s+after|incurred\s+(?:\w+\s+)?loss|net\s+loss|losses\s+in")
    if out_ := [p for p in recent if (x := f.get(f"cashflow.{p}")) and x.raw < 0]:
        add("cash flow", "Negative cash flow from operating activities", f"We have recorded negative cash flows from operating activities of {series('cashflow', out_)}. If we continue to record "
            f"negative operating cash flows, our ability to fund working capital, capital expenditure and the repayment of borrowings may be reduced, which {HARM}.", 95, f"{ITEM}(27)", r"cash\s*(?:out)?flows?")
    if latest and (x := f.get(f"customers.top10.{latest}")) and x.raw >= 25:
        five = f", and our top five customers contributed {_token('customers.top5', latest)}" if f"customers.top5.{latest}" in f else ""
        add("customers", "Dependence on a few customers", f"Our top ten customers contributed {_token('customers.top10', latest)} of our revenue from operations for {_token('period', latest)}{five}. "
            f"The loss of any of these customers, or a reduction in the business we receive from them, {HARM}.", x.raw, f"{ITEM}(8)" if x.raw >= 50 else "", r"customer")
    cases = [(i, c) for i, c in enumerate(law.get("litigation") or []) if c.get("direction") != "by" and (c.get("count") or 0)]
    if cases:
        told = [f"{_token('litigation', i, 'count')} {_CASES.get(c.get('category') or '', 'legal')} proceeding{'s' * (c.get('count') != 1)} involving {_PARTIES.get(c.get('entityClass') or '', 'our Company')}"
                + (f" with an amount involved of {_token('litigation', i, 'amount')}" if f"litigation.{i}.amount" in f else "") for i, c in cases if f"litigation.{i}.count" in f]
        if told:
            add("litigation", "Outstanding litigation", f"The outstanding legal proceedings include {_and(told)}. An adverse outcome in any of these proceedings {HARM}, and could affect our reputation.",
                90 if any(c.get("category") == "criminal" for _, c in cases) else 65, f"{ITEM}(24)", r"proceeding|litigation|legal")
    if wait := [a for a in law.get("governmentApprovals") or [] if a.get("status") in ("applied", "not_yet_applied") and a.get("approval") and not re.search(r"in[\s-]principle|listing", a["approval"], re.I)]:
        names = _and([a["approval"].strip().rstrip(".") for a in wait[:6]])
        add("approvals", "Approvals not yet received", f"We have not yet received the following approvals: {names}. A delay in receiving any of them, or a refusal, {HARM}.", 85, f"{ITEM}(1)",
            r"approval|licen[cs]e|consent|permit")
    if low := _cheaper(iss):
        told = [f"{_token('allotment', i, 'date')} at a price of {_token('allotment', i, 'price')} per Equity Share" for i in low]
        add("cheaper issue", "Equity shares recently issued below the issue price", f"In the year before the date of the {iss.doc_name}, we issued Equity Shares on {_and(told)}. This may be lower than "
            f"the {offer} Price, and investors in the {offer} may therefore pay more than existing shareholders have paid.", 40, f"{ITEM}(3)", r"(?:twelve|12)\s+months|one\s+year|year\s+before|preceding")
    if any(o.get("kind") == "inorganic_growth" for o in objects):
        add("acquisitions", "Acquisitions not yet identified", f"A part of the proceeds of the {offer} is intended for acquisitions. If we do not identify or complete suitable acquisitions in time, the funds "
            f"will be held in deposits, and this {HARM}.", 60, f"{ITEM}(4)", r"acqui")
    if iss.objects.get("monitoringAgencyRequired") is False:
        add("no monitoring agency", "Use of the proceeds is not monitored by an agency", f"As the size of the {offer} does not require the appointment of a monitoring agency, the deployment of the proceeds "
            f"of the {offer} is entirely at the discretion of our Company.", 45, f"{ITEM}(26)", r"monitoring\s+agency|discretion")
    capex = [i for i, o in enumerate(objects) if o.get("kind") == "capex" and f"objects.{i}" in f]
    if capex:
        add("machinery", "Orders for plant and machinery", f"We propose to use {_and([_token('objects', i) for i in capex])} of the proceeds of the {offer} for capital expenditure. Delays in placing or "
            f"completing the orders for machinery, equipment or works, or increases in cost, could delay the schedule of implementation, and this {HARM}.", 50, f"{ITEM}(5)", r"machiner|orders|equipment|capital\s+expenditure|cost\s+overrun")

    # Not on the list of item 5(G), and still plain from the figures
    if latest and (x := f.get(f"suppliers.top10.{latest}")) and x.raw >= 25:
        add("suppliers", "Dependence on a few suppliers", f"Our top ten suppliers accounted for {_token('suppliers.top10', latest)} of our purchases for {_token('period', latest)}. An interruption in supply from any of "
            f"these suppliers {HARM}.", 0.7 * x.raw, covered=r"supplier|supply")
    if latest and (x := f.get(f"receivables.{latest}")) and (r := f.get(f"revenue.{latest}")) and r.raw and x.raw > 0:
        add("receivables", "Working capital tied up in receivables", f"Our trade receivables were {_token('receivables', latest)} as on {_token('enddate', latest)}. A delay in collecting them, or an inability to fund our "
            f"working capital, {HARM}.", min(80, 100 * x.raw / r.raw), covered=r"receivable|working\s+capital|collect")
    if latest and (x := f.get(f"borrowings.{latest}")) and x.raw > 0:
        ratio = f", and our debt-to-equity ratio was {_token('debtequity', latest)}" if f"debtequity.{latest}" in f else ""
        d = f.get(f"debtequity.{latest}")
        add("borrowings", "Indebtedness", f"Our total borrowings were {_token('borrowings', latest)} as on {_token('enddate', latest)}{ratio}. An inability to meet our payment obligations or the terms of our "
            f"financing arrangements {HARM}.", min(85, 45 * d.raw) if d else 35, covered=r"borrowing|indebted|loan|debt")
    if latest and (x := f.get(f"exports.share.{latest}")) and x.raw > 0:
        add("exports", "Foreign exchange", f"Our export revenue was {_token('exports.share', latest)} of our revenue from operations for {_token('period', latest)}. Adverse movements in foreign exchange rates, or changes in the "
            f"trade policy of the countries we export to, {HARM}.", x.raw, covered=r"export|foreign|exchange\s+rate|currenc")
    works = [x for x in b.get("facilities") or [] if x.get("kind") == "manufacturing"]
    if len(works) == 1:
        add("one unit", "A single manufacturing facility", f"We operate from a single manufacturing facility{_place(works[0])}. A shutdown or disruption at this facility {HARM}.", 55, covered=r"single\s+(?:manufacturing|location|facility|unit|plant)|disruption|shutdown")
    if works:
        add("raw materials", "Prices of raw materials", f"An increase in the prices of our raw materials that we are unable to pass on to our customers {HARM}.", 30, covered=r"raw\s+material")
    if any(x.get("tenure") == "leased" for x in b.get("facilities") or []):
        add("leases", "Leased premises", f"Some of the premises from which we operate are leased. If a lease is terminated or is not renewed on acceptable terms, this {HARM}.", 28, covered=r"leas|rent")
    if iss.people.get("promoters"):
        add("people", "Dependence on key persons", f"We are dependent on our Promoters and key managerial personnel. The loss of the services of any of them {HARM}.", 25, covered=r"promoter|key\s+manager|personnel")
    return sorted(out, key=lambda r: -r.weight)


_CASES = {"criminal": "criminal", "tax": "tax", "statutory_regulatory": "statutory or regulatory", "sebi_exchange_disciplinary_5yr": "disciplinary", "material_civil": "material civil"}
_PARTIES = {"company": "our Company", "subsidiaries": "our subsidiaries", "directors": "our Directors", "promoters": "our Promoters", "kmp": "our key managerial personnel",
            "senior_management": "our senior management", "group_companies": "our group companies"}


def _place(facility: dict) -> str:
    where = (facility.get("location") or "").strip()
    return f" at {where}" if len(where) > 3 and where.lower() != "india" else ""


def _cheaper(iss: Issuer) -> list[int]:
    """Which entries of the capital history were issued within twelve months of the draft, below the lowest price known or
    while the price is open. A bonus issue is left out, as the item says."""
    low, _ = iss.price_range()
    try:
        on = dt.date.fromisoformat((iss.offer.get("documentDates") or {}).get("draftDate") or "")
    except ValueError:
        on = clock.today()
    out = []
    for i, a in enumerate(iss.capital.get("shareCapitalHistory") or []):
        try:
            day = dt.date.fromisoformat(a.get("date") or "")
        except ValueError:
            continue
        price = a.get("issuePrice")
        if 0 <= (on - day).days <= 366 and a.get("considerationKind") != "bonus" and not re.search(r"bonus", a.get("nature") or "", re.I) and price is not None and (low is None or price < low):
            out.append(i)
    return out


def recorded(iss: Issuer) -> str:
    """Every risk factor the company has written down or accepted, as one text."""
    parts = [p.get("text") for p in ((iss.d.get("narrative") or {}).get("riskFactors") or {}).get("paragraphs") or []]
    parts += [r.get("text") for r in (iss.d.get("riskFactors") or {}).get("top10") or []]
    for r in iss.business.get("riskFactors") or []:
        parts += [r.get("title"), *(r.get("body") or []), r.get("quantification")]
    return "\n".join(p for p in parts if p)


def missing(iss: Issuer, text: str, facts: Sheet | None = None) -> list[Risk]:
    """Subjects of item 5(G) that apply to this company and that the text does not touch."""
    return [r for r in applicable(iss, facts) if r.ref and not re.search(r.covered, text, re.I)]
