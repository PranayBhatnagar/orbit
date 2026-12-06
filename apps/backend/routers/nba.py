import aiosqlite
from fastapi import APIRouter

from database import DB_PATH
from services.nba_service import get_suggestions

router = APIRouter(prefix="/nba", tags=["nba"])


@router.get("/suggestions")
async def suggestions():
    return await get_suggestions()


@router.post("/events/{event_id}/resolve", status_code=200)
async def resolve_event(event_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE nba_events SET resolved=1 WHERE id=?", (event_id,))
        await db.commit()
    return {"resolved": True}
