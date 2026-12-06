"""
Orbit Upskill Challenge — content layer.

The two documents in docs/upskill/ are the SOURCE OF TRUTH:
  • orbit_upskill_master_curriculum.md            → tracks / modules / topics
  • orbit_upskill_challenge_protocol_30_week_plan.md → 30-week/210-day plan, XP table,
        20 ranks, rubric, gates, capstone checklist, reflection template, daily template

Nothing in the curriculum or schedule is typed out by hand here: it is parsed
from those files, so the app can never drift from them (tests assert counts).
Only things the documents leave to the implementation live in this file as
constants: gate *requirement structure* (what evidence proves each gate text),
the achievement catalogue's check logic, and anti-exploit guardrails.
"""
from __future__ import annotations

import functools
import hashlib
import os
import re
from pathlib import Path
from typing import Any, Optional

CURRICULUM_FILE = "orbit_upskill_master_curriculum.md"
PROTOCOL_FILE = "orbit_upskill_challenge_protocol_30_week_plan.md"


def docs_dir() -> Path:
    env = os.environ.get("NOTIFI_UPSKILL_DOCS")
    if env:
        return Path(env)
    # <repo>/apps/backend/services/upskill_content.py → <repo>/docs/upskill
    return Path(__file__).resolve().parents[3] / "docs" / "upskill"


# ── Static vocabulary ────────────────────────────────────────────────────────

# Activity key → label used in the protocol's XP table (§3). XP values are PARSED
# from the table; this only maps the row label to a stable key.
XP_LABELS = {
    "Focused study session": "focused_session",
    "Independently solved DSA problem": "dsa_solve",
    "Practical implementation": "practical",
    "Concept explained without notes": "explain_back",
    "System design exercise": "design_exercise",
    "Weekly assessment passed": "assessment_passed",
    "Milestone project completed": "milestone",
    "Mock interview completed": "mock_interview",
}

RUBRIC_KEYS = {
    "DSA/problem solving": "dsa",
    "Concept recall/explanation": "recall",
    "Practical implementation": "practical",
    "System design/architecture": "design",
    "Reflection/revision discipline": "reflection",
}

# Daily template label → block category (§2)
TEMPLATE_KEYS = {
    "DSA": "dsa",
    "System Design / Core CS": "design_cs",
    "AI/ML/GenAI": "ai",
    "Practical / project": "practical",
    "Revision": "revision",
}

CATEGORY_LABELS = {
    "dsa": "DSA",
    "design_cs": "System Design / Core CS",
    "ai": "AI / ML / GenAI",
    "practical": "Practical / Project",
    "revision": "Revision",
    "assessment": "Assessment",
    "reflection": "Reflection",
    "planning": "Planning",
}

# Day 7 re-allocates time (§2: "60–90 minutes assessment, remaining remediation and review").
DEFAULT_DAY7_MINUTES = {"assessment": 75, "revision": 60, "reflection": 25, "planning": 20}

REVIEW_INTERVALS_DAYS = [1, 3, 7, 14, 30]           # §7
REVIEW_METHODS = ["recall", "resolve", "explain", "quiz", "reimplement"]
TOPIC_STATUSES = ["not_started", "in_progress", "practicing", "review_due", "mastered"]
SETTABLE_STATUSES = ["not_started", "in_progress", "practicing"]   # mastered is evidence-gated

EVIDENCE_TYPES = {
    # type → mastery criteria (Definition of mastery #1-#4) it can support by default
    "oral_explanation": [1],
    "solved_problem": [2],
    "code_commit": [2],
    "implementation": [2],
    "test_results": [2, 3],
    "diagram": [3],
    "assessment_score": [4],
    "project_artifact": [4],
    "mock_feedback": [4],
    "note": [],
}
MASTERY_CRITERIA = {
    1: "Explain it in my own words without notes",
    2: "Solve/implement a representative task without copying a solution",
    3: "Describe edge cases, complexity, trade-offs, or failure modes",
    4: "Apply it in a practical context or interview-style exercise",
    5: "Pass a later spaced review (not just the first attempt)",
}

# Anti-exploit guardrails (§3: "Avoid exploit loops"). Per-day maximum number of
# XP awards of each type. Configurable in settings; these are the defaults.
DEFAULT_DAILY_CAPS = {
    "focused_session": 5,
    "dsa_solve": 10,
    "practical": 6,
    "explain_back": 8,
    "design_exercise": 4,
    "mock_interview": 3,
}

