"""Muse's task rules: facts only from the profile, nothing invented, nothing approved with gaps, one nudge a week, no data-sharing model tiers."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import agent_tasks as at  # noqa: E402
import llm  # noqa: E402

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
PROGRAM = {"id": "irap", "name": "IRAP", "org": "NRC", "apply_url": "https://example.ca/irap"}
FULL = {"name": "Acme Labs", "one_liner": "Battery recycling software for fleets.", "stage": "mvp", "province": "ON", "sectors": ["cleantech"],
        "employees": 4, "incorporated": True,
        "pitch": {"problem": "Fleets waste 30 percent of battery value.", "solution": "We grade packs for reuse.", "ask": "Advisory support", "traction": "3 pilots"}}


def sections(*rows):
    return json.dumps({"sections": [{"title": t, "text": x, "source": s} for t, x, s in rows]})


def test_facts_come_only_from_profile_and_leave_blanks_out():
    f = at.facts_from({**FULL, "email": "a@b.ca", "city": "Toronto"})
    assert f["name"] == "Acme Labs" and f["traction"] == "3 pilots" and f["employees"] == "4" and f["incorporated"] == "yes"
    assert "email" not in f and "city" not in f
    assert "traction" not in at.facts_from({**FULL, "pitch": {"problem": "x"}})


def test_missing_facts_are_asked_not_guessed():
    t = at.new_task("application", PROGRAM, {"name": "Acme"}, NOW, "t1")
    assert t["status"] == "needs_info" and {m["key"] for m in t["missing"]} >= {"one_liner", "problem", "solution", "ask"}
    assert at.new_task("application", PROGRAM, FULL, NOW, "t2")["status"] == "to_draft"
    with pytest.raises(ValueError):
        at.new_task("email", PROGRAM, FULL, NOW, "t3")


def test_answers_are_filed_in_the_profile_so_nobody_is_asked_twice():
    st = at.merge_answers({"name": "Acme"}, {"problem": "Slow permits", "ask": "Funding", "bogus": "x", "employees": "about 6"})
    assert st["pitch"] == {"problem": "Slow permits", "ask": "Funding"} and st["employees"] == 6 and "bogus" not in st
    t = at.new_task("application", PROGRAM, {"name": "Acme"}, NOW, "t")
    t = at.after_answers(t, at.facts_from(FULL), NOW)
    assert t["status"] == "to_draft" and t["missing"] == []


def test_judge_keeps_grounded_sections_and_turns_inventions_into_gaps():
    facts = at.facts_from(FULL)
    ok = at.judge(sections(("Summary", "Acme Labs makes battery recycling software for fleets.", ["name", "one_liner"]),
                           ("Progress so far", "We have 12 paying customers.", ["traction"]),
                           ("The problem", "Fleets waste 30 percent of battery value.", ["problem"]),
                           ("Why this program", "We would value IRAP.", ["nonexistent"]),
                           ("Our solution", "GAP", [])), facts, "IRAP funds R&D.")
    by = {s["title"]: s for s in ok}
    assert not by["Summary"]["gap"] and not by["The problem"]["gap"]        # 30 is in the profile
    assert by["Progress so far"]["gap"] and by["Progress so far"]["text"] == ""   # 12 customers: invented figure
    assert by["Why this program"]["gap"] and by["Our solution"]["gap"]
    assert at.judge("not json", facts) is None
    assert at.judge(sections(("Summary", "GAP", [])), facts) is None       # nothing usable


def test_cannot_approve_with_gaps_and_edits_fill_them():
    facts = at.facts_from(FULL)
    t = at.new_task("application", PROGRAM, FULL, NOW, "t")
    secs = at.judge(sections(("Summary", "Acme Labs makes battery recycling software.", ["name"]), ("Progress so far", "We have 12 customers.", ["traction"])), facts)
    t = at.with_draft(t, secs, NOW, facts)
    assert t["status"] == "needs_info"
    with pytest.raises(ValueError):
        at.approve(t, NOW)
    t = at.edit_draft(t, {"1": "Three pilots with fleet operators."}, NOW)
    assert t["status"] == "ready" and t["draft"]["edited"]
    assert at.approve(t, NOW)["status"] == "executed"


def test_flow_to_applied_then_check_in_and_one_nudge_a_week():
    facts = at.facts_from(FULL)
    t = at.with_draft(at.new_task("application", PROGRAM, FULL, NOW, "t"),
                      at.judge(sections(("Summary", "Acme Labs makes battery recycling software.", ["name"])), facts), NOW, facts)
    with pytest.raises(ValueError):
        at.mark_applied(t, NOW)                      # not approved yet
    t = at.mark_applied(at.approve(t, NOW), NOW)
    assert t["status"] == "waiting" and t["check_in"]["due"] > NOW.isoformat()
    later = NOW + timedelta(days=15)
    assert at.check_ins_due([t], None, NOW) == [] and at.check_ins_due([t], None, later) == [t]
    assert at.check_ins_due([t], (later - timedelta(days=2)).isoformat(), later) == []     # nudged two days ago
    again = at.answer_check_in(t, "no_news", later)
    assert again["status"] == "waiting" and again["check_in"]["due"] > later.isoformat()
    assert at.answer_check_in(t, "accepted", later)["status"] == "done"
    with pytest.raises(ValueError):
        at.answer_check_in(t, "whatever", later)


def test_directory_members_control_who_may_contact_them():
    assert at.clean_intro_prefs(None) == {"open": False, "weekly_cap": 3, "topics": []}
    assert at.may_receive_intro(None, 0) is not None
    p = {"open": True, "weekly_cap": 2}
    assert at.may_receive_intro(p, 1) is None and at.may_receive_intro(p, 2) is not None
    assert at.clean_intro_prefs({"open": True, "weekly_cap": 999})["weekly_cap"] == at.MAX_WEEKLY_CAP


def test_data_sharing_model_tiers_are_always_refused(monkeypatch):
    for name in ("muse-spark-1.3-contributor", "Muse-Spark-1.2-CONTRIBUTOR"):
        with pytest.raises(llm.ModelNotAllowed):
            llm.guard_model(name)
    assert llm.guard_model("muse-spark-1.3") == "muse-spark-1.3"
    monkeypatch.setenv("AGENT_PROVIDER", "meta")
    monkeypatch.setenv("AGENT_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("AGENT_API_KEY", "k")
    monkeypatch.setenv("AGENT_MODEL", "muse-spark-1.3-contributor")
    assert llm.enabled() is False
    monkeypatch.setenv("AGENT_MODEL", "muse-spark-1.3")
    assert llm.enabled() is True and llm.provider_label() == "Meta"
    with pytest.raises(llm.ModelNotAllowed):
        monkeypatch.setenv("PROGRAM_TOPICS_MODEL", "x-contributor")
        import program_topics
        program_topics.openai_ask()
