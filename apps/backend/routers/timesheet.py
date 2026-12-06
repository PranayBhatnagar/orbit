from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services import timesheet_service as T

router = APIRouter(prefix="/timesheet", tags=["timesheet"])


@router.get("/easy")
async def easy(since: Optional[str] = None, until: Optional[str] = None, preset: Optional[str] = None,
               summary: bool = False):
    """Timesheet drafted from your own commits on the Work projects you selected, spread across your working
    days (leaves excluded). Use `preset` (this_week, last_week, this_month, last_month) or since/until.
    `summary=true` returns only what the setup screen needs (projects, counts, a fingerprint) and builds no days;
    leave it off to generate the timesheet content."""
    try:
        if since and until:
            a, b = date.fromisoformat(since), date.fromisoformat(until)
        else:
            a, b = T.preset_range(preset or "this_week")
        return await T.easy_timesheet(a, b, summary=summary)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class SettingsPatch(BaseModel):
    excluded_projects: Optional[list[str]] = None
    workdays: Optional[list[int]] = None
    spread: Optional[str] = None


@router.get("/settings")
async def get_settings():
    return await T.get_settings()


@router.put("/settings")
async def put_settings(body: SettingsPatch):
    try:
        return await T.save_settings(body.model_dump(exclude_none=True))
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=str(e))


class LeaveIn(BaseModel):
    start_date: Optional[str] = None      # a range ...
    end_date: Optional[str] = None
    dates: Optional[list[str]] = None     # ... or a hand-picked list of days (calendar picker)
    kind: str = "annual"
    note: str = ""


@router.get("/leaves")
async def leaves():
    return await T.list_leaves()


@router.post("/leaves", status_code=201)
async def new_leave(body: LeaveIn):
    try:
        if body.dates is not None:
            return await T.add_leave_days(body.dates, body.kind, body.note)
        if not body.start_date:
            raise ValueError("Enter valid dates")
        return await T.add_leave(body.start_date, body.end_date, body.kind, body.note)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/leaves/{leave_id}")
async def remove_leave(leave_id: int):
    if not await T.delete_leave(leave_id):
        raise HTTPException(status_code=404, detail="Leave not found")
    return {"deleted": leave_id}
