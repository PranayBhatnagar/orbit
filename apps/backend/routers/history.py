from typing import Optional

from fastapi import APIRouter, Query

from history_store import history_store

router = APIRouter(prefix="/history", tags=["history"])


@router.get("")
async def list_history(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    source: Optional[str] = None,
    priority: Optional[str] = None,
    search: Optional[str] = None,
):
    """Return notification history, newest first, with optional filters."""
    return {
        "available": history_store.available,
        "items": await history_store.list(
            limit=limit, offset=offset,
            source=source, priority=priority, search=search,
        ),
    }


@router.get("/stats")
async def history_stats():
    """Aggregate counts: total, today, by priority, top sources."""
    return await history_store.stats()


@router.delete("")
async def clear_history():
    """Delete all stored notification history."""
    cleared = await history_store.clear()
    return {"cleared": cleared}
