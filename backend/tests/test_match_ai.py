"""The language model's grades of how closely programs fit a business: they can lift, explain and stop 'good match', never decide who is eligible."""
import asyncio
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import founder_topics as ft
import match_ai as ma
import navigator as nav

TODAY = date(2026, 11, 30)
NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
ST = {"name": "Ada", "one_liner": "We store energy in sand for district heating", "goal": "pilot with a utility", "stage": "prototype", "needs": ["rd"], "province": "ON",
      "incorporated": True, "employees": 3, "pitch": {"traction": "$48,000 revenue"}}
ACC = {"id": "a1", "startup": ST, "age": 30, "location": "Toronto, ON"}
PROGRAMS = nav.load_catalog()["programs"]
BY = {p["id"]: p for p in PROGRAMS}


def run(co):
    return asyncio.run(co)


def fake(answer):
    calls = []

    async def ask(system, user):
        calls.append(user)
        if isinstance(answer, Exception):
            raise answer
        out = answer(user) if callable(answer) else answer
        return out if isinstance(out, str) else json.dumps(out)
    ask.calls = calls
    return ask


def test_candidates_are_only_programs_the_rules_allow():
    cands = ma.pick_candidates(PROGRAMS, nav.navigator_profile(ACC))
    assert 0 < len(cands) <= ma.CANDIDATES
    ok = {r["id"] for r in nav.suggest(PROGRAMS, nav.navigator_profile(ACC), TODAY, limit=700)["matches"]}
    assert {c["id"] for c in cands} <= ok


def test_what_is_sent_is_the_description_and_public_program_facts():
    cands = ma.pick_candidates(PROGRAMS, nav.navigator_profile(ACC))
    msg = ma.build_message(ST, cands)
    assert "sand" in msg and "prototype" in msg and "rd" in msg
    for private in ("Ada", "48,000", "Toronto", "a1"):
        assert private not in msg.split("Programs")[0]


def test_only_valid_grades_for_given_programs_are_kept():
    cands = ma.pick_candidates(PROGRAMS, nav.navigator_profile(ACC))
    a, b = cands[0]["id"], cands[1]["id"]
    ans = {"grades": [{"id": a, "g": 3, "note": "Backs clean energy companies."}, {"id": b, "g": 7}, {"id": "not-given", "g": 3}, {"id": a, "g": 0}, {"id": cands[2]["id"], "g": "2"}]}
    got = ma.judge(json.dumps(ans), cands, ST)
    assert got == {a: {"g": 3, "note": "Backs clean energy companies."}}


def test_a_reason_with_a_figure_that_was_not_given_is_dropped_but_the_grade_stays():
    cands = ma.pick_candidates(PROGRAMS, nav.navigator_profile(ACC))
    a = cands[0]["id"]
    got = ma.judge(json.dumps({"grades": [{"id": a, "g": 3, "note": "Gives up to $9,999,999 to clean energy."}]}), cands, ST)
    assert got[a] == {"g": 3, "note": ""}


def test_garbage_answers_keep_nothing():
    cands = ma.pick_candidates(PROGRAMS, nav.navigator_profile(ACC))
    for bad in ("nope", json.dumps({"grades": "x"}), json.dumps([1])):
        assert ma.judge(bad, cands, ST) is None


def test_a_high_grade_lifts_and_explains_and_a_zero_stops_good_match():
    prof = nav.navigator_profile(ACC)
    base = nav.suggest(PROGRAMS, prof, TODAY, limit=700)
    row = next(r for r in base["matches"] if r["fit"] == "strong" and BY[r["id"]].get("topics") != [] and nav.program_topics(BY[r["id"]]))
    lifted = nav.suggest(PROGRAMS, {**prof, "ai_fit": {row["id"]: {"g": 3, "note": "Backs companies building heat storage."}}}, TODAY, limit=700)
    r2 = next(r for r in lifted["matches"] if r["id"] == row["id"])
    assert r2["score"] == row["score"] + 3 * nav.AI_WEIGHT and "Backs companies building heat storage." in r2["reasons"]
    zero = nav.suggest(PROGRAMS, {**prof, "ai_fit": {row["id"]: {"g": 0, "note": ""}}}, TODAY, limit=700)
    r3 = next(r for r in zero["matches"] if r["id"] == row["id"])
    assert r3["fit"] == "possible" and any("different field" in c for c in r3["cautions"])


