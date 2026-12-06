"""
Desktop video player: a small always-on mpv box on the desktop, streaming a
YouTube (or any yt-dlp-supported) URL. Controlled live over mpv's JSON IPC.

The Notifi backend owns the mpv process lifecycle so the dashboard can change
the link, volume/mute, box size, and start/stop it. Settings persist in SQLite
and the box auto-populates on startup (when enabled).

Notes on the Linux desktop:
  * We launch mpv under X11 (XWayland): WAYLAND_DISPLAY is dropped and
    DISPLAY/XAUTHORITY injected. Because Wayland does not let a client set its
    own geometry/position, which we need for a fixed small box.
  * Live changes (volume, mute, URL) go over IPC with no restart. Changes that
    mpv can only apply at launch (size, position, on-top) trigger a restart.
"""
from __future__ import annotations

import glob
import json
import logging
import os
import socket
import subprocess
from typing import Any, Optional

import aiosqlite
from database import DB_PATH

logger = logging.getLogger(__name__)

DEFAULT_URL = "https://www.youtube.com/watch?v=tRsQsTMvPNg"

_UID = os.getuid()
_RUNTIME = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{_UID}"
_SOCK = os.path.join(_RUNTIME if os.path.isdir(_RUNTIME) else "/tmp", "notifi-mpv.sock")
_LOG = "/tmp/notifi-mpv.log"

# mpv Lua script that renders the hover-reveal pin button
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PIN_SCRIPT = os.path.join(_BACKEND_DIR, "mpv", "pin-button.lua")

# Fields that mpv can only honour at launch → require a restart when changed.
# (on_top is NOT here. Ontop is a live-settable property.)
_RESTART_FIELDS = {"width", "height", "pos_x", "pos_y"}


