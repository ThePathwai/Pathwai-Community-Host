"""Typed needs steer the answer at once; the profile changes only after approval, in summary form, with nothing dropped and nothing invented."""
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

import profile_notes as pn  # noqa: E402
from database import hub_db  # noqa: E402
from routes import navigator as rn  # noqa: E402
from routes import profile_notes as rpn  # noqa: E402


def run(co):
    return asyncio.run(co)


ST = {"name": "Acme", "stage": "prototype", "province": "ON", "needs": ["funding"], "goal": "Sign one pilot.",
      "pitch": {"problem": "Fleets waste 30 percent of battery value."}}


def fake(answer):
    async def ask(system, user):
        ask.seen = user
        return answer if isinstance(answer, str) else json.dumps(answer)
    return ask


def test_steering_adds_needs_and_topics_for_this_answer_only():
    raw = {"stage": "prototype", "needs": ["funding"], "topics": []}
    got = pn.rules_read("we need help with R&D and a patent for our battery")
    out = pn.steer(raw, got)
    assert "rd" in out["needs"] and "ip" in out["needs"] and out["needs"][0] == "funding"
    assert raw["needs"] == ["funding"]                                  # the profile itself is untouched


def test_without_a_model_the_words_steer_but_nothing_is_offered():
    got = run(pn.read("we need help hiring a developer for the pilot", {**ST, "needs": []}))
    assert got["by"] == "rules" and "talent" in got["needs"] and pn.proposal({**ST, "needs": []}, got) is None


def test_a_model_reading_of_a_statement_is_offered_but_already_held_needs_are_not():
    ans = {"needs": ["talent", "funding"], "topics": [], "problem": "", "goal": ""}
    got = run(pn.read("we need help hiring a developer and some funding", ST, ask=fake(ans)))
    assert pn.proposal(ST, got)["needs"]["add"] == ["talent"]          # funding is already on the profile


def test_model_summary_keeps_what_was_there_and_numbers_the_problems():
    ans = {"needs": ["talent", "bogus"], "topics": ["nope"], "problem": "1. Fleets waste 30 percent of battery value.\n2. Clinics cannot find qualified installers.", "goal": ""}
    got = run(pn.read("honestly our biggest headache is that we cannot find qualified installers anywhere", ST, ask=fake(ans)))
    p = pn.proposal(ST, got)
    assert got["by"] == "model" and got["needs"].count("bogus") == 0
    assert p["problem"]["after"].startswith("1. Fleets waste 30 percent") and "2. Clinics" in p["problem"]["after"]
    assert p["needs"]["add"] == ["talent"] and "goal" not in p


def test_model_text_that_drops_old_content_or_invents_a_figure_is_rejected():
    drop = {"problem": "Installers are hard to find.", "needs": [], "topics": [], "goal": ""}
    inv = {"problem": "1. Fleets waste 30 percent of battery value.\n2. We lose 12 installers a year.", "needs": [], "topics": [], "goal": ""}
    for ans in (drop, inv):
        got = run(pn.read("our problem is that installers are really hard to find these days", ST, ask=fake(ans)))
        assert got["problem"] is None
    assert run(pn.read("our problem is that installers are really hard to find these days", ST, ask=fake("not json")))["by"] == "rules"


def test_a_failing_model_never_breaks_steering():
    async def boom(system, user):
        raise RuntimeError("down")
    got = run(pn.read("we need help with R&D funding for the prototype", ST, ask=boom))
    assert got["by"] == "rules" and "rd" in got["needs"]


def test_the_model_sees_only_the_words_and_current_text():
    ask = fake({"needs": [], "topics": [], "problem": "", "goal": ""})
    run(pn.read("our customers keep asking for a lower price on installs", {**ST, "name": "Secret Name Ltd", "city": "Toronto"}, ask=ask))
    assert "Secret Name" not in ask.seen and "Toronto" not in ask.seen and "Fleets waste" in ask.seen


@pytest.fixture
def acc():
    a = {"id": "acc-notes-1", "startup": dict(ST), "age": 30}
    run(hub_db().accounts.delete_many({"id": a["id"]}))
    run(hub_db().accounts.insert_one(dict(a)))
    return a


def fresh(a):
    return run(hub_db().accounts.find_one({"id": a["id"]}, {"_id": 0}))


def test_approving_writes_the_change_and_undo_puts_it_back(acc):
    run(rpn.note_apply(rpn.ApplyIn(needs=["talent"], problem="1. Fleets waste 30 percent of battery value.\n2. Installers are hard to find.", goal="Hire two installers."), acc=fresh(acc)))
    now = fresh(acc)
    assert now["startup"]["needs"] == ["funding", "talent"] and "2. Installers" in now["startup"]["pitch"]["problem"] and now["startup"]["goal"] == "Hire two installers."
    run(rpn.note_undo(acc=fresh(acc)))
    back = fresh(acc)["startup"]
    assert back["needs"] == ["funding"] and back["pitch"]["problem"] == "Fleets waste 30 percent of battery value." and back["goal"] == "Sign one pilot."
    with pytest.raises(HTTPException):
        run(rpn.note_undo(acc=fresh(acc)))


def test_apply_refuses_unknown_needs_and_empty_changes_and_missing_profiles(acc):
    for body in (rpn.ApplyIn(needs=["made-up"]), rpn.ApplyIn()):
        with pytest.raises(HTTPException) as e:
            run(rpn.note_apply(body, acc=fresh(acc)))
        assert e.value.status_code == 400
    run(hub_db().accounts.update_one({"id": acc["id"]}, {"$set": {"startup": {}}}))
    with pytest.raises(HTTPException) as e:
        run(rpn.note_apply(rpn.ApplyIn(needs=["talent"]), acc=fresh(acc)))
    assert e.value.status_code == 400


def test_chat_returns_the_offer_and_saves_nothing(acc, monkeypatch):
    monkeypatch.setattr(pn.ft, "enabled", lambda: True)

    async def model(system, user):
        return json.dumps({"needs": ["talent"], "topics": [], "problem": "", "goal": ""})
    monkeypatch.setattr(pn.pt, "openai_ask", lambda: model)
    async def programs(_acc):
        return []

    async def communities():
        return []
    monkeypatch.setattr(rn, "_mine_programs", programs)
    monkeypatch.setattr(rn, "_opted_in", communities)
    out = run(rn.navigator_chat(rn.ChatIn(message="we need help hiring a developer for the pilot"), request=type("R", (), {"client": type("C", (), {"host": "1.1.1.1"})(), "headers": {}})(), acc=fresh(acc)))
    assert out["proposal"]["needs"]["add"] == ["talent"]
    assert fresh(acc)["startup"]["needs"] == ["funding"]                    # offered, not saved
