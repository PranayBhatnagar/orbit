"""
Upskill — progression engine: 20 ranks (XP threshold AND competency gate),
gate evaluation, weekly/gate assessments (100-pt rubric), remediation,
achievements, the 30-week roadmap view, reflections and the dashboard.

Hard rules (protocol §4/§5/§13), enforced in code and covered by tests:
  • A level activates only when XP ≥ threshold AND its gate is passed — never from the calendar.
  • A passed gate is permanent (kept if XP is short); XP is never deducted; rank never drops.
  • A failed assessment creates remediation + a retake date. Nothing is taken away.
"""
from __future__ import annotations

import json
import time
from typing import Optional

from services import upskill_content as C
from services import upskill_core as K
from services import upskill_learning as L
from services.upskill_core import Err

SECTION_LABEL = {"dsa": "DSA / problem solving", "recall": "Concept recall / explanation",
                 "practical": "Practical implementation", "design": "System design / architecture",
                 "reflection": "Reflection / revision discipline"}
# Early weeks are lighter (§5): system design only applies from Week 4 (first design topic: notification API).
DESIGN_APPLICABLE_FROM_WEEK = 4
WEAK_SECTION_PCT = 70           # a section below this gets a remediation item after a failed attempt


# ═════════════════════════════ Context for gate/achievement checks ════════════

def _match_topics(topics: list[dict], prefix: str) -> list[dict]:
    exact = [t for t in topics if t["title"] == prefix]
    return exact or [t for t in topics if t["title"].startswith(prefix)]


async def _ctx(db) -> dict:
    cfg = await K.get_config(db)
    topics = await K.rows(db, "SELECT t.id, t.title, t.track_id, p.status, "
                              "(SELECT COUNT(*) FROM up_evidence e WHERE e.topic_id=t.id) AS ev "
                              "FROM up_topics t JOIN up_topic_progress p ON p.topic_id=t.id WHERE t.ord>=0")
    stories = await K.rows(db, "SELECT * FROM up_star_stories")
    projects = await K.rows(db, "SELECT * FROM up_projects")
    from services import upskill_career as CA
    polished = sum(1 for p in (CA._project_view(dict(p)) for p in projects) if p["polished"] and p["kind"] == "primary")
    cases = {r["slug"]: r["status"] for r in await K.rows(db, "SELECT slug, status FROM up_design_cases")}
    mocks = await K.rows(db, "SELECT kind, score FROM up_mocks")
    cap = await CA.capstone_state(db)
    weekly_passed = {r["week"] for r in await K.rows(db, "SELECT DISTINCT week FROM up_assessments WHERE kind='weekly' AND status='passed'")}
    gate_assess = {r["level"] for r in await K.rows(db, "SELECT DISTINCT level FROM up_assessments WHERE kind='gate' AND status='passed'")}
    gate_ev = {(r["level"], r["req_key"]): r for r in await K.rows(db, "SELECT * FROM up_gate_evidence")}
    return {
        "cfg": cfg, "topics": topics,
        "started": bool(cfg["started_at"]), "goal": bool((cfg["goal"] or "").strip()),
        "diagnostic": bool(await K.val(db, "SELECT 1 FROM up_assessments WHERE kind='diagnostic' AND status='recorded'")),
        "milestones": {r["week"] for r in await K.rows(db, "SELECT week FROM up_milestones WHERE status='accepted'")},
        "weekly_passed": weekly_passed, "gate_assess": gate_assess, "gate_ev": gate_ev,
        "cases": cases,
        "star_ready": sum(1 for s in stories if K.star_ready(s)),
        "deep_dives": polished,
        "machine_coding": await K.val(db, "SELECT COUNT(*) FROM up_machine_coding WHERE status='completed' AND tests_passed=1", (), 0),
        "design_done": sum(1 for s in cases.values() if s in ("completed", "defended")),
        "mocks": len(mocks),
        "mock_loop_best": max((m["score"] for m in mocks if m["kind"] == "full_loop" and m["score"] is not None), default=None),
        "capstone_accepted": cap["accepted"],
        "dsa_solves": await K.val(db, "SELECT COUNT(*) FROM up_dsa_solves WHERE independent=1", (), 0),
        "tags": {r["tag"] for r in await K.rows(db, "SELECT DISTINCT tag FROM up_artifacts WHERE tag IS NOT NULL")},
    }


