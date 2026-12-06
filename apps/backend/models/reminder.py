from typing import Optional
from pydantic import BaseModel
from models.notification import Priority


class ReminderCreate(BaseModel):
    title: str
    body: str = ""
    priority: Priority = Priority.medium
    due_at: float            # Unix timestamp
    recurrence: Optional[str] = None   # 'daily' | 'weekly' | None


class ReminderSnooze(BaseModel):
    minutes: int = 10


class Reminder(ReminderCreate):
    id: int
    snoozed_until: Optional[float] = None
    dismissed: bool = False
    created_at: float
