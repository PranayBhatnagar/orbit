"""The in-built library: structure, full Week 1 coverage, topic links, and that every code example RUNS."""
import re
import subprocess
import sys

import pytest

from conftest import topic_id
from services import upskill_content as C
from services import upskill_library as LB

LESSONS = LB.lessons()
FENCE = re.compile(r"^```(\S*)[^\n]*\n(.*?)^```", re.S | re.M)
REQUIRED_SECTIONS = ["why this matters", "core ideas", "practice"]   # "recall check" is extracted into `quiz` (asserted below)


def python_blocks(lesson):
    """Runnable blocks: fenced exactly as ```python  (```python norun is reference-only)."""
    src = (LB.LIB_DIR / lesson["file"]).read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r"^```(python[^\n]*)\n(.*?)^```", src, re.S | re.M):
        if m.group(1).strip() == "python":
            out.append(m.group(2))
    return out


def test_all_week1_lessons_parse_with_unique_ids():
    assert len(LESSONS) == 24
    assert all(l["week"] == 1 for l in LESSONS.values())
    assert len({l["id"] for l in LESSONS.values()}) == 24


def test_every_week1_plan_task_is_covered_by_a_lesson():
    weeks = C.load_content()["weeks"]
    tasks = {f"{d['day_no']}.{i}": t for d in weeks[0]["days"] for i, t in enumerate(d["tasks"])}
    assert len(tasks) == 32                                          # 6+4+4+5+4+4+5
    covered = {c for l in LESSONS.values() for c in l["covers"]}
    assert covered <= set(tasks), f"covers references unknown tasks: {covered - set(tasks)}"
    assert set(tasks) - covered == set(), f"uncovered Week 1 tasks: { {k: tasks[k] for k in set(tasks) - covered} }"
    for l in LESSONS.values():                                       # a lesson is shown on the days it teaches
        for c in l["covers"]:
            assert int(c.split(".")[0]) in l["days"], (l["id"], c)


def test_every_lesson_topic_resolves_to_exactly_one_curriculum_topic():
    titles = [i["title"] for t in C.load_content()["tracks"] for m in t["modules"] for i in m["items"]]
    for l in LESSONS.values():
        assert l["topics"], l["id"]
        for t in l["topics"]:
            assert titles.count(t) == 1, (l["id"], t, titles.count(t))


@pytest.mark.parametrize("lid", sorted(LESSONS))
def test_lesson_structure_is_complete(lid):
    l = LESSONS[lid]
    titles = [s["title"].lower() for s in l["sections"]]
    for req in REQUIRED_SECTIONS:
        assert any(t.startswith(req) for t in titles), f"{lid} missing section '{req}'"
    assert len(l["quiz"]) >= 3, f"{lid}: needs ≥ 3 recall questions"
    assert all(len(q["q"]) > 10 and len(q["a"]) >= 4 for q in l["quiz"])
    assert len(l["practice"]) >= 3, f"{lid}: needs ≥ 3 practice items"
    assert 20 <= l["minutes"] <= 120 and len(l["summary"]) > 30
    body = " ".join(s["md"] for s in l["sections"])
    assert len(body.split()) > 350, f"{lid} is too thin ({len(body.split())} words)"
    assert python_blocks(l), f"{lid} has no runnable example"


@pytest.mark.parametrize("lid", sorted(LESSONS))
def test_every_runnable_code_example_actually_runs(lid, tmp_path):
    """Executes all ```python blocks of a lesson in order, in a fresh interpreter. Their asserts are the lesson's claims."""
    code = "\n\n".join(python_blocks(LESSONS[lid]))
    assert "assert" in code, f"{lid}: examples should verify their own claims"
    r = subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, f"{lid} example failed:\n{r.stderr[-1500:]}"


def test_no_example_depends_on_network_or_secrets():
    banned = ["requests.post", "requests.get", "anthropic.Anthropic(", "AsyncAnthropic(", "os.environ[", "api_key="]
    for l in LESSONS.values():
        for block in python_blocks(l):
            for b in banned:
                assert b not in block, f"{l['id']}: runnable block uses {b}"


def test_library_api_index_lesson_and_studied_marker_awards_no_xp(started):
    api = started
    idx = api.get("/upskill/library").json()
    assert idx["total"] == 24 and idx["weeks_available"] == [1] and idx["studied"] == 0
    first = idx["lessons"][0]
    lesson = api.get(f"/upskill/library/{first['id']}").json()
    assert lesson["sections"] and lesson["quiz"] and lesson["practice"]
    assert all(c["task"] for c in lesson["covered_tasks"])             # each covered task text resolved from the plan
    assert lesson["topic_links"] and all("id" in t for t in lesson["topic_links"])
    assert api.post(f"/upskill/library/{first['id']}/studied", json={"studied": True}).json()["studied"] is True
    assert api.get("/upskill/library").json()["studied"] == 1
    assert api.get("/upskill/xp").json()["total_xp"] == 0               # reading is passive: no XP, ever
    api.post(f"/upskill/library/{first['id']}/studied", json={"studied": False})
    assert api.get("/upskill/library").json()["studied"] == 0
    assert api.get("/upskill/library/nope").status_code == 404
    assert api.post("/upskill/library/nope/studied", json={}).status_code == 404


def test_lessons_surface_on_the_right_days_and_topics(started):
    api = started
    for n in range(1, 8):
        assert api.get(f"/upskill/days/{n}").json()["lessons"], f"day {n} has no study material"
    assert [l["id"] for l in api.get("/upskill/days/1").json()["lessons"]] == [       # taught in plan-task order
        "w01-kickoff-diagnostic-repo", "w01-big-o", "w01-python-vars-functions", "w01-client-server", "w01-llm-token-basics"]
    assert [l["id"] for l in api.get("/upskill/library").json()["lessons"]][:2] == ["w01-kickoff-diagnostic-repo", "w01-big-o"]
    assert api.get("/upskill/days/8").json()["lessons"] == []           # Week 2 isn't written yet
    t = topic_id(api, "Big-O notation; time and space complexity")
    assert [l["id"] for l in api.get(f"/upskill/topics/{t}").json()["lessons"]] == ["w01-big-o", "w01-analyzing-nested-loops"]   # plan order


def test_library_progress_survives_reseed(started, sql):
    from services import upskill_learning as L
    import asyncio
    started.post("/upskill/library/w01-big-o/studied", json={"studied": True})
    asyncio.run(L.ensure_seed(force=True))
    assert sql("SELECT lesson_id FROM up_library_progress") == [{"lesson_id": "w01-big-o"}]