ARTIFACT_TAGS = {
    "deployed_backend": "Deployed backend",
    "production_api": "Production-style API",
    "rag": "RAG system",
    "tool_agent": "Tool-using agent",
    "eval_pipeline": "Evaluation pipeline",
    "ai_security_review": "AI-security review",
}
MACHINE_CODING_SET_SIZE = 3      # "first machine-coding set" = this many passing exercises (implementation choice)

MOCK_KINDS = ["coding", "system_design", "behavioral", "project", "full_loop"]
STUDY_TRACK_LABEL = {1: "DSA", 2: "System Design", 3: "AI / ML / GenAI",
                     4: "Core CS & Engineering", 5: "Projects & Behavioral", 6: "Practical & DevOps"}


# ── Parsing ──────────────────────────────────────────────────────────────────

def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _split_subtopics(title: str) -> list[str]:
    """'Language fundamentals: a, b, c' → ['a','b','c'] (commas inside () ignored)."""
    if ": " not in title:
        return []
    tail = title.split(": ", 1)[1]
    parts, depth, cur = [], 0, ""
    for ch in tail:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append(cur.strip()); cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


_TRACK = re.compile(r"^# Track (\d+) — (.+?)\s*$")
_MODULE = re.compile(r"^## (?:Module (\d+)\. )?(.+?)\s*$")
_ITEM = re.compile(r"^- \[[ xX]\] (.+?)\s*$")


def parse_curriculum(text: str) -> list[dict]:
    tracks: list[dict] = []
    track: Optional[dict] = None
    module: Optional[dict] = None
    for raw in text.splitlines():
        line = raw.rstrip()
        m = _TRACK.match(line)
        if m:
            track = {"num": int(m.group(1)), "name": m.group(2), "modules": []}
            tracks.append(track); module = None
            continue
        if line.startswith("# "):          # any other H1 (e.g. Definition of mastery) ends the tracks
            track = None; module = None
            continue
        if track is None:
            continue
        if line.startswith("## "):
            m = _MODULE.match(line)
            module = {"num": len(track["modules"]) + 1, "title": m.group(2), "note": "", "items": []}
            track["modules"].append(module)
            continue
        if module is None:
            continue
        mi = _ITEM.match(line)
        if mi:
            title = mi.group(1)
            module["items"].append({"ord": len(module["items"]) + 1, "title": title,
                                    "subtopics": _split_subtopics(title)})
        elif line.strip() and not line.startswith("---"):
            module["note"] = (module["note"] + " " + line.strip()).strip()
    return tracks


_WEEK = re.compile(r"^### Week (\d+) — (.+?)\s*$")
_DAY = re.compile(r"^- \*\*Day (\d+) \(([^)]*)\):\*\*\s*(.+?)\s*$")


def _split_tasks(plan: str) -> list[str]:
    return [t.strip().rstrip(".").strip() for t in plan.split(";") if t.strip().rstrip(".").strip()]


def parse_roadmap(text: str, ranks: list[dict]) -> list[dict]:
    weeks: list[dict] = []
    week: Optional[dict] = None
    rank_by_name = {r["rank"].lower(): r["level"] for r in ranks}
    for raw in text.splitlines():
        line = raw.rstrip()
        m = _WEEK.match(line)
        if m:
            week = {"week": int(m.group(1)), "title": m.group(2), "focus": "", "target_rank": "",
                    "target_levels": [], "deliverable": "", "days": []}
            weeks.append(week)
            continue
        if week is None:
            continue
        if line.startswith("**Focus:**"):
            week["focus"] = line[len("**Focus:**"):].strip()
        elif line.startswith("**Target rank:**"):
            tr = line[len("**Target rank:**"):].strip()
            week["target_rank"] = tr
            # "System Builder / Backend Engineer" → both levels; exact (not substring) match
            week["target_levels"] = [rank_by_name[p.strip().lower()] for p in tr.split("/")
                                     if p.strip().lower() in rank_by_name]
        elif line.startswith("## 10."):
            break
        else:
            md = _DAY.match(line)
            if md:
                no, label, body = int(md.group(1)), md.group(2), md.group(3)
                plan, _, deliverable = body.partition("**Deliverable:**")
                plan = plan.strip()
                if deliverable.strip():
                    week["deliverable"] = deliverable.strip()
                week["days"].append({
                    "day_no": no, "day_in_week": len(week["days"]) + 1, "label": label,
                    "plan": plan, "tasks": _split_tasks(plan),
                    "is_review": "weekly review" in label.lower(),
                })
    return weeks


