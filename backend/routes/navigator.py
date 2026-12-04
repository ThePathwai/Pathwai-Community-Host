"""Navigator: a directory of Canadian innovation programs, and a mentor that says which fit you and why.

Public on purpose (no login): someone can work out their next step before they join any community. Two sources
feed it: a hand-checked national catalog (data/programs_ca.json), and the programs and profile that community
admins add for their own community (Admin -> Programs). A community only shows up here once its admin opts in.
The matching rules live in navigator.py; this file is the plumbing around them."""
from __future__ import annotations

import asyncio
import logging
import os
import re
import time
import uuid
from typing import Any, Dict, List, Optional

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

import founder_topics
import journey as jny
import match_ai
import navigator as nav
import navigator_guide as guide
import profile_notes
from auth import client_ip, get_current_user, rate_limit, require_role
from database import COMMUNITY_SLUGS, db, dbfor, demo_mode, hub_db
from program_check import merge_check
from program_job import load_checks, summarize
from ._common import audit, audit_platform, now_iso
from .hub import _summary, account_from_request, require_account

router = APIRouter(tags=["navigator"])
log = logging.getLogger(__name__)
MAX_COMMUNITY_PROGRAMS = 40


class ProfileIn(BaseModel):
    stage: Optional[str] = None
    audiences: Optional[List[str]] = None
    gender: Optional[str] = None
    age: Optional[int] = None
    province: Optional[str] = None
    city: Optional[str] = None
    sectors: Optional[List[str]] = None
    incorporated: Optional[Any] = None
    employees: Optional[int] = None
    student: Optional[bool] = None
    needs: Optional[List[str]] = None
    goal: Optional[str] = Field(default=None, max_length=500)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    focus: Optional[str] = Field(default=None, max_length=120)
    profile: ProfileIn = ProfileIn()  # only used when the person has no startup profile on their account (signed out)


class SuggestIn(BaseModel):
    profile: ProfileIn = ProfileIn()


# ---------- reading every opted-in community ----------
async def _opted_in() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for slug in list(COMMUNITY_SLUGS):
        try:
            d = dbfor(slug)
            cfg = await d.community_config.find_one({"_key": "singleton"}) or {}
            n = cfg.get("navigator") or {}
            if not n.get("public"):
                continue
            summ = await _summary(slug)
            rows = await d.navigator_programs.find({}, {"_id": 0}).to_list(MAX_COMMUNITY_PROGRAMS)
            out.append({**summ, "navigator": n, "program_count": len(rows),
                        "programs": [nav.community_program(r, slug, summ["name"]) for r in rows]})
        except Exception as exc:  # noqa: BLE001 -- one broken community must not take the directory down
            log.warning("navigator: skipped community %s: %s", slug, exc)
    return out


_CHECKS: Dict[str, Any] = {"at": 0.0, "rows": {}}


async def _page_checks() -> Dict[str, Dict[str, Any]]:
    """What the program-page reader has found, kept for a few minutes so a busy page does not ask the database on every request."""
    if time.time() - _CHECKS["at"] > 300:
        try:
            _CHECKS["rows"] = await load_checks(hub_db())
        except Exception:  # noqa: BLE001 - no checks yet (or the store is down): programs show as written
            _CHECKS["rows"] = _CHECKS["rows"] or {}
        _CHECKS["at"] = time.time()
    return _CHECKS["rows"]


async def _all_programs() -> List[Dict[str, Any]]:
    checks = await _page_checks()
    progs = [merge_check(p, checks.get(p["id"])) for p in nav.load_catalog()["programs"]]
    for c in await _opted_in():
        progs.extend(c["programs"])
    return progs


async def _upcoming_events() -> int:
    """How many upcoming founder events are listed right now: the same list the Events page shows. An event is a resource, so it counts in the total."""
    try:
        import events_feed as ef
        import events_job as ejob
        res = ef.rank_events(await ejob.load_events(hub_db()), {}, date.today(), {"q": "", "topic": "", "online": None, "free": False, "days": ef.HORIZON_DAYS})
        return len(res["events"]) + len(res["others"])
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Could not count upcoming events.")
        return 0


