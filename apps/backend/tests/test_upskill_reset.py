"""Resetting the challenge to day 0: no progress, not started, curriculum and settings intact."""
import asyncio

from conftest import topic_id
from services import upskill_learning as L

SEEDED = ("up_topics", "up_topic_progress", "up_plan_days", "up_day_state", "up_day_tasks", "up_gates",
          "up_milestones", "up_capstone_items", "up_design_cases", "up_machine_coding", "up_star_stories")


def _do_some_work(api):
    t = topic_id(api, "Prefix sums and suffix sums")
    api.patch(f"/upskill/topics/{t}", json={"status": "practicing", "confidence": 4, "notes": "running totals"})
    api.post(f"/upskill/topics/{t}/evidence", json={"type": "solved_problem", "title": "Range sum", "url": "https://leetcode.com/rs"})
    api.post("/upskill/blocks", json={"category": "dsa", "minutes": 60, "learned": "Prefix sums for range queries"})
    api.post("/upskill/dsa", json={"title": "Two Sum", "approach": "hash map in one pass", "time_complexity": "O(n)", "independent": True})
    api.post("/upskill/days/1/tasks/0", json={"done": True})
    api.post("/upskill/days/3/reschedule", json={"to_date": "2026-03-01", "reason": "Conference", "kind": "defer"})
    api.post("/upskill/rest-days", json={"reason": "rest"})
    api.post("/upskill/milestones/1/accept", json={"url": "https://github.com/me/starter"})
    api.put("/upskill/reflections/1", json={"answers": {"0": "Hashing"}})
    api.post("/upskill/library/w01-big-o-intuition/studied", json={"studied": True})
    return t


def test_reset_returns_to_day_zero_and_keeps_goal_and_settings(started, sql):
    api = started
    t = _do_some_work(api)
    api.patch("/upskill/settings", json={"study_minutes": {"dsa": 90}})
    assert api.get("/upskill/dashboard").json()["rank"]["xp"] > 0

    out = asyncio.run(L.reset_challenge())
    assert out["reset"] is True and out["rows_cleared"] > 0

    d = api.get("/upskill/dashboard").json()
    assert d["challenge"]["started"] is False and d["challenge"]["start_date"] is None
    assert d["rank"]["xp"] == 0 and d["rank"]["level"] == 0 and d["achievements"]["unlocked"] == 0
    assert d["streak"]["current"] == 0 and d["challenge"]["days_closed"] == 0
    # every kind of progress is gone ...
    for table in ("up_evidence", "up_blocks", "up_dsa_solves", "up_xp_events", "up_reschedules", "up_rest_days",
                  "up_weekly_reflections", "up_library_progress", "up_achievements", "up_review_log"):
        assert sql(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"] == 0, table
    topic = api.get(f"/upskill/topics/{t}").json()
    assert topic["status"] == "not_started" and topic["confidence"] is None and not topic["notes"] and not topic["evidence"]
    assert sql("SELECT COUNT(*) AS n FROM up_day_tasks WHERE done=1")[0]["n"] == 0
    assert sql("SELECT COUNT(*) AS n FROM up_milestones WHERE status != 'pending'")[0]["n"] == 0
    assert sql("SELECT COUNT(*) AS n FROM up_day_state WHERE scheduled_date IS NOT NULL")[0]["n"] == 0   # nothing scheduled
    # ... the curriculum is exactly as before ...
    counts = {tb: sql(f"SELECT COUNT(*) AS n FROM {tb}")[0]["n"] for tb in SEEDED}
    assert counts["up_topics"] == 585 and counts["up_plan_days"] == 210 and counts["up_day_state"] == 210
    assert counts["up_topic_progress"] == 585 and counts["up_gates"] == 20 and counts["up_milestones"] == 30
    # ... and the goal and settings survived
    cfg = api.get("/upskill/settings").json()["config"]
    assert cfg["goal"].startswith("Become a strong") and cfg["study_minutes"]["dsa"] == 90


def test_after_a_reset_the_challenge_starts_again_from_day_one(started, sql):
    api = started
    _do_some_work(api)
    assert api.post("/upskill/start", json={}).status_code == 409           # already started
    asyncio.run(L.reset_challenge())
    r = api.post("/upskill/start", json={"start_date": "2026-02-02"})
    assert r.status_code == 200 and r.json()["start_date"] == "2026-02-02"
    day1 = api.get("/upskill/days/1").json()
    assert day1["scheduled_date"] == "2026-02-02" and day1["status"] == "planned" and day1["move_count"] == 0
    d = api.get("/upskill/dashboard").json()
    assert d["challenge"]["started"] is True and d["challenge"]["start_date"] == "2026-02-02"
    assert d["rank"]["xp"] == 0 and d["challenge"]["days_closed"] == 0


def test_resetting_twice_or_before_starting_is_harmless(api):
    asyncio.run(L.reset_challenge())
    asyncio.run(L.reset_challenge())
    assert api.get("/upskill/dashboard").json()["challenge"]["started"] is False


def test_reset_never_touches_the_rest_of_orbit(started, sql):
    sql("INSERT INTO tasks(title,priority,created_at,updated_at) VALUES ('Keep me','high',1.0,1.0)")
    sql("INSERT INTO reminders(title,due_at,created_at) VALUES ('Standup',1.0,1.0)")
    asyncio.run(L.reset_challenge())
    assert sql("SELECT title FROM tasks") == [{"title": "Keep me"}]
    assert sql("SELECT title FROM reminders") == [{"title": "Standup"}]
