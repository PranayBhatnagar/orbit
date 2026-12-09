"""Tools: origin guard, PR Reviewer, Meeting Notes and API Runner (all on temp databases)."""
import asyncio
import json
import os
import subprocess

import httpx
import pytest

from services import api_runner_service as AR
from services import meeting_service as MT
from services import pr_review_service as PR
from services import tools_common as TC


@pytest.fixture
def tdb(tmp_path, monkeypatch):
    """A fresh SQLite file patched into every module these tools touch (never the live notifi.db)."""
    import database
    from services import project_service, task_service
    p = str(tmp_path / "tools-test.db")
    for mod in (database, PR, MT, AR, task_service, project_service):
        monkeypatch.setattr(mod, "DB_PATH", p)
    asyncio.run(database.init_db())
    return p


def run(coro):
    return asyncio.run(coro)


# ── origin guard ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("host,origin,ok", [
    ("localhost:8765", None, True),
    ("127.0.0.1:8765", "http://127.0.0.1:8765", True),
    ("localhost:8765", "http://localhost:8765", True),
    ("[::1]:8765", "http://[::1]:8765", True),
    ("localhost:8765", "https://evil.example", False),
    ("localhost:8765", "null", False),
    ("evil.example:8765", None, False),                       # DNS rebinding: Host is the attacker's name
    ("evil.example:8765", "http://evil.example:8765", False),
    ("192.168.1.5:8765", None, False),
])
def test_is_local_request(host, origin, ok):
    assert TC.is_local_request(host, origin) is ok


def test_guard_on_routes(tdb):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers.tools import ar, mt, pr
    app = FastAPI()
    for r in (pr, mt, ar):
        app.include_router(r)
    c = TestClient(app, base_url="http://localhost:8765")
    assert c.get("/api-runner/state").status_code == 200
    assert c.get("/api-runner/state", headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.get("/meetings", headers={"Origin": "http://localhost:8765"}).status_code == 200
    evil = TestClient(app, base_url="http://evil.example:8765")
    assert evil.get("/api-runner/state").status_code == 403
    assert evil.post("/api-runner/send", json={"spec": {"url": "http://127.0.0.1"}}).status_code == 403


# ── PR Reviewer: pure helpers ─────────────────────────────────────────────────

DIFF = """diff --git a/app/api.py b/app/api.py
index 111..222 100644
--- a/app/api.py
+++ b/app/api.py
@@ -10,4 +10,6 @@ def handler():
     a = 1
-    b = 2
+    b = 3
+    print("debug")
+    API_KEY = "abcd1234efgh5678"
     return a
diff --git a/.env b/.env
new file mode 100644
--- /dev/null
+++ b/.env
@@ -0,0 +1 @@
+SECRET=xyz
diff --git a/package-lock.json b/package-lock.json
--- a/package-lock.json
+++ b/package-lock.json
@@ -1 +1 @@
-{}
+{"a":1}
diff --git a/old.txt b/new.txt
similarity index 90%
rename from old.txt
rename to new.txt
"""


def test_parse_diff_and_classify():
    files = {f.path: f for f in PR.parse_diff(DIFF)}
    api = files["app/api.py"]
    assert (api.additions, api.deletions, api.status) == (3, 1, "modified")
    assert files[".env"].status == "added" and files[".env"].skip == "secret"
    assert files["package-lock.json"].skip == "noise"
    assert files["new.txt"].status == "renamed" and files["new.txt"].old_path == "old.txt"
    assert PR.classify_path(".env.example") is None
    assert PR.classify_path("deploy/keys/server.pem") == "secret"
    assert PR.classify_path("web/dist/app.min.js") == "noise"
    assert PR.classify_path("src/main.py") is None


def test_added_lines_and_annotation_use_new_line_numbers():
    api = next(f for f in PR.parse_diff(DIFF) if f.path == "app/api.py")
    assert list(PR.added_lines(api)) == [(11, "    b = 3"), (12, '    print("debug")'), (13, '    API_KEY = "abcd1234efgh5678"')]
    text = PR.annotate_for_ai(api, 10_000)
    assert "   11 +    b = 3" in text and "      -    b = 2" in text and "   14      return a" in text


def test_quick_checks():
    files = PR.parse_diff(DIFF + """diff --git a/web/x.js b/web/x.js
--- a/web/x.js
+++ b/web/x.js
@@ -1,1 +1,4 @@
 const a = 1
+console.log(a)
+// TODO: remove this
+<<<<<<< HEAD
""")
    found = PR.quick_checks(files)
    titles = {(f["file"], f["title"]) for f in found}
    assert ("app/api.py", "Hard-coded credential in code") in titles
    assert ("app/api.py", "Debug statement left in") in titles
    assert (".env", "Secret file in the change") in titles
    assert ("web/x.js", "Merge conflict marker") in titles
    assert ("web/x.js", "New TODO") in titles
    assert any(f["title"] == "No test changes" for f in found)
    sec = next(f for f in found if f["title"] == "Hard-coded credential in code")
    assert sec["line"] == 13 and sec["severity"] == "blocker"


def test_valid_ref():
    assert PR.valid_ref("origin/main") and PR.valid_ref("feature/x-1") and PR.valid_ref("HEAD~2")
    assert not PR.valid_ref("--output=/tmp/x") and not PR.valid_ref("a..b") and not PR.valid_ref("a b") and not PR.valid_ref("")


def test_validate_ai_snaps_paths_and_defaults():
    raw = {"summary": "Adds a thing — nicely", "verdict": "bogus", "risk": "high", "risk_reason": "", "pr_title": "t",
           "pr_description": "d", "tests_to_add": ["x"], "strengths": [],
           "findings": [{"severity": "major", "category": "bug", "file": "api.py", "line": "7", "title": "Off by one", "detail": "d", "suggestion": ""},
                        {"severity": "weird", "category": "?", "file": "nope.py", "line": 3, "title": "Elsewhere", "detail": "", "suggestion": ""},
                        {"title": ""}]}
    out = PR._validate_ai(raw, {"app/api.py"})
    assert out["verdict"] == "comment" and out["summary"] == "Adds a thing , nicely"
    f1, f2 = out["findings"]
    assert (f1["file"], f1["line"], f1["severity"]) == ("app/api.py", 7, "major")
    assert (f2["file"], f2["line"], f2["severity"], f2["category"]) == ("", 0, "minor", "readability")


# ── PR Reviewer: against a real temp repo ─────────────────────────────────────

def _git(repo, *args):
    subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com",
                        "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.com"})


