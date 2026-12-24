"""Search the company's own answers: the data model itself, said in words.

"What is our authorised capital?" is answered neither by the law nor by a file but by what the
company has already entered. Each value keeps its path, so the screen can open the field and show
who entered it and from which document it was read.
"""
from __future__ import annotations

import re

from . import query as Q
from .rank import fiscal_years, is_column_word
from .textnorm import fold

_SECTION = {"identity": "Company details", "offer": "The issue", "intermediaries": "Appointed intermediaries",
            "business": "Your business", "financials": "Restated financials", "capitalStructure": "Capital structure",
            "people": "Directors and promoters", "objects": "Objects of the issue", "legal": "Litigation and approvals"}
_LABEL = {"patMn": "profit after tax", "pbtMn": "profit before tax", "ebitdaMn": "EBITDA", "authorizedCapitalMn": "authorised capital",
          "waca": "average cost of acquisition", "cin": "CIN", "din": "DIN", "frn": "firm registration number",
          "faceValue": "face value per share", "statesCount": "number of states", "legalName": "registered company name"}
_ALSO = {"revenueFromOperationsMn": "turnover sales", "totalBorrowingsMn": "debt loans", "cin": "corporate identity number",
         "din": "director identification number", "patMn": "net profit", "sharesOutstanding": "paid up issued"}
_SKIP = {"meta", "assets", "evidence", "industry", "kpis"}      # kpis repeat the restated figures
_NAMES = ("name", "legalName", "label", "periodId", "particulars", "sellerName", "firmName", "title")
_LISTS = {"periods", "holders", "items", "directors", "promoters", "kmp", "facilities"}     # said by the item's own name
_COUNTS = {"directors", "promoters", "holders", "kmp", "facilities", "employees", "leadManagers"}


def facts(issuer: dict) -> list[dict]:
    out: list[dict] = []

    def walk(node, path: str, section: str, trail: list[str]) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k not in _SKIP:
                    walk(v, f"{path}.{k}", section, [*trail, k])
        elif isinstance(node, list):
            if trail and trail[-1] in _COUNTS and node and isinstance(node[0], dict):
                out.append({"path": path, "section": section, "label": f"number of {say(trail[-1])}", "of": "", "value": len(node), "also": ""})
            for i, v in enumerate(node):
                name = next((str(v[n]) for n in _NAMES if v.get(n)), "") if isinstance(v, dict) else ""
                walk(v, f"{path}[{i}]", section, [*trail[:-1], trail[-1], f"\0{name}"] if trail else [f"\0{name}"])
        elif node not in (None, "") and trail and len(str(node)) <= 400:
            of = next((t[1:] for t in reversed(trail) if t.startswith("\0") and t[1:]), "")
            keys = [t for t in trail if not t.startswith("\0")]
            parent = [say(k) for k in keys[-2:-1] if k not in _LISTS]
            out.append({"path": path, "section": section, "of": of, "value": node, "label": " ".join([*parent, say(keys[-1])]),
                        "also": _ALSO.get(keys[-1], "")})
    for top, node in issuer.items():
        if top not in _SKIP:
            walk(node, top, _SECTION.get(top, top), [])
    return out


def say(key: str) -> str:
    if key in _LABEL:
        return _LABEL[key]
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", re.sub(r"(?:Mn|Rs)$", "", key).replace("Pct", " percent")).lower()


def search(issuer: dict, q: Q.Query, k: int = 4) -> list[dict]:
    """The answers that fit the whole question. A half match is worse than none here."""
    line = [u for u in q.units if not is_column_word(u) and not set(u) <= {"company", "issuer", "name", "names"}]
    if not line or q.refs or q.foreign:
        return []
    years = fiscal_years(fold(q.text), loose=True)
    found = []
    for f in facts(issuer):
        words = Q.tokens(f"{f['label']} {f['also']} {f['of']}")
        if not all(any(_same(w, x) for x in words) for u in line for w in _content(u)):
            continue
        of = fiscal_years(fold(f["of"]), loose=True)
        if years and of and not years & of:
            continue
        extra = sum(not any(_same(w, x) for u in line for w in u) for x in Q.tokens(f["label"]))
        score = 1 / (1 + 0.15 * extra) + (0.3 if q.expects == "name" and f["path"].lower().endswith("name") else 0)
        found.append((score, f))
    found.sort(key=lambda x: -x[0])
    return [{**f, "score": round(s, 3), "shown": shown(f)} for s, f in found[:k] if s >= 0.4]


def _content(unit: tuple[str, ...]) -> list[str]:
    return [w for w in unit if w not in Q._STOP] or list(unit)


def _same(a: str, b: str) -> bool:
    """The same word, give or take an ending. "reg" is not "registrar"."""
    n = min(len(a), len(b))
    return a == b or (n >= 5 and a[:n - 1] == b[:n - 1] and abs(len(a) - len(b)) <= 3)


def shown(f: dict) -> str:
    from ..model import money
    v, key = f["value"], f["path"].rsplit(".", 1)[-1]
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, (int, float)):
        if key.endswith("Mn"):
            return money(v)
        if key.endswith("Pct"):
            return f"{v:g}%"
        return f"{v:,}" if isinstance(v, int) else f"{v:,.2f}"
    return str(v)
