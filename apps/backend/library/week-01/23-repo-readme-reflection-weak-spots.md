---
id: w01-readme-reflection-weak-spots
title: Clean repo, README, weekly reflection and weak spots
week: 1
days: [6]
covers: ["6.2", "6.3"]
topics: ["Useful technical documentation", "Pattern-based revision; maintain mistakes log"]
minutes: 45
summary: Turn a week of scattered work into something reviewable. A tidy repo, a README a stranger can follow, an honest reflection, and a ranked list of weak spots.
---

## Why this matters
Work nobody can find or run might as well not exist. A short README and a tidy repo make your Week 1 deliverable ("baseline and starter repository") real, and the habit scales: your Week 28 capstone will be judged mostly on how clearly it explains and proves itself. The reflection and weak-spot list are how *you* decide what Week 2 should emphasise.

## Core ideas
**A README answers five questions in under a minute**
1. **What is this?** One sentence.
2. **How do I run it?** Exact commands, copy-pasteable.
3. **How do I test it?** The test command.
4. **What's in it?** A short index (pattern → problems).
5. **What did I learn / what's next?** Honest notes beat marketing.

**Repo hygiene checklist:** `.gitignore` in place; no secrets; one problem per file with a header comment (approach, time, space); consistent names (`snake_case.py`); asserts or tests for each solution; small, descriptive commits; a `mistakes.md` that is current.

**The weekly reflection** (Orbit has a template under *Today → Weekly reflection* on Day 7): what can I now explain without notes; which pattern did I solve independently; where did I need hints; what did I build; what is fuzzy; which mistake will I revisit; which reviews are due; what were my scores; did I pass the gate; what is next week's priority.

**Finding weak spots from data, not feelings.**
1. Tally the root-cause column of `mistakes.md`: the largest bucket is your first target.
2. List topics where you logged *assisted* solves or low confidence.
3. Note anything you couldn't explain without notes.
4. Rank by (how often it appears in coming weeks) × (how weak you are).
5. Turn the top three into concrete actions with dates: a topic to re-study, a problem to redo from scratch, a concept to explain aloud. And set confidence/next-review in Orbit's Curriculum.

## Worked examples
Check a README against the required headings, and tally mistakes to find the top weak spot:

```python
REQUIRED = ["# ", "## What it is", "## How to run", "## Tests", "## Index"]

def readme_gaps(text):
    return [h for h in REQUIRED if h not in text]

good = """# DSA Practice
## What it is
Solutions and notes for the 30-week challenge.
## How to run
python -m pytest
## Tests
python -m pytest -q
## Index
- hashing: two_sum.py
"""
assert readme_gaps(good) == []
assert readme_gaps("# Only a title") == ["## What it is", "## How to run", "## Tests", "## Index"]

from collections import Counter

mistakes = [
    ("Two Sum", "edge-case"), ("Valid Anagram", "concept"), ("Move Zeroes", "edge-case"),
    ("Valid Palindrome", "misread"), ("Contains Duplicate", "edge-case"),
]
by_cause = Counter(cause for _, cause in mistakes)
assert by_cause.most_common(1) == [("edge-case", 3)]       # train edge-case thinking first
weak_spots = [cause for cause, _ in by_cause.most_common(3)]
assert weak_spots == ["edge-case", "concept", "misread"]
```

A README skeleton you can paste (shown for reference):

```markdown norun
# DSA Practice
Solutions and notes for the Orbit Upskill Challenge.

## What it is
One file per problem; each starts with approach + time/space complexity.

## How to run
python -m venv .venv && source .venv/bin/activate && pip install pytest

## Tests
python -m pytest -q

## Index
- Hashing: two_sum.py, valid_anagram.py
- Arrays: move_zeroes.py, contains_duplicate.py
```

## Edge cases and common mistakes
- **README that only says what, not how.** If the commands don't work from a clean clone, it's broken.
- **Reflection as a diary.** Answer the template questions concretely, with names of problems and concepts.
- **Weak spots chosen by mood.** Use the mistake tally and the assisted-solve list.
- **A weak-spot list with no dates.** Without a date and an action it won't happen.
- **Committing stale instructions.** Re-run your README commands once on a fresh clone.

## Practice
- Write the README for your DSA repo using the five questions; clone it into a temp folder and follow it literally.
- Complete the weekly reflection in Orbit (Today → Day 6 or 7 → Weekly reflection).
- Tally your `mistakes.md` by root cause; write the top three weak spots, each with: action, date, and how you'll know it's fixed.
- For each weak spot, set the matching Curriculum topic's confidence honestly in Orbit.

## Recall check
**Q:** What five questions should a README answer?
**A:** What it is, how to run it, how to test it, what's in it, and what you learned / what's next.

**Q:** How do you pick weak spots objectively?
**A:** Tally root causes in the mistake log, list assisted solves and low-confidence topics, then rank by how often they'll matter times how weak you are.

**Q:** Why verify the README on a fresh clone?
**A:** Because commands that only work on your machine mean the instructions are incomplete.
