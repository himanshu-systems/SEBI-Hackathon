"""Numeric audit — the 'zero-hallucinated-numbers' guardrail.

Every figure in an AI-drafted narrative must trace to the issuer's data. The
narrative engine emits prose in which each figure is a ``{{factId}}`` token drawn
from a fact sheet; after the tokens are rendered to their formatted values we know
the exact character span each figure occupies (a *fact span*). This module then
re-scans the rendered prose for ANY numeric literal and classifies it:

  * sourced    — the literal lies inside a fact span → provably from the data model
  * benign     — a date, fiscal-year or structural count ("top 10") → not a metric
  * unsourced  — a number the model wrote directly, tied to nothing → a HALLUCINATION

Unsourced literals are the audit's whole point: they are exactly the invented
numbers a regulator-grade tool must never ship. The audit is deterministic and
runs with no API key, so the guarantee holds even in the keyless demo.
"""
from __future__ import annotations

import re

# A numeric literal: a run of digits with proper thousands-grouping (a comma must be
# followed by exactly three digits, so a trailing "2026," yields "2026"), optional
# decimals and a trailing percent. Leading ₹ / Rs. wrap the digits and are separate.
_NUM_RE = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?%?")

_MONTHS = (r"(?:January|February|March|April|May|June|July|August|September|"
           r"October|November|December)")

# Spans that are numeric but are NOT metrics: calendar/fiscal dates and structural
# counts. Their whole match is treated as benign so their digits are never flagged.
_BENIGN_RES = [
    re.compile(rf"{_MONTHS}\s+\d{{1,2}},\s*\d{{4}}"),          # March 31, 2026
    re.compile(rf"\d{{1,2}}\s+{_MONTHS}\s+\d{{4}}"),           # 31 March 2026
    re.compile(r"Fiscals?\s+\d{4}(?:\s*,\s*\d{4})*(?:\s+and\s+\d{4})?"),  # Fiscals 2026, 2025 and 2024
    re.compile(r"FY\s?\d{2,4}"),                               # FY2026 / FY 26
    re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)"),                # a bare year
    re.compile(r"top\s+(?:\d{1,3}|ten|five|four|three|two|one)", re.IGNORECASE),  # top 10 customers
    re.compile(r"IATF\s*\d+(?::\d+)?", re.IGNORECASE),         # standard numbers, e.g. IATF 16949:2016
    re.compile(r"Ind\s*AS\s*\d+", re.IGNORECASE),              # accounting-standard numbers
    re.compile(r"\d+XL\b", re.IGNORECASE),                     # garment size codes: 3XL, 7XL
]


def _covers(spans: list[tuple[int, int]], a: int, b: int) -> bool:
    return any(s <= a and b <= e for s, e in spans)


def audit(rendered: str, fact_spans: list[dict]) -> dict:
    """Classify every numeric literal in ``rendered``.

    ``fact_spans`` is a list of ``{start, end, factId, source, value, label}`` for
    the substrings that were rendered from fact tokens. Returns a summary dict with
    per-literal findings and counts.
    """
    src = [(sp["start"], sp["end"]) for sp in fact_spans]
    benign: list[tuple[int, int]] = []
    for rx in _BENIGN_RES:
        for m in rx.finditer(rendered):
            benign.append(m.span())

    findings = []
    sourced = unsourced = benign_ct = 0
    for m in _NUM_RE.finditer(rendered):
        a, b = m.span()
        lit = m.group()
        if _covers(src, a, b):
            sourced += 1  # counted via fact spans below; skip literal-level noise
            continue
        if _covers(benign, a, b):
            benign_ct += 1
            continue
        unsourced += 1
        findings.append({
            "literal": lit,
            "start": a, "end": b,
            "context": _context(rendered, a, b),
        })

    # 'sourced' figure count = fact spans whose rendered value actually contains a digit
    sourced = sum(1 for sp in fact_spans if any(c.isdigit() for c in sp.get("value", "")))
    return {
        "sourced": sourced,
        "unsourced": unsourced,
        "benign": benign_ct,
        "clean": unsourced == 0,
        "verdict": "ALL FIGURES TRACED TO SOURCE" if unsourced == 0
                   else f"{unsourced} UNSOURCED FIGURE{'S' if unsourced != 1 else ''} — HALLUCINATION FLAGGED",
        "findings": findings,
    }


def _context(text: str, a: int, b: int, pad: int = 34) -> str:
    lo, hi = max(0, a - pad), min(len(text), b + pad)
    pre = "…" if lo > 0 else ""
    post = "…" if hi < len(text) else ""
    return f"{pre}{text[lo:a]}«{text[a:b]}»{text[b:hi]}{post}"


def segments(rendered: str, fact_spans: list[dict], unsourced: list[dict]) -> list[dict]:
    """Split ``rendered`` into typed segments for the UI: 'plain', 'sourced'
    (green, carries provenance), 'unsourced' (red). Sourced/unsourced spans never
    overlap (unsourced are, by construction, outside every fact span)."""
    marks = []
    for sp in fact_spans:
        marks.append((sp["start"], sp["end"], "sourced", sp))
    for f in unsourced:
        marks.append((f["start"], f["end"], "unsourced", f))
    marks.sort(key=lambda m: m[0])

    out = []
    pos = 0
    for start, end, kind, meta in marks:
        if start < pos:        # defensive: skip any accidental overlap
            continue
        if start > pos:
            out.append({"kind": "plain", "text": rendered[pos:start]})
        seg = {"kind": kind, "text": rendered[start:end]}
        if kind == "sourced":
            seg.update(factId=meta.get("factId"), source=meta.get("source"),
                       label=meta.get("label"))
        out.append(seg)
        pos = end
    if pos < len(rendered):
        out.append({"kind": "plain", "text": rendered[pos:]})
    return out
