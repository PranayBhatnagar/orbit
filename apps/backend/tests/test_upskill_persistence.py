"""Persistence across a real process restart + safe, additive migrations."""
import asyncio
import json
import os
import shutil
import subprocess
import sys

from conftest import BACKEND, topic_id
from services import upskill_content as C

READBACK = r"""
import asyncio, json, sys
sys.path.insert(0, %r)
import database
asyncio.run(database.init_db())
from services import upskill_gamify as G, upskill_learning as L, upskill_career as CA, upskill_core as K
async def main():
    await L.ensure_seed()
    d = await G.dashboard()
    led = await L.xp_ledger()
    t = await L.get_topic(int(sys.argv[1]))
    day = await L.day_view(3, with_reviews=False)
    ach = await G.achievements()
    asm = await G.list_assessments()
    rem = await G.list_remediation("open")
    ms = await CA.list_milestones()
    st = await CA.list_stories()
    refl = await G.get_reflection(1)
    blocks = await L.list_blocks()
    dsa = await L.list_dsa_solves()
    print(json.dumps({
        "xp": led["total_xp"], "events": led["count"], "level": d["rank"]["level"], "start": d["challenge"]["start_date"],
        "goal": d["challenge"]["goal"], "topic_status": t["base_status"], "topic_conf": t["confidence"], "topic_notes": t["notes"],
        "topic_next": t["next_review_date"], "evidence": len(t["evidence"]), "day3_to": day["scheduled_date"],
        "day3_orig": day["original_date"], "resched": len(day["reschedules"]), "ach": ach["unlocked"],
        "assess": [(a["kind"], a["week"], a["status"], a["total"]) for a in asm], "rem": len(rem),
        "ms1": [m["status"] for m in ms if m["week"] == 1], "stories_ready": sum(s["ready"] for s in st),
        "reflection": refl["answers"], "blocks": blocks["total"], "minutes": blocks["total_minutes"], "dsa": dsa["independent_count"],
    }))
asyncio.run(main())
"""


def snapshot(db_path, tid):
    env = {**os.environ, "NOTIFI_DB_PATH": db_path}
    out = subprocess.run([sys.executable, "-I", "-c", READBACK % BACKEND, str(tid)], env=env, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_everything_survives_a_process_restart(started, db_path):
    api = started
    t = topic_id(api, "Prefix sums and suffix sums")
    api.patch(f"/upskill/topics/{t}", json={"status": "practicing", "confidence": 4, "notes": "Key idea: running totals"})
    api.post(f"/upskill/topics/{t}/evidence", json={"type": "solved_problem", "title": "Range sum", "url": "https://leetcode.com/rs"})
    api.post("/upskill/blocks", json={"category": "dsa", "minutes": 60, "learned": "Prefix sums for range queries"})
    api.post("/upskill/dsa", json={"title": "Two Sum", "approach": "hash map in one pass", "time_complexity": "O(n)", "independent": True})
    api.post("/upskill/days/3/reschedule", json={"to_date": "2026-03-01", "reason": "Conference", "kind": "defer"})
    a = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 1}).json()
    api.post(f"/upskill/assessments/{a['id']}/submit", json={"sections": {"dsa": 5, "recall": 2, "practical": 2, "reflection": 1}, "feedback": "Weak week, need to redo it.", "evidence": "notes in repo"})
    api.post("/upskill/milestones/1/accept", json={"url": "https://github.com/me/starter"})
    s = api.get("/upskill/stories").json()[0]
    api.patch(f"/upskill/stories/{s['id']}", json={k: "x" * 25 for k in ("situation", "task", "action", "result")})
    api.put("/upskill/reflections/1", json={"answers": {"0": "Hashing and complexity"}})
    before = snapshot(db_path, t)            # fresh process #1
    after = snapshot(db_path, t)             # fresh process #2 (a second "restart")
    assert before == after
    assert before["goal"].startswith("Become") and before["start"] == "2026-01-05"
    assert before["topic_status"] == "practicing" and before["topic_conf"] == 4 and before["topic_notes"] == "Key idea: running totals"
    assert before["topic_next"] == "2026-01-06" and before["evidence"] == 1
    assert before["day3_to"] == "2026-03-01" and before["day3_orig"] == "2026-01-07" and before["resched"] == 1
    assert before["assess"] == [["weekly", 1, "needs_remediation", 12.5]] and before["rem"] >= 1
    assert before["ms1"] == ["accepted"] and before["stories_ready"] == 1 and before["reflection"] == {"0": "Hashing and complexity"}
    assert before["blocks"] == 1 and before["minutes"] == 60 and before["dsa"] == 1
    assert before["xp"] == 10 + 10 + 50 and before["events"] == 3


