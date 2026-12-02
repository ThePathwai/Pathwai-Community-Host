"""Muse: the agent that prepares a founder's applications, one approval at a time.

Everything here works on the signed-in founder's own account. Nothing is sent anywhere on its own: Muse drafts, asks for what is missing,
and the founder reads, edits and approves. The rules live in agent_tasks.py; the model comes from llm.py (a setting, never a data-sharing tier).

Drafting uses the founder's profile, so it is OFF until they switch it on (account.agent_consent) and they can switch it off in settings.
A weekly allowance limits drafts per founder; every model call is written to `ai_usage` so cost per founder is measured."""
from __future__ import annotations

import logging
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import agent_tasks as at
import founder_topics
import llm
import navigator as nav
from database import hub_db
from navigator import clean_startup
from .hub import require_account
from .navigator import _all_programs

router = APIRouter(tags=["agent"])
log = logging.getLogger(__name__)
CONSENT_VERSION = "2026-12-02-agent-1"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def weekly_allowance() -> int:
    try:
        return max(0, int(os.environ.get("AGENT_WEEKLY_ALLOWANCE", "10")))
    except ValueError:
        return 10


async def _used_this_week(acc_id: str) -> int:
    since = (_now() - timedelta(days=7)).isoformat()
    return await hub_db().ai_usage.count_documents({"account_id": acc_id, "kind": "agent_draft", "at": {"$gte": since}})


def _consented(acc: Dict[str, Any]) -> bool:
    c = acc.get("agent_consent") or {}
    return bool(c.get("on"))


async def _state(acc: Dict[str, Any]) -> Dict[str, Any]:
    tasks = [t for t in (acc.get("agent_tasks") or []) if t.get("status") != "cancelled"]
    used = await _used_this_week(acc["id"])
    return {"consent": {"on": _consented(acc), "at": (acc.get("agent_consent") or {}).get("at")},
            "provider": llm.provider_label(), "available": llm.enabled(),
            "allowance": {"used": used, "limit": weekly_allowance()},
            "tasks": sorted(tasks, key=lambda t: t.get("updated_at", ""), reverse=True),
            "intro_prefs": at.clean_intro_prefs(acc.get("intro_prefs")),
            "check_in": (at.check_ins_due(tasks, acc.get("agent_last_nudge"), _now()) or [None])[0]}


async def _save_tasks(acc: Dict[str, Any], tasks: List[Dict[str, Any]], extra: Optional[Dict[str, Any]] = None) -> None:
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"agent_tasks": tasks[-at.MAX_TASKS:], **(extra or {})}})


def _find(acc: Dict[str, Any], task_id: str) -> Dict[str, Any]:
    for t in acc.get("agent_tasks") or []:
        if t.get("id") == task_id:
            return t
    raise HTTPException(404, "That task was not found")


def _replace(acc: Dict[str, Any], task: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [task if t.get("id") == task["id"] else t for t in (acc.get("agent_tasks") or [])]


def _need_consent(acc: Dict[str, Any]) -> None:
    if not _consented(acc):
        raise HTTPException(403, "Switch on Muse in your settings first. It uses your profile to prepare applications.")


@router.get("/agent/state")
async def agent_state(acc: dict = Depends(require_account)) -> Dict[str, Any]:
    return await _state(acc)


class ConsentIn(BaseModel):
    on: bool


@router.put("/agent/consent")
async def agent_consent(body: ConsentIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """Switch Muse on or off for this account. Off by default; turning it off stops all drafting at once (existing drafts stay readable)."""
    doc = {"on": body.on, "at": _now().isoformat(), "version": CONSENT_VERSION}
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"agent_consent": doc}})
    return await _state({**acc, "agent_consent": doc})


class IntroPrefsIn(BaseModel):
    open: bool = False
    weekly_cap: int = Field(default=at.DEFAULT_WEEKLY_CAP, ge=0, le=at.MAX_WEEKLY_CAP)
    topics: List[str] = []


@router.put("/agent/intro-prefs")
async def agent_intro_prefs(body: IntroPrefsIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """How a directory member wants to be approached: whether they take introductions at all, how many a week, and about what."""
    prefs = at.clean_intro_prefs(body.model_dump())
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"intro_prefs": prefs}})
    return {"intro_prefs": prefs}


class TaskIn(BaseModel):
    kind: str = Field(default="application", max_length=20)
    program_id: str = Field(max_length=80)