@router.get("/navigator/meta")
async def navigator_meta() -> Dict[str, Any]:
    cat = nav.load_catalog()
    events = await _upcoming_events()
    return {
        # count stays the number of programs (older pages read it); resources is everything on Pathwai: programs plus upcoming events.
        "version": cat.get("version"), "notes": cat.get("notes"), "count": len(cat["programs"]),
        "programs": len(cat["programs"]), "events": events, "resources": len(cat["programs"]) + events,
        "page_checks": {k: v for k, v in summarize(await _page_checks(), cat["programs"]).items() if k != "problems"},
        "stages": [{"key": k, "label": nav.STAGE_LABEL[k], "hint": nav.STAGE_HINT[k]} for k in nav.STAGES],
        "needs": [{"key": k, "label": nav.NEED_LABEL[k]} for k in nav.NEEDS],
        "audiences": [{"key": k, "label": nav.AUDIENCE_LABEL[k]} for k in nav.AUDIENCES],
        "sectors": nav.SECTORS, "provinces": nav.PROVINCES,
        "regions": [{"key": k, "label": nav.REGION_LABEL[k]} for k in nav.REGION_LABEL],
        "types": [{"key": k, "label": nav.TYPE_LABEL[k]} for k in nav.TYPES],
        "statuses": [{"key": k, "label": nav.STATUS_LABEL[k], "help": nav.STATUS_HELP[k]} for k in nav.STATUSES],
    }


@router.get("/navigator/programs")
async def navigator_programs(q: str = "", type: str = "", province: str = "", stage: str = "", audience: str = "", status: str = "", need: str = "", region: str = "") -> Dict[str, Any]:
    rows = nav.filter_programs(await _all_programs(), q=q[:80], ptype=type, province=province, stage=stage, audience=audience, status=status, need=need, region=region)
    return {"programs": rows, "count": len(rows)}


@router.get("/navigator/checks")
async def navigator_checks(request: Request) -> Dict[str, Any]:
    """How the page reader is doing: how many programs it has read, how many requirements it could confirm, and the programs it could not read (with why).
    Internal quality data: on a real deployment only a signed-in admin sees it."""
    if not demo_mode():
        me = await get_current_user(request)
        if me.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Insufficient permissions")
    return summarize(await _page_checks(), nav.load_catalog()["programs"])


@router.get("/navigator/programs/{program_id}")
async def navigator_program(program_id: str) -> Dict[str, Any]:
    for p in await _all_programs():
        if p["id"] == program_id:
            return {**{k: v for k, v in p.items()}, "status": nav.effective_status(p, date.today())}
    raise HTTPException(status_code=404, detail="Program not found")


