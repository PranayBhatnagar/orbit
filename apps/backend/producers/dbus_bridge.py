"""
D-Bus Notification Bridge (Linux only).

Two modes, chosen automatically at startup:

  INTERCEPT  — Notifi registers as org.freedesktop.Notifications.
               System popups are suppressed; Notifi is the sole display.
               Works on i3, sway, XFCE, KDE with standalone daemons.

  MONITOR    — Notifi tails dbus-monitor as a subprocess.
               Both GNOME and Notifi display notifications.
               To suppress GNOME banners so only Notifi shows them:
                 gsettings set org.gnome.desktop.notifications show-banners false
               This is the automatic fallback on GNOME / Wayland.

No configuration needed — the right mode is detected at startup.
"""

import asyncio
import logging
import re
import sys
import time
from typing import Any

logger = logging.getLogger(__name__)


# ── Duplicate suppression ─────────────────────────────────────────────────────
# GNOME's shell relays each notification on the session bus: the originating app
# sends Notify() to org.freedesktop.Notifications, then gnome-shell RE-EMITS the
# identical call (~5ms later, tagged with an x-shell-sender hint) to an internal
# component. Both match our monitor filter, so without dedup every notification
# is delivered twice. We collapse identical (app, title, body) calls that arrive
# within a short window.
_DEDUP_WINDOW_S = 2.0
_recent_notifications: dict[str, float] = {}


def _is_duplicate(app_name: str, summary: str, body: str) -> bool:
    """True if an identical notification was seen within _DEDUP_WINDOW_S seconds."""
    key = f"{app_name}\x1f{summary}\x1f{body}"
    now = time.monotonic()

    # Prune stale entries so the cache can't grow without bound
    cutoff = now - _DEDUP_WINDOW_S
    for k in [k for k, t in _recent_notifications.items() if t < cutoff]:
        del _recent_notifications[k]

    last = _recent_notifications.get(key)
    if last is not None and (now - last) < _DEDUP_WINDOW_S:
        return True   # duplicate — anchor window to the FIRST occurrence
    _recent_notifications[key] = now
    return False

_AVAILABLE = False
if sys.platform == "linux":
    try:
        from dbus_fast.aio import MessageBus
        from dbus_fast.service import ServiceInterface, method
        from dbus_fast.constants import RequestNameReply
        from dbus_fast import BusType
        _AVAILABLE = True
    except ImportError:
        pass


# ── Shared helpers ────────────────────────────────────────────────────────────

_HIGH_KEYWORDS = frozenset([
    "urgent", "asap", "critical", "action required",
    "meeting in 5", "meeting in 10", "meeting in 15",
    "is calling you", "called you", "missed call",
    "@channel", "@here", "mentioned you",
    "incident", "outage", "p0 ", "p1 ", "down",
])

_MEDIUM_KEYWORDS = frozenset([
    "meeting", "reminder", "review requested", "assigned",
    "commented", "replied", "mentioned", "new message",
    "pull request", "pr merged", "build", "deploy",
])

_APP_DISPLAY_NAMES: dict[str, str] = {
    "google-chrome":      "Chrome",
    "google chrome":      "Chrome",
    "chromium":           "Chromium",
    "chromium-browser":   "Chromium",
    "firefox":            "Firefox",
    "mozilla firefox":    "Firefox",
    "microsoft teams":    "Teams",
    "teams":              "Teams",
    "slack":              "Slack",
    "code":               "VS Code",
    "visual studio code": "VS Code",
    "thunderbird":        "Thunderbird",
    "evolution":          "Evolution Mail",
    "discord":            "Discord",
    "telegram desktop":   "Telegram",
    "signal":             "Signal",
    "notion":             "Notion",
    "linear":             "Linear",
    "github desktop":     "GitHub Desktop",
}


def _display_name(raw: str) -> str:
    return _APP_DISPLAY_NAMES.get(raw.strip().lower(), raw.strip()) or raw.strip()


