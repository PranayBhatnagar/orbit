"""
Upskill core — DB helpers, configuration, the XP ledger and streak maths.

Design rules enforced here (from the protocol, §3/§4/§13):
  • XP is only ever ADDED. There is no code path that deducts XP or revokes rank.
  • Every award carries a UNIQUE dedupe_key, so the same evidence/action can
    never pay twice (DB-level guarantee, not just app logic).
  • Passive activity (opening the app, browsing, ticking boxes) has no award path.
"""
from __future__ import annotations

import json
import time
from contextlib import asynccontextmanager
from datetime import date, timedelta
from typing import Any, Optional

import aiosqlite

import database
from services import upskill_content as C


class Err(Exception):
    """A user-facing validation/state error. The router maps it to an HTTP status."""
    def __init__(self, msg: str, status: int = 400) -> None:
        super().__init__(msg)
        self.msg, self.status = msg, status


# ── Time (patchable in tests) ────────────────────────────────────────────────

def today() -> date:
    return date.today()


def today_s() -> str:
    return today().isoformat()


def parse_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        raise Err(f"invalid date '{s}' (expected YYYY-MM-DD)")


def add_days(d: str | date, n: int) -> str:
    base = d if isinstance(d, date) else date.fromisoformat(d)
    return (base + timedelta(days=n)).isoformat()


# ── DB helpers ───────────────────────────────────────────────────────────────

