"""The merchant banker's review (see ipo_setu.review.workspace)."""
from __future__ import annotations

import functools

from fastapi import APIRouter, Body, HTTPException

from ..knowledge.store import NotFound
from ..policy import watch
from ..review.workspace import Reviews, altered_at, gate
from .common import Text, Workspace, issuer, library

router = APIRouter(prefix="/api/review", tags=["review"])


@functools.lru_cache(maxsize=1)
def reviews() -> Reviews:
    return Reviews(library())


def _reply(do, *args, **kw) -> dict:
    try:
        session = do(*args, **kw)
    except NotFound as e:
        raise HTTPException(404, detail=str(e))
    except ValueError as e:
        raise HTTPException(409 if do == reviews().certify else 422, detail=str(e))
    return {**session, "gate": gate(session), "recordIntact": altered_at(session["audit"]) is None,
            "lawChanges": [{k: d[k] for k in ("source", "title", "on", "why", "refs")} for d in watch.doubts()]}


@router.post("/init")
def open_review(payload: dict, reset: bool = False, wid: str = Workspace):
    """Start the review of this draft, or bring it up to date. Body: the issuer. Chapters whose text changed
    since they were approved go back for review. `?reset=true` starts again."""
    return _reply(reviews().open, wid, issuer(payload), reset=reset)


@router.get("/{sid}")
def get_review(sid: str, wid: str = Workspace):
    return _reply(reviews().get, wid, sid)


@router.post("/{sid}/section/{section_id}")
def review_section(sid: str, section_id: str, status: Text | None = Body(None), comment: Text | None = Body(None, max_length=4000),
                   actor: Text = Body("reviewer", max_length=120), wid: str = Workspace):
    return _reply(reviews().update_section, wid, sid, section_id, status=status, comment=comment, actor=actor)


@router.post("/{sid}/checklist/{item_id}")
def review_checklist(sid: str, item_id: str, checked: bool = Body(...), actor: Text = Body("reviewer", max_length=120),
                     wid: str = Workspace):
    return _reply(reviews().tick, wid, sid, item_id, checked, actor=actor)


@router.post("/{sid}/certify")
def certify(sid: str, actor: Text = Body("reviewer", max_length=120), company: dict | None = Body(None, alias="issuer"),
            wid: str = Workspace):
    """Record the certification. Send the issuer as it is now, so what is certified is what will be filed."""
    if company:
        _reply(reviews().open, wid, issuer(company))
    return _reply(reviews().certify, wid, sid, actor=actor)
