"""LiteLLM gateway: tagging, proxy-first routing with direct fallback, and usage aggregation."""
from datetime import date, datetime, timezone

import asyncio

import httpx
import pytest

from services import llm_gateway as G
from services import llm_usage_service as U


class _Models:
    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, []

    def generate_content(self, **kw):
        self.calls.append(kw)
        if self.exc:
            raise self.exc
        return self.result


class _Client:
    def __init__(self, **kw):
        self.models = _Models(**kw)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    G.reset()
    for k in ("LITELLM_BASE_URL", "LITELLM_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    yield
    G.reset()


def _on(monkeypatch, proxy):
    monkeypatch.setenv("LITELLM_BASE_URL", "http://localhost:4000/")
    monkeypatch.setenv("LITELLM_API_KEY", "sk-test")
    monkeypatch.setattr(G, "_get_proxy_client", lambda: proxy)


def test_tag_config_adds_feature_header_and_keeps_the_rest():
    cfg = G.tag_config({"temperature": 0, "http_options": {"headers": {"a": "b"}}}, "voice")
    assert cfg["temperature"] == 0
    assert cfg["http_options"]["headers"] == {"a": "b", "x-litellm-tags": "feature:voice"}
    assert G.tag_config(None, "x")["http_options"]["headers"]["x-litellm-tags"] == "feature:x"


def test_disabled_goes_straight_to_vertex_untagged():
    direct = _Client(result="direct")
    assert G.generate(direct, "voice", "m", "hi", {"temperature": 0}) == "direct"
    assert direct.models.calls == [{"model": "m", "contents": "hi", "config": {"temperature": 0}}]
    assert G.base_url() == ""


def test_enabled_uses_proxy_with_tag(monkeypatch):
    proxy, direct = _Client(result="via-proxy"), _Client(result="direct")
    _on(monkeypatch, proxy)
    assert G.base_url() == "http://localhost:4000"
    assert G.generate(direct, "timesheet", "m", "hi", {"temperature": 0.2}) == "via-proxy"
    sent = proxy.models.calls[0]["config"]
    assert sent["http_options"]["headers"]["x-litellm-tags"] == "feature:timesheet" and sent["temperature"] == 0.2
    assert not direct.models.calls


def test_unreachable_proxy_falls_back_then_cools_down(monkeypatch):
    proxy, direct = _Client(exc=httpx.ConnectError("refused")), _Client(result="direct")
    _on(monkeypatch, proxy)
    assert G.generate(direct, "voice", "m", "hi") == "direct"
    assert G.generate(direct, "voice", "m", "hi") == "direct"
    assert len(proxy.models.calls) == 1            # second call skipped the dead proxy
    assert len(direct.models.calls) == 2


def test_wrapped_connection_error_counts_as_unreachable(monkeypatch):
    err = RuntimeError("wrapped")
    err.__cause__ = httpx.ConnectTimeout("slow")
    _on(monkeypatch, _Client(exc=err))
    assert G.generate(_Client(result="direct"), "voice", "m", "hi") == "direct"


def test_budget_or_auth_errors_are_not_bypassed(monkeypatch):
    _on(monkeypatch, _Client(exc=ValueError("Budget has been exceeded")))
    direct = _Client(result="direct")
    with pytest.raises(ValueError):
        G.generate(direct, "voice", "m", "hi")
    assert not direct.models.calls


def _row(day_iso, feature="voice", tokens=10, spend=0.001, failed=False, secs=2):
    start = datetime.fromisoformat(day_iso).replace(tzinfo=timezone.utc)
    return {"startTime": start.isoformat(), "endTime": start.replace(second=secs).isoformat(), "model": "gemini-2.5-flash",
            "total_tokens": tokens, "prompt_tokens": 4, "completion_tokens": tokens - 4, "spend": spend,
            "request_tags": ["User-Agent: x", f"feature:{feature}"] if feature else ["User-Agent: x"],
            "metadata": {"status": "failure" if failed else "success"}}


def test_summarise_splits_by_feature_day_and_errors():
    today = date(2026, 12, 6)
    rows = [_row("2026-12-06T12:00:00", "voice"), _row("2026-12-06T12:05:00", "timesheet", tokens=100, spend=0.01),
            _row("2026-12-05T12:00:00", "voice", failed=True), _row("2026-12-06T12:10:00", None),
            _row("2026-10-01T12:00:00", "voice")]                # outside the window
    out = U.summarise(rows, 7, today)
    assert out["totals"]["calls"] == 4 and out["totals"]["errors"] == 1
    assert out["today"]["calls"] == 3
    by = {f["feature"]: f for f in out["by_feature"]}
    assert by["voice"]["calls"] == 2 and by["voice"]["errors"] == 1 and by["voice"]["label"] == "Voice typing"
    assert by["other"]["calls"] == 1 and by["timesheet"]["tokens"] == 100
    assert out["by_feature"][0]["feature"] == "timesheet"       # most expensive first
    assert len(out["by_day"]) == 7 and out["by_day"][-1]["date"] == "2026-12-06"
    assert by["voice"]["avg_ms"] == 2000                         # failures excluded from latency


def test_summarise_empty():
    out = U.summarise([], 3, date(2026, 12, 6))
    assert out["totals"]["calls"] == 0 and out["by_feature"] == [] and len(out["by_day"]) == 3


def test_usage_reports_disabled_without_env():
    out = asyncio.run(U.usage(7))
    assert out["status"]["enabled"] is False and out["error"] is None


def test_usage_reports_offline_proxy(monkeypatch):
    monkeypatch.setenv("LITELLM_BASE_URL", "http://127.0.0.1:9")      # nothing listens here
    monkeypatch.setenv("LITELLM_API_KEY", "sk-test")
    out = asyncio.run(U.usage(7))
    assert out["status"]["enabled"] and not out["status"]["reachable"] and "not reachable" in out["error"]
