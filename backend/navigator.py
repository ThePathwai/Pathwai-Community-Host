"""Pathwai Navigator: which Canadian innovation programs fit this founder, and why.

Pure logic, no database. A catalog of programs (data/programs_ca.json plus any a community admin lists
themselves) is scored against a founder's profile. Every result carries plain-language reasons and cautions,
so the answer to "why this one?" is always on the screen, and the answer never depends on a model: the
numbers come from the rules below. An optional model call (see routes/navigator.py) only rewrites the
summary in friendlier words from these same facts.

The same rules are ported to the browser in frontend/src/lib/navigator.js for the static demo, and
tests/test_navigator.py checks the two give identical answers on shared cases. Change one, change both.
"""
from __future__ import annotations

import functools
import json
import uuid
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DATA_FILE = Path(__file__).parent / "data" / "programs_ca.json"
TOPICS_FILE = Path(__file__).parent / "data" / "topics.json"

STAGES = ["idea", "prototype", "launched", "revenue", "growth"]
STAGE_LABEL = {"idea": "idea", "prototype": "prototype", "launched": "just launched", "revenue": "earning revenue", "growth": "growing"}
STAGE_HINT = {
    "idea": "Still validating the idea",
    "prototype": "Building a first version",
    "launched": "Launched, first customers",
    "revenue": "Steady revenue",
    "growth": "Scaling a proven product",
}
STAGE_NOW = {"idea": "at the idea stage", "prototype": "at the prototype stage", "launched": "just launched", "revenue": "earning revenue", "growth": "growing"}
NEEDS = ["funding", "mentorship", "space", "customers", "export", "rd", "ip", "talent", "network", "tax", "training", "visa", "tools", "legal"]
NEED_LABEL = {
    "funding": "funding",
    "mentorship": "mentors",
    "space": "a workspace",
    "customers": "help finding customers",
    "export": "help selling outside Canada",
    "rd": "R&D funding and support",
    "ip": "help protecting your ideas",
    "talent": "help hiring",
    "network": "introductions and community",
    "tax": "tax savings",
    "training": "courses and workshops",
    "visa": "an immigration route",
    "tools": "software discounts",
    "legal": "legal help",
}
GROUP_AUDIENCES = ("women", "black", "indigenous", "newcomer")   # groups a program can be made for; age and student status are worked out from the profile
AUDIENCES = ["women", "black", "indigenous", "newcomer", "youth", "student", "rural"]
GENDERS = ["female", "male", "other"]
GENDER_LABEL = {"female": "Female", "male": "Male", "other": "Other"}
AUDIENCE_LABEL = {"women": "women", "black": "Black", "indigenous": "Indigenous", "newcomer": "newcomer", "youth": "young", "student": "student", "rural": "rural"}
SECTORS = ["tech", "hardware", "health", "cleantech", "mobility", "creative", "retail", "food", "services", "social"]
PROVINCES = ["ON", "BC", "AB", "SK", "MB", "QC", "NB", "NS", "PE", "NL", "YT", "NT", "NU"]
TYPES = ["grant", "loan", "tax_credit", "accelerator", "incubator", "mentorship", "competition", "investor", "immigration", "research_partnership", "resource", "perk", "community"]
TYPE_LABEL = {
    "grant": "Grant", "loan": "Loan", "tax_credit": "Tax credit", "accelerator": "Accelerator", "incubator": "Incubator", "mentorship": "Mentorship",
    "competition": "Competition", "investor": "Investor", "immigration": "Immigration", "research_partnership": "Research partner", "resource": "Support service", "perk": "Tool discount", "community": "Community",
}

# ---------- places in Ontario ----------
# A program can serve one part of the province (a regional innovation centre, a city's own services). Its `regions` lists the
# places it serves; empty means everyone. A founder's city maps to every region it sits in, narrowest first, so a Toronto founder
# fits a program for "toronto", for "gta" and for "southern-ontario". A city we do not know counts as not answered, never as outside.
# The table is generated once and copied to frontend/src/lib/navigator.js; the parity test keeps the two the same.
REGION_LABEL = {
    "toronto": "Toronto",
    "gta": "the Greater Toronto Area",
    "peel": "Peel Region",
    "york": "York Region",
    "durham": "Durham Region",
    "northumberland": "Northumberland",
    "halton": "Halton Region",
    "hamilton-niagara": "Hamilton and Niagara",
    "waterloo-region": "Waterloo Region",
    "guelph": "Guelph",
    "london": "London",
    "windsor": "Windsor-Essex and Chatham-Kent",
    "ottawa": "Ottawa",
    "kingston": "Kingston",
    "sudbury": "Greater Sudbury",
    "thunder-bay": "Thunder Bay",
    "southwestern-ontario": "southwestern Ontario",
    "eastern-ontario": "eastern Ontario",
    "northern-ontario": "northern Ontario",
    "southern-ontario": "southern Ontario"
}
CITY_REGIONS = {
    "toronto": ["toronto", "gta", "southern-ontario"],
    "scarborough": ["toronto", "gta", "southern-ontario"],
    "north york": ["toronto", "gta", "southern-ontario"],
    "etobicoke": ["toronto", "gta", "southern-ontario"],
    "east york": ["toronto", "gta", "southern-ontario"],
    "york": ["toronto", "gta", "southern-ontario"],
    "mississauga": ["peel", "gta", "southern-ontario"],
    "brampton": ["peel", "gta", "southern-ontario"],
    "caledon": ["peel", "gta", "southern-ontario"],
    "markham": ["york", "gta", "southern-ontario"],
    "vaughan": ["york", "gta", "southern-ontario"],
    "richmond hill": ["york", "gta", "southern-ontario"],
    "newmarket": ["york", "gta", "southern-ontario"],
    "aurora": ["york", "gta", "southern-ontario"],
    "king city": ["york", "gta", "southern-ontario"],
    "stouffville": ["york", "gta", "southern-ontario"],
    "georgina": ["york", "gta", "southern-ontario"],
    "east gwillimbury": ["york", "gta", "southern-ontario"],
    "oshawa": ["durham", "gta", "southern-ontario"],
    "ajax": ["durham", "gta", "southern-ontario"],
    "pickering": ["durham", "gta", "southern-ontario"],
    "whitby": ["durham", "gta", "southern-ontario"],
    "clarington": ["durham", "gta", "southern-ontario"],
    "bowmanville": ["durham", "gta", "southern-ontario"],
    "uxbridge": ["durham", "gta", "southern-ontario"],
    "scugog": ["durham", "gta", "southern-ontario"],
    "port perry": ["durham", "gta", "southern-ontario"],
    "brock": ["durham", "gta", "southern-ontario"],
    "oakville": ["halton", "gta", "southern-ontario"],
    "milton": ["halton", "gta", "southern-ontario"],
    "halton hills": ["halton", "gta", "southern-ontario"],
    "georgetown": ["halton", "gta", "southern-ontario"],
    "acton": ["halton", "gta", "southern-ontario"],
    "burlington": ["halton", "hamilton-niagara", "gta", "southern-ontario"],
    "hamilton": ["hamilton-niagara", "southern-ontario"],
    "ancaster": ["hamilton-niagara", "southern-ontario"],
    "dundas": ["hamilton-niagara", "southern-ontario"],
    "stoney creek": ["hamilton-niagara", "southern-ontario"],
    "grimsby": ["hamilton-niagara", "southern-ontario"],
    "st catharines": ["hamilton-niagara", "southern-ontario"],
    "niagara falls": ["hamilton-niagara", "southern-ontario"],
    "niagara on the lake": ["hamilton-niagara", "southern-ontario"],
    "welland": ["hamilton-niagara", "southern-ontario"],
    "fort erie": ["hamilton-niagara", "southern-ontario"],
    "thorold": ["hamilton-niagara", "southern-ontario"],
    "port colborne": ["hamilton-niagara", "southern-ontario"],
    "lincoln": ["hamilton-niagara", "southern-ontario"],
    "waterloo": ["waterloo-region", "southwestern-ontario", "southern-ontario"],
    "kitchener": ["waterloo-region", "southwestern-ontario", "southern-ontario"],
    "cambridge": ["waterloo-region", "southwestern-ontario", "southern-ontario"],
    "elmira": ["waterloo-region", "southwestern-ontario", "southern-ontario"],
    "st jacobs": ["waterloo-region", "southwestern-ontario", "southern-ontario"],
    "guelph": ["guelph", "southwestern-ontario", "southern-ontario"],
    "fergus": ["guelph", "southwestern-ontario", "southern-ontario"],
    "elora": ["guelph", "southwestern-ontario", "southern-ontario"],
    "london": ["london", "southwestern-ontario", "southern-ontario"],
    "st thomas": ["london", "southwestern-ontario", "southern-ontario"],
    "strathroy": ["london", "southwestern-ontario", "southern-ontario"],
    "windsor": ["windsor", "southwestern-ontario", "southern-ontario"],
    "leamington": ["windsor", "southwestern-ontario", "southern-ontario"],
    "amherstburg": ["windsor", "southwestern-ontario", "southern-ontario"],
    "lasalle": ["windsor", "southwestern-ontario", "southern-ontario"],
    "tecumseh": ["windsor", "southwestern-ontario", "southern-ontario"],
    "essex": ["windsor", "southwestern-ontario", "southern-ontario"],
    "kingsville": ["windsor", "southwestern-ontario", "southern-ontario"],
    "chatham": ["windsor", "southwestern-ontario", "southern-ontario"],
    "chatham kent": ["windsor", "southwestern-ontario", "southern-ontario"],
    "sarnia": ["southwestern-ontario", "southern-ontario"],
    "stratford": ["southwestern-ontario", "southern-ontario"],
    "woodstock": ["southwestern-ontario", "southern-ontario"],
    "brantford": ["southwestern-ontario", "southern-ontario"],
    "tillsonburg": ["southwestern-ontario", "southern-ontario"],
    "ingersoll": ["southwestern-ontario", "southern-ontario"],
    "goderich": ["southwestern-ontario", "southern-ontario"],
    "owen sound": ["southwestern-ontario", "southern-ontario"],
    "cobourg": ["northumberland", "eastern-ontario", "southern-ontario"],
    "port hope": ["northumberland", "eastern-ontario", "southern-ontario"],
    "brighton": ["northumberland", "eastern-ontario", "southern-ontario"],
    "ottawa": ["ottawa", "eastern-ontario", "southern-ontario"],
    "kanata": ["ottawa", "eastern-ontario", "southern-ontario"],
    "nepean": ["ottawa", "eastern-ontario", "southern-ontario"],
    "orleans": ["ottawa", "eastern-ontario", "southern-ontario"],
    "gloucester": ["ottawa", "eastern-ontario", "southern-ontario"],
    "stittsville": ["ottawa", "eastern-ontario", "southern-ontario"],
    "barrhaven": ["ottawa", "eastern-ontario", "southern-ontario"],
    "kingston": ["kingston", "eastern-ontario", "southern-ontario"],
    "gananoque": ["kingston", "eastern-ontario", "southern-ontario"],
    "napanee": ["kingston", "eastern-ontario", "southern-ontario"],
    "belleville": ["eastern-ontario", "southern-ontario"],
    "quinte west": ["eastern-ontario", "southern-ontario"],
    "peterborough": ["eastern-ontario", "southern-ontario"],
    "cornwall": ["eastern-ontario", "southern-ontario"],
    "brockville": ["eastern-ontario", "southern-ontario"],
    "pembroke": ["eastern-ontario", "southern-ontario"],
    "smiths falls": ["eastern-ontario", "southern-ontario"],
    "perth": ["eastern-ontario", "southern-ontario"],
    "carleton place": ["eastern-ontario", "southern-ontario"],
    "trenton": ["eastern-ontario", "southern-ontario"],
    "lindsay": ["eastern-ontario", "southern-ontario"],
    "barrie": ["southern-ontario"],
    "orillia": ["southern-ontario"],
    "collingwood": ["southern-ontario"],
    "midland": ["southern-ontario"],
    "innisfil": ["southern-ontario"],
    "bradford": ["southern-ontario"],
    "bracebridge": ["southern-ontario"],
    "huntsville": ["southern-ontario"],
    "orangeville": ["southern-ontario"],
    "sudbury": ["sudbury", "northern-ontario"],
    "greater sudbury": ["sudbury", "northern-ontario"],
    "thunder bay": ["thunder-bay", "northern-ontario"],
    "north bay": ["northern-ontario"],
    "sault ste marie": ["northern-ontario"],
    "timmins": ["northern-ontario"],
    "kenora": ["northern-ontario"],
    "kapuskasing": ["northern-ontario"],
    "elliot lake": ["northern-ontario"],
    "gta": ["toronto", "gta", "southern-ontario"],
    "greater toronto area": ["toronto", "gta", "southern-ontario"],
    "greater toronto": ["toronto", "gta", "southern-ontario"],
    "waterloo region": ["waterloo-region", "southwestern-ontario", "southern-ontario"],
    "kitchener waterloo": ["waterloo-region", "southwestern-ontario", "southern-ontario"],
    "niagara": ["hamilton-niagara", "southern-ontario"],
    "niagara region": ["hamilton-niagara", "southern-ontario"],
    "windsor essex": ["windsor", "southwestern-ontario", "southern-ontario"],
    "durham region": ["durham", "gta", "southern-ontario"],
    "peel region": ["peel", "gta", "southern-ontario"],
    "york region": ["york", "gta", "southern-ontario"],
}


