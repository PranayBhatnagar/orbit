import asyncio
import logging
import time
from typing import Any, Optional

import aiosqlite
from database import DB_PATH
from models.notification import Priority

logger = logging.getLogger(__name__)

# All priorities suppressed during an active focus session
_SUPPRESSED_DURING_FOCUS = {Priority.low, Priority.medium}


class FocusService:
    def __init__(self) -> None:
        self._active_id: Optional[int] = None
        self._state: str = "idle"          # idle | running | break
        self._ends_at: Optional[float] = None
        self._started_at: Optional[float] = None
        self._duration_min: Optional[int] = None
        self._break_min: int = 5
        self._task: Optional[asyncio.Task] = None
        self._task_id: Optional[int] = None   # associated Orbit task, if any

    @property
    def is_active(self) -> bool:
        return self._state in ("running", "break")

    def should_suppress(self, priority: Priority) -> bool:
        return self._state == "running" and priority in _SUPPRESSED_DURING_FOCUS

    def status(self) -> dict:
        remaining = (
            max(0, int(self._ends_at - time.time()))
            if self._ends_at is not None
            else None
        )
        return {
            "active": self.is_active,
            "session_id": self._active_id,
            "state": self._state,
            "duration_min": self._duration_min,
            "started_at": self._started_at,
            "ends_at": self._ends_at,
            "seconds_remaining": remaining,
            "task_id": self._task_id,
            "suppresses": [p.value for p in _SUPPRESSED_DURING_FOCUS]
            if self._state == "running"
            else [],
        }

    async def start(
        self, duration_min: int = 25, break_min: int = 5, push: Any = None, task_id: Optional[int] = None
    ) -> dict:
        if self.is_active:
            await self.stop()

        now = time.time()
        ends_at = now + duration_min * 60
        self._state = "running"
        self._started_at = now
        self._ends_at = ends_at
        self._duration_min = duration_min
        self._break_min = break_min
        self._task_id = task_id

        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute(
                "INSERT INTO focus_sessions (started_at, duration_min, break_min, state, ends_at, created_at) VALUES (?,?,?,'running',?,?)",
                (now, duration_min, break_min, ends_at, now),
            )
            self._active_id = cursor.lastrowid
            await db.commit()

        if push:
            self._task = asyncio.create_task(
                self._timer(push, duration_min, break_min, task_id), name="focus-timer"
            )

        return self.status()

    async def stop(self) -> dict:
        if self._task:
            self._task.cancel()
            self._task = None

        if self._active_id:
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "UPDATE focus_sessions SET state='cancelled', completed_at=? WHERE id=?",
                    (time.time(), self._active_id),
                )
                await db.commit()

        self._state = "idle"
        self._active_id = None
        self._ends_at = None
        self._started_at = None
        self._duration_min = None
        self._task_id = None
        return {"active": False, "state": "idle"}

    async def _timer(self, push: Any, duration_min: int, break_min: int, task_id: Optional[int] = None) -> None:
        from models.notification import NotificationAction, NotificationPayload

        try:
            await asyncio.sleep(duration_min * 60)

            # Session over → switch to break
            self._state = "break"
            self._ends_at = time.time() + break_min * 60

            if self._active_id:
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        "UPDATE focus_sessions SET state='break', ends_at=? WHERE id=?",
                        (self._ends_at, self._active_id),
                    )
                    await db.commit()

            actions = [
                NotificationAction(label="Start another", url="http://localhost:8765/focus/start"),
                NotificationAction(label="Done for now",  url="http://localhost:8765/focus/stop"),
            ]
            if task_id is not None:
                try:
                    from services.task_service import task_service
                    await task_service.add_actual_minutes(task_id, duration_min)
                except Exception:
                    logger.exception("focus: failed to record actual_minutes on task %s", task_id)
                actions.append(
                    NotificationAction(label="Mark Done", url=f"http://localhost:8765/tasks/{task_id}/complete")
                )

            await push(
                NotificationPayload(
                    title=f"Focus session complete ✓  ({duration_min}m)",
                    body=f"Time for a {break_min}-minute break.",
                    priority=Priority.high,
                    source="Focus",
                    actions=actions,
                )
            )

            await asyncio.sleep(break_min * 60)

            # Break over → idle
            self._state = "idle"
            if self._active_id:
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        "UPDATE focus_sessions SET state='done', completed_at=? WHERE id=?",
                        (time.time(), self._active_id),
                    )
                    await db.commit()
            self._active_id = None
            self._ends_at = None
            self._started_at = None
            self._duration_min = None
            self._task_id = None

        except asyncio.CancelledError:
            pass


focus_service = FocusService()
