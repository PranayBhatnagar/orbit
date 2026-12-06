import asyncio
import logging
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

import aiosqlite
from database import DB_PATH
from models.notification import NotificationPayload, Priority

logger = logging.getLogger(__name__)

_POLL_INTERVAL  = 120          # seconds between checks per repo
_STALE_DAYS     = 3            # branches older than this (in days) are flagged
_NOTIFY_COOLDOWN = 3600        # don't repeat the same alert within this many seconds


def _git(path: str, *args: str, strip: bool = True, timeout: int = 10) -> tuple[int, str]:
    """Run a git command. `strip=True` trims surrounding whitespace (fine for
    most output); pass `strip=False` for `status --porcelain`, whose leading
    space in each line is a significant status column and must be preserved.

    GIT_TERMINAL_PROMPT=0 ensures network commands (e.g. ls-remote on a private
    remote) fail fast instead of blocking on a credential prompt."""
    try:
        r = subprocess.run(
            ["git", "-C", path, *args],
            capture_output=True, text=True, timeout=timeout,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "true"},
        )
        return r.returncode, (r.stdout.strip() if strip else r.stdout)
    except Exception:
        return 1, ""


def _is_repo(path: str) -> bool:
    code, _ = _git(path, "rev-parse", "--is-inside-work-tree")
    return code == 0


# ── Commit-log parsing (used by GitService.get_commits) ───────────────────────
# Records separated by \x1e, fields within a record by \x1f, followed by an
# optional `--shortstat` line ("N files changed, X insertions(+), Y deletions(-)").
_SS_FILES = re.compile(r"(\d+)\s+files?\s+changed")
_SS_INS   = re.compile(r"(\d+)\s+insertion")
_SS_DEL   = re.compile(r"(\d+)\s+deletion")


def _parse_commit_log(path: str, label: str, out: str) -> list[dict]:
    commits: list[dict] = []
    for rec in out.split("\x1e"):
        rec = rec.strip("\n")
        if not rec.strip():
            continue
        nl = rec.find("\n")
        head = rec if nl == -1 else rec[:nl]     # the \x1f-delimited fields
        tail = "" if nl == -1 else rec[nl + 1:]   # the shortstat line(s), if any
        f = head.split("\x1f")
        if len(f) < 7:
            continue
        full, short, an, ae, ad, ar, subj = f[0], f[1], f[2], f[3], f[4], f[5], f[6]
        mf, mi, md = _SS_FILES.search(tail), _SS_INS.search(tail), _SS_DEL.search(tail)
        commits.append({
            "hash": short, "full_hash": full,
            "author": an, "email": ae,
            "date": ad, "relative": ar, "subject": subj,
            "files": int(mf.group(1)) if mf else 0,
            "insertions": int(mi.group(1)) if mi else 0,
            "deletions": int(md.group(1)) if md else 0,
            "repo": label, "repo_path": path,
        })
    return commits


# ── Detail helpers (used by GitService.get_details) ───────────────────────────

# git status --porcelain XY code → human label
_STATUS_LABELS = {
    "M": "Modified", "A": "Added", "D": "Deleted", "R": "Renamed",
    "C": "Copied", "U": "Conflict", "?": "Untracked", "!": "Ignored", " ": "",
}


def _status_label(xy: str) -> str:
    """Turn a 2-char porcelain status into a readable label, e.g. ' M'→'Modified'."""
    if xy == "??":
        return "Untracked"
    if "U" in xy:
        return "Conflict"
    staged, unstaged = xy[0], xy[1]
    primary = staged if staged != " " else unstaged
    label = _STATUS_LABELS.get(primary, "Changed")
    where = "staged" if staged != " " and unstaged == " " else \
            "unstaged" if staged == " " else "staged+unstaged"
    return f"{label} ({where})"


