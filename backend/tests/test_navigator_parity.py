"""The Navigator's matching rules exist twice: backend/navigator.py (the real site) and
frontend/src/lib/navigator.js (the in-browser demo). They must give the same answers. This runs both on the same
profiles and compares everything a person sees. Skipped when node is not installed."""
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest

import navigator as nav

ROOT = Path(__file__).resolve().parents[2]
JS = ROOT / "frontend" / "src" / "lib" / "navigator.js"
TODAY = "2026-10-27"


def cases():
    out = []
    stages = nav.STAGES
    needs = [[], ["funding"], ["mentorship", "network"], ["export", "customers", "funding"], ["rd", "ip", "tax", "talent"], ["tools", "legal"]]
    auds = [[], ["women"], ["black"], ["indigenous", "student"], ["newcomer"]]
    for i, (st, nd, au) in enumerate(itertools.product(stages, needs, auds)):
        out.append({
            "stage": st, "needs": nd, "audiences": au, "gender": ["", "female", "male", "other", "", "female"][i % 6],
            "age": [None, 19, 27, 35, 44][i % 5], "province": ["ON", "BC", "ON", "QC", "ON"][i % 5],
            "sectors": [[], ["tech"], ["hardware", "mobility"], ["food"], ["health", "cleantech"]][(i // 3) % 5],
            "incorporated": ["yes", "no", None, "unsure", "yes"][i % 5], "employees": [None, 1, 8, 120, 600][(i // 2) % 5],
            "city": ["", "Toronto", "St. Catharines, ON", "Ottawa", "Liberty Village", "Sudbury", "kitchener", "GTA", "Hamilton"][i % 9], "student": i % 7 == 0,
        })
    words = [
        "", "We make grid battery storage for utilities", "A food delivery app for restaurants", "AI software that reads medical scans for hospitals",
        "Hardware robots for factories and mining", "Ocean plastics and clean water filters", "Mental health app, Innovation Factory alumni", "We aim to help schools teach coding",
    ]
    for i, w in enumerate(words):
        out.append({"stage": ["idea", "prototype", "launched", "revenue"][i % 4], "needs": ["rd"] if i % 2 == 0 else ["rd", "funding"], "province": "ON", "incorporated": "yes", "employees": 3,
                    "one_liner": w, "goal": "scale up" if i % 3 == 0 else "", "pitch": {"problem": w[:40], "solution": w[10:]} if i % 2 else None})
    grades = {"irap": {"g": 3, "note": "Backs early companies building new technology."}, "sif": {"g": 0, "note": ""}, "ovin-rd": {"g": 0, "note": ""}, "global-innovation-clusters": {"g": 2, "note": "  Open to  this field. "},
              "bbf-nrc-irap-clean-technology-program": {"g": 1}, "bogus": {"g": 9}, "x": {"g": True}}
    for st in ("idea", "prototype", "revenue"):   # a language model's grades (match_ai.py): the same re-ordering, reasons and cautions on both sides
        out.append({"stage": st, "needs": ["rd", "funding"], "province": "ON", "incorporated": "yes", "employees": 4, "one_liner": "We store energy in sand", "ai_fit": grades})
    out.append({"stage": "idea", "needs": ["rd"], "topics": ["energy"]})   # an already-normalised profile keeps what was read
    out += [{}, {"stage": "wizard", "age": "x"}, {"stage": "growth", "employees": "12", "age": "30"}]
    return out


COMMUNITIES = [
    {"slug": "a", "name": "A Hub", "kind": "k", "tagline": "t", "members": 10, "program_count": 2, "navigator": {"stages": ["idea", "prototype"], "provides": ["mentorship", "network"], "audiences": ["black"], "sectors": ["tech"], "city": "Toronto", "provinces": ["ON"], "blurb": "b"}},
    {"slug": "b", "name": "B Hub", "kind": "k", "tagline": "t", "members": 5, "program_count": 0, "navigator": {"stages": ["revenue"], "provides": ["funding"], "audiences": [], "sectors": [], "city": "", "provinces": ["BC"]}},
]


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_python_and_javascript_rules_agree():
    programs = [dict(p) for p in nav.load_catalog()["programs"]]
    for i, p in enumerate(programs):   # some programs carry what the page reader confirmed: both sides must then stop asking the founder to re-check those
        if i % 3 == 0 and p.get("requirements"):
            p["page_check"] = {"ok": True, "confirmed": p["requirements"][:2]}
    cs = cases()
    with tempfile.TemporaryDirectory() as tmp:
        mjs = Path(tmp) / "navigator.mjs"
        shutil.copy(JS, mjs)
        runner = Path(tmp) / "run.mjs"
        runner.write_text(
            "import * as n from './navigator.mjs';\nimport fs from 'fs';\n"
            "const d = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));\n"
            "const out = d.cases.map(c => ({ s: n.suggest(d.programs, c, d.today), c: n.rankCommunities(d.communities, c) }));\n"
            "process.stdout.write(JSON.stringify(out));\n"
        )
        data = Path(tmp) / "in.json"
        data.write_text(json.dumps({"cases": cs, "programs": programs, "communities": COMMUNITIES, "today": TODAY}))
        res = subprocess.run(["node", str(runner), str(data)], capture_output=True, text=True, timeout=120)
        assert res.returncode == 0, res.stderr
        js = json.loads(res.stdout)

    def shape(r):
        rows = lambda xs: [(x["id"], x["fit"], x["score"], x["status"], x["reasons"], x["cautions"], x["checks"]) for x in xs]
        return {"matches": rows(r["matches"]), "more": rows(r["more"]), "later": rows(r["later"]), "skipped": r["skipped"], "totals": r["totals"], "others": [(o["id"], o["status"], o["cautions"], o["checks"]) for o in r["others"]], "path": r["path"], "summary": r["summary"], "profile": r["profile"], "trajectory": r["trajectory"]}

    today = date.fromisoformat(TODAY)
    assert len(js) == len(cs) > 100
    for case, got in zip(cs, js):
        want = nav.suggest(programs, case, today)
        want = json.loads(json.dumps(want))
        assert shape(got["s"]) == shape(want), f"rules differ for {case}"
        wc = [(x["slug"], x["score"], x["reasons"]) for x in nav.rank_communities(COMMUNITIES, case)]
        gc = [(x["slug"], x["score"], x["reasons"]) for x in got["c"]]
        assert gc == wc, f"community ranking differs for {case}"


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_topic_list_is_the_same_on_both_sides():
    with tempfile.TemporaryDirectory() as tmp:
        mjs = Path(tmp) / "navigator.mjs"
        shutil.copy(JS, mjs)
        res = subprocess.run(["node", "--input-type=module", "-e", f"import * as n from '{mjs}'; process.stdout.write(JSON.stringify(n.TOPICS));"], capture_output=True, text=True, timeout=60)
        assert res.returncode == 0, res.stderr
        assert json.loads(res.stdout) == nav.TOPICS


def test_the_demo_catalog_copy_matches_the_real_one():
    real = (ROOT / "backend" / "data" / "programs_ca.json").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "src" / "preview" / "programs_ca.json").read_text(encoding="utf-8")
    assert json.loads(real) == json.loads(demo), "copy backend/data/programs_ca.json to frontend/src/preview/programs_ca.json"


def _stage_names(t):
    return [c["stage"] for c in t["stages"]]


def test_trajectory_has_every_stage_and_marks_where_you_are():
    programs = nav.load_catalog()["programs"]
    for stage in nav.STAGES:
        t = nav.trajectory(programs, {"stage": stage, "province": "ON"}, date.fromisoformat(TODAY))
        assert _stage_names(t) == nav.STAGES
        idx = nav.STAGES.index(stage)
        assert [c["state"] for c in t["stages"]] == ["past"] * idx + ["current"] + ["future"] * (len(nav.STAGES) - idx - 1)
        assert t["index"] == idx and t["story"]


def test_trajectory_shows_a_program_in_one_column_only():
    programs = nav.load_catalog()["programs"]
    t = nav.trajectory(programs, {"stage": "launched", "province": "ON", "audiences": ["black"], "age": 34}, date.fromisoformat(TODAY))
    ids = [r["id"] for c in t["stages"] for r in c["programs"]] + [r["id"] for r in t["anytime"]]
    assert len(ids) == len(set(ids)) and len(ids) >= 8


def test_trajectory_respects_hard_rules_all_the_way_along():
    programs = nav.load_catalog()["programs"]
    t = nav.trajectory(programs, {"stage": "idea", "province": "BC", "age": 52}, date.fromisoformat(TODAY))
    ids = {r["id"] for c in t["stages"] for r in c["programs"]} | {r["id"] for r in t["anytime"]}
    assert "besp" not in ids and "dmz-bip" not in ids          # group-specific, and this founder is not in the group
    assert "futurpreneur-core" not in ids                       # age limit
    assert "alberta-catalyzer" not in ids                       # Alberta only


def test_catalog_is_populated_with_every_kind_of_program():
    programs = nav.load_catalog()["programs"]
    assert len(programs) >= 55
    kinds = {p["type"] for p in programs}
    assert {"grant", "loan", "incubator", "accelerator", "investor", "resource", "tax_credit"} <= kinds
    assert len({p["id"] for p in programs}) == len(programs)
    for p in programs:
        assert p["type"] in nav.TYPES and p["verified"] in ("official", "third_party", "unconfirmed")
        assert p["apply_url"].startswith("https://") and p["source_url"].startswith("https://")


def test_not_every_program_is_tied_to_a_stage():
    """Resources and programs that serve four or more stages sit under the route; stage columns may be short or empty."""
    programs = nav.load_catalog()["programs"]
    by_id = {p["id"]: p for p in programs}
    t = nav.trajectory(programs, {"stage": "launched", "province": "ON"}, date.fromisoformat(TODAY))
    assert t["anytime"] and t["anytime_total"] >= len(t["anytime"])
    assert all(nav._anytime(by_id[r["id"]]) for r in t["anytime"])
    for c in t["stages"]:
        assert all(not nav._anytime(by_id[r["id"]]) for r in c["programs"])
        assert len(c["programs"]) <= (5 if c["state"] == "current" else 3)
    assert any(len(c["programs"]) < 3 for c in t["stages"] if c["state"] != "current")
    # Nothing is forced onto a stage: a founder past the last stage still gets an honest, possibly empty, set of columns.
    top = nav.trajectory(programs, {"stage": "growth", "province": "ON"}, date.fromisoformat(TODAY))
    assert "top of the ladder" in top["story"]
