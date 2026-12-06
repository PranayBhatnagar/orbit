---
id: w01-http-methods-status
title: HTTP methods and status codes
week: 1
days: [4]
covers: ["4.3"]
topics: ["HTTP methods and status codes", "Idempotency"]
minutes: 45
summary: What GET/POST/PUT/PATCH/DELETE promise, which status code to return when, and why idempotency matters before you build any API.
---

## Why this matters
Clients, retries, caches, proxies and monitoring all rely on methods and status codes meaning what they say. Returning `200` with an error message in the body, or using `GET` for something that changes data, breaks all of them. This is also the vocabulary of every API-design interview question.

## Core ideas
**Methods express intent**

| Method | Meaning | Safe? | Idempotent? | Typical success code |
|---|---|---|---|---|
| GET | read a resource | yes | yes | 200 |
| POST | create / run an action | no | **no** | 201 (created), 202 (accepted for async work) |
| PUT | replace a resource entirely | no | **yes** | 200 or 201 |
| PATCH | partially update | no | usually no | 200 |
| DELETE | remove | no | **yes** | 204 |

*Safe* = no server state changes. *Idempotent* = doing it N times has the same end state as doing it once. That is why **a timed-out `PUT` can be retried automatically but a timed-out `POST` might create a duplicate** (so payment APIs use *idempotency keys*).

**Status code families**
- **1xx** informational · **2xx** success · **3xx** redirection · **4xx** *your* request is wrong · **5xx** *the server* failed.

**Codes to know by heart**

| Code | Name | Use when |
|---|---|---|
| 200 | OK | success with a body |
| 201 | Created | a resource was created (include its location/id) |
| 204 | No Content | success, nothing to return (typical DELETE) |
| 301 / 302 | Moved | permanent / temporary redirect |
| 304 | Not Modified | cached copy is still valid |
| 400 | Bad Request | malformed request |
| 401 | Unauthorized | missing/invalid credentials (*unauthenticated*) |
| 403 | Forbidden | authenticated but not allowed |
| 404 | Not Found | no such resource |
| 409 | Conflict | state conflict (duplicate, version mismatch) |
| 422 | Unprocessable Entity | well-formed but fails validation (FastAPI/Pydantic default) |
| 429 | Too Many Requests | rate limited. Honour `Retry-After` |
| 500 | Internal Server Error | unexpected bug |
| 502 / 503 / 504 | Bad Gateway / Unavailable / Gateway Timeout | upstream failed / overloaded / timed out |

**Rule of thumb for clients:** retry 429/502/503/504 with backoff; do **not** blindly retry 400/401/403/404/422. The request itself must change.

## Worked example
A tiny REST-style server demonstrating the codes and idempotency. Then verify the behaviour from a client:

```python
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

class H(BaseHTTPRequestHandler):
    store = {}

    def _send(self, code, obj=None):
        body = json.dumps(obj).encode() if obj is not None else b""
        self.send_response(code)
        if body:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        key = self.path.strip("/")
        if key in self.store:
            self._send(200, self.store[key])
        else:
            self._send(404, {"error": "not found"})

    def do_PUT(self):
        key = self.path.strip("/")
        value = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        existed = key in self.store
        self.store[key] = value
        self._send(200 if existed else 201, value)

    def do_DELETE(self):
        key = self.path.strip("/")
        if self.store.pop(key, None) is None:
            self._send(404, {"error": "not found"})
        else:
            self._send(204)

    def log_message(self, *args):
        pass

server = HTTPServer(("127.0.0.1", 0), H)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()

def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:     # 4xx/5xx raise in urllib
        return e.code

assert call("GET", "/a") == 404                 # nothing there yet
assert call("PUT", "/a", {"v": 1}) == 201       # created
assert call("PUT", "/a", {"v": 1}) == 200       # same request again: same end state -> idempotent
assert call("GET", "/a") == 200
assert call("DELETE", "/a") == 204              # removed, no body
assert call("DELETE", "/a") == 404              # already gone (end state is still "absent")
server.shutdown()

SAFE = {"GET"}
IDEMPOTENT = {"GET", "PUT", "DELETE"}
assert "POST" not in IDEMPOTENT and SAFE <= IDEMPOTENT
```

## Edge cases and common mistakes
- **`200` with `{"error": ...}`**: hides failures from clients, monitors and retry logic. Use a 4xx/5xx.
- **`401` vs `403`.** 401 = "who are you?" (no/invalid credentials); 403 = "I know who you are, and no."
- **`404` for authorization failures** is sometimes deliberate (don't reveal existence): but know you're doing it.
- **`POST` for reads** (except large search bodies) and **`GET` that mutates**: the latter is dangerous: crawlers and prefetchers will trigger it.
- **Retrying non-idempotent requests blindly**. Duplicates. Use idempotency keys.
- **Leaking internals in 500 bodies** (stack traces, SQL, keys).

## Practice
- For an Orbit-like API (`/reminders`, `/focus/start`, `/tasks/{id}`), write the method + path + success code + two error codes for: list, create, fetch one, update, delete.
- Call `GET /reminders/999999` and `POST /reminders` with an empty body against the live Orbit backend (or its `/docs`) and record the status codes you see.
- For each status below, say whether the client should retry: 400, 404, 429, 503, 500.
- Explain why `DELETE /a` returning 404 the second time is still consistent with idempotency.

## Recall check
**Q:** What is the difference between a safe and an idempotent method?
**A:** Safe means it does not change server state; idempotent means repeating it has the same end effect as doing it once. GET is both; PUT and DELETE are idempotent but not safe.

**Q:** Which status code means "created", and which means "success with no body"?
**A:** 201 Created; 204 No Content.

**Q:** 401 versus 403?
**A:** 401: missing or invalid credentials (not authenticated). 403: authenticated but not permitted.

**Q:** Why can a failed `POST` be dangerous to retry?
**A:** POST isn't idempotent: the first attempt may have succeeded, so retrying can create a duplicate (e.g. double charge) unless an idempotency key is used.
