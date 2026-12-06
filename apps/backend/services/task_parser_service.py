"""
Natural-language task capture — isolated Vertex AI adapter with a
deterministic fallback so task creation never depends on AI being configured.

Layering (per the design): API -> this service -> Vertex AI adapter ->
validation -> caller creates the task. This module NEVER creates a task
itself, never reads/logs the service-account file's contents (only its path,
handed to the SDK's own standard Google-auth resolution), and never raises
the SDK's raw exception text to callers.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from datetime import datetime, timedelta
from typing import Any, Optional

logger = logging.getLogger(__name__)

_TIMEOUT_S = 15
_DEFAULT_MODEL = "gemini-2.5-flash"
_CLARIFICATION_FIELDS = ("due_at", "priority", "estimated_minutes")
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {
            "type": "STRING",
            "description": "A short, actionable summary — not the full text verbatim.",
        },
        "notes": {
            "type": "STRING",
            "description": (
                "Any additional detail/context beyond the title (background, acceptance "
                "criteria, who asked, links, etc.) — empty string if the text is already "
                "fully captured by the title with nothing left to add."
            ),
        },
        "due_at": {"type": "STRING", "description": "ISO 8601 datetime, or empty string if none mentioned"},
        "priority": {"type": "STRING", "enum": ["low", "medium", "high"]},
        "estimated_minutes": {"type": "INTEGER", "description": "0 if not mentioned"},
        "project": {
            "type": "STRING",
            "description": (
                "A specific product/project/repo name explicitly mentioned in the text "
                "(e.g. 'QuoteSmart'), if any. Empty string if none is mentioned — never guess one."
            ),
        },
        "clarifications": {
            "type": "ARRAY",
            "description": (
                "Only include an entry when there's genuine, outcome-changing ambiguity "
                "(e.g. a bare weekday like 'Friday' that could mean this week or next, or "
                "wording that could plausibly describe more than one task). Do NOT add one "
                "just because a field was left unmentioned — no due date or a default medium "
                "priority is a normal, valid result, not something to ask about."
            ),
            "items": {
                "type": "OBJECT",
                "properties": {
                    "question": {"type": "STRING"},
                    "field": {"type": "STRING", "enum": list(_CLARIFICATION_FIELDS)},
                    "options": {
                        "type": "ARRAY",
                        "description": "2-4 concrete choices",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "label": {"type": "STRING"},
                                "value": {
                                    "type": "STRING",
                                    "description": "ISO datetime / 'low'|'medium'|'high' / integer minutes as a string; empty string for a 'none' choice",
                                },
                            },
                            "required": ["label", "value"],
                        },
                    },
                },
                "required": ["question", "field", "options"],
            },
        },
    },
    "required": ["title", "priority"],
}


class TaskParserService:
    def __init__(self) -> None:
        self._client = None
        self._client_failed = False

    def available(self) -> bool:
        project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        location = os.environ.get("GOOGLE_CLOUD_LOCATION")
        cred_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
        return bool(project and location and cred_path and os.path.isfile(cred_path))

    def _get_client(self):
        if self._client is None and not self._client_failed:
            try:
                from google import genai
                self._client = genai.Client(
                    vertexai=True,
                    project=os.environ["GOOGLE_CLOUD_PROJECT"],
                    location=os.environ["GOOGLE_CLOUD_LOCATION"],
                )
            except Exception:
                logger.exception("task_parser: failed to initialize Vertex AI client")
                self._client_failed = True
        return self._client

    # ── Public API ────────────────────────────────────────────────────────────

    async def parse(self, text: str) -> tuple[dict, str]:
        text = (text or "").strip()
        if not text:
            return {
                "title": "", "notes": None, "due_at": None, "priority": "medium",
                "estimated_minutes": None, "project": None, "clarifications": [],
            }, "deterministic"

        if self.available():
            try:
                result = await self._parse_with_ai(text)
                if result is not None:
                    return result, "vertex_ai"
            except Exception:
                logger.exception("task_parser: Vertex AI parse failed, falling back to deterministic")

        return self._parse_deterministic(text), "deterministic"

    async def explain_plan(self, plan: dict) -> Optional[str]:
        """One short line summarizing a Rescue-My-Day plan. Never required —
        the deterministic plan is already complete without this."""
        if not self.available():
            return None
        client = self._get_client()
        if client is None:
            return None
        try:
            summary = (
                f"{plan['planned_minutes']} minutes of work planned against "
                f"{plan['available_minutes']} minutes available today; keeping "
                f"{len(plan['keep'])} task(s), moving {len(plan['move'])} to tomorrow."
            )
            prompt = (
                "In one short, encouraging sentence (max 20 words), summarize this "
                f"daily task plan for the person it's for: {summary}"
            )
            model = os.environ.get("VERTEX_AI_MODEL", _DEFAULT_MODEL)
            response = await self._generate(client, model, prompt, feature="rescue-plan")
            return (getattr(response, "text", "") or "").strip()[:200] or None
        except Exception:
            logger.exception("task_parser: explain_plan failed")
            return None

    # ── Vertex AI adapter ─────────────────────────────────────────────────────

    async def _generate(self, client, model: str, prompt: str, schema: Optional[dict] = None, feature: str = "task-parser"):
        """Single attempt at `model`, no cross-model retry: an unavailable or
        slow Vertex model shouldn't cost a second multi-second round trip to
        another guessed model name — the caller (parse/explain_plan) already
        has its own graceful fallback (deterministic parsing, or simply no
        AI note) for exactly this case."""
        loop = asyncio.get_event_loop()
        config = {"response_mime_type": "application/json", "response_schema": schema} if schema else None

        def _call():
            from services import llm_gateway
            return llm_gateway.generate(client, feature, model, prompt, config)

        return await asyncio.wait_for(loop.run_in_executor(None, _call), timeout=_TIMEOUT_S)

    async def _parse_with_ai(self, text: str) -> Optional[dict]:
        client = self._get_client()
        if client is None:
            return None
        now_str = datetime.now().strftime("%A, %Y-%m-%d %H:%M")
        prompt = (
            f"Current date/time: {now_str}.\n"
            "Parse the following into a task. Resolve any relative dates or times "
            "(e.g. 'tomorrow', 'in an hour') against the current date/time above. "
            "Keep the title short and actionable; put any extra detail in notes instead of "
            "cramming it into the title. If something is genuinely ambiguous rather than "
            "simply unmentioned, ask via the clarifications field instead of guessing.\n"
            f"Text: {text!r}"
        )
        model = os.environ.get("VERTEX_AI_MODEL", _DEFAULT_MODEL)
        response = await self._generate(client, model, prompt, schema=_RESPONSE_SCHEMA)
        raw = json.loads(response.text)
        return self._validate(raw, fallback_title=text)

    def _validate(self, raw: dict, fallback_title: str) -> dict:
        """Never trusts the model's output blindly — every field is checked."""
        title = str(raw.get("title") or fallback_title).strip()[:200] or fallback_title
        priority = raw.get("priority") if raw.get("priority") in ("low", "medium", "high") else "medium"

        estimated = raw.get("estimated_minutes")
        estimated_minutes = int(estimated) if isinstance(estimated, (int, float)) and estimated > 0 else None

        due_at = None
        due_raw = raw.get("due_at")
        if due_raw:
            try:
                dt = datetime.fromisoformat(str(due_raw))
                now = datetime.now()
                if now - timedelta(days=1) <= dt <= now + timedelta(days=730):
                    due_at = dt.timestamp()
            except (ValueError, TypeError):
                pass   # unparseable/out-of-range model date — silently drop it, never guess

        clarifications = self._validate_clarifications(raw.get("clarifications"))

        notes = str(raw.get("notes") or "").strip()[:2000] or None
        project = str(raw.get("project") or "").strip()[:100] or None

        return {
            "title": title,
            "notes": notes,
            "due_at": due_at,
            "priority": priority,
            "estimated_minutes": estimated_minutes,
            "project": project,
            "clarifications": clarifications,
        }

    def _validate_clarifications(self, raw_list: Any) -> list[dict]:
        """Same trust-nothing treatment as the main fields: a malformed or
        out-of-range clarification is dropped rather than shown broken."""
        clarifications: list[dict] = []
        if not isinstance(raw_list, list):
            return clarifications
        for c in raw_list[:3]:   # cap so a chatty model can't overwhelm the UI
            if not isinstance(c, dict):
                continue
            question = str(c.get("question") or "").strip()[:200]
            field = c.get("field")
            if not question or field not in _CLARIFICATION_FIELDS:
                continue
            options = []
            for opt in (c.get("options") or [])[:4]:
                if not isinstance(opt, dict):
                    continue
                label = str(opt.get("label") or "").strip()[:100]
                if not label:
                    continue
                options.append({"label": label, "value": self._coerce_option_value(field, opt.get("value"))})
            if len(options) >= 2:
                clarifications.append({"question": question, "field": field, "options": options})
        return clarifications

    def _coerce_option_value(self, field: str, value: Any) -> Any:
        if value in (None, ""):
            return None
        if field == "due_at":
            try:
                dt = datetime.fromisoformat(str(value))
                now = datetime.now()
                if now - timedelta(days=1) <= dt <= now + timedelta(days=730):
                    return dt.timestamp()
            except (ValueError, TypeError):
                pass
            return None
        if field == "estimated_minutes":
            try:
                n = int(float(value))
                return n if n > 0 else None
            except (ValueError, TypeError):
                return None
        if field == "priority":
            return value if value in ("low", "medium", "high") else None
        return None

    # ── Deterministic fallback (no AI configured, or the call failed) ──────────

    def _weekday_clarification(self, lower: str, now: datetime) -> Optional[dict]:
        """A bare weekday name ('Friday') is genuinely ambiguous — it could
        mean this week's occurrence or next week's. Rather than guess, offer
        both plus a 'no specific date' escape hatch."""
        for i, wd in enumerate(_WEEKDAYS):
            if not re.search(rf"\b{wd}\b", lower):
                continue
            days_ahead = (i - now.weekday()) % 7
            this_dt = (now + timedelta(days=days_ahead)).replace(hour=17, minute=0, second=0, microsecond=0)
            next_dt = this_dt + timedelta(days=7)
            return {
                "question": f"Which {wd.capitalize()} did you mean?",
                "field": "due_at",
                "options": [
                    {"label": f"This {wd.capitalize()} ({this_dt.strftime('%b %d')})", "value": this_dt.timestamp()},
                    {"label": f"Next {wd.capitalize()} ({next_dt.strftime('%b %d')})", "value": next_dt.timestamp()},
                    {"label": "No specific date", "value": None},
                ],
            }
        return None

    def _parse_deterministic(self, text: str) -> dict:
        lower = text.lower()
        now = datetime.now()

        priority = "medium"
        for p in ("high", "medium", "low"):
            if p in lower:
                priority = p
                break

        due_at = None
        clarifications: list[dict] = []
        remaining_lower = lower
        if "tomorrow" in lower:
            due_at = (now + timedelta(days=1)).replace(hour=17, minute=0, second=0, microsecond=0)
        elif "today" in lower:
            due_at = now.replace(hour=17, minute=0, second=0, microsecond=0)
        hours_match = re.search(r"\bin\s+(\d+)\s*hours?\b", lower)
        if hours_match:
            due_at = now + timedelta(hours=int(hours_match.group(1)))
            # Drop the matched span so it can't also be read as an estimate below.
            remaining_lower = lower[: hours_match.start()] + lower[hours_match.end():]
        elif due_at is None:
            weekday_q = self._weekday_clarification(lower, now)
            if weekday_q:
                clarifications.append(weekday_q)

        estimated_minutes = None
        est_match = re.search(r"(?:around|about|~)?\s*(\d+)\s*(min(?:ute)?s?|h(?:ours?)?)\b", remaining_lower)
        if est_match:
            n = int(est_match.group(1))
            estimated_minutes = n * 60 if est_match.group(2).startswith("h") else n

        # Strip the phrases just extracted so the remaining text reads as a clean title.
        title = text
        title = re.sub(r"\b(high|medium|low)\s*priority\b", "", title, flags=re.I)
        title = re.sub(r"\btomorrow\b", "", title, flags=re.I)
        title = re.sub(r"\btoday\b", "", title, flags=re.I)
        title = re.sub(r"\bin\s+\d+\s*hours?\b", "", title, flags=re.I)
        title = re.sub(r"\b(?:around|about|~)?\s*\d+\s*(?:min(?:ute)?s?|h(?:ours?)?)\b", "", title, flags=re.I)
        if clarifications:
            title = re.sub(r"\bby\s+\w+day\b", "", title, flags=re.I)
            title = re.sub(r"\b\w+day\b", "", title, flags=re.I)
        title = re.sub(r"\s*,\s*(?:,\s*)+", ", ", title)   # collapse repeated commas left behind
        title = re.sub(r"\s{2,}", " ", title).strip(" ,.")
        title = title or text

        return {
            "title": title,
            "notes": None,      # no reliable way to separate "extra detail" from the title with regex alone
            "due_at": due_at.timestamp() if due_at else None,
            "priority": priority,
            "estimated_minutes": estimated_minutes,
            "project": None,    # ditto — left for the user to fill in or the AI path to infer
            "clarifications": clarifications,
        }


task_parser_service = TaskParserService()
