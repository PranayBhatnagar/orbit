"""
Projects — a read-only view that ties watched Git repos and Orbit tasks
together. There is no `projects` table: a "project" is either a watched
repo (services/git_service.py) or a free-text `project` name a task was
tagged with (services/task_service.py). This module just joins the two by
name (case-insensitive) on every request — no new persisted state.
"""
from __future__ import annotations

import time
from typing import Any, Optional

import aiosqlite
from database import DB_PATH

_OPEN_STATUSES = ("backlog", "active")
_EMPTY_META = {"description": "", "stakeholder": "", "current_role": "", "folder_path": ""}
PROJECT_STATUSES = ("active", "completed")   # 'removed' is a hidden soft-delete state
PROJECT_KINDS = ("work", "personal")          # every project is one or the other (default: work)


async def _kind_map() -> dict[str, str]:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT name, kind FROM project_meta")
        return {r[0].strip().lower(): (r[1] if r[1] in PROJECT_KINDS else "work") for r in await cursor.fetchall()}


async def create_project(name: str, kind: str = "work", folder_path: str = "", description: str = "",
                         stakeholder: str = "", current_role: str = "") -> dict:
    """Create a project that exists on its own (no task or repo needed yet)."""
    import os

    name = " ".join((name or "").split())
    if not name:
        raise ValueError("Give the project a name")
    if len(name) > 100:
        raise ValueError("Project names can be up to 100 characters")
    if "/" in name or "\\" in name:
        raise ValueError("Project names cannot contain slashes")
    if kind not in PROJECT_KINDS:
        raise ValueError("kind must be 'work' or 'personal'")
    folder = ""
    if (folder_path or "").strip():
        folder = os.path.abspath(os.path.expanduser(folder_path.strip()))
        if not os.path.isdir(folder):
            raise ValueError(f"Folder not found: {folder}")
    if any(x["name"].strip().lower() == name.lower() for x in await list_projects()):
        raise ValueError("A project with that name already exists")
    # (a previously removed project of the same name is simply revived)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO project_meta (name, description, stakeholder, current_role, updated_at, status, kind, manual)
               VALUES (?, ?, ?, ?, ?, 'active', ?, 1)
               ON CONFLICT(name) DO UPDATE SET status = 'active', kind = excluded.kind, manual = 1,
                 description = excluded.description, stakeholder = excluded.stakeholder,
                 current_role = excluded.current_role, updated_at = excluded.updated_at""",
            (name, (description or "").strip()[:2000], (stakeholder or "").strip()[:600],
             (current_role or "").strip()[:600], time.time(), kind),
        )
        await db.commit()
    link = {"is_git": False, "watched": False}
    if folder:
        link = await link_folder(name, folder)
    return {"name": name, "kind": kind, "folder_path": folder or None, "is_git": link["is_git"], "watched": link["watched"]}


async def set_project_kind(name: str, kind: str) -> dict:
    if kind not in PROJECT_KINDS:
        raise ValueError("kind must be 'work' or 'personal'")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO project_meta (name, updated_at, kind) VALUES (?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET kind = excluded.kind, updated_at = excluded.updated_at""",
            (name, time.time(), kind),
        )
        await db.commit()
    return {"name": name, "kind": kind}


async def _status_map() -> dict[str, str]:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT name, status FROM project_meta")
        return {r[0].strip().lower(): r[1] for r in await cursor.fetchall()}


async def set_project_status(name: str, status: str) -> dict:
    if status not in PROJECT_STATUSES:
        raise ValueError("status must be 'active' or 'completed'")
    return await _write_status(name, status)