def _eval_req(level: int, r: dict, ctx: dict) -> dict:
    t = r["type"]
    out = {"type": t, "label": r["label"], "satisfied": False, "detail": ""}
    if t == "started":
        out["satisfied"] = ctx["started"]
    elif t == "goal":
        out["satisfied"] = ctx["goal"]
    elif t == "diagnostic":
        out["satisfied"] = ctx["diagnostic"]
    elif t == "evidence":
        out["key"] = r["key"]
        ev = ctx["gate_ev"].get((level, r["key"]))
        out["satisfied"] = bool(ev)
        if ev:
            out["detail"] = ev["url"] or ev["notes"][:120]
    elif t == "topics":
        need, have, missing = 0, 0, []
        for prefix in r["titles"]:
            matched = _match_topics(ctx["topics"], prefix)
            for tp in matched:
                need += 1
                if tp["status"] in ("practicing", "mastered") and tp["ev"] >= 1:
                    have += 1
                else:
                    missing.append(tp["title"])
        out["satisfied"] = need > 0 and have == need
        out["detail"] = f"{have}/{need} topics practised with evidence"
        out["missing"] = missing
    elif t == "milestone":
        out["satisfied"] = r["week"] in ctx["milestones"]
        out["week"] = r["week"]
    elif t == "weekly_pass":
        out["satisfied"] = r["week"] in ctx["weekly_passed"]
        out["week"] = r["week"]
    elif t == "case":
        order = {"not_started": 0, "in_progress": 0, "completed": 1, "defended": 2}
        out["satisfied"] = order.get(ctx["cases"].get(r["slug"], "not_started"), 0) >= order[r["min_status"]]
        out["detail"] = f"status: {ctx['cases'].get(r['slug'], 'not_started')}"
    elif t == "count":
        have = ctx[r["what"]]
        out["satisfied"] = have >= r["n"]
        out["detail"] = f"{have}/{r['n']}"
    elif t == "mock_loop":
        best = ctx["mock_loop_best"]
        out["satisfied"] = best is not None and best >= r["min"]
        out["detail"] = f"best full-loop score: {best if best is not None else '—'} (need ≥ {r['min']})"
    elif t == "capstone":
        out["satisfied"] = ctx["capstone_accepted"]
    return out


def eval_gate(level: int, ctx: dict) -> dict:
    spec = C.GATE_REQS[level]
    reqs = [_eval_req(level, r, ctx) for r in spec["reqs"]]
    met = all(r["satisfied"] for r in reqs)
    needs = spec["assessment"]
    assessed = (level in ctx["gate_assess"]) if needs else True
    return {"level": level, "requirements": reqs, "requirements_met": met,
            "assessment_needed": needs, "assessment_passed": assessed, "ready": met and assessed}


# ═════════════════════════════ Refresh (gates → levels → achievements) ════════

async def refresh(db) -> dict:
    ctx = await _ctx(db)
    ts = K.today_s()
    newly = []
    passed = {r["level"] for r in await K.rows(db, "SELECT level FROM up_gates WHERE status='passed'")}
    for lvl in range(1, 21):
        if lvl in passed:
            continue
        if eval_gate(lvl, ctx)["ready"]:
            await db.execute("UPDATE up_gates SET status='passed', passed_at=? WHERE level=?", (ts, lvl))
            passed.add(lvl)
            newly.append(lvl)
    xp = await K.xp_total(db)
    active = K.level_for(xp, ctx["cfg"]["rank_thresholds"], passed)
    for lvl in range(1, active + 1):
        await db.execute("INSERT OR IGNORE INTO up_level_history(level, activated_at, xp_at) VALUES(?,?,?)", (lvl, ts, xp))
    unlocked = await _eval_achievements(db, ctx, active)
    return {"gates_passed": newly, "active_level": active, "achievements": unlocked}


async def _eval_achievements(db, ctx: dict, active: int) -> list[str]:
    streak = await K.streak_info(db, ctx["cfg"])
    have = {r["key"] for r in await K.rows(db, "SELECT key FROM up_achievements")}
    ms, tags = ctx["milestones"], ctx["tags"]
    ok: dict[str, tuple[bool, str]] = {}
    for n in (10, 25, 50, 100, 150, 200):
        ok[f"dsa_{n}"] = (ctx["dsa_solves"] >= n, f"{ctx['dsa_solves']} independent solves")
    for n in (7, 30, 50, 100):
        ok[f"streak_{n}"] = (streak["best"] >= n, f"best streak {streak['best']}")
    ok["design_first"] = (ctx["design_done"] >= 1, "")
    ok["design_5"] = (ctx["design_done"] >= 5, f"{ctx['design_done']} designs")
    for key, (tag, week) in C.BADGE_SOURCES.items():
        ok[key] = (tag in tags or week in ms, f"artifact '{tag}' or Week {week} milestone")
    ok["build_machine_coding_set"] = (ctx["machine_coding"] >= C.MACHINE_CODING_SET_SIZE, f"{ctx['machine_coding']} completed")
    ok["career_first_mock"] = (ctx["mocks"] >= 1, "")
    ok["career_10_mocks"] = (ctx["mocks"] >= 10, f"{ctx['mocks']} mocks")
    ok["career_deep_dives"] = (ctx["deep_dives"] >= 2, f"{ctx['deep_dives']} polished")
    ok["career_10_star"] = (ctx["star_ready"] >= 10, f"{ctx['star_ready']} ready")
    for n in (10, 15, 20):
        ok[f"rank_{n}"] = (active >= n, f"level {active}")
    new = []
    for key, (cond, detail) in ok.items():
        if cond and key not in have:
            await db.execute("INSERT INTO up_achievements(key,unlocked_at,date,detail) VALUES(?,?,?,?)",
                             (key, time.time(), K.today_s(), detail))
            new.append(key)
    return new


