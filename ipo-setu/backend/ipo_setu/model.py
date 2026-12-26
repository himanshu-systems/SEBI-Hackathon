"""Issuer Data Model: loading, schema validation, derived metrics, formatting.

The generator consumes plain dicts (validated against schemas/issuer-data-model.schema.json)
wrapped in a thin accessor class. Derived metrics are computed here — never hand-entered —
so every EPS/NAV/RoNW in the output provably ties to base data ("one number, entered once").
"""
from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path

from . import clock
from .intake.periods import Period

PLACEHOLDER = "[●]"  # [●] — value not determinable at draft stage

# The schema lives at <repo-root>/schemas/issuer-data-model.schema.json.
# In local/docker-compose, parents[3] resolves that. On Railway the repo root
# is the build context, so we allow overriding via SCHEMA_DIR or fallback to a
# schemas/ directory relative to the backend folder.
_REPO_SCHEMA = Path(__file__).resolve().parents[3] / "schemas" / "issuer-data-model.schema.json"
_BACKEND_SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "issuer-data-model.schema.json"
_ENV_SCHEMA = Path(os.environ["SCHEMA_DIR"]) / "issuer-data-model.schema.json" if os.environ.get("SCHEMA_DIR") else None

SCHEMA_PATH = (
    _ENV_SCHEMA if _ENV_SCHEMA and _ENV_SCHEMA.exists()
    else _REPO_SCHEMA if _REPO_SCHEMA.exists()
    else _BACKEND_SCHEMA
)


# ---------------------------------------------------------------- formatting

def fmt_mn(v, dp: int = 2) -> str:
    """₹ million with grouped digits; negatives parenthesised: -78.41 -> '(78.41)'."""
    if v is None:
        return PLACEHOLDER
    if isinstance(v, str):
        return v  # 'Nil', 'Negligible', 'NA', '[●]'
    return grouped(v, dp)


def grouped(n: float, dp: int = 0) -> str:
    """Indian digit grouping, as in every Indian filing: 1,00,72,581 shares, not 10,072,581.

    The last three digits group together, everything above them in pairs. Negatives are parenthesised.
    """
    neg = n < 0
    whole, _, frac = f"{abs(n):.{dp}f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
        whole = f"{head},{tail}"
    out = whole + (f".{frac}" if frac else "")
    return f"({out})" if neg else out


def money(mn, *, dp: int = 2, unit: str | None = None) -> str:
    """A rupee amount written the way an Indian reader says it out loud.

    Input is ₹ million, the unit the data model stores. Output picks the natural
    unit — crore at or above a crore, lakh at or above a lakh, plain rupees below
    that — and carries exactly one ₹. Negatives are parenthesised, as in a filing.

    Pass `unit="mn"` where the surrounding text or a table header already fixes the
    unit and only the number is wanted.
    """
    if mn is None:
        return PLACEHOLDER
    if isinstance(mn, str):
        return mn                      # 'Nil', 'Negligible', 'NA', '[●]'
    if unit == "mn":
        return f"₹{fmt_mn(mn, dp)} mn"
    if mn == 0:
        return "Nil"

    def said(n: float, word: str) -> str:
        return f"({grouped(-n, dp)} {word})" if n < 0 else f"₹{grouped(n, dp)} {word}"
    a = abs(mn)
    if a >= 10:                        # 1 crore = 10 million
        return said(mn / 10, "crore")
    if a >= 0.1:                       # 1 lakh = 0.1 million
        return said(mn * 10, "lakh")
    v = mn * 1_000_000
    return f"₹{grouped(v, 0)}"


def is_independent_director(designation: str) -> bool:
    """'independent' in a designation, but 'Non-Executive NON-Independent Director' — a
    real designation, verbatim from a board resolution — must not count as one just
    because the substring is there. Found live, on a Norspin director: naive substring
    matching inflated the independent-director count from 2 to 3, in both the extraction
    tie-check (extract.py) and the AD-02 compliance rule (validation/rules.py) — a wrong
    count there can turn a genuine board-composition gap into a false GREEN."""
    d = (designation or "").lower()
    return "independent" in d and not re.search(r"non[\s-]?independent", d)