def test_a_zero_never_demotes_a_program_open_to_any_business():
    prof = nav.navigator_profile(ACC)
    row = next(r for r in nav.suggest(PROGRAMS, prof, TODAY, limit=700)["matches"] if BY[r["id"]].get("topics") == [] and r["fit"] == "strong")
    r2 = next(r for r in nav.suggest(PROGRAMS, {**prof, "ai_fit": {row["id"]: {"g": 0, "note": ""}}}, TODAY, limit=700)["matches"] if r["id"] == row["id"])
    assert r2["fit"] == "strong"


def test_grades_can_never_make_an_ineligible_program_eligible():
    prof = {**nav.navigator_profile(ACC), "province": "ON"}
    plain = nav.suggest(PROGRAMS, prof, TODAY, limit=700)
    everything = {p["id"]: {"g": 3, "note": "Perfect."} for p in PROGRAMS}
    boosted = nav.suggest(PROGRAMS, {**prof, "ai_fit": everything}, TODAY, limit=700)
    for group in ("matches", "more"):
        allowed_before = {r["id"] for r in plain["matches"] + plain.get("more", [])}
        assert {r["id"] for r in boosted[group]} <= allowed_before
    assert boosted["totals"] == plain["totals"]


def test_the_profile_only_accepts_the_expected_shape():
    p = nav.normalize_profile({"stage": "idea", "ai_fit": {"a": {"g": 2, "note": "x  y"}, "b": {"g": 9}, "c": {"g": True}, "d": "x", "e": {"g": 1}}})
    assert p["ai_fit"] == {"a": {"g": 2, "note": "x y"}, "e": {"g": 1, "note": ""}}
    assert nav.normalize_profile({"stage": "idea", "ai_fit": "x"})["ai_fit"] == {}


def test_stored_grades_are_used_only_while_they_match_the_profile():
    doc = {"key": ma.key_for(ST), "at": NOW.isoformat(), "grades": {"irap": {"g": 3, "note": "n"}}}
    assert ma.grades_from({**ACC, "ai_fit": doc}) == {"irap": {"g": 3, "note": "n"}}
    edited = {**ACC, "startup": {**ST, "one_liner": "A bakery"}, "ai_fit": doc}
    assert ma.grades_from(edited) == {}
    assert nav.navigator_profile({**ACC, "ai_fit": doc})["ai_fit"] == {"irap": {"g": 3, "note": "n"}}


def test_grades_are_remade_when_stale_and_not_before():
    doc = {"key": ma.key_for(ST), "at": NOW.isoformat(), "grades": {}}
    assert not ma.is_stale({**ACC, "ai_fit": doc}, NOW + timedelta(days=3))
    assert ma.is_stale({**ACC, "ai_fit": doc}, NOW + timedelta(days=8))
    assert ma.is_stale(ACC, NOW)
    assert ma.is_stale({**ACC, "startup": {**ST, "needs": ["funding"]}, "ai_fit": doc}, NOW)


def test_refresh_makes_a_document_and_a_failure_makes_nothing():
    def answer(user):
        ids = [line.split(" | ")[0] for line in user.split("Programs (id | name | what it is):\n")[1].splitlines()]
        return {"grades": [{"id": ids[0], "g": 3, "note": "Backs clean energy companies."}, {"id": ids[1], "g": 1}]}
    ask = fake(answer)
    doc = run(ma.refresh(ACC, PROGRAMS, ask=ask, now=NOW))
    assert doc["key"] == ma.key_for(ST) and len(doc["grades"]) == 2 and len(ask.calls) == 1
    assert run(ma.refresh({**ACC, "ai_fit": doc}, PROGRAMS, ask=ask, now=NOW)) is None and len(ask.calls) == 1   # fresh: not asked again
    assert run(ma.refresh(ACC, PROGRAMS, ask=fake(RuntimeError("down")), now=NOW)) is None
    assert run(ma.refresh({**ACC, "startup": {"stage": "idea"}}, PROGRAMS, ask=ask, now=NOW)) is None   # no description: nothing to grade


def test_it_is_off_without_the_founder_switch(monkeypatch):
    monkeypatch.delenv("FOUNDER_TOPICS_LLM", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    assert run(ma.refresh(ACC, PROGRAMS, now=NOW)) is None
