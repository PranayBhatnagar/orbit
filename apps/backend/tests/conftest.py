"""Shared fixtures: every test gets a fresh SQLite file and a controllable clock."""
import asyncio
import os
import sqlite3
import sys
from datetime import date, timedelta

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)


class Clock:
    def __init__(self):
        self.d = date(2026, 1, 5)

    def set(self, s):
        self.d = date.fromisoformat(s)

    def advance(self, n=1):
        self.d += timedelta(days=n)

    @property
    def s(self):
        return self.d.isoformat()


@pytest.fixture
def clock(monkeypatch):
    from services import upskill_core as K
    c = Clock()
    monkeypatch.setattr(K, "today", lambda: c.d)
    return c


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    import database
    from services import upskill_learning as L
    p = str(tmp_path / "orbit-test.db")
    monkeypatch.setattr(database, "DB_PATH", p)
    monkeypatch.setattr(L, "_seeded_for", None)
    asyncio.run(database.init_db())
    return p


@pytest.fixture
def api(db_path, clock):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers.upskill import router
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


@pytest.fixture
def sql(db_path):
    def run(q, args=()):
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        try:
            cur = con.execute(q, args)
            rows = [dict(r) for r in cur.fetchall()] if cur.description else []
            con.commit()
            return rows
        finally:
            con.close()
    return run


@pytest.fixture
def started(api):
    r = api.post("/upskill/start", json={"goal": "Become a strong AI/backend engineer"})
    assert r.status_code == 200, r.text
    return api


def topic_id(api, title):
    tree = api.get("/upskill/curriculum").json()
    for t in tree["tracks"]:
        for m in t["modules"]:
            for i in m["topics"]:
                if i["title"] == title:
                    return i["id"]
    raise AssertionError(f"topic not found: {title}")


def add_xp(sql, xp, key="test"):
    sql("INSERT INTO up_xp_events(ts,date,activity,xp,dedupe_key) VALUES (0,'2026-01-05','test',?,?)", (xp, key))