async def _mine_programs(acc: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The catalog for this person: everything, minus the programs they said they are not interested in."""
    return nav.without_hidden(await _all_programs(), (acc or {}).get("interest"))


def _ai_on() -> bool:
    """The AI voice (the guide's answers and the plan summary, reworded from facts our own rules already chose) is on whenever an OpenAI key is set,
    and ENABLE_AI_CHAT=false turns it off. Without a key the guide still answers, in plain words, from the rules."""
    return os.environ.get("ENABLE_AI_CHAT", "").strip().lower() != "false" and bool(os.environ.get("OPENAI_API_KEY"))


_GRADING: Dict[str, Any] = {}


async def _graded(acc: Optional[dict]) -> Optional[dict]:
    """The account with a language model's fresh grades of how closely the best candidates fit the founder's business (match_ai.py), made now if
    they are missing or a week old or the profile changed. One account is never graded twice at once. Never raises, never makes anyone wait long."""
    if not acc or not founder_topics.enabled() or not (acc.get("startup") or {}).get("stage"):
        return acc
    if not match_ai.is_stale(acc, datetime.now(timezone.utc)):
        return acc
    lock = _GRADING.setdefault(acc["id"], asyncio.Lock())
    async with lock:
        fresh = await hub_db().accounts.find_one({"id": acc["id"]}, {"_id": 0, "ai_fit": 1, "startup": 1}) or {}
        acc = {**acc, "ai_fit": fresh.get("ai_fit"), "startup": fresh.get("startup") or acc.get("startup")}   # another request may have just done it
        if not match_ai.is_stale(acc, datetime.now(timezone.utc)):
            return acc
        try:
            doc = await match_ai.refresh(acc, await _mine_programs(acc))
            if doc:
                await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"ai_fit": doc}})
                acc = {**acc, "ai_fit": doc}
        except Exception:  # noqa: BLE001
            log.exception("navigator: grading skipped")
    if len(_GRADING) > 2000:
        _GRADING.clear()
    return acc


async def _polish(summary: str, result: Dict[str, Any]) -> Optional[str]:
    """Optionally rewrite the rule-based summary in a warmer voice. The model only sees the matched facts,
    never the whole directory, and any failure just means the plain summary is used."""
    if not _ai_on():
        return None
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage  # lazy: not needed when the feature is off

        facts = "\n".join(f"- {m['name']} ({m['status']}): {' '.join(m['reasons'][:2])} {' '.join(m['cautions'][:1])}" for m in result["matches"][:4])
        goal = result["profile"].get("goal") or ""
        chat = LlmChat(api_key=os.environ["OPENAI_API_KEY"], session_id=f"nav-{uuid.uuid4().hex[:8]}",
                       system_message="You are a friendly Canadian startup mentor. Using ONLY the facts given, write 2 to 3 short sentences telling the founder what to do first and why. "
                                      "Never add programs, amounts or dates that are not in the facts. No lists, no markdown, no greeting.").with_model("openai", "gpt-5.2")
        text = await chat.send_message(UserMessage(text=f"Founder stage: {result['profile']['stage']}. Goal: {goal or 'not given'}.\nMatches:\n{facts}\nBase summary: {summary}"))
        text = " ".join(str(text).split())
        return text[:600] if text else None
    except Exception as exc:  # noqa: BLE001
        log.info("navigator: model polish skipped: %s", exc)
        return None


@router.get("/navigator/me")
async def navigator_me(request: Request) -> Dict[str, Any]:
    """The signed-in person's startup profile, shaped for the Navigator form. Signed out (or nothing filled in yet)
    returns an empty profile -- the Navigator works the same either way, this only saves them retyping."""
    acc = await account_from_request(request)
    return {"signed_in": bool(acc), "profile": nav.navigator_profile(acc), "startup": (acc or {}).get("startup") or {}, "tracked": (acc or {}).get("tracked") or [], "interest": (acc or {}).get("interest") or []}


@router.get("/navigator/home")
async def navigator_home(request: Request) -> Dict[str, Any]:
    """The Hub's "Your next steps" card. Worked out fresh from the account's one startup profile and from what every
    opted-in community lists right now, so editing the profile (or a community editing its programs) changes it at once."""
    acc = await account_from_request(request)
    return guide.home_feed(await _mine_programs(acc), await _opted_in(), acc)


@router.post("/navigator/seen")
async def navigator_seen(acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """Remember which programs the person has now looked at, so the next visit can say how many are new."""
    feed = guide.home_feed(await _mine_programs(acc), await _opted_in(), acc)
    ids = feed.get("live_ids") or []
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"nav_seen": ids}})
    return {"ok": True, "count": len(ids)}


class TrackIn(BaseModel):
    id: str = Field(default="", max_length=80)
    name: str = Field(default="", max_length=120)
    org: str = Field(default="", max_length=120)
    type: str = Field(default="", max_length=30)
    state: str = Field(max_length=10)
    stage: Optional[str] = Field(default=None, max_length=20)


@router.post("/navigator/track")
async def navigator_track(body: TrackIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """Mark a program as one the person is in now, or has been part of at an earlier stage (or remove it). Kept on the
    account, so the trajectory can show their history without it crowding the page."""
    st = acc.get("startup") or {}
    try:
        items = nav.update_tracked(acc.get("tracked"), body.model_dump(), st.get("stage") or "idea")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"tracked": items}})
    return {"tracked": items}


class OutcomeIn(BaseModel):
    id: str = Field(max_length=80)
    name: str = Field(default="", max_length=120)
    org: str = Field(default="", max_length=120)
    type: str = Field(default="", max_length=30)
    status: str = Field(max_length=20)


class SharingIn(BaseModel):
    share: bool


def _outcomes_view(acc: Dict[str, Any], items: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    return {"applications": items if items is not None else (acc.get("applications") or []), "share": bool(acc.get("share_outcome_totals"))}


@router.get("/navigator/outcomes")
async def navigator_outcomes(acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """What happened with the programs you applied to, and whether you count in your community's totals."""
    return _outcomes_view(acc)


@router.post("/navigator/outcomes")
async def navigator_outcome(body: OutcomeIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """Say what happened with one program (applied, got in, not selected, withdrew, completed, and a funding range). Kept on your account."""
    try:
        items = nav.update_outcome(acc.get("applications"), body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"applications": items}})
    return _outcomes_view(acc, items)


@router.put("/navigator/outcomes/sharing")
async def navigator_outcome_sharing(body: SharingIn, request: Request, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """Choose whether your progress counts in the totals of the communities you belong to. Off until you switch it on; they only ever see
    totals (never your name or which programs), and nothing is shown until at least 5 people have chosen to share."""
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"share_outcome_totals": bool(body.share)}})
    await audit_platform(acc["id"], "account.outcome_sharing", "account", acc["id"], {"share": bool(body.share)}, request=request)
    return _outcomes_view({**acc, "share_outcome_totals": bool(body.share)})


