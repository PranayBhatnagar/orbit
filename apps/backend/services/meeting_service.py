"""Meeting Notes: turns raw notes or a transcript into a summary, decisions, action items,
open questions and a follow-up email, and turns chosen action items into Orbit tasks.

Transcripts from Teams/Zoom/Meet (.vtt, .srt) are cleaned first: timestamps and cue numbers
are dropped and consecutive lines by the same speaker are merged. Without AI, simple rules
still pick up checkbox lines, "Action:", "TODO:", "Decision:" and questions.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import date, datetime, timedelta
from typing import Optional

import aiosqlite

from database import DB_PATH
from services.tools_common import AiUnavailable, ai_json, clean_text

PRIORITIES = ("high", "medium", "low")
_MAX_NOTES = 120_000

# ── transcripts ───────────────────────────────────────────────────────────────

_TS_LINE = re.compile(r"^\s*(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}\s*-->\s*(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}.*$")
_VOICE = re.compile(r"<v(?:\.[^ >]+)?\s+([^>]+)>(.*?)(?:</v>|$)", re.S)
_TAG = re.compile(r"</?[a-z][^>]*>", re.I)


def looks_like_transcript(text: str, filename: str = "") -> bool:
    if filename.lower().endswith((".vtt", ".srt")):
        return True
    head = text.lstrip()[:400]
    return head.startswith("WEBVTT") or bool(re.search(r"\d{2}:\d{2}[.,]\d{3}\s*-->", head))


def clean_transcript(text: str) -> str:
    """WebVTT/SRT to 'Speaker: words' lines, merging consecutive lines by the same speaker."""
    out: list[list[str]] = []   # [speaker, text]
    skipping_note = False
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            skipping_note = False
            continue
        if skipping_note:
            continue
        if line.startswith("WEBVTT") or line.isdigit() or _TS_LINE.match(line):
            continue
        if line.startswith(("NOTE", "STYLE", "REGION")):
            skipping_note = True
            continue
        speaker, words = "", line
        m = _VOICE.search(line)
        if m:
            speaker, words = m.group(1).strip(), m.group(2)
        else:
            m2 = re.match(r"^([A-Z][\w .'-]{1,40}):\s+(.+)$", line)
            if m2:
                speaker, words = m2.group(1).strip(), m2.group(2)
        words = re.sub(r"\s+", " ", _TAG.sub("", words)).strip()
        if not words:
            continue
        if out and (out[-1][0] == speaker or not speaker):
            out[-1][1] += " " + words
        else:
            out.append([speaker, words])
    return "\n".join(f"{s}: {w}" if s else w for s, w in out)


# ── rules-based fallback ──────────────────────────────────────────────────────

_ACTION_PATTERNS = [
    re.compile(r"^\s*[-*]?\s*\[ \]\s*(.+)$"),
    re.compile(r"^\s*[-*]?\s*(?:action(?:\s*item)?s?|todo|ai|next\s*steps?|follow[- ]?up)\s*[:\-]\s*(.+)$", re.I),
]
_DECISION = re.compile(r"^\s*[-*]?\s*(?:decision|decided|agreed)\s*[:\-]\s*(.+)$", re.I)
_OWNER = re.compile(r"^@?([A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)?)\s*(?::|will|to|->)\s+(.+)$")


def rules_extract(notes: str, me: str = "") -> dict:
    actions, decisions, questions = [], [], []
    first = (me or "").split(" ")[0].lower()
    for line in notes.splitlines():
        s = line.strip()
        if not s:
            continue
        d = _DECISION.match(s)
        if d:
            decisions.append(d.group(1).strip())
            continue
        hit = next((m for m in (p.match(s) for p in _ACTION_PATTERNS) if m), None)
        if hit:
            task, owner = hit.group(1).strip(), ""
            o = _OWNER.match(task)
            if o:
                owner, task = o.group(1), o.group(2).strip()
            mine = bool(first) and (owner.lower().startswith(first) or owner.lower() in ("me", "i"))
            actions.append({"task": task[:200], "owner": owner, "due_date": "", "priority": "medium",
                            "mine": mine or not owner, "notes": ""})
        elif s.endswith("?") and len(s) > 12:
            questions.append(s.lstrip("-* ").strip())
    return {"summary": "", "decisions": decisions[:30], "action_items": actions[:60],
            "open_questions": questions[:20], "follow_up": {"subject": "", "body": ""}, "topics": []}


# ── AI ────────────────────────────────────────────────────────────────────────

_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING", "description": "Short meeting title if none was given."},
        "summary": {"type": "STRING", "description": "Markdown bullet list, 3-7 bullets, of what was discussed and concluded."},
        "topics": {"type": "ARRAY", "items": {"type": "STRING"}},
        "decisions": {"type": "ARRAY", "items": {"type": "STRING"}},
        "action_items": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "task": {"type": "STRING", "description": "Short, actionable, starts with a verb."},
            "owner": {"type": "STRING", "description": "Person responsible, as named in the notes; empty if unclear."},
            "due_date": {"type": "STRING", "description": "YYYY-MM-DD if a deadline was stated or clearly implied; else empty."},
            "priority": {"type": "STRING", "enum": list(PRIORITIES)},
            "mine": {"type": "BOOLEAN", "description": "True if the owner is the user."},
            "notes": {"type": "STRING", "description": "One line of context from the meeting."},
        }, "required": ["task", "owner", "due_date", "priority", "mine", "notes"]}},
        "open_questions": {"type": "ARRAY", "items": {"type": "STRING"}},
        "follow_up": {"type": "OBJECT", "properties": {
            "subject": {"type": "STRING"}, "body": {"type": "STRING", "description": "Plain-text recap email to attendees."}},
            "required": ["subject", "body"]},
    },
    "required": ["title", "summary", "topics", "decisions", "action_items", "open_questions", "follow_up"],
}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate(raw: dict, meeting_date: str) -> dict:
    def strs(key, n, lim=400):
        return [clean_text(x, lim) for x in (raw.get(key) or []) if str(x).strip()][:n]

    try:
        anchor = date.fromisoformat(meeting_date)
    except ValueError:
        anchor = date.today()
    items = []
    for a in (raw.get("action_items") or [])[:60]:
        if not isinstance(a, dict) or not str(a.get("task") or "").strip():
            continue
        due = str(a.get("due_date") or "").strip()
        if not _DATE_RE.match(due):
            due = ""
        else:
            try:
                d = date.fromisoformat(due)
                if not (anchor - timedelta(days=31) <= d <= anchor + timedelta(days=400)):
                    due = ""
            except ValueError:
                due = ""
        items.append({
            "task": clean_text(a.get("task"), 200), "owner": clean_text(a.get("owner"), 80), "due_date": due,
            "priority": a.get("priority") if a.get("priority") in PRIORITIES else "medium",
            "mine": bool(a.get("mine")), "notes": clean_text(a.get("notes"), 400),
        })
    fu = raw.get("follow_up") or {}
    return {
        "title": clean_text(raw.get("title"), 160), "summary": clean_text(raw.get("summary"), 4000),
        "topics": strs("topics", 12, 80), "decisions": strs("decisions", 30), "action_items": items,
        "open_questions": strs("open_questions", 20),
        "follow_up": {"subject": clean_text(fu.get("subject"), 200), "body": clean_text(fu.get("body"), 6000)},
    }


def default_name() -> str:
    try:
        r = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip()
    except Exception:
        return ""


async def analyze(notes: str, title: str = "", meeting_date: str = "", attendees: str = "",
                  me: str = "", project: str = "", filename: str = "", meeting_id: Optional[int] = None) -> dict:
    notes = (notes or "").strip()
    if not notes:
        raise ValueError("Paste some notes or a transcript first.")
    source = "notes"
    if looks_like_transcript(notes, filename):
        notes, source = clean_transcript(notes), "transcript"
    notes = notes[:_MAX_NOTES]
    meeting_date = meeting_date if _DATE_RE.match(meeting_date or "") else date.today().isoformat()
    me = (me or default_name()).strip()[:80]

    ai_error, mode = None, "ai"
    prompt = (
        "You turn meeting notes into a crisp, accurate record. Use only what is in the notes; never invent "
        "owners, dates or decisions. No em dashes.\n"
        f"Today is {date.today().isoformat()}. The meeting happened on {meeting_date} "
        f"({datetime.fromisoformat(meeting_date).strftime('%A')}). Resolve relative deadlines such as 'by Friday' or "
        "'next week' against the meeting date.\n"
        + (f"The user (the person reading this) is {me}. Mark an action item as mine when its owner is {me}, their first "
           "name, or 'me'/'I' in notes the user wrote.\n" if me else "")
        + (f"Meeting title: {title}\n" if title else "")
        + (f"Attendees: {attendees}\n" if attendees else "")
        + (f"Project: {project}\n" if project else "")
        + "Priority: high for blockers or anything due within two days, low for nice-to-haves, otherwise medium.\n"
        "The follow-up email should be short, friendly and list decisions and action items with owners.\n\n"
        f"Notes ({source}):\n{notes}"
    )
    try:
        result = _validate(await ai_json(prompt, _SCHEMA, "meeting-notes", timeout=120), meeting_date)
    except AiUnavailable as e:
        ai_error, mode = str(e), "rules"
        result = rules_extract(notes, me)
    except Exception as e:
        ai_error, mode = f"The AI step failed: {str(e).splitlines()[0] if str(e) else type(e).__name__}", "rules"
        result = rules_extract(notes, me)
    title = title.strip() or result.get("title") or f"Meeting on {meeting_date}"
    result.update({"mode": mode, "ai_error": ai_error, "me": me})
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        if meeting_id:
            await db.execute(
                "UPDATE tool_meetings SET title=?, meeting_date=?, project=?, attendees=?, notes=?, result=?, source=?, updated_at=? WHERE id=?",
                (title, meeting_date, project or "", attendees or "", notes, json.dumps(result), source, now, meeting_id))
            mid = meeting_id
        else:
            cur = await db.execute(
                "INSERT INTO tool_meetings (title, meeting_date, project, attendees, notes, result, source, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (title, meeting_date, project or "", attendees or "", notes, json.dumps(result), source, now, now))
            mid = cur.lastrowid
        await db.commit()
    return await get(mid)


def _row(r) -> dict:
    d = dict(r)
    d["result"] = json.loads(d.get("result") or "{}")
    return d


async def get(mid: int) -> Optional[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM tool_meetings WHERE id = ?", (mid,))
        r = await cur.fetchone()
    return _row(r) if r else None


async def list_meetings(limit: int = 100) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT id, title, meeting_date, project, result, created_at, updated_at FROM tool_meetings "
            "ORDER BY meeting_date DESC, id DESC LIMIT ?", (limit,))
        rows = await cur.fetchall()
    out = []
    for r in rows:
        res = json.loads(r["result"] or "{}")
        items = res.get("action_items") or []
        out.append({"id": r["id"], "title": r["title"], "meeting_date": r["meeting_date"], "project": r["project"],
                    "actions": len(items), "added": sum(1 for a in items if a.get("task_id")),
                    "mine_open": sum(1 for a in items if a.get("mine") and not a.get("task_id")),
                    "updated_at": r["updated_at"]})
    return out


async def update(mid: int, title: Optional[str] = None, result: Optional[dict] = None) -> Optional[dict]:
    cur_m = await get(mid)
    if not cur_m:
        return None
    new_title = (title or cur_m["title"]).strip()[:200]
    new_result = cur_m["result"]
    if result is not None:
        keep = {k: new_result.get(k) for k in ("mode", "ai_error", "me")}
        new_result = {**result, **{k: v for k, v in keep.items() if v is not None}}
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE tool_meetings SET title=?, result=?, updated_at=? WHERE id=?",
                         (new_title, json.dumps(new_result), time.time(), mid))
        await db.commit()
    return await get(mid)


async def delete(mid: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM tool_meetings WHERE id = ?", (mid,))
        await db.commit()


def due_timestamp(due: str) -> Optional[float]:
    """A YYYY-MM-DD deadline becomes 5 pm local time that day."""
    if not _DATE_RE.match(due or ""):
        return None
    d = date.fromisoformat(due)
    return datetime(d.year, d.month, d.day, 17, 0).timestamp()


async def create_tasks(mid: int, items: list[dict]) -> dict:
    """Create Orbit tasks for the chosen action items (by index) and remember their task ids."""
    from services.project_service import restore_project
    from services.task_service import task_service

    m = await get(mid)
    if not m:
        raise LookupError("Meeting not found.")
    actions = m["result"].get("action_items") or []
    created = []
    for it in items:
        idx = it.get("index")
        if not isinstance(idx, int) or not (0 <= idx < len(actions)):
            continue
        a = {**actions[idx], **{k: it[k] for k in ("task", "owner", "due_date", "priority", "notes") if k in it}}
        if a.get("task_id"):
            continue
        title = (a.get("task") or "").strip()[:200]
        if not title:
            continue
        notes = f"From meeting: {m['title']} ({m['meeting_date']})"
        if a.get("owner"):
            notes += f"\nOwner: {a['owner']}"
        if a.get("notes"):
            notes += f"\n{a['notes']}"
        if m["project"]:
            await restore_project(m["project"])
        t = await task_service.create({
            "title": title, "notes": notes,
            "priority": a.get("priority") if a.get("priority") in PRIORITIES else "medium",
            "due_at": due_timestamp(a.get("due_date") or ""), "project": m["project"] or None, "tags": ["meeting"],
        })
        a["task_id"] = t["id"]
        actions[idx] = a
        created.append({"index": idx, "task_id": t["id"], "title": title})
    m["result"]["action_items"] = actions
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE tool_meetings SET result=?, updated_at=? WHERE id=?", (json.dumps(m["result"]), time.time(), mid))
        await db.commit()
    return {"created": created, "meeting": await get(mid)}


def to_markdown(m: dict) -> str:
    r = m.get("result") or {}
    lines = ["---", f"title: {m.get('title') or 'Meeting notes'}", f"date: {m.get('meeting_date') or ''}"]
    if m.get("project"):
        lines.append(f"subtitle: {m['project']}")
    lines += ["---", "", f"# {m.get('title') or 'Meeting notes'}", ""]
    meta = [x for x in (m.get("meeting_date"), m.get("project") and f"Project: {m['project']}",
                        m.get("attendees") and f"Attendees: {m['attendees']}") if x]
    if meta:
        lines += ["_" + " · ".join(meta) + "_", ""]
    if r.get("summary"):
        lines += ["## Summary", "", r["summary"], ""]
    if r.get("decisions"):
        lines += ["## Decisions", ""] + [f"- {d}" for d in r["decisions"]] + [""]
    if r.get("action_items"):
        lines += ["## Action items", "", "| | Task | Owner | Due | Priority |", "| :-: | :--- | :--- | :--- | :--- |"]
        for a in r["action_items"]:
            cell = lambda s: str(s or "").replace("|", "\\|")
            lines.append(f"| {'x' if a.get('task_id') else ' '} | {cell(a.get('task'))} | {cell(a.get('owner'))} | "
                         f"{cell(a.get('due_date'))} | {cell(a.get('priority'))} |")
        lines.append("")
    if r.get("open_questions"):
        lines += ["## Open questions", ""] + [f"- {q}" for q in r["open_questions"]] + [""]
    return "\n".join(lines).rstrip() + "\n"
