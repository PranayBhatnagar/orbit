"""
Upskill — projects & interview preparation: system-design case studies, machine
coding, project deep dives, STAR stories, mock interviews, weekly milestone
projects and the AI document-intelligence capstone.

Every XP award here needs concrete evidence and is keyed so it can only pay once.
"""
from __future__ import annotations

import json
import time

from services import upskill_content as C
from services import upskill_core as K
from services import upskill_learning as L
from services.upskill_core import Err

DESIGN_SECTIONS = ["requirements", "estimates", "apis", "data_model", "architecture", "flows",
                   "bottlenecks", "scaling", "failures", "security", "tradeoffs"]   # Track 2 · Module 8 preamble


async def _refresh(db) -> None:
    from services import upskill_gamify as G
    await G.refresh(db)


# ═════════════ System-design case studies ═════════════

def design_complete_ok(sections: dict, diagram_url: str) -> bool:
    """Protocol §3: 'Diagram or structured design with trade-offs'."""
    s = lambda k: len((sections.get(k) or "").strip())
    return s("tradeoffs") >= 20 and (bool(diagram_url.strip()) or (s("requirements") >= 20 and s("architecture") >= 20))


async def list_design_cases() -> list[dict]:
    await L.ensure_seed()
    async with K.conn() as db:
        out = await K.rows(db, "SELECT * FROM up_design_cases ORDER BY custom, id")
    for c in out:
        c["sections"] = K.jloads(c["sections"], {})
        filled = sum(1 for k in DESIGN_SECTIONS if len((c["sections"].get(k) or "").strip()) >= 5)
        c["filled"], c["total_sections"] = filled, len(DESIGN_SECTIONS)
    return out


async def add_design_case(title: str) -> dict:
    await L.ensure_seed()
    title = K.need_text(title, "title", 3)
    async with K.conn() as db:
        slug = C.slug(title)
        if await K.val(db, "SELECT 1 FROM up_design_cases WHERE slug=?", (slug,)):
            raise Err("A case with that name already exists.", 409)
        cur = await db.execute("INSERT INTO up_design_cases(slug,title,custom) VALUES(?,?,1)", (slug, title))
        return {"id": cur.lastrowid}


async def update_design_case(case_id: int, patch: dict) -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        c = await K.row(db, "SELECT * FROM up_design_cases WHERE id=?", (case_id,))
        if not c:
            raise Err("case not found", 404)
        sections = K.jloads(c["sections"], {})
        if "sections" in patch:
            if not isinstance(patch["sections"], dict):
                raise Err("sections must be an object")
            for k, v in patch["sections"].items():
                if k not in DESIGN_SECTIONS:
                    raise Err(f"unknown section '{k}'")
                sections[k] = str(v or "")[:8000]
        diagram = (patch["diagram_url"].strip() if "diagram_url" in patch else c["diagram_url"]) or ""
        feedback = (str(patch["feedback"]).strip() if "feedback" in patch else c["feedback"]) or ""
        status = patch.get("status", c["status"])
        if status not in ("not_started", "in_progress", "completed", "defended"):
            raise Err("invalid status")
        if c["status"] in ("completed", "defended") and status in ("not_started", "in_progress"):
            raise Err("A completed design stays completed (XP and progress are never rolled back).", 409)
        xp = None
        completed_at = c["completed_at"]
        if status in ("completed", "defended"):
            if not design_complete_ok(sections, diagram):
                raise Err("To complete a design: a diagram link, or written requirements + architecture — "
                          "and trade-offs (each ≥ 20 characters).", 409)
            if status == "defended" and len(feedback) < 20:
                raise Err("'Defended' needs your defence/review notes (what was challenged, how you answered) in feedback.", 409)
            completed_at = completed_at or K.today_s()
            xp = await K.award(db, "design_exercise", f"design:{c['slug']}", track="System Design",
                               evidence=(diagram or sections.get("architecture", ""))[:300], notes=c["title"],
                               ref_type="design", ref_id=case_id)
        elif status == "in_progress" and c["status"] == "not_started":
            pass
        await db.execute("UPDATE up_design_cases SET status=?, sections=?, diagram_url=?, feedback=?, completed_at=? WHERE id=?",
                         (status, json.dumps(sections), diagram, feedback, completed_at, case_id))
        await _refresh(db)
        return {"id": case_id, "status": status, "xp": xp}


