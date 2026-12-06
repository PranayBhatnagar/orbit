from enum import Enum
from pydantic import BaseModel


class Priority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class NotificationAction(BaseModel):
    label: str
    url: str | None = None   # POST endpoint called when clicked; None = just dismiss


class NotificationPayload(BaseModel):
    title: str
    body: str
    priority: Priority = Priority.medium
    source: str | None = None
    actions: list[NotificationAction] | None = None