@pytest.fixture
def repo(tmp_path):
    r = str(tmp_path / "repo")
    os.makedirs(r)
    _git(r, "init", "-q", "-b", "main")
    with open(os.path.join(r, "app.py"), "w") as f:
        f.write("def add(a, b):\n    return a + b\n")
    _git(r, "add", ".")
    _git(r, "commit", "-q", "-m", "initial")
    _git(r, "checkout", "-q", "-b", "feature/sub")
    with open(os.path.join(r, "app.py"), "a") as f:
        f.write("\n\ndef sub(a, b):\n    print('x')\n    return a - b\n")
    _git(r, "commit", "-qam", "add sub")
    return r


def test_collect_modes(repo):
    b = PR.branches(repo)
    assert b["current"] == "feature/sub" and b["default_base"] == "main" and "main" in b["local"]
    c = PR.collect(repo, "branch", "main", "feature/sub")
    assert [f.path for f in c["files"]] == ["app.py"] and c["commits"][0]["subject"] == "add sub"
    with open(os.path.join(repo, "app.py"), "a") as f:
        f.write("# TODO later\n")
    with open(os.path.join(repo, "notes.md"), "w") as f:
        f.write("hello\n")
    w = PR.collect(repo, "working")
    assert {f.path for f in w["files"]} == {"app.py", "notes.md"}
    one = PR.collect(repo, "commit", head=b["commits"][0]["sha"])
    assert one["files"][0].additions == 5
    with pytest.raises(ValueError):
        PR.collect(repo, "branch", "--evil", "main")
    with pytest.raises(ValueError):
        PR.collect(repo, "branch", "nope", "main")


