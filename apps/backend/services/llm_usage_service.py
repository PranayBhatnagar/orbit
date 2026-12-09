"""Reads AI usage from the LiteLLM proxy and summarises it for the Settings > AI usage pane."""
from __future__ import annotations

import os
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

import httpx

from services import llm_gateway

_TIMEOUT = 8.0
FEATURE_LABELS = {
    "task-parser": "Task parsing",
    "rescue-plan": "Rescue my day",
    "project-autofill": "Project auto-fill",
    "timesheet": "Timesheet content",
    "voice": "Voice typing",
    "pr-review": "PR reviewer",
    "meeting-notes": "Meeting notes",
    "other": "Other",
}


def _viewer_key() -> str:
    return os.environ.get("LITELLM_VIEWER_KEY") or os.environ.get("LITELLM_API_KEY") or ""


def _feature_of(row: dict) -> str:
    for t in row.get("request_tags") or []:
        if isinstance(t, str) and t.startswith("feature:"):
            return t[len("feature:"):] or "other"
    return "other"


def _local_day(iso: Optional[str]) -> Optional[date]:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().date()


def _latency_ms(row: dict) -> Optional[float]:
    try:
        a = datetime.fromisoformat(str(row["startTime"]).replace("Z", "+00:00"))
        b = datetime.fromisoformat(str(row["endTime"]).replace("Z", "+00:00"))
        return max(0.0, (b - a).total_seconds() * 1000)
    except Exception:
        return None


def _failed(row: dict) -> bool:
    return ((row.get("metadata") or {}).get("status") or "success") == "failure"


def summarise(rows: list[dict], days: int, today: Optional[date] = None) -> dict[str, Any]:
    """Pure aggregation, kept apart from the network so it can be tested."""
    today = today or date.today()
    first = today - timedelta(days=days - 1)
    by_day: dict[date, dict] = {first + timedelta(days=i): {"calls": 0, "tokens": 0, "cost": 0.0} for i in range(days)}
    feats: dict[str, dict] = defaultdict(lambda: {"calls": 0, "tokens": 0, "cost": 0.0, "errors": 0, "lat": []})
    models: dict[str, dict] = defaultdict(lambda: {"calls": 0, "tokens": 0, "cost": 0.0})
    tot = {"calls": 0, "tokens": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost": 0.0, "errors": 0}
    lats: list[float] = []
    today_t = {"calls": 0, "tokens": 0, "cost": 0.0}

    for r in rows:
        d = _local_day(r.get("startTime"))
        if d is None or d < first or d > today:
            continue
        toks = int(r.get("total_tokens") or 0)
        cost = float(r.get("spend") or 0.0)
        failed = _failed(r)
        f = feats[_feature_of(r)]
        m = models[r.get("model") or "unknown"]
        for bucket in (by_day[d], f, m, tot):
            bucket["calls"] += 1
            bucket["tokens"] += toks
            bucket["cost"] += cost
        tot["prompt_tokens"] += int(r.get("prompt_tokens") or 0)
        tot["completion_tokens"] += int(r.get("completion_tokens") or 0)
        if failed:
            f["errors"] += 1
            tot["errors"] += 1
        lat = _latency_ms(r)
        if lat is not None and not failed:
            f["lat"].append(lat)
            lats.append(lat)
        if d == today:
            today_t["calls"] += 1
            today_t["tokens"] += toks
            today_t["cost"] += cost

    def _avg(xs): return round(sum(xs) / len(xs)) if xs else None

    features = sorted(
        ({"feature": k, "label": FEATURE_LABELS.get(k, k.replace("-", " ").capitalize()), "calls": v["calls"],
          "tokens": v["tokens"], "cost": round(v["cost"], 6), "errors": v["errors"], "avg_ms": _avg(v["lat"])}
         for k, v in feats.items()), key=lambda x: (-x["cost"], -x["calls"]))
    return {
        "days": days,
        "totals": {**tot, "cost": round(tot["cost"], 6), "avg_ms": _avg(lats)},
        "today": {**today_t, "cost": round(today_t["cost"], 6)},
        "by_day": [{"date": d.isoformat(), **{**v, "cost": round(v["cost"], 6)}} for d, v in sorted(by_day.items())],
        "by_feature": features,
        "by_model": sorted(({"model": k, **{**v, "cost": round(v["cost"], 6)}} for k, v in models.items()), key=lambda x: -x["calls"]),
    }


async def status() -> dict[str, Any]:
    if not llm_gateway.enabled():
        return {"enabled": False, "reachable": False, "base_url": llm_gateway.base_url() or None}
    reachable = False
    try:
        async with httpx.AsyncClient(timeout=3.0) as c:
            reachable = (await c.get(f"{llm_gateway.base_url()}/health/liveliness")).status_code == 200
    except Exception:
        reachable = False
    return {"enabled": True, "reachable": reachable, "base_url": llm_gateway.base_url(),
            "dashboard_url": f"{llm_gateway.base_url()}/ui"}


async def _key_budget(client: httpx.AsyncClient) -> Optional[dict]:
    key = os.environ.get("LITELLM_API_KEY", "")
    try:
        r = await client.get(f"{llm_gateway.base_url()}/key/info", headers={"Authorization": f"Bearer {key}"})
        if r.status_code != 200:
            return None
        info = (r.json() or {}).get("info") or {}
        return {"spend": round(float(info.get("spend") or 0), 6), "max_budget": info.get("max_budget"),
                "budget_duration": info.get("budget_duration"), "budget_reset_at": info.get("budget_reset_at")}
    except Exception:
        return None


async def usage(days: int = 30, today: Optional[date] = None) -> dict[str, Any]:
    days = max(1, min(int(days), 90))
    st = await status()
    if not st["enabled"]:
        return {"status": st, "error": None}
    if not st["reachable"]:
        return {"status": st, "error": "The LiteLLM proxy is not reachable. Orbit is calling Vertex AI directly until it is back."}
    today = today or date.today()
    start = (today - timedelta(days=days)).isoformat()          # one day of slack for timezone offsets
    end = (today + timedelta(days=2)).isoformat()
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as c:
            r = await c.get(f"{llm_gateway.base_url()}/spend/logs", params={"start_date": start, "end_date": end, "summarize": "false"},
                            headers={"Authorization": f"Bearer {_viewer_key()}"})
            if r.status_code != 200:
                msg = "The proxy refused the usage request. Check LITELLM_VIEWER_KEY." if r.status_code in (401, 403) else f"The proxy answered {r.status_code}."
                return {"status": st, "error": msg}
            rows = r.json()
            budget = await _key_budget(c)
    except Exception as exc:
        return {"status": st, "error": f"Could not read usage from the proxy ({type(exc).__name__})."}
    out = summarise(rows if isinstance(rows, list) else [], days, today)
    out.update(status=st, error=None, budget=budget)
    return out
