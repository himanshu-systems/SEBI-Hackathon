"""The law library's sources, and how a regulator's PDF becomes passages.

Used by ``scripts/build_law_corpus.py`` to build the committed corpus, and by ``policy.watch`` to read
a newly amended text and compare it with the one we have.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from . import chunker, readers, regparse

ROOT = Path(__file__).resolve().parents[2]
_S = "https://www.sebi.gov.in/"

# authority: 1 regulation or rules, 2 circular, 3 board decision, 4 consultation paper, 5 project notes
SOURCES = [
    dict(id="icdr-2018", file="icdr.pdf", unit="Reg", kind="regulation", authority=1, status="in_force",
         title="SEBI (Issue of Capital and Disclosure Requirements) Regulations, 2018", short="ICDR",
         as_of="2026-03-21", watch="Issue of Capital and Disclosure Requirements",
         page=_S + "legal/regulations/mar-2026/securities-and-exchange-board-of-india-issue-of-capital-and-"
                  "disclosure-requirements-regulations-2018-last-amended-on-march-21-2026-_100581.html",
         url=_S + "sebi_data/attachdocs/mar-2026/1774592300989.pdf"),
    dict(id="lodr-2015", file="lodr.pdf", unit="Reg", kind="regulation", authority=1, status="in_force",
         title="SEBI (Listing Obligations and Disclosure Requirements) Regulations, 2015", short="LODR",
         as_of="2026-10-15", watch="Listing Obligations and Disclosure Requirements",
         page=_S + "legal/regulations/oct-2026/securities-and-exchange-board-of-india-listing-obligations-and-"
                  "disclosure-requirements-regulations-2015-last-amended-on-october-15-2026-_105365.html",
         url=_S + "sebi_data/attachdocs/oct-2026/1792664915776.pdf"),
    dict(id="scrr-1957", file="scrr.pdf", unit="Rule", kind="rules", authority=1, status="in_force",
         title="Securities Contracts (Regulation) Rules, 1957", short="SCRR", as_of="2026-03-13",
         watch="Securities Contracts (Regulations) Rules, 1957",
         page=_S + "legal/rules/mar-2026/securities-contracts-regulation-rules-1957-last-amended-on-march-13-2026-"
                  "_100665.html",
         url=_S + "sebi_data/attachdocs/mar-2026/1774870117708.pdf"),
    dict(id="mc-icdr-2026", file="mc_icdr.pdf", kind="circular", authority=2, status="in_force",
         title="SEBI Master Circular for Issue of Capital and Disclosure Requirements", short="ICDR Master Circular",
         as_of="2026-02-09", watch="Master Circular for Issue of Capital and Disclosure Requirements",
         page=_S + "legal/master-circulars/feb-2026/master-circular-for-issue-of-capital-and-disclosure-"
                  "requirements_99611.html",
         url=_S + "sebi_data/attachdocs/feb-2026/1770636136785.pdf"),
    dict(id="mc-mb-2026", file="mc_mb.pdf", kind="circular", authority=2, status="in_force",
         title="SEBI Master Circular for Merchant Bankers", short="Merchant Bankers Master Circular",
         as_of="2026-07-14", watch="Master Circular for Merchant Bankers",
         page=_S + "legal/master-circulars/jul-2026/master-circular-for-merchant-bankers_102815.html",
         url=_S + "sebi_data/attachdocs/jul-2026/1784029390357.pdf"),
    dict(id="sebi-board-2026-12-22", file="board.pdf", kind="board_decision", authority=3, status="approved",
         title="SEBI Board Meeting decisions, 22 December 2026 (PR 85/2026)", short="SEBI Board, 22 Dec 2026",
         as_of="2026-12-22", pages=(1, 8),
         page=_S + "media-and-notifications/press-releases/dec-2026/key-decisions-taken-in-the-sebi-board-meeting-"
                  "dated-22nd-december-2026_106422.html",
         url=_S + "sebi_data/attachdocs/dec-2026/1797943932566.pdf"),
    dict(id="cp-sme-2026-10", file="consult_sme.pdf", kind="consultation", authority=4, status="proposed",
         title="Consultation Paper: review of ICDR provisions for SME initial public offers", short="SME IPO "
         "Consultation Paper, Oct 2026", as_of="2026-10-14",
         page=_S + "reports-and-statistics/reports/oct-2026/consultation-paper-on-recommendations-pursuant-to-"
                  "review-of-provisions-of-sebi-issue-of-capital-and-disclosure-requirements-regulations-2018-"
                  "related-to-initial-public-offer-by-small-and-medium-ente-_105252.html",
         url=_S + "sebi_data/attachdocs/oct-2026/1791972839578.pdf"),
    dict(id="cp-monitoring-2026-10", file="consult_mon.pdf", kind="consultation", authority=4, status="proposed",
         title="Consultation Paper: monitoring and disclosure of utilisation of issue proceeds",
         short="Monitoring Consultation Paper, Oct 2026", as_of="2026-10-13",
         page=_S + "reports-and-statistics/reports/oct-2026/consultation-paper-on-recommendations-of-the-working-"
                  "group-for-review-of-sebi-lodr-regulations-2015-review-of-framework-for-monitoring-and-"
                  "disclosure-of-utilization-of-issue-proceeds_105242.html",
         url=_S + "sebi_data/attachdocs/oct-2026/1791903548127.pdf"),
    dict(id="notes-companies-act", file="../../research/07-companies-act-scrr.md", repo=True, kind="notes",
         authority=5, status="notes", title="Project notes: Companies Act 2013 and SCRR for an SME prospectus",
         short="Project notes, Companies Act", as_of="2026-07-08", page="", url=""),
    dict(id="notes-process", file="../../docs/SME-IPO-STEPS.md", repo=True, kind="notes", authority=5,
         status="notes", title="Project notes: the steps of an SME IPO", short="Project notes, steps of an IPO",
         as_of="2026-03-21", page="", url=""),
    dict(id="notes-who-supplies", file="../../research/03-WHO-SUPPLIES-WHAT.md", repo=True, kind="notes",
         authority=5, status="notes", title="Project notes: who supplies which document", short="Project notes, "
         "who supplies what", as_of="2026-07-08", page="", url=""),
]


#: parts of the project's notes that speak of the program or its sources: no answer to a company's question
_INTERNAL = re.compile(r"IPO Setu|^.*> (?:\d+\. )?(?:Sources|Open questions)|Companion to `", re.M)


def scope_of(src: str, passage) -> str:
    """'sme' for what governs an SME issue, 'other' for the rest of the same regulation."""
    if src == "icdr-2018":
        if passage.heading.startswith("Chapter "):
            chapter = passage.heading.split(":")[0].replace("Chapter ", "")
            return "sme" if chapter in ("I", "IX", "XI-A", "XII") else "other"
        num = passage.ref.split(",")[0].replace("Schedule ", "")
        return "sme" if num in ("I", "II", "V", "VI", "IX", "X", "XI", "XII", "XIII", "XIV", "XVI", "XVI-A",
                                "XVII", "XVIII", "XIX", "XX") else "other"
    if src == "lodr-2015":
        if passage.heading.startswith("Chapter "):
            return "sme" if passage.heading.split(":")[0].replace("Chapter ", "") in ("I", "II", "III", "IV", "XI",
                                                                                     "XI-A") else "other"
        return "sme" if passage.ref.split(",")[0].replace("Schedule ", "") in ("II", "III", "V", "VI", "VII", "XII") \
            else "other"
    if src == "scrr-1957":
        n = "".join(c for c in passage.ref.replace("Rule ", "").split("(")[0] if c.isdigit())
        return "sme" if n in ("2", "19", "20", "21") else "other"
    return "sme"


def read_source(src: dict, path: Path) -> tuple[dict, list[dict]]:
    """A source's manifest entry and its passages."""
    if src.get("unit"):
        body, notes = regparse.read(path)
        got = list(chunker.provision_passages(regparse.provisions(body, unit=src["unit"]), notes))
    else:
        first, last = src.get("pages", (1, 10 ** 9))
        with readers.open_document(path) as r:
            got = list(chunker.passages(pg for pg in r.pages() if first <= pg.number <= last))
    rows = []
    for p in got:
        if len(p.text.strip()) < 25 or src["status"] == "notes" and _INTERNAL.search(f"{p.heading}\n{p.text}"):
            continue
        rows.append({"ref": p.ref, "refs": p.refs, "heading": p.heading, "text": p.text, "kind": p.kind,
                     "page": [p.page_from, p.page_to], "scope": scope_of(src["id"], p), **({"meta": p.meta}
                                                                                          if p.meta else {})})
    info = {k: src[k] for k in ("id", "title", "short", "kind", "authority", "status", "as_of", "page", "url")}
    info["watch"] = src.get("watch", "")
    info["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    info["passages"] = len(rows)
    return info, rows
