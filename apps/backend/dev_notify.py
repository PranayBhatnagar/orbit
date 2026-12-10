#!/usr/bin/env python3
"""
CLI tool for quickly sending test notifications during development.

Usage:
  python dev_notify.py high
  python dev_notify.py medium
  python dev_notify.py low
  python dev_notify.py burst
  python dev_notify.py custom "My Title" "My body text" high
"""
import json
import sys
import urllib.error
import urllib.request

BASE = "http://localhost:8765"

SAMPLES = {
    "high":   {"title": "Meeting in 15 mins",    "body": "Slide Review with Jordan",     "priority": "high"},
    "medium": {"title": "PR Review Requested",   "body": "vigilant-platform / main",     "priority": "medium"},
    "low":    {"title": "Reminder",              "body": "Stand up and stretch",          "priority": "low"},
}


def post(path: str, data: dict | None = None) -> dict:
    body = json.dumps(data).encode() if data else b""
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read())
    except urllib.error.URLError as e:
        print(f"\n  Error: {e.reason}")
        print(f"  Is the backend running?  uvicorn main:app --port 8765\n")
        sys.exit(1)


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"

    if cmd in ("high", "medium", "low"):
        result = post("/notify", SAMPLES[cmd])
        print(json.dumps(result, indent=2))

    elif cmd == "burst":
        result = post("/dev/notify/burst")
        print(f"Sent {result['sent']} notifications")

    elif cmd == "custom":
        if len(sys.argv) < 4:
            print("Usage: python dev_notify.py custom <title> <body> [high|medium|low]")
            sys.exit(1)
        payload = {
            "title":    sys.argv[2],
            "body":     sys.argv[3],
            "priority": sys.argv[4] if len(sys.argv) > 4 else "medium",
        }
        result = post("/notify", payload)
        print(json.dumps(result, indent=2))

    else:
        print(__doc__)


if __name__ == "__main__":
    main()
