"""Approving a profile change the guide offered, and undoing it. The offer itself comes back with the guide's answer (POST /navigator/chat).

Nothing here runs unless the founder tapped "Add to my profile". The text is checked again (needs from our list, lengths capped), written through the same
cleaning as any profile save, and the previous values are kept so the last few changes can be undone."""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import founder_topics
import profile_notes as pn
from database import hub_db
from navigator import clean_startup
from .hub import require_account

router = APIRouter(tags=["profile-notes"])
log = logging.getLogger(__name__)


class ApplyIn(BaseModel):
    needs: Optional[List[str]] = Field(default=None, max_length=14)
    problem: Optional[str] = Field(default=None, max_length=pn.MAX_PROBLEM)
    goal: Optional[str] = Field(default=None, max_length=pn.MAX_GOAL)


async def _write(acc: Dict[str, Any], startup: Dict[str, Any], history: List[Dict[str, Any]]) -> Dict[str, Any]:
    clean = clean_startup(startup, age=acc.get("age"))
    clean = await founder_topics.refresh(clean, acc.get("startup"))   # same as a profile save: re-reads the description, never blocks
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"startup": clean, "startup_history": history[-pn.MAX_HISTORY:]}})
    return clean


@router.post("/navigator/note/apply")
async def note_apply(body: ApplyIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    st = acc.get("startup") or {}
    if not st.get("stage"):
        raise HTTPException(400, "Finish your startup profile first, then I can add to it.")
    try:
        new, before = pn.apply(st, body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    history = list(acc.get("startup_history") or []) + [pn.history_entry(before)]
    clean = await _write(acc, new, history)
    return {"ok": True, "needs": clean.get("needs") or [], "can_undo": True}


@router.post("/navigator/note/undo")
async def note_undo(acc: dict = Depends(require_account)) -> Dict[str, Any]:
    history = list(acc.get("startup_history") or [])
    if not history:
        raise HTTPException(400, "There is nothing to undo.")
    last = history.pop()
    clean = await _write(acc, pn.restore(acc.get("startup") or {}, last.get("before") or {}), history)
    return {"ok": True, "needs": clean.get("needs") or [], "can_undo": bool(history)}
