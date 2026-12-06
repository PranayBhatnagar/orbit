"""
Upskill library — in-depth lessons for curriculum topics.

Lessons are Markdown files under apps/backend/library/week-NN/*.md, so content
can be reviewed/edited like code and new weeks are added by dropping files in.
Each file has a small front-matter block:

    ---
    id: w01-big-o
    title: Big-O and complexity intuition
    week: 1
    days: [1, 2]
    covers: ["1.2", "2.1"]          # plan tasks (day.taskIndex) this lesson teaches
    topics: ["Big-O notation; time and space complexity"]   # curriculum titles (exact)
    minutes: 40
    summary: One-line description
    ---

Reading a lesson earns no XP (passive consumption never does) — "studied" is
just a personal marker. XP still comes only from evidence-backed activity.
"""
from __future__ import annotations

import functools
import json
import re
import time
from pathlib import Path
from typing import Any

from services import upskill_core as K
from services import upskill_learning as L
from services.upskill_core import Err

LIB_DIR = Path(__file__).resolve().parents[1] / "library"
_FM = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)


def _parse_value(v: str) -> Any:
    v = v.strip()
    if v[:1] in "[{\"" or re.fullmatch(r"-?\d+", v):
        try:
            return json.loads(v)
        except ValueError:
            pass
    return v


def parse_lesson(path: Path) -> dict:
    m = _FM.match(path.read_text(encoding="utf-8"))
    if not m:
        raise ValueError(f"{path.name}: missing front matter")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            meta[k.strip()] = _parse_value(v)
    for req in ("id", "title", "week", "days", "covers", "topics", "minutes", "summary"):
        if req not in meta:
            raise ValueError(f"{path.name}: front matter missing '{req}'")
    sections, cur = [], None
    for line in m.group(2).splitlines():
        if line.startswith("## "):
            cur = {"title": line[3:].strip(), "lines": []}
            sections.append(cur)
        elif cur is not None:
            cur["lines"].append(line)
    out_sections, quiz, practice = [], [], []
    for s in sections:
        md = "\n".join(s["lines"]).strip()
        t = s["title"].lower()
        if t.startswith("recall check"):
            for qm in re.finditer(r"\*\*Q:\*\*\s*(.+?)\n\*\*A:\*\*\s*(.+?)(?=\n\n\*\*Q:|\Z)", md, re.S):
                quiz.append({"q": qm.group(1).strip(), "a": qm.group(2).strip()})
        elif t.startswith("practice"):
            practice = [re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", l).strip() for l in md.splitlines() if re.match(r"^\s*(?:[-*]|\d+\.)\s+", l)]
            out_sections.append({"title": s["title"], "md": md})
        else:
            out_sections.append({"title": s["title"], "md": md})
    meta.update({"sections": out_sections, "quiz": quiz, "practice": practice, "file": str(path.relative_to(LIB_DIR))})
    return meta


@functools.lru_cache(maxsize=1)
def _load(stamp: tuple) -> dict[str, dict]:
    lessons: dict[str, dict] = {}
    for p in sorted(LIB_DIR.glob("week-*/*.md")):
        les = parse_lesson(p)
        if les["id"] in lessons:
            raise ValueError(f"duplicate lesson id {les['id']}")
        lessons[les["id"]] = les
    return lessons


def lessons() -> dict[str, dict]:
    """Cached; reloads when any lesson file changes."""
    stamp = tuple(sorted((str(p), p.stat().st_mtime_ns) for p in LIB_DIR.glob("week-*/*.md")))
    return _load(stamp)


def _order(l: dict) -> tuple:
    """Teaching order = the order of the plan tasks a lesson covers (day, then task position)."""
    d, i = min(tuple(int(x) for x in c.split(".")) for c in l["covers"])
    return (l["week"], d, i, l["id"])


def _brief(l: dict, studied: dict) -> dict:
    return {k: l[k] for k in ("id", "title", "week", "days", "covers", "topics", "minutes", "summary")} | {
        "studied_at": studied.get(l["id"]), "quiz_count": len(l["quiz"]), "practice_count": len(l["practice"])}


async def index() -> dict:
    await L.ensure_seed()
    async with K.conn() as db:
        studied = {r["lesson_id"]: r["studied_at"] for r in await K.rows(db, "SELECT * FROM up_library_progress")}
    ls = sorted(lessons().values(), key=_order)
    weeks = sorted({l["week"] for l in ls})
    return {"lessons": [_brief(l, studied) for l in ls], "weeks_available": weeks,
            "studied": sum(1 for l in ls if l["id"] in studied), "total": len(ls)}


async def get(lesson_id: str) -> dict:
    await L.ensure_seed()
    les = lessons().get(lesson_id)
    if not les:
        raise Err("lesson not found", 404)
    async with K.conn() as db:
        studied = await K.val(db, "SELECT studied_at FROM up_library_progress WHERE lesson_id=?", (lesson_id,))
        titles = {t: await K.row(db, "SELECT id, title FROM up_topics WHERE title=? AND ord>=0", (t,)) for t in les["topics"]}
        days = await K.rows(db, "SELECT d.day_no, d.label, d.plan_text, s.scheduled_date FROM up_plan_days d JOIN up_day_state s "
                                "ON s.day_no=d.day_no WHERE d.day_no IN (%s)" % ",".join("?" * len(les["days"])), les["days"])
        plan = await K.rows(db, "SELECT day_no, tasks FROM up_plan_days WHERE day_no IN (%s)" % ",".join("?" * len(les["days"])), les["days"])
    tasks = {r["day_no"]: K.jloads(r["tasks"], []) for r in plan}
    covered = []
    for c in les["covers"]:
        d, i = (int(x) for x in c.split("."))
        covered.append({"ref": c, "day_no": d, "task": tasks.get(d, [])[i] if i < len(tasks.get(d, [])) else None})
    return {**les, "studied_at": studied, "topic_links": [t for t in titles.values() if t],
            "plan_days": days, "covered_tasks": covered}


async def set_studied(lesson_id: str, studied: bool) -> dict:
    await L.ensure_seed()
    if lesson_id not in lessons():
        raise Err("lesson not found", 404)
    async with K.conn() as db:
        if studied:
            await db.execute("INSERT INTO up_library_progress(lesson_id,studied_at,updated_at) VALUES(?,?,?) "
                             "ON CONFLICT(lesson_id) DO UPDATE SET updated_at=excluded.updated_at",
                             (lesson_id, K.today_s(), time.time()))
        else:
            await db.execute("DELETE FROM up_library_progress WHERE lesson_id=?", (lesson_id,))
    return {"lesson_id": lesson_id, "studied": studied}


async def for_day(db, day_no: int) -> list[dict]:
    studied = {r["lesson_id"]: r["studied_at"] for r in await K.rows(db, "SELECT * FROM up_library_progress")}
    return [_brief(l, studied) for l in sorted(lessons().values(), key=_order) if day_no in l["days"]]


async def for_topic(db, title: str) -> list[dict]:
    studied = {r["lesson_id"]: r["studied_at"] for r in await K.rows(db, "SELECT * FROM up_library_progress")}
    return [_brief(l, studied) for l in sorted(lessons().values(), key=_order) if title in l["topics"]]
