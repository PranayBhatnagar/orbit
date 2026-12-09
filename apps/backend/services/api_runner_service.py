"""API Runner: a small, local Postman.

Requests are sent from the backend with httpx, so browser CORS rules never get in the way and
localhost APIs can be tested. Collections, requests, environments and history live in SQLite.

A request "spec" is JSON:
  {method, url, params:[{key,value,enabled}], headers:[...], body:{type, text, form:[...]},
   auth:{type, token, username, password, key, value, in}, settings:{timeout, follow_redirects, verify_ssl}}
`{{name}}` placeholders are filled from the chosen environment; `{{$uuid}}`, `{{$timestamp}}`,
`{{$isoTimestamp}}` and `{{$randomInt}}` are built in.
"""
from __future__ import annotations

import base64
import json
import random
import re
import shlex
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import aiosqlite
import httpx

from database import DB_PATH

METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
BODY_TYPES = ("none", "json", "text", "xml", "form")
AUTH_TYPES = ("none", "bearer", "basic", "apikey")
MAX_BODY = 10 * 1024 * 1024          # response bytes read
MAX_INLINE_BINARY = 3 * 1024 * 1024  # binary bodies (images) returned as base64 up to this size
HISTORY_KEEP = 300

_VAR = re.compile(r"\{\{\s*([$A-Za-z0-9_.\-]+)\s*\}\}")
_TEXTUAL = re.compile(r"(^text/|json|xml|javascript|ecmascript|html|csv|yaml|x-www-form-urlencoded|graphql)", re.I)


def blank_spec() -> dict:
    return {"method": "GET", "url": "", "params": [], "headers": [], "body": {"type": "none", "text": "", "form": []},
            "auth": {"type": "none"}, "settings": {"timeout": 30, "follow_redirects": True, "verify_ssl": True}}


def normalize_spec(s: Any) -> dict:
    s = s if isinstance(s, dict) else {}
    out = blank_spec()
    m = str(s.get("method") or "GET").upper()
    out["method"] = m if m in METHODS else "GET"
    out["url"] = str(s.get("url") or "")[:8000]

    def kv(rows):
        res = []
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict) and (str(r.get("key") or "") or str(r.get("value") or "")):
                res.append({"key": str(r.get("key") or "")[:500], "value": str(r.get("value") or "")[:20000],
                            "enabled": r.get("enabled", True) is not False})
        return res[:200]

    out["params"], out["headers"] = kv(s.get("params")), kv(s.get("headers"))
    b = s.get("body") if isinstance(s.get("body"), dict) else {}
    bt = b.get("type") if b.get("type") in BODY_TYPES else "none"
    out["body"] = {"type": bt, "text": str(b.get("text") or "")[:5_000_000], "form": kv(b.get("form"))}
    a = s.get("auth") if isinstance(s.get("auth"), dict) else {}
    at = a.get("type") if a.get("type") in AUTH_TYPES else "none"
    out["auth"] = {"type": at, **{k: str(a.get(k) or "")[:8000] for k in ("token", "username", "password", "key", "value")},
                   "in": "query" if a.get("in") == "query" else "header"}
    st = s.get("settings") if isinstance(s.get("settings"), dict) else {}
    try:
        timeout = float(st.get("timeout", 30))
    except (TypeError, ValueError):
        timeout = 30.0
    out["settings"] = {"timeout": min(max(timeout, 1.0), 300.0),
                       "follow_redirects": st.get("follow_redirects", True) is not False,
                       "verify_ssl": st.get("verify_ssl", True) is not False}
    return out


# ── variables ─────────────────────────────────────────────────────────────────

def _builtin(name: str) -> Optional[str]:
    if name == "$uuid" or name == "$guid":
        return str(uuid.uuid4())
    if name == "$timestamp":
        return str(int(time.time()))
    if name == "$isoTimestamp":
        return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    if name == "$randomInt":
        return str(random.randint(0, 1000))
    return None


def substitute(text: str, env: dict, missing: set) -> str:
    def rep(m):
        name = m.group(1)
        if name in env:
            return env[name]
        b = _builtin(name)
        if b is not None:
            return b
        missing.add(name)
        return m.group(0)
    # two passes so a variable may reference another one
    once = _VAR.sub(rep, text or "")
    return _VAR.sub(rep, once) if _VAR.search(once) else once


def env_map(vars_list: list) -> dict:
    return {str(v.get("key")): str(v.get("value") or "") for v in vars_list or []
            if isinstance(v, dict) and v.get("key") and v.get("enabled", True) is not False}