def test_review_end_to_end(tdb, repo, monkeypatch):
    async def allowed():
        return {os.path.realpath(repo): "Demo"}
    seen = {}

    async def fake_ai(prompt, schema, feature, **kw):
        seen["prompt"], seen["feature"] = prompt, feature
        return {"summary": "Adds subtraction.", "verdict": "approve", "risk": "low", "risk_reason": "Small.",
                "pr_title": "Add sub()", "pr_description": "## Summary\nAdds sub.", "tests_to_add": ["test sub"], "strengths": [],
                "findings": [{"severity": "nit", "category": "style", "file": "app.py", "line": 6, "title": "Name", "detail": "d", "suggestion": ""}]}
    monkeypatch.setattr(PR, "allowed_repos", allowed)
    monkeypatch.setattr(PR, "ai_json", fake_ai)
    r = run(PR.review(repo, "branch", "main", "feature/sub", focus="naming"))
    assert r["verdict"] == "approve" and r["title"] == "Add sub()" and r["stats"]["files"] == 1
    assert seen["feature"] == "pr-review" and "focus on: naming" in seen["prompt"]
    assert "    6 +    print('x')" in seen["prompt"]
    # the AI flagged line 6 (style) itself, so the overlapping quick check is dropped in its favour
    assert not any(c["title"] == "Debug statement left in" for c in r["checks"])
    assert r["ai"]["findings"][0]["line"] == 6
    h = run(PR.history())
    assert h[0]["id"] == r["id"]
    assert run(PR.get(r["id"]))["ai"]["pr_title"] == "Add sub()"
    with pytest.raises(PermissionError):
        run(PR.review("/etc", "working"))


def test_review_without_ai_keeps_checks(tdb, repo, monkeypatch):
    async def allowed():
        return {os.path.realpath(repo): "Demo"}

    async def no_ai(*a, **k):
        raise TC.AiUnavailable("AI is not configured.")
    monkeypatch.setattr(PR, "allowed_repos", allowed)
    monkeypatch.setattr(PR, "ai_json", no_ai)
    r = run(PR.review(repo, "branch", "main", "feature/sub"))
    assert r["ai"] is None and "not configured" in r["ai_error"] and r["checks"]


# ── Meeting Notes ─────────────────────────────────────────────────────────────

VTT = """WEBVTT

1
00:00:01.000 --> 00:00:04.000
<v Alex Morgan>Let's ship the beta on Friday.</v>

2
00:00:04.500 --> 00:00:06.000
<v Alex Morgan>Jordan, can you update the docs?</v>

NOTE this is a comment
that spans lines

3
00:00:07.000 --> 00:00:09.000
<v Jordan Lee>Sure, I will.</v>
"""


def test_clean_transcript():
    assert MT.looks_like_transcript(VTT) and MT.looks_like_transcript("x", "call.srt") and not MT.looks_like_transcript("plain notes")
    out = MT.clean_transcript(VTT)
    assert out == "Alex Morgan: Let's ship the beta on Friday. Jordan, can you update the docs?\nJordan Lee: Sure, I will."


def test_rules_extract():
    notes = "Decision: go with Postgres\n- [ ] Alex: write the migration\nAction: Pranay to review the PR\nTODO: book a room\nWho owns the budget?\nplain line"
    r = MT.rules_extract(notes, me="Pranay Bhatnagar")
    assert r["decisions"] == ["go with Postgres"]
    tasks = {a["task"]: a for a in r["action_items"]}
    assert tasks["write the migration"]["owner"] == "Alex" and not tasks["write the migration"]["mine"]
    assert tasks["review the PR"]["owner"] == "Pranay" and tasks["review the PR"]["mine"]
    assert tasks["book a room"]["mine"]  # unowned items default to the user
    assert r["open_questions"] == ["Who owns the budget?"]


def test_validate_meeting_dates():
    raw = {"title": "t", "summary": "- a", "topics": [], "decisions": [], "open_questions": [], "follow_up": {"subject": "s", "body": "b"},
           "action_items": [{"task": "A", "owner": "", "due_date": "2026-12-11", "priority": "high", "mine": True, "notes": ""},
                            {"task": "B", "owner": "", "due_date": "Friday", "priority": "urgent", "mine": False, "notes": ""},
                            {"task": "C", "owner": "", "due_date": "1999-01-01", "priority": "low", "mine": False, "notes": ""},
                            {"task": "", "owner": "x"}]}
    out = MT._validate(raw, "2026-12-09")
    assert [(a["task"], a["due_date"], a["priority"]) for a in out["action_items"]] == [("A", "2026-12-11", "high"), ("B", "", "medium"), ("C", "", "low")]