async def achievements() -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        ctx = await _ctx(db)
        streak = await K.streak_info(db, ctx["cfg"])
        unlocked = {r["key"]: r for r in await K.rows(db, "SELECT * FROM up_achievements")}
        xp = await K.xp_total(db)
        gp = {r["level"] for r in await K.rows(db, "SELECT level FROM up_gates WHERE status='passed'")}
        active = K.level_for(xp, ctx["cfg"]["rank_thresholds"], gp)
    progress = {f"dsa_{n}": (ctx["dsa_solves"], n) for n in (10, 25, 50, 100, 150, 200)}
    progress.update({f"streak_{n}": (streak["best"], n) for n in (7, 30, 50, 100)})
    progress.update({"design_first": (ctx["design_done"], 1), "design_5": (ctx["design_done"], 5),
                     "build_machine_coding_set": (ctx["machine_coding"], C.MACHINE_CODING_SET_SIZE),
                     "career_first_mock": (ctx["mocks"], 1), "career_10_mocks": (ctx["mocks"], 10),
                     "career_deep_dives": (ctx["deep_dives"], 2), "career_10_star": (ctx["star_ready"], 10),
                     "rank_10": (active, 10), "rank_15": (active, 15), "rank_20": (active, 20)})
    items = []
    for a in C.ACHIEVEMENTS:
        u = unlocked.get(a["key"])
        pr = progress.get(a["key"])
        items.append({**a, "unlocked": bool(u), "unlocked_date": u["date"] if u else None, "detail": u["detail"] if u else "",
                      "progress": {"have": min(pr[0], pr[1]), "need": pr[1]} if pr else None})
    return {"items": items, "unlocked": len(unlocked), "total": len(items)}


# ═════════════════════════════ Levels & gates ═════════════════════════════════

async def levels_state(db, ctx: Optional[dict] = None) -> dict:
    ctx = ctx or await _ctx(db)
    content = C.load_content()
    xp = await K.xp_total(db)
    th = ctx["cfg"]["rank_thresholds"]
    passed = {r["level"]: r["passed_at"] for r in await K.rows(db, "SELECT level, passed_at FROM up_gates WHERE status='passed'")}
    active = K.level_for(xp, th, set(passed))
    hist = {r["level"]: r for r in await K.rows(db, "SELECT * FROM up_level_history")}
    levels = []
    for r in content["ranks"]:
        lvl = r["level"]
        xp_ok, gate_ok = xp >= th[lvl - 1], lvl in passed
        if lvl <= active:
            state = "achieved" if lvl < active else "current"
        elif xp_ok and not gate_ok:
            state = "gate_pending"
        elif gate_ok and not xp_ok:
            state = "xp_pending"
        else:
            state = "locked"
        levels.append({"level": lvl, "rank": r["rank"], "xp_threshold": th[lvl - 1], "doc_threshold": r["xp"],
                       "gate_text": r["gate"], "xp_ok": xp_ok, "gate_passed": gate_ok, "gate_passed_at": passed.get(lvl),
                       "state": state, "activated_at": hist[lvl]["activated_at"] if lvl in hist else None})
    nxt = levels[active] if active < 20 else None
    return {"xp": xp, "active_level": active, "rank": levels[active - 1]["rank"] if active else "Unranked",
            "levels": levels, "next": nxt}


async def gates() -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        ctx = await _ctx(db)
        ls = await levels_state(db, ctx)
        content = C.load_content()
        out = []
        for lv in ls["levels"]:
            g = eval_gate(lv["level"], ctx)
            attempts = await K.rows(db, "SELECT id, attempt_no, status, total, date, retake_date FROM up_assessments "
                                        "WHERE kind='gate' AND level=? ORDER BY attempt_no", (lv["level"],))
            out.append({**lv, **g, "doc_gate": content["gate_texts"].get(lv["level"], ""), "attempts": attempts,
                        "pass_rule": {**{"pass_total": content["rubric"]["pass_total"],
                                         "pass_section_pct": content["rubric"]["pass_section_pct"]},
                                      **C.GATE_PASS_OVERRIDE.get(lv["level"], {})}})
        return {"xp": ls["xp"], "active_level": ls["active_level"], "gates": out}


async def submit_gate_evidence(level: int, req_key: str, data: dict) -> dict:
    await L.ensure_seed()
    spec = C.GATE_REQS.get(level)
    if not spec or not any(r.get("key") == req_key and r["type"] == "evidence" for r in spec["reqs"]):
        raise Err("unknown gate requirement", 404)
    url, notes = (data.get("url") or "").strip(), (data.get("notes") or "").strip()
    if not url and len(notes) < 20:
        raise Err("Gate evidence needs a link, or ≥ 20 characters describing what you did.")
    async with K.conn() as db:
        await db.execute("INSERT INTO up_gate_evidence(level,req_key,url,notes,created_at) VALUES(?,?,?,?,?) "
                         "ON CONFLICT(level,req_key) DO UPDATE SET url=excluded.url, notes=excluded.notes, created_at=excluded.created_at",
                         (level, req_key, url, notes[:4000], time.time()))
        res = await refresh(db)
    return res


# ═════════════════════════════ Assessments ════════════════════════════════════

