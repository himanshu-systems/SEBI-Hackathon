"""The law as it stands, what is about to change, and what changed since we last looked."""
from __future__ import annotations

import datetime as dt
import hmac
import os
import threading

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query

from .. import cache
from ..knowledge.answer import LONGEST
from ..knowledge.law import library
from ..policy import compare as compare_mod
from ..policy import registry, watch
from .common import Text, issuer

router = APIRouter(prefix="/api/law", tags=["law"])
_checking = threading.Lock()


def approver(x_admin_key: str = Header("", description="The server's ADMIN_KEY")) -> None:
    """Changing the law everybody here is checked against needs the key set on the server."""
    key = os.environ.get("ADMIN_KEY", "")
    if not key:
        raise HTTPException(403, detail="Approvals are switched off on this server. Set ADMIN_KEY to allow them.")
    if not hmac.compare_digest(key.encode(), x_admin_key.encode()):
        raise HTTPException(403, detail="That key does not allow approvals.")


@router.get("/sources")
def sources():
    """Every text the answers come from, with the date it speaks to."""
    seen = watch.state()
    return {"checkedAt": seen["checkedAt"], "problem": seen["problem"], "sources": [
        {**{k: s[k] for k in ("id", "title", "short", "kind", "status", "as_of", "page", "url", "passages")},
         "latest": seen["sources"].get(s["id"], {}).get("latest", ""), "newer": seen["sources"].get(s["id"], {}).get("newer", False),
         "problem": seen["sources"].get(s["id"], {}).get("problem", "")} for s in library().sources.values()]}


@router.post("/search")
def search(question: Text = Body(..., min_length=1, max_length=LONGEST), k: int = Body(6, ge=1, le=30), everything: bool = Body(False)):
    """Passages of the law, of what is coming, and of the project's notes, kept apart."""
    return {name: v for name, v in library().search(question, k, everything=everything).items() if name != "query"}


@router.get("/provision")
def provision(source: Text, ref: Text = Query(..., max_length=200)):
    """The words of one provision, the numbers it sets, the checks that use it and any change on its way. ``ref`` may be written
    the way people write it; the reply says which provision was understood."""
    law = library()
    if source not in law.sources:
        raise HTTPException(404, detail="There is no such source.")
    typed = ref
    ref, absent = law.meant(source, typed)
    gone = law.omitted(source, absent or typed) if absent or not ref else None
    if not ref and not gone:
        raise HTTPException(404, detail=f"{law.sources[source]['short']} has no {typed}.")
    if not ref:
        return {"ref": gone["ref"], "absent": "", "omitted": gone, "before": gone["before"], "after": gone["after"], "whole": "", "passages": [],
                "numbers": [], "coming": [], "checks": []}
    found = law.find(source, ref)
    refs = list(dict.fromkeys([ref, *(x for i in found for x in law.rows[i]["refs"])]))
    return {"ref": ref, "absent": absent, "omitted": gone, **law.around(found, ref), "passages": [law.present(i) for i in found],
            "numbers": registry.numbers(ref) if source == "icdr-2018" else [],
            "coming": registry.coming(ref) if source == "icdr-2018" else [],
            "checks": compare_mod.rules_for([f"{source}#{r}" for r in refs])}


@router.get("/contents")
def contents(source: Text):
    """The chapters and schedules of a text and what each provision in them is about, to leaf through."""
    law = library()
    if source not in law.sources:
        raise HTTPException(404, detail="There is no such source.")
    return {"parts": law.contents(source)}


@router.get("/numbers")
def numbers():
    """Every limit the checks use, with the words of the law it comes from, today and under the approved framework."""
    soon = {p["id"]: p for p in registry.parameters(registry.Regime(upcoming=True))}
    return {"numbers": [{**p, "then": soon[p["id"]]["value"], "changes": soon[p["id"]].get("change", "")} for p in registry.parameters()],
            "approvals": registry.updates()}


@router.get("/changes")
def changes():
    """What SEBI's Board has approved and the Gazette has not yet notified."""
    return {"changes": registry.changes(), "transition": registry.transition()}


@router.post("/compare")
def compare(payload: dict):
    """The same company checked under today's law and under the approved framework. Body: the issuer."""
    return cache.memo("compare", payload, lambda: compare_mod.compare(issuer(payload)))


@router.get("/updates")
def updates():
    """What the watcher found: newer texts, the words and numbers they change, and news worth reading."""
    return {**watch.state(), "inDoubt": watch.doubts(), "checking": _checking.locked(),
            "canApprove": bool(os.environ.get("ADMIN_KEY")), "watching": os.environ.get("LAW_WATCH", "on").lower() not in
            ("off", "0", "no", "false")}


@router.post("/updates/check", status_code=202)
def check_now():
    """Look at SEBI's site now. At most once in ten minutes."""
    last = watch.state()["checkedAt"]
    if last and dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(last) < dt.timedelta(minutes=10):
        return {"started": False, "checkedAt": last}
    if not _checking.acquire(blocking=False):
        return {"started": False, "checkedAt": last}

    def run() -> None:
        try:
            watch.check()
        finally:
            _checking.release()
    threading.Thread(target=run, name="law-check", daemon=True).start()
    return {"started": True, "checkedAt": last}


@router.post("/updates/{source}/adopt", dependencies=[Depends(approver)])
def adopt(source: str, by: Text = Body(..., embed=True, max_length=120)):
    """Use the newer text from now on. Records who read the change."""
    try:
        return watch.adopt(source, by)
    except KeyError:
        raise HTTPException(404, detail="There is no newer text waiting for this source.")
    except ValueError as e:
        raise HTTPException(422, detail=str(e))


@router.post("/numbers/{pid}", dependencies=[Depends(approver)])
def approve(pid: str, value: float | None = Body(...), effective: Text = Body(...), quote: Text = Body(..., max_length=2000),
            source: Text = Body(..., max_length=300), by: Text = Body(..., max_length=120)):
    """Record a new value for one number. Refused unless the quotation states it."""
    try:
        return registry.approve(pid, value, effective=effective, quote=quote, source=source, by=by)
    except KeyError:
        raise HTTPException(404, detail="There is no such number.")
    except ValueError as e:
        raise HTTPException(422, detail=str(e))
