"""Upskill Challenge API — thin HTTP layer over services/upskill_*.py."""
from __future__ import annotations

import functools
from typing import Optional

from fastapi import APIRouter, Body, HTTPException

from services import upskill_career as CA
from services import upskill_content as C
from services import upskill_core as K
from services import upskill_gamify as G
from services import upskill_library as LB
from services import upskill_learning as L

router = APIRouter(prefix="/upskill", tags=["upskill"])


def api(fn):
    """Map service validation errors to HTTP errors (message goes to the UI toast)."""
    @functools.wraps(fn)
    async def wrapper(*a, **kw):
        try:
            return await fn(*a, **kw)
        except K.Err as e:
            raise HTTPException(status_code=e.status, detail=e.msg)
    return wrapper


Payload = Body(default_factory=dict)


# ── meta / dashboard ─────────────────────────────────────────────────────────

@router.get("/meta")
@api
async def meta():
    await L.ensure_seed()
    c = C.load_content()
    return {"xp": c["xp"], "ranks": c["ranks"], "rubric": c["rubric"], "gate_texts": c["gate_texts"],
            "reflection_questions": c["reflection"], "study_minutes": c["study_minutes"],
            "day7_minutes": C.DEFAULT_DAY7_MINUTES, "category_labels": C.CATEGORY_LABELS,
            "intervals": C.REVIEW_INTERVALS_DAYS, "review_methods": C.REVIEW_METHODS,
            "evidence_types": {k: v for k, v in C.EVIDENCE_TYPES.items()}, "mastery_criteria": C.MASTERY_CRITERIA,
            "artifact_tags": C.ARTIFACT_TAGS, "mock_kinds": C.MOCK_KINDS, "track_labels": C.STUDY_TRACK_LABEL,
            "design_sections": CA.DESIGN_SECTIONS, "section_labels": G.SECTION_LABEL,
            "topic_statuses": C.TOPIC_STATUSES, "machine_set_size": C.MACHINE_CODING_SET_SIZE,
            "docs": {"curriculum": C.CURRICULUM_FILE, "protocol": C.PROTOCOL_FILE}}


@router.get("/dashboard")
@api
async def dashboard():
    return await G.dashboard()


@router.post("/start")
@api
async def start(p: dict = Payload):
    return await L.start_challenge(p.get("start_date"), p.get("goal"))


@router.get("/settings")
@api
async def get_settings():
    await L.ensure_seed()
    async with K.conn() as db:
        return {"config": await K.get_config(db), "defaults": K.default_config()}


@router.patch("/settings")
@api
async def patch_settings(p: dict = Payload):
    return await L.update_settings(p)


@router.post("/settings/reset")
@api
async def reset_settings():
    return await L.reset_settings_defaults()


# ── curriculum / topics ──────────────────────────────────────────────────────

@router.get("/curriculum")
@api
async def curriculum(q: Optional[str] = None, track: Optional[int] = None, status: Optional[str] = None):
    return await L.curriculum(q, track, status)


@router.get("/topics/{topic_id}")
@api
async def topic(topic_id: int):
    return await L.get_topic(topic_id)


@router.patch("/topics/{topic_id}")
@api
async def patch_topic(topic_id: int, p: dict = Payload):
    return await L.update_topic(topic_id, p)


@router.post("/topics/{topic_id}/evidence")
@api
async def topic_evidence(topic_id: int, p: dict = Payload):
    return await L.add_evidence(topic_id, p)


@router.post("/topics/{topic_id}/explain")
@api
async def topic_explain(topic_id: int, p: dict = Payload):
    return await L.explain_back(topic_id, p)


@router.post("/topics/{topic_id}/master")
@api
async def topic_master(topic_id: int):
    return await L.confirm_mastery(topic_id)


@router.post("/topics/{topic_id}/review")
@api
async def topic_review(topic_id: int, p: dict = Payload):
    return await L.complete_review(topic_id, p)


