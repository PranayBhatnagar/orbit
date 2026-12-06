"""
Voice typing fallback: turns a short recording into text with the same Vertex AI model Orbit already uses.

Browsers that have a working speech service (Chrome) transcribe on their own and never call this. The Orbit desktop
app is built on Electron, whose speech API has no service behind it (it fails with a "network" error), so it records
audio and sends it here instead.

Privacy: the audio is held in memory for the single request and sent to the configured Vertex AI model; it is never
written to disk, logged or stored.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Optional

logger = logging.getLogger(__name__)

MAX_BYTES = 8 * 1024 * 1024        # ~ several minutes of opus; dictation is a sentence or two
MIN_BYTES = 600                    # smaller than this cannot hold speech
ALLOWED = {
    "audio/webm": "audio/webm", "audio/ogg": "audio/ogg", "audio/opus": "audio/opus", "audio/mp4": "audio/mp4",
    "audio/mpeg": "audio/mpeg", "audio/mp3": "audio/mpeg", "audio/wav": "audio/wav", "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav", "audio/aac": "audio/aac", "audio/flac": "audio/flac",
}


class VoiceError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def normalise_mime(content_type: Optional[str]) -> str:
    base = (content_type or "").split(";")[0].strip().lower()
    if base not in ALLOWED:
        raise VoiceError("Unsupported audio format", 415)
    return ALLOWED[base]


def clean_transcript(text: str) -> str:
    """Model output -> the words that should land in the box."""
    t = " ".join(str(text or "").split())
    t = re.sub(r"^(transcript|transcription)\s*:\s*", "", t, flags=re.I)
    t = re.sub(r"\s*\u2014\s*", ", ", t)                      # Orbit never shows em dashes
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1].strip()
    if re.fullmatch(r"[\[(<*]?\s*(no speech|silence|inaudible|no audio)[^\w]*", t, flags=re.I):
        return ""
    return t[:2000]


async def _call_model(audio: bytes, mime: str, language: Optional[str]) -> str:
    """The one Vertex AI call. Isolated so tests can replace it."""
    from google.genai import types
    from services.task_parser_service import task_parser_service as tp

    client = tp._get_client()
    if client is None:
        raise VoiceError("Voice typing needs the AI service, which is not available", 503)
    hint = f" The speaker is most likely using the language with code '{language}'." if language else ""
    prompt = ("Transcribe this audio exactly as spoken, as plain text. Add normal punctuation. Output ONLY the "
              "transcript: no quotes, no labels, no commentary. If there is no speech, output nothing." + hint)
    model = os.environ.get("VERTEX_AI_MODEL", "gemini-2.5-flash")
    loop = asyncio.get_event_loop()
    from services import llm_gateway
    resp = await asyncio.wait_for(loop.run_in_executor(None, lambda: llm_gateway.generate(
        client, "voice", model, [types.Part.from_bytes(data=audio, mime_type=mime), prompt], {"temperature": 0})), timeout=45)
    return resp.text or ""


async def transcribe(audio: bytes, content_type: Optional[str], language: Optional[str] = None) -> str:
    from services.task_parser_service import task_parser_service as tp

    mime = normalise_mime(content_type)
    if len(audio) > MAX_BYTES:
        raise VoiceError("That recording is too long. Keep it under a few minutes.", 413)
    if len(audio) < MIN_BYTES:
        raise VoiceError("No audio was received", 400)
    if not tp.available():
        raise VoiceError("Voice typing needs the AI service. Set up Vertex AI in the backend .env file.", 503)
    try:
        return clean_transcript(await _call_model(audio, mime, (language or "").strip()[:12] or None))
    except VoiceError:
        raise
    except Exception:
        logger.exception("voice: transcription failed")      # the audio itself is never logged
        raise VoiceError("Could not transcribe that. Please try again.", 502)
