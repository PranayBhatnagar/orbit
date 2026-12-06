import asyncio
import logging
import time
from typing import Any, Optional

import aiosqlite
from database import DB_PATH
from models.notification import NotificationAction, NotificationPayload, Priority

logger = logging.getLogger(__name__)


class ReminderService:
    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None

    def start(self, push: Any) -> None:
        self._task = asyncio.create_task(
            self._check_loop(push), name="reminder-checker"
        )

    def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def _check_loop(self, push: Any) -> None:
        while True:
            try:
                await self._fire_due(push)
            except Exception:
                logger.exception("Reminder check error")
            await asyncio.sleep(30)

    async def _fire_due(self, push: Any) -> None:
        now = time.time()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT * FROM reminders
                WHERE dismissed = 0
                  AND due_at <= :now
                  AND (snoozed_until IS NULL OR snoozed_until <= :now)
                """,
                {"now": now},
            )
            rows = await cursor.fetchall()

            for row in rows:
                await push(
                    NotificationPayload(
                        title=row["title"],
                        body=row["body"] or "",
                        priority=Priority(row["priority"]),
                        source="Reminder",
                        actions=[
                            NotificationAction(
                                label="Snooze 10m",
                                url=f"http://localhost:8765/reminders/{row['id']}/snooze",
                            ),
                            NotificationAction(
                                label="Dismiss",
                                url=f"http://localhost:8765/reminders/{row['id']}/dismiss",
                            ),
                        ],
                    )
                )

                if row["recurrence"] == "daily":
                    await db.execute(
                        "UPDATE reminders SET due_at = due_at + 86400 WHERE id = ?",
                        (row["id"],),
                    )
                elif row["recurrence"] == "weekly":
                    await db.execute(
                        "UPDATE reminders SET due_at = due_at + 604800 WHERE id = ?",
                        (row["id"],),
                    )
                else:
                    await db.execute(
                        "UPDATE reminders SET dismissed = 1 WHERE id = ?",
                        (row["id"],),
                    )

            await db.commit()


reminder_service = ReminderService()
