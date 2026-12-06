from fastapi import APIRouter
from models.focus import FocusStart
from services.focus_service import focus_service
from services.notification_service import notification_service

router = APIRouter(prefix="/focus", tags=["focus"])


@router.post("/start")
async def start_focus(body: FocusStart = FocusStart()):
    return await focus_service.start(body.duration_min, body.break_min, notification_service.push)


@router.post("/stop")
async def stop_focus():
    return await focus_service.stop()


@router.get("/status")
async def focus_status():
    return focus_service.status()
