"""Verifies the import of the two source documents is complete and exact."""
import re

from services import upskill_content as C

CUR = C.docs_dir() / C.CURRICULUM_FILE
PRO = C.docs_dir() / C.PROTOCOL_FILE
EXPECTED_THRESHOLDS = [0, 150, 350, 600, 900, 1250, 1650, 2100, 2600, 3150, 3750, 4400, 5100, 5850, 6650, 7500, 8400, 9350, 10350, 11400]
EXPECTED_RANKS = ["Initiate", "Apprentice", "Problem Solver", "Coder", "Engineer", "Developer", "Analyst", "Architect",
                  "Specialist", "Advanced Engineer", "System Builder", "Backend Engineer", "AI Engineer", "AI Specialist",
                  "Senior Problem Solver", "System Architect", "Production Engineer", "Interview Ready",
                  "Elite Engineer", "Master Engineer"]


def test_six_tracks_and_every_curriculum_item_imported(api):
    tree = api.get("/upskill/curriculum").json()
    assert [t["id"] for t in tree["tracks"]] == [1, 2, 3, 4, 5, 6]
    assert [len(t["modules"]) for t in tree["tracks"]] == [11, 8, 9, 7, 6, 7]
    db_titles = [i["title"] for t in tree["tracks"] for m in t["modules"] for i in m["topics"]]
    # independent re-scan of the markdown: every "- [ ]" line (only inside tracks) must be present, in order
    src, in_tracks = [], False
    for line in CUR.read_text(encoding="utf-8").splitlines():
        if line.startswith("# Track"):
            in_tracks = True
        elif line.startswith("# ") and in_tracks:
            in_tracks = False
        m = re.match(r"^- \[ \] (.+?)\s*$", line)
        if m and in_tracks:
            src.append(m.group(1))
    assert len(src) == 585 == len(db_titles)
    assert sorted(src) == sorted(db_titles)


def test_module_notes_and_hierarchy_kept(api):
    tree = api.get("/upskill/curriculum").json()
    t2 = tree["tracks"][1]["modules"][7]
    assert t2["title"].startswith("System design case studies") and "capacity estimates" in t2["note"]
    t1 = tree["tracks"][0]["modules"]
    assert t1[-1]["title"] == "DSA practice and readiness targets"
    # subtopics are derived from "Heading: a, b, c" items
    first = t1[0]["topics"][0]
    assert first["title"].startswith("Language fundamentals:") and "loops" in first["subtopics"]


def test_30_weeks_210_days_all_populated(api):
    rm = api.get("/upskill/roadmap").json()
    assert len(rm["weeks"]) == 30
    all_days = [d for w in rm["weeks"] for d in w["days"]]
    assert [d["day_no"] for d in all_days] == list(range(1, 211))
    assert all(len(w["days"]) == 7 for w in rm["weeks"])
    assert all(d["plan_text"].strip() and len(d["plan_text"]) > 30 for d in all_days)
    assert all(w["deliverable"] for w in rm["weeks"]) and all(w["focus"] and w["target_rank"] for w in rm["weeks"])


def test_every_day7_is_revision_assessment_day(api):
    rm = api.get("/upskill/roadmap").json()
    for w in rm["weeks"]:
        assert [d["is_review"] for d in w["days"]] == [False] * 6 + [True]
        d7 = w["days"][6]
        assert "weekly rubric" in d7["plan_text"] and "spaced-repetition" in d7["plan_text"]
        assert "remediation" in d7["plan_text"] and "plan the next week" in d7["plan_text"]


def test_plan_text_matches_document_verbatim(api):
    src = {}
    for line in PRO.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^- \*\*Day (\d+) \([^)]*\):\*\*\s*(.+?)\s*$", line)
        if m:
            src[int(m.group(1))] = m.group(2).partition("**Deliverable:**")[0].strip()
    assert len(src) == 210
    for n in (1, 7, 42, 100, 105, 190, 196, 210):
        assert api.get(f"/upskill/days/{n}").json()["plan_text"] == src[n]


def test_ranks_thresholds_and_gates_exact(api):
    meta = api.get("/upskill/meta").json()
    assert [r["rank"] for r in meta["ranks"]] == EXPECTED_RANKS
    assert [r["xp"] for r in meta["ranks"]] == EXPECTED_THRESHOLDS
    assert len(meta["gate_texts"]) == 20
    cfg = api.get("/upskill/settings").json()["config"]
    assert cfg["rank_thresholds"] == EXPECTED_THRESHOLDS


def test_xp_table_rubric_template_exact(api):
    meta = api.get("/upskill/meta").json()
    assert {k: v["xp"] for k, v in meta["xp"].items()} == {
        "focused_session": 10, "dsa_solve": 10, "practical": 15, "explain_back": 10,
        "design_exercise": 15, "assessment_passed": 25, "milestone": 50, "mock_interview": 30}
    assert [(s["key"], s["max"]) for s in meta["rubric"]["sections"]] == [
        ("dsa", 30), ("recall", 20), ("practical", 20), ("design", 20), ("reflection", 10)]
    assert (meta["rubric"]["pass_total"], meta["rubric"]["pass_section_pct"]) == (75, 40)
    assert meta["study_minutes"] == {"dsa": 60, "design_cs": 40, "ai": 40, "practical": 30, "revision": 10}
    assert sum(meta["study_minutes"].values()) == 180


def test_achievement_catalogue_matches_protocol(api):
    items = api.get("/upskill/achievements").json()["items"]
    keys = {a["key"] for a in items}
    assert len(items) == 26
    assert {f"dsa_{n}" for n in (10, 25, 50, 100, 150, 200)} <= keys
    assert {f"streak_{n}" for n in (7, 30, 50, 100)} <= keys
    assert {"design_first", "design_5", "build_deployed_backend", "build_production_api", "build_machine_coding_set",
            "ai_rag", "ai_agent", "ai_eval", "ai_security", "career_first_mock", "career_10_mocks",
            "career_deep_dives", "career_10_star", "rank_10", "rank_15", "rank_20"} <= keys


def test_gate_requirement_titles_resolve_to_real_topics(api):
    tree = api.get("/upskill/curriculum").json()
    titles = [i["title"] for t in tree["tracks"] for m in t["modules"] for i in m["topics"]]
    for lvl, spec in C.GATE_REQS.items():
        for r in spec["reqs"]:
            for p in r.get("titles", []):
                exact = [t for t in titles if t == p]
                hits = exact or [t for t in titles if t.startswith(p)]
                assert len(hits) == 1, (lvl, p, hits)
    assert set(C.GATE_REQS) == set(range(1, 21))


def test_capstone_checklist_and_reflection_template(api):
    cap = api.get("/upskill/capstone").json()
    assert cap["total"] == 16 and cap["done"] == 0 and not cap["accepted"]
    assert len(cap["milestones"]) == 7                       # Week 28 days 190–196
    assert len(api.get("/upskill/reflections/1").json()["questions"]) == 10


def test_design_cases_machine_coding_and_star_slots_seeded(api):
    assert len(api.get("/upskill/design-cases").json()) == 16
    assert len(api.get("/upskill/machine-coding").json()) == 14
    assert len(api.get("/upskill/stories").json()) == 16