def build_request(spec: dict, env: dict) -> tuple[dict, list[str]]:
    """Resolve variables and auth into a concrete request: {method, url, headers, content}."""
    missing: set = set()
    sub = lambda t: substitute(t, env, missing)
    url = sub(spec["url"]).strip()
    if url and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        url = "http://" + url
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query += [(sub(p["key"]), sub(p["value"])) for p in spec["params"] if p["enabled"] and p["key"]]
    headers: list[tuple[str, str]] = [(sub(h["key"]).strip(), sub(h["value"])) for h in spec["headers"] if h["enabled"] and h["key"].strip()]
    names = {k.lower() for k, _ in headers}

    a = spec["auth"]
    if a["type"] == "bearer" and a.get("token"):
        headers.append(("Authorization", "Bearer " + sub(a["token"]).strip()))
    elif a["type"] == "basic":
        raw = f"{sub(a.get('username', ''))}:{sub(a.get('password', ''))}".encode()
        headers.append(("Authorization", "Basic " + base64.b64encode(raw).decode()))
    elif a["type"] == "apikey" and a.get("key"):
        if a.get("in") == "query":
            query.append((sub(a["key"]), sub(a.get("value", ""))))
        else:
            headers.append((sub(a["key"]), sub(a.get("value", ""))))

    content: Optional[bytes] = None
    b = spec["body"]
    if spec["method"] not in ("GET", "HEAD") or b["type"] != "none":
        if b["type"] == "json":
            content = sub(b["text"]).encode()
            if "content-type" not in names:
                headers.append(("Content-Type", "application/json"))
        elif b["type"] == "xml":
            content = sub(b["text"]).encode()
            if "content-type" not in names:
                headers.append(("Content-Type", "application/xml"))
        elif b["type"] == "text":
            content = sub(b["text"]).encode()
            if "content-type" not in names:
                headers.append(("Content-Type", "text/plain; charset=utf-8"))
        elif b["type"] == "form":
            content = urlencode([(sub(f["key"]), sub(f["value"])) for f in b["form"] if f["enabled"] and f["key"]]).encode()
            if "content-type" not in names:
                headers.append(("Content-Type", "application/x-www-form-urlencoded"))
    if not any(k.lower() == "user-agent" for k, _ in headers):
        headers.append(("User-Agent", "Orbit-API-Runner/1.0"))
    final = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query, doseq=True), parts.fragment))
    return {"method": spec["method"], "url": final, "headers": headers, "content": content}, sorted(missing)


# ── sending ───────────────────────────────────────────────────────────────────

async def send(spec_in: Any, env_vars: Optional[list] = None) -> dict:
    spec = normalize_spec(spec_in)
    req, missing = build_request(spec, env_map(env_vars or []))
    resolved = {"method": req["method"], "url": req["url"], "headers": req["headers"],
                "body_size": len(req["content"] or b"")}
    netloc = urlsplit(req["url"]).netloc
    if not netloc:
        return {"ok": False, "error": "Enter a URL.", "ms": 0, "resolved": resolved, "unresolved": missing}
    if "{{" in netloc:
        return {"ok": False, "error": "The URL's host is an unresolved variable. Pick an environment that defines it.",
                "ms": 0, "resolved": resolved, "unresolved": missing}
    st = spec["settings"]
    started = time.perf_counter()
    redirects = []
    try:
        async with httpx.AsyncClient(follow_redirects=st["follow_redirects"], verify=st["verify_ssl"],
                                     timeout=httpx.Timeout(st["timeout"])) as client:
            request = client.build_request(req["method"], req["url"], headers=req["headers"], content=req["content"])
            resp = await client.send(request, stream=True)
            try:
                buf = bytearray()
                truncated = False
                async for chunk in resp.aiter_raw() if req["method"] == "HEAD" else resp.aiter_bytes():
                    buf += chunk
                    if len(buf) > MAX_BODY:
                        truncated = True
                        break
            finally:
                await resp.aclose()
            redirects = [{"status": r.status_code, "url": str(r.url)} for r in resp.history]
    except httpx.TimeoutException:
        return _fail(f"Timed out after {st['timeout']:g}s.", started, resolved, missing)
    except httpx.ConnectError as e:
        return _fail(f"Could not connect: {_first(e)}", started, resolved, missing)
    except httpx.TooManyRedirects:
        return _fail("Too many redirects.", started, resolved, missing)
    except (httpx.InvalidURL, httpx.UnsupportedProtocol, ValueError) as e:
        return _fail(f"Invalid request: {_first(e)}", started, resolved, missing)
    except httpx.HTTPError as e:
        return _fail(f"Request failed: {_first(e)}", started, resolved, missing)
    ms = round((time.perf_counter() - started) * 1000)
    data = bytes(buf[:MAX_BODY])
    ctype = resp.headers.get("content-type", "")
    body, enc = decode_body(data, ctype)
    return {
        "ok": True, "status": resp.status_code, "reason": resp.reason_phrase, "ms": ms, "size": len(data),
        "http_version": resp.http_version, "url": str(resp.url), "redirects": redirects,
        "headers": [[k, v] for k, v in resp.headers.multi_items()], "content_type": ctype,
        "body": body, "body_encoding": enc, "truncated": truncated,
        "resolved": resolved, "unresolved": missing,
    }


