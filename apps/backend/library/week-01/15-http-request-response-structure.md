---
id: w01-http-request-response
title: HTTP request and response structure
week: 1
days: [2]
covers: ["2.3"]
topics: ["HTTP vs HTTPS", "Internet basics and client-server architecture"]
minutes: 40
summary: The anatomy of an HTTP message. Request line, headers, body. Read from raw bytes rather than hidden behind a library.
---

## Why this matters
Every web framework, SDK and LLM API call is HTTP underneath. When something fails (a 400 from a model provider, a missing header, a wrong content type), you can only debug it if you know exactly what is on the wire.

## Core ideas
**An HTTP request has three parts**
1. **Request line:** `METHOD PATH?QUERY HTTP/VERSION`: e.g. `POST /reminders?source=demo HTTP/1.1`
2. **Headers:** `Name: value` lines (`Host`, `Content-Type`, `Content-Length`, `Authorization`, `Accept`, `User-Agent`).
3. **Body (optional):** the payload, e.g. JSON, separated from headers by a blank line (`\r\n\r\n`).

**An HTTP response has three parts**
1. **Status line:** `HTTP/VERSION CODE REASON`: `HTTP/1.1 201 Created`
2. **Headers:** `Content-Type`, `Content-Length`, `Set-Cookie`, `Cache-Control`, …
3. **Body:** the result.

**URL anatomy:** `scheme://host:port/path?query#fragment`. The *path* usually identifies a resource (`/items/42`), the *query string* carries optional filters (`?limit=10&sort=name`), the fragment never reaches the server.

**Headers that matter for APIs**
- `Content-Type: application/json`: tells the server how to parse the body.
- `Authorization: Bearer <token>`: credentials (keep out of logs and URLs).
- `Accept`: what the client wants back.
- `Content-Length`: how many body bytes follow.

**HTTP vs HTTPS.** HTTPS is HTTP inside a TLS-encrypted connection: it protects confidentiality and integrity in transit and lets the client verify the server's identity via its certificate. Never send API keys over plain HTTP outside localhost.

## Worked examples
Send a hand-written raw request over a socket to a tiny local server and read the raw response:

```python
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

class Echo(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        body = json.dumps({"method": self.command, "path": self.path,
                           "content_type": self.headers.get("Content-Type"), "echo": payload}).encode()
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

server = HTTPServer(("127.0.0.1", 0), Echo)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()

payload = b'{"title": "Standup"}'
raw_request = (
    b"POST /reminders?source=demo HTTP/1.1\r\n"
    + f"Host: 127.0.0.1:{port}\r\n".encode()
    + b"Content-Type: application/json\r\n"
    + f"Content-Length: {len(payload)}\r\n".encode()
    + b"Connection: close\r\n\r\n"                   # blank line ends the headers
    + payload
)
with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
    s.sendall(raw_request)
    chunks = []
    while True:
        part = s.recv(4096)
        if not part:
            break
        chunks.append(part)

head, _, body = b"".join(chunks).partition(b"\r\n\r\n")
status_line = head.split(b"\r\n")[0]
assert status_line.startswith(b"HTTP/1.") and b" 201 " in status_line
result = json.loads(body)
assert result["echo"] == {"title": "Standup"} and result["path"] == "/reminders?source=demo"
assert result["content_type"] == "application/json" and result["method"] == "POST"
server.shutdown()
```

Taking a URL apart:

```python
from urllib.parse import urlsplit, parse_qs

u = urlsplit("https://api.example.com:8443/v1/items/42?limit=10&sort=name#top")
assert (u.scheme, u.hostname, u.port, u.path, u.fragment) == ("https", "api.example.com", 8443, "/v1/items/42", "top")
assert parse_qs(u.query) == {"limit": ["10"], "sort": ["name"]}
```

## Edge cases and common mistakes
- **Wrong or missing `Content-Type`**: the server may reject or mis-parse JSON (FastAPI returns 422 or 415-style errors).
- **Wrong `Content-Length`**: the server waits for more bytes or truncates. Libraries set this for you; hand-written requests must be exact.
- **Putting secrets in the URL.** URLs are logged everywhere; put tokens in headers.
- **Treating the fragment (`#top`) as server-visible.** It stays in the browser.
- **Assuming JSON bodies on GET.** GET requests conventionally have no body.

## Practice
- Run `curl -v http://localhost:8765/health` and copy the request and response blocks into your notes, labelling each part.
- Hand-write (don't run) the raw request for `POST /reminders` with a JSON body; compute `Content-Length`.
- Use DevTools → Network on the Orbit dashboard; open one request and find its request headers, response headers and response body.
- Explain why `?limit=10` belongs in the query string but a password does not.

## Recall check
**Q:** What separates the headers from the body in an HTTP message?
**A:** A blank line (`\r\n\r\n`).

**Q:** What does the `Content-Type` request header do?
**A:** It tells the server how to interpret the body (e.g. `application/json`).

**Q:** What does HTTPS add to HTTP?
**A:** TLS encryption and server authentication via certificates, protecting data in transit.

**Q:** Which part of a URL is never sent to the server?
**A:** The fragment (`#…`).