def _section(text: str, start_prefix: str, end_prefix: str) -> list[str]:
    out, on = [], False
    for line in text.splitlines():
        if line.startswith(start_prefix):
            on = True; continue
        if on and line.startswith(end_prefix):
            break
        if on:
            out.append(line)
    return out


def parse_ranks(text: str) -> list[dict]:
    rx = re.compile(r"^\s*\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([\d,]+)\s*\|\s*(.+?)\s*\|\s*$")
    ranks = []
    for line in _section(text, "## 4.", "## 5."):
        m = rx.match(line)
        if m:
            ranks.append({"level": int(m.group(1)), "rank": m.group(2),
                          "xp": int(m.group(3).replace(",", "")), "gate": m.group(4)})
    return ranks


def parse_xp_table(text: str) -> dict[str, dict]:
    rx = re.compile(r"^\|\s*([^|]+?)\s*\|\s*\+(\d+)\s*\|\s*(.+?)\s*\|\s*$")
    out = {}
    for line in _section(text, "## 3.", "## 4."):
        m = rx.match(line)
        if m and m.group(1) in XP_LABELS:
            out[XP_LABELS[m.group(1)]] = {"label": m.group(1), "xp": int(m.group(2)), "rule": m.group(3)}
    return out


def parse_rubric(text: str) -> dict:
    sections = []
    rx = re.compile(r"^- (.+?): (\d+) points \((.*)\)\s*$")
    for line in _section(text, "## 5.", "## 6."):
        m = rx.match(line)
        if m and m.group(1) in RUBRIC_KEYS:
            sections.append({"key": RUBRIC_KEYS[m.group(1)], "label": m.group(1),
                             "max": int(m.group(2)), "criteria": m.group(3)})
    pm = re.search(r"\*\*Pass:\*\* (\d+)/100 overall AND minimum (\d+)% in each", text)
    return {"sections": sections,
            "pass_total": int(pm.group(1)) if pm else 75,
            "pass_section_pct": int(pm.group(2)) if pm else 40}


def parse_gate_texts(text: str) -> dict[int, str]:
    out = {}
    rx = re.compile(r"^- \*\*L(\d+) [^:]+:\*\*\s*(.+?)\s*$")
    for line in _section(text, "## 10.", "## 11."):
        m = rx.match(line)
        if m:
            out[int(m.group(1))] = m.group(2)
    return out


def parse_capstone(text: str) -> list[str]:
    return [_ITEM.match(l).group(1) for l in _section(text, "## 11.", "## 12.") if _ITEM.match(l)]


def parse_reflection(text: str) -> list[str]:
    return [l[2:].strip() for l in _section(text, "## 12.", "## 13.") if l.startswith("- ")]


def parse_daily_template(text: str) -> dict:
    rx = re.compile(r"^- \*\*(.+?) — (\d+) min:\*\*")
    minutes = {}
    for line in _section(text, "## 2.", "## 3."):
        m = rx.match(line)
        if m and m.group(1) in TEMPLATE_KEYS:
            minutes[TEMPLATE_KEYS[m.group(1)]] = int(m.group(2))
    return minutes


@functools.lru_cache(maxsize=4)
def _load(cur_text: str, proto_text: str) -> dict[str, Any]:
    ranks = parse_ranks(proto_text)
    return {
        "hash": hashlib.sha256((cur_text + proto_text).encode()).hexdigest(),
        "tracks": parse_curriculum(cur_text),
        "ranks": ranks,
        "weeks": parse_roadmap(proto_text, ranks),
        "xp": parse_xp_table(proto_text),
        "rubric": parse_rubric(proto_text),
        "gate_texts": parse_gate_texts(proto_text),
        "capstone": parse_capstone(proto_text),
        "reflection": parse_reflection(proto_text),
        "study_minutes": parse_daily_template(proto_text),
    }


def load_content() -> dict[str, Any]:
    d = docs_dir()
    return _load((d / CURRICULUM_FILE).read_text(encoding="utf-8"),
                 (d / PROTOCOL_FILE).read_text(encoding="utf-8"))