def _norm_place(text: Any) -> str:
    t = str(text or "").lower().replace("\u2019", "").replace("'", "")
    t = t.replace("saint ", "st ").replace("sainte ", "ste ")
    t = re.sub(r"[.,()/\-]", " ", t)
    t = re.sub(r"\b(ontario|on|canada)\b", " ", t)
    return " ".join(t.split())


def place_regions(city: Any) -> Optional[List[str]]:
    """Every region a city sits in, narrowest first, or None when we do not know the place (so the question stays open)."""
    return CITY_REGIONS.get(_norm_place(city))

STATUSES = ["open", "rolling", "check", "closed", "paused"]
# Plain words, because "open" and "rolling" read as the same thing: open = taking applications now (often with a closing date),
# rolling = no deadline, apply whenever, check = the organisation has not published dates.
STATUS_LABEL = {"open": "Open now", "rolling": "Apply anytime", "check": "Dates not posted", "closed": "Closed", "paused": "Paused"}
STATUS_HELP = {
    "open": "Taking applications right now. If there is a closing date, it is shown.",
    "rolling": "No deadline. Apply whenever you are ready.",
    "check": "The organisation has not published dates. Check its page before you plan around it.",
    "closed": "Not taking applications.",
    "paused": "Not taking applications for now.",
}


PHASE_ORDER = ["learn", "fund", "scale"]
PHASE_LABEL = {"learn": "Start here", "fund": "Then fund it", "scale": "Then scale"}

_catalog_cache: Optional[Dict[str, Any]] = None


def load_catalog() -> Dict[str, Any]:
    global _catalog_cache
    if _catalog_cache is None:
        _catalog_cache = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return _catalog_cache


def _list(v: Any, allowed: Optional[List[str]] = None, cap: int = 12) -> List[str]:
    out: List[str] = []
    for x in v if isinstance(v, list) else []:
        s = str(x).strip().lower()
        if s and s not in out and (allowed is None or s in allowed):
            out.append(s)
    return out[:cap]


def _int(v: Any, lo: int, hi: int) -> Optional[int]:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if lo <= n <= hi else None


def _gender(raw_gender: Any, audiences: List[str]) -> Tuple[str, List[str]]:
    """Gender is Female, Male, Other or not answered. Female is what makes programs made for women apply, so it and the
    "women" group always agree. A profile saved before this field existed (it ticked "women") reads as Female."""
    g = str(raw_gender or "").strip().lower()
    g = g if g in GENDERS else ""
    if not g and "women" in audiences:
        g = "female"
    out = [a for a in audiences if a != "women"]
    if g == "female":
        out.append("women")
    return g, out


# ---------- what the business is about: topics read from the founder's own words ----------
# The ten sectors above are too coarse to tell "battery storage for utilities" from "a food delivery app". So the words a founder writes
# about their business (one line, goal, the pitch) are read against a fixed list of topics (data/topics.json: a label and the words that
# signal it), and a program's own name, summary and about text are read the same way. A shared topic lifts a program up the list and
# says so in its reasons. It never rules a program out: the topic list can only add evidence, not take it away. The same list is
# copied into frontend/src/lib/navigator.js and tests/test_navigator_parity.py keeps the two in step.
TOPICS: Dict[str, Dict[str, Any]] = json.loads(TOPICS_FILE.read_text(encoding="utf-8"))
TOPIC_LABEL = {k: v["label"] for k, v in TOPICS.items()}
TOPIC_WEIGHT = 12000   # per shared topic, up to three: more than the sector focus (10000), less than a program made for the founder's group (25000)
TOPIC_NEAR_WEIGHT = 5000   # per topic in the same family (energy and climate, health and biotech...), up to three
AI_WEIGHT = 8000   # per grade point (0 to 3) when a language model has judged how closely a program fits the described business (match_ai.py)


def clean_ai_fit(raw: Any) -> Dict[str, Dict[str, Any]]:
    """What a language model judged about how closely programs fit a founder's business: {program id: {"g": 0..3, "note": short text}}.
    Anything that is not exactly that shape is dropped. It can only re-order and explain programs the rules already allow."""
    out: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw, dict):
        for pid, v in list(raw.items())[:60]:
            if isinstance(pid, str) and isinstance(v, dict) and isinstance(v.get("g"), int) and not isinstance(v.get("g"), bool) and 0 <= v["g"] <= 3:
                out[pid[:120]] = {"g": v["g"], "note": " ".join(str(v.get("note") or "").split())[:160]}
    return out


