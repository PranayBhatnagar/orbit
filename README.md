<div align="center">

<img src="Orbit/orbit-mark.png" alt="Orbit logo" width="96" />

# Orbit

**A local-first productivity assistant for software engineers.**<br/>
Tasks, projects, focus time, git activity, timesheets and a learning plan in one place, on your own computer.

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![Electron](https://img.shields.io/badge/Electron-desktop-47848F?logo=electron&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-local%20data-003B57?logo=sqlite&logoColor=white)
![Postgres](https://img.shields.io/badge/Postgres-history-4169E1?logo=postgresql&logoColor=white)
![LiteLLM](https://img.shields.io/badge/LiteLLM-AI%20usage-6366F1)
![Local first](https://img.shields.io/badge/local--first-yes-34D399)

[Screenshots](#screenshots) ·
[Features](#what-orbit-does-today) ·
[A day with Orbit](#how-i-use-orbit-day-to-day) ·
[Setup](#setup) ·
[Configuration](#configuration) ·
[API](#api-reference)

<br/>

<img src="docs/screenshots/01-dashboard.webp" alt="The Orbit dashboard: today's tasks, focus state, projects, Upskill progress and alert sources" width="100%" />

</div>

---

Orbit is a FastAPI backend, a web dashboard (`http://localhost:8765/ui`) and an Electron desktop app (notification overlay, quick capture, task radar and tray), with Linux D-Bus integration for system notifications.

Everything runs on your machine. Your tasks, projects and notes live in a local SQLite file and a local Postgres container. The only data that leaves the machine is the text sent to Vertex AI for the AI features, and you can turn those off.

> Some internal names still say `notifi` (the SQLite file `notifi.db`, the `notifi-postgres` container, the `notifi-backend` systemd service). That is the project's original name. The product is Orbit.

---

## Contents

- [Screenshots](#screenshots)
- [What Orbit does today](#what-orbit-does-today)
- [How I use Orbit day to day](#how-i-use-orbit-day-to-day)
- [Setup](#setup)
- [Configuration](#configuration)
- [AI usage tracking (LiteLLM)](#ai-usage-tracking-litellm)
- [Upskill Challenge](#upskill-challenge)
- [API reference](#api-reference)
- [Architecture](#architecture)
- [Testing](#testing)
- [Platform notes](#platform-notes)
- [Security notes](#security-notes)

---

## Screenshots

All screenshots are taken from a real running Orbit with sample data. The projects, people and commits shown are made up, and the player clip is a plain animated gradient.

### Tasks

Describe a task in plain language and AI turns it into a title, due time, priority and project. Tasks are grouped by what needs attention, and reminders are automatic: give a task a deadline and Orbit nudges you as it approaches.

<img src="docs/screenshots/02-tasks.webp" alt="The Tasks page with overdue, today, upcoming and no-deadline groups and an AI task box with a microphone" width="100%" />

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/03-task-details.webp" alt="Task details with due date, estimate, notes and dependencies" /></td>
    <td width="50%"><img src="docs/screenshots/06-project-details.webp" alt="Project details with status, repository, progress and Auto-fill with AI" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Task details, editable in place</sub></td>
    <td align="center"><sub>Project details with Auto-fill with AI</sub></td>
  </tr>
</table>

### Projects

Every project has a repo or a folder. Work and personal projects are kept apart, shown as a list or a grid, and sorted by your own latest commit.

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/04-projects-list.webp" alt="Projects in list view, split into Work and Personal" /></td>
    <td width="50%"><img src="docs/screenshots/05-projects-grid.webp" alt="Projects in grid view with progress and last commit" /></td>
  </tr>
  <tr>
    <td align="center"><sub>List view</sub></td>
    <td align="center"><sub>Grid view</sub></td>
  </tr>
</table>

### Focus and Git Monitor

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/07-focus.webp" alt="Focus page with a running 50 minute deep work session" /></td>
    <td width="50%"><img src="docs/screenshots/08-git-monitor.webp" alt="Git Monitor showing four clean repositories" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Focus sessions hold back low and medium alerts</sub></td>
    <td align="center"><sub>Git Monitor alerts only on conflicts and pull recommended</sub></td>
  </tr>
</table>

### Easy Timesheet

Pick the range, pick the projects, mark your leave on a calendar, and Orbit spreads your commits evenly across your working days. One button writes a proper description for each day.

<img src="docs/screenshots/09-timesheet-setup.webp" alt="Easy Timesheet setup: date range, project chips, working days, leave days and a summary of commits to place" width="100%" />

<img src="docs/screenshots/10-timesheet-generated.webp" alt="Generated timesheet content: one written entry per project per day, with leave days marked" width="100%" />

### Upskill Challenge

A 30 week, 210 day engineering curriculum with evidence based XP, ranks gated by competency checks, spaced repetition and weekly assessments.

<img src="docs/screenshots/11-upskill.webp" alt="The Upskill console: rank, signals, next gate, today's plan, track mastery and streak" width="100%" />

### Markdown to PDF

Write Markdown on the left and see the exact page on the right, with themes, page setup, maths, code and diagrams. One click makes a real PDF with page numbers, a header and footer, and bookmarks.

<img src="docs/screenshots/19-markdown-to-pdf.webp" alt="Markdown to PDF: Markdown editor, live paper preview with a table, code, maths and a diagram, and the page setup panel" width="100%" />

<img src="docs/screenshots/20-markdown-to-pdf-output.webp" alt="The exported PDF: cover page, table of contents, numbered sections, maths, a Mermaid diagram, callouts and footnotes" width="100%" />

### PR Reviewer

Review a branch against its base, your uncommitted work, or a single commit in any Orbit project. Local quick checks catch leaked secrets, conflict markers and leftover debug code. The AI adds a verdict, a risk level, findings tied to file and line with suggested fixes, and a ready-to-paste PR description.

<img src="docs/screenshots/21-pr-reviewer.webp" alt="PR Reviewer: a branch review with a Request changes verdict, high risk, and findings sorted by severity with suggestions" width="100%" />

<img src="docs/screenshots/22-pr-reviewer-diff.webp" alt="PR Reviewer diff view with review comments shown inline under the lines they refer to" width="100%" />

### Meeting Notes

Paste notes or drop a Teams or Zoom transcript. You get a summary, decisions, open questions and a follow-up email. Action items come with owners, due dates and priorities; yours are pre-selected and go into Tasks in one click.

<img src="docs/screenshots/23-meeting-notes.webp" alt="Meeting Notes: summary, decisions, editable action items with owners and due dates, open questions and a follow-up email" width="100%" />

### API Runner

A local Postman inside Orbit, with collections, environments with variables, auth, history, and cURL and Postman import. Requests are sent by the backend, so CORS never gets in the way.

<img src="docs/screenshots/24-api-runner.webp" alt="API Runner: collections sidebar, a GET request using an environment variable and bearer auth, and a pretty-printed JSON response" width="100%" />

### Settings

AI usage, notification history, the desktop player and general settings all live in Settings.

<img src="docs/screenshots/12-ai-usage.webp" alt="AI usage: calls, tokens, cost, calls per day, usage by feature and a monthly budget" width="100%" />

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/13-notification-history.webp" alt="Notification history with search, priority filter and source labels" /></td>
    <td width="50%"><img src="docs/screenshots/15-desktop-player.webp" alt="Desktop player settings" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Notification history (Postgres)</sub></td>
    <td align="center"><sub>Desktop player</sub></td>
  </tr>
</table>

### Desktop app

Orbit also lives on your desktop, in always-on-top windows that stay out of the way until you need them.

#### Notifications arrive by plane

Every notification flies in on a small plane, unfurls a banner under it, then flies away. High, medium and low priority all use the same flight. Action buttons (Snooze, Dismiss, Done) appear on the banner when a notification has them. The top frame is the plane flying in, the others are the banner open.

<img src="docs/screenshots/17-notification-plane.webp" alt="The notification overlay: a small plane flying in, then the banner open with Snooze and Dismiss buttons, and a low-priority banner without buttons" width="100%" />

#### Quick capture and Task Radar

Quick capture (`Ctrl+Shift+Space`) turns a sentence into a task. The always-on-top Task Radar keeps your open tasks in view and lets you tick them off. Both are shown here on a desktop wallpaper.

<img src="docs/screenshots/16-desktop-widgets.webp" alt="The quick capture window with an AI-interpreted task, next to the Task Radar list" width="100%" />

#### Desktop Player

A small borderless video box that stays on top of your windows, for a focus stream or anything else `mpv` can play. Hover the top-right corner to reveal the mute and pin buttons. The clip shown here is a plain animated gradient, so you can see the window without any particular stream.

<img src="docs/screenshots/18-desktop-player-overlay.webp" alt="The Desktop Player window with the mute and pin buttons visible in the top-right corner" width="100%" />

---

## What Orbit does today

### Dashboard pages

The dock on the left of the dashboard has these pages.

| Page | What it does |
|------|--------------|
| **Dashboard** | Home screen with a hero view of today, key numbers, and shortcuts into the other pages. |
| **Tasks** | Add tasks in plain language ("review the PR tomorrow 3pm, high priority") and AI turns them into a title, due time, priority and project. Views for Open, Today, Upcoming and Overdue. Click a task to edit everything about it. Tasks are marked completed (there is no "start" step). Reminders are not a separate page: tasks with due times cover them. "Rescue my day" re-plans an overloaded day. |
| **Projects** | Every project has a repo or a folder, chosen with a folder picker (no pasting paths). Projects are split into **Work** and **Personal**, shown as cards or a list, and sorted by your own latest commit. Each has a status (Currently active or Completed), can be removed and restored, and can be filled in by AI: **Auto-fill with AI** writes the description, stakeholder and your current role from the README and files, and lists contributors from git. New projects use the same form. |
| **Focus** | Pomodoro and deep-work sessions (25 minute wind-down at home, 50 minute deep work at the office). While a session runs, low and medium alerts are held back and high priority alerts still get through. |
| **Git Monitor** | Watches your repos and alerts only on things that need action: **merge conflicts** and **pull recommended**. No noise about stale branches or uncommitted changes. |
| **Timesheet** | Easy Timesheet, described below. |
| **Upskill** | A 30 week engineering curriculum with evidence based XP. See [Upskill Challenge](#upskill-challenge). |
| **Tools: Markdown to PDF** | Write Markdown with a live paper preview and download a real PDF. See [Markdown to PDF](#markdown-to-pdf). |
| **Tools: PR Reviewer** | AI code review of a branch, your uncommitted work or one commit, plus local checks for leaked secrets and leftovers. See [PR Reviewer](#pr-reviewer). |
| **Tools: Meeting Notes** | Notes or a Teams/Zoom transcript become a summary, decisions, action items (one click into Tasks) and a follow-up email. See [Meeting Notes](#meeting-notes). |
| **Tools: API Runner** | A local Postman: collections, environments, history, cURL and Postman import. See [API Runner](#api-runner). |
| **Settings** | General (notification display), Notification history, Desktop player and **AI usage**. |

### Markdown to PDF

Under **Tools** in the dock. Write on the left, see the exact page on the right, and press **Download PDF** (or `Ctrl+P`).

- **A real PDF, not a print dialog.** The backend renders the page with headless Chrome. You get automatic page numbers, a running header and footer, clickable links, a bookmark outline built from your headings, and selectable, tagged text.
- **Markdown support:**
  - GitHub-flavoured tables, task lists, footnotes and emoji shortcodes (`:rocket:`)
  - Syntax highlighting for about 190 languages
  - KaTeX maths (`$inline$`, `$$display$$`) and Mermaid diagrams
  - GitHub callouts (`> [!NOTE]`, `[!TIP]`, `[!WARNING]` ...)
  - `[TOC]` anywhere, and `<!-- pagebreak -->` for manual page breaks
- **Page setup:**
  - Six themes: Orbit, GitHub, Academic (LaTeX look), Editorial, Technical and Nord
  - Font size and line spacing
  - A4, Letter, Legal or A5, in portrait or landscape, with narrow, normal or wide margins
  - Optional cover page, table of contents, numbered sections, and each H1 starting on a new page
- **Header and footer templates** split into `left | centre | right`, with `{title}`, `{author}`, `{date}`, `{page}` and `{pages}`. A front-matter block at the top of the file sets the title, subtitle, author and date.
- **Editor:**
  - Formatting toolbar and shortcuts (`Ctrl+B`, `Ctrl+I`, `Ctrl+K`), with lists that continue on Enter and Tab to indent
  - Paste or drop images; they are resized and stored with the document
  - Drop `.md` files to open them
  - Outline panel, synced scrolling, word count and reading time
- **Documents autosave in the browser.** Export as PDF, `.md` (images inlined), standalone `.html`, or use the browser print dialog as a fallback.
- **Works offline.** All libraries are bundled in `apps/backend/static/vendor/`: markdown-it, DOMPurify, highlight.js, KaTeX and Mermaid. Their licences are in `vendor/licenses/`. Rendered content is sanitised. The page Chrome prints has JavaScript turned off, and it can only load public images and Orbit's own static files, never localhost or private network addresses.

### PR Reviewer

Under **Tools**. Pick a project, then review a **branch against its base** (like a pull request), your **uncommitted changes**, or a **single commit**. You can add an optional focus, such as "security of the new upload endpoint".

- **Quick checks** run locally on every review, even without AI:
  - leaked secrets (AWS, Google, GitHub, Slack and OpenAI-style keys, private keys, hard-coded passwords)
  - merge-conflict markers, leftover debug statements and new TODOs
  - very large files, and code changes that come with no test changes
- **The AI review** gives:
  - a verdict (approve, comment, request changes) and a risk level
  - findings tied to a file and line, each with severity, category and a suggested fix
  - tests to add, and a ready-to-paste PR title and description
- **Diff viewer** with findings shown inline. Click a finding to jump to its line, or turn it into a task.
- **History:** past reviews are saved, and any review can be copied as Markdown.
- **Privacy and safety:**
  - Secret files (`.env`, keys, credentials) are never sent to the AI. Lockfiles, minified, generated and binary files are skipped too.
  - Only Orbit projects can be reviewed, and branch names are validated before they reach `git`.

### Meeting Notes

Under **Tools**. Paste notes or drop a transcript (`.txt`, `.md`, `.vtt`, `.srt`). Teams and Zoom transcripts are cleaned up first: timestamps are removed and each speaker's lines are merged.

- **AI output:** a summary, topics, decisions, open questions and a follow-up email. Copy the email, or open it in your mail app addressed to the attendees.
- **Action items** have an owner, a due date resolved against the meeting date ("by Friday"), a priority, and a **mine** flag based on your name.
  - Edit them in place, then **Add to Tasks**. Each task gets the meeting's project, a 5 pm due time and a link back to the meeting.
  - Items already added are never added twice.
- **Export:** copy the meeting as Markdown, or open it in Markdown to PDF.
- **Without AI,** simple rules still pick up `Action:`, `TODO:`, checkbox lines, `Decision:` lines and questions.

### API Runner

Under **Tools**. A small Postman that runs inside Orbit.

- **Requests:**
  - any method, with params, headers and a body (JSON, text, XML or form)
  - auth: Bearer, Basic or API key, sent in a header or the query
  - settings for timeout, redirects and TLS checking
- **Environments** with `{{variables}}`, values you can mark secret, and the built-ins `{{$uuid}}`, `{{$timestamp}}`, `{{$isoTimestamp}}` and `{{$randomInt}}`.
- **Collections** of saved requests, and a **history** of everything you send.
- **Responses:** status, time, size and headers. JSON is pretty-printed and highlighted, images are shown, and HTML can be previewed (in a sandbox where scripts cannot run). You can also see exactly what was sent.
- **Import and export:**
  - Paste a **cURL** command anywhere in the URL box to import it.
  - Import a **Postman collection** (v2.0 or v2.1). Its variables become an environment.
  - Export any request as cURL.
- **Requests are sent by the Orbit backend,** so browser CORS rules never apply and `localhost` APIs just work.

**Security for all three tools.** These tools read your code, create tasks and make network requests. They only accept requests that come from Orbit itself: the Host must be a loopback name and any Origin must be local. This stops other websites you have open, and DNS-rebinding tricks, from using them. Markdown to PDF has the same guard.

### Easy Timesheet

Fills your timesheet from your git commits.

- Pick a range with real dates: last month, this month, last week (with the actual dates shown), or a custom range.
- Choose which projects count. Only **Work** projects with a git repo are offered, so you can be on several projects at once. Any git host works (GitHub, Azure DevOps, others).
- Add **leaves** on a calendar by clicking one or many dates. Leave days never get entries, even if you committed that day.
- Commits are spread evenly across your working days, skipping weekends and leave. Heavy days, light days and gaps all even out, so a day with no commits still gets a sensible entry.
- Press **Generate timesheet content** and AI writes a proper description for each day, in the style of someone filling in a timesheet, based only on what the commits actually changed. It never invents meetings or results, and keeps ticket ids such as AB#1912.
- If you change the range, projects or leaves after generating, Orbit marks the content as stale until you regenerate.
- No hours are estimated.

### Desktop app

- **Notification overlay**: a transparent always-on-top banner with a priority queue. High priority is amber, medium indigo, low teal.
- **D-Bus bridge** (Linux): captures system notifications from Teams, Outlook, Slack and any other app, and shows them in the overlay.
- **Quick capture**: `Ctrl+Shift+Space` (Cmd on macOS) opens a small box anywhere. Type or speak a task.
- **Task Radar**: a small always-on-top list of your open tasks. Titles wrap, the height fits the number of tasks (with a maximum and scrolling), you can resize it and it remembers its size, and you can tick a task done right there.
- **Tray menu**: open the dashboard, start a 25 minute Pomodoro or 50 minute deep work session, stop focus, jump to Git status.
- **Desktop Player**: a small always-on-top video box (mpv and yt-dlp). Link, sound, size and visibility are controlled from Settings.

### Home and Office modes

Orbit reads your Wi-Fi name. On your office network (set in `ORBIT_OFFICE_SSID`) it is in **Office** mode, and everywhere else it is **Home** mode. Office mode can never be forced on another network, but you can pin Home mode at any time.

| | Office | Home |
|---|---|---|
| Focus default | 50 minute deep work | 25 minute wind-down |
| Appearance and default page | Office profile | Home profile |

Mode changes are silent: Orbit does not send a notification when it switches.

### Voice typing

Every AI text box has a microphone. Speak and the words appear in the box. It uses the browser's speech recognition where that works. In the Electron app, where it does not, Orbit records a short clip (it stops by itself when you stop talking) and transcribes it through Gemini at `POST /voice/transcribe`.

### Notifications

Orbit shows system notifications, task reminders and git alerts in one overlay and keeps a searchable history in Postgres (Settings, Notification history). Orbit's own mode and AI messages are not shown as notifications.

### AI features

All AI calls go through one place and are counted (see [AI usage tracking](#ai-usage-tracking-litellm)). Each one has a basic fallback, so Orbit works without AI.

| Feature | Without AI |
|---------|------------|
| Task parsing from plain language | Rule based parser |
| Rescue my day summary line | Plan without the summary |
| Project auto-fill | Contributors from git and README text |
| Timesheet descriptions | Plain commit based text |
| Voice typing in the desktop app | Browser speech recognition |

---

## How I use Orbit day to day

This is how Orbit fits into a normal working day for me.

**Start of the day.** I open the dashboard. The Tasks page already shows what is open, due today and overdue, and the Task Radar on my desktop keeps the same list in sight. If the day is overloaded I run Rescue my day and move what will not fit to tomorrow.

**Capturing things as they come.** I never open a form for a new task. `Ctrl+Shift+Space`, then I type or just say "follow up on the deployment review tomorrow at 11". Orbit picks the due time, priority and project. When something is done I tick it off in the Radar without opening anything.

**At the office versus at home.** Orbit notices my Wi-Fi. At the office it defaults my focus sessions to 50 minute deep work blocks. At home it switches to shorter 25 minute wind-down sessions. I do not have to switch anything myself.

**Focus time.** I start a session from the tray or the Focus page. Chat pings and low priority noise are held back. A real meeting reminder or a merge conflict still comes through.

**Keeping an eye on code.** My work and personal repos are registered as projects. Git Monitor only speaks up for conflicts and when a pull is recommended, so when it does, it matters. Projects are ordered by my own latest commit, so what I touched last is at the top.

**Timesheets.** At the end of the week or month I open Timesheet, choose the work projects I was on, tick my leave days on the calendar, press Generate, and copy the daily entries into the company timesheet. What used to be an hour of remembering what I did is a few minutes of checking.

**Learning.** Every day I open Upskill, do the day's assignment, log evidence (a solved problem, a practical exercise, an explain-back) and clear the reviews that are due. Progress only counts for work I can show, so the streak and rank mean something.

**Keeping an eye on cost.** Settings, AI usage shows how many AI calls Orbit made, which feature made them and what they cost against my monthly budget.

---

## Setup

### Requirements

- Linux (full support), macOS or Windows (overlay only, no D-Bus bridge)
- Python 3.11, Node.js, Docker
- Optional: `mpv` and `yt-dlp` (Desktop Player), `dunst` (D-Bus bridge), a Google Cloud project with Vertex AI (AI features), Google Chrome or Chromium (Markdown to PDF; without one, run `playwright install chromium`)

### 1. Tray icon (once)

```bash
python apps/desktop/scripts/create-tray-icon.py
```

### 2. Notification history database (Postgres in Docker)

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

- Data persists in the `notifi_pgdata` volume across restarts and reboots.
- The backend connects with a background retry, so boot ordering does not matter.
- History is optional: if Postgres is down, Orbit still runs and logging resumes when it is back.

### 3. Backend

```bash
cd apps/backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill it in, see Configuration
uvicorn main:app --port 8765
```

Open `http://localhost:8765/ui` for the dashboard and `http://localhost:8765/docs` for the interactive API docs.

To run it as a service that starts on login, create a user systemd unit (`notifi-backend.service`) that runs `uvicorn main:app --port 8765` from `apps/backend`, then `systemctl --user enable --now notifi-backend.service`. After pulling new code, restart it with `systemctl --user restart notifi-backend.service`.

### 4. Desktop app

```bash
cd apps/desktop
npm install
npm run dev          # development
npm run package      # build an installable app into apps/desktop/dist
```

### 5. D-Bus bridge (Linux, optional)

To capture system notifications from other apps:

```bash
sudo apt install dunst
# Log out and back in once. The backend then takes over the notification service on startup.
```

---

## Configuration

Copy `apps/backend/.env.example` to `apps/backend/.env`. Never commit the real `.env`.

| Variable | Purpose |
|----------|---------|
| `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, `GOOGLE_APPLICATION_CREDENTIALS`, `VERTEX_AI_MODEL` | Vertex AI for the AI features. Leave empty to use the basic fallbacks. |
| `ORBIT_OFFICE_SSID` | Your office Wi-Fi name. Office mode turns on only on this network. Empty means always Home. |
| `NOTIFI_PG_HOST`, `NOTIFI_PG_PORT`, `NOTIFI_PG_USER`, `NOTIFI_PG_PASSWORD`, `NOTIFI_PG_DB` | Notification history database. The password is required. |
| `LITELLM_BASE_URL`, `LITELLM_API_KEY`, `LITELLM_VIEWER_KEY` | Optional AI usage tracking, see below. Empty `LITELLM_BASE_URL` means Orbit calls Vertex AI directly. |

---

## AI usage tracking (LiteLLM)

Orbit can route every AI call through a local [LiteLLM](https://docs.litellm.ai) proxy that records tokens, estimated cost, latency, failures and which Orbit feature made the call (task parsing, rescue my day, project auto-fill, timesheet, voice).

- The proxy and its setup are in [`infra/litellm`](infra/litellm). Start it with `docker compose up -d`. It listens on `127.0.0.1:4000` only.
- Orbit shows the numbers in **Settings, AI usage**: calls today, tokens, cost, average response time, a daily chart, a per-feature table and your budget. The full LiteLLM dashboard is at `http://localhost:4000/ui`.
- A monthly budget can be set on the key. When it runs out the proxy refuses calls and Orbit falls back to the basic versions. Orbit never bypasses a budget.
- If the proxy is not reachable, Orbit calls Vertex AI directly for 30 seconds at a time and then tries the proxy again.
- Prompts, commit messages and audio are not stored in the usage log.

---

## Upskill Challenge

Open **Upskill** in the dock. The curriculum and plan are imported from the two documents in [`docs/upskill/`](docs/upskill). They are the source of truth, parsed on first use and never retyped.

| View | What it does |
|------|--------------|
| Console | Rank and XP ring, next gate, today's plan (planned vs actual minutes), week progress, due reviews, track mastery, streak, achievements, outstanding remediation |
| Today | One day's assignment, tasks, study blocks, evidence logging (DSA, practical, explain-back), linked topics, revision due, reflection, reschedule |
| Roadmap | All 30 weeks and 210 days with dates, status and move history |
| Library | In-depth lessons per topic (Week 1 complete: 24 lessons covering all 32 plan tasks) with runnable examples, practice and recall quizzes. Add a week by dropping Markdown files in `apps/backend/library/week-NN/` |
| Curriculum | 6 tracks, 48 modules, 585 topics. Search and filter. Per-topic notes, confidence, evidence, review history and mastery criteria |
| Reviews | Spaced repetition queue (1, 3, 7, 14, 30 days) with active-recall methods |
| Levels and Gates | 20 ranks. Each needs the XP threshold and its competency gate |
| Assessments | Weekly 100 point rubric, gate assessments, remediation, retakes |
| Projects and Interview | Design cases, machine coding, project deep dives, STAR stories, mocks, weekly milestones, AI document intelligence capstone |
| Ledger and Badges | XP ledger, study sessions, DSA solves, 26 achievements |
| Settings | Study minutes (default 180), rank thresholds, rules. Document defaults can be restored |

Rules enforced in code and covered by tests: XP only for verifiable work, each evidence item pays once, no XP for passive activity, levels need XP and the gate, passed gates are kept, failures create remediation and never deductions, "mastered" needs evidence for all five criteria including a later spaced review, and the original plan is never rewritten (only dates move, with a log).

Data lives in the same SQLite file as the rest of Orbit (`up_*` tables, created additively on startup).

---

## API reference

Interactive docs for every endpoint: **http://localhost:8765/docs**. The main groups:

| Area | Endpoints |
|------|-----------|
| Notifications | `POST /notify`, `GET /history`, `GET /history/stats`, `DELETE /history` |
| Tasks | `GET/POST /tasks`, `GET /tasks/open`, `/today`, `/upcoming`, `/overdue`, `/radar`, `POST /tasks/parse`, `GET /tasks/rescue-day`, `PATCH/DELETE /tasks/{id}`, `POST /tasks/{id}/complete`, `/cancel`, `/snooze` |
| Reminders | `GET/POST /reminders`, `POST /reminders/{id}/snooze`, `/dismiss` |
| Focus | `POST /focus/start`, `POST /focus/stop`, `GET /focus/status` |
| Git | `GET/POST/DELETE /git/repos`, `GET /git/status` |
| Projects | `GET/POST /projects`, `PATCH /projects/{name}/meta`, `/status`, `/kind`, `DELETE /projects/{name}`, `POST /projects/autofill`, `GET /projects/contributors`, `GET /projects/browse` |
| Timesheet | `GET /timesheet/easy`, `GET/PUT /timesheet/settings`, `GET/POST /timesheet/leaves`, `DELETE /timesheet/leaves/{id}` |
| Mode | `GET /mode`, `POST /mode` |
| Voice | `POST /voice/transcribe` |
| AI usage | `GET /llm/status`, `GET /llm/usage` |
| Upskill | `GET /upskill/dashboard` and the rest under **upskill** in `/docs` |
| Markdown to PDF | `GET /md2pdf/status`, `POST /md2pdf/pdf` |
| PR Reviewer | `GET /pr-review/repos`, `GET /pr-review/branches`, `POST /pr-review/review`, `GET/DELETE /pr-review/history/{id}` |
| Meeting Notes | `GET /meetings`, `POST /meetings/analyze`, `GET/PATCH/DELETE /meetings/{id}`, `GET /meetings/{id}/markdown`, `POST /meetings/{id}/tasks` |
| API Runner | `GET /api-runner/state`, `POST /api-runner/send`, collections, requests and environments CRUD, `GET/DELETE /api-runner/history`, `POST /api-runner/import/curl`, `/import/postman` |
| System | `GET /health`, `WS /ws` (the desktop app connects here) |

### Sending your own notification

```bash
curl -X POST http://localhost:8765/notify \
  -H "Content-Type: application/json" \
  -d '{"title":"PR approved","body":"feature/dark-mode is ready to merge","priority":"medium"}'
```

Only `title`, `body` and `priority` are required. `source` and `actions` (buttons with a URL) are optional. One endpoint, no SDK, no schema changes on the desktop side.

---

## Architecture

```
System apps (Teams, Slack, Outlook, ...)
  |  libnotify -> D-Bus Notify()
  v
org.freedesktop.Notifications   (Orbit owns this on Linux)
  |
  v                            +-----------------------------------+
FastAPI :8765  <---------------+  Any integration                  |
  |                            |  (POST /notify)                   |
  |                            +-----------------------------------+
  |
  +-- TaskService, ProjectService, TimesheetService
  +-- ModeService       (Wi-Fi poll, Home / Office)
  +-- GitService        (poll loop, conflicts and pull recommended)
  +-- FocusService      (asyncio timer)
  +-- ReminderService   (due-time check loop)
  +-- LLM gateway ------> LiteLLM proxy :4000 ------> Vertex AI (Gemini)
  +-- PdfRenderer       (headless Chrome via Playwright, Markdown to PDF)
  +-- Tools             (PR Reviewer, Meeting Notes, API Runner; local-origin only)
  |                       (usage, cost, budget)
  +-- NotificationService
        |  WebSocket push (ws://localhost:8765/ws)
        v
  Electron main process  (overlay, quick capture, task radar, tray)
        |  IPC
        v
  React renderer
```

Storage: SQLite (`apps/backend/notifi.db`) for app state, Postgres for the notification history, and a separate Postgres database (`litellm`) for AI usage records.

### Focus Mode suppression

```
push(payload)
  +- focus_service.should_suppress(priority)?
       +- running and low/medium  -> held back
       +- running and high        -> delivered
          idle                    -> delivered
```

### Priority queue

| Priority | Accent | Inserted |
|----------|--------|----------|
| high | Amber | Before medium and low |
| medium | Indigo | Before low |
| low | Teal | Appended at the end |

First in, first out within the same level.

---

## Testing

```bash
cd apps/backend && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest tests          # uses temporary databases, never touches notifi.db
```

To send test notifications:

```bash
python dev_notify.py high
python dev_notify.py burst
python dev_notify.py custom "My Title" "My body" high
notify-send "Test" "This came from the system"     # goes through the D-Bus bridge when active
```

---

## Platform notes

| Platform | Notes |
|----------|-------|
| Linux (X11) | Full support. D-Bus bridge works. |
| Linux (Wayland) | `alwaysOnTop` is advisory. Use `ELECTRON_OZONE_PLATFORM_HINT=x11 npm run dev` for a reliable overlay. |
| Ubuntu / GNOME | Install `dunst` first so the D-Bus bridge can take the notification name. |
| macOS | Overlay works. The D-Bus bridge does not apply. |
| Windows | Overlay works. The D-Bus bridge does not apply. |

---

## Security notes

- The backend has no login and is meant to listen on `localhost` only. Do not expose port 8765 to a network.
- Keep `.env` files, the `credentials/` folder, `notifi.db` and any database backups out of git (the `.gitignore` already does).
- The Postgres port is published on `127.0.0.1` only, with a password you choose.
