"""Issuer Data Model: loading, schema validation, derived metrics, formatting.

The generator consumes plain dicts (validated against schemas/issuer-data-model.schema.json)
wrapped in a thin accessor class. Derived metrics are computed here — never hand-entered —
so every EPS/NAV/RoNW in the output provably ties to base data ("one number, entered once").
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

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
    """₹ million with thousand-grouping; negatives parenthesised: -78.41 -> '(78.41)'."""
    if v is None:
        return PLACEHOLDER
    if isinstance(v, str):
        return v  # 'Nil', 'Negligible', 'NA', '[●]'
    if v < 0:
        return f"({abs(v):,.{dp}f})"
    return f"{v:,.{dp}f}"


def _indian_group(n: float, dp: int = 0) -> str:
    """Indian digit grouping: 12,34,567 rather than 1,234,567.

    The last three digits group together, everything above them in pairs. Used for
    plain-rupee amounts, which are the only ones large enough for it to matter.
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
    a = abs(mn)
    if a >= 10:                        # 1 crore = 10 million
        v = mn / 10
        return f"({abs(v):,.{dp}f} crore)" if v < 0 else f"₹{v:,.{dp}f} crore"
    if a >= 0.1:                       # 1 lakh = 0.1 million
        v = mn * 10
        return f"({abs(v):,.{dp}f} lakh)" if v < 0 else f"₹{v:,.{dp}f} lakh"
    v = mn * 1_000_000
    return f"₹{_indian_group(v, 0)}"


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
    """Share counts: 121365000 -> '121,365,000'."""
    if v is None:
        return PLACEHOLDER
    if isinstance(v, str):
        return v
    return f"{int(v):,}"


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
    if isinstance(v, int):
        return f"({-v:,})" if v < 0 else f"{v:,}"
    if v < 0:
        return f"({abs(v):,.{dp}f})"
    return f"{v:,.{dp}f}"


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


def join_names(names: list[str]) -> str:
    """['A','B','C'] -> 'A, B AND C' (used upper-cased in banners)."""
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " AND " + names[-1]


# ---------------------------------------------------------------- model

SMALL_CAPITAL_MN = 100          # ₹10 crore, up to which Regulation 229(1) applies and above which 229(2) does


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
        return [p.get("name", PLACEHOLDER) for p in (self.people.get("promoters") or [])]

    @property
    def has_ofs(self) -> bool:
        return bool((self.offer.get("components") or {}).get("offerForSale"))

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

    def new_shares(self) -> tuple[float | None, str]:
        """Shares in the fresh issue, and how that number was reached."""
        fresh = (self.offer.get("components") or {}).get("freshIssue") or {}
        low, _ = self.price_range()
        if fresh.get("amountMn") and low:
            return fresh["amountMn"] * 1e6 / low, f"at ₹{low:g} a share"
        if fresh.get("shares"):
            return float(fresh["shares"]), f"on {fmt_shares(fresh['shares'])} new shares"
        return None, ""

    def capital_after_mn(self) -> float | None:
        """Paid-up capital after the issue in ₹ million, or None while the number of new shares is open."""
        now, face = self.latest_period().get("equityShareCapitalMn"), float(self.offer.get("faceValue") or 0)
        if now is None or not face:
            return None
        comp = self.offer.get("components") or {}
        new = self.new_shares()[0]
        if new is None and comp.get("offerForSale") and not comp.get("freshIssue"):
            new = 0.0                           # existing shares change hands, none are added
        return None if new is None else now + new * face / 1e6

    @property
    def eligibility_regulation(self) -> str:
        """The provision the offer is made under. On the SME platform the capital after the issue decides: up to
        ₹10 crore it is Regulation 229(1), above that 229(2). Whether the price is fixed or found by bids does not."""
        if not self.is_sme:
            return "Regulation 6(1)"
        now, after = self.latest_period().get("equityShareCapitalMn"), self.capital_after_mn()
        least = after if after is not None else now if now is not None and now > SMALL_CAPITAL_MN else None
        return "Regulation 229" if least is None else "Regulation 229(1)" if least <= SMALL_CAPITAL_MN else "Regulation 229(2)"

    # -- derived financial metrics ------------------------------------------
    def periods(self) -> list[dict]:
        return self.financials.get("periods") or []

    def latest_period(self) -> dict:
        ps = self.periods()
        return ps[0] if ps else {}

    def derived(self, p: dict) -> dict:
        """Compute derived metrics for a period from base data. Never trust hand-entered
        derivations — recompute; validation engine (P1) flags mismatches vs any provided values."""
        out = {}
        pat, rev = p.get("patMn"), p.get("revenueFromOperationsMn")
        nw = p.get("netWorthMn")
        was = p.get("weightedAvgShares")
        shares_end = p.get("sharesOutstandingEnd")
        ebitda = p.get("ebitdaMn")
        if ebitda is None and all(p.get(k) is not None for k in ("pbtMn", "financeCostsMn", "depreciationAmortisationMn", "otherIncomeMn")):
            ebitda = p["pbtMn"] + p["financeCostsMn"] + p["depreciationAmortisationMn"] - p["otherIncomeMn"]
        out["ebitdaMn"] = ebitda
        out["totalIncomeMn"] = p.get("totalIncomeMn") or (
            (rev + p["otherIncomeMn"]) if (rev is not None and p.get("otherIncomeMn") is not None) else None)
        out["basicEps"] = p.get("basicEps") or (round(pat / was * 1e6, 2) if (pat and was) else None)
        out["dilutedEps"] = p.get("dilutedEps") or out["basicEps"]
        out["navPerShare"] = p.get("navPerShare") or (
            round(nw / shares_end * 1e6, 2) if (nw and shares_end) else None)
        out["ronwPct"] = round(pat / nw * 100, 2) if (pat and nw) else None
        out["ebitdaMarginPct"] = round(ebitda / rev * 100, 2) if (ebitda and rev) else None
        out["patMarginPct"] = round(pat / rev * 100, 2) if (pat and rev) else None
        out["debtEquity"] = (round(p["totalBorrowingsMn"] / nw, 2)
                             if (p.get("totalBorrowingsMn") is not None and nw) else None)
        return out
