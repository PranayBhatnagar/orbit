---
id: w01-kickoff-diagnostic-repo
title: Kickoff: baseline diagnostic, DSA repo and mistake log
week: 1
days: [1]
covers: ["1.0", "1.1"]
topics: ["Pattern-based revision; maintain mistakes log", "Timed solving practice and redo incorrect problems"]
minutes: 35
summary: Measure where you start, set up the repository you'll live in for 30 weeks, and start the mistake log that powers every later review.
---

## Why this matters
A plan is only as good as its starting point. The baseline diagnostic is not a test you can fail. It is a **measurement**. In Week 30 you will compare against it, and in the meantime it tells you which weeks deserve extra time. The repository and mistake log turn scattered practice into an asset: every solved problem is searchable, every error is a future review item.

## Core ideas
**1. The diagnostic is cold, timed and honest.**
- No notes, no AI, no searching. If you need to look something up, that is data. Write it down.
- Time-box it (about 45–60 minutes in total). Stop when time is up even if unfinished.
- Record: what you solved, how long it took, where you got stuck, what you had to look up.

**2. A DSA repository you will actually use.**
```text
dsa/
  README.md                 # index: pattern -> problems solved
  arrays_strings/
    two_sum.py              # one file per problem, solution + a few asserts
  tests/                    # optional: pytest files once you have more than ~20 problems
  mistakes.md               # the mistake log (see below)
```
Rules: one problem per file, the file starts with a comment giving the problem name, the approach in one sentence, and `# Time: O(?)  Space: O(?)`. Commit after every solved problem with a message like `Add two_sum (hash map, O(n))`.

**3. The mistake log is the highest-value file in the repo.** For every wrong answer, wrong complexity or "I peeked" moment, add one row:

| Date | Problem | What went wrong | Root cause | Fix | Revisit |
|---|---|---|---|---|---|

Root cause must be one category: `concept`, `edge-case`, `complexity`, `syntax`, `careless`, `misread`. After a few weeks the counts tell you what to train. The *Revisit* date feeds Orbit's spaced reviews (1, 3, 7, 14, 30 days).

## Worked example
A tiny helper that enforces the log format. Note how it refuses vague root causes, which is the point.

```python
from datetime import date

CAUSES = {"concept", "edge-case", "complexity", "syntax", "careless", "misread"}

def mistake_row(problem, what_went_wrong, root_cause, fix, revisit):
    assert root_cause in CAUSES, f"root cause must be one of {sorted(CAUSES)}"
    return f"| {date(2026, 1, 5)} | {problem} | {what_went_wrong} | {root_cause} | {fix} | {revisit} |"

row = mistake_row("Two Sum", "returned the same index twice", "edge-case", "check `seen` before inserting", "+3 days")
assert row.count("|") == 7           # 6 columns -> 7 pipes
try:
    mistake_row("X", "?", "bad luck", "?", "?")
    raise SystemExit("should have been rejected")
except AssertionError:
    pass                              # vague causes are rejected on purpose
```

## Edge cases and common mistakes
- **Treating the diagnostic as a verdict.** A low score on Day 1 is expected and useful.
- **Skipping the log "because it's obvious".** You will not remember it in 3 weeks; the log will.
- **Giant commits.** One commit per problem keeps history readable and makes `git log` your progress chart.
- **Secrets in the repo.** Never commit API keys; add a `.gitignore` now (see the Git lesson).

## Practice
- Do the baseline diagnostic in Orbit: Assessments → *Start diagnostic*. Use the prompts: one array problem, one string problem, explain Big-O/hashing/HTTP/embeddings aloud, write a tiny script, sketch a URL shortener.
- Create the `dsa/` repository with the layout above and make your first commit.
- Create `mistakes.md` with the table header and add at least one real row from today's diagnostic.
- In Orbit, record your goal in Settings (it is required for the Level 1 gate).

## Recall check
**Q:** Why is the diagnostic done without notes or help?
**A:** Because it measures what you can actually do today; any help hides the real baseline you will compare against later.

**Q:** What are the six root-cause categories in the mistake log, and why force a single category?
**A:** concept, edge-case, complexity, syntax, careless, misread. Forcing one makes patterns countable. You can see which category dominates and train it.

**Q:** What should the header comment of each solution file contain?
**A:** The problem name, the approach in one sentence, and the time and space complexity.
