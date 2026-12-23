"""The merchant banker's review: sign-off chapter by chapter, the statutory checklist, a record of who did what.

IPO Setu assembles and checks. The merchant banker reviews, certifies and signs, and this keeps that
accountability intact in three ways:

  * an approval belongs to the words that were approved. When the data changes, the chapters whose text
    changed go back for review, the others stay approved, and a certification is withdrawn;
  * the checklist restates the certificate the banker actually signs (Schedule V, Forms A and G), item by
    item, with the results of our checks beside it;
  * each entry in the record is sealed with a hash of everything before it, so a later edit shows.
"""
from __future__ import annotations

import datetime
import functools
import hashlib
import json
import secrets
from pathlib import Path

from .. import cache
from ..docgen import preview
from ..docgen.prospectus import OUTLINE, issue_title
from ..knowledge.store import NotFound, Store
from ..model import Issuer
from ..policy.registry import touches
from ..validation.engine import run_all, summary

VALID_STATUS = ("pending", "in_review", "approved", "flagged")
_CHECKLIST = Path(__file__).resolve().parents[2] / "data" / "due_diligence.json"


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


@functools.lru_cache(maxsize=1)
def checklist() -> tuple[dict, ...]:
    return tuple(json.loads(_CHECKLIST.read_text("utf-8"))["items"])


class Reviews:
    """Reviews are kept with the company's documents, behind the same key, and are erased with them."""

    def __init__(self, library: Store):
        self.library = library

    # ------------------------------------------------------------------ opening

    def open(self, wid: str, iss: Issuer, *, actor: str = "system", reset: bool = False) -> dict:
        """Start a review, or bring the one in progress up to date with the data as it is now."""
        now = _state_of(iss)
        old = None if reset else next(iter(self.library.records(wid, "review")), None)
        sid = old["id"] if old else secrets.token_hex(8)
        if reset:
            self.library.forget(wid, "review")

        def bring_up_to_date(session: dict | None) -> dict:
            if session is None:
                session = {"id": sid, "createdAt": _now(), "sections": [], "checklist": [], "audit": []}
                _log(session, actor, "init", f"Review started for {now['issuer']} ({now['docType']}).")
            changed = session.get("dataKey") not in (None, now["dataKey"])
            session.update({k: now[k] for k in ("issuer", "cin", "docType", "validation", "dataKey", "lawAsOn")})
            _merge_sections(session, now["sections"], actor)
            _merge_checklist(session, now["validation"]["findings"])
            if changed and session.get("certifiedAt"):
                _log(session, actor, "certification_withdrawn",
                     f"The data changed after {session['certifiedBy']} certified on {session['certifiedAt'][:10]}. Certify again.")
                session["certifiedAt"] = session["certifiedBy"] = None
            return session
        return self.library.change(wid, "review", sid, bring_up_to_date)

    def get(self, wid: str, sid: str) -> dict:
        return self._existing(self.library.record(wid, "review", sid))

    @staticmethod
    def _existing(session: dict | None) -> dict:
        if session is None:
            raise NotFound("No such review in this workspace.")
        return session

    # ------------------------------------------------------------------ reviewing

    def update_section(self, wid: str, sid: str, section_id: str, *, status: str | None = None,
                       comment: str | None = None, actor: str = "reviewer") -> dict:
        if status is not None and status not in VALID_STATUS:
            raise ValueError(f"The status must be one of {', '.join(VALID_STATUS)}.")

        def update(session):
            sec = _item(self._existing(session)["sections"], section_id, "chapter")
            if status is not None:
                before, sec["status"] = sec["status"], status
                sec.update(updatedAt=_now(), updatedBy=actor, approvedText=sec["text"] if status == "approved" else None)
                _log(session, actor, "section_status", f"{sec['num']}. {sec['title']}: {before} → {status}.")
            if comment and comment.strip():
                sec["comments"].append({"author": actor, "text": comment.strip()[:4000], "at": _now()})
                _log(session, actor, "section_comment", f"Comment on {sec['num']}. {sec['title']}.")
            return session
        return self.library.change(wid, "review", sid, update)

    def tick(self, wid: str, sid: str, item_id: str, checked: bool, *, actor: str = "reviewer") -> dict:
        def update(session):
            item = _item(self._existing(session)["checklist"], item_id, "checklist item")
            item.update(checked=bool(checked), checkedBy=actor if checked else None, checkedAt=_now() if checked else None)
            _log(session, actor, "checklist", f"{item['ref']}: {'confirmed' if checked else 'confirmation removed'} — {item['text']}")
            return session
        return self.library.change(wid, "review", sid, update)

    def certify(self, wid: str, sid: str, *, actor: str = "reviewer") -> dict:
        """Record the certification. Refused, and the refusal recorded, unless everything is done."""
        blockers: list[str] = []

        def update(session):
            blockers[:] = gate(self._existing(session))["blockers"]
            if blockers:
                _log(session, actor, "certify_blocked", f"Certification refused: {', '.join(blockers)}.")
            else:
                session.update(certifiedAt=_now(), certifiedBy=actor)
                _log(session, actor, "certified",
                     f"Due diligence certified for the draft with fingerprint {session['dataKey']}, "
                     f"checked against the regulations as on {session['lawAsOn']}.")
            return session
        session = self.library.change(wid, "review", sid, update)
        if blockers:
            raise ValueError("; ".join(blockers))
        return session