async def _write_status(name: str, status: str) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO project_meta (name, updated_at, status) VALUES (?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET status = excluded.status, updated_at = excluded.updated_at""",
            (name, time.time(), status),
        )
        await db.commit()
    return {"name": name, "status": status}


async def restore_project(name: Optional[str]) -> None:
    """A removed project comes back when it is used again (new task, repo watched again)."""
    if not name or not name.strip():
        return
    if (await _status_map()).get(name.strip().lower()) == "removed":
        await _write_status(name.strip(), "active")


async def remove_project(name: str) -> dict:
    """Hide a project from Orbit. A watched repo stops being watched (the repo itself is never touched);
    tasks keep their project label."""
    from services.git_service import git_service

    for repo in await git_service.list_repos():
        if (repo.get("label") or repo["path"]).strip().lower() == name.strip().lower():
            await git_service.remove_repo(repo["path"])
    await _write_status(name, "removed")
    return {"removed": name}


async def get_project_meta(name: str) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT description, stakeholder, current_role, folder_path FROM project_meta WHERE name = ?", (name,)
        )
        row = await cursor.fetchone()
    return dict(row) if row else dict(_EMPTY_META)


async def save_project_meta(name: str, fields: dict) -> dict:
    allowed = {"description", "stakeholder", "current_role", "folder_path"}
    changes = {k: (v or "") for k, v in fields.items() if k in allowed}
    if not changes:
        return await get_project_meta(name)

    # Merge onto whatever's already stored: this may be a partial update
    # (e.g. just `stakeholder`), and shouldn't blank out the other fields.
    existing = await get_project_meta(name)
    existing.update(changes)
    async with aiosqlite.connect(DB_PATH) as db:
        # Upsert: a project's metadata may not have a row yet (nothing is
        # persisted about a project until someone first fills in details).
        await db.execute(
            """INSERT INTO project_meta (name, description, stakeholder, current_role, folder_path, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET
                 description  = excluded.description,
                 stakeholder  = excluded.stakeholder,
                 current_role = excluded.current_role,
                 folder_path  = excluded.folder_path,
                 updated_at   = excluded.updated_at""",
            (name, existing["description"], existing["stakeholder"], existing["current_role"],
             existing["folder_path"], time.time()),
        )
        await db.commit()
    return await get_project_meta(name)


async def link_folder(name: str, raw_path: str) -> dict:
    """Attach a folder to a project (or clear it). A folder that is a git repo is also watched in
    Git Monitor under the project's name, so the project gets branch and conflict tracking."""
    import os
    from services.git_service import _is_repo, git_service

    raw_path = (raw_path or "").strip()
    if not raw_path:
        meta = await save_project_meta(name, {"folder_path": ""})
        return {"meta": meta, "is_git": False, "watched": False}
    path = os.path.abspath(os.path.expanduser(raw_path))
    if not os.path.isdir(path):
        raise ValueError(f"Folder not found: {path}")
    meta = await save_project_meta(name, {"folder_path": path})
    is_git = _is_repo(path)
    watched = False
    if is_git:
        existing = {r["path"]: r for r in await git_service.list_repos()}
        if path not in existing:
            await git_service.add_repo(path, name)
            watched = True
        elif (existing[path].get("label") or "").strip().lower() == name.strip().lower():
            watched = True
    return {"meta": meta, "is_git": is_git, "watched": watched}


def browse_folders(raw_path: Optional[str], show_hidden: bool = False) -> dict:
    """List the sub-folders of a directory for the in-app folder picker (folders only, never files)."""
    import os

    home = os.path.expanduser("~")
    path = os.path.abspath(os.path.expanduser(raw_path)) if raw_path and raw_path.strip() else home
    if not os.path.isdir(path):
        path = home
    entries, error = [], None
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    if not e.is_dir(follow_symlinks=True):
                        continue
                except OSError:
                    continue
                if e.name.startswith(".") and not show_hidden:
                    continue
                entries.append({"name": e.name, "path": e.path, "is_git": os.path.isdir(os.path.join(e.path, ".git"))})
    except PermissionError:
        error = "You do not have permission to open this folder"
    except OSError as ex:
        error = str(ex)
    entries.sort(key=lambda x: x["name"].lower())
    parent = os.path.dirname(path) if path != os.path.dirname(path) else None
    shortcuts = [{"label": "Home", "path": home}]
    for label, sub in (("Desktop", "Desktop"), ("Projects", "Desktop/Projects"), ("Documents", "Documents"), ("Downloads", "Downloads")):
        p = os.path.join(home, sub)
        if os.path.isdir(p):
            shortcuts.append({"label": label, "path": p})
    return {
        "path": path, "parent": parent, "is_git": os.path.isdir(os.path.join(path, ".git")),
        "entries": entries[:500], "truncated": len(entries) > 500, "shortcuts": shortcuts, "error": error,
    }


async def open_project_folder(name: str) -> dict:
    import shutil
    import subprocess

    target = None
    for p in await list_projects():
        if p["name"].strip().lower() == name.strip().lower():
            target = p.get("folder_path")
            break
    if not target:
        raise ValueError("This project has no folder yet")
    import os
    if not os.path.isdir(target):
        raise ValueError(f"Folder not found: {target}")
    if shutil.which("code"):
        subprocess.Popen(["code", target])
        return {"opened": "editor", "target": target}
    subprocess.Popen(["xdg-open", target])
    return {"opened": "folder", "target": target}


def _last_activity_at(path: Optional[str]) -> Optional[int]:
    """Epoch seconds of the newest commit by ANYONE on any local or remote-tracking branch (None if no repo/commits).
    for-each-ref sorted by committer date is reliable even when history has out-of-order dates."""
    if not path:
        return None
    from services.git_service import _git

    code, out = _git(path, "for-each-ref", "--sort=-committerdate", "--count=1",
                     "--format=%(committerdate:unix)", "refs/heads", "refs/remotes")
    first = out.split()[0] if code == 0 and out.strip() else ""
    return int(first) if first.isdigit() else None


def _last_commit_at(path: Optional[str]) -> Optional[int]:
    """Epoch seconds of MY newest commit (this repo's git identity, any branch, merges excluded, author date).
    Same definition of "my commits" as Easy Timesheet. None if there is no repo or I have no commits in it."""
    if not path:
        return None
    from services.git_service import _git
    from services.timesheet_service import _identity

    name, email = _identity(path)
    who = email or name
    if not who:
        return None
    # -n caps the work on huge histories; the max is taken in Python because commit dates need not be in order
    code, out = _git(path, "log", "--all", "--no-merges", "--use-mailmap", f"--author={who}", "-n", "300",
                     "--format=%at", timeout=20)
    stamps = [int(x) for x in out.split() if x.isdigit()] if code == 0 else []
    return max(stamps) if stamps else None


def _is_today(due_at: Optional[float]) -> bool:
    if due_at is None:
        return False
    now = time.time()
    start = now - (now % 86400)
    return start <= due_at < start + 86400


def _task_stats(tasks: list[dict]) -> dict:
    open_tasks = [t for t in tasks if t["status"] in _OPEN_STATUSES]
    return {
        "total": len(tasks),
        "open": len(open_tasks),
        "overdue": sum(1 for t in open_tasks if t["urgency"] == "overdue"),
        "due_today": sum(1 for t in open_tasks if _is_today(t["due_at"])),
        "completed": sum(1 for t in tasks if t["status"] == "completed"),
    }


def _matching(tasks: list[dict], name: str) -> list[dict]:
    key = name.strip().lower()
    return [t for t in tasks if (t.get("project") or "").strip().lower() == key]


async def list_projects() -> list[dict]:
    from services.git_service import git_service
    from services.task_service import task_service

    repos = await git_service.get_status()
    all_tasks = await task_service.list()

    projects: list[dict[str, Any]] = []
    matched_names: set[str] = set()
    statuses = await _status_map()
    kinds = await _kind_map()

    for repo in repos:
        label = repo.get("label") or repo["path"]
        matching = _matching(all_tasks, label)
        matched_names.add(label.strip().lower())
        if statuses.get(label.strip().lower()) == "removed":
            continue
        projects.append({
            "status": statuses.get(label.strip().lower(), "active"),
            "kind": kinds.get(label.strip().lower(), "work"),
            "name": label,
            "repo_path": repo["path"],
            "has_repo": True,
            "folder_path": repo["path"],
            "last_commit_at": _last_commit_at(repo["path"]),
            "last_activity_at": _last_activity_at(repo["path"]),
            "git": {
                "ok": repo.get("ok", False),
                "error": repo.get("error"),
                "current_branch": repo.get("current_branch"),
                "changed_files": repo.get("changed_files"),
                "conflicts": repo.get("conflicts"),
            },
            "tasks": _task_stats(matching),
            "meta": await get_project_meta(label),
        })

    # Task-only projects — a project name typed on a task that doesn't (yet)
    # correspond to any watched repo. Still shown, just without git info.
    other_names = sorted(
        {(t.get("project") or "").strip() for t in all_tasks if t.get("project")},
        key=str.lower,
    )
    for name in other_names:
        if name.lower() in matched_names or statuses.get(name.lower()) == "removed":
            continue
        projects.append({
            "status": statuses.get(name.lower(), "active"),
            "kind": kinds.get(name.lower(), "work"),
            "name": name,
            "repo_path": None,
            "has_repo": False,
            "folder_path": (await get_project_meta(name))["folder_path"] or None,
            "git": None,
            "tasks": _task_stats(_matching(all_tasks, name)),
            "meta": await get_project_meta(name),
        })
        projects[-1]["last_commit_at"] = _last_commit_at(projects[-1]["folder_path"])
        projects[-1]["last_activity_at"] = _last_activity_at(projects[-1]["folder_path"])

    listed = {x["name"].strip().lower() for x in projects}
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT name FROM project_meta WHERE manual = 1 ORDER BY updated_at DESC")
        manual = [r[0] for r in await cursor.fetchall()]
    for name in manual:
        key = name.strip().lower()
        if key in listed or statuses.get(key) == "removed":
            continue
        listed.add(key)
        projects.append({
            "name": name,
            "status": statuses.get(key, "active"),
            "kind": kinds.get(key, "work"),
            "repo_path": None,
            "has_repo": False,
            "folder_path": (await get_project_meta(name))["folder_path"] or None,
            "git": None,
            "tasks": _task_stats(_matching(all_tasks, name)),
            "meta": await get_project_meta(name),
        })
        projects[-1]["last_commit_at"] = _last_commit_at(projects[-1]["folder_path"])
        projects[-1]["last_activity_at"] = _last_activity_at(projects[-1]["folder_path"])

    # My newest commit first; projects where I have none (no repo, empty, or only teammates' commits) follow, A to Z.
    projects.sort(key=lambda x: (x["last_commit_at"] is None, -(x["last_commit_at"] or 0), x["name"].lower()))
    return projects


async def completed_tasks_for(name: str) -> list[dict]:
    """Same case/whitespace-insensitive name matching as list_projects() uses
    for its stats — keeps "Items Worked On" consistent with the completed
    count shown on the project's card, instead of an exact-match query that
    could miss tasks tagged with slightly different casing/whitespace."""
    from services.task_service import task_service

    all_tasks = await task_service.list(status="completed")
    matching = _matching(all_tasks, name)
    matching.sort(key=lambda t: t.get("completed_at") or 0, reverse=True)
    return matching
