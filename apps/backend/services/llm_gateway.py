"""Routes Orbit's Gemini calls through the LiteLLM proxy so every call is counted.

Set LITELLM_BASE_URL and LITELLM_API_KEY to turn it on. The proxy forwards to Vertex AI with its own
credentials and records tokens, cost, latency and the feature tag. If the proxy cannot be reached, calls go to
Vertex AI directly (a short cooldown avoids retrying a dead proxy on every call). Budget and auth errors from
the proxy are NOT bypassed, so a spending cap actually caps.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Optional

logger = logging.getLogger(__name__)

_COOLDOWN_S = 30.0
_down_until = 0.0
_proxy_client = None
_proxy_key = None


def base_url() -> str:
    return (os.environ.get("LITELLM_BASE_URL") or "").strip().rstrip("/")


def enabled() -> bool:
    return bool(base_url() and os.environ.get("LITELLM_API_KEY"))


def _static_credentials():
    """The proxy holds the real Google credentials; the SDK only needs something that never tries to refresh."""
    from google.auth.credentials import Credentials

    class _Static(Credentials):
        def __init__(self):
            super().__init__()
            self.token = "litellm-proxy"

        @property
        def expired(self):
            return False

        @property
        def valid(self):
            return True

        def refresh(self, request):
            return None

    return _Static()


def _get_proxy_client():
    global _proxy_client, _proxy_key
    key = os.environ.get("LITELLM_API_KEY", "")
    if _proxy_client is None or _proxy_key != (base_url(), key):
        from google import genai
        from google.genai import types
        _proxy_client = genai.Client(
            vertexai=True,
            project=os.environ["GOOGLE_CLOUD_PROJECT"],
            location=os.environ["GOOGLE_CLOUD_LOCATION"],
            credentials=_static_credentials(),
            http_options=types.HttpOptions(base_url=f"{base_url()}/vertex_ai",
                                           headers={"x-litellm-api-key": f"Bearer {key}"}),
        )
        _proxy_key = (base_url(), key)
    return _proxy_client


def tag_config(config: Optional[dict], feature: str) -> dict:
    """Adds the per-request header the proxy turns into a tag, so usage can be split by Orbit feature."""
    cfg = dict(config or {})
    http = dict(cfg.get("http_options") or {})
    headers = dict(http.get("headers") or {})
    headers["x-litellm-tags"] = f"feature:{feature}"
    http["headers"] = headers
    cfg["http_options"] = http
    return cfg


def _is_unreachable(exc: BaseException) -> bool:
    import httpx
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.RemoteProtocolError, ConnectionError)):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def generate(direct_client: Any, feature: str, model: str, contents: Any, config: Optional[dict] = None):
    """Blocking generate_content. Runs through the proxy when it is configured and reachable."""
    global _down_until
    if enabled() and time.monotonic() >= _down_until:
        try:
            return _get_proxy_client().models.generate_content(
                model=model, contents=contents, config=tag_config(config, feature))
        except Exception as exc:
            if not _is_unreachable(exc):
                raise
            _down_until = time.monotonic() + _COOLDOWN_S
            logger.warning("llm_gateway: LiteLLM proxy unreachable, calling Vertex AI directly for %ss", int(_COOLDOWN_S))
    if config:
        return direct_client.models.generate_content(model=model, contents=contents, config=config)
    return direct_client.models.generate_content(model=model, contents=contents)


def reset() -> None:
    """For tests."""
    global _down_until, _proxy_client, _proxy_key
    _down_until, _proxy_client, _proxy_key = 0.0, None, None