def _infer_priority(app_name: str, summary: str, body: str):
    from models.notification import Priority
    text = f"{summary} {body}".lower()
    if any(kw in text for kw in _HIGH_KEYWORDS):
        return Priority.high
    if ("meeting" in text or "call" in text) and any(
        t in text for t in ("starting", "now", "in 5", "in 10", "in 15")
    ):
        return Priority.high
    if any(kw in text for kw in _MEDIUM_KEYWORDS):
        return Priority.medium
    return Priority.medium


# Bare hostname, e.g. "teams.microsoft.com" or "outlook.office.com"
_HOSTNAME_RE = re.compile(r"^[a-z0-9][a-z0-9.-]*\.[a-z]{2,}$", re.IGNORECASE)


def _clean_body(body: str) -> str:
    """Chrome prepends the web origin as the first line of web-notification
    bodies, e.g. 'teams.microsoft.com\\n\\nHello'. Strip that leading origin
    line so the user sees only the actual message."""
    body = body.strip()
    if "\n\n" in body:
        first, rest = body.split("\n\n", 1)
        if _HOSTNAME_RE.match(first.strip()) and rest.strip():
            return rest.strip()
    return body


def _make_payload(app_name: str, summary: str, body: str):
    from models.notification import NotificationPayload
    return NotificationPayload(
        title=summary.strip() or app_name.strip() or "Notification",
        body=_clean_body(body),
        priority=_infer_priority(app_name, summary, body),
        source=_display_name(app_name),
    )


# ── Mode A: intercept (become the notification daemon) ───────────────────────

if _AVAILABLE:

    class _NotificationsService(ServiceInterface):
        def __init__(self, on_notify: Any) -> None:
            super().__init__("org.freedesktop.Notifications")
            self._on_notify = on_notify
            self._id: int = 0

        @method()
        def GetCapabilities(self) -> "as":
            return ["body", "body-markup", "actions", "persistence"]

        @method()
        def GetServerInformation(self) -> "ssss":
            return ("Orbit", "Orbit", "1.0", "1.2")

        @method()
        async def Notify(
            self,
            app_name: "s", replaces_id: "u", app_icon: "s",
            summary: "s", body: "s", actions: "as",
            hints: "a{sv}", expire_timeout: "i",
        ) -> "u":
            self._id += 1
            if not _is_duplicate(app_name, summary, body):
                try:
                    await self._on_notify(_make_payload(app_name, summary, body))
                except Exception:
                    logger.exception("Error forwarding notification")
            return self._id

        @method()
        def CloseNotification(self, id: "u"):  # void — no return annotation
            pass


async def _intercept_mode(bus: Any, on_notify: Any) -> None:
    service = _NotificationsService(on_notify)
    bus.export("/org/freedesktop/Notifications", service)
    logger.info("D-Bus bridge: intercept mode — system popups suppressed")
    await bus.wait_for_disconnect()


# ── Mode B: monitor (parse dbus-monitor stdout) ───────────────────────────────

