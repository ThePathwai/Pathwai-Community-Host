"""The matcher reads what the founder says their business is about, not only the needs they ticked."""
from datetime import date

import navigator as nav

TODAY = date(2026, 11, 30)
BASE = {"stage": "prototype", "needs": ["rd"], "province": "ON", "incorporated": "yes", "employees": 3}


def rd_ids(profile, groups=("matches",)):
    res = nav.suggest(nav.load_catalog()["programs"], profile, TODAY)
    return [r["id"] for g in groups for r in res[g] if "rd" in (r.get("needs") or ["rd"])]


def test_topics_are_read_from_the_founders_words():
    assert "energy" in nav.topics_in("We build grid battery storage")
    assert "food" in nav.topics_in("a food delivery app")
    assert "ai" in nav.topics_in("AI for hospitals") and "ai" not in nav.topics_in("we aim to help")


def test_normalise_reads_one_liner_goal_and_pitch():
    p = nav.normalize_profile({**BASE, "one_liner": "battery storage", "pitch": {"solution": "AI scans"}})
    assert {"energy", "ai"} <= set(p["topics"])
    assert nav.normalize_profile(p)["topics"] == p["topics"]   # normalising twice keeps them


def test_rd_picks_follow_the_business_not_just_the_need():
    programs = nav.load_catalog()["programs"]
    by_id = {p["id"]: p for p in programs}
    energy = nav.suggest(programs, {**BASE, "one_liner": "grid battery storage for utilities"}, TODAY)
    food = nav.suggest(programs, {**BASE, "one_liner": "plant-based food products"}, TODAY)
    top = lambda res: [r["id"] for r in res["matches"] if "rd" in by_id[r["id"]].get("needs", [])][:3]
    assert top(energy) != top(food)
    assert any("energy" in (by_id[i].get("topics") or []) for i in top(energy))
    assert any("food" in (by_id[i].get("topics") or []) for i in top(food))


def test_a_program_for_another_field_is_not_a_good_match():
    programs = nav.load_catalog()["programs"]
    res = nav.suggest(programs, {**BASE, "one_liner": "grid battery storage for utilities"}, TODAY)
    strong = {r["id"] for r in res["matches"]}
    assert "ovin-rd" not in strong   # an Ontario vehicle-innovation program (focus: mobility)


def test_no_description_changes_nothing():
    programs = nav.load_catalog()["programs"]
    a = nav.suggest(programs, BASE, TODAY)
    assert [r["id"] for r in a["matches"]] == [r["id"] for r in nav.suggest(programs, {**BASE, "one_liner": ""}, TODAY)["matches"]]


def test_the_route_says_what_it_read():
    res = nav.route_plan(nav.load_catalog()["programs"], {**BASE, "one_liner": "grid battery storage"}, [], TODAY)
    assert "clean energy" in res["described"]
    top = res["options"][0]["programs"][0]["id"] if res["options"] and res["options"][0].get("programs") else None
    assert top is None or top != "sif"


def test_a_described_business_meets_a_sector_focus_without_picking_a_sector():
    programs = nav.load_catalog()["programs"]
    res = nav.suggest(programs, {**BASE, "one_liner": "grid battery storage"}, TODAY, limit=700)
    row = next(r for r in res["matches"] if r["id"] == "bbf-nrc-irap-clean-technology-program")
    assert row["fit"] == "strong"
    assert not any("add your sector" in c for c in row["cautions"])