# ═════════════ Machine coding ═════════════

async def list_machine_coding() -> list[dict]:
    await L.ensure_seed()
    async with K.conn() as db:
        out = await K.rows(db, "SELECT * FROM up_machine_coding ORDER BY id")
    for m in out:
        m["within_limit"] = (m["minutes_taken"] is not None and m["minutes_taken"] <= m["time_limit_min"])
    return out


async def update_machine_coding(mid: int, patch: dict) -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        m = await K.row(db, "SELECT * FROM up_machine_coding WHERE id=?", (mid,))
        if not m:
            raise Err("exercise not found", 404)
        merged = {**m}
        for f in ("status", "repo_url", "complexity", "notes"):
            if f in patch:
                merged[f] = str(patch[f] or "").strip()[:4000] if f != "status" else patch[f]
        for f in ("time_limit_min", "minutes_taken"):
            if f in patch and patch[f] is not None:
                if not isinstance(patch[f], int) or isinstance(patch[f], bool) or not 1 <= patch[f] <= 1440:
                    raise Err(f"{f} must be an integer 1–1440")
                merged[f] = patch[f]
        if "tests_passed" in patch:
            merged["tests_passed"] = int(bool(patch["tests_passed"]))
        if merged["status"] not in ("not_started", "in_progress", "completed"):
            raise Err("invalid status")
        xp = None
        if merged["status"] == "completed":
            if not merged["repo_url"] and len(merged["notes"]) < 20:
                raise Err("Completing an exercise needs evidence: a repo/commit link, or ≥ 20 chars of notes on what works.", 409)
            merged["completed_at"] = m["completed_at"] or K.today_s()
            xp = await K.award(db, "practical", f"practical:machine:{m['slug']}", track="Practical",
                               evidence=(merged["repo_url"] or merged["notes"])[:300], notes=f"Machine coding: {m['title']}",
                               ref_type="machine", ref_id=mid)
        await db.execute("UPDATE up_machine_coding SET status=?, time_limit_min=?, minutes_taken=?, tests_passed=?, repo_url=?, "
                         "complexity=?, notes=?, completed_at=? WHERE id=?",
                         (merged["status"], merged["time_limit_min"], merged["minutes_taken"], merged["tests_passed"],
                          merged["repo_url"], merged["complexity"], merged["notes"], merged.get("completed_at"), mid))
        await _refresh(db)
        return {"id": mid, "status": merged["status"], "xp": xp}


# ═════════════ Project deep dives ═════════════

def deep_dive_items(is_ai: bool) -> list[dict]:
    """Track 5 modules 1, 2, 4 (and 3 for AI projects) become the deep-dive checklist."""
    content = C.load_content()
    t5 = next(t for t in content["tracks"] if t["num"] == 5)
    wanted = [1, 2, 4] + ([3] if is_ai else [])
    out = []
    for m in t5["modules"]:
        if m["num"] in wanted:
            for it in m["items"]:
                out.append({"key": f"{m['num']}.{it['ord']}", "module": m["title"], "title": it["title"]})
    return out


def _project_view(p: dict) -> dict:
    p["sections"] = K.jloads(p["sections"], {})
    items = deep_dive_items(bool(p["is_ai"]))
    for it in items:
        it["text"] = p["sections"].get(it["key"], "")
        it["done"] = len(it["text"].strip()) >= 20
    p["items"] = items
    p["filled"], p["total"] = sum(1 for i in items if i["done"]), len(items)
    p["polished"] = p["filled"] == p["total"] and bool(p["rehearsed"])
    return p


async def list_projects() -> list[dict]:
    await L.ensure_seed()
    async with K.conn() as db:
        return [_project_view(p) for p in await K.rows(db, "SELECT * FROM up_projects ORDER BY id")]