class InterestIn(BaseModel):
    id: str = Field(max_length=80)
    name: str = Field(default="", max_length=120)
    org: str = Field(default="", max_length=120)
    type: str = Field(default="", max_length=30)
    state: str = Field(max_length=10)


@router.post("/navigator/interest")
async def navigator_interest(body: InterestIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """Say whether you are interested in a program. Yes puts it on your shortlist; no stops it being suggested to you
    (it stays in the full list, and you can change your mind). Kept on the account, so every page agrees."""
    try:
        items = nav.update_interest(acc.get("interest"), body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"interest": items}})
    return {"interest": items}


class JourneyIn(BaseModel):
    op: str = Field(max_length=20)
    id: Optional[str] = Field(default=None, max_length=40)
    title: Optional[str] = Field(default=None, max_length=300)
    stage: Optional[str] = Field(default=None, max_length=20)
    status: Optional[str] = Field(default=None, max_length=20)
    due: Optional[str] = Field(default=None, max_length=20)
    note: Optional[str] = Field(default=None, max_length=1000)
    key: Optional[str] = Field(default=None, max_length=60)
    program_id: Optional[str] = Field(default=None, max_length=120)
    program_name: Optional[str] = Field(default=None, max_length=120)
    why: Optional[str] = Field(default=None, max_length=300)
    url: Optional[str] = Field(default=None, max_length=300)
    items: Optional[List[Dict[str, Any]]] = None


async def _journey_payload(acc: Dict[str, Any], items: List[Dict[str, Any]]) -> Dict[str, Any]:
    st = acc.get("startup") or {}
    stage = st.get("stage") or "idea"
    today = date.today()
    return {
        "has_profile": bool(st.get("stage")), "current": stage, "milestones": items,
        "stages": [{"stage": k, "name": jny.STAGE_NAME[k], "label": nav.STAGE_LABEL[k], "hint": nav.STAGE_HINT[k]} for k in nav.STAGES],
        "summary": jny.summary(items, stage, today),
        "suggestions": jny.suggestions(nav.navigator_profile(acc), items, await _mine_programs(acc), today),
    }


