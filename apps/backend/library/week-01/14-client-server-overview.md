---
id: w01-client-server
title: Client–server overview
week: 1
days: [1]
covers: ["1.4"]
topics: ["Internet basics and client-server architecture", "DNS resolution", "Latency vs bandwidth"]
minutes: 40
summary: What actually happens when one program asks another for something over a network. The mental model behind every API you will build.
---

## Why this matters
Orbit itself is a client–server system: the Electron overlay and the dashboard are *clients*; the FastAPI backend on port 8765 is the *server*. Every AI feature you build (calling a model, serving a RAG answer) is the same pattern. If this model is clear, debugging "why doesn't it connect?" becomes systematic.

## Core ideas
**Client and server are roles, not machines.** A **client** initiates a request; a **server** listens and responds. One program can be both (Orbit's backend is a server to the dashboard and a *client* to a hosted LLM).

**Addressing: IP + port.** An IP address identifies a machine; a **port** identifies a program on it. `127.0.0.1` / `localhost` means "this machine". Orbit's API is `localhost:8765`.

**DNS** translates names (`example.com`) to IP addresses before a connection is made.

**Request → response.** The client opens a connection, sends a request, the server processes it and sends a response, and (for HTTP) the exchange is **stateless**: the server does not remember the previous request unless you send identifying information (cookie, token) each time.

**Where time goes (latency vs bandwidth).** *Latency* is the delay for one round trip (milliseconds); *bandwidth* is how much data per second can flow. Many small requests are latency-bound; downloading a big file is bandwidth-bound. Hosted LLM calls are dominated by *server compute time* plus network latency.

**Tiers.** Typical systems: client (browser/app) → API server → database/cache/other services. Each arrow is a network call that can fail, be slow, or return an error. Design for that.

**Tools you should know on day one**
- `curl -i http://localhost:8765/health`: send a request, see status and headers.
- Browser DevTools → *Network* tab. See every request a page makes.
- `ss -ltn`: see which ports are listening on your machine.

## Worked example
Build the smallest possible server and client in one script and watch the round trip:

```python
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"status": "ok", "path": self.path}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):          # keep the demo quiet
        pass

server = HTTPServer(("127.0.0.1", 0), Handler)       # port 0 = "pick any free port"
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()     # the SERVER role

with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as resp:   # the CLIENT role
    assert resp.status == 200
    data = json.loads(resp.read())
assert data == {"status": "ok", "path": "/health"}
server.shutdown()
```

Try the real thing against Orbit (not executed in tests):

```bash norun
curl -i http://localhost:8765/health
# HTTP/1.1 200 OK
# content-type: application/json
# {"status":"ok"}
```

## Edge cases and common mistakes
- **"Connection refused"** means nothing is listening on that IP:port (server not running or wrong port). Not a bug in your request.
- **Timeouts** mean the server did not answer in time (overloaded, firewalled, or slow). Always set a client timeout.
- **`localhost` confusion in containers:** inside a container, `localhost` is the container, not your laptop.
- **Assuming the server remembers you.** HTTP is stateless; state lives in tokens/cookies/databases.
- **Calling a remote API in a hot loop.** Each call pays full latency. Batch where possible.

## Practice
- Run `curl -i http://localhost:8765/health` and label: the request line, the status line, two headers, the body.
- Open the Orbit dashboard with DevTools → Network open; find three requests and note method, URL and status for each.
- Run `ss -ltn` and identify which port is Orbit's backend.
- In your own words: which parts of Orbit act as clients and which as servers? (Hint: the backend is both.)

## Recall check
**Q:** What identifies a program on a machine, as opposed to the machine itself?
**A:** The port number (the machine is identified by its IP address).

**Q:** What does "HTTP is stateless" mean?
**A:** Each request is independent; the server keeps no memory of earlier requests unless identifying data (cookie, token) is sent again.

**Q:** Difference between latency and bandwidth?
**A:** Latency is the delay of one round trip; bandwidth is the amount of data transferred per second.

**Q:** What does "connection refused" tell you?
**A:** No process is listening at that address and port.
