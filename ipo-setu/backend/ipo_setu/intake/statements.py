"""Restated financials: the figures the rules need, and the statements themselves.

A figure is taken only when its row, its period and its unit are all known. The statement it stands
in decides how far it is trusted: the profit and loss statement beats a summary, a summary beats the
management discussion. Every other place that gives the same figure is compared with it.
"""
from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal

from .facts import Fact
from .periods import Period
from .tables import IN_MILLION, Row, Table, amount, doubt, is_percent, period_of, unit_of

_LOSS = r"(?:\s*/?\s*\(?\s*loss(?:es)?\s*\)?)?"
_WHO = r"(?:\s+(?:attributable to|of|for) (?:the )?(?:equity )?(?:share|owners?|parent|equity)\w*.*)?"
_EPS = r"(?:earnings?|eps|equity|e\.p\.s\.?)(?:\s*/?\s*\(?loss\)?)?(?:\s+per\s+(?:equity\s+)?share)?"
_FLOW = r"(?:net )?cash\b[\w\s/(),&-]{0,60}?\b"
#: (data model field, unit kind, what the row is called once numbering and note numbers are off)
ROWS: list[tuple[str, str, str]] = [
    ("revenueFromOperationsMn", "money", r"(?:total )?revenue (?:\(net\) )?from operations?(?: \((?:net|gross)\))?|net sales|turnover|sales turnover"),
    ("otherIncomeMn", "money", r"other (?:operating )?income"),
    ("totalIncomeMn", "money", r"total (?:income|revenue)(?: \(?[ivx+ ]+\)?)?"),
    ("ebitdaMn", "money", r"(?:restated |adjusted )?ebitda(?: \(?₹?\)?)?(?: \(operating profit\))?|earnings before interest,? tax(?:es)?,? depreciation (?:and|&) amorti[sz]ation(?: \(ebitda\))?"),
    ("financeCostsMn", "money", r"finance (?:costs?|charges|expenses?)|interest (?:expenses?|cost)(?: (?:and|&) finance (?:costs?|charges))?"),
    ("depreciationAmortisationMn", "money", r"depreciation(?: ?(?:,|and|&) ?(?:amorti[sz]ation|impairment))*(?: expenses?)?"),
    ("pbtMn", "money", rf"(?:restated |net )*profits?{_LOSS} before (?:tax|taxes|taxation|income tax)|pbt"),
    ("patMn", "money", rf"(?:restated |net )*profits?{_LOSS} (?:after (?:tax|taxes|taxation)(?: \(pat\))?|for the (?:year|period)(?: ?(?:/|and|or) ?(?:the )?(?:year|period))?)"
                       rf"(?: \(?(?:as )?restated\)?| from continuing operations| after tax)?{_WHO}|(?:restated )?pat"),
    ("basicEps", "each", rf"(?:restated )?basic {_EPS}|{_EPS} ?[-:–(]* ?basic\)?|basic(?: \(₹\))?"),
    ("dilutedEps", "each", rf"(?:restated )?diluted {_EPS}|{_EPS} ?[-:–(]* ?diluted\)?|diluted(?: \(₹\))?"),
    ("navPerShare", "each", r"(?:net asset value|nav|book value)(?: \(nav\))? ?(?:per|/) ?(?:equity )?share"),
    ("netWorthMn", "money", r"(?:restated |total )?net ?worth(?: \(?tnw\)?)?|total (?:shareholders?'?s?'?|equity) funds?"),
    ("equityShareCapitalMn", "money", r"(?:paid[- ]?up )?(?:equity )?share capital"),
    ("totalBorrowingsMn", "money", r"total (?:borrowings?|debts?|indebtedness)(?: \((?:current|long|short)[^)]*\))?"),
    ("tradeReceivablesMn", "money", r"trade receivables?|sundry debtors"),
    ("inventoryMn", "money", r"inventor(?:y|ies)"),
    ("tradePayablesMn", "money", r"(?:total )?trade payables?|sundry creditors"),
    ("netTangibleAssetsMn", "money", r"(?:restated )?net tangible assets?(?: \(.*\))?"),
    ("cashFlowOperatingMn", "money", rf"{_FLOW}operating activit(?:y|ies)?(?: \(?a\)?)?"),
    ("cashFlowInvestingMn", "money", rf"{_FLOW}investing activit(?:y|ies|es)?(?: \(?b\)?)?"),
    ("cashFlowFinancingMn", "money", rf"{_FLOW}financing activit(?:y|ies|es)?(?: \(?c\)?)?"),
    ("weightedAvgShares", "count", r"weighted average (?:number|no\.?|nos\.?) of (?:equity )?shares(?: outstanding)?(?: \(?(?:for|considered).*)?"),
    ("sharesOutstandingEnd", "count", r"(?:number|no\.?|nos\.?) of (?:equity )?shares (?:outstanding )?(?:at|as at|as on|outstanding at) the end.*"),
    ("ronwPct", "percent", r"(?:return on net ?worth|ronw)(?: \(?%\)?)?(?: \(ronw\))?"),
]
_ROWS = [(f, unit, re.compile(rf"(?:{rx})", re.I)) for f, unit, rx in ROWS]
# "III Total income" is "Ill, Total income" on a scan, and "II" is "I]"
_LEAD = re.compile(r"^(?:[-•●▪➢*]\s*|\(?(?:\d{1,2}|[a-z]|[ivxl]{1,5})(?:\.\d+)?\s?[.):]+\)?\s*|[IVXl1|!\]\[]{1,5}[.,;:]?\s+)+", re.I)
# "(I+II)", "(III-IV)": a formula of roman numbers, also as a scan gives them: "(I+tI)", "(Vil-Vill)", "(I+11)"
_TAIL = re.compile(r"\s*(?:\(\s*[ivxla-c\dtjfH|!]{0,5}\s*[-+±/=]\s*[ivxla-c\dtjfH|!+\-= ]*\)|\b[IVX]{1,4}[.\-]\d{1,2}|(?<=\D)\s\d{1,2}(?:\.\d{1,2})?|[*#^@]+|\(\d{1,2}\)|\(?₹\s?(?:in )?\w*\)?|:)\s*$", re.I)

