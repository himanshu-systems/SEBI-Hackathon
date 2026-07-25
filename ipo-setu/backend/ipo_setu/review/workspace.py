"""Reviewer workspace state: section-wise sign-off, a due-diligence checklist mapped
to the SEBI ICDR Schedule V certificate, and an append-only audit trail.

A review session is created from an issuer, seeded with the offer document's chapters
(as review items), the standard due-diligence checklist, and the current output of the
validation engine so the banker sees every citation-backed flag in one place. Every
mutation — approving a section, flagging it, ticking a checklist item — appends an
immutable audit entry (actor, action, timestamp). Sessions persist as JSON so the
trail survives a restart.

This preserves exactly the accountability chain SEBI's problem statement protects:
IPO Setu assembles and checks; the merchant banker reviews, certifies and signs.
"""
from __future__ import annotations

import datetime
import json
import re
import threading
from pathlib import Path

from ..model import Issuer
from ..validation.engine import run_all, summary
from ..docgen.prospectus import TOC

_DIR = Path(__file__).resolve().parents[1].parent / "data" / "reviews"
_LOCK = threading.Lock()

VALID_STATUS = ("pending", "in_review", "approved", "flagged")


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _slug(s: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", (s or "").lower())).strip("-")


# ---- review sections derived from the offer-document chapter structure ------

def _sections_from_toc() -> list[dict]:
    out, group = [], "General"
    for title, num in TOC:
        if num is None:
            group = title
        else:
            out.append({"id": f"ch-{num}", "num": num, "title": title, "group": group})
    return out


# ---- due-diligence checklist (SEBI ICDR Schedule V / Chapter IX) -------------

DD_CHECKLIST = [
    ("dd-1", "Due diligence certificate in the format prescribed under Schedule V has been / will be filed "
             "with the draft offer document.", "SEBI ICDR Schedule V; Reg 246(3)"),
    ("dd-2", "The issuer is eligible to make the offer under Chapter IX and satisfies the conditions of "
             "Regulation 230.", "ICDR Reg 229 & 230"),
    ("dd-3", "Minimum promoters' contribution and lock-in requirements are complied with.", "ICDR Reg 236 & 238"),
    ("dd-4", "The objects of the offer and the means of finance have been verified; no proceeds are applied to "
             "repay loans to promoters/related parties; GCP is within the cap.", "ICDR Reg 230; SME GCP cap"),
    ("dd-5", "Restated financial information has been examined by a peer-reviewed statutory auditor and the "
             "restatement is in accordance with the ICDR and the ICAI Guidance Note.", "ICDR Schedule VI; ICAI GN"),
    ("dd-6", "Related-party transactions and contingent liabilities are disclosed.", "Ind AS 24; Schedule VI"),
    ("dd-7", "Outstanding litigation has been disclosed applying the board-approved materiality policy.",
             "ICDR Schedule VI (Litigation)"),
    ("dd-8", "Key Performance Indicators have been certified and approved by the Audit Committee; no KPIs "
             "were selectively disclosed to investors earlier.", "ICDR (KPI disclosure)"),
    ("dd-9", "Weighted average cost of acquisition of shares by promoters/selling shareholders is certified.",
             "ICDR (WACA)"),
    ("dd-10", "Declarations obtained that no promoter/director is debarred, a wilful defaulter or a fugitive "
              "economic offender.", "ICDR Reg 230(1); Sch VI"),
    ("dd-11", "100% underwriting is arranged and, for an SME offer, market-making for at least three years is "
              "in place.", "ICDR Reg 260; SME market making"),
    ("dd-12", "All numerical disclosures in the draft offer document tie to the audited/restated source data "
              "(supported by the IPO Setu numeric audit).", "Accuracy / no misstatement"),
]


def _checklist_items() -> list[dict]:
    return [{"id": i, "text": t, "citation": c, "checked": False, "checkedBy": None, "checkedAt": None}
            for i, t, c in DD_CHECKLIST]


# ---- store ------------------------------------------------------------------

class ReviewStore:
    def __init__(self, directory: Path = _DIR):
        self.dir = directory
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, sid: str) -> Path:
        return self.dir / f"{sid}.json"

    def _read(self, sid: str) -> dict | None:
        p = self._path(sid)
        if not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def _write(self, session: dict) -> None:
        self._path(session["id"]).write_text(json.dumps(session, ensure_ascii=False, indent=2),
                                              encoding="utf-8")

    def _audit(self, session: dict, actor: str, action: str, detail: str) -> None:
        session["audit"].append({"at": _now(), "actor": actor or "reviewer",
                                 "action": action, "detail": detail})

    # -- lifecycle ----------------------------------------------------------
    def init(self, iss: Issuer, *, actor: str = "system", reset: bool = False) -> dict:
        sid = _slug(iss.identity.get("cin") or iss.identity["legalName"])
        with _LOCK:
            existing = self._read(sid)
            if existing and not reset:
                # refresh live validation snapshot, keep review state + audit
                findings = run_all(iss)
                existing["validation"] = {"summary": summary(findings),
                                          "findings": [f.to_dict() for f in findings]}
                self._write(existing)
                return existing
            findings = run_all(iss)
            session = {
                "id": sid,
                "issuer": iss.identity["legalName"],
                "cin": iss.identity.get("cin"),
                "docType": "DRHP" if iss.is_book_built else "Draft Prospectus",
                "createdAt": _now(),
                "sections": [{**s, "status": "pending", "comments": [], "updatedAt": None,
                              "updatedBy": None} for s in _sections_from_toc()],
                "checklist": _checklist_items(),
                "validation": {"summary": summary(findings),
                               "findings": [f.to_dict() for f in findings]},
                "audit": [],
            }
            self._audit(session, actor, "init", f"Review session created for {session['issuer']} "
                        f"({session['docType']}).")
            self._write(session)
            return session

    def get(self, sid: str) -> dict | None:
        with _LOCK:
            return self._read(sid)

    def update_section(self, sid: str, section_id: str, *, status: str | None = None,
                       comment: str | None = None, actor: str = "reviewer") -> dict:
        with _LOCK:
            session = self._read(sid)
            if session is None:
                raise KeyError(sid)
            sec = next((s for s in session["sections"] if s["id"] == section_id), None)
            if sec is None:
                raise KeyError(section_id)
            if status is not None:
                if status not in VALID_STATUS:
                    raise ValueError(f"invalid status {status!r}")
                prev = sec["status"]
                sec["status"] = status
                sec["updatedAt"] = _now()
                sec["updatedBy"] = actor
                self._audit(session, actor, "section_status",
                            f"{sec['num']}. {sec['title']}: {prev} → {status}.")
            if comment:
                sec["comments"].append({"author": actor, "text": comment, "at": _now()})
                self._audit(session, actor, "section_comment",
                            f"Comment on {sec['num']}. {sec['title']}.")
            self._write(session)
            return session

    def toggle_checklist(self, sid: str, item_id: str, checked: bool,
                         actor: str = "reviewer") -> dict:
        with _LOCK:
            session = self._read(sid)
            if session is None:
                raise KeyError(sid)
            item = next((i for i in session["checklist"] if i["id"] == item_id), None)
            if item is None:
                raise KeyError(item_id)
            item["checked"] = bool(checked)
            item["checkedBy"] = actor if checked else None
            item["checkedAt"] = _now() if checked else None
            self._audit(session, actor, "checklist",
                        f"DD item {item_id} {'ticked' if checked else 'un-ticked'}.")
            self._write(session)
            return session

    def certify(self, sid: str, actor: str = "reviewer") -> dict:
        """Record a certification attempt; only allowed when the gate is met."""
        with _LOCK:
            session = self._read(sid)
            if session is None:
                raise KeyError(sid)
            g = gate(session)
            if not g["ready"]:
                self._audit(session, actor, "certify_blocked",
                            f"Certification blocked: {', '.join(g['blockers'])}.")
                self._write(session)
                raise ValueError("; ".join(g["blockers"]))
            session["certifiedAt"] = _now()
            session["certifiedBy"] = actor
            self._audit(session, actor, "certified",
                        "Merchant banker recorded due-diligence certification.")
            self._write(session)
            return session


