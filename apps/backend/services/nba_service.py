"""
Next Best Action engine. Rule-based priority scoring.

Aggregates signals from reminders, Git, and focus history to surface
the most important thing to work on right now.

Mode-aware: in Office mode it weights work (Git events rank higher and a
deep-work nudge appears in productive hours); in Home mode it weights personal
recovery (a "log off" / wind-down nudge and a break suggestion lead, Git sinks).
Reminders are shown in both modes (no per-mode filtering).
"""

import time
from datetime import datetime

import aiosqlite
from database import DB_PATH


def _active_mode() -> str:
    try:
        from services.mode_service import mode_service
        return mode_service.active
    except Exception:
        return "office"


async def get_suggestions() -> list[dict]:
    now = time.time()
    mode = _active_mode()
    suggestions: list[dict] = []

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # Overdue reminders. Highest urgency (both modes)
        cursor = await db.execute(
            """
            SELECT * FROM reminders
            WHERE dismissed = 0
              AND due_at < :now
              AND (snoozed_until IS NULL OR snoozed_until < :now)
            ORDER BY due_at ASC
            LIMIT 3
            """,
            {"now": now},
        )
        for row in await cursor.fetchall():
            mins_ago = max(1, int((now - row["due_at"]) / 60))
            suggestions.append({
                "type":         "overdue_reminder",
                "title":        row["title"],
                "body":         f"Overdue by {mins_ago}m",
                "priority":     "high",
                "score":        100 + min(50, mins_ago * 0.1),
                "action_url":   f"/reminders/{row['id']}/dismiss",
                "action_label": "Dismiss",
            })

        # Upcoming reminders within 90 minutes (both modes)
        cursor = await db.execute(
            """
            SELECT * FROM reminders
            WHERE dismissed = 0
              AND due_at BETWEEN :now AND :horizon
            ORDER BY due_at ASC
            LIMIT 3
            """,
            {"now": now, "horizon": now + 5400},
        )
        for row in await cursor.fetchall():
            mins = max(1, int((row["due_at"] - now) / 60))
            suggestions.append({
                "type":         "reminder",
                "title":        row["title"],
                "body":         f"Due in {mins}m",
                "priority":     row["priority"],
                "score":        80 - mins * 0.2,
                "action_url":   f"/reminders/{row['id']}/snooze",
                "action_label": "Snooze 10m",
            })

        # Unresolved git events from the last 24 hours.
        # Office weights these high; Home keeps them but ranks below recovery.
        cursor = await db.execute(
            """
            SELECT * FROM nba_events
            WHERE source = 'git'
              AND (action LIKE '%pull recommended%' OR action LIKE '%merge conflict%')
              AND resolved = 0
              AND created_at > :since
            ORDER BY created_at DESC
            LIMIT 3
            """,
            {"since": now - 86400},
        )
        for row in await cursor.fetchall():
            if mode == "home":
                score = 45 if row["priority"] == "high" else 30
            else:
                score = 60 if row["priority"] == "high" else 40
            suggestions.append({
                "type":         "git",
                "title":        row["action"],
                "body":         row["metadata"] or "",
                "priority":     row["priority"],
                "score":        score,
                "action_url":   f"/nba/events/{row['id']}/resolve",
                "action_label": "Resolve",
            })

    # Orbit Tasks. Overdue and due-soon-today tasks, scored by urgency + priority +
    # mode, each carrying an inspectable `reasons` list per the "expose why" requirement.
    # A blocked task (Phase 4 dependencies) is excluded entirely rather than merely
    # down-ranked, since it can't actually be started yet.
    from services.task_service import task_service
    try:
        from services.focus_service import focus_service
        focus_active = focus_service.is_active
    except Exception:
        focus_active = False

    overdue_tasks = [t for t in await task_service.overdue() if not t["blocked"]]
    due_soon_tasks = [t for t in await task_service.today() if t["urgency"] == "due_soon" and not t["blocked"]]

    for t in overdue_tasks[:3]:
        mins_ago = max(1, int((now - t["due_at"]) / 60))
        reasons = [f"overdue by {mins_ago}m", f"{t['priority']} priority"]
        score = 95 + (10 if t["priority"] == "high" else 0)
        if mode == "office" and t.get("repo_path"):
            reasons.append("linked to a watched repo, and you're in Office mode")
            score += 5
        if not focus_active:
            reasons.append("no active focus session")
        suggestions.append({
            "type":         "task",
            "title":        t["title"],
            "body":         f"Overdue by {mins_ago}m",
            "priority":     t["priority"],
            "score":        score,
            "action_url":   f"/tasks/{t['id']}/start",
            "action_label": "Start",
            "reasons":      reasons,
        })

    for t in due_soon_tasks[:3]:
        mins = max(1, int((t["due_at"] - now) / 60))
        reasons = [f"due in {mins}m", f"{t['priority']} priority"]
        score = 75 + (10 if t["priority"] == "high" else 0)
        if mode == "home":
            score -= 15
            reasons.append("Home mode: work weighted down")
        if not focus_active:
            reasons.append("no active focus session")
        suggestions.append({
            "type":         "task",
            "title":        t["title"],
            "body":         f"Due in {mins}m",
            "priority":     t["priority"],
            "score":        score,
            "action_url":   f"/tasks/{t['id']}/start",
            "action_label": "Start",
            "reasons":      reasons,
        })

    # Upskill Challenge. Only once the challenge has been started. Never raises:
    # a problem here must not take down Next Best Action.
    try:
        suggestions.extend(await _upskill_suggestions(mode))
    except Exception:
        pass

    hour = datetime.now().hour

    if mode == "home":
        # Recovery-weighted: log off in the evening, and a gentle break nudge.
        if hour >= 18 or hour < 6:
            suggestions.append({
                "type":         "logoff",
                "title":        "Log off for the day",
                "body":         "You're in Home mode. Time to wind down.",
                "priority":     "low",
                "score":        58,
                "action_url":   "/focus/start",
                "action_label": "Wind-down 25m",
            })
        suggestions.append({
            "type":     "break",
            "title":    "Take a break",
            "body":     "Stretch, hydrate, step away from the screen.",
            "priority": "low",
            "score":    36,
        })
    else:
        # Office: deep-work nudge during productive hours.
        if 9 <= hour < 12 or 14 <= hour < 17:
            suggestions.append({
                "type":         "focus",
                "title":        "Time for deep work",
                "body":         "Start a focused Deep Work session.",
                "priority":     "low",
                "score":        25,
                "action_url":   "/focus/start",
                "action_label": "Start Focus",
            })

    suggestions.sort(key=lambda x: x["score"], reverse=True)
    return suggestions[:6]


