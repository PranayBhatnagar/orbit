"""
Fires a notification exactly once when an open task crosses into due_soon,
and once when it crosses into overdue. Never repeatedly on every poll.
Mirrors GitService's cooldown-dict pattern (services/git_service.py).
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from models.notification import NotificationAction, NotificationPayload, Priority

logger = logging.getLogger(__name__)

_POLL_INTERVAL = 30


class TaskNotifier:
    def __init__(self) -> None:
        self._task: Any = None
        self._notified: dict[str, str] = {}   # task_id -> last urgency notified for

    def start(self, push: Any) -> None:
        self._task = asyncio.create_task(self._loop(push), name="task-notifier")

    def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def _loop(self, push: Any) -> None:
        while True:
            try:
                await self._check(push)
            except Exception:
                logger.exception("Task notifier error")
            await asyncio.sleep(_POLL_INTERVAL)

    async def _check(self, push: Any) -> None:
        from services.task_service import task_service

        tasks = await task_service.radar(limit=50)
        seen_ids = {str(t["id"]) for t in tasks}
        # Forget tasks that are no longer open/dated (completed, cancelled, snoozed, deleted)
        # so a later re-creation of the same id can notify again.
        for stale_id in list(self._notified):
            if stale_id not in seen_ids:
                del self._notified[stale_id]

        for t in tasks:
            urgency = t["urgency"]
            if urgency not in ("due_soon", "overdue"):
                continue
            key = str(t["id"])
            if self._notified.get(key) == urgency:
                continue
            self._notified[key] = urgency

            base = f"http://localhost:8765/tasks/{t['id']}"
            if urgency == "due_soon":
                title = f"⚠️ Deadline approaching: {t['title']}"
                body = "Due in 15 minutes or less"
            else:
                title = f"⏰ Overdue: {t['title']}"
                body = "This task's deadline has passed"

            await push(
                NotificationPayload(
                    title=title,
                    body=body,
                    priority=Priority.high,
                    source="Tasks",
                    actions=[
                        NotificationAction(label="Start Focus", url=f"{base}/start"),
                        NotificationAction(label="Snooze 10m", url=f"{base}/snooze"),
                        NotificationAction(label="Done", url=f"{base}/complete"),
                    ],
                )
            )


task_notifier = TaskNotifier()
