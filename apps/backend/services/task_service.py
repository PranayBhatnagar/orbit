"""
Orbit Tasks — CRUD plus deterministic, read-time urgency.

Urgency (due_soon / overdue / upcoming) is never stored: it's derived from
due_at vs now() on every read, the same way nba_service.py computes its
suggestions live instead of persisting a ranking. This keeps the field
always accurate with no background job needed to keep it in sync.

`blocked` / `blocked_by` (task_dependencies) follow the same "compute on
every read, never store" approach.
"""
from __future__ import annotations

import shutil
import subprocess
import time
from datetime import datetime
from typing import Any, Optional

import aiosqlite
from database import DB_PATH

_DUE_SOON_WINDOW_S = 15 * 60   # matches the spec's "15 minutes" deadline framing

_OPEN_STATUSES = ("backlog", "active")
_URGENCY_ORDER = {"overdue": 0, "due_soon": 1, "upcoming": 2, None: 3}
_PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _compute_urgency(due_at: Optional[float], status: str, snoozed_until: Optional[float]) -> Optional[str]:
    if status not in _OPEN_STATUSES or due_at is None:
        return None
    now = time.time()
    if snoozed_until and snoozed_until > now:
        return None
    remaining = due_at - now
    if remaining < 0:
        return "overdue"
    if remaining <= _DUE_SOON_WINDOW_S:
        return "due_soon"
    return "upcoming"


def _row_to_dict(row: aiosqlite.Row) -> dict[str, Any]:
    d = dict(row)
    tags = d.pop("tags", None)
    d["tags"] = tags.split(",") if tags else []
    d["urgency"] = _compute_urgency(d["due_at"], d["status"], d.get("snoozed_until"))
    d["blocked"] = False
    d["blocked_by"] = []
    return d


def _keep_reason(t: dict) -> str:
    bits = []
    if t["urgency"] == "overdue":
        bits.append("overdue")
    elif t["urgency"] == "due_soon":
        bits.append("due soon")
    if t["priority"] == "high":
        bits.append("high priority")
    return ", ".join(bits) or "fits in today's remaining time"


def _move_reason(t: dict) -> str:
    if t["priority"] == "low":
        return "lowest priority, no hard deadline conflict"
    return "doesn't fit today's remaining time"