async def create_project(data: dict) -> dict:
    await L.ensure_seed()
    name = K.need_text(data.get("name"), "name", 2)
    kind = data.get("kind", "primary")
    if kind not in ("primary", "backup"):
        raise Err("kind must be primary or backup")
    now = time.time()
    async with K.conn() as db:
        cur = await db.execute("INSERT INTO up_projects(name,kind,is_ai,description,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                               (name, kind, int(bool(data.get("is_ai"))), (data.get("description") or "")[:2000], now, now))
        return {"id": cur.lastrowid}


async def update_project(pid: int, patch: dict) -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        p = await K.row(db, "SELECT * FROM up_projects WHERE id=?", (pid,))
        if not p:
            raise Err("project not found", 404)
        sections = K.jloads(p["sections"], {})
        is_ai = bool(patch.get("is_ai", p["is_ai"]))
        valid = {i["key"] for i in deep_dive_items(True)}
        for k, v in (patch.get("sections") or {}).items():
            if k not in valid:
                raise Err(f"unknown deep-dive item '{k}'")
            sections[k] = str(v or "")[:6000]
        kind = patch.get("kind", p["kind"])
        if kind not in ("primary", "backup"):
            raise Err("kind must be primary or backup")
        await db.execute("UPDATE up_projects SET name=?, kind=?, is_ai=?, description=?, sections=?, rehearsed=?, updated_at=? WHERE id=?",
                         ((patch.get("name") or p["name"]).strip(), kind, int(is_ai),
                          (patch["description"] if "description" in patch else p["description"]) or "",
                          json.dumps(sections), int(bool(patch.get("rehearsed", p["rehearsed"]))), time.time(), pid))
        await _refresh(db)
    return {"id": pid}


async def delete_project(pid: int) -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        await db.execute("DELETE FROM up_projects WHERE id=?", (pid,))
    return {"ok": True}


# ═════════════ STAR stories ═════════════

async def list_stories() -> list[dict]:
    await L.ensure_seed()
    async with K.conn() as db:
        out = await K.rows(db, "SELECT * FROM up_star_stories ORDER BY custom, id")
    for s in out:
        s["ready"] = K.star_ready(s)
    return out


async def add_story(prompt: str) -> dict:
    await L.ensure_seed()
    prompt = K.need_text(prompt, "prompt", 3)
    now = time.time()
    async with K.conn() as db:
        cur = await db.execute("INSERT INTO up_star_stories(prompt,custom,created_at,updated_at) VALUES(?,1,?,?)", (prompt, now, now))
        return {"id": cur.lastrowid}


async def update_story(sid: int, patch: dict) -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        s = await K.row(db, "SELECT * FROM up_star_stories WHERE id=?", (sid,))
        if not s:
            raise Err("story not found", 404)
        vals = {f: (str(patch[f]).strip()[:4000] if f in patch else s[f]) for f in
                ("title", "situation", "task", "action", "result", "reflection")}
        await db.execute("UPDATE up_star_stories SET title=?, situation=?, task=?, action=?, result=?, reflection=?, updated_at=? WHERE id=?",
                         (vals["title"], vals["situation"], vals["task"], vals["action"], vals["result"], vals["reflection"],
                          time.time(), sid))
        await _refresh(db)
        return {"id": sid, "ready": K.star_ready(vals)}


# ═════════════ Mock interviews ═════════════

async def log_mock(data: dict) -> dict:
    await L.ensure_seed()
    kind = data.get("kind")
    if kind not in C.MOCK_KINDS:
        raise Err(f"kind must be one of {C.MOCK_KINDS}")
    feedback = K.need_text(data.get("feedback"), "feedback", 20)
    improvements = K.need_text(data.get("improvements"), "improvement areas", 10)
    score = data.get("score")
    if score is not None and (not isinstance(score, (int, float)) or isinstance(score, bool) or not 0 <= score <= 100):
        raise Err("score must be 0–100")
    if kind == "full_loop" and score is None:
        raise Err("A full-loop mock needs a score (0–100) — gates L18/L19 depend on it.")
    on_date = K.parse_date(data.get("date")) or K.today()
    async with K.conn() as db:
        cur = await db.execute("INSERT INTO up_mocks(kind,date,duration_min,score,feedback,improvements,created_at) VALUES(?,?,?,?,?,?,?)",
                               (kind, on_date.isoformat(), data.get("duration_min"), score, feedback, improvements, time.time()))
        mid = cur.lastrowid
        xp = await K.award(db, "mock_interview", f"mock:{mid}", track="Interview", evidence=feedback[:300],
                           notes=f"{kind} mock", ref_type="mock", ref_id=mid, on_date=on_date.isoformat())
        await _refresh(db)
        return {"id": mid, "xp": xp}


async def list_mocks() -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        items = await K.rows(db, "SELECT * FROM up_mocks ORDER BY date DESC, id DESC")
    scored = [m["score"] for m in items if m["score"] is not None]
    return {"items": items, "count": len(items), "kinds": C.MOCK_KINDS,
            "avg_score": round(sum(scored) / len(scored), 1) if scored else None}


# ═════════════ Weekly milestone projects ═════════════

async def list_milestones() -> list[dict]:
    await L.ensure_seed()
    async with K.conn() as db:
        return await K.rows(db, "SELECT m.*, w.title, w.focus, w.target_rank, w.deliverable FROM up_milestones m "
                                "JOIN up_plan_weeks w ON w.week=m.week ORDER BY m.week")


async def accept_milestone(week: int, data: dict) -> dict:
    await L.ensure_seed()
    url, notes = (data.get("url") or "").strip(), (data.get("notes") or "").strip()
    if not url and len(notes) < 20:
        raise Err("A milestone is accepted with evidence: a link (repo/demo/doc) or ≥ 20 characters describing the deliverable.")
    async with K.conn() as db:
        m = await K.row(db, "SELECT m.*, w.deliverable FROM up_milestones m JOIN up_plan_weeks w ON w.week=m.week WHERE m.week=?", (week,))
        if not m:
            raise Err("week not found", 404)
        await db.execute("UPDATE up_milestones SET status='accepted', url=?, notes=?, accepted_at=COALESCE(accepted_at,?) WHERE week=?",
                         (url, notes, K.today_s(), week))
        xp = await K.award(db, "milestone", f"milestone:{week}", track="Milestone", evidence=(url or notes)[:300],
                           notes=f"Week {week}: {m['deliverable']}", ref_type="milestone", ref_id=week)
        await _refresh(db)
        return {"week": week, "xp": xp}


# ═════════════ Capstone ═════════════

async def capstone() -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        return await capstone_state(db)


async def capstone_state(db) -> dict:
    items = await K.rows(db, "SELECT * FROM up_capstone_items ORDER BY ord")
    miles = await K.rows(db, "SELECT * FROM up_capstone_milestones ORDER BY day_no")
    done = sum(1 for i in items if i["done"])
    return {"items": items, "milestones": miles, "done": done, "total": len(items),
            "accepted": bool(items) and done == len(items),
            "milestones_done": sum(1 for m in miles if m["done"])}


async def update_capstone_item(ord_: int, data: dict, milestone: bool = False) -> dict:
    await L.ensure_seed()
    table, key = ("up_capstone_milestones", "day_no") if milestone else ("up_capstone_items", "ord")
    async with K.conn() as db:
        r = await K.row(db, f"SELECT * FROM {table} WHERE {key}=?", (ord_,))
        if not r:
            raise Err("item not found", 404)
        url = (data["url"].strip() if "url" in data else r["url"]) or ""
        notes = (data["notes"].strip() if "notes" in data else r["notes"]) or ""
        done = bool(data.get("done", r["done"]))
        if done and not url and len(notes) < 10:
            raise Err("Mark an acceptance item done only with evidence: a link, or ≥ 10 chars of notes.", 409)
        await db.execute(f"UPDATE {table} SET done=?, url=?, notes=?, done_at=? WHERE {key}=?",
                         (int(done), url, notes[:4000], (r["done_at"] or K.today_s()) if done else None, ord_))
        await _refresh(db)
    return {"ok": True}