STATEMENTS = {
    "balanceSheet": ("Restated Statement of Assets and Liabilities", re.compile(r"total (?:equity|liabilit|assets)|reserves|current assets|non-current", re.I)),
    "profitAndLoss": ("Restated Statement of Profit and Loss", re.compile(r"revenue from oper|total (?:expenses|expenditure)|before tax|tax expense|per (?:equity )?share", re.I)),
    "cashFlow": ("Restated Statement of Cash Flows", re.compile(r"(?:operating|investing|financing) activit|cash equivalents|working capital changes", re.I)),
}


def label_of(text: str) -> str:
    """What the row is called, without its numbering, its note number and its formula."""
    t = _LEAD.sub("", text.strip())
    while (u := _TAIL.sub("", t)) != t:
        t = u
    return re.sub(r"\s+", " ", t.replace("’", "'")).strip(" .-:—–_~|'\"")


_WORDS = set(("other total income revenue from operations operation finance financing costs cost depreciation and amortisation amortization expense expenses profit loss before after tax "
              "for the year period net worth trade receivables payables share shares equity capital borrowings inventories inventory cash flow operating investing activities basic diluted "
              "earnings per restated return on tangible assets asset value weighted average number of").split())


def _apart(word: str) -> str | None:
    """"Otherincome", as a scan often gives it, in its own words."""
    if word.lower() in _WORDS:
        return word
    for i in range(len(word) - 2, 1, -1):
        if word[:i].lower() in _WORDS and (rest := _apart(word[i:])):
            return f"{word[:i]} {rest}"
    return None


def field_of(text: str) -> tuple[str, str] | None:
    said = label_of(text)
    for name in (said, " ".join(_apart(w) or w for w in said.split())):
        for f, unit, rx in _ROWS:
            if rx.fullmatch(name):
                return f, unit
    return None


def kind_of(t: Table) -> str | None:
    """Which statement a table is, told by its rows rather than by a title that may be missing."""
    score = {k: sum(bool(rx.search(r.label)) for r in t.rows) for k, (_, rx) in STATEMENTS.items()}
    best = max(score, key=score.get)
    if score[best] < 3 or len(t.rows) < 8:
        return None
    income = any(field_of(r.label) == ("revenueFromOperationsMn", "money") for r in t.rows)
    if income != (best == "profitAndLoss"):         # a one-page summary has rows of all three
        return None
    return best


