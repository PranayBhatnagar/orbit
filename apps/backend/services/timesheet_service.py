"""
Easy Timesheet: fills a timesheet from your own git commits across the Work projects you pick.

Which commits count as "my work":
  - projects filed under Work (project_service: kind == 'work') that you have not switched off here,
  - that have a git repo (watched, or a linked folder that is a git repository), on ANY host
    (GitHub, Azure DevOps, GitLab, ...),
  - commits authored by YOU (the repo's configured git identity), merges excluded, all branches.

How the timesheet is filled (nothing is estimated and no hours are produced):
  - Working days = the days in the range that fall on your working weekdays (Mon-Fri by default), are not
    in the future, and are not on leave.
  - "spread" mode (default): each project's commits, in the order they were made, are spread EVENLY across
    those working days. Where a commit was actually made does not matter, so work done on a leave day or a
    weekend lands on a working day instead.
  - "actual" mode: commits stay on the day they were made, except those made on a non-working day, which
    move to the nearest working day.
Every item keeps its original commit date so the person can always see what was moved.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import time
from bisect import bisect_left
from datetime import date, datetime, timedelta
from typing import Optional

import aiosqlite

from services.git_service import _git, _is_repo

logger = logging.getLogger(__name__)

LEAVE_KINDS = ("annual", "sick", "holiday", "other")
SPREAD_MODES = ("even", "actual")
DEFAULT_WORKDAYS = [1, 2, 3, 4, 5]


# ── remotes ───────────────────────────────────────────────────────────────────

def classify_remote(url: str) -> tuple[str, str]:
    """(key, label) for a remote URL."""
    u = (url or "").lower()
    if not u:
        return "none", "No remote"
    if "github.com" in u:
        return "github", "GitHub"
    if "dev.azure.com" in u or "visualstudio.com" in u:
        return "azure", "Azure DevOps"
    if "gitlab" in u:
        return "gitlab", "GitLab"
    if "bitbucket" in u:
        return "bitbucket", "Bitbucket"
    return "other", "Other host"


def _remote(path: str) -> str:
    code, out = _git(path, "remote")
    names = out.split() if code == 0 else []
    if not names:
        return ""
    name = "origin" if "origin" in names else names[0]
    code, url = _git(path, "remote", "get-url", name)
    # never surface embedded credentials
    return re.sub(r"(https?://)[^@/]+@", r"\1", url) if code == 0 else ""


# ── my commits ────────────────────────────────────────────────────────────────

def _identity(path: str) -> tuple[str, str]:
    return _git(path, "config", "user.name")[1], _git(path, "config", "user.email")[1]


def _my_commits(path: str, since: date, until: date) -> list[dict]:
    """My non-merge commits whose AUTHOR date falls in [since, until] (local days).

    The date filter is applied here, not with `git log --since`: git stops walking at the first commit older
    than the cutoff, which silently drops commits in rebased or cherry-picked histories. The author date
    (%at) is also the day the work was done, whereas the committer date changes on every rebase."""
    name, email = _identity(path)
    who = email or name
    if not who:
        return []
    code, out = _git(
        path, "log", "--all", "--no-merges", "--use-mailmap", f"--author={who}",
        "--format=%H\x1f%at\x1f%s", timeout=40,
    )
    if code != 0 or not out:
        return []
    seen, commits = set(), []
    for line in out.splitlines():
        parts = line.split("\x1f", 2)
        if len(parts) != 3 or parts[0] in seen or not parts[1].isdigit():
            continue
        ts = int(parts[1])
        if not (since <= datetime.fromtimestamp(ts).date() <= until):
            continue
        seen.add(parts[0])
        commits.append({"hash": parts[0][:7], "full": parts[0], "ts": ts, "subject": parts[2].strip()})
    commits.sort(key=lambda c: c["ts"])
    return commits


# ── the pure scheduling logic (no I/O, easy to test) ──────────────────────────

def working_days(since: date, until: date, workdays: list[int], leave_days: set[date], today: date) -> list[date]:
    """Days in [since, min(until, today)] on a working weekday and not on leave, oldest first."""
    last = min(until, today)
    out, d = [], since
    while d <= last:
        if d.isoweekday() in workdays and d not in leave_days:
            out.append(d)
        d += timedelta(days=1)
    return out


def spread_evenly(items: list, n_days: int) -> list[list]:
    """Spread `items` (already in order) across `n_days` days as evenly as possible.

    Item j goes to day floor((j + 0.5) * n_days / n_items): with at least as many items as days every day
    gets a share (sizes differ by at most one); with fewer items than days they land on evenly spaced days."""
    slots: list[list] = [[] for _ in range(n_days)]
    n = len(items)
    if n_days <= 0 or n == 0:
        return slots
    for j, item in enumerate(items):
        slots[min(n_days - 1, int((j + 0.5) * n_days / n))].append(item)
    return slots


def nearest_working_day(d: date, days: list[date]) -> Optional[date]:
    """The working day on or after `d` (else the last one before it)."""
    if not days:
        return None
    i = bisect_left(days, d)
    return days[i] if i < len(days) else days[-1]


def build_days(commits_by_project: dict[str, list[dict]], since: date, until: date, workdays: list[int],
               leaves: dict[date, dict], today: date, mode: str = "even") -> dict:
    """Turn commits into a per-day timesheet.

    commits_by_project: project -> commits [{hash, ts, subject}] oldest first.
    leaves: day -> {"kind", "note"}.  Returns {"days": [...], "totals": {...}, "unassigned": int}."""
    wdays = working_days(since, until, workdays, set(leaves), today)
    per_day: dict[date, dict[str, list[dict]]] = {d: {} for d in wdays}
    unassigned = 0

    def item(c, assigned: date):
        original = datetime.fromtimestamp(c["ts"]).date()
        return {"hash": c["hash"], "time": datetime.fromtimestamp(c["ts"]).strftime("%H:%M"), "subject": c["subject"],
                "date": original.isoformat(), "moved": original != assigned}

    for proj, commits in commits_by_project.items():
        if not wdays:
            unassigned += len(commits)
            continue
        if mode == "actual":
            for c in commits:
                target = nearest_working_day(datetime.fromtimestamp(c["ts"]).date(), wdays)
                per_day[target].setdefault(proj, []).append(item(c, target))
        else:
            for d, share in zip(wdays, spread_evenly(commits, len(wdays))):
                if share:
                    per_day[d].setdefault(proj, []).extend(item(c, d) for c in share)

    out_days, last = [], min(until, today)
    d = since
    while d <= last:
        if d in per_day:
            entries = []
            for proj in sorted(per_day[d]):
                items = per_day[d][proj]
                subjects, seen = [], set()
                for it in items:
                    key = it["subject"].lower()
                    if key not in seen:
                        seen.add(key)
                        subjects.append(it["subject"])
                entries.append({"project": proj, "commits": items, "summary": subjects})
            out_days.append({"date": d.isoformat(), "weekday": d.strftime("%A"), "kind": "work", "entries": entries})
        elif d in leaves and d.isoweekday() in workdays:
            lv = leaves[d]
            out_days.append({"date": d.isoformat(), "weekday": d.strftime("%A"), "kind": "leave",
                             "leave": {"kind": lv["kind"], "note": lv["note"]}, "entries": []})
        d += timedelta(days=1)

    worked = [x for x in out_days if x["kind"] == "work" and x["entries"]]
    return {
        "days": out_days,
        "unassigned": unassigned,
        "totals": {
            "working_days": sum(1 for x in out_days if x["kind"] == "work"),
            "days_with_work": len(worked),
            "leave_days": sum(1 for x in out_days if x["kind"] == "leave"),
            "commits": sum(len(e["commits"]) for x in worked for e in x["entries"]),
            "projects": len({e["project"] for x in worked for e in x["entries"]}),
        },
    }


# ── writing the entries ───────────────────────────────────────────────────────
# Each day/project entry gets a short paragraph, the way a person would fill in a timesheet. It is written from
# the commit messages, commit bodies and the NAMES of the files changed (never the code itself). The AI is told to
# stay inside that material. Without AI, a plain composed summary is used instead, and the response says so.

_CC = re.compile(r"^(\w+)(?:\(([^)]+)\))?(!)?:\s*(.+)$")
_CC_LABEL = {"feat": "Feature work", "fix": "Bug fix", "docs": "Documentation", "ci": "CI", "chore": "Maintenance",
             "refactor": "Refactoring", "test": "Testing", "build": "Build", "perf": "Performance", "style": "Styling"}


def _commit_details(path: str, full_hashes: list[str]) -> dict[str, dict]:
    """short hash -> {body, files} for the given commits (names of changed files only, no diffs)."""
    out: dict[str, dict] = {}
    for i in range(0, len(full_hashes), 80):
        chunk = full_hashes[i:i + 80]
        code, text = _git(path, "log", "--no-walk=unsorted", "--name-only", "--format=%x1e%H%x1f%b%x1f", *chunk, timeout=40)
        if code != 0 or not text:
            continue
        for rec in text.split("\x1e"):
            parts = rec.split("\x1f")
            if len(parts) < 3 or not parts[0].strip():
                continue
            files = [f.strip() for f in parts[2].splitlines() if f.strip()]
            out[parts[0].strip()[:7]] = {"body": " ".join(parts[1].split())[:300], "files": files}
    return out


def basic_description(subjects: list[str]) -> str:
    """No-AI fallback: the commit messages tidied into one sentence list (conventional prefixes spelled out)."""
    items = []
    for s in subjects:
        m = _CC.match(s.strip())
        if m and m.group(1).lower() in _CC_LABEL:
            label = _CC_LABEL[m.group(1).lower()]
            scope = f" ({m.group(2)})" if m.group(2) else ""
            items.append(f"{label}{scope}: {m.group(4).strip()}")
        else:
            items.append(s.strip())
    items = [i[:1].upper() + i[1:] for i in items if i]
    return ("Worked on: " + "; ".join(i.rstrip(".") for i in items) + ".") if items else ""


_DESC_SCHEMA = {
    "type": "OBJECT",
    "properties": {"entries": {"type": "ARRAY", "items": {
        "type": "OBJECT",
        "properties": {"key": {"type": "STRING"}, "description": {"type": "STRING"}},
        "required": ["key", "description"]}}},
    "required": ["entries"],
}


def _prompt(chunk: list[dict]) -> str:
    blocks = []
    for e in chunk:
        lines = [f"KEY: {e['key']}", f"Project: {e['project']}", "Commits that day:"]
        for c in e["commits"]:
            extra = []
            if c["body"]:
                extra.append("details: " + c["body"])
            if c["files"]:
                extra.append("files: " + ", ".join(c["files"][:10]) + (f" (+{len(c['files']) - 10} more)" if len(c["files"]) > 10 else ""))
            lines.append("- " + c["subject"] + (" | " + " | ".join(extra) if extra else ""))
        blocks.append("\n".join(lines))
    return (
        "You are filling in a developer's timesheet. For each KEY below, write the 'work done' text for that day on that "
        "project, the way the developer would type it into a timesheet.\n"
        "Rules:\n"
        "- 2 to 4 sentences, about 40 to 90 words, plain text (no bullets, no markdown, no quotation marks around names, no em dashes).\n"
        "- Write in the past tense and start with action verbs (Built, Fixed, Configured, Reviewed, Documented). Group related "
        "commits into one coherent account of what was done.\n"
        "- Say WHERE in plain human terms (for example 'the network module' or 'the auth token handling'), using the file names "
        "only to work that out. Do not quote file paths unless a short one is the clearest way to say it.\n"
        "- Use ONLY the material given. Do not invent features, test results, meetings, people, metrics or outcomes, and do not "
        "embellish: no words like extensive, robust, comprehensive, significant or critical unless the material says so. Do not "
        "mention hours. Keep ticket ids (for example AB#1912) when they appear.\n"
        "- Return exactly one entry per KEY, with the KEY copied unchanged.\n\n" + "\n\n".join(blocks)
    )


async def _call_model(prompt: str) -> str:
    """One Vertex AI call (the same adapter the rest of Orbit uses). Isolated so tests can replace it."""
    from services import llm_gateway
    from services.task_parser_service import task_parser_service as tp

    client = tp._get_client()
    if client is None:
        raise RuntimeError("AI client unavailable")
    model = os.environ.get("VERTEX_AI_MODEL", "gemini-2.5-flash")
    config = {"response_mime_type": "application/json", "response_schema": _DESC_SCHEMA, "temperature": 0.2}   # stay close to the material
    loop = asyncio.get_event_loop()
    resp = await asyncio.wait_for(
        loop.run_in_executor(None, lambda: llm_gateway.generate(client, "timesheet", model, prompt, config)), timeout=90)
    return resp.text


def _clean(text: str) -> str:
    text = re.sub(r"\s*\u2014\s*", ", ", str(text or ""))        # Orbit never shows em dashes
    return " ".join(text.split())[:900]


async def write_descriptions(days: list[dict], details: dict[str, dict[str, dict]]) -> dict:
    """Give every work entry a `description`. Returns {"source": "ai"|"basic", "note": str}."""
    from services.task_parser_service import task_parser_service as tp

    entries = [(d, e) for d in days if d["kind"] == "work" for e in d["entries"]]
    for _, e in entries:                                   # the fallback is always there first
        e["description"] = basic_description(e["summary"])
        e["description_source"] = "basic"
    if not entries:
        return {"source": "basic", "note": ""}
    if not tp.available():
        return {"source": "basic", "note": "AI is not set up, so descriptions were composed from your commit messages."}

    payload = []
    for d, e in entries:
        det = details.get(e["project"], {})
        payload.append({"key": f"{d['date']}|{e['project']}", "project": e["project"], "commits": [
            {"subject": c["subject"], "body": det.get(c["hash"], {}).get("body", ""), "files": det.get(c["hash"], {}).get("files", [])}
            for c in e["commits"]]})
    by_key = {f"{d['date']}|{e['project']}": e for d, e in entries}
    chunks = [payload[i:i + 10] for i in range(0, len(payload), 10)]
    sem = asyncio.Semaphore(4)

    async def run(chunk):
        async with sem:
            try:
                data = json.loads(await _call_model(_prompt(chunk)))
                return [(x.get("key"), _clean(x.get("description"))) for x in data.get("entries", []) if isinstance(x, dict)]
            except Exception:
                logger.exception("timesheet: AI description call failed for one chunk")
                return []

    done = 0
    for results in await asyncio.gather(*[run(c) for c in chunks]):
        for key, text in results:
            if key in by_key and len(text) >= 20:
                by_key[key]["description"] = text
                by_key[key]["description_source"] = "ai"
                done += 1
    if done == len(entries):
        return {"source": "ai", "note": "Written by AI from your commit messages and the names of the files you changed. Read and edit each entry before you submit."}
    if done:
        return {"source": "ai", "note": f"AI wrote {done} of {len(entries)} entries; the rest use your commit messages. Read and edit each entry before you submit."}
    return {"source": "basic", "note": "The AI could not be reached, so descriptions were composed from your commit messages. Press Regenerate to try again."}


# ── settings and leaves (stored in the Orbit database) ────────────────────────

def _db() -> str:
    import database
    return database.DB_PATH


async def get_settings() -> dict:
    async with aiosqlite.connect(_db()) as db:
        cur = await db.execute("SELECT excluded_projects, workdays, spread FROM timesheet_settings WHERE id = 1")
        row = await cur.fetchone()
    if not row:
        return {"excluded_projects": [], "workdays": list(DEFAULT_WORKDAYS), "spread": "even"}
    try:
        excluded = [str(x) for x in json.loads(row[0] or "[]")]
    except ValueError:
        excluded = []
    days = sorted({int(x) for x in (row[1] or "").split(",") if x.strip().isdigit() and 1 <= int(x) <= 7}) or list(DEFAULT_WORKDAYS)
    return {"excluded_projects": excluded, "workdays": days, "spread": row[2] if row[2] in SPREAD_MODES else "even"}


async def save_settings(patch: dict) -> dict:
    cur = await get_settings()
    if "excluded_projects" in patch:
        cur["excluded_projects"] = sorted({str(x).strip() for x in patch["excluded_projects"] if str(x).strip()})
    if "workdays" in patch:
        days = sorted({int(x) for x in patch["workdays"] if 1 <= int(x) <= 7})
        if not days:
            raise ValueError("Pick at least one working day")
        cur["workdays"] = days
    if "spread" in patch:
        if patch["spread"] not in SPREAD_MODES:
            raise ValueError("spread must be 'even' or 'actual'")
        cur["spread"] = patch["spread"]
    async with aiosqlite.connect(_db()) as db:
        await db.execute(
            """INSERT INTO timesheet_settings (id, excluded_projects, workdays, spread) VALUES (1, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET excluded_projects = excluded.excluded_projects,
                 workdays = excluded.workdays, spread = excluded.spread""",
            (json.dumps(cur["excluded_projects"]), ",".join(map(str, cur["workdays"])), cur["spread"]),
        )
        await db.commit()
    return cur


async def list_leaves() -> list[dict]:
    async with aiosqlite.connect(_db()) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT id, start_date, end_date, kind, note FROM timesheet_leaves ORDER BY start_date DESC, id DESC")
        rows = [dict(r) for r in await cur.fetchall()]
    for r in rows:
        r["days"] = (date.fromisoformat(r["end_date"]) - date.fromisoformat(r["start_date"])).days + 1
    return rows


async def add_leave(start: str, end: Optional[str], kind: str = "annual", note: str = "") -> dict:
    try:
        a = date.fromisoformat(start)
        b = date.fromisoformat(end or start)
    except (TypeError, ValueError):
        raise ValueError("Enter valid dates")
    if b < a:
        raise ValueError("The end date cannot be before the start date")
    if (b - a).days > 365:
        raise ValueError("A single leave can span up to a year")
    if kind not in LEAVE_KINDS:
        raise ValueError("Pick a leave type")
    async with aiosqlite.connect(_db()) as db:
        cur = await db.execute(
            "INSERT INTO timesheet_leaves (start_date, end_date, kind, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (a.isoformat(), b.isoformat(), kind, (note or "").strip()[:200], time.time()),
        )
        await db.commit()
        new_id = cur.lastrowid
    return {"id": new_id, "start_date": a.isoformat(), "end_date": b.isoformat(), "kind": kind,
            "note": (note or "").strip()[:200], "days": (b - a).days + 1}


def group_consecutive(days: list[date]) -> list[tuple[date, date]]:
    """Sorted, de-duplicated days -> (start, end) runs of consecutive calendar days."""
    runs: list[tuple[date, date]] = []
    for d in sorted(set(days)):
        if runs and d - runs[-1][1] == timedelta(days=1):
            runs[-1] = (runs[-1][0], d)
        else:
            runs.append((d, d))
    return runs


async def add_leave_days(dates: list[str], kind: str = "annual", note: str = "") -> dict:
    """Add leave for a hand-picked set of dates (the calendar picker). Consecutive dates are stored as one
    leave; days that are already on leave are skipped, so picking them again never duplicates anything."""
    if kind not in LEAVE_KINDS:
        raise ValueError("Pick a leave type")
    try:
        days = {date.fromisoformat(x) for x in dates}
    except (TypeError, ValueError):
        raise ValueError("Enter valid dates")
    if not days:
        raise ValueError("Pick at least one day")
    if len(days) > 400:
        raise ValueError("Pick up to 400 days at a time")
    already = set(_leave_map(await list_leaves(), min(days), max(days)))
    fresh = days - already
    created = [await add_leave(a.isoformat(), b.isoformat(), kind, note) for a, b in group_consecutive(list(fresh))]
    return {"created": created, "days_added": len(fresh), "days_skipped": len(days) - len(fresh)}


async def delete_leave(leave_id: int) -> bool:
    async with aiosqlite.connect(_db()) as db:
        cur = await db.execute("DELETE FROM timesheet_leaves WHERE id = ?", (leave_id,))
        await db.commit()
        return cur.rowcount > 0


def _leave_map(leaves: list[dict], since: date, until: date) -> dict[date, dict]:
    """Every leave day that falls in [since, until] -> {kind, note} (an earlier-listed leave wins an overlap)."""
    out: dict[date, dict] = {}
    for lv in sorted(leaves, key=lambda x: (x["start_date"], x["id"])):
        d, end = date.fromisoformat(lv["start_date"]), date.fromisoformat(lv["end_date"])
        d = max(d, since)
        while d <= min(end, until):
            out.setdefault(d, {"kind": lv["kind"], "note": lv["note"]})
            d += timedelta(days=1)
    return out


# ── the Easy Timesheet ────────────────────────────────────────────────────────

async def easy_timesheet(since: date, until: date, today: Optional[date] = None, summary: bool = False,
                         describe: bool = True) -> dict:
    from services.project_service import list_projects

    today = today or date.today()
    if until < since:
        since, until = until, since
    if (until - since).days > 366:
        raise ValueError("Pick a range of a year or less")

    settings = await get_settings()
    leaves = _leave_map(await list_leaves(), since, until)
    excluded = {x.lower() for x in settings["excluded_projects"]}

    included, skipped = [], []
    by_project: dict[str, list[dict]] = {}
    for p in await list_projects():
        if p.get("kind") == "personal":
            skipped.append({"name": p["name"], "reason": "Personal project"})
            continue
        path = p.get("folder_path")
        if not path:
            skipped.append({"name": p["name"], "reason": "No repo or folder linked"})
            continue
        if not _is_repo(path):
            skipped.append({"name": p["name"], "reason": "Folder is not a git repository"})
            continue
        host_key, host_label = classify_remote(_remote(path))
        commits = _my_commits(path, since, until)
        selected = p["name"].lower() not in excluded
        included.append({"name": p["name"], "path": path, "host": host_key, "host_label": host_label,
                         "commits": len(commits), "selected": selected, "status": p.get("status", "active")})
        if selected and commits:
            by_project[p["name"]] = commits

    wdays = working_days(since, until, settings["workdays"], set(leaves), today)
    last = min(until, today)
    leave_days = sum(1 for d in leaves if since <= d <= last and d.isoweekday() in settings["workdays"])
    overview = {
        "working_days": len(wdays), "leave_days": leave_days,
        "commits": sum(len(c) for c in by_project.values()), "projects": len(by_project),
    }
    # A fingerprint of everything the content depends on, so the page can tell when a generated timesheet is out of date
    # (range, settings, the chosen projects, leave days, and the exact commits found).
    fingerprint = json.dumps({
        "range": [since.isoformat(), until.isoformat()], "settings": settings,
        "leaves": sorted((d.isoformat(), v["kind"], v["note"]) for d, v in leaves.items()),
        "commits": {k: [c["hash"] for c in v] for k, v in sorted(by_project.items())},
    }, sort_keys=True)
    out = {
        "range": {"since": since.isoformat(), "until": until.isoformat()},
        "settings": settings, "projects": included, "skipped": skipped,
        "summary": overview, "inputs_hash": hashlib.sha1(fingerprint.encode()).hexdigest()[:16],
    }
    if summary:
        return out
    built = build_days(by_project, since, until, settings["workdays"], leaves, today, settings["spread"])
    content = {"source": "basic", "note": ""}
    if describe:
        paths = {x["name"]: x["path"] for x in included}
        details = {name: _commit_details(paths[name], [c["full"] for c in commits]) for name, commits in by_project.items()}
        content = await write_descriptions(built["days"], details)
    return {**out, "days": built["days"], "unassigned": built["unassigned"], "totals": built["totals"], "content": content}


def preset_range(name: str, today: Optional[date] = None) -> tuple[date, date]:
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    if name == "last_week":
        return monday - timedelta(days=7), monday - timedelta(days=1)
    if name == "this_month":
        return today.replace(day=1), today
    if name == "last_month":
        first = today.replace(day=1)
        last = first - timedelta(days=1)
        return last.replace(day=1), last
    return monday, today   # this_week