def cumulative_weeks(week: int) -> list[int]:
    """Assessments grow cumulative: 1 earlier week at W2–7 … 4 at W24+, spread across history."""
    if week <= 1:
        return []
    n = min(4, 1 + week // 8)
    picks = {max(1, round(week * i / (n + 1))) for i in range(1, n + 1)}
    return sorted(w for w in picks if w < week)


def applicable_sections(kind: str, week: Optional[int]) -> list[str]:
    secs = [s["key"] for s in C.load_content()["rubric"]["sections"]]
    if kind == "weekly" and week is not None and week < DESIGN_APPLICABLE_FROM_WEEK:
        secs.remove("design")
    return secs


def build_assessment(kind: str, week: Optional[int], level: Optional[int], attempt: int,
                     weeks_by_no: dict[int, dict]) -> list[dict]:
    rubric = {s["key"]: s for s in C.load_content()["rubric"]["sections"]}
    app = applicable_sections(kind, week)
    variant = "" if attempt == 1 else f" (Retake #{attempt - 1}: use different problems/prompts than your earlier attempts.)"
    tasks: dict[str, list[str]] = {k: [] for k in rubric}
    if kind == "weekly":
        w = weeks_by_no[week]
        days = [d for d in w["days"] if not d["is_review"]]
        recent = cumulative_weeks(week)
        tasks["dsa"] = [f"Solve 2–3 timed problems on this week's patterns without notes — focus: {w['focus']}.",
                        "For each: state approach, time/space complexity and edge cases; no copied solutions."]
        tasks["recall"] = ["Explain 3 concepts from the week aloud, without notes (≤ 2 min each). Choose from:"] + \
                          [f"Day {d['day_no']}: {d['tasks'][0]}" for d in days if d["tasks"]]
        tasks["practical"] = [f"Demonstrate the week's deliverable: {w['deliverable']}.",
                              "Show it runs, show its tests or evidence, and point to the commit/README."]
        if "design" in app:
            tasks["design"] = [f"Whiteboard a design touching this week's topics ({w['focus']}): requirements, data model, "
                               "trade-offs and failure cases."]
        tasks["reflection"] = ["Mistake log is current; every spaced review due this week was attempted; "
                               "next week's priorities and realistic calendar slots written down."]
        for pw in recent:
            pwk = weeks_by_no[pw]
            tasks["dsa"].append(f"Cumulative: redo one problem you missed in Week {pw} ({pwk['title']}).")
            tasks["recall"].append(f"Cumulative: explain one idea from Week {pw} — {pwk['focus']}.")
        if recent:
            tasks["practical"].append(f"Cumulative: re-run or extend one earlier deliverable (Week {recent[-1]}: "
                                      f"{weeks_by_no[recent[-1]]['deliverable']}).")
    elif kind == "gate":
        content = C.load_content()
        spec = C.GATE_REQS[level]
        gate_text = content["gate_texts"][level]
        topic_reqs = [r for r in spec["reqs"] if r["type"] == "topics"]
        titles = [t for r in topic_reqs for t in r["titles"]]
        tasks["dsa"] = [f"Timed gate set for Level {level}: solve problems covering — {', '.join(titles) or gate_text}."]
        tasks["recall"] = [f"Explain without notes: {t}" for t in titles[:6]] or [f"Explain: {gate_text}"]
        tasks["practical"] = [f"Demonstrate the gate practical: {gate_text}."] + [r["label"] for r in spec["reqs"] if r["type"] in ("milestone", "count")]
        tasks["design"] = [f"Defend a design/architecture decision relevant to: {gate_text}."]
        tasks["reflection"] = ["Show your mistake log, review history and the remediation you closed since the last attempt."]
        if level == 20:
            tasks["dsa"].append("Comprehensive: cover all six tracks (DSA, System Design, AI/ML, Core CS, Projects, Practical).")
    else:   # diagnostic
        tasks["dsa"] = ["Solve one array and one string problem cold; note time taken and where you got stuck."]
        tasks["recall"] = ["Explain Big-O, hashing, HTTP request/response and what an embedding is — without notes."]
        tasks["practical"] = ["Write and run a tiny script/endpoint of your choice; note what you needed to look up."]
        tasks["design"] = ["Sketch a URL shortener at whiteboard level; note what you couldn't answer."]
        tasks["reflection"] = ["Write your goal, your honest strengths/gaps and your weekly schedule."]
    return [{"key": k, "label": SECTION_LABEL[k], "max": rubric[k]["max"], "applicable": k in app,
             "prompts": [p + (variant if i == 0 else "") for i, p in enumerate(tasks[k])]} for k in rubric]


def evaluate_scores(scores: dict, applicable: list[str], rubric: dict, override: Optional[dict] = None,
                    track_scores: Optional[dict] = None) -> dict:
    override = override or {}
    pass_total = override.get("pass_total", rubric["pass_total"])
    sec_pct = override.get("pass_section_pct", rubric["pass_section_pct"])
    maxes = {s["key"]: s["max"] for s in rubric["sections"]}
    earned = sum(scores[k] for k in applicable)
    possible = sum(maxes[k] for k in applicable)
    total = round(earned / possible * 100, 1)
    pcts = {k: round(scores[k] / maxes[k] * 100, 1) for k in applicable}
    failing = [k for k, p in pcts.items() if p < sec_pct]
    reasons = []
    if total < pass_total:
        reasons.append(f"overall {total} < {pass_total}")
    reasons += [f"{SECTION_LABEL[k]} {pcts[k]}% < {sec_pct}%" for k in failing]
    if "track_min" in override:
        low = [t for t, v in (track_scores or {}).items() if v < override["track_min"]]
        reasons += [f"track {t} below {override['track_min']}" for t in low]
    return {"total": total, "pcts": pcts, "passed": not reasons, "reasons": reasons}


async def week_assessment_summary(db, week: int) -> dict:
    atts = await K.rows(db, "SELECT id, attempt_no, status, total, retake_date, date FROM up_assessments "
                            "WHERE kind='weekly' AND week=? ORDER BY attempt_no", (week,))
    submitted = [a for a in atts if a["status"] in ("passed", "needs_remediation")]
    if any(a["status"] == "passed" for a in atts):
        status = "passed"
    elif atts and atts[-1]["status"] == "in_progress":
        status = "in_progress"
    elif submitted:
        status = "needs_remediation"
    else:
        status = "scheduled"
    day7 = await K.val(db, "SELECT s.scheduled_date FROM up_plan_days d JOIN up_day_state s ON s.day_no=d.day_no "
                           "WHERE d.week=? AND d.is_review=1", (week,))
    return {"week": week, "status": status, "attempts": len(submitted), "scheduled_date": day7,
            "best": max((a["total"] for a in submitted if a["total"] is not None), default=None),
            "retake_date": submitted[-1]["retake_date"] if status == "needs_remediation" and submitted else None,
            "in_progress_id": atts[-1]["id"] if status == "in_progress" else None, "history": atts}


async def start_assessment(kind: str, week: Optional[int] = None, level: Optional[int] = None) -> dict:
    await L.ensure_seed()
    content = C.load_content()
    weeks = {w["week"]: w for w in content["weeks"]}
    if kind == "weekly":
        if week not in weeks:
            raise Err("week must be 1–30")
        level = None
    elif kind == "gate":
        if level not in C.GATE_REQS or not C.GATE_REQS[level]["assessment"]:
            raise Err("level must be 2–20 (Level 1 uses the baseline diagnostic)")
        week = None
    elif kind == "diagnostic":
        week = level = None
    else:
        raise Err("kind must be diagnostic, weekly or gate")
    where, args = "kind=? AND week IS ? AND level IS ?", (kind, week, level)
    async with K.conn() as db:
        if await K.val(db, "SELECT 1 FROM up_assessments WHERE " + where + " AND status IN ('passed','recorded')", args):
            raise Err("This assessment is already passed/recorded — it only counts once.", 409)
        cur = await K.row(db, "SELECT id FROM up_assessments WHERE " + where + " AND status='in_progress'", args)
        if cur:
            return await _assessment_get(db, cur["id"])
        attempt = (await K.val(db, "SELECT COALESCE(MAX(attempt_no),0) FROM up_assessments WHERE " + where, args, 0)) + 1
        tasks = build_assessment(kind, week, level, attempt, weeks)
        app = applicable_sections(kind, week)
        cur = await db.execute("INSERT INTO up_assessments(kind,week,level,attempt_no,status,tasks,applicable,started_at,date) "
                               "VALUES(?,?,?,?,?,?,?,?,?)",
                               (kind, week, level, attempt, "in_progress", json.dumps(tasks), json.dumps(app), time.time(), K.today_s()))
        return await _assessment_get(db, cur.lastrowid)


async def _assessment_get(db, aid: int) -> dict:
    a = await K.row(db, "SELECT * FROM up_assessments WHERE id=?", (aid,))
    if not a:
        raise Err("assessment not found", 404)
    for f, d in (("tasks", []), ("sections", {}), ("applicable", []), ("track_scores", {})):
        a[f] = K.jloads(a[f], d)
    a["passed"] = bool(a["passed"])
    a["remediation"] = await K.rows(db, "SELECT * FROM up_remediation WHERE source='assessment' AND source_id=? ORDER BY id", (aid,))
    return a


async def get_assessment(aid: int) -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        return await _assessment_get(db, aid)


async def submit_assessment(aid: int, data: dict) -> dict:
    await L.ensure_seed()
    content = C.load_content()
    rubric = content["rubric"]
    async with K.conn() as db:
        a = await _assessment_get(db, aid)
        if a["status"] != "in_progress":
            raise Err("This attempt was already submitted. Start a new attempt to retake.", 409)
        cfg = await K.get_config(db)
        feedback = K.need_text(data.get("feedback"), "feedback (your honest review of this attempt)", 10)
        evidence = K.need_text(data.get("evidence"), "evidence (links to solutions, commits, recordings or notes)", 10)
        ts = K.today_s()
        if a["kind"] == "diagnostic":
            await db.execute("UPDATE up_assessments SET status='recorded', feedback=?, evidence=?, sections=?, completed_at=? WHERE id=?",
                             (feedback, evidence, json.dumps(data.get("sections") or {}), time.time(), aid))
            await refresh(db)
            return {**await _assessment_get(db, aid), "result": {"recorded": True}}
        sections = data.get("sections") or {}
        scores: dict[str, float] = {}
        maxes = {s["key"]: s["max"] for s in rubric["sections"]}
        for k in a["applicable"]:
            v = sections.get(k)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 <= v <= maxes[k]:
                raise Err(f"score for '{SECTION_LABEL[k]}' must be a number 0–{maxes[k]}")
            scores[k] = float(v)
        override = C.GATE_PASS_OVERRIDE.get(a["level"]) if a["kind"] == "gate" else None
        track_scores = None
        if override and "track_min" in override:
            ts_in = data.get("track_scores") or {}
            track_scores = {}
            for t in range(1, 7):
                v = ts_in.get(str(t), ts_in.get(t))
                if not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 <= v <= 100:
                    raise Err(f"Level 20 needs a 0–100 score for each of the six tracks (missing/invalid: track {t})")
                track_scores[str(t)] = float(v)
        res = evaluate_scores(scores, a["applicable"], rubric, override, track_scores)
        status = "passed" if res["passed"] else "needs_remediation"
        retake = None if res["passed"] else K.add_days(ts, cfg["retake_gap_days"])
        await db.execute("UPDATE up_assessments SET status=?, sections=?, total=?, passed=?, feedback=?, evidence=?, track_scores=?, "
                         "retake_date=?, completed_at=? WHERE id=?",
                         (status, json.dumps(scores), res["total"], int(res["passed"]), feedback, evidence,
                          json.dumps(track_scores or {}), retake, time.time(), aid))
        xp = None
        if res["passed"] and a["kind"] == "weekly":
            xp = await K.award(db, "assessment_passed", f"assessment_pass:{a['week']}", track="Assessment",
                               evidence=evidence[:300], notes=f"Week {a['week']} — {res['total']}/100",
                               ref_type="assessment", ref_id=aid)
            if xp["awarded"]:
                await db.execute("UPDATE up_assessments SET xp_event_id=? WHERE id=?", (xp["event_id"], aid))
        rem_ids = []
        if not res["passed"]:
            weak = [k for k, p in res["pcts"].items() if p < WEAK_SECTION_PCT]
            label = f"Week {a['week']}" if a["kind"] == "weekly" else f"Level {a['level']} gate"
            for k in weak or ["__overall"]:
                title = (f"{label}: strengthen {SECTION_LABEL[k]}" if k != "__overall"
                         else f"{label}: review the weakest areas and re-attempt")
                detail = (f"Scored {res['pcts'][k]}% on {SECTION_LABEL[k]}. " if k != "__overall" else "") + \
                         f"Why it didn't pass: {'; '.join(res['reasons'])}. Retake on/after {retake} with fresh problems."
                c = await db.execute("INSERT INTO up_remediation(source,source_id,week,title,detail,due_date,created_at) VALUES(?,?,?,?,?,?,?)",
                                     ("assessment", aid, a["week"], title, detail, retake, time.time()))
                rem_ids.append(c.lastrowid)
        r = await refresh(db)
        return {**await _assessment_get(db, aid),
                "result": {**res, "status": status, "xp": xp, "retake_date": retake, "remediation_ids": rem_ids,
                           "gates_passed": r["gates_passed"], "active_level": r["active_level"]}}


async def list_assessments(kind: Optional[str] = None) -> list[dict]:
    await L.ensure_seed()
    async with K.conn() as db:
        q, args = "SELECT id FROM up_assessments", ()
        if kind:
            q, args = q + " WHERE kind=?", (kind,)
        ids = [r["id"] for r in await K.rows(db, q + " ORDER BY id DESC LIMIT 200", args)]
        return [await _assessment_get(db, i) for i in ids]


async def weekly_overview() -> list[dict]:
    await L.ensure_seed()
    async with K.conn() as db:
        return [await week_assessment_summary(db, w) for w in range(1, 31)]


# ═════════════════════════════ Remediation ════════════════════════════════════

async def list_remediation(status: Optional[str] = "open") -> list[dict]:
    await L.ensure_seed()
    async with K.conn() as db:
        q, args = ("SELECT r.*, t.title AS topic_title FROM up_remediation r LEFT JOIN up_topics t ON t.id=r.topic_id", ())
        if status:
            q, args = q + " WHERE r.status=?", (status,)
        return await K.rows(db, q + " ORDER BY r.due_date, r.id", args)


async def complete_remediation(rid: int, data: dict) -> dict:
    await L.ensure_seed()
    res = K.need_text(data.get("resolution"), "what you did to close this gap (evidence)", 10)
    async with K.conn() as db:
        r = await K.row(db, "SELECT * FROM up_remediation WHERE id=?", (rid,))
        if not r:
            raise Err("remediation item not found", 404)
        await db.execute("UPDATE up_remediation SET status='done', completed_at=?, resolution=? WHERE id=?", (time.time(), res, rid))
    return {"id": rid, "status": "done"}


# ═════════════════════════════ Weekly reflection ══════════════════════════════

async def get_reflection(week: int) -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        r = await K.row(db, "SELECT * FROM up_weekly_reflections WHERE week=?", (week,))
    return {"week": week, "questions": C.load_content()["reflection"],
            "answers": K.jloads(r["answers"], {}) if r else {}}


async def save_reflection(week: int, answers: dict) -> dict:
    await L.ensure_seed()
    if not 1 <= week <= 30:
        raise Err("week must be 1–30", 404)
    n = len(C.load_content()["reflection"])
    clean = {}
    for k, v in (answers or {}).items():
        if not str(k).isdigit() or not 0 <= int(k) < n:
            raise Err(f"unknown reflection question '{k}'")
        clean[str(k)] = str(v or "")[:4000]
    async with K.conn() as db:
        await db.execute("INSERT INTO up_weekly_reflections(week,answers,updated_at) VALUES(?,?,?) "
                         "ON CONFLICT(week) DO UPDATE SET answers=excluded.answers, updated_at=excluded.updated_at",
                         (week, json.dumps(clean), time.time()))
    return {"week": week, "saved": len(clean)}


# ═════════════════════════════ Roadmap (30 weeks / 210 days) ══════════════════

async def roadmap() -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        weeks = await K.rows(db, "SELECT * FROM up_plan_weeks ORDER BY week")
        days = await K.rows(db, "SELECT d.day_no, d.week, d.day_in_week, d.label, d.plan_text, d.is_review, s.scheduled_date, "
                                "s.original_date, s.status, s.move_count FROM up_plan_days d JOIN up_day_state s ON s.day_no=d.day_no ORDER BY d.day_no")
        miles = {m["week"]: m for m in await K.rows(db, "SELECT * FROM up_milestones")}
        actual = {r["day_no"]: r["m"] for r in await K.rows(db, "SELECT day_no, SUM(minutes) AS m FROM up_blocks WHERE day_no IS NOT NULL GROUP BY day_no")}
        out = []
        for w in weeks:
            wd = [d for d in days if d["week"] == w["week"]]
            for d in wd:
                d["is_review"] = bool(d["is_review"])
                d["actual_minutes"] = actual.get(d["day_no"], 0)
            closed = sum(1 for d in wd if d["status"] in ("completed", "partial"))
            out.append({**w, "days": wd, "closed": closed, "completed": sum(1 for d in wd if d["status"] == "completed"),
                        "milestone": miles[w["week"]], "assessment": await week_assessment_summary(db, w["week"]),
                        "start": wd[0]["scheduled_date"], "end": wd[-1]["scheduled_date"]})
        return {"weeks": out, "backlog": await L.backlog(db)}


# ═════════════════════════════ Dashboard ══════════════════════════════════════

async def dashboard() -> dict:
    await L.ensure_seed()
    ts = K.today_s()
    async with K.conn() as db:
        cfg = await K.get_config(db)
        ctx = await _ctx(db)
        ls = await levels_state(db, ctx)
        started = bool(cfg["started_at"])

        # challenge progress
        day_rows = await K.rows(db, "SELECT d.day_no, d.week, d.is_review, s.scheduled_date, s.original_date, s.status "
                                    "FROM up_plan_days d JOIN up_day_state s ON s.day_no=d.day_no ORDER BY d.day_no")
        closed = [d for d in day_rows if d["status"] in ("completed", "partial")]
        completed = [d for d in day_rows if d["status"] == "completed"]
        weeks_done = sum(1 for w in range(1, 31) if all(d["status"] in ("completed", "partial") for d in day_rows if d["week"] == w))
        open_days = [d for d in day_rows if d["status"] in ("planned", "in_progress")]
        focus_day = open_days[0] if open_days else None
        today_days = [d["day_no"] for d in day_rows if d["scheduled_date"] == ts]
        challenge = {"started": started, "start_date": cfg["start_date"], "goal": cfg["goal"],
                     "days_total": 210, "days_closed": len(closed), "days_completed": len(completed),
                     "weeks_total": 30, "weeks_done": weeks_done,
                     "week_closed": [sum(1 for d in day_rows if d["week"] == w and d["status"] in ("completed", "partial")) for w in range(1, 31)],
                     "percent": round(len(closed) / 210 * 100, 1),
                     "focus_day": focus_day["day_no"] if focus_day else None,
                     "current_week": focus_day["week"] if focus_day else 30,
                     "ahead_behind_days": ((K.parse_date(focus_day["scheduled_date"]) - K.today()).days
                                           if started and focus_day and focus_day["scheduled_date"] else None)}

        # rank / xp
        xp_today = await K.xp_on(db, ts)
        nxt = ls["next"]
        next_gate = None
        if nxt:
            g = eval_gate(nxt["level"], ctx)
            met = sum(1 for r in g["requirements"] if r["satisfied"])
            next_gate = {"level": nxt["level"], "rank": nxt["rank"], "text": nxt["gate_text"], "state": nxt["state"],
                         "requirements_met": met, "requirements_total": len(g["requirements"]),
                         "assessment_needed": g["assessment_needed"], "assessment_passed": g["assessment_passed"],
                         "xp_needed": max(0, nxt["xp_threshold"] - ls["xp"]), "xp_threshold": nxt["xp_threshold"]}
        cur_th = ctx["cfg"]["rank_thresholds"][ls["active_level"] - 1] if ls["active_level"] else 0
        rank = {"level": ls["active_level"], "rank": ls["rank"], "xp": ls["xp"], "xp_today": xp_today,
                "level_floor_xp": cur_th, "next": next_gate,
                "xp_to_next": next_gate["xp_needed"] if next_gate else 0,
                "pending_note": ({"gate_pending": f"You have the XP for Level {nxt['level']} ({nxt['rank']}) — the gate is still pending.",
                                  "xp_pending": f"Gate passed for Level {nxt['level']} ({nxt['rank']}) — it activates at {nxt['xp_threshold']} XP."}.get(nxt["state"], "")
                                 if nxt else "")}

        # today
        today_views = []
        for dn in (today_days or ([focus_day["day_no"]] if focus_day else [])):
            today_views.append(await L._day_view(db, dn, True))
        backlog = await L.backlog(db)
        minutes_today = await K.rows(db, "SELECT category, SUM(minutes) AS m FROM up_blocks WHERE date=? GROUP BY category", (ts,))
        actual_today = {r["category"]: r["m"] for r in minutes_today}
        is_review_today = bool(today_views and today_views[0]["is_review"])
        planned_today = K.planned_minutes(cfg, is_review_today)
        today = {"date": ts, "days": today_views, "scheduled_today": bool(today_days),
                 "planned": planned_today, "actual": actual_today,
                 "planned_total": sum(planned_today.values()), "actual_total": sum(actual_today.values()),
                 "category_labels": C.CATEGORY_LABELS}

        # week
        wk = challenge["current_week"]
        wrow = await K.row(db, "SELECT * FROM up_plan_weeks WHERE week=?", (wk,))
        wdays = [d for d in day_rows if d["week"] == wk]
        mile = await K.row(db, "SELECT * FROM up_milestones WHERE week=?", (wk,))
        week = {**wrow, "closed": sum(1 for d in wdays if d["status"] in ("completed", "partial")), "days_total": 7,
                "days": [{"day_no": d["day_no"], "status": d["status"], "scheduled_date": d["scheduled_date"],
                          "is_review": bool(d["is_review"])} for d in wdays],
                "assessment": await week_assessment_summary(db, wk), "milestone": mile}

        # tracks
        tracks = []
        for tr in await K.rows(db, "SELECT id, name FROM up_tracks ORDER BY id"):
            ts_ = [t for t in await K.rows(db, "SELECT p.status, p.next_review_date FROM up_topics t JOIN up_topic_progress p "
                                               "ON p.topic_id=t.id WHERE t.ord>=0 AND t.track_id=?", (tr["id"],))]
            counts: dict[str, int] = {}
            for t in ts_:
                s = L.effective_status(t["status"], t["next_review_date"], ts)
                counts[s] = counts.get(s, 0) + 1
            total = len(ts_)
            tracks.append({**tr, "total": total, "counts": counts,
                           "mastered_pct": round(counts.get("mastered", 0) / total * 100, 1),
                           "started_pct": round((total - counts.get("not_started", 0)) / total * 100, 1)})

        due = await L.due_reviews(db, 200)
        upcoming = await L.upcoming_reviews(db, 14, 12)
        streak = await K.streak_info(db, cfg)
        ach = await K.rows(db, "SELECT key, date FROM up_achievements ORDER BY unlocked_at DESC")
        ach_titles = {a["key"]: a for a in C.ACHIEVEMENTS}
        rem = await K.rows(db, "SELECT * FROM up_remediation WHERE status='open' ORDER BY due_date, id LIMIT 20")
        retakes = [w for w in [await week_assessment_summary(db, x) for x in range(1, wk + 1)] if w["status"] == "needs_remediation"]
        from services import upskill_career as CA
        cap = await CA.capstone_state(db)

        return {
            "challenge": challenge, "rank": rank, "today": today, "week": week, "tracks": tracks,
            "reviews": {"due_count": len(due), "overdue_count": sum(1 for r in due if r["overdue_days"] > 0),
                        "due": due[:8], "upcoming": upcoming},
            "streak": {"current": streak["current"], "best": streak["best"], "today_counted": streak["today_counted"],
                       "min_minutes": streak["min_minutes"], "rest_days": streak["rest_days"][-5:]},
            "achievements": {"unlocked": len(ach), "total": len(C.ACHIEVEMENTS),
                             "latest": [{"key": a["key"], "title": ach_titles[a["key"]]["title"], "date": a["date"]} for a in ach[:4]]},
            "outstanding": {"remediation": rem, "backlog": backlog, "retakes": retakes,
                            "overdue_reviews": sum(1 for r in due if r["overdue_days"] > 0)},
            "milestone": {"week": wk, "deliverable": wrow["deliverable"], "status": mile["status"]},
            "capstone": {"done": cap["done"], "total": cap["total"], "accepted": cap["accepted"]},
            "levels": [{"level": l["level"], "rank": l["rank"], "state": l["state"]} for l in ls["levels"]],
            "weekly_assessment": week["assessment"],
        }