def _tracking(path: str) -> dict:
    """Upstream branch and ahead/behind counts."""
    code, upstream = _git(path, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if code != 0 or not upstream:
        return {"upstream": None, "ahead": 0, "behind": 0}
    code, counts = _git(path, "rev-list", "--left-right", "--count", "HEAD...@{upstream}")
    ahead = behind = 0
    if code == 0 and counts:
        parts = counts.split()
        if len(parts) == 2:
            ahead, behind = int(parts[0]), int(parts[1])
    return {"upstream": upstream, "ahead": ahead, "behind": behind}


def _working_changes(path: str) -> list[dict]:
    """Every uncommitted change with its status and insertions/deletions."""
    # strip=False: porcelain leading space is a significant status column
    _, status_out = _git(path, "status", "--porcelain=v1", strip=False)
    if not status_out.strip():
        return []

    # Insertions/deletions per file vs HEAD (tracked changes only)
    numstat: dict[str, tuple] = {}
    _, num_out = _git(path, "diff", "HEAD", "--numstat")
    for line in num_out.splitlines():
        cols = line.split("\t")
        if len(cols) == 3:
            ins, dels, fname = cols
            numstat[fname] = (
                0 if ins == "-" else int(ins),
                0 if dels == "-" else int(dels),
            )

    changes = []
    for line in status_out.splitlines():
        if len(line) < 3:
            continue
        xy, fname = line[:2], line[3:]
        # Renames show "old -> new"
        if " -> " in fname:
            fname = fname.split(" -> ", 1)[1]
        ins, dels = numstat.get(fname, (0, 0))
        changes.append({
            "file": fname,
            "status": xy.strip() or "??",
            "status_label": _status_label(xy),
            "insertions": ins,
            "deletions": dels,
        })
    return changes


def _recent_commits(path: str, n: int = 20) -> list[dict]:
    """Recent commit history: who, when, what."""
    fmt = "%H%x1f%an%x1f%ae%x1f%ar%x1f%ad%x1f%s"
    code, out = _git(
        path, "log", f"-n{n}", f"--pretty=format:{fmt}", "--date=short", "--no-merges"
    )
    if code != 0 or not out:
        return []
    commits = []
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) == 6:
            h, author, email, rel, date, subject = parts
            commits.append({
                "hash": h[:8],
                "author": author,
                "email": email,
                "relative": rel,
                "date": date,
                "subject": subject,
            })
    return commits


def _contributors(path: str, scan: int = 500) -> list[dict]:
    """Commit counts per author over the last `scan` commits."""
    code, out = _git(path, "log", f"-n{scan}", "--no-merges", "--pretty=format:%an")
    if code != 0 or not out:
        return []
    counts: dict[str, int] = {}
    for name in out.splitlines():
        name = name.strip()
        if name:
            counts[name] = counts.get(name, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    return [{"author": a, "commits": c} for a, c in ranked[:10]]


def _stale_branch_details(path: str) -> list[dict]:
    """Branches not touched in _STALE_DAYS days. Name, last author, age."""
    fmt = "%(refname:short)\x1f%(committerdate:unix)\x1f%(authorname)"
    code, out = _git(path, "for-each-ref", f"--format={fmt}", "refs/heads")
    if code != 0 or not out:
        return []
    cutoff = time.time() - _STALE_DAYS * 86400
    protected = {"main", "master", "develop", "dev"}
    stale = []
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) != 3:
            continue
        name, ts_str, author = parts
        if name in protected:
            continue
        try:
            ts = float(ts_str)
        except ValueError:
            continue
        if ts < cutoff:
            age_days = int((time.time() - ts) / 86400)
            stale.append({
                "branch": name,
                "author": author,
                "age_days": age_days,
                "last_commit": time.strftime("%Y-%m-%d", time.localtime(ts)),
            })
    stale.sort(key=lambda b: b["age_days"], reverse=True)
    return stale


