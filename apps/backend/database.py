import os
import aiosqlite

# NOTIFI_DB_PATH lets tests (and power users) point Orbit at a different SQLite file.
DB_PATH = os.environ.get("NOTIFI_DB_PATH") or os.path.join(os.path.dirname(__file__), "notifi.db")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS reminders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT    NOT NULL,
    body          TEXT    NOT NULL DEFAULT '',
    priority      TEXT    NOT NULL DEFAULT 'medium',
    due_at        REAL    NOT NULL,
    recurrence    TEXT,
    snoozed_until REAL,
    dismissed     INTEGER NOT NULL DEFAULT 0,
    created_at    REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS focus_sessions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at   REAL    NOT NULL,
    duration_min INTEGER NOT NULL DEFAULT 25,
    break_min    INTEGER NOT NULL DEFAULT 5,
    state        TEXT    NOT NULL DEFAULT 'running',
    ends_at      REAL    NOT NULL,
    completed_at REAL,
    created_at   REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS git_repos (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    path       TEXT    NOT NULL UNIQUE,
    label      TEXT,
    enabled    INTEGER NOT NULL DEFAULT 1,
    created_at REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS nba_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    source     TEXT    NOT NULL,
    action     TEXT    NOT NULL,
    priority   TEXT    NOT NULL DEFAULT 'medium',
    metadata   TEXT,
    created_at REAL    NOT NULL,
    resolved   INTEGER NOT NULL DEFAULT 0
);

-- Desktop video player (single-row settings)
CREATE TABLE IF NOT EXISTS player_settings (
    id      INTEGER PRIMARY KEY CHECK (id = 1),
    url     TEXT    NOT NULL,
    volume  INTEGER NOT NULL DEFAULT 60,
    muted   INTEGER NOT NULL DEFAULT 0,
    width   INTEGER NOT NULL DEFAULT 360,
    height  INTEGER NOT NULL DEFAULT 203,
    pos_x   INTEGER NOT NULL DEFAULT 40,
    pos_y   INTEGER NOT NULL DEFAULT 40,
    on_top  INTEGER NOT NULL DEFAULT 1,
    enabled INTEGER NOT NULL DEFAULT 1
);

-- Home / Office mode (single-row state)
CREATE TABLE IF NOT EXISTS mode_state (
    id     INTEGER PRIMARY KEY CHECK (id = 1),
    pref   TEXT NOT NULL DEFAULT 'auto',    -- auto | office | home
    active TEXT NOT NULL DEFAULT 'home'     -- office | home (last resolved)
);