@functools.lru_cache(maxsize=4096)
def _topics_in_text(text: str) -> Tuple[str, ...]:
    flat = " " + re.sub(r"[^a-z0-9]+", " ", text.lower()) + " "
    found = []
    for key, spec in TOPICS.items():
        for w in spec["words"]:
            # "word$" must be the whole word ("ai$" is "ai" but not "aim"); anything else matches the start of a word ("batter" is battery and batteries).
            needle = " " + w[:-1] + " " if w.endswith("$") else " " + w
            if needle in flat:
                found.append(key)
                break
    return tuple(found)


def topics_in(text: Any) -> List[str]:
    """The topics (keys of TOPICS) a piece of text is about, in the list's own order."""
    return list(_topics_in_text(str(text or "")))


def program_topics(program: Dict[str, Any]) -> List[str]:
    """What a program is about. A `topics` list on the program itself (set by hand, and an empty list means "open to any kind of business")
    is the answer. Without one, it is read from the program's name, summary and about text."""
    if isinstance(program.get("topics"), list):
        return [t for t in program["topics"] if t in TOPICS]
    about = program.get("about") or ""
    if isinstance(about, list):
        about = " ".join(str(x) for x in about)
    return topics_in(" ".join([str(program.get("name") or ""), str(program.get("summary") or ""), str(about)]))


# Programs added in bulk from a government listing carry no description, only "see the program's own site". Nobody has read what they focus on.
_UNREAD_PHRASES = ("see the program's own site for eligibility", "see the organization's site for eligibility")


def program_unread(program: Dict[str, Any]) -> bool:
    if isinstance(program.get("topics"), list) or program.get("about"):
        return False
    summary = str(program.get("summary") or "").lower()
    return any(x in summary for x in _UNREAD_PHRASES)


def topic_labels(keys: List[str], cap: int = 3) -> str:
    return _join([TOPIC_LABEL[k] for k in keys[:cap] if k in TOPIC_LABEL])



def normalize_profile(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Clamp whatever the browser sent into the small vocabulary the rules understand."""
    raw = raw or {}
    stage = str(raw.get("stage") or "idea").strip().lower()
    inc = raw.get("incorporated")
    if isinstance(inc, str):
        inc = {"yes": True, "no": False}.get(inc.strip().lower())
    elif not isinstance(inc, bool):
        inc = None
    province = str(raw.get("province") or "ON").strip().upper()
    gender, audiences = _gender(raw.get("gender"), _list(raw.get("audiences"), AUDIENCES))
    age = _int(raw.get("age"), 13, 110)
    student = bool(raw.get("student")) or "student" in audiences
    if student and "student" not in audiences:
        audiences.append("student")
    if age is not None and age <= 29 and "youth" not in audiences:
        audiences.append("youth")
    pitch = raw.get("pitch") if isinstance(raw.get("pitch"), dict) else {}
    described = " ".join(str(x or "")[:600] for x in [raw.get("one_liner"), raw.get("goal"), pitch.get("problem"), pitch.get("solution"), pitch.get("market"), pitch.get("traction")])
    return {
        "stage": stage if stage in STAGES else "idea",
        "audiences": audiences,
        "gender": gender,
        "age": age,
        "province": province if province in PROVINCES else "ON",
        "city": str(raw.get("city") or "").strip()[:80],
        "sectors": _list(raw.get("sectors"), SECTORS),
        "incorporated": inc,
        "employees": _int(raw.get("employees"), 0, 100000),
        "student": student,
        "needs": _list(raw.get("needs"), NEEDS),
        "goal": str(raw.get("goal") or "").strip()[:500],
        # Read from the founder's own words; a profile that was already normalised (it has no words left, only `topics`) keeps what was read.
        "topics": [k for k in TOPICS if k in set(topics_in(described)) | set(raw.get("topics") if isinstance(raw.get("topics"), list) else [])],
        "ai_fit": clean_ai_fit(raw.get("ai_fit")),
    }


PITCH_KEYS = ["problem", "solution", "traction", "market", "ask"]


def _clean_pitch(raw: Any) -> Dict[str, str]:
    """The five pitch "slides" shown on the profile (same as a community member card). Blank ones are dropped."""
    raw = raw if isinstance(raw, dict) else {}
    out = {k: " ".join(str(raw.get(k) or "").split())[:600] for k in PITCH_KEYS}
    return {k: v for k, v in out.items() if v}


def _clean_documents(raw: Any) -> List[Dict[str, str]]:
    """Links to a deck or one-pager: web addresses only (never a file), at most six."""
    out: List[Dict[str, str]] = []
    for d in raw if isinstance(raw, list) else []:
        d = d if isinstance(d, dict) else {}
        url = str(d.get("url") or "").strip()[:300]
        if url.lower().startswith(("http://", "https://")):
            out.append({"title": str(d.get("title") or "").strip()[:80], "url": url})
    return out[:6]


def clean_startup(raw: Optional[Dict[str, Any]], age: Optional[int] = None) -> Dict[str, Any]:
    """The startup part of an account profile, as stored on the account. Same vocabulary as the Navigator form
    (so the two can never drift apart), plus the two free-text lines a founder is known by. Age and city are not
    stored here: they already live on the account, and `navigator_profile` merges them back in."""
    raw = raw or {}
    p = normalize_profile({**raw, "age": None})  # age is stripped: it is derived, never stored here
    return {
        "name": str(raw.get("name") or "").strip()[:80],
        "one_liner": str(raw.get("one_liner") or "").strip()[:200],
        "stage": p["stage"], "sectors": p["sectors"], "gender": p["gender"], "audiences": _gender(raw.get("gender"), _list(raw.get("audiences"), AUDIENCES))[1],
        "incorporated": p["incorporated"], "employees": p["employees"], "student": bool(raw.get("student")),
        "needs": p["needs"], "goal": p["goal"], "province": p["province"],
        "seeking": bool(raw.get("seeking", True)),
        "pitch": _clean_pitch(raw.get("pitch")),
        "documents": _clean_documents(raw.get("documents")),
    }


def navigator_profile(account: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """What the Navigator should start from for a signed-in person: their startup details plus age and city from the
    rest of their account. Empty dict when they have not filled anything in."""
    st = (account or {}).get("startup") or {}
    if not st:
        return {}
    loc = str((account or {}).get("location") or "").split(",")[0].strip()
    import founder_topics  # lazy: it imports this module
    import match_ai
    # `topics_read` (what a language model made of the description, see founder_topics.py) joins the keyword reader's topics, only while it still matches the words.
    return {**st, "age": (account or {}).get("age"), "city": loc, "topics": founder_topics.topics_from(st),
            "ai_fit": match_ai.grades_from(account)}   # a language model's grades of how closely programs fit the described business, while they still match the profile


STALE_OPEN_AFTER_DAYS = 21


def _days_until(iso: Optional[str], today: date) -> Optional[int]:
    try:
        return (date.fromisoformat(str(iso)[:10]) - today).days
    except (TypeError, ValueError):
        return None


def effective_status(program: Dict[str, Any], today: date) -> str:
    """A fixed deadline that has passed means closed, whatever the stored status says. An "open" with no closing date that nobody has confirmed
    for three weeks is shown as "dates not posted": we do not say "Open now" about something we have not seen recently."""
    status = program.get("status") if program.get("status") in STATUSES else "check"
    dl = program.get("deadline") or {}
    if dl.get("kind") == "closed" and status != "paused":
        return "closed"   # the deadline itself says closed, so no stored "open" can win over it
    if dl.get("kind") == "fixed":
        d = _days_until(dl.get("date"), today)
        if d is not None and d < 0:
            return "closed"
    elif status == "open":
        seen = _days_until(program.get("last_checked"), today)
        if seen is not None and seen < -STALE_OPEN_AFTER_DAYS:
            return "check"
    return status


def _why(row: Dict[str, Any]) -> str:
    """The most specific reason first: skip the generic stage line when a sharper one exists."""
    rs = row.get("reasons") or []
    return next((r for r in rs if not r.startswith(STAGE_LINE_PREFIXES)), rs[0] if rs else row.get("summary", ""))


def _join(items: List[str]) -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


CHECK_Q = {"apply": "Can I apply?", "stage": "Is it for my stage?", "need": "Does it give me what I need?", "timing": "Can I apply now?"}
CHECK_ORDER = ["apply", "stage", "need", "timing"]
_SEVERITY = {"yes": 0, "maybe": 1, "later": 2, "no": 3}
STAGE_LINE_PREFIXES = ("Built for founders at your stage", "Open to companies at any stage")
FIT_WORD = {"strong": "Good match", "possible": "Worth a look", "later": "Not yet", "skip": "Not matched"}


_PROVINCE_WORDS = {"ON": r"ontario", "BC": r"british columbia|b\.c\.", "AB": r"alberta", "SK": r"saskatchewan", "MB": r"manitoba", "QC": r"quebec|québec",
                   "NB": r"new brunswick", "NS": r"nova scotia", "PE": r"prince edward", "NL": r"newfoundland|labrador", "YT": r"yukon", "NT": r"northwest territories", "NU": r"nunavut"}


def unchecked_requirements(program: Dict[str, Any]) -> List[str]:
    """The program's written requirements that the profile cannot answer. The structured rules (province, group, age, student, team size,
    incorporation) are checked against the profile; everything else on the list (a full-time founder, traction, a working MVP) is the
    founder's to confirm on the program page, and the answer to "Can I apply?" has to say so."""
    req = program.get("requires") or {}
    pats = []
    if req.get("incorporated"):
        pats.append(r"incorporat|corporation|business number")
    if req.get("min_employees") is not None or req.get("max_employees") is not None:
        pats.append(r"employee")
    if req.get("age_min") is not None or req.get("age_max") is not None:
        pats.append(r"\bage\b|years old|aged|under \d\d")
    if req.get("student"):
        pats.append(r"student")
    provs = program.get("provinces") or ["any"]
    if "any" not in provs:
        pats += [_PROVINCE_WORDS[x] for x in provs if x in _PROVINCE_WORDS]
    if program.get("restricted_to") or program.get("restricted_all"):
        pats.append(r"black|women|woman|indigenous|newcomer|youth|student|owned|led by|visible minorit")
    for rg in program.get("regions") or []:
        pats += [re.escape(REGION_LABEL.get(rg, rg).lower()), re.escape(rg.replace("-", " "))]
    rx = re.compile("|".join(pats), re.I) if pats else None
    confirmed = set((program.get("page_check") or {}).get("confirmed") or [])   # stated on the program's own page, so the founder need not re-check them
    return [r for r in (program.get("requirements") or []) if r not in confirmed and not (rx and rx.search(r))]