def _first(e: Exception) -> str:
    s = str(e) or type(e).__name__
    return s.splitlines()[0][:300]


def _fail(msg: str, started: float, resolved: dict, missing: list) -> dict:
    return {"ok": False, "error": msg, "ms": round((time.perf_counter() - started) * 1000),
            "resolved": resolved, "unresolved": missing}


def decode_body(data: bytes, ctype: str) -> tuple[str, str]:
    if not data:
        return "", "text"
    charset = "utf-8"
    m = re.search(r"charset=([\w-]+)", ctype or "", re.I)
    if m:
        charset = m.group(1)
    if _TEXTUAL.search(ctype or "") or not ctype:
        try:
            return data.decode(charset, errors="strict"), "text"
        except (UnicodeDecodeError, LookupError):
            if _TEXTUAL.search(ctype or ""):
                return data.decode("utf-8", errors="replace"), "text"
    if len(data) <= MAX_INLINE_BINARY:
        return base64.b64encode(data).decode(), "base64"
    return "", "none"


# ── cURL ──────────────────────────────────────────────────────────────────────

def parse_curl(command: str) -> dict:
    cmd = re.sub(r"\\\r?\n", " ", (command or "").strip())
    cmd = re.sub(r"\^\r?\n", " ", cmd)  # Windows cmd continuation
    try:
        tokens = shlex.split(cmd)
    except ValueError as e:
        raise ValueError(f"Could not read that cURL command: {e}")
    if not tokens or tokens[0] not in ("curl", "curl.exe"):
        raise ValueError("That does not look like a cURL command (it should start with curl).")
    spec = blank_spec()
    method, data, url, get_mode, json_flag = None, [], "", False, False
    headers: list[tuple[str, str]] = []
    i = 1
    while i < len(tokens):
        t = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        def take():
            nonlocal i
            i += 1
            return nxt
        if t in ("-X", "--request"):
            method = take().upper()
        elif t.startswith("-X") and len(t) > 2:
            method = t[2:].upper()
        elif t in ("-H", "--header"):
            h = take()
            if ":" in h:
                k, v = h.split(":", 1)
                headers.append((k.strip(), v.strip()))
        elif t in ("-d", "--data", "--data-raw", "--data-binary", "--data-ascii", "--data-urlencode"):
            data.append(take())
        elif t == "--json":
            data.append(take())
            json_flag = True
        elif t in ("-u", "--user"):
            u = take()
            user, _, pw = u.partition(":")
            spec["auth"] = {"type": "basic", "username": user, "password": pw, "token": "", "key": "", "value": "", "in": "header"}
        elif t in ("-G", "--get"):
            get_mode = True
        elif t in ("-k", "--insecure"):
            spec["settings"]["verify_ssl"] = False
        elif t in ("-L", "--location"):
            spec["settings"]["follow_redirects"] = True
        elif t in ("-b", "--cookie"):
            headers.append(("Cookie", take()))
        elif t in ("-A", "--user-agent"):
            headers.append(("User-Agent", take()))
        elif t in ("-e", "--referer"):
            headers.append(("Referer", take()))
        elif t == "--url":
            url = take()
        elif t in ("-m", "--max-time", "--connect-timeout"):
            try:
                spec["settings"]["timeout"] = float(take())
            except ValueError:
                pass
        elif t in ("-o", "--output", "-w", "--write-out", "--retry", "-x", "--proxy", "-F", "--form", "-T", "--upload-file"):
            take()
        elif t.startswith("-"):
            pass  # flags with no value we care about (--compressed, -s, -v, -i ...)
        elif not url:
            url = t
        i += 1
    if not url:
        raise ValueError("No URL found in that cURL command.")
    if json_flag:
        headers += [("Content-Type", "application/json"), ("Accept", "application/json")]
    parts = urlsplit(url)
    spec["params"] = [{"key": k, "value": v, "enabled": True} for k, v in parse_qsl(parts.query, keep_blank_values=True)]
    spec["url"] = urlunsplit((parts.scheme, parts.netloc, parts.path, "", parts.fragment))
    body = "&".join(data)
    if get_mode and body:
        spec["params"] += [{"key": k, "value": v, "enabled": True} for k, v in parse_qsl(body, keep_blank_values=True)]
        body = ""
    spec["method"] = method if method in METHODS else ("POST" if body else "GET")
    ctype = next((v for k, v in headers if k.lower() == "content-type"), "")
    auth_h = next((v for k, v in headers if k.lower() == "authorization"), "")
    if auth_h.lower().startswith("bearer "):
        spec["auth"] = {"type": "bearer", "token": auth_h[7:].strip(), "username": "", "password": "", "key": "", "value": "", "in": "header"}
        headers = [(k, v) for k, v in headers if k.lower() != "authorization"]
    if body:
        if "json" in ctype.lower() or _is_json(body):
            spec["body"] = {"type": "json", "text": _pretty_json(body), "form": []}
            headers = [(k, v) for k, v in headers if not (k.lower() == "content-type" and "json" in v.lower())]
        elif "x-www-form-urlencoded" in ctype.lower() or (not ctype and "=" in body and "\n" not in body):
            spec["body"] = {"type": "form", "text": "", "form": [{"key": k, "value": v, "enabled": True} for k, v in parse_qsl(body, keep_blank_values=True)]}
            headers = [(k, v) for k, v in headers if k.lower() != "content-type"]
        else:
            spec["body"] = {"type": "xml" if "xml" in ctype.lower() else "text", "text": body, "form": []}
    spec["headers"] = [{"key": k, "value": v, "enabled": True} for k, v in headers]
    return normalize_spec(spec)