@router.post("/agent/tasks", status_code=201)
async def agent_new_task(body: TaskIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    _need_consent(acc)
    program = next((p for p in await _all_programs() if p.get("id") == body.program_id), None)
    if not program:
        raise HTTPException(404, "That program was not found")
    live = [t for t in acc.get("agent_tasks") or [] if t.get("status") != "cancelled"]
    if any(t["program"]["id"] == body.program_id and t["status"] != "done" for t in live):
        raise HTTPException(409, "You already have a task for that program")
    try:
        task = at.new_task(body.kind, program, acc.get("startup"), _now(), uuid.uuid4().hex[:12])
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await _save_tasks(acc, live + [task])
    return {"task": task}


class AnswersIn(BaseModel):
    answers: Dict[str, str]


@router.post("/agent/tasks/{task_id}/answers")
async def agent_answers(task_id: str, body: AnswersIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """The founder fills in what was missing. The answers go into their profile, so no later application asks again."""
    task = _find(acc, task_id)
    startup = clean_startup(at.merge_answers(acc.get("startup"), body.answers), age=acc.get("age"))
    startup = await founder_topics.refresh(startup, acc.get("startup"))   # same as a profile save: never blocks or fails
    task = at.after_answers(task, at.facts_from(startup), _now())
    tasks = _replace(acc, task)
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"startup": startup, "agent_tasks": tasks}})
    return {"task": task}


async def _record_use(acc_id: str, kind: str, model: str, tin: int, tout: int) -> None:
    await hub_db().ai_usage.insert_one({"account_id": acc_id, "kind": kind, "model": model, "tokens_in": tin, "tokens_out": tout, "at": _now().isoformat()})


@router.post("/agent/tasks/{task_id}/draft")
async def agent_draft(task_id: str, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    _need_consent(acc)
    task = _find(acc, task_id)
    if task["status"] not in ("to_draft", "ready", "needs_info"):
        raise HTTPException(409, "That task is already past drafting")
    facts = at.facts_from(acc.get("startup"))
    missing = at.missing_for(task["kind"], facts)
    if missing:
        task = at.after_answers(task, facts, _now())
        await _save_tasks(acc, _replace(acc, task))
        raise HTTPException(409, "Muse still needs a few answers from you first")
    if not llm.enabled():
        raise HTTPException(503, "Muse is not switched on for this site yet")
    if await _used_this_week(acc["id"]) >= weekly_allowance():
        raise HTTPException(429, "You have used this week's Muse allowance. It resets as the week rolls over.")
    program = next((p for p in await _all_programs() if p.get("id") == task["program"]["id"]), {})
    ptext = " ".join(str(x) for x in (program.get("summary"), program.get("about") if isinstance(program.get("about"), str) else "") if x)

    async def record(model: str, tin: int, tout: int) -> None:
        await _record_use(acc["id"], "agent_draft", model, tin, tout)
    try:
        raw = await llm.agent_ask(record)(at.SYSTEM, at.build_message(task, facts, ptext))
    except Exception as exc:  # noqa: BLE001 - the founder is told plainly; nothing else changes
        log.warning("muse draft failed: %s", type(exc).__name__)
        raise HTTPException(502, "Muse could not draft this just now. Nothing was changed; try again in a moment.")
    sections = at.judge(raw, facts, ptext)
    if sections is None:
        raise HTTPException(502, "Muse's draft did not pass our checks, so it was thrown away. Try again.")
    task = at.with_draft(task, sections, _now(), facts)
    await _save_tasks(acc, _replace(acc, task))
    return {"task": task}


class EditIn(BaseModel):
    texts: Dict[str, str]


@router.put("/agent/tasks/{task_id}/draft")
async def agent_edit(task_id: str, body: EditIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    task = _find(acc, task_id)
    try:
        task = at.edit_draft(task, body.texts, _now())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await _save_tasks(acc, _replace(acc, task))
    return {"task": task}


@router.post("/agent/tasks/{task_id}/execute")
async def agent_execute(task_id: str, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """The founder approves. In this version that hands over the finished answers and the program's own page; nothing is submitted or sent for them."""
    task = _find(acc, task_id)
    try:
        task = at.approve(task, _now())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await _save_tasks(acc, _replace(acc, task))
    return {"task": task}


@router.post("/agent/tasks/{task_id}/applied")
async def agent_applied(task_id: str, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """The founder says they submitted it: the plan records it, and a check-in is booked for two weeks later."""
    task = _find(acc, task_id)
    try:
        task = at.mark_applied(task, _now())
        marks = nav.update_outcome(acc.get("applications"), {"id": task["program"]["id"], "name": task["program"]["name"], "org": task["program"]["org"], "status": "applied"})
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await _save_tasks(acc, _replace(acc, task), {"applications": marks})
    return {"task": task}


class CheckInIn(BaseModel):
    outcome: str = Field(max_length=20)


@router.post("/agent/tasks/{task_id}/check-in")
async def agent_check_in(task_id: str, body: CheckInIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    task = _find(acc, task_id)
    try:
        task = at.answer_check_in(task, body.outcome, _now())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await _save_tasks(acc, _replace(acc, task), {"agent_last_nudge": _now().isoformat()})
    return {"task": task}


@router.delete("/agent/tasks/{task_id}")
async def agent_cancel(task_id: str, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    task = _find(acc, task_id)
    try:
        task = at.cancel(task, _now())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await _save_tasks(acc, _replace(acc, task))
    return {"ok": True}