@router.get("/navigator/route")
async def navigator_route(acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """Your path: for each thing the founder wants next, the resources worth using, why, and the exact page. Plus what opens up next stage."""
    acc = await _graded(acc)
    st = acc.get("startup") or {}
    return {"has_profile": bool(st.get("stage")), **nav.route_plan(await _mine_programs(acc), nav.navigator_profile(acc), acc.get("tracked") or [], date.today()), "tracked": acc.get("tracked") or [], "interest": acc.get("interest") or []}


@router.get("/navigator/journey")
async def navigator_journey(acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """The founder's own plan: milestones by stage, how far along it is, and suggestions that each say why."""
    return await _journey_payload(acc, acc.get("journey") or [])


@router.post("/navigator/journey")
async def navigator_journey_change(body: JourneyIn, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """One change to the plan: add, add_many, update (status, due date, note, stage, title) or remove. Returns the whole journey again."""
    st = acc.get("startup") or {}
    try:
        items = jny.update_journey(acc.get("journey"), body.model_dump(exclude_none=True), st.get("stage") or "idea")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"journey": items}})
    return await _journey_payload(acc, items)


_NUMBERS = re.compile(r"\d[\d,.]*")


async def _reword(question: str, reply: str, startup_name: str = "") -> Optional[str]:
    """Optionally smooth the rule-based reply. The model gets only the question and the facts already in the reply, with the startup's name
    taken out. Its wording is dropped (the plain reply is used) if it brings in a figure or date that was not in the facts."""
    if not _ai_on():
        return None
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage  # lazy: not needed when the feature is off

        facts = reply.replace(startup_name, "your startup") if startup_name else reply
        chat = LlmChat(api_key=os.environ["OPENAI_API_KEY"], session_id=f"navchat-{uuid.uuid4().hex[:8]}",
                       system_message="You are a friendly Canadian startup guide. Answer the founder's question in at most 4 short sentences using ONLY the facts provided. "
                                      "Keep every program name, amount, date and requirement exactly as given. Never add anything that is not in the facts. No markdown, no lists.").with_model("openai", "gpt-5.2")
        text = await chat.send_message(UserMessage(text=f"Question: {question[:500]}\nFacts: {facts}"))
        text = " ".join(str(text).split())
        figures = lambda t: {x.rstrip(".,") for x in _NUMBERS.findall(t)}   # "2026-12-01." and "2026-12-01," are the same figures
        if not text or figures(text) - figures(reply + " " + question):
            return None
        return text[:900]
    except Exception as exc:  # noqa: BLE001
        log.info("navigator: chat reword skipped: %s", exc)
        return None


@router.post("/navigator/chat")
async def navigator_chat(body: ChatIn, request: Request, acc: dict = Depends(require_account)) -> Dict[str, Any]:
    """Ask the guide. For people with an account: it answers from the one profile saved on the account (the AI voice costs money per
    question, so it is not open to anyone who finds the address)."""
    await rate_limit("navigator_chat", client_ip(request), 90, 3600, "That's a lot of questions for now. Try again in a little while.")
    await rate_limit("navigator_chat_account", acc["id"], 60, 86400, "You have asked the guide a lot today. It will be ready again tomorrow.")
    st = acc.get("startup") or {}
    raw = nav.navigator_profile(acc) if st.get("stage") else body.profile.model_dump()
    read = await profile_notes.read(body.message, st) if st.get("stage") else profile_notes.rules_read(body.message)   # never raises; what this message says it needs
    out = guide.answer(body.message, await _mine_programs(acc), await _opted_in(), profile_notes.steer(raw, read), focus=body.focus, startup=st, account=acc)   # steered for this answer only, nothing saved
    worded = await _reword(body.message, out["reply"], str(st.get("name") or ""))
    out["by"] = "model" if worded else "rules"
    out["reply"] = worded or out["reply"]
    out["signed_in"] = bool(acc)
    out["has_profile"] = bool(st.get("stage"))
    out["proposal"] = profile_notes.proposal(st, read) if st.get("stage") else None   # what the guide offers to add to the profile; saved only if the founder approves
    return out