async def _upskill_suggestions(mode: str) -> list[dict]:
    """Due spaced reviews + an unstarted study day. Personal growth, so Home mode
    weights it a little higher than Office mode."""
    import json
    today = datetime.now().date().isoformat()
    out: list[dict] = []
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT value FROM up_meta WHERE key='config'")
        row = await cur.fetchone()
        if not row or not json.loads(row[0]).get("started_at"):
            return out
        cur = await db.execute("SELECT COUNT(*) FROM up_topic_progress WHERE next_review_date IS NOT NULL AND next_review_date <= ?", (today,))
        due = (await cur.fetchone())[0]
        cur = await db.execute("SELECT COUNT(*) FROM up_blocks WHERE date = ?", (today,))
        studied_today = (await cur.fetchone())[0]
    base = 58 if mode == "home" else 48
    if due:
        out.append({
            "type": "upskill", "title": f"Upskill: {due} spaced review{'s' if due != 1 else ''} due",
            "body": "A 10-minute active-recall pass keeps what you've learned from fading.",
            "priority": "medium", "score": base + min(10, due),
            "reasons": ["reviews are scheduled at 1, 3, 7, 14 and 30 days", f"{due} due now"],
        })
    if not studied_today and datetime.now().hour >= 8:
        out.append({
            "type": "upskill", "title": "Start today's Upskill session",
            "body": "No focused study logged yet today.", "priority": "low", "score": base - 12,
            "reasons": ["no Upskill block logged today"],
        })
    return out
