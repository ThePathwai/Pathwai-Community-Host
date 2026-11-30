"""The guide's AI voice: who can use it, what is sent, and that it can only reword facts our rules already chose."""
import asyncio
import os
import sys

os.environ.setdefault("USE_MOCK_DB", "true")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "test")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
try:
    import emergentintegrations  # noqa: F401
except ImportError:   # the same fallback server.py uses
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "_shims"))

import emergentintegrations.llm.chat as llm  # noqa: E402  (the shim in backend/_shims, or the real package)
from routes import navigator as rn  # noqa: E402


def run(co):
    return asyncio.run(co)


def fake_chat(monkeypatch, answer):
    seen = {}

    class Chat:
        def __init__(self, api_key, session_id, system_message=""):
            seen["key"] = api_key

        def with_model(self, *a):
            return self

        async def send_message(self, msg):
            seen["sent"] = msg.text
            if isinstance(answer, Exception):
                raise answer
            return answer
    monkeypatch.setattr(llm, "LlmChat", Chat)
    return seen


def test_off_without_a_key_and_when_switched_off(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ENABLE_AI_CHAT", raising=False)
    assert not rn._ai_on() and run(rn._reword("q", "reply")) is None
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    assert rn._ai_on()
    monkeypatch.setenv("ENABLE_AI_CHAT", "false")
    assert not rn._ai_on()


def test_the_startup_name_is_not_sent(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.delenv("ENABLE_AI_CHAT", raising=False)
    seen = fake_chat(monkeypatch, "Your startup could apply to IRAP, which fits.")
    out = run(rn._reword("what next?", "For Sandbox Heat Ltd: apply to IRAP, which fits.", "Sandbox Heat Ltd"))
    assert out and "Sandbox Heat" not in seen["sent"] and "your startup" in seen["sent"]


def test_wording_that_adds_a_figure_is_dropped(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.delenv("ENABLE_AI_CHAT", raising=False)
    fake_chat(monkeypatch, "IRAP gives up to $500,000 and closes on 2026-12-01.")
    assert run(rn._reword("what next?", "Apply to IRAP, which fits.")) is None
    fake_chat(monkeypatch, "IRAP closes on 2026-12-01, so start now.")
    assert run(rn._reword("what next?", "IRAP closes on 2026-12-01.")) == "IRAP closes on 2026-12-01, so start now."


def test_a_failure_falls_back_to_the_plain_reply(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.delenv("ENABLE_AI_CHAT", raising=False)
    fake_chat(monkeypatch, RuntimeError("down"))
    assert run(rn._reword("q", "reply")) is None


def test_chat_needs_an_account():
    route = next(r for r in rn.router.routes if getattr(r, "path", "").endswith("/navigator/chat"))
    deps = [d.call.__name__ for d in route.dependant.dependencies]
    assert "require_account" in deps