def _worst(items: List[Dict[str, Any]]) -> str:
    return max((i["state"] for i in items), key=lambda s: _SEVERITY[s], default="yes")


def evaluate(program: Dict[str, Any], profile: Dict[str, Any], today: Optional[date] = None) -> Dict[str, Any]:
    """Judge one program for one founder by asking four plain questions. `profile` must already be normalize_profile()'d.

    1. Can I apply?            province, group, age, student, team size, sector, incorporation
    2. Is it for my stage?     the program's stages against yours
    3. Does it give me what I need?   what it offers against what you asked for
    4. Can I apply now?        open, apply anytime, closed, paused, deadline

    Each question is answered "yes", "maybe" (we are missing an answer from your profile), "later" (a step you have not taken
    yet, such as incorporating) or "no". There are no points. The match follows from the answers:
      - a "no" on question 1 or 2 means "skip" (not matched, with that reason)
      - a "later" on question 1 or 2 means "later" (not yet)
      - yes, yes, yes on questions 1 to 3 means "strong" (good match); anything else left means "possible" (worth a look)
    Timing (question 4) decides whether we suggest it: a program that is closed or paused right now is never suggested, it is "skip"
    with the reason "Closed right now" (still listed under Browse all, marked Closed). Open, rolling and unchecked ones are matched as above.
    `score` only orders programs inside a match group; it is never shown."""
    today = today or date.today()
    req = program.get("requires") or {}

    # 1. Can I apply?
    facets: List[Dict[str, Any]] = []
    tailored: List[str] = []   # reasons that show a program is made for this person (their group), not just open to them
    focus: List[str] = []      # and the same for their sector, which reads second

    def add(state: str, text: str, ask: str = "") -> None:
        facets.append({"state": state, "text": text, **({"ask": ask} if ask else {})})

    restricted = program.get("restricted_to") or []
    if restricted:
        label = _join([AUDIENCE_LABEL.get(a, a) for a in restricted])
        if any(a in profile["audiences"] for a in restricted):
            add("yes", f"For {label} founders only. You qualify.")
            tailored.append(f"For {label} founders, which you are.")
        elif "women" in restricted and profile.get("gender") == "other":
            add("maybe", f"For {label} founders. Some also welcome non-binary and gender-diverse founders, so confirm on the page.")
        elif "women" in restricted and not profile.get("gender"):
            add("no", f"For {label} founders. Add your gender to your profile if it applies to you.")
        else:
            add("no", f"For {label} founders")
    # A program made for people who are BOTH (Black women, Indigenous women, newcomer women) needs every group, not any one of them.
    must_all = program.get("restricted_all") or []
    if must_all:
        label = _join([AUDIENCE_LABEL.get(a, a) for a in must_all])
        missing = [a for a in must_all if a not in profile["audiences"]]
        if not missing:
            add("yes", f"For {label} founders only. You qualify.")
            tailored.append(f"For {label} founders, which you are.")
        elif missing == ["women"] and profile.get("gender") == "other":
            add("maybe", f"For {label} founders. Some also welcome non-binary and gender-diverse founders, so confirm on the page.")
        elif "women" in missing and not profile.get("gender"):
            add("no", f"For {label} founders. Add your gender to your profile if it applies to you.")
        else:
            add("no", f"For {label} founders")
    # A program tagged for a group but not marked group-only: never call it a good match for someone outside that group. Ask them to check.
    elif not restricted:
        made_for = [a for a in (program.get("audiences") or []) if a in GROUP_AUDIENCES]
        if made_for and not any(a in profile["audiences"] for a in made_for):
            add("maybe", f"Made for {_join([AUDIENCE_LABEL.get(a, a) for a in made_for])} founders. Check the page to confirm you qualify.")
    provs = program.get("provinces") or ["any"]
    if "any" not in provs:
        if profile["province"] in provs:
            add("yes", f"Open to founders in {profile['province']}.")
        else:
            add("no", "Only for " + _join(provs))
    regions = program.get("regions") or []
    if regions:
        where = _join([REGION_LABEL.get(r, r) for r in regions])
        mine = place_regions(profile["city"]) if profile["province"] == "ON" else []
        if mine is None:
            add("maybe", f"Serves {where}; add your city to check.", "city")
        else:
            hit = next((r for r in mine if r in regions), None)
            if hit:
                add("yes", f"Serves {REGION_LABEL.get(hit, hit)}, where you are.")
                if hit != "southern-ontario":
                    focus.append(f"Serves {REGION_LABEL.get(hit, hit)}, where you are.")
            else:
                add("no", f"Only serves {where}")
    age = profile["age"]
    lo, hi = req.get("age_min"), req.get("age_max")
    if lo is not None or hi is not None:
        span = f"{lo} to {hi}" if lo is not None and hi is not None else f"{lo}+" if lo is not None else f"up to {hi}"
        if age is None:
            add("maybe", "Has an age limit" + (f" ({lo} to {hi})" if lo is not None and hi is not None else "") + "; add your age to check", "age")
        elif (lo is not None and age < lo) or (hi is not None and age > hi):
            add("no", "Age limit " + span)
        else:
            add("yes", f"Age limit {span}. You fit.")
    if req.get("student"):
        add("yes", "For students. You are one.") if profile["student"] else add("no", "Only for students")
    emp = profile["employees"]
    if req.get("max_employees") is not None:
        if emp is None:
            add("maybe", f"Limit of {req['max_employees']} employees; add your team size to check", "employees")
        elif emp > req["max_employees"]:
            add("no", f"Limit of {req['max_employees']} employees")
        else:
            add("yes", f"Limit of {req['max_employees']} employees. You are within it.")
    sectors = [s for s in (program.get("sectors") or ["any"])]
    specific = "any" not in sectors
    if specific:
        sec_hits = [s for s in profile["sectors"] if s in sectors]
        if sec_hits:
            add("yes", "Focused on " + _join(sec_hits) + ", your area.")
            focus.append("Focused on " + _join(sec_hits) + ", your area.")
        elif profile["sectors"]:
            add("no", "Focused on " + _join(sectors))
        else:
            # No sector picked: what the founder wrote about the business can stand in for it, but only to meet a focus, never to rule one out.
            said = [s for s in sectors if s in {TOPICS[t]["sector"] for t in profile.get("topics") or []}]
            if said:
                add("yes", "Focused on " + _join(said) + ", which matches what you describe.")
            else:
                add("maybe", "Focused on " + _join(sectors) + "; add your sector to check.", "sectors")
    aud_hits = [a for a in profile["audiences"] if a in (program.get("audiences") or [])]
    if aud_hits and not restricted:
        add("yes", "Designed for " + _join([AUDIENCE_LABEL[a] for a in aud_hits]) + " founders.")
        tailored.append("Designed for " + _join([AUDIENCE_LABEL[a] for a in aud_hits]) + " founders.")
    if req.get("incorporated"):
        if profile["incorporated"] is True:
            add("yes", "Needs an incorporated company. You have one.")
        elif profile["incorporated"] is False:
            add("later", "Needs an incorporated company.")
        else:
            add("maybe", "Requires an incorporated company; say whether you are incorporated to check.", "incorporated")
    if req.get("min_employees") is not None:
        if emp is None:
            add("maybe", f"Needs at least {req['min_employees']} full-time employees; add your team size to check", "employees")
        elif emp < req["min_employees"]:
            add("later", f"Needs at least {req['min_employees']} full-time employees.")
        else:
            add("yes", f"Needs at least {req['min_employees']} employees. You have them.")
    # What the business is about (from the founder's own words), against what the program is about. A shared topic lifts the program and says
    # so. A program set up by hand with a focus that has nothing in common with what the founder describes, or one nobody has read, is
    # never called a good match: it is "worth a look" with the reason. Programs not set up by hand are only ever lifted, never marked down.
    mine = profile.get("topics") or []
    fit_topics: List[str] = []
    near_topics: List[str] = []
    if mine:
        theirs = program_topics(program)
        families = {TOPICS[t]["family"] for t in mine}
        fit_topics = [t for t in theirs if t in mine]
        near_topics = [t for t in theirs if t not in mine and TOPICS[t]["family"] in families]
        if isinstance(program.get("topics"), list) and theirs and not fit_topics and not near_topics:
            add("maybe", f"Focused on {topic_labels(theirs)}, which is not what you describe ({topic_labels(mine)}). Check it suits your business.")
        elif program_unread(program):
            add("maybe", "We have not read what this program focuses on, so we cannot say it fits what you describe. Check its page.")
    # A language model's grade of how closely this program fits the described business (0 to 3). It lifts programs it grades well and explains
    # why. A 0 ("about a different field") only stops a program being called a good match, and never for one that is open to any business.
    ai = (profile.get("ai_fit") or {}).get(program.get("id"))
    ai_grade = ai["g"] if ai else None
    if ai and ai["g"] == 0 and program_topics(program) and not (isinstance(program.get("topics"), list) and program["topics"] == []):
        add("maybe", "Our reading of this program says it is about a different field than the one you describe. Check it suits your business.")
    a_state = _worst(facets)
    blocking = next((f for f in facets if f["state"] == a_state), None)
    if a_state == "yes":
        a_text = ("You meet what they ask for." + (" " + (tailored + focus)[0] if tailored or focus else "")) if facets else "Nothing rules you out."
    else:
        a_text = blocking["text"]
    apply_check = {"key": "apply", "q": CHECK_Q["apply"], "state": a_state, "text": a_text, "items": facets, **({"ask": blocking["ask"]} if blocking and blocking.get("ask") else {})}
    unchecked = unchecked_requirements(program)
    if a_state == "yes" and unchecked:
        # Everything the profile can answer is fine, but the program asks for things it cannot (a full-time founder, traction...). Say so.
        read = bool((program.get("page_check") or {}).get("ok"))
        apply_check["text"] = ("Nothing in your profile rules you out. A few things they ask for are not stated on their page; they are listed below." if read
                               else "Nothing in your profile rules you out. Confirm what they ask for on their page.")
        apply_check["caveat"] = True
        apply_check["unchecked"] = unchecked

    # 2. Is it for my stage?
    stages = [s for s in (program.get("stages") or STAGES) if s in STAGES] or list(STAGES)
    si = STAGES.index(profile["stage"])
    if profile["stage"] in stages:
        if len(stages) >= 4:
            stage_check = {"key": "stage", "q": CHECK_Q["stage"], "state": "yes", "text": f"Open to companies at any stage, including yours ({STAGE_LABEL[profile['stage']]})."}
        else:
            stage_check = {"key": "stage", "q": CHECK_Q["stage"], "state": "yes", "text": f"Built for founders at your stage ({STAGE_LABEL[profile['stage']]})."}
    else:
        earliest = min(STAGES.index(s) for s in stages)
        latest = max(STAGES.index(s) for s in stages)
        if si > latest:
            stage_check = {"key": "stage", "q": CHECK_Q["stage"], "state": "no", "text": "Aimed at earlier-stage companies"}
        else:
            stage_check = {"key": "stage", "q": CHECK_Q["stage"], "state": "later", "text": f"Aimed at companies that are {STAGE_LABEL[STAGES[earliest]]} or further along."}

    # 3. Does it give me what I need?
    provides = program.get("needs") or []
    hits = [n for n in profile["needs"] if n in provides]
    misses = [n for n in profile["needs"] if n not in provides]
    if hits:
        text = "Gives you " + _join([NEED_LABEL[n] for n in hits[:3]]) + ", which you asked for."
        if misses:
            text += " It does not cover " + _join([NEED_LABEL[n] for n in misses[:3]]) + "."
        need_check = {"key": "need", "q": CHECK_Q["need"], "state": "yes", "text": text}
    elif profile["needs"]:
        text = "Does not cover what you asked for (" + _join([NEED_LABEL[n] for n in profile["needs"][:3]]) + ")."
        if provides:
            text += " It offers " + _join([NEED_LABEL[n] for n in provides[:3] if n in NEED_LABEL]) + "."
        need_check = {"key": "need", "q": CHECK_Q["need"], "state": "no", "text": text}
    else:
        need_check = {"key": "need", "q": CHECK_Q["need"], "state": "maybe", "text": "You have not said what you need, so this cannot be checked yet.", "ask": "needs"}

    # 4. Can I apply now?
    status = effective_status(program, today)
    dl = program.get("deadline") or {}
    days = _days_until(dl.get("date"), today) if dl.get("kind") == "fixed" else None
    if status == "closed":
        timing_check = {"key": "timing", "q": CHECK_Q["timing"], "state": "no", "text": ("Closed right now. " + (dl.get("note") or "")).strip()}
    elif status == "paused":
        timing_check = {"key": "timing", "q": CHECK_Q["timing"], "state": "no", "text": ("Paused. " + (dl.get("note") or "")).strip()}
    elif days is not None:
        timing_check = {"key": "timing", "q": CHECK_Q["timing"], "state": "yes", "text": f"Closes in {days} day{'' if days == 1 else 's'} ({dl.get('date')})."}
    elif status in ("open", "rolling"):
        timing_check = {"key": "timing", "q": CHECK_Q["timing"], "state": "yes", "text": "Taking applications now" + (": " + dl["note"] if dl.get("kind") == "rolling" and dl.get("note") else ".")}
    else:
        timing_check = {"key": "timing", "q": CHECK_Q["timing"], "state": "maybe", "text": "No deadline was published, so check the site before planning around it."}

    checks = [apply_check, stage_check, need_check, timing_check]

    # The order inside a match group: live before closed, made for you before merely open to you, more needs covered,
    # more focused on those needs, sooner deadline, then how sure we are of the details. Packed into one number, used for sorting only.
    live = 0 if status in ("closed", "paused") else 1
    urgency = 3 if (days is not None and days <= 60) else 2 if status == "open" else 1 if status == "rolling" else 0
    trust = {"official": 2, "third_party": 1}.get(program.get("verified") or "unconfirmed", 0)
    # How focused it is on what you asked for: a program that does only that beats one that does it among five other things.
    focused = (9 * len(hits)) // max(1, len([n for n in provides if n in NEEDS]))
    # Questions 1 to 3 answered yes: the more of them, the closer the fit (it only matters among "worth a look" programs, since every good match has all three).
    answered_yes = sum(1 for c in (apply_check, stage_check, need_check) if c["state"] == "yes")
    score = live * 100000 + answered_yes * 15000 + len(tailored) * 25000 + len(focus) * 10000 + min(3, len(fit_topics)) * TOPIC_WEIGHT + min(3, len(near_topics)) * TOPIC_NEAR_WEIGHT + (ai_grade or 0) * AI_WEIGHT + min(3, len(hits)) * 1000 + focused * 100 + urgency * 10 + trust

    # Reasons and cautions are the same answers, flattened to sentences for the places that show one line.
    topic_reason = ([f"Fits what you describe: {topic_labels(fit_topics)}."] if fit_topics else []) + ([f"Related to what you describe: {topic_labels(near_topics)}."] if near_topics else [])
    if ai and ai["g"] >= 2 and ai["note"]:
        topic_reason = topic_reason + [ai["note"]]
    reasons = tailored + ([need_check["text"]] if need_check["state"] == "yes" else []) + focus + topic_reason + ([timing_check["text"]] if timing_check["state"] == "yes" else []) + ([stage_check["text"]] if stage_check["state"] == "yes" else [])
    steps = [f["text"] for f in facets if f["state"] == "later"] + ([stage_check["text"]] if stage_check["state"] == "later" else [])
    cautions = steps + [f["text"] for f in facets if f["state"] in ("maybe", "no")]
    cautions += [c["text"] for c in (need_check, timing_check) if c["state"] != "yes"]
    if program.get("verified") == "unconfirmed":
        cautions.append("We could not confirm the current details. Check the program page.")
    out = {"score": score, "reasons": [r for r in reasons if r], "cautions": cautions, "skip": "", "checks": checks}

    stopper = next((c for c in (apply_check, stage_check) if c["state"] == "no"), None)
    if stopper:
        why = blocking["text"] if stopper is apply_check else stopper["text"]
        return {**out, "fit": "skip", "score": 0, "reasons": [], "cautions": [], "skip": why}
    if status in ("closed", "paused"):
        return {**out, "fit": "skip", "score": 0, "reasons": [], "cautions": [], "skip": timing_check["text"]}
    if "later" in (apply_check["state"], stage_check["state"]):
        return {**out, "fit": "later"}
    if apply_check["state"] == "yes" and stage_check["state"] == "yes" and need_check["state"] == "yes":
        return {**out, "fit": "strong"}
    return {**out, "fit": "possible"}


