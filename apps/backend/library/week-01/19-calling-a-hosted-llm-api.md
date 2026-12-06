---
id: w01-calling-llm-api
title: Calling a hosted LLM API from a minimal script
week: 1
days: [4]
covers: ["4.4"]
topics: ["Secrets and key security", "Exponential backoff and retry policy"]
minutes: 50
summary: Make your first model call the right way. Key in the environment, a timeout, error handling, and retries with backoff. Without spending a token while you learn the pattern.
---

## Why this matters
The first call is easy; the *reliable* call is the skill. Production LLM code lives or dies on key handling, timeouts, retries and clear errors. Orbit already does this: see `apps/backend/services/task_parser_service.py` (a timeout plus a deterministic fallback so task creation never depends on the model) and `apps/gemini_test.py` (a minimal raw-HTTP call).

## Core ideas
**Every hosted-LLM call is an HTTPS POST** with: an endpoint, an auth credential, a model name, your messages/prompt, and limits (max output tokens). The response contains the generated text plus **usage** (input/output token counts) you should log for cost tracking.

**Keys: the rules**
1. Read the key from an **environment variable** (`os.environ["…"]`), never hard-code it, never commit it (`.env` is in Orbit's `.gitignore`).
2. Put it in a **header**, not in the URL. URLs end up in logs.
3. Never print or log it; if you must show it, mask it.
4. One key per environment; rotate if it leaks.

**Timeouts.** A call with no timeout can hang forever. Always set one (connect + read) and decide what the user sees when it fires.

**Errors to expect**
- `400` malformed request/over the context limit · `401/403` bad key or permission · `404` wrong model name · `429` rate limited (honour `Retry-After`) · `5xx` provider trouble.
- **Retry only transient errors** (429, 500, 502, 503, 504, timeouts), using **exponential backoff with jitter**: wait ~1s, 2s, 4s… each multiplied by a random factor so many clients don't retry in lock-step. Cap the attempts.

**Cost control.** Set `max_tokens`, log usage, avoid calling in tight loops, cache repeated prompts.

**Test without spending.** Hide the call behind a function so you can swap in a fake in tests (next lesson uses exactly this idea).

## Worked examples
Retry with exponential backoff and jitter. Tested against a fake flaky service, so it costs nothing:

```python
import random
import time

class TransientError(Exception):
    """429 / 5xx / timeout: worth retrying."""

def call_with_retries(fn, max_attempts=4, base_delay=1.0, sleep=time.sleep):
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except TransientError:
            if attempt == max_attempts:
                raise                                          # give up and surface the failure
            delay = base_delay * (2 ** (attempt - 1)) * (0.5 + random.random())   # backoff + jitter
            sleep(delay)

attempts = {"n": 0}
def flaky():
    attempts["n"] += 1
    if attempts["n"] < 3:
        raise TransientError("429 rate limited")
    return "ok"

delays = []
assert call_with_retries(flaky, sleep=delays.append) == "ok"
assert attempts["n"] == 3 and len(delays) == 2
assert 0.5 <= delays[0] <= 1.5 and 1.0 <= delays[1] <= 3.0      # ~1s then ~2s, each with jitter

def always_down():
    raise TransientError("503")
try:
    call_with_retries(always_down, max_attempts=3, sleep=lambda d: None)
    raise SystemExit("expected the last error to propagate")
except TransientError:
    pass

def mask(key):
    return key[:4] + "…" + key[-2:] if len(key) > 8 else "***"
assert mask("sk-abcdef123456") == "sk-a…56" and mask("short") == "***"
```

The real calls: shown for reference, **not executed** here. Set the key first: `export GEMINI_API_KEY=…` (and/or `ANTHROPIC_API_KEY=…`).

```python norun
# A) Plain HTTPS with `requests` (the shape of apps/gemini_test.py, but with the key in a header)
import os, requests

API_KEY = os.environ["GEMINI_API_KEY"]
url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent"
resp = requests.post(
    url,
    headers={"x-goog-api-key": API_KEY, "Content-Type": "application/json"},
    json={"contents": [{"parts": [{"text": "Explain a hash map in two sentences."}]}]},
    timeout=(5, 30),                      # (connect, read) seconds
)
resp.raise_for_status()                   # raises on 4xx/5xx
print(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
```

```python norun
# B) Anthropic's Python SDK (reads ANTHROPIC_API_KEY from the environment)
import anthropic

client = anthropic.Anthropic(timeout=30.0)
message = client.messages.create(
    model="claude-sonnet-5-5",
    max_tokens=300,                       # always cap the output
    messages=[{"role": "user", "content": "Explain a hash map in two sentences."}],
)
print(message.content[0].text)
print(message.usage.input_tokens, message.usage.output_tokens)    # log these for cost tracking
```

## Edge cases and common mistakes
- **Key in source code or committed `.env`.** Treat it as leaked and rotate.
- **No timeout** → a hung request freezes your app.
- **Retrying 400/401/404.** Those never succeed on retry; fix the request.
- **Retrying without backoff/jitter** → you hammer a struggling provider (and get rate-limited harder).
- **Printing full response objects**. They may echo prompts containing private data.
- **No `max_tokens`** → unexpectedly long, expensive responses.
- **Assuming the response shape**. Check for an empty/blocked answer before indexing `[0]`.

## Practice
- Create `.env` (git-ignored) with your key, load it with `os.environ`, and write `ask(prompt) -> str` that returns text or raises a clear exception.
- Wrap `ask` with `call_with_retries`; write a test with a fake that fails twice, then succeeds.
- Add a timeout and a `max_tokens` cap, and print token usage after each call.
- Read `task_parser_service.py` and write down: where is the timeout, and what is the fallback when the model call fails?

## Recall check
**Q:** Where should an API key live, and where should it never appear?
**A:** In an environment variable (git-ignored `.env` locally); never in source code, URLs, logs or commits.

**Q:** Which errors are worth retrying and which are not?
**A:** Retry transient ones (429, 5xx, timeouts). Don't retry 400/401/403/404/422: the request must change.

**Q:** Why add jitter to exponential backoff?
**A:** So many clients that failed together don't all retry at the same instant and overload the server again.

**Q:** What two things should you cap or record to control cost?
**A:** Cap output with `max_tokens`; log the input/output token usage of each call.