def gate(session: dict) -> dict:
    """Compute whether the offer document is ready for certification."""
    secs = session["sections"]
    approved = sum(1 for s in secs if s["status"] == "approved")
    flagged = [s for s in secs if s["status"] == "flagged"]
    pending = [s for s in secs if s["status"] in ("pending", "in_review")]
    checked = sum(1 for i in session["checklist"] if i["checked"])
    counts = session["validation"]["summary"]["counts"]
    red = counts.get("RED", 0)
    # sessions persisted before NEEDS_INPUT existed hold a frozen 4-key counts dict
    needs_input = counts.get("NEEDS_INPUT", 0)
    blockers = []
    if flagged:
        blockers.append(f"{len(flagged)} section(s) flagged")
    if pending:
        blockers.append(f"{len(pending)} section(s) not yet reviewed")
    if checked < len(session["checklist"]):
        blockers.append(f"{len(session['checklist']) - checked} due-diligence item(s) open")
    if red:
        blockers.append(f"{red} RED validation finding(s)")
    if needs_input:
        # not a compliance failure — a disclosure the issuer has not answered yet
        blockers.append(f"{needs_input} disclosure(s) awaiting an answer")
    return {
        "ready": not blockers,
        "blockers": blockers,
        "approved": approved, "flagged": len(flagged), "pending": len(pending),
        "sectionsTotal": len(secs),
        "checklistDone": checked, "checklistTotal": len(session["checklist"]),
        "redFindings": red,
        "needsInput": needs_input,
    }


_store = ReviewStore()


def store() -> ReviewStore:
    return _store