def test_meeting_analyze_and_tasks(tdb, monkeypatch):
    async def fake_ai(prompt, schema, feature, **kw):
        assert feature == "meeting-notes" and "Alex Morgan: Let's ship" in prompt and "2026-12-09" in prompt
        return {"title": "Beta sync", "summary": "- Ship Friday", "topics": ["beta"], "decisions": ["Ship Friday"],
                "open_questions": [], "follow_up": {"subject": "Recap", "body": "Hi all"},
                "action_items": [{"task": "Update the docs", "owner": "Jordan Lee", "due_date": "2026-12-11", "priority": "high", "mine": False, "notes": ""},
                                 {"task": "Cut the release", "owner": "Me", "due_date": "", "priority": "medium", "mine": True, "notes": "after QA"}]}
    monkeypatch.setattr(MT, "ai_json", fake_ai)
    m = run(MT.analyze(VTT, meeting_date="2026-12-09", me="Pranay", filename="call.vtt"))
    assert m["title"] == "Beta sync" and m["source"] == "transcript" and m["result"]["mode"] == "ai"
    res = run(MT.create_tasks(m["id"], [{"index": 0, "task": "Update the API docs"}, {"index": 1}, {"index": 9}]))
    assert [c["title"] for c in res["created"]] == ["Update the API docs", "Cut the release"]
    again = run(MT.create_tasks(m["id"], [{"index": 0}]))
    assert again["created"] == []  # already added, never duplicated
    from services.task_service import task_service
    tasks = run(task_service.list())
    docs = next(t for t in tasks if t["title"] == "Update the API docs")
    assert docs["priority"] == "high" and "From meeting: Beta sync" in docs["notes"] and docs["due_at"] == MT.due_timestamp("2026-12-11")
    lst = run(MT.list_meetings())
    assert lst[0]["actions"] == 2 and lst[0]["added"] == 2
    md = MT.to_markdown(run(MT.get(m["id"])))
    assert "## Action items" in md and "| x | Update the API docs |" in md


# ── API Runner ────────────────────────────────────────────────────────────────

def test_substitute_and_builtins():
    missing = set()
    out = AR.substitute("{{base}}/u/{{ id }}?t={{$timestamp}}&x={{nope}}", {"base": "{{host}}/v1", "host": "http://h", "id": "7"}, missing)
    assert out.startswith("http://h/v1/u/7?t=") and out.endswith("&x={{nope}}") and missing == {"nope"}
    assert len(AR.substitute("{{$uuid}}", {}, set())) == 36


def test_build_request_auth_params_body():
    spec = AR.normalize_spec({"method": "post", "url": "{{base}}/items?x=1",
                              "params": [{"key": "q", "value": "{{term}}"}, {"key": "off", "value": "1", "enabled": False}],
                              "headers": [{"key": "X-Trace", "value": "{{$uuid}}"}],
                              "body": {"type": "json", "text": '{"name": "{{term}}"}'},
                              "auth": {"type": "apikey", "key": "api_key", "value": "{{k}}", "in": "query"}})
    req, missing = AR.build_request(spec, {"base": "localhost:9000", "term": "hi", "k": "s3"})
    assert req["url"] == "http://localhost:9000/items?x=1&q=hi&api_key=s3" and not missing
    assert req["content"] == b'{"name": "hi"}' and ("Content-Type", "application/json") in req["headers"]
    basic, _ = AR.build_request(AR.normalize_spec({"url": "http://h", "auth": {"type": "basic", "username": "u", "password": "p"}}), {})
    assert ("Authorization", "Basic dTpw") in basic["headers"]
    form, _ = AR.build_request(AR.normalize_spec({"method": "POST", "url": "http://h", "body": {"type": "form", "form": [{"key": "a", "value": "1 2"}]}}), {})
    assert form["content"] == b"a=1+2"


def test_parse_curl():
    s = AR.parse_curl("""curl 'https://api.example.com/items?limit=5' \\
      -H 'Authorization: Bearer tok123' -H "Content-Type: application/json" \\
      --data-raw '{"name":"demo"}' --compressed -k""")
    assert s["method"] == "POST" and s["url"] == "https://api.example.com/items"
    assert s["params"] == [{"key": "limit", "value": "5", "enabled": True}]
    assert s["auth"]["type"] == "bearer" and s["auth"]["token"] == "tok123"
    assert s["body"]["type"] == "json" and json.loads(s["body"]["text"]) == {"name": "demo"}
    assert s["settings"]["verify_ssl"] is False and s["headers"] == []
    g = AR.parse_curl("curl -G https://h/s -d q=1 -d page=2 -u bob:pw")
    assert g["method"] == "GET" and [p["key"] for p in g["params"]] == ["q", "page"] and g["auth"]["username"] == "bob"
    f = AR.parse_curl("curl -X PUT https://h/f -d 'a=1&b=2'")
    assert f["body"]["type"] == "form" and len(f["body"]["form"]) == 2
    with pytest.raises(ValueError):
        AR.parse_curl("wget https://h")


