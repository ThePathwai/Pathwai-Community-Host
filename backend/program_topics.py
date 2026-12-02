"""Reads what a program is FOR from its own official page, so the matcher can compare it with what a founder's business is about.

The catalog only says "see the program's own site" for hundreds of entries, so there is nothing to compare a founder's business against. This
module asks a language model to read the page text once and answer one narrow question: which of our fixed topics (data/topics.json) is this
program focused on, or is it open to any kind of business? It is never asked to rank, score or summarise, and the answer is checked before
it is kept:

  * only topics from our own list are accepted (anything else is dropped);
  * a program the model calls focused on a topic must come with a sentence quoted from the page, and that sentence must really be on the page;
  * a program the model calls open to any business is distrusted when the page itself names a topic in its title or opening text;
  * any failure (no key, network down, bad answer) keeps what we had and leaves the program as "not read" - it never invents a focus.

Only the program's public page text is sent. Nothing about a founder or an account ever goes through here. Off unless OPENAI_API_KEY is set;
PROGRAM_TOPICS_LLM=false turns it off even then."""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Awaitable, Callable, Dict, List, Optional

import httpx

import navigator as nav

log = logging.getLogger(__name__)

# Bump when the question, the topic list or the checks change: pages are then asked about again.
VERSION = "2026-11-30-topics-1"
MAX_PAGE_CHARS = 7000
MAX_TOPICS = 4
DEFAULT_MODEL = "gpt-5.2"

Ask = Callable[[str, str], Awaitable[str]]


def enabled() -> bool:
    if os.environ.get("PROGRAM_TOPICS_LLM", "").strip().lower() in ("0", "false", "no", "off"):
        return False
    return bool(os.environ.get("OPENAI_API_KEY"))


def _topic_list() -> str:
    return "\n".join(f'- {k}: {v["label"]}' for k, v in nav.TOPICS.items())


SYSTEM = (
    "You label Canadian business support programs (grants, loans, accelerators, incubators, mentors, tax credits). "
    "You are given the text of a program's official web page. Decide which fields of business the program is FOCUSED on, using only the page text.\n\n"
    "Topics you may use (use the keys exactly):\n" + _topic_list() + "\n\n"
    "Rules:\n"
    "- A program is focused on a topic only if the page says it is aimed at, reserved for, or prioritises that kind of business or technology. "
    "Examples of a business sector or technology count; examples of past participants, partners or news items do not.\n"
    "- If it accepts any kind of business (or any kind of innovative business), it is open to any business: return an empty list.\n"
    "- Pick at most four topics. Never invent a key that is not in the list.\n"
    "- Who it is for (women, Indigenous founders, youth, a province or a city) is NOT a topic. Ignore it.\n"
    "- If the page text does not make the focus clear, say unclear.\n"
    'Answer with JSON only: {"focus": "topics" | "open" | "unclear", "topics": [keys], "quote": "one sentence copied exactly from the page that shows the focus (empty when focus is open or unclear)"}'
)


def _squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def build_user_message(program: Dict[str, Any], model: Dict[str, Any]) -> str:
    text = model.get("text") or ""
    return f"Program: {program.get('name', '')}\nOrganization: {program.get('org', '')}\nPage title: {model.get('title', '')}\n\nPage text:\n{text[:MAX_PAGE_CHARS]}"


def judge(answer: str, model: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The model's raw answer, checked against the page. Returns {"topics": [...], "quote": str} to keep, or None when it cannot be trusted."""
    try:
        data = json.loads(answer[answer.index("{"): answer.rindex("}") + 1])
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    focus = data.get("focus")
    page = _squash(model.get("text") or "")
    if focus == "open":
        # An "open to anyone" answer is only believed when the start of the page does not itself name a topic.
        opening = " ".join([model.get("title") or "", (model.get("text") or "")[:1500]])
        if nav.topics_in(opening):
            return None
        return {"topics": [], "quote": ""}
    if focus != "topics":
        return None
    raw = data.get("topics")
    topics = [t for t in dict.fromkeys(raw if isinstance(raw, list) else []) if t in nav.TOPICS][:MAX_TOPICS]
    quote = str(data.get("quote") or "").strip()[:400]
    if not topics or len(_squash(quote)) < 20 or _squash(quote) not in page:
        return None   # no proof on the page, so it is not kept
    return {"topics": topics, "quote": quote}


async def read_topics(program: Dict[str, Any], model: Dict[str, Any], ask: Ask) -> Optional[Dict[str, Any]]:
    """Ask once about one page. None only when the call itself failed (so it is tried again); an untrustworthy answer comes back with topics None."""
    if len(model.get("text") or "") < 400:
        return None
    try:
        answer = await ask(SYSTEM, build_user_message(program, model))
    except Exception as e:  # noqa: BLE001 - one failed call must never stop the rest
        log.warning("topic read for %s failed: %s", program.get("id"), e)
        return None
    got = judge(answer, model)
    # An answer we could not trust is remembered as "unclear" (topics None) so the same page is not asked about again until it changes.
    return {**(got if got is not None else {"topics": None, "quote": ""}), "version": VERSION, "hash": model.get("hash")}


def openai_ask() -> Ask:
    """The real call: OpenAI chat completions in JSON mode. The key comes from the environment and is never logged."""
    key = os.environ.get("OPENAI_API_KEY", "")
    base = (os.environ.get("LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    import llm   # lazy: keeps this module importable on its own
    model = llm.guard_model(os.environ.get("PROGRAM_TOPICS_MODEL") or os.environ.get("LLM_MODEL") or DEFAULT_MODEL)   # never a data-sharing tier

    async def ask(system: str, user: str) -> str:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(base + "/chat/completions", headers={"Authorization": f"Bearer {key}"},
                             json={"model": model, "response_format": {"type": "json_object"},
                                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
    return ask


def needs_reading(program: Dict[str, Any], prev: Optional[Dict[str, Any]], model: Dict[str, Any]) -> bool:
    """Ask only when it can change something: not for entries whose focus was set by hand, and not again for a page that has not changed."""
    if isinstance(program.get("topics"), list):
        return False
    got = (prev or {}).get("llm_topics")
    return not (got and got.get("version") == VERSION and got.get("hash") == model.get("hash"))
