# Notifi

A local-first productivity assistant for software engineers.
Frameless desktop overlay + FastAPI backend + D-Bus system integration.

---

## Features

| Feature | Description |
|---------|-------------|
| **Notification Overlay** | Always-on-top, transparent, animated banner. Priority queue. |
| **D-Bus Bridge** | Intercepts all system notifications (Teams, Outlook, Slack, any app). |
| **Smart Reminders** | One-time and recurring (daily/weekly). Snooze, dismiss, action buttons. |
| **Focus Mode** | Pomodoro sessions. Suppresses low/medium alerts. High-priority always gets through. |
| **Git Monitor** | Watches local repos. Alerts on conflicts, large uncommitted changes, stale branches. |
| **Next Best Action** | Rule-based engine. Surfaces the most important thing to do right now. |
| **Desktop Player** | Small always-on video box on the desktop (mpv + yt-dlp). Auto-starts; link/sound/size/visibility controlled from the dashboard. Requires `mpv` and `yt-dlp` installed. |
| **Upskill Challenge** | 30-week / 210-day engineering curriculum with evidence-based XP, 20 ranks gated by competency checks, spaced repetition, weekly assessments and interview prep. See [below](#upskill-challenge). |
| **Control Panel** | Full-featured web UI at `http://localhost:8765/ui`. |

---

## Running

### 1 — Generate the tray icon (once)

```bash
python apps/desktop/scripts/create-tray-icon.py
```

### 2 — Notification history database (Postgres in Docker)

Notification history is stored in a Postgres container on port **54329**, published on `127.0.0.1` only. Pick a password and put the same value in `NOTIFI_PG_PASSWORD` in `apps/backend/.env`:

```bash
docker network create orbit-net
docker run -d \
  --name notifi-postgres \
  --restart unless-stopped \
  --network orbit-net \
  -e POSTGRES_USER=notifi \
  -e POSTGRES_PASSWORD=<your-password> \
  -e POSTGRES_DB=notifi \
  -p 127.0.0.1:54329:5432 \
  -v notifi_pgdata:/var/lib/postgresql/data \
  postgres:16-alpine
```

- Data persists in the `notifi_pgdata` named volume across restarts/reboots.
- `--restart unless-stopped` makes it auto-start with Docker on boot.
- The backend connects with a background retry, so boot ordering doesn't matter.
- History is **optional**: if Postgres is down, the app still runs (logging is just disabled until it's back).
- Connection settings are overridable via env vars: `NOTIFI_PG_HOST/PORT/USER/PASSWORD/DB`.

View history in the dashboard's **History** tab, or via the API (`GET /history`, `GET /history/stats`, `DELETE /history`).

### 3 — Backend

```bash
cd apps/backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --port 8765
```

### 4 — Desktop overlay

```bash
cd apps/desktop
npm install
npm run dev
```

### 5 — D-Bus bridge (Linux / Ubuntu GNOME)

To intercept all system notifications (Teams, Outlook, any app):

```bash
sudo apt install dunst
# Log out and back in once — dunst claims org.freedesktop.Notifications at login.
# The backend then replaces dunst automatically on startup.
```

You'll see this log line when active:
```
INFO  D-Bus bridge active — intercepting system notifications
```

---

## Control Panel

Open **http://localhost:8765/ui** in any browser (or via tray → Open Dashboard).

| Tab | What it does |
|-----|-------------|
| Dashboard | Status overview + top NBA suggestions |
| Reminders | Add / snooze / dismiss reminders |
| Focus Mode | Start/stop Pomodoro sessions |
| Git Monitor | Add repos to watch, see current status |
| Next Action | Ranked action items with one-click resolution |

---

## Upskill Challenge

Open **Upskill** (bar-chart icon in the dock) in the dashboard. The curriculum and plan are imported from the two documents in [`docs/upskill/`](docs/upskill) — they are the source of truth and are parsed on first use, never retyped.

| View | What it does |
|------|--------------|
| Console | Rank/XP ring, next gate, today's plan (planned vs actual minutes), week progress, due reviews, track mastery, streak, achievements, outstanding remediation |
| Today | One day's assignment, tasks, study blocks, evidence logging (DSA / practical / explain-back), linked topics, revision due, reflection, reschedule |
| Roadmap | All 30 weeks / 210 days with dates, status and move history |
| Library | In-depth lessons per topic (Week 1 complete: 24 lessons covering all 32 plan tasks) with runnable examples, practice and recall quizzes; add a week by dropping Markdown files in `apps/backend/library/week-NN/` |
| Curriculum | 6 tracks · 48 modules · 585 topics; search/filter; per-topic notes, confidence, evidence, review history, mastery criteria |
| Reviews | Spaced repetition queue (1 · 3 · 7 · 14 · 30 days) with active-recall methods |
| Levels & Gates | 20 ranks; each needs the XP threshold **and** its competency gate |
| Assessments | Weekly 100-point rubric, gate assessments, remediation, retakes |
| Projects & Interview | Design cases, machine coding, project deep dives, STAR stories, mocks, weekly milestones, AI-document-intelligence capstone |
| Ledger & Badges | XP ledger, study sessions, DSA solves, 26 achievements |
| Settings | Study minutes (default 180), rank thresholds, rules — document defaults can be restored |

Rules enforced in code (and covered by tests): XP only for verifiable work, each evidence item pays once, no XP for passive activity, levels need XP **and** gate, passed gates are kept, failures create remediation (never deductions), "mastered" needs evidence for all five criteria including a later spaced review, and the original plan is never rewritten (only dates move, with a log).

Data lives in the same SQLite file as the rest of Orbit (`up_*` tables, created additively on startup). API: `GET /upskill/dashboard`, full reference at `/docs` under **upskill**. After pulling this feature, restart the backend once: `systemctl --user restart notifi-backend.service`.

---

## API reference

| Method | Path | Description |
|--------|------|-------------|
| POST | `/notify` | Send a notification from any integration |
| GET | `/reminders` | List active reminders |
| POST | `/reminders` | Create a reminder |
| POST | `/reminders/{id}/snooze` | Snooze by N minutes |
| POST | `/reminders/{id}/dismiss` | Dismiss permanently |
| POST | `/focus/start` | Start a focus session `{duration_min, break_min}` |
| POST | `/focus/stop` | Stop current session |
| GET | `/focus/status` | Session state + time remaining |
| GET | `/git/repos` | List watched repositories |
| POST | `/git/repos` | Add a repository `{path, label}` |
| DELETE | `/git/repos` | Remove a repository `{path}` |
| GET | `/git/status` | Current status of all watched repos |
| GET | `/nba/suggestions` | Ranked next-action suggestions |
| POST | `/nba/events/{id}/resolve` | Mark an event resolved |
| GET | `/health` | Backend health check |
| WS | `/ws` | WebSocket — Electron main process connects here |

Full interactive docs: **http://localhost:8765/docs**

---

## Architecture

```
System apps (Teams, Slack, Outlook, ...)
  │  libnotify → D-Bus Notify()
  ▼
org.freedesktop.Notifications  ← Notifi owns this (Linux)
  │
  ▼                          ┌──────────────────────────────────┐
FastAPI :8765  ◄─────────────┤  Any integration                  │
  │  POST /notify             │  (future: GitHub, Jira, ADO, ...) │
  │  GET  /reminders          └──────────────────────────────────┘
  │  POST /focus/start
  │  GET  /nba/suggestions
  │
  ├── ReminderService   (30s check loop)
  ├── GitService        (120s poll loop)
  ├── FocusService      (asyncio timer)
  └── NotificationService
        │  WebSocket push (ws://localhost:8765/ws)
        ▼
  Electron main process
        │  IPC  notification:push
        ▼
  React renderer
    useNotifications  → priority queue → AnimationPhase state machine
    NotificationBanner → slide-in / visible / slide-out
                       → action buttons (Snooze, Dismiss)
```

### Focus Mode suppression

```
push(payload)
  └─ focus_service.should_suppress(priority)?
       ├─ running + low/medium  → silently dropped
       └─ running + high        → always delivered
          idle                  → always delivered
```

### Notification lifecycle

```
IDLE ──► ENTERING (400ms) ──► VISIBLE (3s) ──► EXITING (400ms) ──► IDLE
                                                   ▲
                                  early dismiss via action button
```

### Priority queue ordering

| Priority | Accent | Inserted |
|----------|--------|----------|
| high | Amber | Before medium/low |
| medium | Indigo | Before low |
| low | Teal | Appended to tail |

Stable within the same tier (FIFO).

---

## Notification payload

```json
{
  "title": "Meeting in 15 mins",
  "body": "Slide Review with Geetha",
  "priority": "high",
  "source": "Teams",
  "actions": [
    { "label": "Snooze 10m", "url": "http://localhost:8765/reminders/1/snooze" },
    { "label": "Dismiss",    "url": "http://localhost:8765/reminders/1/dismiss" }
  ]
}
```

`source` and `actions` are optional. Any integration only needs `title`, `body`, `priority`.

---

## Adding an integration

```bash
curl -X POST http://localhost:8765/notify \
  -H "Content-Type: application/json" \
  -d '{"title":"PR approved","body":"feature/dark-mode is ready to merge","priority":"medium"}'
```

One endpoint. No SDK, no auth, no schema changes on the desktop side.

---

## Testing

```bash
# Browser UI
open http://localhost:8765/ui

# CLI
cd apps/backend && source .venv/bin/activate
python dev_notify.py high
python dev_notify.py burst
python dev_notify.py custom "My Title" "My body" high

# Backend tests (isolated temp databases; never touches notifi.db)
cd apps/backend && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest tests

# Direct notify-send (goes through D-Bus bridge when active)
notify-send "Test" "This came from the system"
```

---

## Platform notes

| Platform | Notes |
|----------|-------|
| Linux (X11) | Full support. D-Bus bridge works. |
| Linux (Wayland) | `alwaysOnTop` is advisory — use `ELECTRON_OZONE_PLATFORM_HINT=x11 npm run dev` for reliable overlay. |
| Ubuntu / GNOME | Install `dunst` first so the D-Bus bridge can acquire the name. |
| macOS | Overlay works. D-Bus bridge not applicable — system notifications are not interceptable via public API. |
| Windows | Overlay works. D-Bus bridge not applicable. WNS integration is a future feature. |