@router.post("/navigator/suggest")
async def navigator_suggest(body: SuggestIn, request: Request) -> Dict[str, Any]:
    await rate_limit("navigator_suggest", client_ip(request), 120, 3600, "That's a lot of searches for now. Try again in a little while.")
    acc = await _graded(await account_from_request(request))  # signed in: what they said no to stays out of the suggestions
    # Signed in with a startup profile: the profile saved on the account IS the input, whatever the browser sent. This is what keeps
    # the suggestions tied to the person (a stale tab or a hand-edited request cannot change whose answers are used). Signed out, or
    # signed in with nothing saved yet, the form in the request is used.
    st = (acc or {}).get("startup") or {}
    raw = nav.navigator_profile(acc) if st.get("stage") else body.profile.model_dump()
    result = nav.suggest(await _mine_programs(acc), raw)
    result["communities"] = nav.rank_communities(await _opted_in(), raw)
    polished = await _polish(result["summary"], result) if acc else None   # the AI voice is for people with an account
    result["narrative"] = polished or result["summary"]
    result["narrative_by"] = "model" if polished else "rules"
    return result


# ---------- community admin: profile + own programs ----------
class NavProfileIn(BaseModel):
    public: bool = False
    blurb: str = Field(default="", max_length=300)
    stages: List[str] = []
    provides: List[str] = []
    audiences: List[str] = []
    sectors: List[str] = []
    city: str = Field(default="", max_length=80)
    provinces: List[str] = []


def _clean_profile(p: NavProfileIn) -> Dict[str, Any]:
    return {
        "public": bool(p.public), "blurb": p.blurb.strip()[:300],
        "stages": nav._list(p.stages, nav.STAGES), "provides": nav._list(p.provides, nav.NEEDS),
        "audiences": nav._list(p.audiences, nav.AUDIENCES), "sectors": nav._list(p.sectors, nav.SECTORS),
        "city": p.city.strip()[:80], "provinces": [x.upper() for x in nav._list([v.lower() for v in p.provinces], [v.lower() for v in nav.PROVINCES])],
    }


_KEYWORDS = {
    "funding": ("fund", "grant", "loan", "capital", "invest", "money", "raise"), "mentorship": ("mentor", "advice", "coach", "guidance", "advis"),
    "space": ("space", "office", "lab", "studio"), "customers": ("customer", "client", "sales", "market", "pilot"), "export": ("export", "international", "global", "abroad"),
    "rd": ("r&d", "research", "prototype", "develop"), "ip": ("patent", "trademark", "legal", "intellectual"), "talent": ("hire", "talent", "intern", "recruit", "developer"),
    "network": ("network", "intro", "connect", "community"), "tax": ("tax", "sr&ed"), "training": ("train", "learn", "course", "workshop", "skill"), "visa": ("visa", "immigra", "work permit"),
    "tools": ("software", "discount", "credits", "tools"), "legal": ("lawyer", "contract", "incorporat", "registration"),
}


def needs_from_text(text: str) -> List[str]:
    t = text.lower()
    return [k for k, words in _KEYWORDS.items() if any(w in t for w in words)]