# ---------------------------------------------------------------------- pieces

def _state_of(iss: Issuer) -> dict:
    """Everything about the draft that a review depends on."""
    from ..knowledge.law import library as law
    findings = run_all(iss)
    texts = preview.fingerprints(preview.render(iss)["blocks"])
    sections = [{"title": issue_title(iss, t), "group": group, "text": ""} for group, titles in OUTLINE.items() for t in titles]
    for n, s in enumerate(sections, 1):
        s.update(id=f"ch-{n}", num=n, text=texts.get(n, ""))
    return {"issuer": iss.identity.get("legalName", ""), "cin": iss.identity.get("cin"), "docType": iss.doc_name,
            "validation": {"summary": summary(findings), "findings": [f.to_dict() for f in findings]}, "sections": sections,
            "dataKey": cache.issuer_key(iss.d)[:16], "lawAsOn": law().sources["icdr-2018"]["as_of"]}


def _merge_sections(session: dict, now: list[dict], actor: str) -> None:
    before = {s["title"]: s for s in session["sections"]}
    reopened, merged = [], []
    for s in now:
        old = before.get(s["title"], {})
        row = {"status": "pending", "comments": [], "updatedAt": None, "updatedBy": None, "approvedText": None, **old, **s}
        row["changed"] = bool(old.get("changed")) and row["status"] != "approved"
        if row["status"] == "approved" and row["approvedText"] != s["text"]:
            row.update(status="in_review", changed=True, approvedText=None)
            reopened.append(f"{s['num']}. {s['title']} (approved by {old.get('updatedBy')})")
        merged.append(row)
    session["sections"] = merged
    if reopened:
        _log(session, actor, "text_changed", "The text changed after approval, so these need another look: " + "; ".join(reopened) + ".")


def _merge_checklist(session: dict, findings: list[dict]) -> None:
    before = {i["id"]: i for i in session["checklist"]}
    session["checklist"] = [{
        "checked": False, "checkedBy": None, "checkedAt": None,
        **{k: v for k, v in before.get(i["id"], {}).items() if k.startswith("checked")},
        "id": i["id"], "text": i["text"], "ref": i["ref"], "citation": f"SEBI ICDR Regulations, {i['ref']}",
        "findings": [{"rule_id": f["rule_id"], "severity": f["severity"], "title": f["title"]} for f in findings
                     if any(touches(a.split("#")[-1], c) for a in f["refs"] for c in i["checks"])],
    } for i in checklist()]


def _item(rows: list[dict], id: str, what: str) -> dict:
    row = next((r for r in rows if r["id"] == id), None)
    if row is None:
        raise NotFound(f"No such {what} in this review.")
    return row


def _log(session: dict, actor: str, action: str, detail: str) -> None:
    entry = {"at": _now(), "actor": (actor or "reviewer").strip()[:120], "action": action, "detail": detail}
    entry["hash"] = _seal(session["audit"][-1]["hash"] if session["audit"] else "", entry)
    session["audit"].append(entry)


def _seal(before: str, entry: dict) -> str:
    said = json.dumps({k: entry[k] for k in ("at", "actor", "action", "detail")}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256((before + said).encode()).hexdigest()


def altered_at(audit: list[dict]) -> int | None:
    """The first entry that no longer matches its seal, or None when the record is intact."""
    before = ""
    for n, entry in enumerate(audit):
        if entry.get("hash") != _seal(before, entry):
            return n
        before = entry["hash"]
    return None


def gate(session: dict) -> dict:
    """Whether the draft can be certified and, if not, everything that stands in the way."""
    secs, ticks = session["sections"], session["checklist"]
    counts = session["validation"]["summary"]["counts"]
    n = {s: sum(1 for x in secs if x["status"] == s) for s in VALID_STATUS}
    waiting = n["pending"] + n["in_review"]
    open_items = sum(1 for i in ticks if not i["checked"])
    red, needed = counts.get("RED", 0), counts.get("NEEDS_INPUT", 0)

    def some(k: int, one: str, many: str) -> str:
        return f"{k} {one if k == 1 else many}"
    blockers = [text for k, text in [
        (n["flagged"], some(n["flagged"], "chapter flagged", "chapters flagged")),
        (waiting, some(waiting, "chapter not yet approved", "chapters not yet approved")),
        (open_items, some(open_items, "due-diligence item open", "due-diligence items open")),
        (red, some(red, "check failing", "checks failing")),
        (needed, some(needed, "answer missing", "answers missing"))] if k]         # not a failure: a question still open
    return {"ready": not blockers, "blockers": blockers, "approved": n["approved"], "flagged": n["flagged"], "pending": waiting,
            "sectionsTotal": len(secs), "checklistDone": len(ticks) - open_items, "checklistTotal": len(ticks),
            "redFindings": red, "needsInput": needed}