def test_postman_import(tdb):
    coll = {"info": {"name": "Shop"}, "variable": [{"key": "base", "value": "http://localhost:3000"}],
            "item": [{"name": "Users", "item": [{"name": "List", "request": {"method": "GET", "url": {"raw": "{{base}}/users?page=1", "query": [{"key": "page", "value": "1"}]},
                                                                             "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{tok}}"}]}}}]},
                     {"name": "Create", "request": {"method": "POST", "url": "{{base}}/items", "header": [{"key": "X-A", "value": "1"}],
                                                    "body": {"mode": "raw", "raw": "{\"a\":1}", "options": {"raw": {"language": "json"}}}}}]}
    r = run(AR.import_postman(coll))
    assert r["requests"] == 2 and r["env_id"]
    st = run(AR.state())
    reqs = {x["name"]: x for x in st["collections"][0]["requests"]}
    assert set(reqs) == {"Users / List", "Create"}
    lst = run(AR.get_request(reqs["Users / List"]["id"]))["spec"]
    assert lst["url"] == "{{base}}/users" and lst["params"][0]["key"] == "page" and lst["auth"]["token"] == "{{tok}}"
    assert st["envs"][0]["vars"][0]["key"] == "base"
    with pytest.raises(ValueError):
        AR.postman_to_specs({"nope": 1})


def test_send_with_mock_transport(tdb, monkeypatch):
    seen = {}

    def handler(request: httpx.Request):
        seen["url"], seen["auth"], seen["body"] = str(request.url), request.headers.get("authorization"), request.content
        if request.url.path == "/img":
            return httpx.Response(200, content=b"\x89PNG\r\n", headers={"content-type": "image/png"})
        return httpx.Response(201, json={"ok": True}, headers={"x-id": "9"})

    real = httpx.AsyncClient

    class Fake(real):
        def __init__(self, *a, **k):
            k["transport"] = httpx.MockTransport(handler)
            super().__init__(*a, **k)
    monkeypatch.setattr(AR.httpx, "AsyncClient", Fake)
    spec = {"method": "POST", "url": "{{base}}/items", "auth": {"type": "bearer", "token": "{{tok}}"}, "body": {"type": "json", "text": '{"a":1}'}}
    env = [{"key": "base", "value": "http://api.local"}, {"key": "tok", "value": "abc"}, {"key": "off", "value": "x", "enabled": False}]
    r = run(AR.send(spec, env))
    assert r["ok"] and r["status"] == 201 and json.loads(r["body"]) == {"ok": True} and ["x-id", "9"] in r["headers"]
    assert seen["url"] == "http://api.local/items" and seen["auth"] == "Bearer abc" and seen["body"] == b'{"a":1}'
    img = run(AR.send({"url": "http://api.local/img"}))
    assert img["body_encoding"] == "base64" and img["content_type"] == "image/png"
    miss = run(AR.send({"url": "{{nowhere}}/x"}))
    assert not miss["ok"] and miss["unresolved"] == ["nowhere"]
    run(AR.add_history(AR.normalize_spec(spec), r))
    h = run(AR.history())
    assert h[0]["status"] == 201 and run(AR.history_item(h[0]["id"]))["spec"]["method"] == "POST"


def test_send_connection_error_is_reported():
    r = run(AR.send({"url": "http://127.0.0.1:1/", "settings": {"timeout": 3}}))
    assert r["ok"] is False and r["error"]


def test_collections_crud(tdb):
    c = run(AR.create_collection("Demo"))
    saved = run(AR.save_request(None, c["id"], "Ping", {"url": "http://h/ping"}))
    run(AR.save_request(saved["id"], None, "Ping 2", {"url": "http://h/ping2", "method": "DELETE"}))
    got = run(AR.get_request(saved["id"]))
    assert got["name"] == "Ping 2" and got["spec"]["method"] == "DELETE" and got["collection_id"] == c["id"]
    with pytest.raises(LookupError):
        run(AR.save_request(None, 9999, "x", {}))
    run(AR.delete_collection(c["id"]))
    assert run(AR.get_request(saved["id"])) is None
