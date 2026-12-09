from __future__ import annotations

import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager

from dotenv import load_dotenv

# No-op if apps/backend/.env doesn't exist: Vertex AI config is optional.
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

# Filter out /health spam from the access log (polled every 10s by the web UI)
logging.getLogger("uvicorn.access").addFilter(
    type("_HealthFilter", (logging.Filter,), {
        "filter": lambda self, r: "/health" not in r.getMessage()
    })()
)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse

from database import init_db
from routers.notify import router as notify_router
from routers.dev import router as dev_router
from routers.reminders import router as reminders_router
from routers.focus import router as focus_router
from routers.git import router as git_router
from routers.nba import router as nba_router
from routers.system import router as system_router
from routers.history import router as history_router
from routers.player import router as player_router
from routers.mode import router as mode_router
from routers.tasks import router as tasks_router
from routers.projects import router as projects_router
from routers.timesheet import router as timesheet_router
from routers.voice import router as voice_router
from routers.llm_usage import router as llm_usage_router
from routers.upskill import router as upskill_router
from routers.md2pdf import router as md2pdf_router
from routers.tools import pr as pr_review_router, mt as meetings_router, ar as api_runner_router

logger = logging.getLogger(__name__)


# ── Background task launchers ─────────────────────────────────────────────────

async def _run_dbus_bridge() -> None:
    try:
        from producers.dbus_bridge import start_dbus_bridge
        from services.notification_service import notification_service
        await start_dbus_bridge(notification_service.push)
    except RuntimeError as e:
        logger.warning("D-Bus bridge could not start:\n%s", e)
    except Exception:
        logger.exception("D-Bus bridge crashed")


async def _start_desktop_player() -> None:
    """Auto-populate the desktop video box on startup (if enabled). Delayed
    briefly so the X display is ready when launched at login/boot."""
    await asyncio.sleep(4)
    try:
        from services.player_service import player_service
        await player_service.start()
    except Exception:
        logger.exception("Desktop player failed to start")


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()

    from services.notification_service import notification_service
    from services.reminder_service import reminder_service
    from services.git_service import git_service
    from services.mode_service import mode_service
    from services.task_notifier import task_notifier

    reminder_service.start(notification_service.push)
    git_service.start(notification_service.push)
    task_notifier.start(notification_service.push)
    # Start after git_service: applying a mode calls git_service.set_mode().
    await mode_service.start(notification_service.push)

    tasks: list[asyncio.Task] = []

    # Connect the Postgres-backed history store in the background (with retry),
    # so a slow/not-yet-ready container at boot doesn't block app startup and
    # history comes online automatically once Postgres is reachable.
    from history_store import history_store
    tasks.append(
        asyncio.create_task(history_store.connect_with_retry(), name="history-connect")
    )

    if sys.platform == "linux":
        tasks.append(asyncio.create_task(_run_dbus_bridge(), name="dbus-bridge"))
        tasks.append(asyncio.create_task(_start_desktop_player(), name="desktop-player"))

    yield

    reminder_service.stop()
    git_service.stop()
    task_notifier.stop()
    mode_service.stop()
    await history_store.close()
    from services.md2pdf_service import pdf_renderer
    await pdf_renderer.close()
    for t in tasks:
        t.cancel()
        try:
            await t
        except asyncio.CancelledError:
            pass


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(title="Notifi", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(notify_router)
app.include_router(reminders_router)
app.include_router(system_router)
app.include_router(history_router)
app.include_router(focus_router)
app.include_router(git_router)
app.include_router(player_router)
app.include_router(mode_router)
app.include_router(tasks_router)
app.include_router(projects_router)
app.include_router(timesheet_router)
app.include_router(voice_router)
app.include_router(llm_usage_router)
app.include_router(nba_router)
app.include_router(upskill_router)
app.include_router(md2pdf_router)
app.include_router(pr_review_router)
app.include_router(meetings_router)
app.include_router(api_runner_router)
app.include_router(dev_router)


@app.get("/health")
def health():
    return {"status": "ok"}


_UI_PATH = os.path.join(os.path.dirname(__file__), "ui.html")


@app.get("/ui", response_class=HTMLResponse, include_in_schema=False)
def ui():
    return FileResponse(_UI_PATH)


# Section assets (kept out of ui.html so the dashboard shell stays small).
_STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
_STATIC_FILES = {
    "upskill.js": "application/javascript", "upskill.css": "text/css", "voice.js": "application/javascript",
    "md2pdf.js": "application/javascript", "md2pdf.css": "text/css", "md2pdf-doc.css": "text/css",
    "tools.css": "text/css", "tools-common.js": "application/javascript", "pr-review.js": "application/javascript",
    "meetings.js": "application/javascript", "api-runner.js": "application/javascript",
}
# Third-party libraries vendored under static/vendor (pinned versions, so cacheable).
_VENDOR_DIR = os.path.realpath(os.path.join(_STATIC_DIR, "vendor"))
_VENDOR_TYPES = {".js": "application/javascript", ".css": "text/css", ".woff2": "font/woff2"}


@app.get("/ui/static/{name:path}", include_in_schema=False)
def ui_static(name: str):
    from fastapi import HTTPException
    if name in _STATIC_FILES:
        return FileResponse(os.path.join(_STATIC_DIR, name), media_type=_STATIC_FILES[name],
                            headers={"Cache-Control": "no-cache"})
    if name.startswith("vendor/"):
        path = os.path.realpath(os.path.join(_STATIC_DIR, name))
        ext = os.path.splitext(path)[1]
        if path.startswith(_VENDOR_DIR + os.sep) and ext in _VENDOR_TYPES and os.path.isfile(path):
            return FileResponse(path, media_type=_VENDOR_TYPES[ext],
                                headers={"Cache-Control": "public, max-age=604800"})
    raise HTTPException(404)


# ── Legacy dev UI (kept for backwards compat) ─────────────────────────────────

@app.get("/dev/ui", response_class=HTMLResponse, include_in_schema=False)
def dev_ui_redirect():
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/ui")
