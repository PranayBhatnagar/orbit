"""Tools endpoints: PR Reviewer, Meeting Notes and API Runner.

Every route requires the request to come from Orbit itself (see services/tools_common.py),
because these tools read code, create tasks and make network requests on your behalf.
"""
from __future__ import annotations

import os
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from services import api_runner_service as AR
from services import meeting_service as MT
from services import pr_review_service as PR
from services.tools_common import ai_available, require_orbit_origin

guard = [Depends(require_orbit_origin)]
pr = APIRouter(prefix="/pr-review", tags=["pr-review"], dependencies=guard)
mt = APIRouter(prefix="/meetings", tags=["meetings"], dependencies=guard)
ar = APIRouter(prefix="/api-runner", tags=["api-runner"], dependencies=guard)


def _404(x, what="Not found"):
    if x is None:
        raise HTTPException(404, what)
    return x


# ── PR Reviewer ───────────────────────────────────────────────────────────────

@pr.get("/repos")
async def pr_repos():
    repos = await PR.allowed_repos()
    return {"ai": ai_available(), "repos": [{"path": p, "name": n} for p, n in sorted(repos.items(), key=lambda x: x[1].lower())]}


@pr.get("/branches")
async def pr_branches(repo: str):
    repos = await PR.allowed_repos()
    real = os.path.realpath(repo)
    if real not in repos:
        raise HTTPException(403, "Only repositories that are Orbit projects can be reviewed.")
    try:
        return PR.branches(real)
    except ValueError as e:
        raise HTTPException(400, str(e))


class ReviewBody(BaseModel):
    repo: str = Field(..., max_length=1000)
    mode: Literal["branch", "working", "commit"] = "branch"
    base: str = Field("", max_length=200)
    head: str = Field("", max_length=200)
    focus: str = Field("", max_length=1000)
    use_ai: bool = True


@pr.post("/review")
async def pr_review(body: ReviewBody):
    try:
        return await PR.review(body.repo, body.mode, body.base, body.head, body.focus, body.use_ai)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@pr.get("/history")
async def pr_history():
    return await PR.history()


@pr.get("/history/{rid}")
async def pr_get(rid: int):
    return _404(await PR.get(rid), "Review not found")


@pr.delete("/history/{rid}", status_code=204)
async def pr_delete(rid: int):
    await PR.delete(rid)


# ── Meeting Notes ─────────────────────────────────────────────────────────────

@mt.get("")
async def mt_list():
    return {"ai": ai_available(), "me": MT.default_name(), "meetings": await MT.list_meetings()}


class AnalyzeBody(BaseModel):
    id: Optional[int] = None
    notes: str = Field(..., max_length=400_000)
    title: str = Field("", max_length=200)
    meeting_date: str = Field("", max_length=20)
    attendees: str = Field("", max_length=1000)
    me: str = Field("", max_length=80)
    project: str = Field("", max_length=200)
    filename: str = Field("", max_length=300)


@mt.post("/analyze")
async def mt_analyze(body: AnalyzeBody):
    try:
        return await MT.analyze(body.notes, body.title, body.meeting_date, body.attendees, body.me,
                                body.project, body.filename, body.id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@mt.get("/{mid}")
async def mt_get(mid: int):
    return _404(await MT.get(mid), "Meeting not found")


@mt.get("/{mid}/markdown", response_class=PlainTextResponse)
async def mt_markdown(mid: int):
    return MT.to_markdown(_404(await MT.get(mid), "Meeting not found"))


class MeetingPatch(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    result: Optional[dict] = None


@mt.patch("/{mid}")
async def mt_patch(mid: int, body: MeetingPatch):
    return _404(await MT.update(mid, body.title, body.result), "Meeting not found")


@mt.delete("/{mid}", status_code=204)
async def mt_delete(mid: int):
    await MT.delete(mid)


class TasksBody(BaseModel):
    items: list[dict] = Field(..., max_length=100)


@mt.post("/{mid}/tasks")
async def mt_tasks(mid: int, body: TasksBody):
    try:
        return await MT.create_tasks(mid, body.items)
    except LookupError as e:
        raise HTTPException(404, str(e))


# ── API Runner ────────────────────────────────────────────────────────────────

@ar.get("/state")
async def ar_state():
    return await AR.state()


class NameBody(BaseModel):
    name: str = Field("", max_length=200)


@ar.post("/collections")
async def ar_new_collection(body: NameBody):
    return await AR.create_collection(body.name or "New collection")


@ar.patch("/collections/{cid}", status_code=204)
async def ar_rename_collection(cid: int, body: NameBody):
    await AR.rename_collection(cid, body.name)


@ar.delete("/collections/{cid}", status_code=204)
async def ar_delete_collection(cid: int):
    await AR.delete_collection(cid)


class RequestBody(BaseModel):
    collection_id: Optional[int] = None
    name: str = Field("Request", max_length=200)
    spec: dict


@ar.post("/requests")
async def ar_create_request(body: RequestBody):
    try:
        return await AR.save_request(None, body.collection_id, body.name, body.spec)
    except LookupError as e:
        raise HTTPException(404, str(e))


@ar.get("/requests/{rid}")
async def ar_get_request(rid: int):
    return _404(await AR.get_request(rid), "Request not found")


@ar.put("/requests/{rid}")
async def ar_update_request(rid: int, body: RequestBody):
    try:
        return await AR.save_request(rid, body.collection_id, body.name, body.spec)
    except LookupError as e:
        raise HTTPException(404, str(e))


@ar.delete("/requests/{rid}", status_code=204)
async def ar_delete_request(rid: int):
    await AR.delete_request(rid)


class EnvBody(BaseModel):
    name: str = Field("Environment", max_length=200)
    vars: list[dict] = Field(default_factory=list, max_length=500)


@ar.post("/envs")
async def ar_new_env(body: EnvBody):
    return await AR.save_env(None, body.name, body.vars)


@ar.put("/envs/{eid}")
async def ar_update_env(eid: int, body: EnvBody):
    return await AR.save_env(eid, body.name, body.vars)


@ar.delete("/envs/{eid}", status_code=204)
async def ar_delete_env(eid: int):
    await AR.delete_env(eid)


class SendBody(BaseModel):
    spec: dict
    env_id: Optional[int] = None
    save_history: bool = True


@ar.post("/send")
async def ar_send(body: SendBody):
    spec = AR.normalize_spec(body.spec)
    result = await AR.send(spec, await AR.get_env_vars(body.env_id))
    if body.save_history:
        await AR.add_history(spec, result)
    return result


@ar.get("/history")
async def ar_history(limit: int = 100):
    return await AR.history(min(max(limit, 1), 300))


@ar.get("/history/{hid}")
async def ar_history_item(hid: int):
    return _404(await AR.history_item(hid), "History entry not found")


@ar.delete("/history", status_code=204)
async def ar_clear_history():
    await AR.clear_history()


class CurlBody(BaseModel):
    command: str = Field(..., max_length=200_000)


@ar.post("/import/curl")
async def ar_import_curl(body: CurlBody):
    try:
        return AR.parse_curl(body.command)
    except ValueError as e:
        raise HTTPException(400, str(e))


class PostmanBody(BaseModel):
    collection: Any


@ar.post("/import/postman")
async def ar_import_postman(body: PostmanBody):
    try:
        return await AR.import_postman(body.collection)
    except ValueError as e:
        raise HTTPException(400, str(e))
