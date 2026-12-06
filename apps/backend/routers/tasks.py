from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from models.task import Task, TaskCreate, TaskUpdate
from services.task_service import task_service

router = APIRouter(prefix="/tasks", tags=["tasks"])


class RadarSettingsUpdate(BaseModel):
    pos_x: Optional[int] = None
    pos_y: Optional[int] = None
    width: Optional[int] = None
    collapsed: Optional[bool] = None


class SnoozeBody(BaseModel):
    minutes: int = 10


class DependencyBody(BaseModel):
    depends_on_id: int


class ApplyRescueBody(BaseModel):
    move: list[dict]


class ParseBody(BaseModel):
    text: str


@router.get("", response_model=list[Task])
async def list_tasks(
    status: Optional[str] = None,
    priority: Optional[str] = None,
    project: Optional[str] = None,
    repo_path: Optional[str] = None,
):
    return await task_service.list(status=status, priority=priority, project=project, repo_path=repo_path)


@router.post("", status_code=201, response_model=Task)
async def create_task(data: TaskCreate):
    from services.project_service import restore_project
    await restore_project(data.project)
    return await task_service.create(data.model_dump())


@router.get("/today", response_model=list[Task])
async def tasks_today(project: Optional[str] = None):
    return await task_service.today(project=project)


@router.get("/open", response_model=list[Task])
async def tasks_open(project: Optional[str] = None):
    return await task_service.open_all(project=project)


@router.get("/upcoming", response_model=list[Task])
async def tasks_upcoming(project: Optional[str] = None):
    return await task_service.upcoming(project=project)


@router.get("/overdue", response_model=list[Task])
async def tasks_overdue(project: Optional[str] = None):
    return await task_service.overdue(project=project)


@router.get("/radar", response_model=list[Task])
async def tasks_radar(limit: int = 8, include_undated: bool = True):
    return await task_service.radar(limit=limit, include_undated=include_undated)


@router.get("/radar/settings")
async def get_radar_settings():
    return await task_service.get_radar_settings()


@router.post("/radar/settings")
async def save_radar_settings(body: RadarSettingsUpdate):
    fields = body.model_dump(exclude_unset=True)
    if "collapsed" in fields:
        fields["collapsed"] = 1 if fields["collapsed"] else 0
    return await task_service.save_radar_settings(**fields)


@router.get("/timeline")
async def get_timeline():
    """Today's available vs. planned work, per the Task Timeline view."""
    return await task_service.timeline()


@router.get("/rescue-day")
async def get_rescue_day():
    """A proposed (not applied) plan for an overloaded day. See /rescue-day/apply."""
    plan = await task_service.rescue_day()
    if plan["overloaded"]:
        from services.task_parser_service import task_parser_service
        plan["ai_note"] = await task_parser_service.explain_plan(plan)
    else:
        plan["ai_note"] = None
    return plan


@router.post("/rescue-day/apply")
async def apply_rescue_day(body: ApplyRescueBody):
    """Applies only the specific moves the user confirmed — never automatic."""
    return await task_service.apply_rescue(body.move)


@router.post("/parse")
async def parse_task_text(body: ParseBody):
    """Interprets free text into structured task fields. Does NOT create the
    task — the caller reviews/edits, then POSTs to /tasks normally."""
    from services.task_parser_service import task_parser_service
    interpreted, source = await task_parser_service.parse(body.text)
    return {"interpreted": interpreted, "source": source}


@router.get("/{task_id}", response_model=Task)
async def get_task(task_id: int):
    task = await task_service.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.patch("/{task_id}", response_model=Task)
async def update_task(task_id: int, patch: TaskUpdate):
    from services.project_service import restore_project
    await restore_project(patch.project)
    task = await task_service.update(task_id, patch.model_dump(exclude_unset=True))
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: int):
    await task_service.delete(task_id)


@router.post("/{task_id}/complete", response_model=Task)
async def complete_task(task_id: int):
    task = await task_service.complete(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/{task_id}/cancel", response_model=Task)
async def cancel_task(task_id: int):
    task = await task_service.cancel(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/{task_id}/snooze", response_model=Task)
async def snooze_task(task_id: int, body: SnoozeBody = SnoozeBody()):
    task = await task_service.snooze(task_id, body.minutes)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/{task_id}/start")
async def start_task(task_id: int):
    """Marks the task active and starts an appropriately-sized Focus session
    associated with it (estimated_minutes, falling back to the current
    Home/Office mode's default)."""
    from services.focus_service import focus_service
    from services.mode_service import mode_service
    from services.notification_service import notification_service

    task = await task_service.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task["blocked"]:
        raise HTTPException(status_code=409, detail="Task is blocked by incomplete dependencies")

    default = mode_service.status()["focus_default"]
    duration = task.get("estimated_minutes") or default["duration_min"]
    break_min = default["break_min"]

    await task_service.mark_active(task_id)
    focus_status = await focus_service.start(duration, break_min, notification_service.push, task_id=task_id)
    return {"task": await task_service.get(task_id), "focus": focus_status}


@router.post("/{task_id}/open-context")
async def open_task_context(task_id: int):
    try:
        return await task_service.open_context(task_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{task_id}/dependencies", response_model=Task)
async def add_dependency(task_id: int, body: DependencyBody):
    try:
        task = await task_service.add_dependency(task_id, body.depends_on_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.delete("/{task_id}/dependencies/{depends_on_id}", response_model=Task)
async def remove_dependency(task_id: int, depends_on_id: int):
    task = await task_service.remove_dependency(task_id, depends_on_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task