# ── Gate requirements (document §10 → verifiable evidence) ────────────────────
#
# The protocol says gates "must be presented in Orbit as clear evidence
# requirements, not just descriptions". Each level's document text is kept
# verbatim (gate_texts); this table says what must be demonstrably true.
#
# Requirement types (all verified server-side; none is a bare checkbox):
#   evidence   — user submits a link and/or notes (≥ 20 chars) for this requirement
#   topics     — each listed curriculum topic (title prefix) must be Practicing or
#                Mastered AND carry ≥ 1 evidence item
#   milestone  — that week's milestone project accepted (with evidence)
#   weekly_pass— that week's weekly assessment passed
#   case       — design case study completed (min_status: completed|defended)
#   count      — star_ready / deep_dives / machine_coding / design_cases ≥ n
#   mock_loop  — best full-loop mock score ≥ n
#   capstone   — all 16 capstone acceptance items done with evidence
#   goal / started / diagnostic — L1 setup items
# `assessment`: a passed Gate assessment (same 100-pt rubric) is also required.

def _t(label, *titles): return {"type": "topics", "label": label, "titles": list(titles)}
def _ms(week, label): return {"type": "milestone", "week": week, "label": label}
def _ev(key, label): return {"type": "evidence", "key": key, "label": label}


GATE_REQS: dict[int, dict] = {
    1: {"assessment": False, "reqs": [
        {"type": "started", "label": "Challenge started"},
        {"type": "goal", "label": "Goal set in Settings"},
        {"type": "diagnostic", "label": "Baseline diagnostic recorded (Assessments → Diagnostic)"},
    ]},
    2: {"assessment": True, "reqs": [
        _t("Complexity and array/string fundamentals practised with evidence",
           "Big-O notation; time and space complexity", "Array/list operations, traversal, indexing"),
        {"type": "weekly_pass", "week": 2, "label": "Week 2 foundation quiz passed"},
        _ev("complexity_explained", "Explain complexity of your array/string solutions (link or notes)"),
    ]},
    3: {"assessment": True, "reqs": [
        _t("Hashing, prefix sums and two-pointer/window demonstrated",
           "Frequency counting; hash maps and hash sets", "Prefix sums and suffix sums",
           "Opposite-direction two pointers", "Fixed-size sliding window"),
    ]},
    4: {"assessment": True, "reqs": [
        _t("Search/sort and stack/queue patterns practised",
           "Binary search and search invariants", "Merge sort, quicksort, heapsort",
           "Stack and queue operations/implementations", "Monotonic increasing/decreasing stacks"),
    ]},
    5: {"assessment": True, "reqs": [
        _t("Linked-list patterns practised", "Reverse list (iterative and recursive)",
           "Floyd cycle detection and cycle-entry discovery", "Merge sorted lists"),
        _ms(5, "Tested document Q&A prototype delivered (Week 5 milestone accepted)"),
    ]},
    6: {"assessment": True, "reqs": [
        _t("Recursion/backtracking and caching practised", "Recursion tree, state, base case, choice, return",
           "Subsets, subsequences, permutations", "Redis fundamentals and use cases",
           "Cache-aside, read-through, write-through, write-back"),
        _ms(6, "Cache practical demonstrated (Week 6 milestone accepted)"),
    ]},
    7: {"assessment": True, "reqs": [
        _t("Tree traversals and messaging reliability practised", "Preorder, inorder, postorder traversals",
           "Level-order traversal / BFS", "Retries, backoff and dead-letter queues",
           "Tool/function calling and tool schemas"),
        _ms(7, "Tool-calling workflow delivered (Week 7 milestone accepted)"),
    ]},
    8: {"assessment": True, "reqs": [
        _t("BST competency", "BST search, insertion, deletion", "BST validation"),
        {"type": "case", "slug": "url-shortener", "min_status": "defended",
         "label": "URL shortener design completed AND defended"},
        _ms(8, "URL-shortener design document delivered (Week 8 milestone accepted)"),
    ]},
    9: {"assessment": True, "reqs": [
        _t("Graph traversal, cycles, components and Compose", "BFS and DFS", "Connected components",
           "Cycle detection in directed and undirected graphs", "Docker Compose and multi-service apps"),
        _ms(10, "Containerized multi-service stack delivered (Week 10 milestone accepted)"),
    ]},
    10: {"assessment": True, "reqs": [
        _t("Weighted graphs, MST and CI/IaC practised", "Dijkstra, Bellman–Ford, Floyd–Warshall",
           "Minimum spanning tree: Prim and Kruskal", "CI vs CD vs continuous deployment",
           "Terraform basics and state"),
        _ms(12, "Cloud/CI practical delivered (Week 12 milestone accepted)"),
    ]},
    11: {"assessment": True, "reqs": [
        _t("DP foundations and ML evaluation fundamentals", "Memoization vs tabulation",
           "1D and 2D DP states/transitions", "Train/validation/test split",
           "Precision, recall, F1, confusion matrix, ROC-AUC", "Data leakage"),
        _ms(13, "ML evaluation experiment delivered (Week 13 milestone accepted)"),
    ]},
    12: {"assessment": True, "reqs": [
        _t("Backend fundamentals practised", "FastAPI routing and request/response lifecycle",
           "Authentication, authorization and RBAC", "Alembic migrations",
           "Async APIs and async DB access", "API/unit/integration tests", "OpenAPI and documentation"),
        _ms(15, "Production-style backend with auth, schema/migrations, async, tests, docs accepted (Week 15 milestone)"),
    ]},
    13: {"assessment": True, "reqs": [
        _t("Advanced RAG practised", "Hybrid retrieval and BM25", "Reranking",
           "Grounded generation and citations", "Retrieval vs generation failure analysis"),
        _ms(17, "Measurable retrieval improvement delivered (Week 17 milestone accepted)"),
    ]},
    14: {"assessment": True, "reqs": [
        _t("Agents, evaluation and AI security practised", "Agent state and memory",
           "Persistence, checkpoints and resumability", "Faithfulness/groundedness",
           "Prompt injection and indirect prompt injection", "RAG ACLs and authorization-aware retrieval"),
        _ms(18, "RAG evaluation report accepted (Week 18 milestone)"),
        _ms(19, "Stateful agent demo accepted (Week 19 milestone)"),
        _ms(20, "AI threat model accepted (Week 20 milestone)"),
    ]},
    15: {"assessment": True, "reqs": [
        _t("Advanced DSA patterns practised", "Segment tree fundamentals", "Fenwick tree / Binary Indexed Tree",
           "Binary search on answer/monotonic feasibility"),
        {"type": "count", "what": "machine_coding", "n": 3, "label": "≥ 3 machine-coding exercises completed with passing tests"},
        _ev("timed_dsa", "Timed mixed advanced DSA set completed (link or notes with timings)"),
        _ms(21, "Advanced machine-coding/design bundle accepted (Week 21 milestone)"),
    ]},
    16: {"assessment": True, "reqs": [
        _t("Distributed-systems concepts practised", "Eventual consistency", "Sharding and partitioning",
           "Consistent hashing", "Distributed transactions, Saga and Outbox patterns",
           "At-most-once, at-least-once, effectively-once concepts"),
        {"type": "case", "slug": "distributed-task-queue", "min_status": "defended",
         "label": "Distributed task queue design completed AND defended"},
        _ms(23, "Distributed task system design accepted (Week 23 milestone)"),
    ]},
    17: {"assessment": True, "reqs": [
        _t("Deploy / observe / debug practised", "Deployment strategies: rolling, blue/green, canary",
           "Logs, metrics, traces", "Root cause analysis (RCA)", "Prometheus/Grafana/Loki fundamentals"),
        _ms(24, "Deploy/rollback exercise accepted (Week 24 milestone)"),
        _ms(25, "Observability dashboard + incident RCA accepted (Week 25 milestone)"),
    ]},
    18: {"assessment": True, "reqs": [
        {"type": "count", "what": "deep_dives", "n": 2, "label": "2 polished project deep dives"},
        {"type": "count", "what": "star_ready", "n": 10, "label": "10 ready STAR stories"},
        {"type": "mock_loop", "min": 75, "label": "Full mock-loop score ≥ 75"},
        _ms(26, "Project deep-dive package accepted (Week 26 milestone)"),
        _ms(27, "STAR library + mock feedback accepted (Week 27 milestone)"),
    ]},
    19: {"assessment": True, "reqs": [
        {"type": "capstone", "label": "Capstone accepted (all 16 acceptance items evidenced)"},
        _ms(28, "Capstone working slice accepted (Week 28 milestone)"),
        _ms(29, "Target-company preparation pack accepted (Week 29 milestone)"),
        {"type": "mock_loop", "min": 80, "label": "Full mock-loop score ≥ 80"},
    ]},
    20: {"assessment": True, "reqs": [
        {"type": "capstone", "label": "Capstone meets the acceptance criteria"},
        _ev("retrospective", "Retrospective completed (link or notes)"),
        _ev("next_plan", "90-day continuation plan completed (link or notes)"),
        _ms(30, "Final capstone and interview-loop evidence accepted (Week 30 milestone)"),
    ]},
}
# Gate-assessment pass rules. Default = weekly rubric (75 + 40%/section). L20 is stricter (§10).
GATE_PASS_OVERRIDE = {20: {"pass_total": 85, "pass_section_pct": 70, "track_min": 70}}