class _NotifyParser:
    """
    Stateful line-by-line parser for dbus-monitor output.

    Notify() positional args:
      0 string app_name | 1 uint32 replaces_id | 2 string app_icon
      3 string summary  | 4 string body | 5 array actions | 6 dict hints | ...

    Collects the first 4 STRING args → app_name, app_icon, summary, body.

    Crucially, handles MULTI-LINE string values. A notification body with
    embedded newlines (e.g. Teams' "teams.microsoft.com\\n\\nhey") is printed
    by dbus-monitor across several lines:

        string "teams.microsoft.com
        <blank>
        hey"

    A naive ^string "(.*)"$ regex never matches such a body, so the parser
    would skip it and wrongly grab the next string it sees — the first entry
    of the actions array ("default"). We accumulate continuation lines until
    the closing unescaped quote is found.
    """

    _HEADER_RE = re.compile(r"^(method call|method return|signal|error) ")

    def __init__(self) -> None:
        self._in_notify = False
        self._strings: list[str] = []
        self._pending: str | None = None   # open multi-line string (still escaped)

    @staticmethod
    def _scan(segment: str) -> tuple[str, bool]:
        """Find the first UNESCAPED closing quote in a segment.
        Returns (content_kept_escaped, closed?)."""
        out, i = [], 0
        while i < len(segment):
            c = segment[i]
            if c == "\\" and i + 1 < len(segment):
                out.append(segment[i:i + 2]); i += 2; continue
            if c == '"':
                return "".join(out), True
            out.append(c); i += 1
        return "".join(out), False

    @staticmethod
    def _unescape(raw: str) -> str:
        return (raw.replace("\\\\", "\x00")
                   .replace('\\"', '"')
                   .replace("\\n", "\n")
                   .replace("\\t", "\t")
                   .replace("\x00", "\\"))

    def _append(self, raw: str) -> None:
        self._strings.append(self._unescape(raw))

    def feed(self, line: str) -> dict | None:
        # Continuation of an open multi-line string
        if self._pending is not None:
            content, closed = self._scan(line)
            self._pending += "\n" + content
            if closed:
                self._append(self._pending)
                self._pending = None
                if len(self._strings) >= 4:
                    return self._flush()
            return None

        stripped = line.strip()

        if not self._in_notify:
            if "member=Notify" in stripped and "method call" in stripped:
                self._in_notify = True
                self._strings = []
            return None

        # A new top-level message line signals end of current block
        if self._HEADER_RE.match(stripped):
            result = self._flush()
            if "member=Notify" in stripped and "method call" in stripped:
                self._in_notify = True
                self._strings = []
            return result

        if stripped.startswith('string "'):
            after = stripped[len('string "'):]
            content, closed = self._scan(after)
            if closed:
                self._append(content)
                if len(self._strings) >= 4:
                    return self._flush()
            else:
                self._pending = content   # string opened, continues on next line(s)

        return None

    def _flush(self) -> dict | None:
        self._in_notify = False
        self._pending = None
        strings, self._strings = self._strings, []
        if len(strings) < 4:
            return None
        return {
            "app_name": strings[0],
            "summary":  strings[2],
            "body":     strings[3],
        }


async def _monitor_mode(on_notify: Any) -> None:
    """
    Spawns dbus-monitor and parses Notify() calls from its stdout.
    Both GNOME and Notifi will display the notification.

    To make Notifi the sole display, suppress GNOME banners:
      gsettings set org.gnome.desktop.notifications show-banners false
    """
    logger.info(
        "D-Bus bridge: monitor mode (GNOME owns the name — running alongside it).\n"
        "  To show only Notifi banners, run:\n"
        "    gsettings set org.gnome.desktop.notifications show-banners false"
    )

    proc = await asyncio.create_subprocess_exec(
        "dbus-monitor",
        "--session",
        "type='method_call',interface='org.freedesktop.Notifications',member='Notify'",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )

    parser = _NotifyParser()
    async for raw_line in proc.stdout:
        line = raw_line.decode("utf-8", errors="replace").rstrip()
        result = parser.feed(line)
        if result and not _is_duplicate(result["app_name"], result["summary"], result["body"]):
            try:
                await on_notify(_make_payload(**result))
            except Exception:
                logger.exception("Error forwarding monitored notification")


# ── Public entry point ────────────────────────────────────────────────────────

async def start_dbus_bridge(on_notify: Any) -> None:
    """
    Tries intercept mode first; falls back to monitor mode automatically.
    Runs until cancelled.
    """
    if not _AVAILABLE:
        raise RuntimeError(
            "D-Bus bridge requires Linux + dbus-fast.\n  pip install dbus-fast"
        )

    bus = await MessageBus(bus_type=BusType.SESSION).connect()
    reply = await bus.request_name("org.freedesktop.Notifications")

    if reply in (RequestNameReply.PRIMARY_OWNER, RequestNameReply.ALREADY_OWNER):
        await _intercept_mode(bus, on_notify)
    else:
        bus.disconnect()           # synchronous in dbus-fast
        await _monitor_mode(on_notify)
