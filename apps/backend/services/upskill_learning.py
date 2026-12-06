"""
Upskill — learning engine: seeding, curriculum/topic mastery, spaced repetition,
the daily plan (reschedule / recover), study blocks, and evidence-linked XP.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from typing import Optional

import database
from services import upskill_content as C
from services import upskill_core as K
from services.upskill_core import Err

_seeded_for: Optional[tuple] = None
_TOTAL_DAYS = 210


# ═════════════════════════════ Seeding (idempotent) ══════════════════════════

async def ensure_seed(force: bool = False) -> None:
    """Load docs/upskill/*.md into the DB. Safe to call repeatedly and on every
    start: rows are matched by content-derived keys, user progress lives in
    separate tables, and nothing is ever deleted (removed topics are only hidden)."""
    global _seeded_for
    content = C.load_content()
    marker = (database.DB_PATH, content["hash"])
    if _seeded_for == marker and not force:
        return
    async with K.conn() as db:
        stored = await K.val(db, "SELECT value FROM up_meta WHERE key='seed_hash'")
        if stored != content["hash"] or force:
            await _seed(db, content)
            await db.execute("INSERT INTO up_meta(key,value) VALUES('seed_hash',?) "
                             "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (content["hash"],))
    _seeded_for = marker


def _unique_slug(base: str, seen: set[str]) -> str:
    s, n = base, 2
    while s in seen:
        s = f"{base}-{n}"; n += 1
    seen.add(s)
    return s


async def _seed(db, content: dict) -> None:
    seen_topic_keys: set[str] = set()
    for t in content["tracks"]:
        await db.execute("INSERT INTO up_tracks(id,name) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name",
                         (t["num"], t["name"]))
        mod_seen: set[str] = set()
        for m in t["modules"]:
            mkey = f"m{t['num']}.{_unique_slug(C.slug(m['title'])[:50], mod_seen)}"
            await db.execute(
                "INSERT INTO up_modules(key,track_id,ord,title,note) VALUES(?,?,?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET title=excluded.title, note=excluded.note, ord=excluded.ord",
                (mkey, t["num"], m["num"], m["title"], m["note"]))
            mid = await K.val(db, "SELECT id FROM up_modules WHERE key=?", (mkey,))
            item_seen: set[str] = set()
            for it in m["items"]:
                tkey = f"t{t['num']}.{mkey.split('.',1)[1]}.{_unique_slug(C.slug(it['title'])[:70], item_seen)}"
                seen_topic_keys.add(tkey)
                await db.execute(
                    "INSERT INTO up_topics(key,module_id,track_id,ord,title,subtopics) VALUES(?,?,?,?,?,?) "
                    "ON CONFLICT(key) DO UPDATE SET module_id=excluded.module_id, ord=excluded.ord, "
                    "title=excluded.title, subtopics=excluded.subtopics",
                    (tkey, mid, t["num"], it["ord"], it["title"], json.dumps(it["subtopics"])))
                tid = await K.val(db, "SELECT id FROM up_topics WHERE key=?", (tkey,))
                await db.execute("INSERT OR IGNORE INTO up_topic_progress(topic_id, updated_at) VALUES(?,?)",
                                 (tid, time.time()))
    # topics no longer in the documents are hidden (ord=-1), never deleted
    for r in await K.rows(db, "SELECT id,key FROM up_topics"):
        if r["key"] not in seen_topic_keys:
            await db.execute("UPDATE up_topics SET ord=-1 WHERE id=?", (r["id"],))

    for w in content["weeks"]:
        await db.execute(
            "INSERT INTO up_plan_weeks(week,title,focus,target_rank,deliverable) VALUES(?,?,?,?,?) "
            "ON CONFLICT(week) DO UPDATE SET title=excluded.title, focus=excluded.focus, "
            "target_rank=excluded.target_rank, deliverable=excluded.deliverable",
            (w["week"], w["title"], w["focus"], w["target_rank"], w["deliverable"]))
        await db.execute("INSERT OR IGNORE INTO up_milestones(week) VALUES(?)", (w["week"],))
        for d in w["days"]:
            await db.execute(
                "INSERT INTO up_plan_days(day_no,week,day_in_week,label,plan_text,is_review,tasks) VALUES(?,?,?,?,?,?,?) "
                "ON CONFLICT(day_no) DO UPDATE SET week=excluded.week, day_in_week=excluded.day_in_week, "
                "label=excluded.label, plan_text=excluded.plan_text, is_review=excluded.is_review, tasks=excluded.tasks",
                (d["day_no"], w["week"], d["day_in_week"], d["label"], d["plan"], int(d["is_review"]),
                 json.dumps(d["tasks"])))
            await db.execute("INSERT OR IGNORE INTO up_day_state(day_no) VALUES(?)", (d["day_no"],))
            for i in range(len(d["tasks"])):
                await db.execute("INSERT OR IGNORE INTO up_day_tasks(day_no,idx) VALUES(?,?)", (d["day_no"], i))
        if w["week"] == 28:
            for d in w["days"]:
                await db.execute("INSERT OR IGNORE INTO up_capstone_milestones(day_no,label) VALUES(?,?)",
                                 (d["day_no"], d["plan"]))
    for lvl in range(1, 21):
        await db.execute("INSERT OR IGNORE INTO up_gates(level) VALUES(?)", (lvl,))
    for i, label in enumerate(content["capstone"], 1):
        await db.execute("INSERT INTO up_capstone_items(ord,label) VALUES(?,?) "
                         "ON CONFLICT(ord) DO UPDATE SET label=excluded.label", (i, label))

    def module_items(track: int, title_prefix: str) -> list[str]:
        for t in content["tracks"]:
            if t["num"] == track:
                for m in t["modules"]:
                    if m["title"].startswith(title_prefix):
                        return [i["title"] for i in m["items"]]
        return []

    for title in module_items(2, "System design case studies"):
        await db.execute("INSERT OR IGNORE INTO up_design_cases(slug,title) VALUES(?,?)", (C.slug(title), title))
    for title in module_items(6, "Machine-coding practice"):
        await db.execute("INSERT OR IGNORE INTO up_machine_coding(slug,title) VALUES(?,?)", (C.slug(title), title))
    now = time.time()
    for title in module_items(5, "Behavioral interview STAR library"):
        if not await K.val(db, "SELECT 1 FROM up_star_stories WHERE prompt=? AND custom=0", (title,)):
            await db.execute("INSERT INTO up_star_stories(prompt,created_at,updated_at) VALUES(?,?,?)", (title, now, now))


# ═════════════════════════════ Challenge lifecycle ═══════════════════════════

async def start_challenge(start_date: Optional[str] = None, goal: Optional[str] = None) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        cfg = await K.get_config(db)
        if cfg["started_at"]:
            raise Err("The challenge has already started. Use reschedule/recover to move days.", 409)
        sd = K.parse_date(start_date) or K.today()
        for d in range(1, _TOTAL_DAYS + 1):
            ds = K.add_days(sd, d - 1)
            await db.execute("UPDATE up_day_state SET scheduled_date=?, original_date=? WHERE day_no=?", (ds, ds, d))
        cfg["start_date"] = sd.isoformat()
        cfg["started_at"] = time.time()
        if goal and goal.strip():
            cfg["goal"] = goal.strip()[:500]
        await K.save_config(db, cfg)
        from services import upskill_gamify as G
        await G.refresh(db)
    return {"started": True, "start_date": sd.isoformat()}


# Everything the person produces while doing the challenge, plus the per-day / per-topic state rows that are
# re-created from the curriculum documents. The curriculum itself (tracks, modules, topics, weeks, plan days)
# is never touched, and neither are the person's settings.
_PROGRESS_TABLES = (
    "up_achievements", "up_artifacts", "up_assessments", "up_blocks", "up_day_topics", "up_dsa_solves", "up_evidence",
    "up_gate_evidence", "up_level_history", "up_library_progress", "up_mocks", "up_projects", "up_remediation",
    "up_reschedules", "up_rest_days", "up_review_log", "up_weekly_reflections", "up_xp_events",
    "up_day_state", "up_day_tasks", "up_topic_progress", "up_gates", "up_milestones", "up_capstone_items",
    "up_capstone_milestones", "up_design_cases", "up_machine_coding", "up_star_stories",
)


async def reset_challenge() -> dict:
    """Take the challenge back to day 0: not started, no progress, no XP, no schedule. The person starts again
    from Day 1 and picks a new start date. Their goal and settings (study minutes, thresholds...) are kept."""
    await ensure_seed()
    async with K.conn() as db:
        cleared = {}
        for t in _PROGRESS_TABLES:
            cleared[t] = await K.val(db, f"SELECT count(*) FROM {t}") or 0
            await db.execute(f"DELETE FROM {t}")
        cfg = await K.get_config(db)
        cfg["start_date"] = None
        cfg["started_at"] = None
        await K.save_config(db, cfg)
    await ensure_seed(force=True)           # rebuilds the default day / topic / gate rows from the documents
    async with K.conn() as db:
        from services import upskill_gamify as G
        await G.refresh(db)
    return {"reset": True, "rows_cleared": sum(cleared.values()), "kept": ["goal", "settings"]}


async def update_settings(patch: dict) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        cfg = K.validate_config_patch(patch, await K.get_config(db))
        await K.save_config(db, cfg)
        from services import upskill_gamify as G
        await G.refresh(db)
        return cfg


async def reset_settings_defaults() -> dict:
    """Restore study minutes / XP thresholds to the document defaults (never touches progress)."""
    await ensure_seed()
    async with K.conn() as db:
        cfg = await K.get_config(db)
        d = K.default_config()
        for k in ("study_minutes", "day7_minutes", "rank_thresholds", "min_focus_minutes", "streak_min_minutes",
                  "complete_min_pct", "max_rest_days_per_week", "retake_gap_days", "daily_caps"):
            cfg[k] = d[k]
        await K.save_config(db, cfg)
        from services import upskill_gamify as G
        await G.refresh(db)
        return cfg


# ═════════════════════════════ Curriculum & topics ═══════════════════════════

def effective_status(status: str, next_review: Optional[str], today_s: str) -> str:
    if status in ("practicing", "mastered") and next_review and next_review <= today_s:
        return "review_due"
    return status


_TOPIC_SELECT = """
SELECT t.id, t.key, t.track_id, t.module_id, t.ord, t.title, t.subtopics,
       p.status, p.confidence, p.difficulty, p.last_practiced_at, p.next_review_date, p.review_stage,
       (SELECT COUNT(*) FROM up_evidence e WHERE e.topic_id = t.id) AS evidence_count
FROM up_topics t JOIN up_topic_progress p ON p.topic_id = t.id
"""


async def curriculum(q: Optional[str] = None, track: Optional[int] = None,
                     status: Optional[str] = None) -> dict:
    await ensure_seed()
    ts = K.today_s()
    async with K.conn() as db:
        tracks = await K.rows(db, "SELECT id, name FROM up_tracks ORDER BY id")
        modules = await K.rows(db, "SELECT id, track_id, ord, title, note FROM up_modules ORDER BY track_id, ord")
        topics = await K.rows(db, _TOPIC_SELECT + " WHERE t.ord >= 0 ORDER BY t.track_id, t.module_id, t.ord")
    ql = (q or "").strip().lower()
    by_mod: dict[int, list] = {}
    for t in topics:
        t["subtopics"] = K.jloads(t["subtopics"], [])
        t["base_status"] = t["status"]
        t["status"] = effective_status(t["status"], t["next_review_date"], ts)
        if track and t["track_id"] != track:
            continue
        if status and t["status"] != status:
            continue
        by_mod.setdefault(t["module_id"], []).append(t)
    out_tracks = []
    for tr in tracks:
        if track and tr["id"] != track:
            continue
        mods = []
        for m in modules:
            if m["track_id"] != tr["id"]:
                continue
            items = by_mod.get(m["id"], [])
            if ql:
                module_hit = ql in m["title"].lower()
                items = [i for i in items if module_hit or ql in i["title"].lower()
                         or any(ql in s.lower() for s in i["subtopics"])]
            if (ql or status) and not items:
                continue
            mods.append({**m, "topics": items})
        if mods or not (ql or status):
            counts: dict[str, int] = {}
            for m in mods:
                for i in m["topics"]:
                    counts[i["status"]] = counts.get(i["status"], 0) + 1
            out_tracks.append({**tr, "modules": mods, "counts": counts,
                               "total": sum(len(m["topics"]) for m in mods)})
    return {"tracks": out_tracks, "statuses": C.TOPIC_STATUSES}


async def get_topic(topic_id: int) -> dict:
    await ensure_seed()
    ts = K.today_s()
    async with K.conn() as db:
        t = await K.row(db, _TOPIC_SELECT + " WHERE t.id = ?", (topic_id,))
        if not t:
            raise Err("topic not found", 404)
        p = await K.row(db, "SELECT * FROM up_topic_progress WHERE topic_id=?", (topic_id,))
        mod = await K.row(db, "SELECT title, key FROM up_modules WHERE id=?", (t["module_id"],))
        tr = await K.row(db, "SELECT name FROM up_tracks WHERE id=?", (t["track_id"],))
        t["subtopics"] = K.jloads(t["subtopics"], [])
        t["base_status"] = t["status"]
        t["status"] = effective_status(t["status"], t["next_review_date"], ts)
        t.update({k: p[k] for k in ("notes", "reflection", "first_learned_at", "review_cycles", "mastered_at")})
        t["module"] = mod["title"]
        t["track"] = tr["name"]
        t["evidence"] = await K.rows(db, "SELECT * FROM up_evidence WHERE topic_id=? ORDER BY created_at DESC", (topic_id,))
        for e in t["evidence"]:
            e["criteria"] = [int(c) for c in e["criteria"].split(",") if c]
        t["reviews"] = await K.rows(db, "SELECT * FROM up_review_log WHERE topic_id=? ORDER BY created_at DESC LIMIT 30", (topic_id,))
        t["mastery"] = await mastery_check(db, topic_id)
        t["linked_days"] = await K.rows(
            db, "SELECT d.day_no, d.week, d.label, s.scheduled_date, s.status FROM up_day_topics l "
                "JOIN up_plan_days d ON d.day_no=l.day_no JOIN up_day_state s ON s.day_no=d.day_no "
                "WHERE l.topic_id=? ORDER BY d.day_no", (topic_id,))
        t["intervals"] = C.REVIEW_INTERVALS_DAYS
        from services import upskill_library as LB
        t["lessons"] = await LB.for_topic(db, t["title"])
        return t


async def mastery_check(db, topic_id: int) -> dict:
    """Definition of mastery (curriculum doc): five criteria, each needing real evidence."""
    crit: set[int] = set()
    for e in await K.rows(db, "SELECT criteria FROM up_evidence WHERE topic_id=?", (topic_id,)):
        crit |= {int(c) for c in e["criteria"].split(",") if c}
    succ = await K.rows(db, "SELECT method, stage_before FROM up_review_log WHERE topic_id=? AND outcome='success'",
                        (topic_id,))
    if any(r["method"] == "explain" for r in succ):
        crit.add(1)
    if any(r["method"] in ("resolve", "reimplement") for r in succ):
        crit.add(2)
    if any((r["stage_before"] or 0) >= 1 for r in succ):      # a LATER review, not the first
        crit.add(5)
    items = [{"n": n, "label": label, "met": n in crit} for n, label in C.MASTERY_CRITERIA.items()]
    return {"criteria": items, "can_master": all(i["met"] for i in items),
            "missing": [i["n"] for i in items if not i["met"]]}


async def update_topic(topic_id: int, patch: dict) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        p = await K.row(db, "SELECT * FROM up_topic_progress WHERE topic_id=?", (topic_id,))
        if not p:
            raise Err("topic not found", 404)
        sets, args = [], []
        if "status" in patch:
            st = patch["status"]
            if st == "mastered":
                raise Err("Mastery can't be set by hand. It is awarded when all five criteria have evidence "
                          "(use 'Confirm mastery' once they are met).", 409)
            if st not in C.SETTABLE_STATUSES:
                raise Err(f"status must be one of {C.SETTABLE_STATUSES}")
            if p["status"] == "mastered" and st != "practicing":
                raise Err("A mastered topic can only move back to 'practicing'.", 409)
            sets.append("status=?"); args.append(st)
        for f in ("confidence", "difficulty"):
            if f in patch and patch[f] is not None:
                v = patch[f]
                if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 5:
                    raise Err(f"{f} must be an integer 1–5")
                sets.append(f"{f}=?"); args.append(v)
        for f in ("notes", "reflection"):
            if f in patch:
                sets.append(f"{f}=?"); args.append(str(patch[f] or "")[:8000])
        if sets:
            sets.append("updated_at=?"); args.append(time.time())
            await db.execute(f"UPDATE up_topic_progress SET {', '.join(sets)} WHERE topic_id=?", (*args, topic_id))
        if patch.get("status") == "practicing":
            await touch_topic(db, topic_id, K.today_s())
    return await get_topic(topic_id)


async def touch_topic(db, topic_id: int, on_date: str) -> None:
    """Record that real learning/practice happened: bump last-practiced, start the
    topic if needed, and schedule its first spaced review (1 day out)."""
    p = await K.row(db, "SELECT * FROM up_topic_progress WHERE topic_id=?", (topic_id,))
    if not p:
        return
    status = "in_progress" if p["status"] == "not_started" else p["status"]
    if not p["first_learned_at"]:
        await db.execute("UPDATE up_topic_progress SET status=?, last_practiced_at=?, first_learned_at=?, "
                         "review_stage=0, next_review_date=?, updated_at=? WHERE topic_id=?",
                         (status, on_date, on_date, K.add_days(on_date, C.REVIEW_INTERVALS_DAYS[0]),
                          time.time(), topic_id))
    else:
        await db.execute("UPDATE up_topic_progress SET status=?, last_practiced_at=?, updated_at=? WHERE topic_id=?",
                         (status, on_date, time.time(), topic_id))


async def add_evidence(topic_id: int, data: dict) -> dict:
    await ensure_seed()
    etype = data.get("type") or "note"
    if etype not in C.EVIDENCE_TYPES:
        raise Err(f"type must be one of {list(C.EVIDENCE_TYPES)}")
    title, url, notes = (data.get("title") or "").strip(), (data.get("url") or "").strip(), (data.get("notes") or "").strip()
    if not (title or url or notes):
        raise Err("Evidence needs a title, a link or notes.")
    criteria = data.get("criteria")
    if criteria is None:
        criteria = C.EVIDENCE_TYPES[etype]
    if not isinstance(criteria, list) or any(c not in (1, 2, 3, 4) for c in criteria):
        raise Err("criteria must be a list drawn from 1–4 (criterion 5 is earned through spaced reviews)")
    if criteria and len(title + url + notes) < 15:
        raise Err("Evidence that supports a mastery criterion needs a bit more substance "
                  "(a link, or a sentence of notes).")
    async with K.conn() as db:
        if not await K.val(db, "SELECT 1 FROM up_topics WHERE id=?", (topic_id,)):
            raise Err("topic not found", 404)
        ts = K.today_s()
        cur = await db.execute(
            "INSERT INTO up_evidence(topic_id,day_no,type,criteria,title,url,notes,date,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (topic_id, data.get("day_no"), etype, ",".join(str(c) for c in sorted(set(criteria))),
             title, url, notes, ts, time.time()))
        await touch_topic(db, topic_id, ts)
        from services import upskill_gamify as G
        await G.refresh(db)
        return {"id": cur.lastrowid}


async def explain_back(topic_id: int, data: dict) -> dict:
    """'Concept explained without notes' — +10 XP, once per topic."""
    await ensure_seed()
    text = K.need_text(data.get("text"), "explanation", 40)
    if not data.get("without_notes"):
        raise Err("Confirm that you explained it without looking at notes — that's what this XP rewards.")
    async with K.conn() as db:
        t = await K.row(db, "SELECT t.title, t.track_id FROM up_topics t WHERE t.id=?", (topic_id,))
        if not t:
            raise Err("topic not found", 404)
        ts = K.today_s()
        await db.execute(
            "INSERT INTO up_evidence(topic_id,day_no,type,criteria,title,url,notes,date,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (topic_id, data.get("day_no"), "oral_explanation", "1", "Explained without notes", "", text, ts, time.time()))
        await touch_topic(db, topic_id, ts)
        xp = await K.award(db, "explain_back", f"explain:{topic_id}", track=C.STUDY_TRACK_LABEL[t["track_id"]],
                           evidence=text[:300], notes=t["title"], ref_type="topic", ref_id=topic_id,
                           day_no=data.get("day_no"))
        from services import upskill_gamify as G
        await G.refresh(db)
        return {"xp": xp}


async def confirm_mastery(topic_id: int) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        if not await K.val(db, "SELECT 1 FROM up_topics WHERE id=?", (topic_id,)):
            raise Err("topic not found", 404)
        chk = await mastery_check(db, topic_id)
        if not chk["can_master"]:
            names = "; ".join(f"#{n} {C.MASTERY_CRITERIA[n]}" for n in chk["missing"])
            raise Err(f"Not yet — missing evidence for: {names}", 409)
        await _set_mastered(db, topic_id)
        from services import upskill_gamify as G
        await G.refresh(db)
    return await get_topic(topic_id)


async def _set_mastered(db, topic_id: int) -> None:
    await db.execute("UPDATE up_topic_progress SET status='mastered', mastered_at=COALESCE(mastered_at,?), updated_at=? "
                     "WHERE topic_id=?", (K.today_s(), time.time(), topic_id))


# ═════════════════════════════ Spaced repetition ═════════════════════════════

async def due_reviews(db, limit: int = 50) -> list[dict]:
    ts = K.today_s()
    rs = await K.rows(db, _TOPIC_SELECT + " WHERE t.ord>=0 AND p.next_review_date IS NOT NULL AND p.next_review_date <= ? "
                          "ORDER BY p.next_review_date ASC, t.id LIMIT ?", (ts, limit))
    for r in rs:
        r["subtopics"] = K.jloads(r["subtopics"], [])
        r["overdue_days"] = (K.today() - K.parse_date(r["next_review_date"])).days
        r["interval_days"] = C.REVIEW_INTERVALS_DAYS[min(r["review_stage"], 4)]
    return rs


async def upcoming_reviews(db, days: int = 14, limit: int = 30) -> list[dict]:
    ts = K.today_s()
    return await K.rows(db, "SELECT t.id, t.title, t.track_id, p.next_review_date, p.review_stage FROM up_topics t "
                            "JOIN up_topic_progress p ON p.topic_id=t.id WHERE t.ord>=0 AND p.next_review_date > ? "
                            "AND p.next_review_date <= ? ORDER BY p.next_review_date, t.id LIMIT ?",
                        (ts, K.add_days(ts, days), limit))


async def review_queue() -> dict:
    await ensure_seed()
    async with K.conn() as db:
        return {"due": await due_reviews(db, 200), "upcoming": await upcoming_reviews(db, 30, 100),
                "intervals": C.REVIEW_INTERVALS_DAYS, "methods": C.REVIEW_METHODS}


async def complete_review(topic_id: int, data: dict) -> dict:
    await ensure_seed()
    outcome = data.get("outcome")
    if outcome not in ("success", "fail"):
        raise Err("outcome must be 'success' or 'fail'")
    method = data.get("method")
    if method not in C.REVIEW_METHODS:
        raise Err(f"method must be one of {C.REVIEW_METHODS} — reviews are active recall, not rereading")
    notes = K.need_text(data.get("notes"), "what you recalled / re-solved / explained", 10)
    async with K.conn() as db:
        p = await K.row(db, "SELECT * FROM up_topic_progress WHERE topic_id=?", (topic_id,))
        if not p:
            raise Err("topic not found", 404)
        ts = K.today_s()
        if not p["next_review_date"]:
            raise Err("No review is scheduled yet — log practice or evidence for this topic first.", 409)
        if p["next_review_date"] > ts:
            raise Err(f"This review isn't due until {p['next_review_date']}. Snooze/reschedule is only for due items.", 409)
        stage = p["review_stage"]
        due_before = p["next_review_date"]
        if outcome == "success":
            new_stage = min(stage + 1, len(C.REVIEW_INTERVALS_DAYS) - 1)
            due_after = K.add_days(ts, C.REVIEW_INTERVALS_DAYS[new_stage])
            cycles = p["review_cycles"] + (1 if stage == len(C.REVIEW_INTERVALS_DAYS) - 1 else 0)
            status = "practicing" if p["status"] in ("not_started", "in_progress") else p["status"]
        else:
            new_stage = max(0, stage - 1)                       # shorter interval…
            due_after = K.add_days(ts, 1)                       # …and an earlier review
            cycles = p["review_cycles"]
            status = "practicing" if p["status"] == "mastered" else p["status"]
        await db.execute(
            "UPDATE up_topic_progress SET review_stage=?, next_review_date=?, review_cycles=?, status=?, "
            "last_practiced_at=?, mastered_at=CASE WHEN ?='success' THEN mastered_at ELSE NULL END, updated_at=? "
            "WHERE topic_id=?", (new_stage, due_after, cycles, status, ts, outcome, time.time(), topic_id))
        await db.execute(
            "INSERT INTO up_review_log(topic_id,date,outcome,method,stage_before,stage_after,due_before,due_after,notes,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (topic_id, ts, outcome, method, stage, new_stage, due_before, due_after, notes, time.time()))
        remediation_id = None
        if outcome == "fail":
            title = await K.val(db, "SELECT title FROM up_topics WHERE id=?", (topic_id,))
            cur = await db.execute(
                "INSERT INTO up_remediation(source,source_id,topic_id,title,detail,due_date,created_at) VALUES(?,?,?,?,?,?,?)",
                ("review", topic_id, topic_id, f"Re-study: {title}",
                 f"Failed {method} review on {ts}. Re-learn the gap, then pass the review due {due_after}. "
                 f"What went wrong: {notes}", due_after, time.time()))
            remediation_id = cur.lastrowid
        became_mastered = False
        if outcome == "success":
            chk = await mastery_check(db, topic_id)
            if chk["can_master"] and p["status"] != "mastered":
                await _set_mastered(db, topic_id)
                became_mastered = True
        from services import upskill_gamify as G
        await G.refresh(db)
    return {"outcome": outcome, "stage_before": stage, "stage_after": new_stage, "next_review_date": due_after,
            "remediation_id": remediation_id, "became_mastered": became_mastered}


async def snooze_review(topic_id: int, data: dict) -> dict:
    await ensure_seed()
    reason = K.need_text(data.get("reason"), "reason", 3)
    days = data.get("days", 1)
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 7:
        raise Err("days must be an integer 1–7")
    async with K.conn() as db:
        p = await K.row(db, "SELECT * FROM up_topic_progress WHERE topic_id=?", (topic_id,))
        if not p or not p["next_review_date"]:
            raise Err("no review scheduled for this topic", 404)
        ts = K.today_s()
        due_after = K.add_days(max(ts, p["next_review_date"]), days)
        await db.execute("UPDATE up_topic_progress SET next_review_date=?, updated_at=? WHERE topic_id=?",
                         (due_after, time.time(), topic_id))
        await db.execute("INSERT INTO up_review_log(topic_id,date,outcome,stage_before,stage_after,due_before,due_after,reason,created_at) "
                         "VALUES(?,?,?,?,?,?,?,?,?)",
                         (topic_id, ts, "snoozed", p["review_stage"], p["review_stage"], p["next_review_date"],
                          due_after, reason, time.time()))
    return {"next_review_date": due_after}


# ═════════════════════════════ Daily plan ════════════════════════════════════

_STOP = set("with and the for from into that this your have will using use make build basic intro overview "
            "practice review concepts concept problems problem patterns pattern work small short simple "
            "design implement explain".split())


def _tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9\+\#]+", s.lower()) if len(w) > 3 and w not in _STOP}


async def suggest_topics(db, plan_text: str, exclude: set[int], limit: int = 8) -> list[dict]:
    """Keyword-overlap *suggestions* only. The curriculum doc doesn't map days→topics,
    so nothing is linked until the user accepts a suggestion."""
    pt = _tokens(plan_text)
    scored = []
    for t in await K.rows(db, "SELECT t.id, t.title, t.track_id FROM up_topics t WHERE t.ord>=0"):
        if t["id"] in exclude:
            continue
        tt = _tokens(t["title"])
        hit = pt & tt
        if hit and len(tt):
            scored.append((len(hit) / math.sqrt(len(tt)), len(hit), t))
    scored.sort(key=lambda x: (-x[0], x[2]["id"]))
    return [{**t, "matched": sorted(pt & _tokens(t["title"]))} for s, n, t in scored[:limit] if n >= 1 and s >= 0.5]


async def _day_row(db, day_no: int) -> dict:
    if not 1 <= day_no <= _TOTAL_DAYS:
        raise Err("day must be 1–210", 404)
    r = await K.row(db, "SELECT d.*, s.scheduled_date, s.original_date, s.status, s.reflection, s.notes, "
                        "s.completed_at, s.move_count FROM up_plan_days d JOIN up_day_state s ON s.day_no=d.day_no "
                        "WHERE d.day_no=?", (day_no,))
    if not r:
        raise Err("plan not seeded", 500)
    return r


def _summary_status(r: dict) -> str:
    return r["status"]


async def day_view(day_no: int, with_reviews: bool = True) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        return await _day_view(db, day_no, with_reviews)


async def _day_view(db, day_no: int, with_reviews: bool = True) -> dict:
    cfg = await K.get_config(db)
    r = await _day_row(db, day_no)
    week = await K.row(db, "SELECT * FROM up_plan_weeks WHERE week=?", (r["week"],))
    task_texts = K.jloads(r["tasks"], [])
    states = {t["idx"]: t for t in await K.rows(db, "SELECT idx, done, done_at FROM up_day_tasks WHERE day_no=?", (day_no,))}
    tasks = [{"idx": i, "text": txt, "done": bool(states.get(i, {}).get("done"))} for i, txt in enumerate(task_texts)]
    blocks = await K.rows(db, "SELECT * FROM up_blocks WHERE day_no=? ORDER BY created_at", (day_no,))
    planned = K.planned_minutes(cfg, bool(r["is_review"]))
    actual: dict[str, int] = {}
    for b in blocks:
        actual[b["category"]] = actual.get(b["category"], 0) + b["minutes"]
    linked = await K.rows(db, "SELECT t.id, t.title, t.track_id, p.status FROM up_day_topics l JOIN up_topics t ON t.id=l.topic_id "
                              "JOIN up_topic_progress p ON p.topic_id=t.id WHERE l.day_no=? ORDER BY t.id", (day_no,))
    for l in linked:
        l["status"] = l["status"]
    suggestions = await suggest_topics(db, r["plan_text"], {l["id"] for l in linked})
    xp_events = await K.rows(db, "SELECT id, activity, xp, evidence, notes, date, track, minutes FROM up_xp_events "
                                 "WHERE day_no=? ORDER BY id", (day_no,))
    reschedules = await K.rows(db, "SELECT * FROM up_reschedules WHERE day_no=? ORDER BY id", (day_no,))
    evidence = await K.rows(db, "SELECT e.*, t.title AS topic_title FROM up_evidence e LEFT JOIN up_topics t ON t.id=e.topic_id "
                                "WHERE e.day_no=? ORDER BY e.created_at DESC", (day_no,))
    artifacts = await K.rows(db, "SELECT * FROM up_artifacts WHERE day_no=? ORDER BY created_at DESC", (day_no,))
    solves = await K.rows(db, "SELECT id,title,url,difficulty,independent,date FROM up_dsa_solves WHERE day_no=?", (day_no,))
    planned_total, actual_total = sum(planned.values()), sum(actual.values())
    from services import upskill_library as LB
    out = {
        "lessons": await LB.for_day(db, day_no),
        **{k: r[k] for k in ("day_no", "week", "day_in_week", "label", "plan_text", "is_review", "scheduled_date",
                              "original_date", "status", "reflection", "notes", "move_count", "completed_at")},
        "is_review": bool(r["is_review"]),
        "week_title": week["title"], "week_focus": week["focus"], "target_rank": week["target_rank"],
        "deliverable": week["deliverable"],
        "tasks": tasks, "blocks": blocks, "planned_minutes": planned, "actual_minutes": actual,
        "planned_total": planned_total, "actual_total": actual_total,
        "category_labels": C.CATEGORY_LABELS,
        "linked_topics": linked, "suggested_topics": suggestions,
        "xp_events": xp_events, "xp_total": sum(e["xp"] for e in xp_events),
        "reschedules": reschedules, "evidence": evidence, "artifacts": artifacts, "dsa_solves": solves,
        "complete_min_pct": cfg["complete_min_pct"],
        "moved": bool(r["scheduled_date"] and r["original_date"] and r["scheduled_date"] != r["original_date"]),
    }
    if with_reviews and r["scheduled_date"] and r["scheduled_date"] <= K.today_s() and r["status"] in ("planned", "in_progress"):
        due = await due_reviews(db, 40)
        out["reviews_due"] = due[:6]
        out["reviews_due_total"] = len(due)
    else:
        out["reviews_due"], out["reviews_due_total"] = [], 0
    if r["is_review"]:
        from services import upskill_gamify as G
        out["weekly_assessment"] = await G.week_assessment_summary(db, r["week"])
    return out


async def toggle_task(day_no: int, idx: int, done: bool) -> dict:
    """Task ticks track your own progress. They never award XP (no checkbox XP)."""
    await ensure_seed()
    async with K.conn() as db:
        n = len(K.jloads(await K.val(db, "SELECT tasks FROM up_plan_days WHERE day_no=?", (day_no,)), []))
        if not 0 <= idx < n:
            raise Err("task not found", 404)
        await db.execute("UPDATE up_day_tasks SET done=?, done_at=? WHERE day_no=? AND idx=?",
                         (int(bool(done)), time.time() if done else None, day_no, idx))
        await _mark_in_progress(db, day_no)
    return {"idx": idx, "done": bool(done)}


async def _mark_in_progress(db, day_no: int) -> None:
    await db.execute("UPDATE up_day_state SET status='in_progress' WHERE day_no=? AND status='planned'", (day_no,))


async def update_day(day_no: int, patch: dict) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        await _day_row(db, day_no)
        for f in ("reflection", "notes"):
            if f in patch:
                await db.execute(f"UPDATE up_day_state SET {f}=? WHERE day_no=?", (str(patch[f] or "")[:8000], day_no))
        if patch.get("reflection") or patch.get("notes"):
            await _mark_in_progress(db, day_no)
    return await day_view(day_no, with_reviews=False)


async def link_topic(day_no: int, topic_id: int, linked: bool = True) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        await _day_row(db, day_no)
        if not await K.val(db, "SELECT 1 FROM up_topics WHERE id=?", (topic_id,)):
            raise Err("topic not found", 404)
        if linked:
            await db.execute("INSERT OR IGNORE INTO up_day_topics(day_no,topic_id) VALUES(?,?)", (day_no, topic_id))
        else:
            await db.execute("DELETE FROM up_day_topics WHERE day_no=? AND topic_id=?", (day_no, topic_id))
    return {"day_no": day_no, "topic_id": topic_id, "linked": linked}


# ── Reschedule / defer / recover (original plan is never rewritten) ───────────

async def reschedule_day(day_no: int, to_date: str, reason: str, kind: str = "reschedule") -> dict:
    await ensure_seed()
    reason = K.need_text(reason, "reason", 3)
    to = K.parse_date(to_date)
    if not to:
        raise Err("to_date is required")
    if kind not in ("reschedule", "defer"):
        raise Err("kind must be 'reschedule' or 'defer'")
    async with K.conn() as db:
        cfg = await K.get_config(db)
        if not cfg["started_at"]:
            raise Err("Start the challenge first.", 409)
        r = await _day_row(db, day_no)
        if r["status"] in ("completed", "partial"):
            raise Err("This day is already closed. Reopen it first if you want to move it.", 409)
        if kind == "defer" and to <= K.today():
            raise Err("A deferral must move the day to a future date.")
        if to.isoformat() == r["scheduled_date"]:
            raise Err("The day is already scheduled for that date.")
        await db.execute("UPDATE up_day_state SET scheduled_date=?, move_count=move_count+1 WHERE day_no=?",
                         (to.isoformat(), day_no))
        await db.execute("INSERT INTO up_reschedules(day_no,from_date,to_date,kind,reason,created_at) VALUES(?,?,?,?,?,?)",
                         (day_no, r["scheduled_date"], to.isoformat(), kind, reason, time.time()))
    return {"day_no": day_no, "scheduled_date": to.isoformat()}


async def backlog(db) -> list[dict]:
    ts = K.today_s()
    return await K.rows(db, "SELECT d.day_no, d.week, d.label, d.plan_text, s.scheduled_date, s.original_date, s.status "
                            "FROM up_day_state s JOIN up_plan_days d ON d.day_no=s.day_no "
                            "WHERE s.scheduled_date IS NOT NULL AND s.scheduled_date < ? AND s.status IN ('planned','in_progress') "
                            "ORDER BY d.day_no", (ts,))


async def recovery_plan() -> dict:
    """Preview of the 'shift forward' recovery: one day per calendar day, original
    order, starting today — never a pile-up of several days on one date."""
    await ensure_seed()
    async with K.conn() as db:
        missed = await backlog(db)
        if not missed:
            return {"missed": 0, "moves": []}
        first = missed[0]["day_no"]
        pending = await K.rows(db, "SELECT day_no, scheduled_date FROM up_day_state WHERE day_no>=? AND status IN ('planned','in_progress') "
                                   "ORDER BY day_no", (first,))
        moves = [{"day_no": p["day_no"], "from": p["scheduled_date"], "to": K.add_days(K.today(), i)}
                 for i, p in enumerate(pending)]
        return {"missed": len(missed), "moves": moves, "first_day": first, "new_end": moves[-1]["to"]}


async def recover(reason: str) -> dict:
    await ensure_seed()
    reason = K.need_text(reason, "reason", 3)
    async with K.conn() as db:
        missed = await backlog(db)
        if not missed:
            raise Err("Nothing to recover — you're caught up.", 409)
        first = missed[0]["day_no"]
        pending = await K.rows(db, "SELECT day_no, scheduled_date FROM up_day_state WHERE day_no>=? AND status IN ('planned','in_progress') "
                                   "ORDER BY day_no", (first,))
        for i, p in enumerate(pending):
            to = K.add_days(K.today(), i)
            if to != p["scheduled_date"]:
                await db.execute("UPDATE up_day_state SET scheduled_date=?, move_count=move_count+1 WHERE day_no=?", (to, p["day_no"]))
                await db.execute("INSERT INTO up_reschedules(day_no,from_date,to_date,kind,reason,created_at) VALUES(?,?,?,?,?,?)",
                                 (p["day_no"], p["scheduled_date"], to, "recover", reason, time.time()))
        return {"moved": len(pending), "new_end": K.add_days(K.today(), len(pending) - 1)}


async def complete_day(day_no: int, partial: bool = False) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        cfg = await K.get_config(db)
        r = await _day_row(db, day_no)
        planned_total = sum(K.planned_minutes(cfg, bool(r["is_review"])).values())
        actual = await K.val(db, "SELECT COALESCE(SUM(minutes),0) FROM up_blocks WHERE day_no=?", (day_no,), 0)
        learned = await K.val(db, "SELECT COUNT(*) FROM up_blocks WHERE day_no=? AND LENGTH(TRIM(learned))>=10", (day_no,), 0)
        need = math.ceil(planned_total * cfg["complete_min_pct"] / 100)
        if partial:
            if actual <= 0:
                raise Err("Nothing logged for this day. Log a study block first — or reschedule the day instead.", 409)
            status = "partial"
        else:
            if actual < need:
                raise Err(f"Completing a day needs real focused time: {actual}/{need} min logged "
                          f"({cfg['complete_min_pct']}% of {planned_total}). Log blocks, or close it as partial.", 409)
            if learned < 1:
                raise Err("Log at least one block with a note on what you learned.", 409)
            if r["is_review"]:
                from services import upskill_gamify as G
                s = await G.week_assessment_summary(db, r["week"])
                if s["attempts"] < 1:
                    raise Err("Day 7 needs the weekly assessment attempted and scored before it can be completed.", 409)
            status = "completed"
        await db.execute("UPDATE up_day_state SET status=?, completed_at=? WHERE day_no=?", (status, time.time(), day_no))
        from services import upskill_gamify as G
        await G.refresh(db)
    return {"day_no": day_no, "status": status}


async def reopen_day(day_no: int) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        await _day_row(db, day_no)
        await db.execute("UPDATE up_day_state SET status='in_progress', completed_at=NULL WHERE day_no=? "
                         "AND status IN ('completed','partial')", (day_no,))
    return {"day_no": day_no, "status": "in_progress"}


# ═════════════════════════════ Study blocks & XP actions ═════════════════════

async def log_block(data: dict) -> dict:
    await ensure_seed()
    cat = data.get("category")
    if cat not in C.CATEGORY_LABELS:
        raise Err(f"category must be one of {list(C.CATEGORY_LABELS)}")
    minutes = data.get("minutes")
    if not isinstance(minutes, int) or isinstance(minutes, bool) or not 1 <= minutes <= 480:
        raise Err("minutes must be an integer 1–480")
    learned = (data.get("learned") or "").strip()
    topic_id, day_no = data.get("topic_id"), data.get("day_no")
    async with K.conn() as db:
        cfg = await K.get_config(db)
        if day_no is not None:
            await _day_row(db, day_no)
        elif cfg["started_at"]:
            day_no = await K.val(db, "SELECT day_no FROM up_day_state WHERE scheduled_date=? AND status IN ('planned','in_progress') "
                                     "ORDER BY day_no LIMIT 1", (K.today_s(),))
        if topic_id is not None and not await K.val(db, "SELECT 1 FROM up_topics WHERE id=?", (topic_id,)):
            raise Err("topic not found", 404)
        ts = K.today_s()
        cur = await db.execute("INSERT INTO up_blocks(day_no,date,category,minutes,topic_id,learned,notes,created_at) VALUES(?,?,?,?,?,?,?,?)",
                               (day_no, ts, cat, minutes, topic_id, learned[:4000], (data.get("notes") or "")[:4000], time.time()))
        bid = cur.lastrowid
        if day_no:
            await _mark_in_progress(db, day_no)
        if topic_id and len(learned) >= 10:
            await touch_topic(db, topic_id, ts)
        xp = {"awarded": False, "xp": 0,
              "reason": f"needs ≥ {cfg['min_focus_minutes']} min and a note on what you learned (≥ 10 chars)"}
        if minutes >= cfg["min_focus_minutes"] and len(learned) >= 10:
            xp = await K.award(db, "focused_session", f"focus:{ts}:{cat}", track=C.CATEGORY_LABELS[cat], minutes=minutes,
                               evidence=learned[:300], ref_type="block", ref_id=bid, day_no=day_no, on_date=ts, cfg=cfg)
            if not xp["awarded"] and "already" in xp["reason"]:
                xp["reason"] = f"focused-session XP for {C.CATEGORY_LABELS[cat]} was already earned today (minutes still count)"
        from services import upskill_gamify as G
        await G.refresh(db)
        return {"id": bid, "day_no": day_no, "xp": xp}


async def list_blocks(limit: int = 100, offset: int = 0) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        items = await K.rows(db, "SELECT b.*, t.title AS topic_title FROM up_blocks b LEFT JOIN up_topics t ON t.id=b.topic_id "
                                 "ORDER BY b.created_at DESC LIMIT ? OFFSET ?", (limit, offset))
        total = await K.val(db, "SELECT COUNT(*) FROM up_blocks", (), 0)
        minutes = await K.val(db, "SELECT COALESCE(SUM(minutes),0) FROM up_blocks", (), 0)
    return {"items": items, "total": total, "total_minutes": minutes}


async def xp_ledger(limit: int = 100, offset: int = 0) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        items = await K.rows(db, "SELECT * FROM up_xp_events ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset))
        total = await K.xp_total(db)
        by_activity = await K.rows(db, "SELECT activity, COUNT(*) AS n, SUM(xp) AS xp FROM up_xp_events GROUP BY activity ORDER BY xp DESC")
        by_day = await K.rows(db, "SELECT date, SUM(xp) AS xp FROM up_xp_events GROUP BY date ORDER BY date DESC LIMIT 60")
        count = await K.val(db, "SELECT COUNT(*) FROM up_xp_events", (), 0)
    return {"items": items, "total_xp": total, "count": count, "by_activity": by_activity, "by_day": by_day,
            "values": {k: v["xp"] for k, v in C.load_content()["xp"].items()}}


async def log_dsa_solve(data: dict) -> dict:
    await ensure_seed()
    title = (data.get("title") or "").strip()
    url = (data.get("url") or "").strip()
    if not (title or url):
        raise Err("Give the problem a title or link.")
    approach = K.need_text(data.get("approach"), "approach", 15)
    tc = K.need_text(data.get("time_complexity"), "time complexity", 2)
    sc = (data.get("space_complexity") or "").strip()
    diff = data.get("difficulty")
    if diff not in (None, "easy", "medium", "hard"):
        raise Err("difficulty must be easy, medium or hard")
    independent = bool(data.get("independent"))
    key = C.norm(url) or C.norm(title)
    topic_id, day_no, ts = data.get("topic_id"), data.get("day_no"), K.today_s()
    async with K.conn() as db:
        existing = await K.row(db, "SELECT * FROM up_dsa_solves WHERE problem_key=?", (key,))
        if existing and existing["independent"]:
            raise Err("You've already logged an independent solve of this problem — no repeat XP. "
                      "Re-solving it belongs in a spaced review.", 409)
        if topic_id is not None and not await K.val(db, "SELECT 1 FROM up_topics WHERE id=?", (topic_id,)):
            raise Err("topic not found", 404)
        fields = (title or url, url, diff, (data.get("pattern") or "").strip(), approach, tc, sc, int(independent),
                  int(data.get("hints_used") or 0), data.get("minutes"), topic_id, day_no, ts)
        if existing:      # earlier assisted attempt → upgrade to an independent solve
            await db.execute("UPDATE up_dsa_solves SET title=?,url=?,difficulty=?,pattern=?,approach=?,time_complexity=?,"
                             "space_complexity=?,independent=?,hints_used=?,minutes=?,topic_id=?,day_no=?,date=? WHERE id=?",
                             (*fields, existing["id"]))
            sid = existing["id"]
        else:
            cur = await db.execute("INSERT INTO up_dsa_solves(problem_key,title,url,difficulty,pattern,approach,time_complexity,"
                                   "space_complexity,independent,hints_used,minutes,topic_id,day_no,date,created_at) "
                                   "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (key, *fields, time.time()))
            sid = cur.lastrowid
        xp = {"awarded": False, "xp": 0, "reason": "Logged as assisted — XP is only for independent solves."}
        if independent:
            xp = await K.award(db, "dsa_solve", f"dsa:{key}", track="DSA", minutes=data.get("minutes"),
                               evidence=f"{title or url} — {approach[:200]} [{tc}]", ref_type="dsa", ref_id=sid, day_no=day_no)
        if topic_id:
            await db.execute("INSERT INTO up_evidence(topic_id,day_no,type,criteria,title,url,notes,date,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                             (topic_id, day_no, "solved_problem", "2" if independent else "", title or url, url,
                              f"{approach} | time {tc} | space {sc}", ts, time.time()))
            await touch_topic(db, topic_id, ts)
        from services import upskill_gamify as G
        await G.refresh(db)
        return {"id": sid, "xp": xp}


async def list_dsa_solves(limit: int = 200) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        items = await K.rows(db, "SELECT * FROM up_dsa_solves ORDER BY created_at DESC LIMIT ?", (limit,))
        n = await K.val(db, "SELECT COUNT(*) FROM up_dsa_solves WHERE independent=1", (), 0)
    return {"items": items, "independent_count": n}


async def log_artifact(data: dict) -> dict:
    """Practical implementation (+15 XP): needs a working link and/or concrete notes."""
    await ensure_seed()
    title = K.need_text(data.get("title"), "title", 3)
    url, notes = (data.get("url") or "").strip(), (data.get("notes") or "").strip()
    if not url and len(notes) < 20:
        raise Err("Practical XP needs evidence: a link (commit/repo/PR/demo) or ≥ 20 characters of notes on what works.")
    tag = data.get("tag") or None
    if tag is not None and tag not in C.ARTIFACT_TAGS:
        raise Err(f"tag must be one of {list(C.ARTIFACT_TAGS)}")
    key = "practical:" + (C.norm(url) or hashlib.sha1(C.norm(title + notes).encode()).hexdigest())
    topic_id, day_no, ts = data.get("topic_id"), data.get("day_no"), K.today_s()
    async with K.conn() as db:
        if topic_id is not None and not await K.val(db, "SELECT 1 FROM up_topics WHERE id=?", (topic_id,)):
            raise Err("topic not found", 404)
        cur = await db.execute("INSERT INTO up_artifacts(tag,title,url,notes,topic_id,day_no,date,created_at) VALUES(?,?,?,?,?,?,?,?)",
                               (tag, title, url, notes, topic_id, day_no, ts, time.time()))
        aid = cur.lastrowid
        xp = await K.award(db, "practical", key, track="Practical", evidence=(url or notes)[:300], notes=title,
                           ref_type="artifact", ref_id=aid, day_no=day_no)
        if topic_id:
            await db.execute("INSERT INTO up_evidence(topic_id,day_no,type,criteria,title,url,notes,date,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                             (topic_id, day_no, "implementation", "2", title, url, notes, ts, time.time()))
            await touch_topic(db, topic_id, ts)
        from services import upskill_gamify as G
        await G.refresh(db)
        return {"id": aid, "xp": xp}


async def list_artifacts() -> list[dict]:
    await ensure_seed()
    async with K.conn() as db:
        return await K.rows(db, "SELECT * FROM up_artifacts ORDER BY created_at DESC LIMIT 200")


async def add_rest_day(on_date: Optional[str], reason: str) -> dict:
    await ensure_seed()
    d = K.parse_date(on_date) or K.today()
    async with K.conn() as db:
        cfg = await K.get_config(db)
        lo, hi = K.add_days(d, -6), K.add_days(d, 6)
        n = await K.val(db, "SELECT COUNT(*) FROM up_rest_days WHERE date BETWEEN ? AND ? AND date != ?", (lo, hi, d.isoformat()), 0)
        if n >= cfg["max_rest_days_per_week"]:
            raise Err(f"Rest days are limited to {cfg['max_rest_days_per_week']} per week so the streak stays meaningful.", 409)
        await db.execute("INSERT OR REPLACE INTO up_rest_days(date,reason) VALUES(?,?)", (d.isoformat(), (reason or "").strip()[:200]))
    return {"date": d.isoformat()}


async def remove_rest_day(on_date: str) -> dict:
    await ensure_seed()
    async with K.conn() as db:
        await db.execute("DELETE FROM up_rest_days WHERE date=?", (on_date,))
    return {"ok": True}