@router.post("/topics/{topic_id}/snooze")
@api
async def topic_snooze(topic_id: int, p: dict = Payload):
    return await L.snooze_review(topic_id, p)


@router.get("/reviews")
@api
async def reviews():
    return await L.review_queue()


# ── plan / days ──────────────────────────────────────────────────────────────

@router.get("/roadmap")
@api
async def roadmap():
    return await G.roadmap()


@router.get("/days/{day_no}")
@api
async def day(day_no: int):
    return await L.day_view(day_no)


@router.patch("/days/{day_no}")
@api
async def patch_day(day_no: int, p: dict = Payload):
    return await L.update_day(day_no, p)


@router.post("/days/{day_no}/tasks/{idx}")
@api
async def day_task(day_no: int, idx: int, p: dict = Payload):
    return await L.toggle_task(day_no, idx, bool(p.get("done", True)))


@router.post("/days/{day_no}/topics")
@api
async def day_topic(day_no: int, p: dict = Payload):
    if not isinstance(p.get("topic_id"), int):
        raise HTTPException(400, "topic_id is required")
    return await L.link_topic(day_no, p["topic_id"], bool(p.get("linked", True)))


@router.post("/days/{day_no}/reschedule")
@api
async def day_reschedule(day_no: int, p: dict = Payload):
    return await L.reschedule_day(day_no, p.get("to_date"), p.get("reason"), p.get("kind", "reschedule"))


@router.post("/days/{day_no}/complete")
@api
async def day_complete(day_no: int, p: dict = Payload):
    return await L.complete_day(day_no, bool(p.get("partial")))


@router.post("/days/{day_no}/reopen")
@api
async def day_reopen(day_no: int):
    return await L.reopen_day(day_no)


@router.get("/recovery")
@api
async def recovery():
    return await L.recovery_plan()


@router.post("/recover")
@api
async def recover(p: dict = Payload):
    return await L.recover(p.get("reason"))


# ── blocks / xp / evidence-linked activity ───────────────────────────────────

@router.post("/blocks")
@api
async def post_block(p: dict = Payload):
    return await L.log_block(p)


@router.get("/blocks")
@api
async def get_blocks(limit: int = 100, offset: int = 0):
    return await L.list_blocks(limit, offset)


@router.get("/xp")
@api
async def xp(limit: int = 100, offset: int = 0):
    return await L.xp_ledger(limit, offset)


@router.post("/dsa")
@api
async def post_dsa(p: dict = Payload):
    return await L.log_dsa_solve(p)


@router.get("/dsa")
@api
async def get_dsa():
    return await L.list_dsa_solves()


@router.post("/artifacts")
@api
async def post_artifact(p: dict = Payload):
    return await L.log_artifact(p)


@router.get("/artifacts")
@api
async def get_artifacts():
    return await L.list_artifacts()


@router.post("/rest-days")
@api
async def post_rest(p: dict = Payload):
    return await L.add_rest_day(p.get("date"), p.get("reason", ""))


@router.delete("/rest-days/{on_date}")
@api
async def del_rest(on_date: str):
    return await L.remove_rest_day(on_date)


# ── levels / gates / assessments / remediation / achievements ────────────────

@router.get("/levels")
@api
async def levels():
    await L.ensure_seed()
    async with K.conn() as db:
        return await G.levels_state(db)


@router.get("/gates")
@api
async def gates():
    return await G.gates()


@router.post("/gates/{level}/evidence/{req_key}")
@api
async def gate_evidence(level: int, req_key: str, p: dict = Payload):
    return await G.submit_gate_evidence(level, req_key, p)


@router.get("/assessments")
@api
async def assessments(kind: Optional[str] = None):
    return await G.list_assessments(kind)


@router.get("/assessments/weekly")
@api
async def assessments_weekly():
    return await G.weekly_overview()


