from enum import Enum
from typing import Optional

from pydantic import BaseModel

from models.notification import Priority


class TaskStatus(str, Enum):
    backlog = "backlog"
    active = "active"
    completed = "completed"
    cancelled = "cancelled"


class TaskCreate(BaseModel):
    title: str
    notes: str = ""
    priority: Priority = Priority.medium
    due_at: Optional[float] = None            # Unix timestamp
    estimated_minutes: Optional[int] = None
    recurrence: Optional[str] = None          # 'daily' | 'weekly' | None
    project: Optional[str] = None
    url: Optional[str] = None
    repo_path: Optional[str] = None
    branch: Optional[str] = None
    parent_task_id: Optional[int] = None
    tags: Optional[list[str]] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    notes: Optional[str] = None
    priority: Optional[Priority] = None
    due_at: Optional[float] = None
    estimated_minutes: Optional[int] = None
    actual_minutes: Optional[int] = None
    recurrence: Optional[str] = None
    project: Optional[str] = None
    url: Optional[str] = None
    repo_path: Optional[str] = None
    branch: Optional[str] = None
    parent_task_id: Optional[int] = None
    tags: Optional[list[str]] = None


class TaskDependency(BaseModel):
    id: int
    title: str
    status: TaskStatus


class Task(TaskCreate):
    id: int
    status: TaskStatus = TaskStatus.backlog
    actual_minutes: int = 0
    snoozed_until: Optional[float] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    created_at: float
    updated_at: float
    # Computed on every read — never persisted.
    urgency: Optional[str] = None   # 'due_soon' | 'overdue' | 'upcoming' | None
    blocked: bool = False
    blocked_by: list[TaskDependency] = []