@asynccontextmanager
async def conn():
    async with aiosqlite.connect(database.DB_PATH, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        try:
            yield db
            await db.commit()
        except Exception:
            await db.rollback()
            raise


async def rows(db, sql: str, args: tuple | list = ()) -> list[dict]:
    cur = await db.execute(sql, args)
    return [dict(r) for r in await cur.fetchall()]


async def row(db, sql: str, args: tuple | list = ()) -> Optional[dict]:
    cur = await db.execute(sql, args)
    r = await cur.fetchone()
    return dict(r) if r else None


async def val(db, sql: str, args: tuple | list = (), default: Any = None) -> Any:
    cur = await db.execute(sql, args)
    r = await cur.fetchone()
    return r[0] if r is not None and r[0] is not None else default


def jloads(s: Optional[str], default: Any) -> Any:
    try:
        return json.loads(s) if s else default
    except (TypeError, ValueError):
        return default


def need_text(value: Any, field: str, min_len: int = 1) -> str:
    v = (value or "").strip() if isinstance(value, str) else ""
    if len(v) < min_len:
        raise Err(f"'{field}' is required" + (f" (at least {min_len} characters)" if min_len > 1 else ""))
    return v


# ── Config ───────────────────────────────────────────────────────────────────

def default_config() -> dict:
    content = C.load_content()
    return {
        "start_date": None, "started_at": None, "goal": "",
        "study_minutes": dict(content["study_minutes"]),
        "day7_minutes": dict(C.DEFAULT_DAY7_MINUTES),
        "rank_thresholds": [r["xp"] for r in content["ranks"]],
        "min_focus_minutes": 15,       # a block shorter than this earns no focused-session XP
        "streak_min_minutes": 60,      # focused minutes that make a day count toward the streak
        "complete_min_pct": 50,        # % of planned minutes needed to mark a day Completed
        "max_rest_days_per_week": 1,
        "retake_gap_days": 2,
        "daily_caps": dict(C.DEFAULT_DAILY_CAPS),
    }


async def get_config(db) -> dict:
    cfg = default_config()
    stored = jloads(await val(db, "SELECT value FROM up_meta WHERE key='config'"), {})
    for k, v in stored.items():
        if isinstance(cfg.get(k), dict) and isinstance(v, dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    return cfg


async def save_config(db, cfg: dict) -> None:
    await db.execute("INSERT INTO up_meta(key,value) VALUES('config',?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(cfg),))


def validate_config_patch(patch: dict, current: dict) -> dict:
    """Validate + normalise a settings patch. Returns the new full config."""
    cfg = json.loads(json.dumps(current))
    for key in ("study_minutes", "day7_minutes"):
        if key in patch:
            if not isinstance(patch[key], dict):
                raise Err(f"{key} must be an object")
            for cat, m in patch[key].items():
                if cat not in cfg[key]:
                    raise Err(f"unknown {key} category '{cat}'")
                if not isinstance(m, int) or isinstance(m, bool) or not 0 <= m <= 480:
                    raise Err(f"{key}.{cat} must be an integer 0–480")
                cfg[key][cat] = m
    if "rank_thresholds" in patch:
        t = patch["rank_thresholds"]
        if (not isinstance(t, list) or len(t) != 20
                or not all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in t)):
            raise Err("rank_thresholds must be 20 non-negative integers")
        if t[0] != 0 or any(t[i] > t[i + 1] for i in range(19)):
            raise Err("rank_thresholds must start at 0 and never decrease")
        cfg["rank_thresholds"] = t
    for key, lo, hi in (("min_focus_minutes", 1, 240), ("streak_min_minutes", 1, 480),
                        ("complete_min_pct", 1, 100), ("max_rest_days_per_week", 0, 3),
                        ("retake_gap_days", 0, 30)):
        if key in patch:
            v = patch[key]
            if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
                raise Err(f"{key} must be an integer {lo}–{hi}")
            cfg[key] = v
    if "daily_caps" in patch:
        for k, v in patch["daily_caps"].items():
            if k not in cfg["daily_caps"] or not isinstance(v, int) or not 1 <= v <= 50:
                raise Err(f"invalid daily cap '{k}'")
            cfg["daily_caps"][k] = v
    if "goal" in patch:
        cfg["goal"] = (patch["goal"] or "").strip()[:500]
    return cfg


def planned_minutes(cfg: dict, is_review: bool) -> dict[str, int]:
    return dict(cfg["day7_minutes"] if is_review else cfg["study_minutes"])


# ── XP ledger ────────────────────────────────────────────────────────────────

async def award(db, activity: str, dedupe_key: str, *, track: Optional[str] = None,
                minutes: Optional[int] = None, evidence: str = "", notes: str = "",
                ref_type: Optional[str] = None, ref_id: Optional[int] = None,
                day_no: Optional[int] = None, on_date: Optional[str] = None,
                cfg: Optional[dict] = None) -> dict:
    """Append an XP event. Never raises for 'already paid' — returns awarded=False
    with a reason, so callers can still record the underlying activity."""
    xp = C.load_content()["xp"][activity]["xp"]
    on_date = on_date or today_s()
    cfg = cfg or await get_config(db)
    cap = cfg["daily_caps"].get(activity)
    if cap is not None:
        n = await val(db, "SELECT COUNT(*) FROM up_xp_events WHERE activity=? AND date=?", (activity, on_date), 0)
        if n >= cap:
            return {"awarded": False, "xp": 0, "reason": f"daily cap reached ({cap}/day for this activity)"}
    try:
        cur = await db.execute(
            "INSERT INTO up_xp_events(ts,date,activity,xp,track,minutes,evidence,notes,dedupe_key,ref_type,ref_id,day_no) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (time.time(), on_date, activity, xp, track, minutes, evidence[:1000], notes[:1000],
             dedupe_key, ref_type, ref_id, day_no))
    except aiosqlite.IntegrityError:
        return {"awarded": False, "xp": 0, "reason": "XP already awarded for this evidence"}
    return {"awarded": True, "xp": xp, "event_id": cur.lastrowid, "activity": activity}


async def xp_total(db) -> int:
    return await val(db, "SELECT COALESCE(SUM(xp),0) FROM up_xp_events", (), 0)


async def xp_on(db, on_date: str) -> int:
    return await val(db, "SELECT COALESCE(SUM(xp),0) FROM up_xp_events WHERE date=?", (on_date,), 0)


# ── Streaks (§1/§6: count focused study days; rest days bridge; no shaming) ───

def compute_streaks(qualifying: set[str], rest: set[str], today_d: date) -> dict:
    """A run is consecutive calendar days that each had focused minutes ≥ threshold.
    A declared rest day inside a run bridges it (adds nothing, breaks nothing).
    Today having no study yet never breaks the streak — only a fully elapsed
    gap day does. Best streak is permanent."""
    if not qualifying:
        return {"current": 0, "best": 0, "runs": [], "today_counted": False}
    d = min(date.fromisoformat(q) for q in qualifying)
    runs: list[dict] = []
    cur: Optional[dict] = None
    while d <= today_d:
        ds = d.isoformat()
        if ds in qualifying:
            if cur is None:
                cur = {"start": ds, "end": ds, "length": 0}
            cur["length"] += 1
            cur["end"] = ds
        elif ds in rest and cur is not None:
            cur["end"] = ds
        elif cur is not None and d != today_d:
            runs.append(cur)
            cur = None
        d += timedelta(days=1)
    if cur is not None:
        runs.append(cur)
    open_run = cur["length"] if cur is not None else 0
    return {"current": open_run, "best": max((r["length"] for r in runs), default=0),
            "runs": runs, "today_counted": today_d.isoformat() in qualifying}


async def streak_info(db, cfg: Optional[dict] = None) -> dict:
    cfg = cfg or await get_config(db)
    mins = await rows(db, "SELECT date, SUM(minutes) AS m FROM up_blocks GROUP BY date")
    qualifying = {r["date"] for r in mins if r["m"] >= cfg["streak_min_minutes"]}
    rest = {r["date"] for r in await rows(db, "SELECT date FROM up_rest_days")}
    info = compute_streaks(qualifying, rest, today())
    info["rest_days"] = sorted(rest)
    info["min_minutes"] = cfg["streak_min_minutes"]
    return info


# ── Misc ─────────────────────────────────────────────────────────────────────

def level_for(xp: int, thresholds: list[int], gates_passed: set[int]) -> int:
    """Highest level L such that for EVERY k ≤ L: gate k passed AND xp ≥ threshold k.
    Calendar progress is not an input — that is the point."""
    active = 0
    for lvl in range(1, 21):
        if lvl in gates_passed and xp >= thresholds[lvl - 1]:
            active = lvl
        else:
            break
    return active


def star_ready(s: dict) -> bool:
    return all(len((s.get(k) or "").strip()) >= 20 for k in ("situation", "task", "action", "result"))
