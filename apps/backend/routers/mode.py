from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.mode_service import mode_service

router = APIRouter(prefix="/mode", tags=["mode"])


class ModePref(BaseModel):
    pref: str   # auto | office | home


@router.get("")
async def get_mode():
    return mode_service.status()


@router.post("")
async def set_mode(body: ModePref):
    try:
        return await mode_service.set_pref(body.pref)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