# ── Achievement catalogue (document §6) ──────────────────────────────────────
# (key, group, title, description). Check logic lives in upskill_gamify.

def _build_achievements() -> list[dict]:
    a: list[dict] = []
    for n in (10, 25, 50, 100, 150, 200):
        a.append({"key": f"dsa_{n}", "group": "DSA", "title": f"{n} independent solves",
                  "desc": f"{n} distinct DSA problems solved independently, each with approach + complexity logged."})
    for n in (7, 30, 50, 100):
        a.append({"key": f"streak_{n}", "group": "Consistency", "title": f"{n}-day streak",
                  "desc": f"{n} focused study days in a row (a declared rest day bridges, never breaks)."})
    a += [
        {"key": "design_first", "group": "Design", "title": "First system design",
         "desc": "Complete a system-design case with a diagram or structured design plus trade-offs."},
        {"key": "design_5", "group": "Design", "title": "5 designs completed",
         "desc": "Five completed system-design exercises."},
        {"key": "build_deployed_backend", "group": "Build", "title": "First deployed backend",
         "desc": "Week 24 deploy/rollback milestone accepted, or a project artifact tagged 'Deployed backend'."},
        {"key": "build_production_api", "group": "Build", "title": "First production-style API",
         "desc": "Week 15 backend milestone accepted, or an artifact tagged 'Production-style API'."},
        {"key": "build_machine_coding_set", "group": "Build", "title": "First machine-coding set",
         "desc": f"{MACHINE_CODING_SET_SIZE} machine-coding exercises completed with passing tests."},
        {"key": "ai_rag", "group": "AI", "title": "First RAG",
         "desc": "Week 5 document Q&A milestone accepted, or an artifact tagged 'RAG system'."},
        {"key": "ai_agent", "group": "AI", "title": "First tool-using agent",
         "desc": "Week 7 tool-calling milestone accepted, or an artifact tagged 'Tool-using agent'."},
        {"key": "ai_eval", "group": "AI", "title": "First evaluation pipeline",
         "desc": "Week 18 evaluation milestone accepted, or an artifact tagged 'Evaluation pipeline'."},
        {"key": "ai_security", "group": "AI", "title": "First AI-security review",
         "desc": "Week 20 threat-model milestone accepted, or an artifact tagged 'AI-security review'."},
        {"key": "career_first_mock", "group": "Career", "title": "First mock interview",
         "desc": "One mock interview completed with feedback."},
        {"key": "career_10_mocks", "group": "Career", "title": "10 mock interviews",
         "desc": "Ten mock interviews completed with feedback."},
        {"key": "career_deep_dives", "group": "Career", "title": "Two project deep dives",
         "desc": "Two primary projects with every deep-dive item written and the walkthrough rehearsed."},
        {"key": "career_10_star", "group": "Career", "title": "10 STAR stories",
         "desc": "Ten STAR stories with Situation, Task, Action and Result all written."},
        {"key": "rank_10", "group": "Rank", "title": "Level 10 — Advanced Engineer",
         "desc": "Reach Level 10 (XP threshold AND competency gate)."},
        {"key": "rank_15", "group": "Rank", "title": "Level 15 — Senior Problem Solver",
         "desc": "Reach Level 15 (XP threshold AND competency gate)."},
        {"key": "rank_20", "group": "Rank", "title": "Level 20 — Master Engineer",
         "desc": "Reach Level 20 (XP threshold AND competency gate)."},
    ]
    return a


ACHIEVEMENTS = _build_achievements()
# artifact tag / milestone week that unlock each Build/AI badge
BADGE_SOURCES = {
    "build_deployed_backend": ("deployed_backend", 24),
    "build_production_api": ("production_api", 15),
    "ai_rag": ("rag", 5),
    "ai_agent": ("tool_agent", 7),
    "ai_eval": ("eval_pipeline", 18),
    "ai_security": ("ai_security_review", 20),
}