def _brief(program: Dict[str, Any]) -> Dict[str, Any]:
    keys = ["id", "name", "org", "level", "type", "summary", "amount", "stages", "audiences", "needs", "sectors", "provinces", "regions", "requirements", "how_to_apply", "about", "unconfirmed",
            "deadline", "status", "phase", "apply_url", "link_label", "link_kind", "link_note", "link_exact", "source_url", "verified", "last_checked", "restricted_to", "restricted_all", "community", "base_url", "page_check"]
    return {k: program.get(k) for k in keys if k in program}


def _verdict(p: Dict[str, Any], profile: Dict[str, Any], today: date) -> Dict[str, Any]:
    """What a card needs to show about one program for one founder: the match, the sentences and the four answers.
    A program that is not matched carries its one reason in `cautions`, so the card can say why."""
    ev = evaluate(p, profile, today)
    if ev["fit"] == "skip":
        return {"fit": "skip", "score": 0, "reasons": [], "cautions": [ev["skip"]], "checks": ev["checks"]}
    return {"fit": ev["fit"], "score": ev["score"], "reasons": ev["reasons"], "cautions": ev["cautions"], "checks": ev["checks"]}


def suggest(programs: List[Dict[str, Any]], raw_profile: Optional[Dict[str, Any]], today: Optional[date] = None, limit: int = 8) -> Dict[str, Any]:
    today = today or date.today()
    profile = normalize_profile(raw_profile)
    strong: List[Dict[str, Any]] = []
    possible: List[Dict[str, Any]] = []
    later: List[Dict[str, Any]] = []
    skipped = 0
    others: List[Dict[str, Any]] = []
    for p in programs:
        ev = evaluate(p, profile, today)
        if ev["fit"] == "skip":
            skipped += 1
            # Not left out, just not matched: the founder can still look, and sees why it does not line up.
            others.append({**_brief(p), "status": effective_status(p, today), **_verdict(p, profile, today)})
            continue
        row = {**_brief(p), "status": effective_status(p, today), **_verdict(p, profile, today)}
        {"strong": strong, "possible": possible, "later": later}[ev["fit"]].append(row)
    for bucket in (strong, possible, later):
        bucket.sort(key=lambda r: (-r["score"], r["name"]))
    ranked = strong + possible
    live_rank = {"open": 0, "rolling": 1, "check": 2, "closed": 3, "paused": 3}
    # Not matched, but not all equally far: the ones that clear the most of the first three questions come first, then the ones you can act on now.
    def _closeness(r: Dict[str, Any]) -> int:
        return sum(1 for c in (r.get("checks") or [])[:3] if c.get("state") == "yes")
    others.sort(key=lambda r: (-_closeness(r), live_rank.get(r["status"], 2), r["name"]))
    # A three-step path: the best "start here", "fund it" and "scale" match, so the answer reads as a plan rather than a list.
    path: List[Dict[str, Any]] = []
    for phase in PHASE_ORDER:
        pick = next((r for r in ranked if r.get("phase") == phase and r["status"] not in ("closed", "paused")), None) or next((r for r in ranked if r.get("phase") == phase), None)
        if pick:
            path.append({"phase": phase, "label": PHASE_LABEL[phase], "program_id": pick["id"], "name": pick["name"], "why": _why(pick)})
    return {
        "profile": profile,
        "matches": ranked[:limit],
        "more": ranked[limit:],
        "later": later,
        "skipped": skipped,
        "totals": {"fit": len(ranked), "later": len(later), "others": len(others), "all": len(ranked) + len(later) + len(others)},
        "others": others,
        "path": path,
        "trajectory": trajectory(programs, profile, today),
        "summary": summary_text(profile, ranked, later),
        "as_of": today.isoformat(),
    }


