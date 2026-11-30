"""Reading what a program is for from its page: the model's answer is only kept when the page backs it up."""
import asyncio
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import navigator as nav
import program_check as pc
import program_job as job
import program_topics as pt

NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
PAGE = ("<html><head><title>Grid Storage Accelerator</title></head><body><h1>Grid Storage Accelerator</h1>"
        "<p>The Grid Storage Accelerator backs early companies building battery storage and other clean energy technology for utilities across Ontario.</p>"
        + "<p>Applicants receive mentorship, lab access and introductions to utilities throughout the twelve week program.</p>" * 6 + "</body></html>")
OPEN_PAGE = ("<html><head><title>Founders Fund</title></head><body><h1>Founders Fund</h1>"
             "<p>We back ambitious founders with a seed investment and hands-on help to get customers.</p>"
             + "<p>Every company is welcome to apply, whatever it makes, and we meet applicants within two weeks.</p>" * 8 + "</body></html>")
PROG = {"id": "gsa", "name": "Grid Storage Accelerator", "org": "Example", "apply_url": "https://example.org/gsa", "summary": "See the program's own site for eligibility."}
QUOTE = "The Grid Storage Accelerator backs early companies building battery storage and other clean energy technology for utilities across Ontario."


def fake(answer):
    calls = []

    async def ask(system, user):
        calls.append(user)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer)
    ask.calls = calls
    return ask


def run(co):
    return asyncio.run(co)


def test_a_focus_with_a_quote_from_the_page_is_kept():
    model = pc.parse_page(PAGE)
    got = run(pt.read_topics(PROG, model, fake({"focus": "topics", "topics": ["energy", "climate", "bogus"], "quote": QUOTE})))
    assert got["topics"] == ["energy", "climate"] and got["version"] == pt.VERSION and got["hash"] == model["hash"]


def test_a_quote_that_is_not_on_the_page_is_not_trusted():
    got = run(pt.read_topics(PROG, pc.parse_page(PAGE), fake({"focus": "topics", "topics": ["energy"], "quote": "Open only to hydrogen fuel cell makers in Quebec and Alberta."})))
    assert got["topics"] is None


def test_a_focus_without_any_quote_is_not_trusted():
    assert run(pt.read_topics(PROG, pc.parse_page(PAGE), fake({"focus": "topics", "topics": ["energy"], "quote": ""})))["topics"] is None


def test_open_to_any_business_is_believed_only_when_the_page_names_no_topic():
    open_model = pc.parse_page(OPEN_PAGE)
    assert run(pt.read_topics(PROG, open_model, fake({"focus": "open", "topics": [], "quote": ""})))["topics"] == []
    # the model says "open" but the page opens by naming battery storage and clean energy: distrusted
    assert run(pt.read_topics(PROG, pc.parse_page(PAGE), fake({"focus": "open", "topics": [], "quote": ""})))["topics"] is None


def test_unclear_and_garbage_answers_keep_nothing_but_are_remembered():
    m = pc.parse_page(PAGE)
    for ans in ({"focus": "unclear", "topics": [], "quote": ""}, "not json at all", json.dumps(["a"])):
        got = run(pt.read_topics(PROG, m, fake(ans)))
        assert got["topics"] is None and got["hash"] == m["hash"]


def test_a_failed_call_returns_none_so_it_is_tried_again():
    assert run(pt.read_topics(PROG, pc.parse_page(PAGE), fake(RuntimeError("down")))) is None


def test_a_page_with_no_text_is_never_sent():
    ask = fake({"focus": "open"})
    assert run(pt.read_topics(PROG, pc.parse_page("<html><body><p>hi</p></body></html>"), ask)) is None and not ask.calls


def test_only_the_program_page_is_sent():
    ask = fake({"focus": "unclear"})
    run(pt.read_topics(PROG, pc.parse_page(PAGE), ask))
    assert len(ask.calls) == 1 and "Grid Storage Accelerator" in ask.calls[0]


def test_hand_set_topics_and_unchanged_pages_are_not_asked_again():
    m = pc.parse_page(PAGE)
    assert not pt.needs_reading({**PROG, "topics": ["energy"]}, None, m)
    assert not pt.needs_reading({**PROG, "topics": []}, None, m)
    assert pt.needs_reading(PROG, None, m)
    prev = {"llm_topics": {"topics": ["energy"], "version": pt.VERSION, "hash": m["hash"]}}
    assert not pt.needs_reading(PROG, prev, m)
    assert pt.needs_reading(PROG, {"llm_topics": {**prev["llm_topics"], "hash": "other"}}, m)
    assert pt.needs_reading(PROG, {"llm_topics": {**prev["llm_topics"], "version": "old"}}, m)


def _chk(topics):
    return {"id": "gsa", "ok": True, "checked_at": NOW.isoformat(), "host": "example.org", "requirements": [], "llm_topics": {"topics": topics, "quote": QUOTE}}


def test_what_the_page_says_becomes_the_programs_focus():
    out = pc.merge_check(PROG, _chk(["energy"]))
    assert out["topics"] == ["energy"] and out["page_check"]["topics"]["evidence"] == QUOTE
    assert nav.program_topics(out) == ["energy"] and not nav.program_unread(out)
    assert pc.merge_check(PROG, _chk([]))["topics"] == []   # open to any business: read, no focus


def test_a_focus_set_by_hand_always_wins_over_the_page():
    out = pc.merge_check({**PROG, "topics": ["mobility"]}, _chk(["energy"]))
    assert out["topics"] == ["mobility"]


def test_an_unclear_page_leaves_the_program_unread():
    out = pc.merge_check(PROG, _chk(None))
    assert "topics" not in out and nav.program_unread(out)


def test_a_failed_page_read_does_not_set_a_focus():
    out = pc.merge_check(PROG, {**_chk(["energy"]), "ok": False})
    assert "topics" not in out


class FakeCol:
    def __init__(self, doc=None):
        self.doc = doc

    async def find_one(self, q):
        return self.doc


class FakeDb:
    def __init__(self, prev=None):
        self.program_checks = FakeCol(prev)


async def _fetch(url):
    return PAGE


def test_the_job_stores_what_was_read_and_reuses_it_while_the_page_is_unchanged():
    ask = fake({"focus": "topics", "topics": ["energy"], "quote": QUOTE})
    first = run(job.check_program(FakeDb(), PROG, fetch=_fetch, robots={"https://example.org": ("none", None)}, now=NOW, ask=ask))
    assert first["ok"] and first["llm_topics"]["topics"] == ["energy"] and len(ask.calls) == 1
    again = run(job.check_program(FakeDb(first), PROG, fetch=_fetch, robots={"https://example.org": ("none", None)}, now=NOW, ask=ask))
    assert again["llm_topics"] == first["llm_topics"] and len(ask.calls) == 1   # same page: no second call


def test_no_key_means_no_call_and_the_check_still_works(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert not pt.enabled()
    out = run(job.check_program(FakeDb(), PROG, fetch=_fetch, robots={"https://example.org": ("none", None)}, now=NOW))
    assert out["ok"] and "llm_topics" not in out


def test_the_key_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    assert pt.enabled()
    monkeypatch.setenv("PROGRAM_TOPICS_LLM", "false")
    assert not pt.enabled()
