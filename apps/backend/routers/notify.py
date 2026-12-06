from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from models.notification import NotificationPayload
from services.notification_service import notification_service

router = APIRouter()


@router.post("/notify", status_code=202)
async def post_notify(payload: NotificationPayload):
    """Accepts a notification from any integration and forwards it to Electron."""
    await notification_service.push(payload)
    return {"queued": True}


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    """Persistent WebSocket channel consumed by the Electron main process."""
    await notification_service.connect(ws)
    try:
        while True:
            # Keep connection alive; we don't expect messages from the client
            await ws.receive_text()
    except WebSocketDisconnect:
        notification_service.disconnect(ws)
