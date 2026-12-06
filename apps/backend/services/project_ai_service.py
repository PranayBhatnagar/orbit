"""
Project auto-fill: gathers real context (README, manifest files, recent commits, git history) from a
project's folder and asks the AI adapter to propose a description, stakeholder and the user's role.

- Contributors are computed from git history alone; the AI is never involved in who contributed.
- Only an allow-list of documentation/manifest files is read (never .env, keys or credentials).
- Nothing is saved here; the UI shows the proposal and the user decides what to keep.
- If the AI is not configured (or fails), a deterministic fallback fills what can honestly be derived.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Optional

from services.git_service import _git, _is_repo

logger = logging.getLogger(__name__)

_DOC_NAMES = ("README.md", "README.rst", "README.txt", "README", "readme.md", "Readme.md")
_EXTRA_DOCS = ("ARCHITECTURE.md", "CONTRIBUTING.md", "OVERVIEW.md", "docs/README.md", "docs/index.md", "docs/overview.md")
_MANIFESTS = ("package.json", "pyproject.toml", "setup.cfg", "Cargo.toml", "pom.xml", "go.mod", "composer.json", "requirements.txt")
_SKIP_DIRS = {"node_modules", "venv", ".venv", "__pycache__", "dist", "build", "target", ".git", ".idea", ".vscode"}
_PER_FILE = 5000
_TOTAL = 14000

_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "description": {"type": "STRING", "description": "2-3 plain sentences on what the project is and does."},
        "stakeholder": {"type": "STRING", "description": "Who the project is for (client, team or product owner) ONLY if the files say so; otherwise an empty string."},
        "current_role": {"type": "STRING", "description": "A short role label for the user (for example 'Backend engineer'), grounded in the evidence; otherwise an empty string."},
    },
    "required": ["description", "stakeholder", "current_role"],
}


def _read(path: str, limit: int) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read(limit)
    except OSError:
        return ""


def _identity(path: str) -> tuple[str, str]:
    return _git(path, "config", "user.name")[1], _git(path, "config", "user.email")[1]


def contributors(path: str, limit: int = 30) -> dict:
    """Everyone with commits on the current branch history, most active first (from `git log`)."""
    if not path or not os.path.isdir(path) or not _is_repo(path):
        return {"ok": False, "people": [], "total_commits": 0}
    code, out = _git(path, "log", "--use-mailmap", "--format=%aN\x1f%aE\x1f%ct", timeout=30)
    if code != 0 or not out:
        return {"ok": True, "people": [], "total_commits": 0}
    people: dict[str, dict] = {}
    total = 0
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) != 3:
            continue
        name, email, ts = parts
        key = email.strip().lower() or name.strip().lower()
        p = people.setdefault(key, {"name": name.strip(), "email": email.strip(), "commits": 0, "first": None, "last": None})
        p["commits"] += 1
        total += 1
        t = int(ts) if ts.isdigit() else 0
        p["first"] = t if p["first"] is None else min(p["first"], t)
        p["last"] = t if p["last"] is None else max(p["last"], t)
    my_name, my_email = _identity(path)
    ranked = sorted(people.values(), key=lambda x: -x["commits"])
    for p in ranked:
        p["share"] = round(p["commits"] * 100 / total) if total else 0
        p["is_you"] = bool(my_email and p["email"].lower() == my_email.lower()) or bool(my_name and p["name"] == my_name and not my_email)
    return {"ok": True, "people": ranked[:limit], "total_commits": total, "more": max(0, len(ranked) - limit)}


def _gather(path: str) -> tuple[str, list[str]]:
    """Collect a bounded, allow-listed text context. Returns (text, names of files used)."""
    used: list[str] = []
    chunks: list[str] = []
    budget = _TOTAL

    def add(title: str, text: str, label: str) -> None:
        nonlocal budget
        text = text.strip()
        if not text or budget <= 0:
            return
        text = text[: min(_PER_FILE, budget)]
        budget -= len(text)
        chunks.append(f"### {title}\n{text}")
        used.append(label)

    for n in _DOC_NAMES:
        fp = os.path.join(path, n)
        if os.path.isfile(fp):
            add(n, _read(fp, _PER_FILE), n)
            break
    for n in _EXTRA_DOCS:
        fp = os.path.join(path, n)
        if os.path.isfile(fp):
            add(n, _read(fp, 2500), n)
    for n in _MANIFESTS:
        fp = os.path.join(path, n)
        if os.path.isfile(fp):
            add(n, _read(fp, 1800 if n != "requirements.txt" else 900), n)
    try:
        names = sorted(e.name for e in os.scandir(path) if e.name not in _SKIP_DIRS and not e.name.startswith("."))
        add("Top-level files and folders", ", ".join(names[:80]), "folder layout")
    except OSError:
        pass
    code, subjects = _git(path, "log", "-n", "25", "--format=%s")
    if code == 0 and subjects:
        add("Recent commit messages", subjects, "recent commits")
    return "\n\n".join(chunks), used


def _first_paragraph(path: str) -> str:
    for n in _DOC_NAMES:
        fp = os.path.join(path, n)
        if not os.path.isfile(fp):
            continue
        text = _read(fp, 8000)
        # skip title lines, badges, html and code fences; take the first real paragraph
        paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
        for p in paras:
            if not p or p.startswith(("#", "![", "[![", "<", "```", "---", "===")) or len(p) < 40:
                continue
            p = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", p)    # markdown links -> text
            p = re.sub(r"[*_`]", "", p)
            return p[:420]
    return ""


def _role_from_git(path: str, people: dict) -> str:
    me = next((p for p in people.get("people", []) if p.get("is_you")), None)
    if not me or not people.get("total_commits"):
        return ""
    if me["share"] >= 60:
        return f"Lead contributor ({me['share']}% of commits)"
    if me["share"] >= 25:
        return f"Core contributor ({me['share']}% of commits)"
    return f"Contributor ({me['commits']} commits)"


async def autofill(name: str, path: Optional[str]) -> dict:
    from services.task_parser_service import task_parser_service as tp

    if not path or not os.path.isdir(path):
        raise ValueError("Link a folder to this project first, so there is something to read.")
    context, used = _gather(path)
    people = contributors(path)
    my_name, my_email = _identity(path)
    me = next((p for p in people.get("people", []) if p.get("is_you")), None)

    if not context.strip():
        raise ValueError("Nothing to read in this folder yet (no README or project files found).")

    result = {"description": "", "stakeholder": "", "current_role": ""}
    source = "deterministic"
    if tp.available():
        client = tp._get_client()
        if client is not None:
            evidence = ""
            if me:
                evidence = (f"The user is {my_name or me['name']}. In git they made {me['commits']} of {people['total_commits']} commits "
                            f"({me['share']}%). The top contributors are: "
                            + ", ".join(f"{p['name']} ({p['commits']})" for p in people["people"][:6]) + ".")
            prompt = (
                f"You are filling in a project card for a developer's workspace app. Project name: {name!r}.\n"
                "Use ONLY the material below. Do not invent clients, teams or titles: if the material does not "
                "say who the project is for, return an empty stakeholder; if the role cannot be grounded in the "
                "evidence, return an empty current_role. Write the description in plain, specific language "
                "(2-3 sentences, no marketing tone, no em dashes).\n\n"
                f"{evidence}\n\n{context}"
            )
            try:
                model = os.environ.get("VERTEX_AI_MODEL", "gemini-2.5-flash")
                resp = await tp._generate(client, model, prompt, schema=_SCHEMA, feature="project-autofill")
                raw = json.loads(resp.text)
                result = {k: str(raw.get(k) or "").strip().replace("—", ",")[:600] for k in result}
                source = "vertex_ai"
            except Exception:
                logger.exception("project autofill: AI call failed, using deterministic fallback")
    if source != "vertex_ai":
        result["description"] = _first_paragraph(path)
    if not result["current_role"]:
        # grounded fallback: the user's real share of the commit history
        result["current_role"] = _role_from_git(path, people)
    return {**result, "source": source, "files_used": used}
