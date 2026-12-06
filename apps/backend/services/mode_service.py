"""
Home / Office mode. A profile that re-tunes existing subsystems.

What differs by mode (everything else is identical):
  • Focus Mode . Office: 50m deep work · Home: 25m wind-down (defaults only)
  • Git Monitor. Both modes alert only on merge conflicts and "pull recommended"
  • Next Best Action. Office: weight git · Home: weight personal/breaks/log-off
  • Appearance . Handled in the dashboard (accent + default tab)

Office mode exists ONLY on the office Wi-Fi, whose name is set in the ORBIT_OFFICE_SSID environment variable.
On any other Wi-Fi, with no Wi-Fi, or with the variable unset, the mode is Home.

  • auto   . Follow Wi-Fi: Office on the office network, Home everywhere else
  • office . Same as auto, but explicit; can only be chosen while connected to the office network, and it returns
             to auto as soon as you leave it (Office can never be forced on another network)
  • home   . Pinned Home, even at the office (manual override)
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import subprocess
from typing import Any, Optional

import aiosqlite
from database import DB_PATH

MODE_NOTIFICATIONS = os.environ.get("NOTIFI_MODE_NOTIFICATIONS", "0") == "1"

logger = logging.getLogger(__name__)

def office_ssid() -> str:
    """The office Wi-Fi name from ORBIT_OFFICE_SSID (empty when not configured). Read on every call."""
    return (os.environ.get("ORBIT_OFFICE_SSID") or "").strip()


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def is_office_ssid(ssid: Optional[str]) -> bool:
    """True for the configured office network. Case, spaces, dashes and underscores are ignored, so the same
    network matches however it is spelled. With no office network configured, nothing matches."""
    key = _norm(office_ssid())
    return bool(ssid) and bool(key) and _norm(ssid) == key

_POLL_SECONDS = 20

# Per-mode focus defaults (surfaced to the UI; suppression itself is unchanged)
FOCUS_DEFAULTS = {
    "office": {"duration_min": 50, "break_min": 10, "label": "Deep Work"},
    "home":   {"duration_min": 25, "break_min": 5,  "label": "Wind-down"},
}


def _wifi_ssid() -> Optional[str]:
    """Current connected Wi-Fi SSID via nmcli, or None."""
    try:
        r = subprocess.run(
            ["nmcli", "-t", "-f", "active,ssid", "dev", "wifi"],
            capture_output=True, text=True, timeout=5,
        )
        for line in r.stdout.splitlines():
            # format: "yes:SSID" for the active connection
            if line.startswith("yes:"):
                return line[4:]
    except Exception:
        pass
    return None


class ModeService:
    def __init__(self) -> None:
        self._pref: str = "auto"        # auto | office | home
        self._active: str = "home"      # office | home
        self._ssid: Optional[str] = None
        self._push: Any = None
        self._task: Optional[asyncio.Task] = None

    # ── Persistence ─────────────────────────────────────────────────────────

    async def _load(self) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM mode_state WHERE id = 1")
            row = await cur.fetchone()
            if row is None:
                await db.execute(
                    "INSERT INTO mode_state (id, pref, active) VALUES (1, 'auto', 'home')"
                )
                await db.commit()
                self._pref, self._active = "auto", "home"
            else:
                self._pref, self._active = row["pref"], row["active"]

    async def _save(self) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE mode_state SET pref = ?, active = ? WHERE id = 1",
                (self._pref, self._active),
            )
            await db.commit()

    # ── Resolution ──────────────────────────────────────────────────────────

    def _resolve(self) -> str:
        self._ssid = _wifi_ssid()
        if self._pref == "home":                       # the only pin: Home, wherever you are
            return "home"
        return "office" if is_office_ssid(self._ssid) else "home"

    # ── Apply a mode to the other subsystems ────────────────────────────────

    async def _apply(self, active: str, previous: Optional[str]) -> None:
        # Tell the Git monitor which behavior to run.
        try:
            from services.git_service import git_service
            git_service.set_mode(active)
        except Exception:
            logger.exception("mode: could not set git mode")

        # Transition ritual. Only on an actual change (never on initial boot).
        # The "🏢 Office Mode" / "🏠 Home Mode" notification is switched off for now;
        # set NOTIFI_MODE_NOTIFICATIONS=1 to bring it back.
        if previous and previous != active and self._push and MODE_NOTIFICATIONS:
            try:
                await self._ritual(active)
            except Exception:
                logger.exception("mode: ritual failed")

    async def _ritual(self, active: str) -> None:
        from models.notification import NotificationAction, NotificationPayload, Priority

        # Build a small, real digest from data we actually have.
        reminders = repos = 0
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute("SELECT count(*) FROM reminders WHERE dismissed = 0")
                reminders = (await cur.fetchone())[0]
                cur = await db.execute("SELECT count(*) FROM git_repos WHERE enabled = 1")
                repos = (await cur.fetchone())[0]
        except Exception:
            pass

        due_today = overdue = open_tasks = 0
        try:
            from services.task_service import task_service
            due_today = len(await task_service.today())
            overdue = len(await task_service.overdue())
            open_tasks = len(await task_service.list(status="backlog")) + len(await task_service.list(status="active"))
        except Exception:
            logger.exception("mode: could not load task counts for ritual")

        actions = None
        if active == "office":
            title = "🏢 Office Mode"
            body = (
                f"{repos} repo{'s' if repos != 1 else ''} watched · {reminders} reminder{'s' if reminders != 1 else ''} pending"
                f" · {due_today} task{'s' if due_today != 1 else ''} due today"
                + (f" · {overdue} overdue" if overdue else "")
                + ". Let's get to work."
            )
        else:
            title = "🏠 Home Mode"
            body = f"You're off the clock. {reminders} reminder{'s' if reminders != 1 else ''} pending: wind-down focus is 25m."
            if open_tasks:
                body += f" {open_tasks} work task{'s' if open_tasks != 1 else ''} remain."
                actions = [
                    NotificationAction(label="Keep working", url="http://localhost:8765/focus/start"),
                    NotificationAction(label="Dismiss"),
                ]

        await self._push(NotificationPayload(
            title=title, body=body, priority=Priority.medium, source="Orbit", actions=actions,
        ))

    # ── Lifecycle ───────────────────────────────────────────────────────────

    async def start(self, push: Any) -> None:
        self._push = push
        await self._load()
        if self._pref == "office" and not is_office_ssid(_wifi_ssid()):
            self._pref = "auto"        # an Office pin left over from another network no longer applies
        self._active = self._resolve()
        await self._save()
        await self._apply(self._active, None)   # previous=None → no ritual on boot
        self._task = asyncio.create_task(self._loop(), name="mode-watch")

    def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def _loop(self) -> None:
        """Follow the Wi-Fi (unless pinned to Home). Leaving the office network ends an explicit Office choice."""
        while True:
            try:
                resolved = self._resolve()
                changed = False
                if self._pref == "office" and resolved == "home":
                    self._pref, changed = "auto", True
                if resolved != self._active or changed:
                    prev = self._active
                    self._active = resolved
                    await self._save()
                    if resolved != prev:
                        await self._apply(resolved, prev)
            except Exception:
                logger.exception("mode watch error")
            await asyncio.sleep(_POLL_SECONDS)

    # ── Public API (router) ──────────────────────────────────────────────────

    async def set_pref(self, pref: str) -> dict:
        if pref not in ("auto", "office", "home"):
            raise ValueError("pref must be auto | office | home")
        if pref == "office" and not is_office_ssid(_wifi_ssid()):
            raise ValueError("Office mode is only available on your office Wi-Fi")
        self._pref = pref
        prev = self._active
        self._active = self._resolve()
        await self._save()
        await self._apply(self._active, prev)
        return self.status()

    @property
    def active(self) -> str:
        return self._active

    def status(self) -> dict:
        return {
            "pref": self._pref,
            "active": self._active,
            "wifi_ssid": self._ssid,
            "office_ssid": office_ssid() or None,
            "on_office_wifi": is_office_ssid(self._ssid),
            "focus_default": FOCUS_DEFAULTS[self._active],
        }


mode_service = ModeService()
