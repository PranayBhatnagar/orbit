from fastapi import APIRouter

from services import llm_usage_service as U

router = APIRouter(prefix="/llm", tags=["llm"])


@router.get("/status")
async def status():
    return await U.status()


@router.get("/usage")
async def usage(days: int = 30):
    return await U.usage(days)
