from typing import Optional
from pydantic import BaseModel


class FocusStart(BaseModel):
    duration_min: int = 25
    break_min: int = 5


class FocusStatus(BaseModel):
    active: bool
    session_id: Optional[int] = None
    state: Optional[str] = None            # 'running' | 'break' | 'done'
    duration_min: Optional[int] = None
    started_at: Optional[float] = None
    ends_at: Optional[float] = None
    seconds_remaining: Optional[int] = None
    suppresses: list[str] = []             # priority values suppressed right now
