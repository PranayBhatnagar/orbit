from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from services import voice_service as V

router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/transcribe")
async def transcribe(request: Request, lang: Optional[str] = None):
    """Speech to text for the browsers and the desktop app that cannot do it themselves.
    Send the raw recording as the request body with its audio Content-Type (e.g. audio/webm)."""
    try:
        audio = await request.body()
        return {"text": await V.transcribe(audio, request.headers.get("content-type"), lang), "engine": "vertex_ai"}
    except V.VoiceError as e:
        raise HTTPException(status_code=e.status, detail=str(e))