def _is_json(s: str) -> bool:
    s = s.strip()
    if not s or s[0] not in "[{":
        return False
    try:
        json.loads(s)
        return True
    except ValueError:
        return False


def _pretty_json(s: str) -> str:
    try:
        return json.dumps(json.loads(s), indent=2, ensure_ascii=False)
    except ValueError:
        return s


# ── Postman import ────────────────────────────────────────────────────────────

def _pm_text(v) -> str:
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return "\n".join(_pm_text(x) for x in v)
    return "" if v is None else str(v)


def postman_to_specs(coll: dict) -> tuple[str, list[tuple[str, dict]], list[dict]]:
    """Postman v2.0/2.1 collection -> (name, [(request name, spec)], variables). Folders flatten to 'Folder / Name'."""
    if not isinstance(coll, dict) or "item" not in coll:
        raise ValueError("That is not a Postman collection (v2.0 or v2.1 export).")
    name = str((coll.get("info") or {}).get("name") or "Imported collection")[:120]
    out: list[tuple[str, dict]] = []

    def walk(items, prefix):
        for it in items or []:
            if not isinstance(it, dict):
                continue
            label = str(it.get("name") or "Request")
            if "item" in it:
                walk(it["item"], f"{prefix}{label} / ")
                continue
            r = it.get("request")
            if isinstance(r, str):
                r = {"method": "GET", "url": r}
            if not isinstance(r, dict):
                continue
            u = r.get("url")
            if isinstance(u, dict):
                raw = u.get("raw") or ""
                q = [{"key": str(x.get("key") or ""), "value": str(x.get("value") or ""), "enabled": not x.get("disabled")}
                     for x in (u.get("query") or []) if isinstance(x, dict)]
                url = raw.split("?", 1)[0] if q else raw
            else:
                url, q = str(u or ""), []
            spec = blank_spec()
            spec.update({"method": str(r.get("method") or "GET").upper(), "url": url, "params": q,
                         "headers": [{"key": str(h.get("key") or ""), "value": str(h.get("value") or ""), "enabled": not h.get("disabled")}
                                     for h in (r.get("header") or []) if isinstance(h, dict)]})
            b = r.get("body") or {}
            mode = b.get("mode")
            if mode == "raw":
                lang = ((b.get("options") or {}).get("raw") or {}).get("language", "")
                txt = _pm_text(b.get("raw"))
                spec["body"] = {"type": "json" if lang == "json" or _is_json(txt) else "xml" if lang == "xml" else "text", "text": txt, "form": []}
            elif mode in ("urlencoded", "formdata"):
                spec["body"] = {"type": "form", "text": "", "form": [
                    {"key": str(x.get("key") or ""), "value": str(x.get("value") or ""), "enabled": not x.get("disabled")}
                    for x in (b.get(mode) or []) if isinstance(x, dict) and x.get("type", "text") == "text"]}
            elif mode == "graphql":
                g = b.get("graphql") or {}
                spec["body"] = {"type": "json", "text": json.dumps({"query": g.get("query", ""), "variables": _maybe_json(g.get("variables"))}, indent=2), "form": []}
            a = r.get("auth") or {}

            def av(kind, key):
                vals = a.get(kind) or []
                if isinstance(vals, dict):
                    return str(vals.get(key) or "")
                return next((str(x.get("value") or "") for x in vals if isinstance(x, dict) and x.get("key") == key), "")
            if a.get("type") == "bearer":
                spec["auth"] = {"type": "bearer", "token": av("bearer", "token")}
            elif a.get("type") == "basic":
                spec["auth"] = {"type": "basic", "username": av("basic", "username"), "password": av("basic", "password")}
            elif a.get("type") == "apikey":
                spec["auth"] = {"type": "apikey", "key": av("apikey", "key"), "value": av("apikey", "value"),
                                "in": "query" if av("apikey", "in") == "query" else "header"}
            out.append((f"{prefix}{label}"[:200], normalize_spec(spec)))
    walk(coll.get("item"), "")
    variables = [{"key": str(v.get("key")), "value": str(v.get("value") or ""), "enabled": True}
                 for v in coll.get("variable") or [] if isinstance(v, dict) and v.get("key")]
    return name, out, variables