def _anytime(p: Dict[str, Any]) -> bool:
    """Not tied to a stage: resources, and anything that serves four or more of the five stages."""
    st = [x for x in (p.get("stages") or STAGES) if x in STAGES]
    return p.get("type") in ("resource", "perk", "community") or len(st) >= 4 or not st


def trajectory(programs: List[Dict[str, Any]], raw_profile: Optional[Dict[str, Any]], today: Optional[date] = None, per_stage: int = 3, any_limit: int = 6, current_limit: int = 5) -> Dict[str, Any]:
    """Where the founder came from, where they are and where they are going.

    Not every program lines up with a stage, and the route does not pretend they do. Programs aimed at particular stages sit
    on the route: behind you are those that end at a stage you have passed, ahead are those that first open at a later stage,
    and the current column holds what fits right now. A column can be short or empty. Programs that are not tied to a stage
    (resources, and anything serving four or more stages) go in "anytime". The same hard rules (province, age, group,
    sector) apply to everything, and a program is shown once."""
    today = today or date.today()
    profile = normalize_profile(raw_profile)
    cur = STAGES.index(profile["stage"])
    state_of = lambda i: "past" if i < cur else "current" if i == cur else "future"

    def usable(p: Dict[str, Any], stage: str):
        ev = evaluate(p, {**profile, "stage": stage}, today)
        return None if ev["fit"] == "skip" else ev

    stages_out: List[Dict[str, Any]] = []
    for i, stage in enumerate(STAGES):
        state = state_of(i)
        rows = []
        for p in programs:
            if _anytime(p):
                continue
            st_list = [x for x in (p.get("stages") or STAGES) if x in STAGES]
            first, last = min(STAGES.index(x) for x in st_list), max(STAGES.index(x) for x in st_list)
            if state == "past" and last != i:
                continue
            if state == "future" and first != i:
                continue
            if state == "current" and stage not in st_list:
                continue
            ev = usable(p, stage)
            if ev is None:
                continue
            status = effective_status(p, today)
            if status in ("closed", "paused") and state != "past":
                continue
            live = 0 if state == "current" or status in ("open", "rolling") else 1 if status == "check" else 2
            rows.append((live, -ev["score"], p["name"], p, ev, status, first, last))
        rows.sort(key=lambda r: r[:3])
        picked: List[Any] = []
        limit = current_limit if state == "current" else per_stage
        # Mix the column: at most two of one kind first, then fill any gaps from what is left.
        for cap in (2, limit):
            for r in rows:
                if len(picked) >= limit:
                    break
                if r in picked or sum(1 for x in picked if x[3].get("type") == r[3].get("type")) >= cap:
                    continue
                picked.append(r)
        picked.sort(key=lambda r: r[:3])
        out = []
        for _live, _s, _n, p, ev, status, first, last in picked:
            if state == "future":
                note = f"Opens up at the {STAGE_LABEL[stage]} stage."
                if ev["cautions"]:
                    note += " " + ev["cautions"][0]
            elif state == "past":
                note = "Aimed at this stage and earlier. You may have used it, or skipped it."
            else:
                note = _why({**_brief(p), "reasons": ev["reasons"]})
            out.append({**_brief(p), "status": status, **_verdict(p, profile, today), "note": note})
        stages_out.append({"stage": stage, "label": STAGE_LABEL[stage], "hint": STAGE_HINT[stage], "state": state, "available": len(rows), "programs": out})

    anytime_rows = []
    for p in programs:
        if not _anytime(p):
            continue
        ev = usable(p, profile["stage"])
        status = effective_status(p, today)
        if ev is None or status in ("closed", "paused"):
            continue
        live = 0 if status in ("open", "rolling") else 1
        anytime_rows.append((live, -ev["score"], p["name"], p, ev, status))
    anytime_rows.sort(key=lambda r: r[:3])
    anytime = [{**_brief(p), "status": status, **_verdict(p, profile, today), "note": p.get("summary", "")} for _l, _s, _n, p, ev, status in anytime_rows[:any_limit]]

    nxt = stages_out[cur + 1] if cur + 1 < len(stages_out) else None
    story = ""
    if cur > 0:
        story += f"You've come through {_join([c['label'] for c in stages_out[:cur]])}. "
    story += f"Right now you're {STAGE_NOW[profile['stage']]}. "
    if nxt:
        names = [r["name"] for r in nxt["programs"][:2]]
        if len(names) > 1:
            story += f"Next up is {nxt['label']}, where {_join(names)} come into reach."
        elif names:
            story += f"Next up is {nxt['label']}, where {names[0]} comes into reach."
        else:
            story += f"Next up is {nxt['label']}. Nothing new opens up there, so lean on what already fits."
    else:
        story += "You're at the top of the ladder, so the focus now is scaling and export."
    return {"current": profile["stage"], "index": cur, "stages": stages_out, "anytime": anytime, "anytime_total": len(anytime_rows), "story": story}


