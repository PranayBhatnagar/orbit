"""Shared pieces for the Tools section (PR Reviewer, Meeting Notes, API Runner).

`require_orbit_origin` guards endpoints that read code, create tasks or make network requests.
Orbit has no login and its CORS policy allows any origin, so without this any website open in
your browser could call these endpoints. Requests are accepted only when:

- the Host header is a loopback name (blocks DNS-rebinding pages that pretend to be localhost), and
- the Origin header, if present, is a loopback origin (blocks other websites; curl and scripts
  send no Origin and are allowed, since they already run on your machine).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Optional
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)

_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def _host_name(value: str) -> str:
    try:
        return (urlsplit("//" + value).hostname or "").lower()
    except ValueError:
        return ""


def is_local_request(host: Optional[str], origin: Optional[str]) -> bool:
    if _host_name(host or "") not in _LOOPBACK:
        return False
    if origin is None:
        return True
    try:
        parts = urlsplit(origin)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and (parts.hostname or "").lower() in _LOOPBACK


async def require_orbit_origin(request: Request) -> None:
    if not is_local_request(request.headers.get("host"), request.headers.get("origin")):
        raise HTTPException(403, "This tool only accepts requests from Orbit itself.")


# ── AI ────────────────────────────────────────────────────────────────────────

class AiUnavailable(RuntimeError):
    pass


def ai_available() -> bool:
    from services.task_parser_service import task_parser_service as tp
    return tp.available()


async def ai_json(prompt: str, schema: dict, feature: str, timeout: float = 90.0,
                  model_env: str = "VERTEX_AI_MODEL") -> dict:
    """One structured Gemini call through the LLM gateway (so usage shows in Settings > AI usage)."""
    from services import llm_gateway
    from services.task_parser_service import task_parser_service as tp

    if not tp.available():
        raise AiUnavailable("AI is not configured. Set the Vertex AI variables in apps/backend/.env.")
    client = tp._get_client()
    if client is None:
        raise AiUnavailable("The Vertex AI client could not start. Check the credentials in apps/backend/.env.")
    model = os.environ.get(model_env) or os.environ.get("VERTEX_AI_MODEL", "gemini-2.5-flash")
    config = {"response_mime_type": "application/json", "response_schema": schema}
    loop = asyncio.get_running_loop()
    resp = await asyncio.wait_for(
        loop.run_in_executor(None, lambda: llm_gateway.generate(client, feature, model, prompt, config)),
        timeout=timeout,
    )
    try:
        return json.loads(resp.text)
    except (TypeError, ValueError) as e:
        raise RuntimeError("The AI returned something that was not valid JSON.") from e


def clean_text(s, limit: int = 4000) -> str:
    """Trim AI text and swap em dashes for commas (house style)."""
    return str(s or "").replace("—", ",").strip()[:limit]
