"""Muse's endpoints end to end on the mock database: consent first, allowance, drafting through a fake model, approval, applied, check-in."""
import asyncio
import json
import os
import sys

os.environ.setdefault("USE_MOCK_DB", "true")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "test")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
try:
    import emergentintegrations  # noqa: F401
except ImportError:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "_shims"))

import pytest  # noqa: E402
from fastapi import HTTPException  # noqa: E402

import llm  # noqa: E402
from database import hub_db  # noqa: E402
from routes import agent as ra  # noqa: E402


def run(co):
    return asyncio.run(co)


PROGRAM = {"id": "irap", "name": "IRAP", "org": "NRC", "apply_url": "https://example.ca/irap", "summary": "Funds R&D for small firms."}
STARTUP = {"name": "Acme Labs", "one_liner": "Battery recycling software for fleets.", "stage": "mvp", "province": "ON"}
ANSWER = json.dumps({"sections": [{"title": "Summary", "text": "Acme Labs makes battery recycling software for fleets.", "source": ["name", "one_liner"]},
                                  {"title": "The problem", "text": "Fleets lose value in old batteries.", "source": ["problem"]},
                                  {"title": "Our solution", "text": "We grade packs for reuse.", "source": ["solution"]},
                                  {"title": "What we are asking for", "text": "Advisory support.", "source": ["ask"]}]})


@pytest.fixture
def setup(monkeypatch):
    acc = {"id": "acc-agent-1", "startup": dict(STARTUP), "age": 30}
    run(hub_db().accounts.delete_many({"id": acc["id"]}))
    run(hub_db().ai_usage.delete_many({"account_id": acc["id"]}))
    run(hub_db().accounts.insert_one(dict(acc)))

    async def programs():
        return [PROGRAM]
    monkeypatch.setattr(ra, "_all_programs", programs)
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.delenv("AGENT_PROVIDER", raising=False)
    monkeypatch.delenv("AGENT_MODEL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    sent = {}

    def fake_ask(record=None):
        async def ask(system, user):
            sent["user"] = user
            if record:
                await record("fake-model", 120, 80)
            return ANSWER
        return ask
    monkeypatch.setattr(llm, "agent_ask", fake_ask)
    return acc, sent


def fresh(acc):
    return run(hub_db().accounts.find_one({"id": acc["id"]}, {"_id": 0}))


def test_nothing_works_until_the_founder_switches_muse_on(setup):
    acc, _ = setup
    with pytest.raises(HTTPException) as e:
        run(ra.agent_new_task(ra.TaskIn(program_id="irap"), acc=fresh(acc)))
    assert e.value.status_code == 403
    run(ra.agent_consent(ra.ConsentIn(on=True), acc=fresh(acc)))
    assert run(ra.agent_new_task(ra.TaskIn(program_id="irap"), acc=fresh(acc)))["task"]["status"] == "needs_info"


def test_full_flow_from_questions_to_check_in(setup):
    acc, sent = setup
    run(ra.agent_consent(ra.ConsentIn(on=True), acc=fresh(acc)))
    task = run(ra.agent_new_task(ra.TaskIn(program_id="irap"), acc=fresh(acc)))["task"]
    assert {m["key"] for m in task["missing"]} == {"problem", "solution", "ask"}
    with pytest.raises(HTTPException) as e:                                   # cannot draft with answers missing
        run(ra.agent_draft(task["id"], acc=fresh(acc)))
    assert e.value.status_code == 409
    run(ra.agent_answers(task["id"], ra.AnswersIn(answers={"problem": "Fleets lose value in old batteries.", "solution": "We grade packs for reuse.", "ask": "Advisory support."}), acc=fresh(acc)))
    assert fresh(acc)["startup"]["pitch"]["problem"].startswith("Fleets")   # filed in the profile, so never asked twice
    drafted = run(ra.agent_draft(task["id"], acc=fresh(acc)))["task"]
    assert drafted["status"] == "ready" and "Acme Labs" in sent["user"]
    assert "acc-agent-1" not in sent["user"] and "email" not in sent["user"].lower()
    assert run(hub_db().ai_usage.count_documents({"account_id": acc["id"]})) == 1
    done = run(ra.agent_execute(task["id"], acc=fresh(acc)))["task"]
    assert done["status"] == "executed" and done["program"]["url"].startswith("https://")
    waiting = run(ra.agent_applied(task["id"], acc=fresh(acc)))["task"]
    assert waiting["status"] == "waiting" and fresh(acc)["applications"][0]["id"] == "irap"
    out = run(ra.agent_check_in(task["id"], ra.CheckInIn(outcome="accepted"), acc=fresh(acc)))["task"]
    assert out["status"] == "done"
    with pytest.raises(HTTPException) as e:
        run(ra.agent_new_task(ra.TaskIn(program_id="irap"), acc=fresh(acc)))  # done one stays; a second would be a fresh application
        run(ra.agent_new_task(ra.TaskIn(program_id="irap"), acc=fresh(acc)))
    assert e.value.status_code == 409


def test_weekly_allowance_stops_drafting(setup, monkeypatch):
    acc, _ = setup
    monkeypatch.setenv("AGENT_WEEKLY_ALLOWANCE", "1")
    run(ra.agent_consent(ra.ConsentIn(on=True), acc=fresh(acc)))
    task = run(ra.agent_new_task(ra.TaskIn(program_id="irap"), acc=fresh(acc)))["task"]
    run(ra.agent_answers(task["id"], ra.AnswersIn(answers={"problem": "Fleets lose value in old batteries.", "solution": "We grade packs for reuse.", "ask": "Advisory support."}), acc=fresh(acc)))
    run(ra.agent_draft(task["id"], acc=fresh(acc)))
    with pytest.raises(HTTPException) as e:
        run(ra.agent_draft(task["id"], acc=fresh(acc)))
    assert e.value.status_code == 429


def test_turning_muse_off_stops_drafting_and_a_bad_model_name_blocks_it(setup, monkeypatch):
    acc, _ = setup
    run(ra.agent_consent(ra.ConsentIn(on=True), acc=fresh(acc)))
    task = run(ra.agent_new_task(ra.TaskIn(program_id="irap"), acc=fresh(acc)))["task"]
    run(ra.agent_answers(task["id"], ra.AnswersIn(answers={"problem": "Fleets lose value.", "solution": "We grade packs.", "ask": "Advice."}), acc=fresh(acc)))
    monkeypatch.setenv("AGENT_MODEL", "muse-spark-1.3-contributor")
    with pytest.raises(HTTPException) as e:
        run(ra.agent_draft(task["id"], acc=fresh(acc)))
    assert e.value.status_code == 503
    monkeypatch.delenv("AGENT_MODEL")
    run(ra.agent_consent(ra.ConsentIn(on=False), acc=fresh(acc)))
    with pytest.raises(HTTPException) as e:
        run(ra.agent_draft(task["id"], acc=fresh(acc)))
    assert e.value.status_code == 403