@router.get("/navigator/admin")
async def navigator_admin(me: dict = Depends(require_role("admin"))) -> Dict[str, Any]:
    cfg = await db.community_config.find_one({"_key": "singleton"}) or {}
    rows = await db.navigator_programs.find({}, {"_id": 0}).sort("created_at", 1).to_list(MAX_COMMUNITY_PROGRAMS)
    # What the community's own members said they need: the profile data that feeds the Navigator.
    counts: Dict[str, int] = {}
    async for u in db.users.find({"hidden_from_directory": {"$ne": True}}, {"support_needs": 1, "needs_seeking": 1, "goals": 1}):
        seen = set()
        for field in ("support_needs", "needs_seeking", "goals"):
            v = u.get(field)
            for item in (v if isinstance(v, list) else [v] if v else []):
                seen.update(needs_from_text(str(item)))
        for k in seen:
            counts[k] = counts.get(k, 0) + 1
    tags = [str(t).lower() for t in (cfg.get("interest_tags") or [])]
    return {
        "profile": cfg.get("navigator") or {"public": False, "blurb": "", "stages": [], "provides": [], "audiences": [], "sectors": [t for t in tags if t in nav.SECTORS], "city": "", "provinces": []},
        "programs": rows,
        "member_needs": sorted(({"key": k, "label": nav.NEED_LABEL[k], "members": n} for k, n in counts.items()), key=lambda r: -r["members"])[:6],
        "limit": MAX_COMMUNITY_PROGRAMS,
    }


@router.put("/navigator/admin/profile")
async def navigator_admin_profile(body: NavProfileIn, me: dict = Depends(require_role("admin"))) -> Dict[str, Any]:
    prof = _clean_profile(body)
    await db.community_config.update_one({"_key": "singleton"}, {"$set": {"navigator": prof, "updated_at": now_iso()}}, upsert=True)
    await audit(me["id"], "navigator.profile_updated", "community", None, meta={"public": prof["public"]})
    return prof


def _listing_or_400(body: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return nav.clean_listing(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/navigator/admin/programs", status_code=201)
async def navigator_add_program(body: Dict[str, Any], me: dict = Depends(require_role("admin"))) -> Dict[str, Any]:
    if await db.navigator_programs.count_documents({}) >= MAX_COMMUNITY_PROGRAMS:
        raise HTTPException(status_code=400, detail=f"You can list up to {MAX_COMMUNITY_PROGRAMS} programs")
    doc = {"id": uuid.uuid4().hex[:10], **_listing_or_400(body), "created_at": now_iso(), "updated_at": now_iso()}
    await db.navigator_programs.insert_one(dict(doc))
    await audit(me["id"], "navigator.program_added", "navigator_program", doc["id"], meta={"name": doc["name"]})
    return doc


@router.patch("/navigator/admin/programs/{program_id}")
async def navigator_edit_program(program_id: str, body: Dict[str, Any], me: dict = Depends(require_role("admin"))) -> Dict[str, Any]:
    cur = await db.navigator_programs.find_one({"id": program_id}, {"_id": 0})
    if not cur:
        raise HTTPException(status_code=404, detail="Program not found")
    merged = {**cur, **{k: v for k, v in body.items() if k not in ("id", "created_at")}}
    # the stored shape nests the deadline; clean_listing reads it flat
    merged.setdefault("deadline_kind", (cur.get("deadline") or {}).get("kind"))
    merged.setdefault("deadline_date", (cur.get("deadline") or {}).get("date"))
    merged.setdefault("deadline_note", (cur.get("deadline") or {}).get("note"))
    upd = {**_listing_or_400(merged), "updated_at": now_iso()}
    await db.navigator_programs.update_one({"id": program_id}, {"$set": upd})
    await audit(me["id"], "navigator.program_edited", "navigator_program", program_id)
    return {**cur, **upd}


@router.delete("/navigator/admin/programs/{program_id}")
async def navigator_delete_program(program_id: str, me: dict = Depends(require_role("admin"))) -> Dict[str, Any]:
    res = await db.navigator_programs.delete_one({"id": program_id})
    if not res.deleted_count:
        raise HTTPException(status_code=404, detail="Program not found")
    await audit(me["id"], "navigator.program_removed", "navigator_program", program_id)
    return {"ok": True}
