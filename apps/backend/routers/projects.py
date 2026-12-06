from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from fastapi import HTTPException

from services.project_service import (
    browse_folders,
    completed_tasks_for, create_project, link_folder, list_projects, open_project_folder, remove_project, save_project_meta,
    set_project_kind, set_project_status,
)

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectMetaUpdate(BaseModel):
    description: Optional[str] = None
    stakeholder: Optional[str] = None
    current_role: Optional[str] = None
    folder_path: Optional[str] = None


async def _project_path(name: str):
    for p in await list_projects():
        if p["name"].strip().lower() == name.strip().lower():
            return p.get("folder_path")
    return None


@router.get("/browse")
async def browse(path: Optional[str] = None, hidden: bool = False):
    """Folder listing for the in-app folder picker (folders only)."""
    return browse_folders(path, hidden)


@router.get("")
async def get_projects():
    """Watched Git repos joined with task counts, plus any task-only project
    names that don't (yet) correspond to a watched repo."""
    return await list_projects()


@router.patch("/{name}/meta")
async def update_project_meta(name: str, body: ProjectMetaUpdate):
    """Free-text context a project has no other source of truth for
    (description/stakeholder/current role) — everything else shown for a
    project (progress, git status, items worked on) is derived elsewhere."""
    fields = body.model_dump(exclude_none=True)
    link = None
    if "folder_path" in fields:
        try:
            link = await link_folder(name, fields.pop("folder_path"))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    meta = await save_project_meta(name, fields)   # an empty patch just returns the stored meta
    if link:
        meta = {**meta, "_link": {"is_git": link["is_git"], "watched": link["watched"]}}
    return meta


@router.get("/{name}/contributors")
async def project_contributors(name: str):
    """Who has committed to this project's repo or folder (from git history)."""
    from services.project_ai_service import contributors
    path = await _project_path(name)
    return contributors(path) if path else {"ok": False, "people": [], "total_commits": 0}


@router.post("/{name}/autofill")
async def project_autofill(name: str):
    """AI proposal for description / stakeholder / current role, from the README and other project files.
    Nothing is saved: the UI shows the proposal and the user saves what they want."""
    from services.project_ai_service import autofill
    try:
        return await autofill(name, await _project_path(name))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{name}/open")
async def open_project(name: str):
    """Open the project's folder (VS Code if installed, else the file manager)."""
    try:
        return await open_project_folder(name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class ProjectStatusUpdate(BaseModel):
    status: str


@router.patch("/{name}/status")
async def update_project_status(name: str, body: ProjectStatusUpdate):
    """Mark a project Currently Active ('active') or 'completed'."""
    try:
        return await set_project_status(name, body.status)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class ProjectCreate(BaseModel):
    name: str
    kind: str = "work"
    folder_path: Optional[str] = None
    description: Optional[str] = None
    stakeholder: Optional[str] = None
    current_role: Optional[str] = None


class AutofillPreview(BaseModel):
    name: str = ""
    folder_path: str


def _checked_folder(raw: str) -> str:
    import os
    path = os.path.abspath(os.path.expanduser((raw or "").strip()))
    if not (raw or "").strip() or not os.path.isdir(path):
        raise HTTPException(status_code=400, detail="Choose a folder first")
    return path


@router.post("/autofill")
async def autofill_preview(body: AutofillPreview):
    """AI proposal for a project that does not exist yet (the New project form): same as /{name}/autofill
    but driven by a folder path. Nothing is saved."""
    from services.project_ai_service import autofill
    try:
        return await autofill(body.name.strip() or "this project", _checked_folder(body.folder_path))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/contributors")
async def contributors_preview(path: str):
    """Git contributors of a folder (used by the New project form before the project exists)."""
    from services.project_ai_service import contributors
    return contributors(_checked_folder(path))


@router.post("", status_code=201)
async def new_project(body: ProjectCreate):
    """Create a project on its own: a name, Work or Personal, and optionally a folder or repo."""
    try:
        return await create_project(body.name, body.kind, body.folder_path or "", body.description or "",
                                    body.stakeholder or "", body.current_role or "")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class ProjectKindUpdate(BaseModel):
    kind: str


@router.patch("/{name}/kind")
async def update_project_kind(name: str, body: ProjectKindUpdate):
    """File a project under 'work' or 'personal'."""
    try:
        return await set_project_kind(name, body.kind)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{name}")
async def delete_project(name: str):
    """Remove a project from Orbit (stops watching its repo; never touches files)."""
    return await remove_project(name)


@router.get("/{name}/completed-tasks")
async def get_completed_tasks(name: str):
    """Backs the project details modal's "Items Worked On" — real completed
    tasks tagged to this project, most recent first."""
    return await completed_tasks_for(name)
