"""
Notification history: persistent store backed by Postgres (Docker container).

Every notification that passes through NotificationService.push() is logged here,
including notifications suppressed by Focus Mode (we record what happened, even
if it wasn't shown). This is separate from the SQLite store used for reminders /
focus / git / nba. Those are app state; this is an append-only event log.

Postgres connection is configured via env vars (see defaults below). The
container is started with (choose your own password and put the same value in NOTIFI_PG_PASSWORD):
  docker network create orbit-net
  docker run -d --name notifi-postgres --restart unless-stopped --network orbit-net \
    -e POSTGRES_USER=notifi -e POSTGRES_PASSWORD=<password> \
    -e POSTGRES_DB=notifi -p 127.0.0.1:54329:5432 \
    -v notifi_pgdata:/var/lib/postgresql/data postgres:16-alpine
The port is published on 127.0.0.1 only, so other computers on the network cannot reach the database.
"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, Optional

import asyncpg

logger = logging.getLogger(__name__)

PG_HOST = os.environ.get("NOTIFI_PG_HOST", "localhost")
PG_PORT = int(os.environ.get("NOTIFI_PG_PORT", "54329"))
PG_USER = os.environ.get("NOTIFI_PG_USER", "notifi")
PG_PASSWORD = os.environ.get("NOTIFI_PG_PASSWORD", "")      # no default: set it in .env
PG_DB = os.environ.get("NOTIFI_PG_DB", "notifi")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS notifications (
    id          BIGSERIAL PRIMARY KEY,
    title       TEXT        NOT NULL,
    body        TEXT        NOT NULL DEFAULT '',
    priority    TEXT        NOT NULL DEFAULT 'medium',
    source      TEXT,
    suppressed  BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_notifications_created_at ON notifications (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_source     ON notifications (source);
CREATE INDEX IF NOT EXISTS idx_notifications_priority   ON notifications (priority);
"""


class HistoryStore:
    def __init__(self) -> None:
        self._pool: Optional[asyncpg.Pool] = None

    @property
    def available(self) -> bool:
        return self._pool is not None

    async def connect(self) -> None:
        """Create the connection pool and ensure the schema exists.

        Raises on failure. The caller decides whether to treat Postgres as
        required or optional.
        """
        self._pool = await asyncpg.create_pool(
            host=PG_HOST, port=PG_PORT, user=PG_USER,
            password=PG_PASSWORD, database=PG_DB,
            min_size=1, max_size=5, command_timeout=10,
        )
        async with self._pool.acquire() as conn:
            await conn.execute(_SCHEMA)
        logger.info("History store connected (postgres %s:%s)", PG_HOST, PG_PORT)

    async def connect_with_retry(self, attempts: int = 30, delay: float = 2.0) -> None:
        """Retry the initial connection in the background.

        Handles the reboot race where the backend's systemd service starts
        before the Postgres container is accepting connections. History logging
        comes online automatically once Postgres is reachable.
        """
        for i in range(1, attempts + 1):
            try:
                await self.connect()
                return
            except Exception as e:
                if i == attempts:
                    logger.warning(
                        "History store: gave up after %d attempts (postgres unreachable): %s",
                        attempts, e,
                    )
                    return
                await asyncio.sleep(delay)

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None

    async def record(
        self, title: str, body: str, priority: str,
        source: Optional[str], suppressed: bool = False,
    ) -> None:
        if not self._pool:
            return
        try:
            async with self._pool.acquire() as conn:
                await conn.execute(
                    """INSERT INTO notifications (title, body, priority, source, suppressed)
                       VALUES ($1, $2, $3, $4, $5)""",
                    title, body, priority, source, suppressed,
                )
        except Exception:
            logger.exception("Failed to record notification history")

    async def list(
        self, limit: int = 100, offset: int = 0,
        source: Optional[str] = None, priority: Optional[str] = None,
        search: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        if not self._pool:
            return []
        clauses, args = [], []
        if source:
            args.append(source);   clauses.append(f"source = ${len(args)}")
        if priority:
            args.append(priority); clauses.append(f"priority = ${len(args)}")
        if search:
            args.append(f"%{search}%")
            clauses.append(f"(title ILIKE ${len(args)} OR body ILIKE ${len(args)})")
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""

        args.append(limit);  limit_pos  = len(args)
        args.append(offset); offset_pos = len(args)
        sql = f"""
            SELECT id, title, body, priority, source, suppressed,
                   extract(epoch from created_at) AS created_at
            FROM notifications
            {where}
            ORDER BY created_at DESC
            LIMIT ${limit_pos} OFFSET ${offset_pos}
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql, *args)
        return [dict(r) for r in rows]

    async def stats(self) -> dict[str, Any]:
        if not self._pool:
            return {"total": 0, "by_priority": {}, "by_source": [], "today": 0}
        async with self._pool.acquire() as conn:
            total = await conn.fetchval("SELECT count(*) FROM notifications")
            today = await conn.fetchval(
                "SELECT count(*) FROM notifications WHERE created_at >= date_trunc('day', now())"
            )
            by_priority = await conn.fetch(
                "SELECT priority, count(*) AS n FROM notifications GROUP BY priority"
            )
            by_source = await conn.fetch(
                """SELECT coalesce(source, 'Unknown') AS source, count(*) AS n
                   FROM notifications GROUP BY source ORDER BY n DESC LIMIT 10"""
            )
        return {
            "total": total,
            "today": today,
            "by_priority": {r["priority"]: r["n"] for r in by_priority},
            "by_source": [{"source": r["source"], "count": r["n"]} for r in by_source],
        }

    async def clear(self) -> int:
        if not self._pool:
            return 0
        async with self._pool.acquire() as conn:
            n = await conn.fetchval("SELECT count(*) FROM notifications")
            await conn.execute("TRUNCATE notifications RESTART IDENTITY")
        return n


history_store = HistoryStore()