def fmt_shares(v) -> str:
    """Share counts: 121365000 -> '12,13,65,000'."""
    if v is None:
        return PLACEHOLDER
    if isinstance(v, str):
        return v
    return grouped(int(v))


def fmt_pct(v, dp: int = 2) -> str:
    if v is None:
        return PLACEHOLDER
    if isinstance(v, str):
        return v
    return f"{v:.{dp}f}%"


def fmt_num(v, dp: int = 2) -> str:
    if v is None:
        return PLACEHOLDER
    if isinstance(v, str):
        return v
    return grouped(v, 0 if isinstance(v, int) else dp)


def fmt_date_long(iso: str | None) -> str:
    """'2026-06-30' -> 'June 30, 2026'."""
    if not iso:
        return PLACEHOLDER
    import datetime as _dt
    try:
        d = _dt.date.fromisoformat(iso)
    except (TypeError, ValueError):
        return str(iso)  # a part-supplied date is shown as entered, never a crash
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def fmt_rupees(v) -> str:
    """Absolute rupee value (face value etc.): 10 -> '10', 2.5 -> '2.50'."""
    if v is None:
        return PLACEHOLDER
    if isinstance(v, str):
        return v
    if float(v) == int(v):
        return str(int(v))
    return f"{v:.2f}"


def say(group: dict | None, key: str) -> str:
    """The text recorded under this name, or [●]: an emptied field is as open as a missing one."""
    return str((group or {}).get(key) or "").strip() or PLACEHOLDER


def accountants(firm: dict | None) -> str:
    """The name of a firm, with its profession where the name does not already say it."""
    name = say(firm, "firmName")
    return name if "chartered accountant" in name.lower() else f"{name}, Chartered Accountants"


def join_names(names: list[str]) -> str:
    """['A','B','C'] -> 'A, B AND C' (used upper-cased in banners)."""
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " AND " + names[-1]


# ---------------------------------------------------------------- model

SMALL_CAPITAL_MN = 100          # ₹10 crore, up to which Regulation 229(1) applies and above which 229(2) does


def _period(p: dict) -> dict:
    """A period with everything that follows from its name and its last day: "FY2025" is the year to 31 March 2025, and
    the documents print it as "Fiscal 2025"."""
    end = p.get("endDate") or (f"{p['periodId'][2:]}-03-31" if re.fullmatch(r"FY20\d\d", str(p.get("periodId"))) else "")
    try:
        end = datetime.date.fromisoformat(end)
    except (TypeError, ValueError):
        return p
    whole = p["kind"] == "fiscal" if p.get("kind") else (end.month, end.day) == (3, 31)
    return Period(end, 12 if whole else (end.month - 4) % 12 + 1).names() | {k: v for k, v in p.items() if v not in (None, "")}


def _date(iso) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(iso)
    except (TypeError, ValueError):
        return None


def _name(who) -> str:
    return " ".join(str(who or "").split()).casefold()


#: Rows of the statement of profit and loss that follow from the rows above them, and headings.
_FOLLOWS = re.compile(r"^(?:restated |net |sub-?)*(?:totals?\b|(?:profits?|loss(?:es)?|surplus|deficit|earnings)(?:\s*(?:/|and|or)?\s*\(?(?:loss(?:es)?|profits?)\)?)?\s*"
                      r"(?:$|\(?(?:before|after|for|attributable|per)\b|from (?:dis)?continu))|\bper (?:equity )?share\b|comprehensive income|\beps\b", re.I)
_NO_LINES = ("expenses", "tax expense", "total expenses (before finance costs and depreciation)")


