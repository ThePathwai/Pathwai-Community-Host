"""Which language model the agent (Muse) talks to, and the rules every call must pass.

The model is a setting, not a decision baked into the code:

  AGENT_PROVIDER   "openai" (default) or "meta"
  AGENT_MODEL      the model name (falls back to LLM_MODEL, then a default)
  AGENT_BASE_URL   where the chat-completions API lives (required for "meta": the address and the request shape come from Meta's developer
                   documentation and must be checked there; this file assumes the common OpenAI-style chat-completions shape)
  AGENT_API_KEY    the key for the provider (for "openai" it falls back to OPENAI_API_KEY)

Two protections that do not depend on anyone remembering them:

  * a model whose name marks it as a data-sharing tier ("contributor", Meta's discounted tier whose prompts are used to train future models) is
    refused outright, for every call in the app, so a founder's details can never be routed into training by a one-word config change;
  * every call can report what it used (tokens in and out, model), so the cost of each founder and each community is measured, not guessed.
"""
from __future__ import annotations

import os
from typing import Awaitable, Callable, Optional

import httpx

Ask = Callable[[str, str], Awaitable[str]]
Record = Callable[[str, int, int], Awaitable[None]]

BLOCKED_WORDS = ("contributor",)
DEFAULT_OPENAI_MODEL = "gpt-5.2"
DEFAULT_OPENAI_URL = "https://api.openai.com/v1"


class ModelNotAllowed(ValueError):
    pass


def guard_model(name: str) -> str:
    """The model name unchanged, or ModelNotAllowed when it names a tier that trains on what we send."""
    low = (name or "").strip().lower()
    if not low:
        raise ModelNotAllowed("no model name set")
    for word in BLOCKED_WORDS:
        if word in low:
            raise ModelNotAllowed(f"model '{name}' is a data-sharing tier and is never allowed")
    return name


def provider() -> str:
    p = os.environ.get("AGENT_PROVIDER", "openai").strip().lower()
    return p if p in ("openai", "meta") else "openai"


def agent_model() -> str:
    return os.environ.get("AGENT_MODEL") or os.environ.get("LLM_MODEL") or (DEFAULT_OPENAI_MODEL if provider() == "openai" else "")


def agent_base_url() -> str:
    url = os.environ.get("AGENT_BASE_URL") or os.environ.get("LLM_BASE_URL") or (DEFAULT_OPENAI_URL if provider() == "openai" else "")
    return url.rstrip("/")


def agent_key() -> str:
    return os.environ.get("AGENT_API_KEY") or (os.environ.get("OPENAI_API_KEY", "") if provider() == "openai" else "")


def enabled() -> bool:
    """The agent can draft only when a key, an address and an allowed model are all set (and AGENT_LLM is not switched off)."""
    if os.environ.get("AGENT_LLM", "").strip().lower() in ("0", "false", "no", "off"):
        return False
    try:
        guard_model(agent_model())
    except ModelNotAllowed:
        return False
    return bool(agent_key() and agent_base_url())


def provider_label() -> str:
    """What the settings screen tells a founder: who the words go to."""
    return {"openai": "OpenAI", "meta": "Meta"}[provider()]


def agent_ask(record: Optional[Record] = None) -> Ask:
    """The real call, in JSON mode. Never logs the key or the text. `record(model, tokens_in, tokens_out)` is awaited after each answer."""
    model = guard_model(agent_model())
    base, key = agent_base_url(), agent_key()

    async def ask(system: str, user: str) -> str:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(base + "/chat/completions", headers={"Authorization": f"Bearer {key}"},
                             json={"model": model, "response_format": {"type": "json_object"},
                                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            r.raise_for_status()
            data = r.json()
        if record:
            use = data.get("usage") or {}
            await record(model, int(use.get("prompt_tokens") or 0), int(use.get("completion_tokens") or 0))
        return data["choices"][0]["message"]["content"]
    return ask