class TaskService:
    # ── Create / read / update / delete ─────────────────────────────────────

    async def create(self, data: dict) -> dict:
        now = time.time()
        tags = ",".join(data.get("tags") or []) or None
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """INSERT INTO tasks
                   (title, notes, priority, due_at, estimated_minutes, recurrence,
                    project, url, repo_path, branch, parent_task_id, tags,
                    created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    data["title"], data.get("notes", ""), data["priority"],
                    data.get("due_at"), data.get("estimated_minutes"), data.get("recurrence"),
                    data.get("project"), data.get("url"), data.get("repo_path"),
                    data.get("branch"), data.get("parent_task_id"), tags,
                    now, now,
                ),
            )
            tid = cursor.lastrowid
            await db.commit()
            cursor = await db.execute("SELECT * FROM tasks WHERE id = ?", (tid,))
            row = await cursor.fetchone()
        return _row_to_dict(row)

    async def list(
        self,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        project: Optional[str] = None,
        repo_path: Optional[str] = None,
    ) -> list[dict]:
        clauses, args = [], []
        if status:
            clauses.append("status = ?"); args.append(status)
        if priority:
            clauses.append("priority = ?"); args.append(priority)
        if project:
            clauses.append("project = ?"); args.append(project)
        if repo_path:
            clauses.append("repo_path = ?"); args.append(repo_path)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""

        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                f"SELECT * FROM tasks {where} ORDER BY due_at IS NULL, due_at ASC, created_at DESC",
                args,
            )
            rows = await cursor.fetchall()
        tasks = [_row_to_dict(r) for r in rows]
        await self._attach_dependencies(tasks)
        return tasks

    async def get(self, task_id: int) -> Optional[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
            row = await cursor.fetchone()
        if not row:
            return None
        task = _row_to_dict(row)
        await self._attach_dependencies([task])
        return task

    async def update(self, task_id: int, patch: dict) -> Optional[dict]:
        # Explicit nulls clear nullable columns (due date, estimate, project…); NOT NULL columns ignore None.
        required = {"title", "notes", "priority", "status", "actual_minutes"}
        fields = {k: v for k, v in patch.items() if v is not None or k not in required}
        if not fields:
            return await self.get(task_id)
        if "tags" in fields:
            fields["tags"] = ",".join(fields["tags"] or []) or None
        fields["updated_at"] = time.time()

        cols = ", ".join(f"{k} = ?" for k in fields)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(f"UPDATE tasks SET {cols} WHERE id = ?", (*fields.values(), task_id))
            await db.commit()
        return await self.get(task_id)

    async def delete(self, task_id: int) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            await db.execute(
                "DELETE FROM task_dependencies WHERE task_id = ? OR depends_on_id = ?", (task_id, task_id)
            )
            await db.commit()

    # ── Status transitions ──────────────────────────────────────────────────

    async def complete(self, task_id: int) -> Optional[dict]:
        now = time.time()
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE tasks SET status='completed', completed_at=?, updated_at=? WHERE id=?",
                (now, now, task_id),
            )
            await db.commit()
        return await self.get(task_id)

    async def cancel(self, task_id: int) -> Optional[dict]:
        now = time.time()
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE tasks SET status='cancelled', updated_at=? WHERE id=?",
                (now, task_id),
            )
            await db.commit()
        return await self.get(task_id)

    async def snooze(self, task_id: int, minutes: int = 10) -> Optional[dict]:
        snoozed_until = time.time() + minutes * 60
        return await self.update(task_id, {"snoozed_until": snoozed_until})

    async def mark_active(self, task_id: int) -> Optional[dict]:
        """Sets status='active'; only stamps started_at the first time."""
        task = await self.get(task_id)
        if not task:
            return None
        fields: dict[str, Any] = {"status": "active"}
        if not task.get("started_at"):
            fields["started_at"] = time.time()
        return await self.update(task_id, fields)

    async def add_actual_minutes(self, task_id: int, minutes: int) -> Optional[dict]:
        task = await self.get(task_id)
        if not task:
            return None
        return await self.update(task_id, {"actual_minutes": task["actual_minutes"] + minutes})

    # ── Time-scoped views ────────────────────────────────────────────────────

    async def _open_query(self, extra_where: str = "", args: tuple = (), project: Optional[str] = None) -> list[dict]:
        where = "WHERE status IN ('backlog','active')"
        if extra_where:
            where += f" AND {extra_where}"
        if project:
            where += " AND project = ?"
            args = (*args, project)
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                f"SELECT * FROM tasks {where} ORDER BY due_at IS NULL, due_at ASC", args
            )
            rows = await cursor.fetchall()
        tasks = [_row_to_dict(r) for r in rows]
        await self._attach_dependencies(tasks)
        return tasks

    async def open_all(self, project: Optional[str] = None) -> list[dict]:
        """Every open task, dated or not (undated ones sort last)."""
        return await self._open_query(project=project)

    @staticmethod
    def _local_midnight() -> float:
        n = datetime.now()
        return n.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()

    async def today(self, project: Optional[str] = None) -> list[dict]:
        start = self._local_midnight()   # local midnight, not UTC
        end = start + 86400
        return await self._open_query("due_at BETWEEN ? AND ?", (start, end), project=project)

    async def upcoming(self, project: Optional[str] = None) -> list[dict]:
        start = self._local_midnight() + 86400
        return await self._open_query("due_at >= ?", (start,), project=project)

    async def overdue(self, project: Optional[str] = None) -> list[dict]:
        now = time.time()
        return await self._open_query(
            "due_at < ? AND (snoozed_until IS NULL OR snoozed_until < ?)", (now, now), project=project
        )

    async def radar(self, limit: int = 8, include_undated: bool = False) -> list[dict]:
        """Open tasks by urgency. Undated ones are only included on request (the alert notifier needs dates)."""
        tasks = await self._open_query("" if include_undated else "due_at IS NOT NULL")
        tasks.sort(key=lambda t: (_URGENCY_ORDER.get(t["urgency"], 3), t["due_at"] is None, t["due_at"] or 0))
        return tasks[:limit]

    # ── Dependencies ─────────────────────────────────────────────────────────

    async def _attach_dependencies(self, tasks: list[dict]) -> None:
        if not tasks:
            return
        ids = [t["id"] for t in tasks]
        placeholders = ",".join("?" * len(ids))
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute(
                f"""SELECT td.task_id, t.id, t.title, t.status
                    FROM task_dependencies td
                    JOIN tasks t ON t.id = td.depends_on_id
                    WHERE td.task_id IN ({placeholders})""",
                ids,
            )
            rows = await cursor.fetchall()
        by_task: dict[int, list[dict]] = {}
        for task_id, dep_id, dep_title, dep_status in rows:
            by_task.setdefault(task_id, []).append({"id": dep_id, "title": dep_title, "status": dep_status})
        for t in tasks:
            deps = by_task.get(t["id"], [])
            t["blocked_by"] = deps
            t["blocked"] = any(d["status"] not in ("completed", "cancelled") for d in deps)

    async def _would_cycle(self, task_id: int, new_dep_id: int) -> bool:
        """True if new_dep_id can already (transitively) reach task_id — i.e.
        adding task_id -> new_dep_id would close a cycle."""
        seen: set[int] = set()
        frontier = [new_dep_id]
        async with aiosqlite.connect(DB_PATH) as db:
            while frontier:
                current = frontier.pop()
                if current == task_id:
                    return True
                if current in seen:
                    continue
                seen.add(current)
                cursor = await db.execute(
                    "SELECT depends_on_id FROM task_dependencies WHERE task_id = ?", (current,)
                )
                frontier.extend(row[0] for row in await cursor.fetchall())
        return False

    async def add_dependency(self, task_id: int, depends_on_id: int) -> dict:
        if task_id == depends_on_id:
            raise ValueError("A task cannot depend on itself")
        if not await self.get(depends_on_id):
            raise ValueError("The task it should depend on does not exist")
        if await self._would_cycle(task_id, depends_on_id):
            raise ValueError("That would create a circular dependency")
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR IGNORE INTO task_dependencies (task_id, depends_on_id, created_at) VALUES (?,?,?)",
                (task_id, depends_on_id, time.time()),
            )
            await db.commit()
        return await self.get(task_id)

    async def remove_dependency(self, task_id: int, depends_on_id: int) -> Optional[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "DELETE FROM task_dependencies WHERE task_id = ? AND depends_on_id = ?",
                (task_id, depends_on_id),
            )
            await db.commit()
        return await self.get(task_id)

    # ── Timeline / Rescue My Day ─────────────────────────────────────────────

    async def timeline(self, workday_end_hour: int = 19) -> dict:
        now_dt = datetime.now()
        end_dt = now_dt.replace(hour=workday_end_hour, minute=0, second=0, microsecond=0)
        if end_dt <= now_dt:
            end_dt = now_dt
        available_minutes = round((end_dt - now_dt).total_seconds() / 60)

        open_today = await self.today()
        planned_minutes = sum(t.get("estimated_minutes") or 30 for t in open_today)

        return {
            "now": now_dt.timestamp(),
            "workday_end": end_dt.timestamp(),
            "available_minutes": available_minutes,
            "planned_minutes": planned_minutes,
            "buffer_minutes": available_minutes - planned_minutes,
            "overloaded": planned_minutes > available_minutes,
            "tasks": open_today,
        }

    async def rescue_day(self) -> dict:
        tl = await self.timeline()
        if not tl["overloaded"]:
            return {**tl, "keep": [], "move": []}

        def sort_key(t: dict):
            return (_URGENCY_ORDER.get(t["urgency"], 3), _PRIORITY_ORDER.get(t["priority"], 1), t["due_at"] or 0)

        ranked = sorted(tl["tasks"], key=sort_key)
        keep, move = [], []
        budget = tl["available_minutes"]
        for t in ranked:
            cost = t.get("estimated_minutes") or 30
            if budget >= cost:
                budget -= cost
                keep.append({"id": t["id"], "title": t["title"], "reason": _keep_reason(t)})
            else:
                move.append({
                    "id": t["id"],
                    "title": t["title"],
                    "new_due_at": (t["due_at"] or time.time()) + 86400,
                    "reason": _move_reason(t),
                })
        return {**tl, "keep": keep, "move": move}

    async def apply_rescue(self, move: list[dict]) -> list[dict]:
        updated = []
        for item in move:
            task = await self.update(item["id"], {"due_at": item["new_due_at"]})
            if task:
                updated.append(task)
        return updated

    # ── Deep links / "Open Context" ─────────────────────────────────────────

    async def open_context(self, task_id: int) -> dict:
        task = await self.get(task_id)
        if not task:
            raise ValueError("Task not found")
        if task.get("url"):
            subprocess.Popen(["xdg-open", task["url"]])
            return {"opened": "url", "target": task["url"]}
        if task.get("repo_path"):
            if shutil.which("code"):
                subprocess.Popen(["code", task["repo_path"]])
                return {"opened": "editor", "target": task["repo_path"]}
            subprocess.Popen(["xdg-open", task["repo_path"]])
            return {"opened": "folder", "target": task["repo_path"]}
        return {"opened": None, "target": None}

    # ── Task Radar window settings (position/size, single row) ─────────────────

    async def get_radar_settings(self) -> dict:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM task_radar_settings WHERE id = 1")
            row = await cursor.fetchone()
            if row is None:
                await db.execute(
                    "INSERT INTO task_radar_settings (id, pos_x, pos_y, width, collapsed) VALUES (1, 40, 40, 260, 0)"
                )
                await db.commit()
                cursor = await db.execute("SELECT * FROM task_radar_settings WHERE id = 1")
                row = await cursor.fetchone()
        return dict(row)

    async def save_radar_settings(self, **fields: Any) -> dict:
        allowed = {"pos_x", "pos_y", "width", "collapsed"}
        fields = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if fields:
            await self.get_radar_settings()   # ensure the row exists
            cols = ", ".join(f"{k} = ?" for k in fields)
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(f"UPDATE task_radar_settings SET {cols} WHERE id = 1", tuple(fields.values()))
                await db.commit()
        return await self.get_radar_settings()


task_service = TaskService()