class Issuer:
    """Thin accessor over the validated issuer dict + derived metrics."""

    def __init__(self, data: dict):
        self.d = data

    # -- loading -----------------------------------------------------------
    @classmethod
    def load(cls, path: str | Path, validate: bool = True) -> "Issuer":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if validate:
            import jsonschema
            schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
            jsonschema.validate(data, schema)
        return cls(data)

    # -- shorthand sections --------------------------------------------------
    # Every section is optional at draft stage: a missing group is an empty group,
    # never a KeyError — the generators render [●] and the validator asks for it.
    @property
    def identity(self) -> dict: return self.d.get("identity") or {}
    @property
    def offer(self) -> dict: return self.d.get("offer") or {}
    @property
    def intermediaries(self) -> dict: return self.d.get("intermediaries") or {}
    @property
    def business(self) -> dict: return self.d.get("business") or {}
    @property
    def financials(self) -> dict: return self.d.get("financials") or {}
    @property
    def capital(self) -> dict: return self.d.get("capitalStructure") or {}
    @property
    def people(self) -> dict: return self.d.get("people") or {}
    @property
    def objects(self) -> dict: return self.d.get("objects") or {}
    @property
    def legal(self) -> dict: return self.d.get("legal") or {}
    @property
    def industry(self) -> dict: return self.d.get("industry") or {}

    # -- offer vocabulary ----------------------------------------------------
    @property
    def is_book_built(self) -> bool:
        return self.offer.get("mechanism") == "BOOK_BUILT"

    @property
    def is_sme(self) -> bool:
        return self.offer.get("platform") in ("BSE_SME", "NSE_EMERGE", "BOTH_SME")

    @property
    def doc_name(self) -> str:
        """Name of the underlying draft offer document."""
        return "Draft Red Herring Prospectus" if self.is_book_built else "Draft Prospectus"

    @property
    def doc_name_final(self) -> str:
        return "Red Herring Prospectus" if self.is_book_built else "Prospectus"

    @property
    def lm_title(self) -> str:
        n = len(self.intermediaries.get("leadManagers") or [])
        base = "BOOK RUNNING LEAD MANAGER" if self.is_book_built else "LEAD MANAGER"
        return base + ("S" if n > 1 else "")

    @property
    def lm_abbrev(self) -> str:
        n = len(self.intermediaries.get("leadManagers") or [])
        base = "BRLM" if self.is_book_built else "LM"
        return base + ("s" if n > 1 else "")

    @property
    def exchange_names(self) -> str:
        p = self.offer.get("platform")
        return {
            "BSE_SME": "the SME Platform of BSE Limited (“BSE SME”)",
            "NSE_EMERGE": "the SME Platform of National Stock Exchange of India Limited (“NSE EMERGE”)",
            "BOTH_SME": "the SME Platforms of BSE Limited (“BSE SME”) and National Stock Exchange of India Limited (“NSE EMERGE”)",
            "MAINBOARD": "BSE Limited (“BSE”) and National Stock Exchange of India Limited (“NSE”, together with BSE, the “Stock Exchanges”)",
        }.get(p, PLACEHOLDER)

    @property
    def face_value(self) -> str:
        return fmt_rupees(self.offer.get("faceValue"))

    @property
    def promoter_names(self) -> list[str]:
        return [say(p, "name") for p in self.people.get("promoters") or []]

    @property
    def officer(self) -> dict:
        """The compliance officer, reached at the company's own address and number where no other is given."""
        own = self.identity.get("complianceOfficer") or {}
        return {k: self.identity[k] for k in ("email", "telephone") if self.identity.get(k)} | {k: v for k, v in own.items() if v}

    @property
    def fresh(self) -> dict:
        return (self.offer.get("components") or {}).get("freshIssue") or {}

    @property
    def sellers(self) -> list[dict] | None:
        """The offer for sale: [] when no existing shares are sold, None as long as nobody has said."""
        return (self.offer.get("components") or {}).get("offerForSale")

    @property
    def has_ofs(self) -> bool:
        return bool(self.sellers)

    @property
    def has_fresh(self) -> bool | None:
        """New shares are issued: yes, no, or nobody has said."""
        return False if self.no_new_shares else True if self.fresh.get("amountMn") or self.fresh.get("shares") else None

    @property
    def legal_name(self) -> str:
        return str(self.identity.get("legalName") or "").strip() or PLACEHOLDER

    @property
    def first_name(self) -> str:
        """The name under which the company was incorporated: the oldest former name, or today's if it never had another."""
        former = self.identity.get("formerNames")
        if former is None:
            return PLACEHOLDER
        former = sorted((f for f in former if f.get("name")), key=lambda f: str(f.get("changedOn") or "9"))
        return former[0]["name"] if former else self.legal_name

    @property
    def designated_exchange(self) -> str:
        """The exchange that settles the basis of allotment: the only one, or the one chosen of two."""
        only = {"BSE_SME": "BSE", "NSE_EMERGE": "NSE"}.get(self.offer.get("platform"), self.offer.get("designatedStockExchange"))
        return {"BSE": "BSE Limited", "NSE": "National Stock Exchange of India Limited"}.get(only, PLACEHOLDER)

    def holder(self, name) -> dict:
        return next((h for h in self.capital.get("holders") or [] if name and _name(h.get("name")) == _name(name)), {})

    @property
    def offer_word(self) -> str:
        """'Issue' for SME, 'Offer' for a book-built mainboard issue.

        This previously branched on mechanism alone, generalising from three MAINBOARD samples
        (Pragyawan, REIL, SWARA — all Reg 6(1), all book-built, all 'Offer'). Checked against three
        real SME DRHPs, that generalisation is wrong: SaiPrimus, Shree Krishna and RFL are all SME
        *and* book-built, and all use 'Issue' — 'Issue Price' 81/101/120 times against 'Offer Price'
        0/1/1, and 'Objects of the Issue' 19/24/19 against 'Objects of the Offer' never. A fixed
        price issue is an 'Issue' on either platform.
        """
        return "Offer" if (self.is_book_built and not self.is_sme) else "Issue"

    # -- what the offer does to the capital ---------------------------------
    def price_range(self) -> tuple[float | None, float | None]:
        """Lowest and highest price known so far."""
        band = self.offer.get("priceBand") or {}
        fixed = band.get("fixedPrice")
        return band.get("floor") or fixed, band.get("cap") or fixed

    @property
    def issue_price(self) -> float | None:
        """The price, once it is fixed."""
        return (self.offer.get("priceBand") or {}).get("fixedPrice")

    def amount_of(self, part: dict) -> float | None:
        """What a part of the offer raises in ₹ million: as stated, or its shares at a price that is fixed."""
        if part.get("amountMn") is not None:
            return part["amountMn"]
        return 0 if part.get("shares") == 0 else part["shares"] * self.issue_price / 1e6 if part.get("shares") and self.issue_price else None

    def shares_of(self, part: dict, high: bool = False) -> int | None:
        """The shares in a part of the offer: as stated, or as many as its amount makes at the lower (or the higher) end of the price."""
        if part.get("shares") or part.get("shares") == 0 and not part.get("amountMn") or part.get("amountMn") == 0:
            return part.get("shares") or 0
        price = self.price_range()[high]
        return int(part["amountMn"] * 1e6 / price + 1e-6) if part.get("amountMn") and price else None

    def sold(self) -> tuple[float | None, float | None]:
        """Shares and ₹ million of the offer for sale. 0 where nothing is sold, None as long as a part of it is open."""
        parts = None if self.sellers is None else [(self.shares_of(s), self.amount_of(s)) for s in self.sellers]
        return (None, None) if parts is None else tuple(None if None in column else sum(column) for column in zip(*parts)) or (0, 0)

    def whole_offer(self) -> tuple[float | None, float | None]:
        """Shares and ₹ million of the fresh issue and the offer for sale together."""
        return tuple(None if None in both else sum(both) for both in zip((self.shares_of(self.fresh), self.amount_of(self.fresh)), self.sold()))

    def shares_after(self, high: bool = False) -> int | None:
        now, new = self.capital.get("sharesOutstanding"), self.shares_of(self.fresh, high)
        return None if now is None or new is None else now + new

    def held_after(self, holder: dict, high: bool = False) -> tuple[int | None, float | None]:
        """What a shareholder keeps after the issue, in shares and in % of all shares, if they are allotted nothing in it."""
        sales = [self.shares_of(s, high) for s in self.sellers or [] if _name(s.get("sellerName")) == _name(holder.get("name"))]
        if holder.get("shares") is None or self.sellers is None or None in sales or holder.get("isSellingShareholder") and not sales:
            return None, None
        kept, after = holder["shares"] - sum(sales), self.shares_after(high)
        return kept, kept / after * 100 if after else None

    def new_shares(self) -> tuple[float | None, str]:
        """Shares in the fresh issue, and how that number was reached."""
        fresh = self.fresh
        low, _ = self.price_range()
        if fresh.get("amountMn") and low:
            return fresh["amountMn"] * 1e6 / low, f"at ₹{low:g} a share"
        if fresh.get("shares"):
            return float(fresh["shares"]), f"on {fmt_shares(fresh['shares'])} new shares"
        return (0.0 if self.no_new_shares else None), ""

    @property
    def no_new_shares(self) -> bool:
        """It is on record that only existing shares are sold: an amount of 0 says so, an empty field does not."""
        return self.fresh.get("amountMn") == 0 or not self.fresh.get("amountMn") and self.fresh.get("shares") == 0

    def issue_size(self) -> tuple[float, dict[str, str]]:
        """What the issue raises as far as it is known, in ₹ million, and which amounts are still missing."""
        fresh, sales = self.amount_of(self.fresh), [self.amount_of(s) for s in self.sellers or []]
        missing = {} if fresh is not None else {"offer.components.freshIssue.amountMn": "the amount of the fresh issue"}
        missing |= {f"offer.components.offerForSale[{i}].amountMn": f"the amount that {s.get('sellerName') or f'seller {i + 1}'} sells"
                    for i, (s, amount) in enumerate(zip(self.sellers or [], sales)) if amount is None}
        return (fresh or 0) + sum(a or 0 for a in sales), missing

    def capital_now_mn(self) -> float | None:
        """Paid-up capital today in ₹ million. Shares may have been allotted after the last accounts, so their number comes first."""
        count, face = self.capital.get("sharesOutstanding"), self.offer.get("faceValue")
        return count * face / 1e6 if count and face else self.latest_period().get("equityShareCapitalMn")

    def capital_after_mn(self) -> float | None:
        """Paid-up capital after the issue in ₹ million, or None while the number of new shares is open."""
        now, face = self.capital_now_mn(), self.offer.get("faceValue")
        if now is None or not face:
            return None
        new = self.new_shares()[0]
        return None if new is None else now + new * face / 1e6

    def nav_after(self) -> float | None:
        """Net worth per share after an issue at a fixed price: that of the last balance sheet and what the new shares bring in. None as long as
        the price is open, or where the number of shares has changed since the balance sheet, because then the net worth has too."""
        last, face, now = self.latest_period(), self.offer.get("faceValue"), self.capital.get("sharesOutstanding")
        then = last.get("sharesOutstandingEnd") or (round(last["equityShareCapitalMn"] * 1e6 / face) if last.get("equityShareCapitalMn") and face else None)
        after, raised = self.shares_after(), self.amount_of(self.fresh)
        if None in (self.issue_price, last.get("netWorthMn"), raised) or not now or not after or then is None or abs(then - now) > 1e-4 * now:
            return None
        return (last["netWorthMn"] + raised) * 1e6 / after

    @property
    def eligibility_regulation(self) -> str:
        """The provision the offer is made under. On the SME platform the capital after the issue decides: up to
        ₹10 crore it is Regulation 229(1), above that 229(2). Whether the price is fixed or found by bids does not."""
        if not self.is_sme:
            return "Regulation 6(1)"
        now, after = self.capital_now_mn(), self.capital_after_mn()
        least = after if after is not None else now if now is not None and now > SMALL_CAPITAL_MN else None
        return "Regulation 229" if least is None else "Regulation 229(1)" if least <= SMALL_CAPITAL_MN else "Regulation 229(2)"

    # -- derived financial metrics ------------------------------------------
    def periods(self) -> list[dict]:
        """The periods of the accounts, the latest first, in whatever order they were entered."""
        return sorted(map(_period, self.financials.get("periods") or []), key=lambda p: str(p.get("endDate") or ""), reverse=True)

    def fiscals(self) -> list[dict]:
        """The last three financial years, the latest first."""
        return [p for p in self.periods() if p.get("kind") == "fiscal"][:3]

    def latest_period(self) -> dict:
        ps = self.periods()
        return ps[0] if ps else {}

    def derived(self, p: dict) -> dict:
        """The ratios of a period, worked out from its base figures. A profit of 0 is a figure too. Against a net worth of
        zero or less a ratio says nothing, so it is "NA"."""
        pat, rev, worth = p.get("patMn"), p.get("revenueFromOperationsMn"), p.get("netWorthMn")

        def given(key: str, else_=None):
            return p[key] if p.get(key) is not None else else_

        def per(a, b, times: float = 1):
            return round(a / b * times, 2) if a is not None and b else None

        def of_worth(a, times: float = 1):
            return "NA" if a is not None and worth is not None and worth <= 0 else per(a, worth, times)

        ebitda = given("ebitdaMn")
        if ebitda is None and all(p.get(k) is not None for k in ("pbtMn", "financeCostsMn", "depreciationAmortisationMn", "otherIncomeMn")):
            ebitda = p["pbtMn"] + p["financeCostsMn"] + p["depreciationAmortisationMn"] - p["otherIncomeMn"]
        basic = given("basicEps", per(pat, p.get("weightedAvgShares"), 1e6))
        return {
            "ebitdaMn": ebitda,
            "totalIncomeMn": given("totalIncomeMn", rev + p["otherIncomeMn"] if rev is not None and p.get("otherIncomeMn") is not None else None),
            "basicEps": basic,
            "dilutedEps": given("dilutedEps", None if self.may_dilute else basic),
            "navPerShare": given("navPerShare", per(worth, p.get("sharesOutstandingEnd"), 1e6)),
            "ronwPct": of_worth(pat, 100),
            "ebitdaMarginPct": per(ebitda, rev, 100),
            "patMarginPct": per(pat, rev, 100),
            "debtEquity": of_worth(p.get("totalBorrowingsMn")),
        }

    @property
    def may_dilute(self) -> bool:
        """Whether the company has said that shares may still come out of options or convertible securities."""
        return self.capital.get("allConvertiblesConverted") is False or bool((self.capital.get("esops") or {}).get("outstandingOptions"))

    def result_lines(self) -> list[tuple[str, dict, bool]]:
        """The lines of the restated profit and loss that management discusses: the name, the amounts by period, and whether
        a change needs a reason of its own. That of a sum, of the profit or of a figure per share follows from the lines above it.
        Headings are left out. "Nil" and a dash are zero."""
        def amount(v):
            return 0 if isinstance(v, str) and v.strip().lower() in ("nil", "-", "–", "—", "0") else v if isinstance(v, (int, float)) else None
        rows = ((self.financials.get("statements") or {}).get("profitAndLoss") or {}).get("rows") or []
        lines = [(str(r.get("particulars") or "").strip(), {k: amount(v) for k, v in (r.get("values") or {}).items()}) for r in rows]
        return [(name, values, not _FOLLOWS.search(name)) for name, values in lines if name and values and name.lower() not in _NO_LINES]

    # -- what follows from other answers --------------------------------------
    def concentration(self, p: dict) -> dict:
        """Sales to the largest customers in a period: the amount and the percentage, each from the other if only one is given."""
        out = dict(((self.business.get("customerConcentration") or {}).get("byPeriod") or {}).get(p.get("periodId")) or {})
        rev = p.get("revenueFromOperationsMn")
        for mn, pct in (("top5AmountMn", "top5Pct"), ("top10AmountMn", "top10Pct")):
            if rev and out.get(mn) is None and out.get(pct) is not None:
                out[mn] = rev * out[pct] / 100
            elif rev and out.get(pct) is None and out.get(mn) is not None:
                out[pct] = out[mn] / rev * 100
        return out

    def issue_expenses(self) -> tuple[list[dict], dict]:
        """What the issue costs, item by item and in total, with the share of the whole cost and of the issue."""
        rows = self.objects.get("issueExpenses") or []
        amounts, (_, size) = [r.get("amountMn") for r in rows], self.whole_offer()
        stated = self.objects.get("issueExpensesMn")
        if stated is None:                              # some list the cost of the issue among the uses of the money
            among = [o.get("amountMn") for o in self.objects.get("items") or [] if o.get("kind") == "issue_expenses"]
            stated = None if None in among or not among else sum(among)
        total = {"amountMn": stated if None in amounts or not amounts else sum(amounts)}

        def shares(r: dict) -> dict:
            mn = r.get("amountMn")
            return {k: mn / of * 100 for k, of in (("pctOfTotalExpenses", total["amountMn"]), ("pctOfIssueSize", size)) if mn is not None and of}
        return [r | shares(r) for r in rows], total | shares(total)

    def uses_of_proceeds(self) -> list[dict]:
        """What the money is for. The cost of the issue is taken off before it, so it is no use of the net proceeds."""
        return [o for o in self.objects.get("items") or [] if o.get("kind") != "issue_expenses"]

    def net_proceeds_mn(self) -> float | None:
        """The amounts of all objects together, or None as long as one of them is open."""
        amounts = [o.get("amountMn") for o in self.uses_of_proceeds()]
        return None if None in amounts or not amounts else sum(amounts)

    def related_totals(self) -> dict[str, float]:
        """Transactions with related parties per period: as stated, else the sum where every transaction has an amount."""
        rp = self.financials.get("relatedParty") or {}
        each = [t.get("byPeriod") or {} for t in rp.get("transactions") or []]
        return {pid: sum(t[pid] for t in each) for pid in (each[0] if each else {}) if all(t.get(pid) is not None for t in each)} | (rp.get("byPeriod") or {})

    def allotments(self) -> list[dict]:
        """The build-up of the share capital in order of time, each step with the number of shares there were after it."""
        steps = sorted(self.capital.get("shareCapitalHistory") or [], key=lambda h: str(h.get("date") or "9"))
        # a split or a buy-back changes the number without an allotment, so counting on would be wrong
        breaks = [str(a.get("date") or "") for a in self.capital.get("corporateActions") or [] if a.get("kind") in ("split", "buyback")]
        out, count, before = [], 0, ""
        for h in steps:
            on = str(h.get("date") or "")
            if h.get("cumulativeShares") is not None:
                count = h["cumulativeShares"]
            else:
                count = None if count is None or h.get("shares") is None or any(before <= b <= on for b in breaks) else count + h["shares"]
            out.append(h | {"cumulativeShares": count})
            before = on
        return out

    def drafted_on(self) -> datetime.date:
        return _date((self.offer.get("documentDates") or {}).get("draftDate")) or clock.today()

    def age_of(self, person: dict) -> int | None:
        born, on = _date(person.get("dateOfBirth")), self.drafted_on()
        return person.get("age") if born is None else on.year - born.year - ((on.month, on.day) < (born.month, born.day))

    @staticmethod
    def served(person: dict, p: dict) -> bool:
        """Whether somebody was already on the board in a period. Without the date of appointment: perhaps, so yes."""
        joined, end = _date(person.get("dateOfAppointment")), _date(p.get("endDate"))
        return joined is None or end is None or joined <= end