def _maybe_json(v):
    if isinstance(v, str):
        try:
            return json.loads(v) if v.strip() else {}
        except ValueError:
            return v
    return v or {}


# ── storage ───────────────────────────────────────────────────────────────────

async def _db():
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    return db


async def state() -> dict:
    db = await _db()
    try:
        cols = [dict(r) for r in await (await db.execute("SELECT id, name FROM api_collections ORDER BY sort, id")).fetchall()]
        reqs = await (await db.execute("SELECT id, collection_id, name, spec FROM api_requests ORDER BY sort, id")).fetchall()
        envs = [{"id": r["id"], "name": r["name"], "vars": json.loads(r["vars"] or "[]")}
                for r in await (await db.execute("SELECT * FROM api_envs ORDER BY id")).fetchall()]
    finally:
        await db.close()
    by_col: dict = {}
    for r in reqs:
        s = json.loads(r["spec"] or "{}")
        by_col.setdefault(r["collection_id"], []).append(
            {"id": r["id"], "name": r["name"], "method": s.get("method", "GET"), "url": s.get("url", "")})
    for c in cols:
        c["requests"] = by_col.get(c["id"], [])
    return {"collections": cols, "envs": envs}


async def create_collection(name: str) -> dict:
    db = await _db()
    try:
        cur = await db.execute("INSERT INTO api_collections (name, created_at) VALUES (?, ?)", ((name or "New collection").strip()[:120], time.time()))
        await db.commit()
        return {"id": cur.lastrowid, "name": name}
    finally:
        await db.close()


async def rename_collection(cid: int, name: str) -> None:
    db = await _db()
    try:
        await db.execute("UPDATE api_collections SET name=? WHERE id=?", (name.strip()[:120] or "Collection", cid))
        await db.commit()
    finally:
        await db.close()


async def delete_collection(cid: int) -> None:
    db = await _db()
    try:
        await db.execute("DELETE FROM api_requests WHERE collection_id=?", (cid,))
        await db.execute("DELETE FROM api_collections WHERE id=?", (cid,))
        await db.commit()
    finally:
        await db.close()


async def save_request(rid: Optional[int], collection_id: Optional[int], name: str, spec: Any) -> dict:
    spec = normalize_spec(spec)
    now = time.time()
    db = await _db()
    try:
        if collection_id is not None:
            ok = await (await db.execute("SELECT 1 FROM api_collections WHERE id=?", (collection_id,))).fetchone()
            if not ok:
                raise LookupError("Collection not found.")
        if rid:
            cur = await db.execute("UPDATE api_requests SET name=?, spec=?, collection_id=COALESCE(?, collection_id), updated_at=? WHERE id=?",
                                   ((name or "Request").strip()[:200], json.dumps(spec), collection_id, now, rid))
            if cur.rowcount == 0:
                raise LookupError("Request not found.")
        else:
            cur = await db.execute("INSERT INTO api_requests (collection_id, name, spec, created_at, updated_at) VALUES (?,?,?,?,?)",
                                   (collection_id, (name or "Request").strip()[:200], json.dumps(spec), now, now))
            rid = cur.lastrowid
        await db.commit()
    finally:
        await db.close()
    return {"id": rid, "collection_id": collection_id, "name": name, "spec": spec}