class GitService:
    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None
        self._cooldown: dict[str, float] = {}   # throttle per (repo, issue_type)
        self._mode: str = "office"

    def set_mode(self, mode: str) -> None:
        """Set by ModeService. Both modes raise only merge-conflict and
        'pull recommended' alerts; the mode is kept for callers that want it."""
        self._mode = "home" if mode == "home" else "office"

    def start(self, push: Any) -> None:
        self._task = asyncio.create_task(
            self._poll_loop(push), name="git-poller"
        )

    def stop(self) -> None:
        if self._task:
            self._task.cancel()

    def _throttled(self, key: str) -> bool:
        return time.time() - self._cooldown.get(key, 0) < _NOTIFY_COOLDOWN

    def _record_cooldown(self, key: str) -> None:
        self._cooldown[key] = time.time()

    async def _poll_loop(self, push: Any) -> None:
        while True:
            try:
                await self._check_all(push)
            except Exception:
                logger.exception("Git polling error")
            await asyncio.sleep(_POLL_INTERVAL)

    async def _check_all(self, push: Any) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM git_repos WHERE enabled = 1")
            repos = await cursor.fetchall()
        for repo in repos:
            label = repo["label"] or Path(repo["path"]).name
            # Only two kinds of Git alert are raised, in either mode:
            # merge conflicts (local, cheap) and "pull recommended" (read-only remote check).
            # Stale-branch and uncommitted-changes alerts were removed on request.
            await self._check_repo(repo["path"], label, push)
            await self._check_repo_pull(repo["path"], label, push)

    async def _check_repo_pull(self, path: str, label: str, push: Any) -> None:
        """Alert only when someone else has pushed new commits to a
        watched repo's remote (i.e. a pull is recommended). Read-only: uses
        `git ls-remote` (no fetch, never mutates the repo)."""
        if not _is_repo(path):
            return

        code, remotes = _git(path, "remote")
        remote = remotes.splitlines()[0] if remotes else None
        if not remote:
            return

        # Remote branch heads (network, read-only). Generous timeout for slow links.
        code, out = _git(path, "ls-remote", "--heads", remote, timeout=20)
        if code != 0 or not out:
            return

        behind = []
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) != 2:
                continue
            sha, ref = parts
            branch = ref.replace("refs/heads/", "")
            # Do we already have this commit locally? If not, the remote moved ahead.
            have, _ = _git(path, "cat-file", "-e", sha + "^{commit}")
            if have != 0:
                behind.append(branch)

        if behind:
            key = f"{path}:pull"
            if not self._throttled(key):
                self._record_cooldown(key)
                shown = ", ".join(behind[:3])
                more = f" +{len(behind)-3} more" if len(behind) > 3 else ""
                await self._push_event(
                    push,
                    action=f"{label}: pull recommended",
                    priority=Priority.medium,
                    metadata=f"New commits on {shown}{more}",
                )

    async def _check_repo(self, path: str, label: str, push: Any) -> None:
        if not _is_repo(path):
            return


        # ── Merge conflicts ───────────────────────────────────────────────────
        _, conflicts_out = _git(path, "diff", "--name-only", "--diff-filter=U")
        conflict_files = [f for f in conflicts_out.splitlines() if f.strip()]
        if conflict_files:
            key = f"{path}:conflicts"
            if not self._throttled(key):
                self._record_cooldown(key)
                await self._push_event(
                    push,
                    action=f"{label}: merge conflict in {conflict_files[0]}",
                    priority=Priority.high,
                    metadata=", ".join(conflict_files[:3]),
                )

    async def _push_event(
        self, push: Any, action: str, priority: Priority, metadata: str = ""
    ) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO nba_events (source, action, priority, metadata, created_at) VALUES ('git',?,?,?,?)",
                (action, priority.value, metadata, time.time()),
            )
            await db.commit()

        await push(
            NotificationPayload(
                title=action,
                body=metadata,
                priority=priority,
                source="Git",
            )
        )

    # ── Public API ────────────────────────────────────────────────────────────

    async def add_repo(self, path: str, label: Optional[str] = None) -> dict:
        if not _is_repo(path):
            raise ValueError(f"Not a git repository: {path}")
        now = time.time()
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR REPLACE INTO git_repos (path, label, enabled, created_at) VALUES (?,?,1,?)",
                (path, label or Path(path).name, now),
            )
            await db.commit()
        return {"path": path, "label": label or Path(path).name}

    async def list_repos(self) -> list[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM git_repos ORDER BY created_at DESC")
            rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def remove_repo(self, path: str) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM git_repos WHERE path = ?", (path,))
            await db.commit()

    async def get_status(self) -> list[dict]:
        repos = await self.list_repos()
        result = []
        for repo in repos:
            path = repo["path"]
            if not _is_repo(path):
                result.append({**repo, "ok": False, "error": "path not found or not a repo"})
                continue
            _, branch = _git(path, "branch", "--show-current")
            _, status_out = _git(path, "status", "--porcelain")
            changed = len([l for l in status_out.splitlines() if l.strip()])
            _, conflicts_out = _git(path, "diff", "--name-only", "--diff-filter=U")
            conflicts = len([f for f in conflicts_out.splitlines() if f.strip()])
            result.append({
                **repo,
                "ok": True,
                "current_branch": branch,
                "changed_files": changed,
                "conflicts": conflicts,
            })
        return result

    # ── Detailed insights for a single repo ────────────────────────────────────

    async def get_details(self, path: str) -> dict:
        """
        Rich per-repo insight: exactly what changed (working tree, by file) and
        who made the recent changes (commit authors), plus branch tracking,
        contributors, and stale branches.
        """
        if not _is_repo(path):
            return {"ok": False, "error": "path not found or not a git repository", "path": path}

        label = next(
            (r["label"] for r in await self.list_repos() if r["path"] == path),
            Path(path).name,
        )

        _, branch = _git(path, "branch", "--show-current")

        return {
            "ok": True,
            "path": path,
            "label": label or Path(path).name,
            "current_branch": branch,
            "tracking": _tracking(path),
            "working_changes": _working_changes(path),
            "recent_commits": _recent_commits(path),
            "contributors": _contributors(path),
            "stale_branches": _stale_branch_details(path),
        }

    async def get_commits(
        self,
        path: Optional[str] = None,
        limit: int = 200,
        search: Optional[str] = None,
        authors: Optional[list[str]] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> list[dict]:
        """Commits across watched repos (or one repo if `path` given), newest
        first, each tagged with its repo and per-commit +/- stats.

        Optional filters: commit message (`search`, case-insensitive), a date
        range (`since`/`until`, `YYYY-MM-DD`, both inclusive), and `authors` -
        an EXACT display-name match against ANY of the given users."""
        repos = await self.list_repos()
        if path:
            repos = [r for r in repos if r["path"] == path]

        per = limit if path else max(60, limit)   # per-repo cap before the merge
        # An author filter is an EXACT display-name match done in Python (git's
        # --author is a loose regex over "Name <email>"); fetch enough to not
        # miss their older commits before capping.
        if authors:
            per = 5000
        collected: list[dict] = []
        for r in repos:
            p = r["path"]
            label = r["label"] or Path(p).name
            if not _is_repo(p):
                continue
            args = [
                "log", f"-n{per}", "--date=format:%Y-%m-%d %H:%M",
                "--pretty=format:%x1e%H%x1f%h%x1f%an%x1f%ae%x1f%ad%x1f%ar%x1f%s",
                "--shortstat",
            ]
            if since:
                args += ["--since", since]
            if until:
                # make the end date inclusive when a bare date is given
                args += ["--until", until + (" 23:59:59" if len(until) == 10 else "")]
            if search:
                args += ["--grep", search, "-i"]
            code, out = _git(p, *args, timeout=15)
            if code == 0 and out:
                collected += _parse_commit_log(p, label, out)

        if authors:
            aset = set(authors)
            collected = [c for c in collected if c["author"] in aset]

        # date format 'YYYY-MM-DD HH:MM' sorts lexicographically = chronologically
        collected.sort(key=lambda c: c["date"], reverse=True)
        return collected[:limit]

    async def get_authors(self, path: Optional[str] = None) -> list[dict]:
        """Distinct commit authors across watched repos (or one), with counts."""
        repos = await self.list_repos()
        if path:
            repos = [r for r in repos if r["path"] == path]

        counts: dict[str, list] = {}   # name -> [count, email]
        for r in repos:
            p = r["path"]
            if not _is_repo(p):
                continue
            code, out = _git(p, "log", "--pretty=format:%an\x1f%ae", timeout=15)
            if code != 0 or not out:
                continue
            for line in out.split("\n"):
                parts = line.split("\x1f")
                name = parts[0].strip()
                if not name:
                    continue
                email = parts[1] if len(parts) > 1 else ""
                if name not in counts:
                    counts[name] = [0, email]
                counts[name][0] += 1

        authors = [{"author": n, "email": c[1], "commits": c[0]} for n, c in counts.items()]
        authors.sort(key=lambda a: a["commits"], reverse=True)
        return authors

    async def get_commit(self, path: str, sha: str) -> dict:
        """Full detail for a single commit: metadata, the complete message body,
        and the list of files changed with per-file +/- stats."""
        if not _is_repo(path):
            return {"ok": False, "error": "not a git repository"}

        fmt = "%H%x1f%h%x1f%an%x1f%ae%x1f%ad%x1f%ar%x1f%s%x1f%b"
        code, out = _git(path, "show", "-s", "--date=format:%Y-%m-%d %H:%M", f"--format={fmt}", sha)
        if code != 0 or not out:
            return {"ok": False, "error": "commit not found"}
        f = out.split("\x1f")
        if len(f) < 7:
            return {"ok": False, "error": "parse error"}
        full, short, an, ae, ad, ar, subj = f[0], f[1], f[2], f[3], f[4], f[5], f[6]
        body = (f[7] if len(f) > 7 else "").strip()

        files = []
        code, fo = _git(path, "show", sha, "--numstat", "--format=%x1e")
        if code == 0 and fo:
            for line in fo.splitlines():
                parts = line.split("\t")
                if len(parts) == 3 and (parts[0].isdigit() or parts[0] == "-"):
                    ins, dels, fname = parts
                    files.append({
                        "file": fname,
                        "insertions": 0 if ins == "-" else int(ins),
                        "deletions": 0 if dels == "-" else int(dels),
                    })

        label = next((r["label"] for r in await self.list_repos() if r["path"] == path), Path(path).name)
        return {
            "ok": True, "hash": short, "full_hash": full,
            "author": an, "email": ae, "date": ad, "relative": ar,
            "subject": subj, "body": body, "files": files,
            "repo": label or Path(path).name, "repo_path": path,
        }

    async def commit_bodies(
        self,
        path: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        search: Optional[str] = None,
    ) -> dict:
        """Map full_hash → full message body for commits matching the (non-author)
        filters. One `git log` per repo: used to enrich the detailed export."""
        repos = await self.list_repos()
        if path:
            repos = [r for r in repos if r["path"] == path]
        bodies: dict[str, str] = {}
        for r in repos:
            p = r["path"]
            if not _is_repo(p):
                continue
            args = ["log", "-n5000", "--pretty=format:%H%x1f%b%x1e"]
            if since:
                args += ["--since", since]
            if until:
                args += ["--until", until + (" 23:59:59" if len(until) == 10 else "")]
            if search:
                args += ["--grep", search, "-i"]
            code, out = _git(p, *args, timeout=20)
            if code != 0 or not out:
                continue
            for rec in out.split("\x1e"):
                rec = rec.strip("\n")
                if not rec.strip():
                    continue
                i = rec.find("\x1f")
                if i == -1:
                    continue
                bodies[rec[:i]] = rec[i + 1:].strip()
        return bodies


git_service = GitService()