-- Orbit Tasks
CREATE TABLE IF NOT EXISTS tasks (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    title             TEXT    NOT NULL,
    notes             TEXT    NOT NULL DEFAULT '',
    status            TEXT    NOT NULL DEFAULT 'backlog',   -- backlog|active|completed|cancelled
    priority          TEXT    NOT NULL DEFAULT 'medium',
    due_at            REAL,
    estimated_minutes INTEGER,
    actual_minutes    INTEGER NOT NULL DEFAULT 0,
    recurrence        TEXT,                                 -- 'daily' | 'weekly' | NULL
    project           TEXT,
    url               TEXT,
    repo_path         TEXT,
    branch            TEXT,
    parent_task_id    INTEGER REFERENCES tasks(id),
    tags              TEXT,                                 -- comma-joined
    snoozed_until     REAL,
    started_at        REAL,
    completed_at      REAL,
    created_at        REAL    NOT NULL,
    updated_at        REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_due_at       ON tasks(due_at);
CREATE INDEX IF NOT EXISTS idx_tasks_status       ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_priority     ON tasks(priority);
CREATE INDEX IF NOT EXISTS idx_tasks_repo         ON tasks(repo_path);
CREATE INDEX IF NOT EXISTS idx_tasks_completed_at ON tasks(completed_at);

-- Task Radar overlay window position/size (single-row settings)
CREATE TABLE IF NOT EXISTS task_radar_settings (
    id        INTEGER PRIMARY KEY CHECK (id = 1),
    pos_x     INTEGER NOT NULL DEFAULT 40,
    pos_y     INTEGER NOT NULL DEFAULT 40,
    width     INTEGER NOT NULL DEFAULT 260,
    collapsed INTEGER NOT NULL DEFAULT 0
);

-- Task dependencies (a task may depend on / be blocked by others)
CREATE TABLE IF NOT EXISTS task_dependencies (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id        INTEGER NOT NULL REFERENCES tasks(id),
    depends_on_id  INTEGER NOT NULL REFERENCES tasks(id),
    created_at     REAL    NOT NULL,
    UNIQUE(task_id, depends_on_id)
);
CREATE INDEX IF NOT EXISTS idx_task_deps_task        ON task_dependencies(task_id);
CREATE INDEX IF NOT EXISTS idx_task_deps_depends_on  ON task_dependencies(depends_on_id);

-- Editable metadata for a "project" (see services/project_service.py — a
-- project itself is never persisted, it's derived from watched repos + task
-- tags; this table just attaches optional human-written context to a
-- project name, matched case-insensitively like everywhere else projects
-- are matched by name).
-- Easy Timesheet: leave days (excluded when work is spread) and the person's timesheet preferences
CREATE TABLE IF NOT EXISTS timesheet_leaves (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    start_date TEXT    NOT NULL,                       -- YYYY-MM-DD, inclusive
    end_date   TEXT    NOT NULL,                       -- YYYY-MM-DD, inclusive
    kind       TEXT    NOT NULL DEFAULT 'leave',       -- annual | sick | holiday | other
    note       TEXT    NOT NULL DEFAULT '',
    created_at REAL    NOT NULL
);
CREATE TABLE IF NOT EXISTS timesheet_settings (
    id                INTEGER PRIMARY KEY CHECK (id = 1),
    excluded_projects TEXT NOT NULL DEFAULT '[]',      -- JSON list; new work projects are included by default
    workdays          TEXT NOT NULL DEFAULT '1,2,3,4,5', -- ISO weekdays, 1 = Monday
    spread            TEXT NOT NULL DEFAULT 'even'     -- 'even' | 'actual'
);

CREATE TABLE IF NOT EXISTS project_meta (
    name         TEXT PRIMARY KEY COLLATE NOCASE,
    description  TEXT NOT NULL DEFAULT '',
    stakeholder  TEXT NOT NULL DEFAULT '',
    current_role TEXT NOT NULL DEFAULT '',
    updated_at   REAL NOT NULL
);

-- ═════════════════ Upskill Challenge (all tables prefixed up_) ═════════════════
-- Additive only: CREATE IF NOT EXISTS, never alters/drops existing Orbit tables.
-- Curriculum/plan rows are (re)seeded idempotently from docs/upskill/*.md by key;
-- user progress lives in separate tables keyed by those stable ids, so a content
-- refresh can never erase progress.
CREATE TABLE IF NOT EXISTS up_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS up_tracks (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS up_modules (
    id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL UNIQUE,
    track_id INTEGER NOT NULL, ord INTEGER NOT NULL, title TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS up_topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL UNIQUE,
    module_id INTEGER NOT NULL, track_id INTEGER NOT NULL, ord INTEGER NOT NULL,
    title TEXT NOT NULL, subtopics TEXT NOT NULL DEFAULT '[]');
CREATE INDEX IF NOT EXISTS idx_up_topics_module ON up_topics(module_id);
CREATE TABLE IF NOT EXISTS up_topic_progress (
    topic_id INTEGER PRIMARY KEY, status TEXT NOT NULL DEFAULT 'not_started',
    confidence INTEGER, difficulty INTEGER,
    notes TEXT NOT NULL DEFAULT '', reflection TEXT NOT NULL DEFAULT '',
    first_learned_at TEXT, last_practiced_at TEXT, next_review_date TEXT,
    review_stage INTEGER NOT NULL DEFAULT 0, review_cycles INTEGER NOT NULL DEFAULT 0,
    mastered_at TEXT, updated_at REAL);
CREATE TABLE IF NOT EXISTS up_evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT, topic_id INTEGER, day_no INTEGER,
    type TEXT NOT NULL, criteria TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', date TEXT NOT NULL, created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_up_evidence_topic ON up_evidence(topic_id);
CREATE TABLE IF NOT EXISTS up_plan_weeks (
    week INTEGER PRIMARY KEY, title TEXT NOT NULL, focus TEXT NOT NULL,
    target_rank TEXT NOT NULL, deliverable TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS up_plan_days (
    day_no INTEGER PRIMARY KEY, week INTEGER NOT NULL, day_in_week INTEGER NOT NULL,
    label TEXT NOT NULL, plan_text TEXT NOT NULL, is_review INTEGER NOT NULL DEFAULT 0,
    tasks TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS up_day_state (
    day_no INTEGER PRIMARY KEY, scheduled_date TEXT, original_date TEXT,
    status TEXT NOT NULL DEFAULT 'planned',      -- planned|in_progress|completed|partial
    reflection TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
    completed_at REAL, move_count INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS up_day_tasks (
    day_no INTEGER NOT NULL, idx INTEGER NOT NULL, done INTEGER NOT NULL DEFAULT 0, done_at REAL,
    PRIMARY KEY (day_no, idx));
CREATE TABLE IF NOT EXISTS up_day_topics (
    day_no INTEGER NOT NULL, topic_id INTEGER NOT NULL, PRIMARY KEY (day_no, topic_id));
CREATE TABLE IF NOT EXISTS up_reschedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT, day_no INTEGER NOT NULL, from_date TEXT, to_date TEXT,
    kind TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS up_blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, day_no INTEGER, date TEXT NOT NULL,
    category TEXT NOT NULL, minutes INTEGER NOT NULL, topic_id INTEGER,
    learned TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_up_blocks_date ON up_blocks(date);
CREATE TABLE IF NOT EXISTS up_xp_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, date TEXT NOT NULL,
    activity TEXT NOT NULL, xp INTEGER NOT NULL, track TEXT, minutes INTEGER,
    evidence TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
    dedupe_key TEXT NOT NULL UNIQUE, ref_type TEXT, ref_id INTEGER, day_no INTEGER);
CREATE INDEX IF NOT EXISTS idx_up_xp_date ON up_xp_events(date);
CREATE TABLE IF NOT EXISTS up_dsa_solves (
    id INTEGER PRIMARY KEY AUTOINCREMENT, problem_key TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
    url TEXT NOT NULL DEFAULT '', difficulty TEXT, pattern TEXT NOT NULL DEFAULT '',
    approach TEXT NOT NULL, time_complexity TEXT NOT NULL, space_complexity TEXT NOT NULL DEFAULT '',
    independent INTEGER NOT NULL DEFAULT 1, hints_used INTEGER NOT NULL DEFAULT 0, minutes INTEGER,
    topic_id INTEGER, day_no INTEGER, date TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS up_artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, tag TEXT, title TEXT NOT NULL, url TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '', topic_id INTEGER, day_no INTEGER, date TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS up_gates (
    level INTEGER PRIMARY KEY, status TEXT NOT NULL DEFAULT 'pending', passed_at TEXT, notes TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS up_gate_evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT, level INTEGER NOT NULL, req_key TEXT NOT NULL,
    url TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL,
    UNIQUE(level, req_key));
CREATE TABLE IF NOT EXISTS up_level_history (
    level INTEGER PRIMARY KEY, activated_at TEXT NOT NULL, xp_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS up_assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,   -- diagnostic|weekly|gate
    week INTEGER, level INTEGER, attempt_no INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'in_progress',                 -- in_progress|passed|needs_remediation|recorded
    tasks TEXT NOT NULL DEFAULT '[]', sections TEXT NOT NULL DEFAULT '{}', applicable TEXT NOT NULL DEFAULT '[]',
    total REAL, passed INTEGER NOT NULL DEFAULT 0, feedback TEXT NOT NULL DEFAULT '',
    evidence TEXT NOT NULL DEFAULT '', track_scores TEXT NOT NULL DEFAULT '{}',
    retake_date TEXT, xp_event_id INTEGER, started_at REAL NOT NULL, completed_at REAL, date TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS up_remediation (
    id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, source_id INTEGER, topic_id INTEGER,
    week INTEGER, title TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open',
    due_date TEXT, created_at REAL NOT NULL, completed_at REAL, resolution TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS up_review_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, topic_id INTEGER NOT NULL, date TEXT NOT NULL,
    outcome TEXT NOT NULL,                                      -- success|fail|snoozed
    method TEXT, stage_before INTEGER, stage_after INTEGER, due_before TEXT, due_after TEXT,
    notes TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_up_review_topic ON up_review_log(topic_id);
CREATE TABLE IF NOT EXISTS up_achievements (
    key TEXT PRIMARY KEY, unlocked_at REAL NOT NULL, date TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS up_rest_days (date TEXT PRIMARY KEY, reason TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS up_milestones (
    week INTEGER PRIMARY KEY, status TEXT NOT NULL DEFAULT 'pending', url TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '', accepted_at TEXT);
CREATE TABLE IF NOT EXISTS up_weekly_reflections (
    week INTEGER PRIMARY KEY, answers TEXT NOT NULL DEFAULT '{}', updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS up_design_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
    custom INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'not_started',  -- not_started|in_progress|completed|defended
    sections TEXT NOT NULL DEFAULT '{}', diagram_url TEXT NOT NULL DEFAULT '',
    feedback TEXT NOT NULL DEFAULT '', completed_at TEXT);
CREATE TABLE IF NOT EXISTS up_machine_coding (
    id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started', time_limit_min INTEGER NOT NULL DEFAULT 90,
    minutes_taken INTEGER, tests_passed INTEGER NOT NULL DEFAULT 0, repo_url TEXT NOT NULL DEFAULT '',
    complexity TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', completed_at TEXT);
CREATE TABLE IF NOT EXISTS up_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'primary',
    is_ai INTEGER NOT NULL DEFAULT 0, description TEXT NOT NULL DEFAULT '', sections TEXT NOT NULL DEFAULT '{}',
    rehearsed INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS up_star_stories (
    id INTEGER PRIMARY KEY AUTOINCREMENT, prompt TEXT NOT NULL, custom INTEGER NOT NULL DEFAULT 0,
    title TEXT NOT NULL DEFAULT '', situation TEXT NOT NULL DEFAULT '', task TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '', reflection TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS up_mocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, date TEXT NOT NULL, duration_min INTEGER,
    score REAL, feedback TEXT NOT NULL, improvements TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS up_library_progress (
    lesson_id TEXT PRIMARY KEY, studied_at TEXT NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS up_capstone_items (
    ord INTEGER PRIMARY KEY, label TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0,
    url TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', done_at TEXT);
CREATE TABLE IF NOT EXISTS up_capstone_milestones (
    day_no INTEGER PRIMARY KEY, label TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0,
    url TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', done_at TEXT);

-- ═════════════════ Tools (additive only) ═════════════════
-- PR Reviewer: one row per review (result and stats are JSON)
CREATE TABLE IF NOT EXISTS tool_pr_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL DEFAULT '', repo_path TEXT NOT NULL,
    mode TEXT NOT NULL, base TEXT NOT NULL DEFAULT '', head TEXT NOT NULL DEFAULT '',
    verdict TEXT NOT NULL DEFAULT '', risk TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '',
    result TEXT NOT NULL DEFAULT '{}', stats TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL);
-- Meeting Notes: the raw notes plus the structured result (JSON)
CREATE TABLE IF NOT EXISTS tool_meetings (
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL DEFAULT '', meeting_date TEXT NOT NULL DEFAULT '',
    project TEXT NOT NULL DEFAULT '', attendees TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
    result TEXT NOT NULL DEFAULT '{}', source TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL);
-- API Runner: collections, saved requests, environments and send history
CREATE TABLE IF NOT EXISTS api_collections (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, sort INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS api_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, collection_id INTEGER REFERENCES api_collections(id),
    name TEXT NOT NULL DEFAULT 'New request', spec TEXT NOT NULL DEFAULT '{}', sort INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS api_envs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, vars TEXT NOT NULL DEFAULT '[]', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS api_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, method TEXT NOT NULL, url TEXT NOT NULL, status INTEGER,
    ms INTEGER, size INTEGER, spec TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL);
"""


async def _ensure_column(db: aiosqlite.Connection, table: str, column: str, decl: str) -> None:
    """Idempotently add a column to an existing table (no migration framework
    exists here; CREATE TABLE IF NOT EXISTS alone can't retrofit a column
    onto a table that was already created by an earlier schema version)."""
    cursor = await db.execute(f"PRAGMA table_info({table})")
    existing = {row[1] for row in await cursor.fetchall()}
    if column not in existing:
        await db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.executescript(_SCHEMA)
        await _ensure_column(db, "tasks", "snoozed_until", "REAL")
        await _ensure_column(db, "project_meta", "status", "TEXT NOT NULL DEFAULT 'active'")
        await _ensure_column(db, "project_meta", "folder_path", "TEXT NOT NULL DEFAULT ''")
        await _ensure_column(db, "project_meta", "kind", "TEXT NOT NULL DEFAULT 'work'")
        await _ensure_column(db, "project_meta", "manual", "INTEGER NOT NULL DEFAULT 0")   # 1 = created with 'New project'
        await db.commit()
