import time
from typing import Optional

import aiosqlite
from fastapi import APIRouter, HTTPException

from database import DB_PATH
from models.reminder import Reminder, ReminderCreate, ReminderSnooze

router = APIRouter(prefix="/reminders", tags=["reminders"])


def _row_to_dict(row) -> dict:
    return {
        "id":            row["id"],
        "title":         row["title"],
        "body":          row["body"],
        "priority":      row["priority"],
        "due_at":        row["due_at"],
        "recurrence":    row["recurrence"],
        "snoozed_until": row["snoozed_until"],
        "dismissed":     bool(row["dismissed"]),
        "created_at":    row["created_at"],
    }


@router.post("", status_code=201, response_model=Reminder)
async def create_reminder(data: ReminderCreate):
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "INSERT INTO reminders (title, body, priority, due_at, recurrence, created_at) VALUES (?,?,?,?,?,?)",
            (data.title, data.body, data.priority.value, data.due_at, data.recurrence, now),
        )
        rid = cursor.lastrowid
        await db.commit()
        cursor = await db.execute("SELECT * FROM reminders WHERE id=?", (rid,))
        row = await cursor.fetchone()
    return _row_to_dict(row)


@router.get("", response_model=list[Reminder])
async def list_reminders(include_dismissed: bool = False):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if include_dismissed:
            cursor = await db.execute("SELECT * FROM reminders ORDER BY due_at ASC")
        else:
            cursor = await db.execute(
                "SELECT * FROM reminders WHERE dismissed=0 ORDER BY due_at ASC"
            )
        rows = await cursor.fetchall()
    return [_row_to_dict(r) for r in rows]


@router.delete("/{rid}", status_code=204)
async def delete_reminder(rid: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM reminders WHERE id=?", (rid,))
        await db.commit()


@router.post("/{rid}/snooze", response_model=Reminder)
async def snooze_reminder(rid: int, body: ReminderSnooze = ReminderSnooze()):
    snoozed_until = time.time() + body.minutes * 60
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute(
            "UPDATE reminders SET snoozed_until=? WHERE id=?", (snoozed_until, rid)
        )
        await db.commit()
        cursor = await db.execute("SELECT * FROM reminders WHERE id=?", (rid,))
        row = await cursor.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return _row_to_dict(row)


@router.post("/{rid}/dismiss", status_code=200)
async def dismiss_reminder(rid: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE reminders SET dismissed=1 WHERE id=?", (rid,))
        await db.commit()
    return {"dismissed": True}