def read(found: list[Table]) -> tuple[list[Fact], dict]:
    """(figures, statements). ``found`` is every table of one document, in page order."""
    facts: list[Fact] = []
    parts: dict[str, list[tuple[Table, list[Period | None]]]] = defaultdict(list)
    last = None
    for t in found:
        when = period_of(t)
        if not any(when):
            last = None
            continue
        kind = kind_of(t) or (last if t.continued else None)
        if kind and t.unit:
            parts[kind].append((t, when))
        facts += _figures(t, when, 4 if kind and re.search(r"restated", _around(t), re.I) else 3 if kind else 2)
        last = kind
    facts = _without_plans(_misread_columns(facts))
    return facts + _sums(facts, found), {k: s for k, v in parts.items() if (s := _statement(k, v))}


def _without_plans(facts: list[Fact]) -> list[Fact]:
    """Working-capital estimates run two years past the last audited period. They are plans, not results."""
    done = max((f.period_end for f in facts if f.weight >= 3), default=None)
    return [f for f in facts if done is None or f.period_end <= done]


def _around(t: Table) -> str:
    return " ".join([t.title, *t.heads])


def _figures(t: Table, when: list[Period | None], weight: int) -> list[Fact]:
    out: list[Fact] = []
    seen: set[tuple[str, str]] = set()
    section = ""
    for r in t.rows:
        if r.heading:
            section = r.label
            continue
        hit = field_of(r.label) or _eps_under(section, r.label)
        if not hit:
            continue
        name, kind = hit
        for j, p in enumerate(when):
            v = amount(r.cells[j]) if p else None
            if v is None or (name, p.id) in seen or is_percent(r.cells[j]) != (kind == "percent" and is_percent(r.cells[j])):
                continue
            unit = unit_of(t, j) if kind == "money" else None
            if kind == "money" and not unit:
                continue
            seen.add((name, p.id))
            value = v * IN_MILLION[unit] if unit else v
            out.append(Fact("financials", name, _tidy(value, kind), _shown(r.cells[j], unit), t.page, r.quote, p.id, period_end=p.end, months=p.months, weight=weight,
                            problem=(why := doubt(t, j, r.cells[j])), unsure=bool(why)))
    return out


def _eps_under(section: str, label: str) -> tuple[str, str] | None:
    """"Earnings per equity share:" with "Basic" and "Diluted" on the lines under it."""
    if re.search(r"per (?:equity )?share|\beps\b", section, re.I) and (m := re.search(r"\b(basic|diluted)\b", label, re.I)):
        return f"{m.group(1).lower()}Eps", "each"
    return None


def _tidy(v: Decimal, kind: str):
    if kind == "count":
        return int(v)
    return v.quantize(Decimal("0.0001")).normalize() if v else Decimal(0)


def _shown(cell: str, unit: str | None) -> str:
    return f"{cell} {unit}".strip() if unit and unit != "rupee" else cell


def _misread_columns(facts: list[Fact]) -> list[Fact]:
    """A summary whose figures all match the statements, but one year along, has its headings misread:
    drop it, or every one of its figures would be reported as a contradiction."""
    sure: dict[str, dict[str, object]] = defaultdict(dict)
    for f in facts:
        if f.weight >= 3:
            sure[f.period].setdefault(f.field, f.value)
    columns: dict[tuple, list[Fact]] = defaultdict(list)
    for f in facts:
        columns[f.page, f.period, f.weight].append(f)
    out = []
    for (_, period, weight), col in columns.items():
        def fits(p: str, col=col) -> int:
            return sum(1 for f in col if f.field in sure[p] and abs(Decimal(str(sure[p][f.field])) - Decimal(str(f.value))) < Decimal("0.02"))
        if weight < 3 and not fits(period) and any(fits(p) >= 2 for p in list(sure) if p != period):
            continue
        out += col
    return out


