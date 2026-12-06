from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from services.player_service import player_service

router = APIRouter(prefix="/player", tags=["player"])


class PlayerSettings(BaseModel):
    url:    Optional[str] = None
    volume: Optional[int] = None   # 0–100
    muted:  Optional[bool] = None
    width:  Optional[int] = None
    height: Optional[int] = None
    pos_x:  Optional[int] = None
    pos_y:  Optional[int] = None
    on_top: Optional[bool] = None


class EnableBody(BaseModel):
    enabled: bool


class HostWindowBody(BaseModel):
    wid: Optional[int] = None


@router.get("/status")
async def status():
    return await player_service.status()


@router.post("/settings")
async def update_settings(body: PlayerSettings):
    return await player_service.update(body.model_dump(exclude_none=True))


@router.post("/start")
async def start():
    return await player_service.enable(True)


@router.post("/stop")
async def stop():
    return await player_service.enable(False)


@router.post("/toggle")
async def toggle(body: EnableBody):
    return await player_service.enable(body.enabled)


@router.post("/restart")
async def restart():
    return await player_service.restart()


@router.post("/host-window")
async def set_host_window(body: HostWindowBody):
    """Orbit's Electron shell calls this once it has a window ready to embed
    the player into (or with wid=null when it's shutting down): see
    PlayerService._wid. Re-attaches immediately if the player is already
    running, so it doesn't matter which of Electron or the backend's own
    auto-start won the race on boot."""
    player_service.set_host_window(body.wid)
    if player_service.is_running():
        return await player_service.restart()
    if body.wid is not None:
        return await player_service.start()
    return await player_service.status()