# What founders most often want at each stage. Only used to put the likely choices first when someone has not picked anything yet.
STAGE_GOALS = {
    "idea": ["mentorship", "training", "funding"], "prototype": ["funding", "mentorship", "space"], "launched": ["customers", "funding", "network"],
    "revenue": ["funding", "export", "talent"], "growth": ["export", "talent", "funding"],
}
ROUTE_PER_GOAL = 2   # resources shown under each thing the founder wants
ROUTE_COMING_UP = 3  # resources previewed for the next stage


def _route_options(ranked: List[Dict[str, Any]], profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The things a founder can ask for next. Only what the directory can actually deliver for this founder: a need is offered when at
    least one live (open, rolling or dates-not-posted) resource that suits them covers it, with that number shown. Needs they already
    picked always stay, so a choice never vanishes. Likely-for-this-stage first, then the best-covered."""
    out = []
    for k in NEEDS:
        n = sum(1 for r in ranked if k in (r.get("needs") or []) and r["status"] in ("open", "rolling", "check"))
        if n or k in profile["needs"]:
            out.append({"key": k, "label": NEED_LABEL[k], "common": k in STAGE_GOALS[profile["stage"]], "count": n})
    out.sort(key=lambda o: (0 if o["common"] else 1, -o["count"]))
    return out


def route_plan(programs: List[Dict[str, Any]], raw_profile: Optional[Dict[str, Any]], tracked: Optional[List[Dict[str, Any]]] = None,
               today: Optional[date] = None) -> Dict[str, Any]:
    """The founder's path: for each thing they want next (their `needs`, in the order they chose them), the few resources worth
    using for it, best first, each with the four-question verdict and the exact page. Then a short preview of what opens up at
    the next stage. A resource is shown once, under the first thing it helps with. Resources already marked done are left out
    here (they are listed under what the founder has used). Closed or paused ones only appear when too few are open."""
    today = today or date.today()
    profile = normalize_profile(raw_profile)
    cur = STAGES.index(profile["stage"])
    res = suggest(programs, profile, today, limit=len(programs) + 1)
    mine = {t.get("id"): t for t in (tracked or [])}
    done = {i for i, t in mine.items() if t.get("state") == "done"}
    ranked = [r for r in res["matches"] if r["id"] not in done]
    used: set = set()
    steps = []
    for need in profile["needs"]:
        fits = [r for r in ranked if need in (r.get("needs") or []) and r["id"] not in used]
        live = [r for r in fits if r["status"] in ("open", "rolling", "check")]
        waiting = [r for r in fits if r["status"] in ("closed", "paused")]
        live.sort(key=lambda r: 0 if (mine.get(r["id"]) or {}).get("state") == "in" else 1)  # what you are already in comes first (stable)
        picks = live[:ROUTE_PER_GOAL]
        if len(picks) < 2:
            picks = picks + waiting[:2 - len(picks)]
        used.update(r["id"] for r in picks)
        steps.append({"need": need, "label": NEED_LABEL[need], "title": "To get " + NEED_LABEL[need],
                      "resources": [{**r, "mine": (mine.get(r["id"]) or {}).get("state", "")} for r in picks],
                      "more": max(0, len(live) - ROUTE_PER_GOAL)})
    nxt = STAGES[cur + 1] if cur + 1 < len(STAGES) else None
    coming = None
    if nxt:
        col = res["trajectory"]["stages"][cur + 1]
        rows = [r for r in col["programs"] if r["id"] not in used and r["id"] not in done][:ROUTE_COMING_UP]
        coming = {"stage": nxt, "label": STAGE_LABEL[nxt], "hint": STAGE_HINT[nxt], "programs": rows}
    return {
        "stage": profile["stage"], "label": STAGE_LABEL[profile["stage"]], "goal": profile["goal"], "needs": profile["needs"],
        "described": [TOPIC_LABEL[t] for t in profile["topics"] if t in TOPIC_LABEL],
        "options": _route_options(ranked, profile),
        "steps": steps, "coming_up": coming, "next": nxt, "as_of": today.isoformat(),
    }


def summary_text(profile: Dict[str, Any], ranked: List[Dict[str, Any]], later: List[Dict[str, Any]]) -> str:
    stage = STAGE_LABEL[profile["stage"]]
    need = _join([NEED_LABEL[n] for n in profile["needs"][:3]])
    if not ranked:
        return f"Nothing in the directory is a clean fit for a founder who is {stage} yet" + (f" and looking for {need}" if need else "") + ". The directory is growing; try adding a community that lists its own programs."
    top = ranked[0]
    live = [r for r in ranked if r["status"] in ("open", "rolling")]
    s = f"You're at the {stage} stage" + (f" and looking for {need}" if need else "") + f". Start with {top['name']}: " + _why(top)
    if len(live) and live[0]["id"] != top["id"]:
        s += f" {live[0]['name']} is taking applications now."
    if later:
        s += f" {later[0]['name']} is worth keeping in view for later."
    return s


# ---------- programs a founder is in, or has been part of ----------
TRACK_STATES = ("in", "done", "none")
MAX_TRACKED = 60


def update_tracked(items: Optional[List[Dict[str, Any]]], body: Dict[str, Any], default_stage: str = "idea", today: Optional[date] = None) -> List[Dict[str, Any]]:
    """Add, change or remove one entry in the account's "programs I'm in / have done" list. Raises ValueError with a readable message.

    state "in" = in it now, "done" = took part before, "none" = remove. `stage` is the company stage it happened at."""
    today = today or date.today()
    rows = [i for i in (items or []) if isinstance(i, dict) and i.get("id")]
    state = str(body.get("state") or "")
    if state not in TRACK_STATES:
        raise ValueError("Choose in, done or none")
    pid = str(body.get("id") or "").strip()[:80]
    if state == "none":
        return [i for i in rows if i["id"] != pid]
    name = " ".join(str(body.get("name") or "").split())[:120]
    if len(name) < 2:
        raise ValueError("Give the program a name")
    stage = str(body.get("stage") or "").strip().lower()
    if stage not in STAGES:
        stage = default_stage if default_stage in STAGES else "idea"
    kind = str(body.get("type") or "")
    row = {"id": pid or "m-" + uuid.uuid4().hex[:8], "name": name, "org": " ".join(str(body.get("org") or "").split())[:120],
           "type": kind if kind in TYPES else "", "state": state, "stage": stage, "at": today.isoformat()}
    out = [i for i in rows if i["id"] != row["id"]] + [row]
    if len(out) > MAX_TRACKED:
        raise ValueError(f"You can track up to {MAX_TRACKED} programs")
    return out


# ---------- applications: which programs a founder says they applied to ----------
# Kept on the founder's account. That is all we ask: applied or not, never how it went. A hub only ever sees these as totals,
# and only for founders who chose to share (see impact.outcome_rows).
OUTCOME_STATUSES = ("applied", "none")
OUTCOME_LABEL = {"applied": "Applied"}
MAX_OUTCOMES = 100


def update_outcome(items: Optional[List[Dict[str, Any]]], body: Dict[str, Any], today: Optional[date] = None) -> List[Dict[str, Any]]:
    """Mark one program as applied to, or remove the mark (status "none"). Raises ValueError with a readable message."""
    today = today or date.today()
    rows = [i for i in (items or []) if isinstance(i, dict) and i.get("id")]
    status = str(body.get("status") or "")
    if status not in OUTCOME_STATUSES:
        raise ValueError("Choose applied or none")
    pid = str(body.get("id") or "").strip()[:80]
    if not pid:
        raise ValueError("Which program?")
    if status == "none":
        return [i for i in rows if i["id"] != pid]
    name = " ".join(str(body.get("name") or "").split())[:120]
    if len(name) < 2:
        raise ValueError("Give the program a name")
    kind = str(body.get("type") or "")
    first = next((i.get("at") for i in rows if i["id"] == pid and i.get("at")), today.isoformat())
    row = {"id": pid, "name": name, "org": " ".join(str(body.get("org") or "").split())[:120], "type": kind if kind in TYPES else "",
           "status": "applied", "at": first, "updated_at": today.isoformat()}
    out = [i for i in rows if i["id"] != pid] + [row]
    if len(out) > MAX_OUTCOMES:
        raise ValueError(f"You can mark up to {MAX_OUTCOMES} programs")
    return out


# ---------- interest: "yes, I want this" / "no, not for me" ----------
INTEREST_STATES = ("yes", "no", "none")
MAX_INTEREST = 300


def update_interest(items: Optional[List[Dict[str, Any]]], body: Dict[str, Any], today: Optional[date] = None) -> List[Dict[str, Any]]:
    """Set whether the person is interested in one program. "yes" saves it to their shortlist, "no" hides it from what we suggest,
    "none" clears the choice. The name is kept so the lists can still show it if the catalog changes. Raises ValueError with a readable message."""
    today = today or date.today()
    rows = [i for i in (items or []) if isinstance(i, dict) and i.get("id")]
    state = str(body.get("state") or "")
    if state not in INTEREST_STATES:
        raise ValueError("Choose yes, no or none")
    pid = str(body.get("id") or "").strip()[:80]
    if not pid:
        raise ValueError("Which program?")
    if state == "none":
        return [i for i in rows if i["id"] != pid]
    row = {"id": pid, "name": " ".join(str(body.get("name") or "").split())[:120], "org": " ".join(str(body.get("org") or "").split())[:120],
           "type": str(body.get("type") or "")[:30], "state": state, "at": today.isoformat()}
    out = [i for i in rows if i["id"] != pid] + [row]
    if len(out) > MAX_INTEREST:
        raise ValueError("That is a lot of choices. Clear a few first.")
    return out


def hidden_ids(items: Optional[List[Dict[str, Any]]]) -> set:
    return {i["id"] for i in (items or []) if isinstance(i, dict) and i.get("state") == "no"}


def without_hidden(programs: List[Dict[str, Any]], items: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """The catalog minus everything the person said they are not interested in. Used before any matching, so they never reappear as suggestions."""
    hid = hidden_ids(items)
    return [p for p in programs if p.get("id") not in hid] if hid else programs


# ---------- communities ----------
def evaluate_community(com: Dict[str, Any], profile: Dict[str, Any]) -> Dict[str, Any]:
    """Score a community's own navigator profile (stages it serves, who it is for, what it provides)."""
    nav = com.get("navigator") or {}
    reasons: List[str] = []
    score = 0
    if profile["stage"] in (nav.get("stages") or []):
        score += 30
        reasons.append(f"Members here are at the {STAGE_LABEL[profile['stage']]} stage, like you.")
    hits = [n for n in profile["needs"] if n in (nav.get("provides") or [])]
    if hits:
        score += min(3, len(hits)) * 12
        reasons.append("Offers " + _join([NEED_LABEL[n] for n in hits[:3]]) + ".")
    aud = [a for a in profile["audiences"] if a in (nav.get("audiences") or [])]
    if aud:
        score += 20
        reasons.append("Built with " + _join([AUDIENCE_LABEL[a] for a in aud]) + " founders in mind.")
    sec = [s for s in profile["sectors"] if s in (nav.get("sectors") or [])]
    if sec:
        score += 10
        reasons.append("Active in " + _join(sec) + ".")
    city = profile["city"].lower()
    if city and city and city == str(nav.get("city") or "").lower():
        score += 15
        reasons.append(f"Based in {nav.get('city')}.")
    elif profile["province"] in (nav.get("provinces") or []):
        score += 5
    return {"slug": com["slug"], "name": com["name"], "kind": com.get("kind"), "tagline": com.get("tagline"), "blurb": nav.get("blurb") or "", "members": com.get("members"),
            "brand": com.get("brand"), "city": nav.get("city") or "", "score": score, "reasons": reasons, "programs": com.get("program_count", 0)}


def rank_communities(communities: List[Dict[str, Any]], raw_profile: Optional[Dict[str, Any]], limit: int = 4) -> List[Dict[str, Any]]:
    profile = normalize_profile(raw_profile)
    rows = [evaluate_community(c, profile) for c in communities]
    rows = [r for r in rows if r["score"] > 0]
    rows.sort(key=lambda r: (-r["score"], r["name"]))
    return rows[:limit]


# ---------- listing / filtering ----------
def filter_programs(programs: List[Dict[str, Any]], q: str = "", ptype: str = "", province: str = "", stage: str = "", audience: str = "",
                    status: str = "", need: str = "", region: str = "", today: Optional[date] = None) -> List[Dict[str, Any]]:
    today = today or date.today()
    out = []
    ql = q.strip().lower()
    for p in programs:
        st = effective_status(p, today)
        if ptype and p.get("type") != ptype:
            continue
        if province and "any" not in (p.get("provinces") or ["any"]) and province.upper() not in (p.get("provinces") or []):
            continue
        if stage and stage not in (p.get("stages") or []):
            continue
        if audience and audience not in (p.get("audiences") or []) and audience not in (p.get("restricted_to") or []) and audience not in (p.get("restricted_all") or []):
            continue
        if need and need not in (p.get("needs") or []):
            continue
        if region and p.get("regions") and region not in p["regions"]:
            continue
        if status == "live" and st not in ("open", "rolling"):
            continue
        if status in STATUSES and status != "live" and st != status:
            continue
        if ql and ql not in " ".join([p.get("name", ""), p.get("org", ""), p.get("summary", ""), " ".join(p.get("requirements") or [])]).lower():
            continue
        out.append({**_brief(p), "status": st})
    out.sort(key=lambda r: (0 if r["status"] in ("open", "rolling") else 1 if r["status"] == "check" else 2, r["name"]))
    return out


def clean_listing(body: Dict[str, Any]) -> Dict[str, Any]:
    """Validate a program a community admin lists. Raises ValueError with a message the admin can read."""
    name = str(body.get("name") or "").strip()
    if len(name) < 3:
        raise ValueError("Give the program a name")
    url = str(body.get("apply_url") or "").strip()
    if url and not (url.startswith("https://") or url.startswith("http://")) or len(url) > 300 or " " in url:
        raise ValueError("The apply link must start with https://")
    kind = str(body.get("type") or "mentorship")
    if kind not in TYPES:
        kind = "mentorship"
    status = str(body.get("status") or "open")
    if status not in STATUSES:
        status = "open"
    dkind = str(body.get("deadline_kind") or ("fixed" if body.get("deadline_date") else "rolling"))
    if dkind not in ("fixed", "rolling", "annual", "none_published", "closed"):
        dkind = "rolling"
    ddate = str(body.get("deadline_date") or "").strip()[:10] or None
    if dkind == "fixed":
        try:
            date.fromisoformat(ddate or "")
        except ValueError:
            raise ValueError("Use a deadline date like 2026-12-01")
    else:
        ddate = None
    reqs = [str(r).strip()[:140] for r in (body.get("requirements") or []) if str(r).strip()][:8]
    return {
        "name": name[:120], "org": str(body.get("org") or "").strip()[:120], "type": kind,
        "summary": str(body.get("summary") or "").strip()[:240], "amount": str(body.get("amount") or "").strip()[:160],
        "stages": _list(body.get("stages"), STAGES) or list(STAGES), "audiences": _list(body.get("audiences"), AUDIENCES),
        "needs": _list(body.get("needs"), NEEDS), "sectors": _list(body.get("sectors"), SECTORS) or ["any"],
        "requirements": reqs, "status": status, "apply_url": url,
        "deadline": {"kind": dkind, "date": ddate, "note": str(body.get("deadline_note") or "").strip()[:160]},
    }


def community_program(row: Dict[str, Any], slug: str, community_name: str, province: str = "ON") -> Dict[str, Any]:
    """A community-listed program, shaped like a catalog entry so the same scorer works on it."""
    return {
        "id": f"c-{slug}-{row['id']}", "name": row["name"], "org": row.get("org") or community_name, "level": "community", "type": row.get("type") or "mentorship",
        "summary": row.get("summary") or "", "amount": row.get("amount") or "", "stages": row.get("stages") or list(STAGES), "audiences": row.get("audiences") or [],
        "needs": row.get("needs") or [], "sectors": row.get("sectors") or ["any"], "provinces": ["any"], "restricted_to": [], "requires": {},
        "requirements": row.get("requirements") or [], "deadline": row.get("deadline") or {"kind": "rolling", "date": None, "note": ""},
        "status": row.get("status") or "open", "phase": "learn", "apply_url": row.get("apply_url") or f"/c/{slug}", "source_url": f"/c/{slug}",
        "verified": "official", "last_checked": (row.get("updated_at") or "")[:10],
        "community": {"slug": slug, "name": community_name},
    }