def test_migration_is_additive_and_leaves_existing_orbit_data_alone(db_path, sql):
    import database
    sql("INSERT INTO reminders(title,due_at,created_at) VALUES ('Standup',1.0,1.0)")
    sql("INSERT INTO tasks(title,priority,created_at,updated_at) VALUES ('Keep me','high',1.0,1.0)")
    for t in [r["name"] for r in sql("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'up_%'")]:
        sql(f"DROP TABLE {t}")                                          # simulate an Orbit DB from before this feature
    assert not sql("SELECT name FROM sqlite_master WHERE name LIKE 'up_%'")
    asyncio.run(database.init_db())
    asyncio.run(database.init_db())                                      # idempotent
    assert sql("SELECT title FROM reminders") == [{"title": "Standup"}]
    assert sql("SELECT title FROM tasks") == [{"title": "Keep me"}]
    assert len(sql("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'up_%'")) >= 25


def test_seeding_is_idempotent_and_keeps_progress(started, sql):
    from services import upskill_learning as L
    api = started
    t = topic_id(api, "Linear search")
    api.post(f"/upskill/topics/{t}/evidence", json={"type": "note", "title": "Practised it", "notes": "Wrote linear search in Python."})
    counts = lambda: [sql(f"SELECT COUNT(*) AS n FROM {x}")[0]["n"] for x in
                      ("up_topics", "up_topic_progress", "up_plan_days", "up_day_state", "up_day_tasks", "up_design_cases",
                       "up_machine_coding", "up_star_stories", "up_capstone_items", "up_milestones", "up_gates")]
    c1 = counts()
    asyncio.run(L.ensure_seed(force=True))
    asyncio.run(L.ensure_seed(force=True))
    assert counts() == c1 and c1[0] == 585 and c1[2] == 210 and c1[3] == 210 and c1[10] == 20
    assert sql("SELECT COUNT(*) AS n FROM up_evidence")[0]["n"] == 1
    assert api.get(f"/upskill/topics/{t}").json()["status"] == "in_progress"
    assert sql("SELECT scheduled_date FROM up_day_state WHERE day_no=1")[0]["scheduled_date"] == "2026-01-05"   # schedule untouched by reseed


def test_changed_curriculum_adds_new_topics_and_hides_never_deletes(started, sql, tmp_path, monkeypatch):
    from services import upskill_learning as L
    api = started
    t = topic_id(api, "Linear search")
    api.post(f"/upskill/topics/{t}/evidence", json={"type": "note", "title": "Practised it", "notes": "Wrote linear search in Python."})
    d = tmp_path / "docs"
    d.mkdir()
    shutil.copy(C.docs_dir() / C.PROTOCOL_FILE, d / C.PROTOCOL_FILE)
    src = (C.docs_dir() / C.CURRICULUM_FILE).read_text(encoding="utf-8")
    assert "- [ ] Linear search\n" in src
    (d / C.CURRICULUM_FILE).write_text(src.replace("- [ ] Linear search\n", "- [ ] Zeta brand-new topic\n"), encoding="utf-8")
    monkeypatch.setenv("NOTIFI_UPSKILL_DOCS", str(d))
    asyncio.run(L.ensure_seed())
    titles = [i["title"] for tr in api.get("/upskill/curriculum").json()["tracks"] for m in tr["modules"] for i in m["topics"]]
    assert "Zeta brand-new topic" in titles and "Linear search" not in titles and len(titles) == 585
    assert sql("SELECT COUNT(*) AS n FROM up_evidence WHERE topic_id=?", (t,))[0]["n"] == 1        # evidence not deleted
    monkeypatch.delenv("NOTIFI_UPSKILL_DOCS")
    asyncio.run(L.ensure_seed())                                                                     # docs restored
    assert api.get(f"/upskill/topics/{t}").json()["title"] == "Linear search"
    assert api.get(f"/upskill/topics/{t}").json()["evidence_count"] == 1                             # progress re-attached
    assert sql("SELECT COUNT(*) AS n FROM up_topics WHERE ord=-1")[0]["n"] == 1                      # the Zeta topic, hidden


def test_challenge_cannot_be_restarted_over_existing_progress(started):
    assert started.post("/upskill/start", json={}).status_code == 409
