import random
from fastapi import APIRouter
from models.notification import NotificationPayload, Priority
from services.notification_service import notification_service

router = APIRouter(prefix="/dev", tags=["dev"])

_SAMPLES: dict[str, list[NotificationPayload]] = {
    "high": [
        NotificationPayload(title="Meeting in 15 mins", body="Slide Review with Jordan", priority=Priority.high),
        NotificationPayload(title="Action Required", body="PR is blocked on your review", priority=Priority.high),
        NotificationPayload(title="P0 Alert", body="API latency spike detected in prod", priority=Priority.high),
    ],
    "medium": [
        NotificationPayload(title="PR Review Requested", body="vigilant-platform / main", priority=Priority.medium),
        NotificationPayload(title="Build Complete", body="deploy/production succeeded ✓", priority=Priority.medium),
        NotificationPayload(title="New Comment", body="@priya left a comment on your PR", priority=Priority.medium),
    ],
    "low": [
        NotificationPayload(title="Reminder", body="Stand up and stretch", priority=Priority.low),
        NotificationPayload(title="Daily Digest", body="3 items need your attention this week", priority=Priority.low),
        NotificationPayload(title="Tip", body="Try /focus mode for deep work sessions", priority=Priority.low),
    ],
}


@router.post("/notify/high", summary="Send a random high-priority notification")
async def send_high():
    payload = random.choice(_SAMPLES["high"])
    await notification_service.push(payload)
    return {"sent": payload.model_dump()}


@router.post("/notify/medium", summary="Send a random medium-priority notification")
async def send_medium():
    payload = random.choice(_SAMPLES["medium"])
    await notification_service.push(payload)
    return {"sent": payload.model_dump()}


@router.post("/notify/low", summary="Send a random low-priority notification")
async def send_low():
    payload = random.choice(_SAMPLES["low"])
    await notification_service.push(payload)
    return {"sent": payload.model_dump()}


@router.post("/notify/burst", summary="Send 5 mixed notifications to test queue behavior")
async def send_burst():
    burst = [
        NotificationPayload(title="Standup in 5 mins", body="Daily standup starting soon", priority=Priority.high),
        NotificationPayload(title="PR Merged", body="feature/dark-mode → main", priority=Priority.medium),
        NotificationPayload(title="Reminder", body="Drink water", priority=Priority.low),
        NotificationPayload(title="Build Failed", body="ci/test: 2 errors on feature/auth", priority=Priority.high),
        NotificationPayload(title="New Message", body="Priya: Can you take a quick look?", priority=Priority.medium),
    ]
    for payload in burst:
        await notification_service.push(payload)
    return {"sent": len(burst), "order": [p.model_dump() for p in burst]}
