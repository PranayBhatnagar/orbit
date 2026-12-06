import asyncio
from typing import Set

from fastapi import WebSocket
from models.notification import NotificationPayload


class NotificationService:
    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._queue: asyncio.Queue[NotificationPayload] = asyncio.Queue()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)
        while not self._queue.empty():
            payload = self._queue.get_nowait()
            await self._send(ws, payload)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    async def push(self, payload: NotificationPayload) -> None:
        # Focus-mode suppression. Imported lazily to avoid circular import at load time
        suppressed = False
        try:
            from services.focus_service import focus_service
            suppressed = focus_service.should_suppress(payload.priority)
        except Exception:
            pass

        # Record EVERY notification to history, including suppressed ones -
        # the log reflects what arrived, not just what was displayed.
        try:
            from history_store import history_store
            await history_store.record(
                title=payload.title,
                body=payload.body,
                priority=payload.priority.value,
                source=payload.source,
                suppressed=suppressed,
            )
        except Exception:
            pass

        if suppressed:
            return

        if not self._connections:
            self._queue.put_nowait(payload)
            return
        for ws in set(self._connections):
            await self._send(ws, payload)

    async def _send(self, ws: WebSocket, payload: NotificationPayload) -> None:
        try:
            await ws.send_text(payload.model_dump_json())
        except Exception:
            self.disconnect(ws)


notification_service = NotificationService()