@router.post("/assessments/start")
@api
async def assessment_start(p: dict = Payload):
    return await G.start_assessment(p.get("kind"), p.get("week"), p.get("level"))


@router.get("/assessments/{aid}")
@api
async def assessment(aid: int):
    return await G.get_assessment(aid)


@router.post("/assessments/{aid}/submit")
@api
async def assessment_submit(aid: int, p: dict = Payload):
    return await G.submit_assessment(aid, p)


@router.get("/remediation")
@api
async def remediation(status: Optional[str] = "open"):
    return await G.list_remediation(None if status == "all" else status)


@router.post("/remediation/{rid}/complete")
@api
async def remediation_complete(rid: int, p: dict = Payload):
    return await G.complete_remediation(rid, p)


@router.get("/achievements")
@api
async def achievements():
    return await G.achievements()


@router.get("/reflections/{week}")
@api
async def get_reflection(week: int):
    return await G.get_reflection(week)


@router.put("/reflections/{week}")
@api
async def put_reflection(week: int, p: dict = Payload):
    return await G.save_reflection(week, p.get("answers") or {})


# ── library ──────────────────────────────────────────────────────────────────

@router.get("/library")
@api
async def library_index():
    return await LB.index()


@router.get("/library/{lesson_id}")
@api
async def library_lesson(lesson_id: str):
    return await LB.get(lesson_id)


@router.post("/library/{lesson_id}/studied")
@api
async def library_studied(lesson_id: str, p: dict = Payload):
    return await LB.set_studied(lesson_id, bool(p.get("studied", True)))


# ── projects & interview prep ────────────────────────────────────────────────

@router.get("/design-cases")
@api
async def design_cases():
    return await CA.list_design_cases()


@router.post("/design-cases")
@api
async def design_case_add(p: dict = Payload):
    return await CA.add_design_case(p.get("title"))


@router.patch("/design-cases/{cid}")
@api
async def design_case_patch(cid: int, p: dict = Payload):
    return await CA.update_design_case(cid, p)


@router.get("/machine-coding")
@api
async def machine_coding():
    return await CA.list_machine_coding()


@router.patch("/machine-coding/{mid}")
@api
async def machine_coding_patch(mid: int, p: dict = Payload):
    return await CA.update_machine_coding(mid, p)


@router.get("/projects")
@api
async def projects():
    return await CA.list_projects()


@router.post("/projects")
@api
async def project_add(p: dict = Payload):
    return await CA.create_project(p)


@router.patch("/projects/{pid}")
@api
async def project_patch(pid: int, p: dict = Payload):
    return await CA.update_project(pid, p)


@router.delete("/projects/{pid}")
@api
async def project_delete(pid: int):
    return await CA.delete_project(pid)


@router.get("/stories")
@api
async def stories():
    return await CA.list_stories()


@router.post("/stories")
@api
async def story_add(p: dict = Payload):
    return await CA.add_story(p.get("prompt"))


@router.patch("/stories/{sid}")
@api
async def story_patch(sid: int, p: dict = Payload):
    return await CA.update_story(sid, p)


@router.get("/mocks")
@api
async def mocks():
    return await CA.list_mocks()


@router.post("/mocks")
@api
async def mock_add(p: dict = Payload):
    return await CA.log_mock(p)


@router.get("/milestones")
@api
async def milestones():
    return await CA.list_milestones()


@router.post("/milestones/{week}/accept")
@api
async def milestone_accept(week: int, p: dict = Payload):
    return await CA.accept_milestone(week, p)


@router.get("/capstone")
@api
async def capstone():
    return await CA.capstone()


@router.patch("/capstone/items/{ord_}")
@api
async def capstone_item(ord_: int, p: dict = Payload):
    return await CA.update_capstone_item(ord_, p)


@router.patch("/capstone/milestones/{day_no}")
@api
async def capstone_milestone(day_no: int, p: dict = Payload):
    return await CA.update_capstone_item(day_no, p, milestone=True)
