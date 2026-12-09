"""PR Reviewer: reviews a branch, your uncommitted work, or one commit in an Orbit project.

Two layers:
- Quick checks run locally on every review, with or without AI: leaked secrets, merge-conflict
  markers, debug statements, new TODOs and very large changes.
- The AI review (Gemini through the LLM gateway) returns a verdict, risk, findings anchored to
  file and line, tests to add, and a PR title and description.

Files that look like secrets (.env, keys, credentials) are never sent to the AI, and neither are
lockfiles, minified or generated files. Only repos that are Orbit projects can be reviewed.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from fnmatch import fnmatch
from typing import Optional

import aiosqlite

from database import DB_PATH
from services.git_service import _git, _is_repo
from services.tools_common import AiUnavailable, ai_json, clean_text

MODES = ("branch", "working", "commit")
SEVERITIES = ("blocker", "major", "minor", "nit")
CATEGORIES = ("bug", "security", "performance", "reliability", "readability", "tests", "style", "docs")

_REF_RE = re.compile(r"^[A-Za-z0-9._/@{}~^+-]{1,200}$")
_SHA_RE = re.compile(r"^[0-9a-fA-F]{4,64}$")

_NOISE = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock", "go.sum",
          "composer.lock", "Gemfile.lock", "uv.lock", "Pipfile.lock", "*.min.js", "*.min.css", "*.map",
          "*.snap", "dist/*", "build/*", "*/dist/*", "*/build/*", "vendor/*", "*/vendor/*",
          "node_modules/*", "*/node_modules/*", "*.pb.go", "*_pb2.py", "*.generated.*")
_SECRET_FILES = (".env", ".env.*", "*/.env", "*/.env.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks",
                 "id_rsa*", "*/id_rsa*", "id_ed25519*", "*/id_ed25519*", "*credentials*.json",
                 "*service-account*.json", "*secrets*.y*ml", "*.keystore", ".npmrc", "*/.npmrc", ".pypirc")
_SAFE_ENV = (".env.example", ".env.sample", ".env.template")

_UI_FILE_LIMIT = 80_000       # characters of patch kept per file for the diff viewer
_UI_TOTAL_LIMIT = 1_500_000
_AI_FILE_LIMIT = 24_000       # characters of annotated diff per file sent to the AI
_AI_TOTAL_LIMIT = 140_000
_UNTRACKED_MAX = 200_000      # bytes; bigger untracked files are listed but not shown


def classify_path(path: str) -> Optional[str]:
    """'secret' or 'noise' when a file should not go to the AI, else None."""
    p = path.replace("\\", "/")
    base = p.rsplit("/", 1)[-1]
    if base in _SAFE_ENV:
        return None
    if any(fnmatch(p, pat) or fnmatch(base, pat) for pat in _SECRET_FILES):
        return "secret"
    if any(fnmatch(p, pat) or fnmatch(base, pat) for pat in _NOISE):
        return "noise"
    return None


def valid_ref(ref: str) -> bool:
    return bool(ref) and not ref.startswith("-") and ".." not in ref and bool(_REF_RE.match(ref))


# ── diff parsing ──────────────────────────────────────────────────────────────

@dataclass
class FileDiff:
    path: str
    old_path: str = ""
    status: str = "modified"          # added | modified | deleted | renamed
    binary: bool = False
    additions: int = 0
    deletions: int = 0
    lines: list = field(default_factory=list)   # raw patch lines (from the first @@)
    skip: Optional[str] = None                  # secret | noise | binary

    def to_dict(self, patch_limit: int) -> dict:
        patch = "\n".join(self.lines)
        truncated = len(patch) > patch_limit
        return {
            "path": self.path, "old_path": self.old_path, "status": self.status, "binary": self.binary,
            "additions": self.additions, "deletions": self.deletions, "skip": self.skip,
            "patch": "" if self.skip == "secret" else patch[:patch_limit], "truncated": truncated,
        }


_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_diff(text: str) -> list[FileDiff]:
    files: list[FileDiff] = []
    cur: Optional[FileDiff] = None
    in_hunks = False
    for line in text.splitlines():
        if line.startswith("diff --git "):
            m = re.match(r'^diff --git "?a/(.+?)"? "?b/(.+?)"?$', line)
            a, b = (m.group(1), m.group(2)) if m else ("", line[11:])
            cur = FileDiff(path=b, old_path=a if a != b else "")
            files.append(cur)
            in_hunks = False
            continue
        if cur is None:
            continue
        if not in_hunks:
            if line.startswith("new file mode"):
                cur.status = "added"
            elif line.startswith("deleted file mode"):
                cur.status = "deleted"
            elif line.startswith("rename from "):
                cur.status, cur.old_path = "renamed", line[12:]
            elif line.startswith("rename to "):
                cur.path = line[10:]
            elif line.startswith("Binary files") or line.startswith("GIT binary patch"):
                cur.binary = True
            elif line.startswith("+++ ") and line[4:] != "/dev/null":
                cur.path = line[6:] if line.startswith("+++ b/") else cur.path
            elif line.startswith("@@"):
                in_hunks = True
        if in_hunks:
            cur.lines.append(line)
            if line.startswith("+") and not line.startswith("+++"):
                cur.additions += 1
            elif line.startswith("-") and not line.startswith("---"):
                cur.deletions += 1
    for f in files:
        f.skip = classify_path(f.path) or ("binary" if f.binary else None)
    return files


def added_lines(f: FileDiff):
    """Yield (new_line_number, text) for every added line."""
    new_no = 0
    for line in f.lines:
        m = _HUNK_RE.match(line)
        if m:
            new_no = int(m.group(3))
            continue
        if line.startswith("+"):
            yield new_no, line[1:]
            new_no += 1
        elif line.startswith("-") or line.startswith("\\"):
            continue
        else:
            new_no += 1


def annotate_for_ai(f: FileDiff, limit: int) -> str:
    """Diff lines prefixed with new-file line numbers, so findings can cite real lines."""
    out, new_no, size = [], 0, 0
    for line in f.lines:
        m = _HUNK_RE.match(line)
        if m:
            new_no = int(m.group(3))
            row = line
        elif line.startswith("+"):
            row = f"{new_no:>5} +{line[1:]}"
            new_no += 1
        elif line.startswith("-"):
            row = f"      -{line[1:]}"
        elif line.startswith("\\"):
            continue
        else:
            row = f"{new_no:>5}  {line[1:] if line.startswith(' ') else line}"
            new_no += 1
        size += len(row) + 1
        if size > limit:
            out.append("      ... (rest of this file's diff omitted for length)")
            break
        out.append(row)
    return "\n".join(out)


# ── quick checks (deterministic) ──────────────────────────────────────────────

_SECRET_PATTERNS = [
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Private key", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9_\-]{32,}")),
    ("Hard-coded credential", re.compile(
        r"(?i)\b(api[_-]?key|secret|passwd|password|access[_-]?token|auth[_-]?token|client[_-]?secret)\b"
        r"\s*[:=]\s*['\"][^'\"\s]{8,}['\"]")),
]
_DEBUG_PATTERNS = [
    (re.compile(r"\bconsole\.(log|debug)\("), ("js", "jsx", "ts", "tsx", "mjs", "cjs", "vue", "svelte", "html")),
    (re.compile(r"^\s*debugger;?\s*$"), ("js", "jsx", "ts", "tsx", "mjs", "cjs", "vue", "svelte")),
    (re.compile(r"\b(pdb\.set_trace|ipdb\.set_trace)\(\)|^\s*breakpoint\(\)"), ("py",)),
    (re.compile(r"^\s*print\("), ("py",)),
    (re.compile(r"\bbinding\.pry\b"), ("rb",)),
    (re.compile(r"\b(var_dump|dd)\("), ("php",)),
    (re.compile(r"\bfmt\.Print(ln|f)?\("), ("go",)),
]
_TODO_RE = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")
_CONFLICT_RE = re.compile(r"^(<{7}|>{7})( |$)|^={7}$")
_TEST_HINT = re.compile(r"(^|/)(tests?|__tests__|spec)(/|$)|(_test|\.test|\.spec|_spec)\.[a-z]+$|(^|/)test_[^/]+$")


def quick_checks(files: list[FileDiff]) -> list[dict]:
    found: list[dict] = []

    def add(sev, cat, f, line, title, detail):
        found.append({"severity": sev, "category": cat, "file": f.path, "line": line,
                      "title": title, "detail": detail, "suggestion": "", "source": "check"})

    code_changed = tests_changed = False
    for f in files:
        if f.status != "deleted" and f.skip == "secret":
            add("blocker", "security", f, 0, "Secret file in the change",
                f"{f.path} looks like a secrets file. It was not sent to the AI. Make sure it is meant to be committed.")
        if f.skip or f.binary:
            continue
        ext = f.path.rsplit(".", 1)[-1].lower() if "." in f.path else ""
        if _TEST_HINT.search(f.path):
            tests_changed = True
        elif ext in ("py", "js", "jsx", "ts", "tsx", "go", "rb", "java", "kt", "rs", "php", "cs", "swift", "c", "cpp", "vue", "svelte"):
            code_changed = True
        counts = {"secret": 0, "debug": 0, "todo": 0, "conflict": 0}
        for no, text in added_lines(f):
            if counts["conflict"] < 3 and _CONFLICT_RE.match(text):
                counts["conflict"] += 1
                add("blocker", "bug", f, no, "Merge conflict marker", "A conflict marker was committed. Resolve the conflict and remove it.")
            if counts["secret"] < 3:
                for label, rx in _SECRET_PATTERNS:
                    if rx.search(text):
                        counts["secret"] += 1
                        add("blocker", "security", f, no, f"{label} in code",
                            "This added line looks like it contains a credential. Move it to an environment variable or secret store, and rotate it if it was pushed.")
                        break
            if counts["debug"] < 3:
                for rx, exts in _DEBUG_PATTERNS:
                    if ext in exts and rx.search(text):
                        counts["debug"] += 1
                        add("nit", "style", f, no, "Debug statement left in", f"`{text.strip()[:80]}` looks like leftover debugging.")
                        break
            if counts["todo"] < 3 and _TODO_RE.search(text):
                counts["todo"] += 1
                add("nit", "docs", f, no, "New TODO", f"`{text.strip()[:100]}`. Track it as a task so it does not get lost.")
        if f.additions > 800:
            add("minor", "readability", f, 0, "Very large change to one file",
                f"{f.additions} lines added. Consider splitting it so it is easier to review.")
    if code_changed and not tests_changed:
        found.append({"severity": "minor", "category": "tests", "file": "", "line": 0, "title": "No test changes",
                      "detail": "Code changed but no test files did. Check whether the change needs tests.",
                      "suggestion": "", "source": "check"})
    return found


# ── collecting the change ─────────────────────────────────────────────────────

async def allowed_repos() -> dict[str, str]:
    """Orbit projects that have a git repo: {path: project name}."""
    from services.project_service import list_projects
    out = {}
    for p in await list_projects():
        path = p.get("repo_path") or p.get("folder_path")
        if path and p.get("has_repo") and p.get("status") != "removed":
            out[os.path.realpath(path)] = p.get("name") or os.path.basename(path)
    return out


def _default_base(repo: str, current: str) -> str:
    code, out = _git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if code == 0 and out:
        return out
    for name in ("origin/main", "origin/master", "origin/develop", "main", "master", "develop"):
        if name != current and _git(repo, "rev-parse", "--verify", "--quiet", name)[0] == 0:
            return name
    return ""


def branches(repo: str) -> dict:
    if not os.path.isdir(repo) or not _is_repo(repo):
        raise ValueError("That folder is not a git repository.")
    current = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")[1]
    _, local = _git(repo, "for-each-ref", "--sort=-committerdate", "--format=%(refname:short)", "refs/heads")
    _, remote = _git(repo, "for-each-ref", "--sort=-committerdate", "--format=%(refname:short)", "refs/remotes")
    _, log = _git(repo, "log", "-n", "30", "--format=%h\x1f%s\x1f%ad\x1f%an", "--date=short")
    _, status = _git(repo, "status", "--porcelain", strip=False)
    return {
        "current": current,
        "default_base": _default_base(repo, current),
        "local": [b for b in local.splitlines() if b][:200],
        "remote": [b for b in remote.splitlines() if b and not b.endswith("/HEAD")][:200],
        "commits": [dict(zip(("sha", "subject", "date", "author"), l.split("\x1f"))) for l in log.splitlines() if l.count("\x1f") == 3],
        "dirty": len([l for l in status.splitlines() if l.strip()]),
    }


def _untracked(repo: str) -> list[FileDiff]:
    _, out = _git(repo, "ls-files", "--others", "--exclude-standard")
    files = []
    for rel in [l for l in out.splitlines() if l][:200]:
        f = FileDiff(path=rel, status="added")
        full = os.path.join(repo, rel)
        try:
            size = os.path.getsize(full)
            with open(full, "rb") as fh:
                raw = fh.read(_UNTRACKED_MAX)
        except OSError:
            continue
        if b"\0" in raw[:8000] or size > _UNTRACKED_MAX:
            f.binary = size > _UNTRACKED_MAX or b"\0" in raw[:8000]
        else:
            body = raw.decode("utf-8", errors="replace").splitlines()
            f.lines = [f"@@ -0,0 +1,{len(body)} @@"] + ["+" + l for l in body]
            f.additions = len(body)
        f.skip = classify_path(rel) or ("binary" if f.binary else None)
        files.append(f)
    return files


def collect(repo: str, mode: str, base: str = "", head: str = "") -> dict:
    if mode not in MODES:
        raise ValueError("Unknown review mode.")
    diff_args = ["diff", "--no-color", "--no-ext-diff", "-M", "--unified=3"]
    commits: list[dict] = []
    if mode == "branch":
        head = head or _git(repo, "rev-parse", "--abbrev-ref", "HEAD")[1]
        if not valid_ref(base) or not valid_ref(head):
            raise ValueError("Pick a valid base and head branch.")
        for r in (base, head):
            if _git(repo, "rev-parse", "--verify", "--quiet", r + "^{commit}")[0] != 0:
                raise ValueError(f"Branch or ref not found: {r}")
        code, text = _git(repo, *diff_args, f"{base}...{head}", strip=False, timeout=60)
        _, log = _git(repo, "log", "-n", "150", "--format=%h\x1f%an\x1f%ad\x1f%s", "--date=short", f"{base}..{head}")
        commits = [dict(zip(("sha", "author", "date", "subject"), l.split("\x1f"))) for l in log.splitlines() if l.count("\x1f") == 3]
        files = parse_diff(text) if code == 0 else []
    elif mode == "commit":
        if not _SHA_RE.match(head or "") and not valid_ref(head or ""):
            raise ValueError("Pick a commit to review.")
        if _git(repo, "rev-parse", "--verify", "--quiet", head + "^{commit}")[0] != 0:
            raise ValueError(f"Commit not found: {head}")
        code, text = _git(repo, "show", "--no-color", "--no-ext-diff", "-M", "--unified=3", "--format=", head, strip=False, timeout=60)
        _, log = _git(repo, "log", "-n", "1", "--format=%h\x1f%an\x1f%ad\x1f%s", "--date=short", head)
        commits = [dict(zip(("sha", "author", "date", "subject"), l.split("\x1f"))) for l in log.splitlines() if l.count("\x1f") == 3]
        files = parse_diff(text) if code == 0 else []
        base = head + "^"
    else:  # working tree: staged + unstaged against HEAD, plus untracked files
        has_head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD")[0] == 0
        code, text = _git(repo, *diff_args, *(["HEAD"] if has_head else ["--cached"]), strip=False, timeout=60)
        files = (parse_diff(text) if code == 0 else []) + _untracked(repo)
        base, head = "HEAD", "working tree"
    return {"files": files, "commits": commits, "base": base, "head": head}


def _ai_context(files: list[FileDiff]) -> tuple[str, list[str], bool]:
    parts, sent, used, cut = [], [], 0, False
    for f in sorted(files, key=lambda x: (x.skip is not None, -(x.additions + x.deletions))):
        if f.skip or f.binary or not f.lines:
            continue
        chunk = f"### {f.path} ({f.status}, +{f.additions} -{f.deletions})\n" + annotate_for_ai(f, _AI_FILE_LIMIT)
        if used + len(chunk) > _AI_TOTAL_LIMIT:
            cut = True
            continue
        used += len(chunk)
        parts.append(chunk)
        sent.append(f.path)
    return "\n\n".join(parts), sent, cut


_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "summary": {"type": "STRING", "description": "2-4 plain sentences: what this change does and why it matters."},
        "verdict": {"type": "STRING", "enum": ["approve", "comment", "request_changes"]},
        "risk": {"type": "STRING", "enum": ["low", "medium", "high"]},
        "risk_reason": {"type": "STRING", "description": "One sentence on why the risk level fits."},
        "pr_title": {"type": "STRING", "description": "Conventional, specific PR title under 72 characters."},
        "pr_description": {"type": "STRING", "description": "Markdown with '## Summary', '## Changes' (bullets) and '## Testing' sections."},
        "findings": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "severity": {"type": "STRING", "enum": list(SEVERITIES)},
            "category": {"type": "STRING", "enum": list(CATEGORIES)},
            "file": {"type": "STRING"},
            "line": {"type": "INTEGER", "description": "New-file line number from the left column; 0 if not tied to a line."},
            "title": {"type": "STRING"},
            "detail": {"type": "STRING"},
            "suggestion": {"type": "STRING", "description": "Concrete fix; may include a short code snippet."},
        }, "required": ["severity", "category", "file", "line", "title", "detail", "suggestion"]}},
        "tests_to_add": {"type": "ARRAY", "items": {"type": "STRING"}},
        "strengths": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["summary", "verdict", "risk", "risk_reason", "pr_title", "pr_description", "findings", "tests_to_add", "strengths"],
}


def _validate_ai(raw: dict, paths: set[str]) -> dict:
    out = {
        "summary": clean_text(raw.get("summary"), 1500),
        "verdict": raw.get("verdict") if raw.get("verdict") in ("approve", "comment", "request_changes") else "comment",
        "risk": raw.get("risk") if raw.get("risk") in ("low", "medium", "high") else "medium",
        "risk_reason": clean_text(raw.get("risk_reason"), 400),
        "pr_title": clean_text(raw.get("pr_title"), 120),
        "pr_description": clean_text(raw.get("pr_description"), 8000),
        "tests_to_add": [clean_text(t, 300) for t in (raw.get("tests_to_add") or []) if str(t).strip()][:12],
        "strengths": [clean_text(t, 300) for t in (raw.get("strengths") or []) if str(t).strip()][:8],
        "findings": [],
    }
    for f in (raw.get("findings") or [])[:40]:
        if not isinstance(f, dict) or not str(f.get("title") or "").strip():
            continue
        path = str(f.get("file") or "").strip().lstrip("./")
        if path and path not in paths:
            match = [p for p in paths if p.endswith("/" + path) or path.endswith("/" + p)]
            path = match[0] if len(match) == 1 else ""
        try:
            line = max(0, int(f.get("line") or 0))
        except (TypeError, ValueError):
            line = 0
        out["findings"].append({
            "severity": f.get("severity") if f.get("severity") in SEVERITIES else "minor",
            "category": f.get("category") if f.get("category") in CATEGORIES else "readability",
            "file": path, "line": line if path else 0,
            "title": clean_text(f.get("title"), 160), "detail": clean_text(f.get("detail"), 1500),
            "suggestion": clean_text(f.get("suggestion"), 2000), "source": "ai",
        })
    rank = {s: i for i, s in enumerate(SEVERITIES)}
    out["findings"].sort(key=lambda x: (rank[x["severity"]], x["file"], x["line"]))
    return out


def _mode_text(mode: str, base: str, head: str) -> str:
    if mode == "branch":
        return f"Pull request: changes on `{head}` compared with `{base}`."
    if mode == "commit":
        return f"A single commit `{head}`."
    return "Uncommitted work in progress (staged, unstaged and new files) compared with HEAD."


async def review(repo: str, mode: str, base: str = "", head: str = "", focus: str = "", use_ai: bool = True) -> dict:
    repos = await allowed_repos()
    real = os.path.realpath(repo or "")
    if real not in repos:
        raise PermissionError("Only repositories that are Orbit projects can be reviewed.")
    project = repos[real]
    c = collect(real, mode, base, head)
    files: list[FileDiff] = c["files"]
    if not files:
        raise ValueError("There are no changes to review for this selection.")
    checks = quick_checks(files)
    adds = sum(f.additions for f in files)
    dels = sum(f.deletions for f in files)
    context, sent, cut = _ai_context(files)
    stats = {
        "files": len(files), "additions": adds, "deletions": dels, "commits": len(c["commits"]),
        "sent_to_ai": len(sent), "ai_truncated": cut,
        "skipped": [{"path": f.path, "reason": f.skip} for f in files if f.skip],
    }

    ai, ai_error = None, None
    if use_ai and context:
        commits_txt = "\n".join(f"- {x['sha']} {x['subject']}" for x in c["commits"][:60]) or "(none)"
        prompt = (
            "You are a senior software engineer doing a careful, constructive code review.\n"
            f"Repository: {project}. {_mode_text(mode, c['base'], c['head'])}\n"
            + (f"The author asked you to focus on: {focus.strip()[:500]}\n" if focus.strip() else "")
            + "\nReview for correctness bugs, security problems, error handling, performance, concurrency, "
            "API or data-contract breaks, missing tests and readability. Only report real issues you can point to in "
            "the diff, each tied to a file and the new-file line number shown in the left column. Do not invent code "
            "you cannot see; if something depends on code outside the diff, say so in the detail. Skip pure style "
            "nitpicks unless they hurt readability. Be specific and brief. No em dashes.\n"
            "Verdict: request_changes if there is any blocker or major issue; approve if only nits or nothing; "
            "otherwise comment.\n"
            "Also write a PR title and a PR description a teammate would be happy to read.\n\n"
            f"Commits:\n{commits_txt}\n\n"
            + (f"Note: {len(stats['skipped'])} files were not included (secrets, lockfiles, generated or binary).\n" if stats["skipped"] else "")
            + ("Note: some large files were left out to fit the review size.\n" if cut else "")
            + f"\nDiff (left column = new-file line number):\n{context}"
        )
        try:
            ai = _validate_ai(await ai_json(prompt, _SCHEMA, "pr-review", timeout=150, model_env="ORBIT_REVIEW_MODEL"),
                              {f.path for f in files})
        except AiUnavailable as e:
            ai_error = str(e)
        except Exception as e:  # keep the quick checks and the diff even when the AI fails
            ai_error = f"The AI review failed: {str(e).splitlines()[0] if str(e) else type(e).__name__}"
    elif use_ai:
        ai_error = "Nothing reviewable was left after skipping secret, generated and binary files."

    if ai:
        # Where the AI flagged the same spot, keep its richer explanation instead of the quick check.
        checks = [c for c in checks if not any(
            a["file"] == c["file"] and c["line"] and a["line"] and abs(a["line"] - c["line"]) <= 1 and a["category"] == c["category"]
            for a in ai["findings"])]
    total_ui, ui_files = 0, []
    for f in files:
        d = f.to_dict(_UI_FILE_LIMIT if total_ui < _UI_TOTAL_LIMIT else 0)
        total_ui += len(d["patch"])
        ui_files.append(d)

    blockers = sum(1 for x in checks if x["severity"] == "blocker")
    verdict = ai["verdict"] if ai else ("request_changes" if blockers else "comment")
    if blockers and verdict == "approve":
        verdict = "request_changes"
    risk = ai["risk"] if ai else ("high" if blockers else "")
    result = {"files": ui_files, "commits": c["commits"], "checks": checks, "ai": ai, "ai_error": ai_error, "focus": focus.strip()[:500]}
    title = (ai and ai["pr_title"]) or (c["commits"][0]["subject"] if c["commits"] else _mode_text(mode, c["base"], c["head"]))
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO tool_pr_reviews (project, repo_path, mode, base, head, verdict, risk, title, result, stats, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (project, real, mode, c["base"], c["head"], verdict, risk, title[:200], json.dumps(result), json.dumps(stats), now))
        rid = cur.lastrowid
        await db.execute("DELETE FROM tool_pr_reviews WHERE id NOT IN (SELECT id FROM tool_pr_reviews ORDER BY id DESC LIMIT 60)")
        await db.commit()
    return {"id": rid, "project": project, "repo_path": real, "mode": mode, "base": c["base"], "head": c["head"],
            "verdict": verdict, "risk": risk, "title": title, "stats": stats, "created_at": now, **result}


async def history(limit: int = 30) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT id, project, repo_path, mode, base, head, verdict, risk, title, stats, created_at "
            "FROM tool_pr_reviews ORDER BY id DESC LIMIT ?", (limit,))
        rows = await cur.fetchall()
    return [{**dict(r), "stats": json.loads(r["stats"] or "{}")} for r in rows]


async def get(rid: int) -> Optional[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM tool_pr_reviews WHERE id = ?", (rid,))
        r = await cur.fetchone()
    if not r:
        return None
    d = dict(r)
    return {**{k: d[k] for k in ("id", "project", "repo_path", "mode", "base", "head", "verdict", "risk", "title", "created_at")},
            "stats": json.loads(d["stats"] or "{}"), **json.loads(d["result"] or "{}")}


async def delete(rid: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM tool_pr_reviews WHERE id = ?", (rid,))
        await db.commit()