def _sums(facts: list[Fact], found: list[Table]) -> list[Fact]:
    """Totals a statement leaves out: borrowings and trade payables are printed in two rows each."""
    have = {(f.field, f.period) for f in facts}
    out: list[Fact] = []
    for t in found:
        when = period_of(t)
        if not t.unit or not any(when):
            continue
        long_, short = _row(t, r"(?:long[- ]term|non[- ]current) borrowings?"), _row(t, r"(?:short[- ]term|current) borrowings?")
        small, other = _row(t, r"total outstanding dues (?:of|to) micro.*"), _row(t, r"total outstanding dues (?:other than|of creditors other|to others|of other).*")
        for name, a, b in (("totalBorrowingsMn", long_, short), ("tradePayablesMn", small, other)):
            if not a or not b:
                continue
            for j, p in enumerate(when):
                x, y = (amount(a.cells[j]), amount(b.cells[j])) if p else (None, None)
                if x is None or y is None or (name, p.id) in have:
                    continue
                have.add((name, p.id))
                out.append(Fact("financials", name, _tidy((x + y) * IN_MILLION[t.unit], "money"),
                                f"{a.cells[j]} + {b.cells[j]} {t.unit}", t.page, f"{a.quote}\n{b.quote}", p.id, period_end=p.end, months=p.months, how="added", weight=3))
    return out


def _row(t: Table, rx: str) -> Row | None:
    return next((r for r in t.rows if not r.heading and re.fullmatch(rx, label_of(r.label), re.I)), None)


def _statement(kind: str, parts: list[tuple[Table, list[Period | None]]]) -> dict | None:
    """The statement as printed, ready for the offer document. A filing prints it twice (summary and
    annexure): the fuller run of pages is taken."""
    runs: list[list[tuple[Table, list[Period | None]]]] = []
    for t, when in parts:
        if runs and t.continued and t.page - runs[-1][-1][0].page <= 1:
            runs[-1].append((t, when))
        else:
            runs.append([(t, when)])
    best = max(runs, key=lambda run: (sum(len(t.rows) for t, _ in run), run[0][0].page))
    t0, when = best[0]
    rows = []
    for t, periods in best:
        for r in t.rows:
            row: dict = {"particulars": r.label, "indent": 0, "emphasis": bool(re.match(r"\W*(?:[IVX]+\W+)?(?:total|net cash|net (?:increase|profit)|profit)", r.label, re.I))}
            if not r.heading:
                row["values"] = {p.id: (float(v) if (v := amount(c)) is not None else None) for p, c in zip(periods, r.cells) if p}
            rows.append(row)
    first: dict[int, str] = {}                      # a line of figures on each page, to find the table by
    for t, _ in best:
        if t.page not in first and (line := next((r.quote for r in t.rows if not r.heading), None)):
            first[t.page] = line
    unit = {"lakh": "₹ in lakhs", "crore": "₹ in crores", "million": "₹ mn", "thousand": "₹ in thousands", "hundred": "₹ in hundreds", "rupee": "₹"}[t0.unit]
    return {"title": STATEMENTS[kind][0], "unit": unit, "rows": rows,
            "pages": sorted(first), "quotes": [first[p] for p in sorted(first)], "periods": [p.id for p in when if p], "ties": _ties(kind, rows),
            "unsure": [f"{r.label}: {c}" for t, _ in best for r in t.rows for j, c in enumerate(r.cells) if c and doubt(t, j, c)][:40]}


def _ties(kind: str, rows: list[dict]) -> list[dict]:
    """Arithmetic that must hold if the statement was read right, and that an examiner will redo."""
    def value(rx: str, p: str):
        for r in rows:
            if re.fullmatch(rx, label_of(r["particulars"]), re.I) and (v := r.get("values", {}).get(p)) is not None:
                return Decimal(str(v))
        return None
    ps = sorted({p for r in rows for p in r.get("values", {})})
    if kind == "balanceSheet":
        sums = [("total assets = equity and liabilities", [r"total assets"], [r"total (?:equity|liabilit)\w*(?: ?(?:and|&) ?\w+)*"])]
    elif kind == "profitAndLoss":
        sums = [("revenue + other income = total income", [r"total (?:income|revenue)"], [r"(?:total )?revenue from operations?", r"other income"])]
    else:
        sums = [("the three cash flows = change in cash", [r"net (?:increase|change|decrease).*cash.*"], [
            rf"{_FLOW}{k} activit\w*(?: \(?[abc]\)?)?" for k in ("operating", "investing", "financing")])]
    out = []
    for name, left, right in sums:
        for p in ps:
            a, b = [value(rx, p) for rx in left], [value(rx, p) for rx in right]
            if None not in a + b:
                out.append({"check": name, "period": p, "ok": abs(sum(a) - sum(b)) <= Decimal("0.05"), "left": float(sum(a)), "right": float(sum(b))})
    return out
