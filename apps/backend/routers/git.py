from datetime import datetime
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from typing import List, Optional

from services.git_service import git_service

router = APIRouter(prefix="/git", tags=["git"])


class RepoAdd(BaseModel):
    path: str
    label: Optional[str] = None


class RepoRemove(BaseModel):
    path: str


@router.get("/status")
async def git_status():
    return await git_service.get_status()


@router.get("/details")
async def git_details(path: str):
    """Detailed insights for one repo: working changes, commits, contributors, stale branches."""
    return await git_service.get_details(path)


@router.get("/commits")
async def git_commits(
    path: Optional[str] = None,
    limit: int = 200,
    search: Optional[str] = None,
    author: Optional[List[str]] = Query(None),
    since: Optional[str] = None,
    until: Optional[str] = None,
):
    """All commits across watched repos (or one repo), newest first, with stats.
    Optional filters: search (message), author (repeatable — matches any),
    since/until (YYYY-MM-DD)."""
    commits = await git_service.get_commits(
        path=path or None,
        limit=min(max(limit, 1), 500),
        search=search or None,
        authors=author or None,
        since=since or None,
        until=until or None,
    )
    return {"commits": commits}


@router.get("/commits/authors")
async def git_commit_authors(path: Optional[str] = None):
    """Users who have commits across the watched repos (or one), with counts."""
    return {"authors": await git_service.get_authors(path=path or None)}


@router.get("/commit")
async def git_commit(path: str, hash: str):
    """Full detail for one commit: message body + files changed with stats."""
    return await git_service.get_commit(path, hash)


@router.get("/commits/export.md")
async def git_commits_export(
    path: Optional[str] = None,
    search: Optional[str] = None,
    author: Optional[List[str]] = Query(None),
    since: Optional[str] = None,
    until: Optional[str] = None,
    detail: bool = False,
    limit: int = 5000,
):
    """Export the filtered commits as Markdown (file download).
    `detail=true` produces a section per commit with the full message body;
    otherwise a compact table."""
    commits = await git_service.get_commits(
        path=path or None,
        limit=min(max(limit, 1), 5000),
        search=search or None,
        authors=author or None,
        since=since or None,
        until=until or None,
    )

    def cell(s) -> str:
        return str(s).replace("|", "\\|").replace("\n", " ").strip()

    filters = " · ".join([
        f"Repo: {path or 'All'}",
        f"Users: {', '.join(author) if author else 'All'}",
        f"Since: {since or '—'}",
        f"Until: {until or '—'}",
        f"Search: {search}" if search else "Search: —",
    ])
    gen = datetime.now().strftime("%Y-%m-%d %H:%M")

    def changes(c) -> str:
        chg = []
        if c["insertions"]:
            chg.append(f"+{c['insertions']}")
        if c["deletions"]:
            chg.append(f"-{c['deletions']}")
        return " ".join(chg) or "—"

    if detail:
        bodies = await git_service.commit_bodies(
            path=path or None, since=since or None, until=until or None, search=search or None,
        )
        lines = [
            "# Orbit — Commit Export (Detailed)",
            "",
            f"_Generated {gen} · {len(commits)} commits_  ",
            f"_Filters — {filters}_",
            "",
        ]
        for c in commits:
            lines.append(f"### {c['subject']}")
            lines.append(f"`{c['hash']}` · {c['author']} · {c['date']} · {c['repo']} · {changes(c)}")
            body = (bodies.get(c["full_hash"]) or "").strip()
            if body:
                lines += ["", body]
            lines += ["", "---", ""]
        md = "\n".join(lines) + "\n"
        fname = f"orbit-commits-detailed-{datetime.now().strftime('%Y%m%d')}.md"
    else:
        lines = [
            "# Orbit — Commit Export",
            "",
            f"_Generated {gen} · {len(commits)} commits_  ",
            f"_Filters — {filters}_",
            "",
            "| Date | Repo | Author | Commit | Message | Changes |",
            "|------|------|--------|--------|---------|---------|",
        ]
        for c in commits:
            lines.append(
                f"| {c['date']} | {cell(c['repo'])} | {cell(c['author'])} | "
                f"`{c['hash']}` | {cell(c['subject'])} | {changes(c)} |"
            )
        md = "\n".join(lines) + "\n"
        fname = f"orbit-commits-{datetime.now().strftime('%Y%m%d')}.md"

    return PlainTextResponse(
        md, media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/repos")
async def list_repos():
    return await git_service.list_repos()


@router.post("/repos", status_code=201)
async def add_repo(body: RepoAdd):
    try:
        added = await git_service.add_repo(body.path, body.label)
        from services.project_service import restore_project
        await restore_project(added.get("label"))
        return added
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/repos")
async def remove_repo(body: RepoRemove):
    await git_service.remove_repo(body.path)
    return {"removed": body.path}