class PlayerService:
    def __init__(self) -> None:
        self._proc: Optional[subprocess.Popen] = None
        # Set by Orbit's Electron shell (POST /player/host-window) once it has
        # a window ready to embed into. Not persisted: it's only valid for the
        # lifetime of that specific Electron window, and re-sent every time
        # Electron (re)starts. When unset, mpv falls back to owning its own
        # top-level X11 window. The backend keeps working standalone.
        self._wid: Optional[int] = None

    # ── Settings persistence ──────────────────────────────────────────────────

    async def _load(self) -> dict:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM player_settings WHERE id = 1")
            row = await cur.fetchone()
            if row is None:
                await db.execute(
                    """INSERT INTO player_settings
                       (id, url, volume, muted, width, height, pos_x, pos_y, on_top, enabled)
                       VALUES (1, ?, 60, 0, 360, 203, 40, 40, 1, 1)""",
                    (DEFAULT_URL,),
                )
                await db.commit()
                cur = await db.execute("SELECT * FROM player_settings WHERE id = 1")
                row = await cur.fetchone()
        return dict(row)

    async def _save(self, **fields: Any) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k} = ?" for k in fields)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(f"UPDATE player_settings SET {cols} WHERE id = 1", tuple(fields.values()))
            await db.commit()

    # ── Environment + mpv args ────────────────────────────────────────────────

    def _gui_env(self) -> dict:
        env = dict(os.environ)
        env["DISPLAY"] = env.get("DISPLAY") or ":0"
        env["XDG_RUNTIME_DIR"] = _RUNTIME
        env.pop("WAYLAND_DISPLAY", None)  # force X11/XWayland (geometry control)
        if "XAUTHORITY" not in env:
            auth = sorted(glob.glob(os.path.join(_RUNTIME, ".mutter-Xwaylandauth.*")))
            if auth:
                env["XAUTHORITY"] = auth[-1]
            elif os.path.exists(os.path.expanduser("~/.Xauthority")):
                env["XAUTHORITY"] = os.path.expanduser("~/.Xauthority")
        return env

    def _args(self, s: dict) -> list[str]:
        args = [
            "mpv", s["url"],
            # Force X11 (XWayland). On native Wayland under GNOME there is no
            # always-on-top for regular surfaces and the compositor ignores our
            # geometry. So on-top (the pin button) silently does nothing.
            # mpv connects to the default wayland-0 socket even with
            # WAYLAND_DISPLAY unset, so we pin the output to the X11 VO. Under
            # XWayland the window is WM-managed and Mutter honours
            # _NET_WM_STATE_ABOVE (which is what `ontop` uses).
            "--vo=x11",
            "--loop-file=inf",
            "--no-osc",
            "--really-quiet",
            "--no-input-default-bindings",
            f"--input-ipc-server={_SOCK}",
            f"--volume={s['volume']}",
            "--mute=" + ("yes" if s["muted"] else "no"),
            "--script-opts=ytdl_hook-ytdl_path=yt-dlp",
            "--ytdl-format=bestvideo[height<=?480]+bestaudio/best",
            "--title=Orbit Desktop Player",
            "--x11-name=notifi-player",
        ]
        if self._wid is not None:
            # Embedded in an Orbit (Electron) window: mpv renders into that
            # window instead of creating its own top-level one, so there's no
            # separate "mpv" entry in the taskbar/dock: it's just another
            # window of the same app. Position/size/on-top are then owned by
            # the host window, not by mpv.
            args.append(f"--wid={self._wid}")
        else:
            args += [
                "--no-border",
                f"--geometry={s['width']}x{s['height']}+{s['pos_x']}+{s['pos_y']}",
                f"--autofit={s['width']}x{s['height']}",
            ]
            if s["on_top"]:
                args.append("--ontop")
        if os.path.exists(_PIN_SCRIPT):
            args.append(f"--script={_PIN_SCRIPT}")
        return args

    def set_host_window(self, wid: Optional[int]) -> None:
        self._wid = wid

    # ── IPC ───────────────────────────────────────────────────────────────────

    def _ipc(self, command: list) -> dict:
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(1.0)
            s.connect(_SOCK)
            s.sendall((json.dumps({"command": command}) + "\n").encode())
            data = s.recv(8192)
            s.close()
            for line in data.decode().splitlines():
                obj = json.loads(line)
                if "error" in obj:
                    return obj
            return {}
        except Exception as e:
            return {"error": str(e)}

    def _ipc_alive(self) -> bool:
        return self._ipc(["get_property", "pid"]).get("error") == "success"

    def is_running(self) -> bool:
        if self._proc is not None and self._proc.poll() is None:
            return True
        # mpv may have been started by a previous backend process (survives restarts)
        return self._ipc_alive()

    # ── Lifecycle ───────────────────────────────────────────────────────────────

    async def start(self) -> dict:
        s = await self._load()
        if not s["enabled"]:
            return await self.status()
        if self.is_running():
            return await self.status()
        try:
            if os.path.exists(_SOCK):
                os.remove(_SOCK)
        except OSError:
            pass
        try:
            logf = open(_LOG, "ab")
            self._proc = subprocess.Popen(
                self._args(s),
                env=self._gui_env(),
                stdout=logf,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                start_new_session=True,  # detach so it survives the backend
            )
            logger.info("Desktop player started (pid %s)", self._proc.pid)
        except Exception:
            logger.exception("Failed to start desktop player")
        return await self.status()

    async def stop(self) -> dict:
        # Ask mpv to quit (covers an instance from a previous backend run too)
        self._ipc(["quit"])
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.wait(timeout=2)
            except Exception:
                self._proc.terminate()
        self._proc = None
        return await self.status()

    async def restart(self) -> dict:
        await self.stop()
        return await self.start()

    # ── Public control (used by the router) ───────────────────────────────────

    async def enable(self, enabled: bool) -> dict:
        await self._save(enabled=1 if enabled else 0)
        return await (self.start() if enabled else self.stop())

    async def update(self, changes: dict) -> dict:
        """Persist provided fields, apply live where possible, restart if needed."""
        allowed = {"url", "volume", "muted", "width", "height", "pos_x", "pos_y", "on_top"}
        changes = {k: v for k, v in changes.items() if k in allowed and v is not None}
        if not changes:
            return await self.status()

        # Normalise types for SQLite
        norm = {}
        for k, v in changes.items():
            if k in ("muted", "on_top"):
                norm[k] = 1 if v else 0
            elif k in ("volume", "width", "height", "pos_x", "pos_y"):
                norm[k] = int(v)
            else:
                norm[k] = v
        await self._save(**norm)

        running = self.is_running()
        # Embedded (self._wid set): position/size belong to the host window,
        # not to mpv. Orbit's Electron shell applies them directly and
        # nothing here needs a restart to take effect.
        restart_fields = _RESTART_FIELDS if self._wid is None else set()
        needs_restart = running and bool(restart_fields & set(norm.keys()))

        if running and not needs_restart:
            # Apply live over IPC. No restart needed
            if "volume" in norm:
                self._ipc(["set_property", "volume", norm["volume"]])
            if "muted" in norm:
                self._ipc(["set_property", "mute", bool(norm["muted"])])
            if "on_top" in norm and self._wid is None:
                self._ipc(["set_property", "ontop", bool(norm["on_top"])])
            if "url" in norm:
                self._ipc(["loadfile", norm["url"]])
                self._ipc(["set_property", "loop-file", "inf"])
        elif needs_restart:
            await self.restart()

        return await self.status()

    async def status(self) -> dict:
        s = await self._load()
        running = self.is_running()

        # Reconcile the pin state: the in-player pin button toggles `ontop`
        # directly inside mpv, so read the live value and persist it if it
        # diverged from what's stored (keeps the dashboard + DB in sync).
        # Skipped when embedded (self._wid set): mpv has no top-level window
        # of its own then, so `ontop` is a meaningless phantom property on
        # mpv's side: Orbit's Electron shell is the one actually applying
        # on-top to the host window, straight from the stored setting.
        if running and self._wid is None:
            r = self._ipc(["get_property", "ontop"])
            if r.get("error") == "success" and "data" in r:
                live = 1 if r["data"] else 0
                if live != int(s["on_top"]):
                    await self._save(on_top=live)
                    s["on_top"] = live
        if running:
            rm = self._ipc(["get_property", "mute"])
            if rm.get("error") == "success" and "data" in rm:
                livem = 1 if rm["data"] else 0
                if livem != int(s["muted"]):
                    await self._save(muted=livem)
                    s["muted"] = livem

        return {
            "running": running,
            "mpv_available": True,
            "socket": _SOCK,
            "settings": {
                "url": s["url"],
                "volume": s["volume"],
                "muted": bool(s["muted"]),
                "width": s["width"],
                "height": s["height"],
                "pos_x": s["pos_x"],
                "pos_y": s["pos_y"],
                "on_top": bool(s["on_top"]),
                "enabled": bool(s["enabled"]),
            },
        }


player_service = PlayerService()