async def get_request(rid: int) -> Optional[dict]:
    db = await _db()
    try:
        r = await (await db.execute("SELECT * FROM api_requests WHERE id=?", (rid,))).fetchone()
    finally:
        await db.close()
    return {"id": r["id"], "collection_id": r["collection_id"], "name": r["name"], "spec": normalize_spec(json.loads(r["spec"] or "{}"))} if r else None


async def delete_request(rid: int) -> None:
    db = await _db()
    try:
        await db.execute("DELETE FROM api_requests WHERE id=?", (rid,))
        await db.commit()
    finally:
        await db.close()


def _clean_vars(vars_list) -> list:
    return [{"key": str(v.get("key") or "")[:200], "value": str(v.get("value") or "")[:20000], "enabled": v.get("enabled", True) is not False,
             "secret": bool(v.get("secret"))} for v in (vars_list or []) if isinstance(v, dict) and str(v.get("key") or "").strip()][:300]


async def save_env(eid: Optional[int], name: str, vars_list: list) -> dict:
    db = await _db()
    try:
        clean = _clean_vars(vars_list)
        if eid:
            await db.execute("UPDATE api_envs SET name=?, vars=? WHERE id=?", ((name or "Environment").strip()[:120], json.dumps(clean), eid))
        else:
            cur = await db.execute("INSERT INTO api_envs (name, vars, created_at) VALUES (?,?,?)", ((name or "Environment").strip()[:120], json.dumps(clean), time.time()))
            eid = cur.lastrowid
        await db.commit()
    finally:
        await db.close()
    return {"id": eid, "name": name, "vars": clean}


async def get_env_vars(eid: Optional[int]) -> list:
    if not eid:
        return []
    db = await _db()
    try:
        r = await (await db.execute("SELECT vars FROM api_envs WHERE id=?", (eid,))).fetchone()
    finally:
        await db.close()
    return json.loads(r["vars"] or "[]") if r else []


async def delete_env(eid: int) -> None:
    db = await _db()
    try:
        await db.execute("DELETE FROM api_envs WHERE id=?", (eid,))
        await db.commit()
    finally:
        await db.close()


async def add_history(spec: dict, result: dict) -> None:
    db = await _db()
    try:
        await db.execute("INSERT INTO api_history (method, url, status, ms, size, spec, created_at) VALUES (?,?,?,?,?,?,?)",
                         (spec["method"], spec["url"][:2000], result.get("status"), result.get("ms"), result.get("size"),
                          json.dumps(spec), time.time()))
        await db.execute(f"DELETE FROM api_history WHERE id NOT IN (SELECT id FROM api_history ORDER BY id DESC LIMIT {HISTORY_KEEP})")
        await db.commit()
    finally:
        await db.close()


async def history(limit: int = 100) -> list[dict]:
    db = await _db()
    try:
        rows = await (await db.execute("SELECT id, method, url, status, ms, size, created_at FROM api_history ORDER BY id DESC LIMIT ?", (limit,))).fetchall()
    finally:
        await db.close()
    return [dict(r) for r in rows]


async def history_item(hid: int) -> Optional[dict]:
    db = await _db()
    try:
        r = await (await db.execute("SELECT * FROM api_history WHERE id=?", (hid,))).fetchone()
    finally:
        await db.close()
    return {**dict(r), "spec": normalize_spec(json.loads(r["spec"] or "{}"))} if r else None


async def clear_history() -> None:
    db = await _db()
    try:
        await db.execute("DELETE FROM api_history")
        await db.commit()
    finally:
        await db.close()


async def import_postman(coll: dict) -> dict:
    name, specs, variables = postman_to_specs(coll)
    c = await create_collection(name)
    for label, spec in specs[:1000]:
        await save_request(None, c["id"], label, spec)
    env = await save_env(None, name, variables) if variables else None
    return {"collection_id": c["id"], "name": name, "requests": len(specs), "env_id": env and env["id"]}
