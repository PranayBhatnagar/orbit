---
id: w01-weekly-assessment-review
title: Day 7 guide: assessment, review, evidence, remediation and planning
week: 1
days: [7]
covers: ["7.0", "7.1", "7.2", "7.3", "7.4"]
topics: ["Timed solving practice and redo incorrect problems", "Pattern-based revision; maintain mistakes log"]
minutes: 60
summary: Exactly how to run the weekly assessment, score it honestly against the rubric, close the loop on mistakes and reviews, and plan Week 2.
---

## Why this matters
Day 7 is where learning gets verified. The assessment is not a ritual. It is the only place the plan checks whether you can do the work *without help*, and it feeds the Level 2 gate. Treating it honestly (and treating a miss as information, not punishment) is the whole game.

## Core ideas
**The rubric (100 points).** Week 1 is a *lighter* assessment: system design is **not applicable yet**, so the score is rescaled over the other four sections (80 points).

| Section | Max | What earns the points |
|---|---|---|
| DSA / problem solving | 30 | correctness, edge cases, complexity, independence |
| Concept recall / explanation | 20 | clear, accurate, **without notes** |
| Practical implementation | 20 | working artifact, tests, quality |
| System design / architecture | 20 | *(from Week 4)* requirements, model, trade-offs, failure cases |
| Reflection / revision discipline | 10 | mistake log, recall, next actions |

**Pass rule:** total ≥ **75%** *and* every applicable section ≥ **40%**. One very weak section fails you even with a high total. By design.

**The Day 7 sequence** (maps to the 5 tasks on your plan)
1. **Assessment using the weekly rubric**. Assessments → Week 1 → *Start*. Do the tasks cold, in one sitting, no notes. Time-box it (about 60–75 min).
2. **Review this week's mistakes and spaced-repetition due items**. Redo each mistake-log problem; clear the Reviews queue (active recall, not rereading).
3. **Record score and evidence**. Score yourself section by section, honestly; paste links/notes as evidence; write honest feedback.
4. **Create remediation tasks**: Orbit does this automatically for weak sections if you don't pass; add your own for anything fuzzy.
5. **Plan the next week**. Week 2 is: hash maps/sets and frequency tables, prefix sums, two pointers, Python iterators/generators, SQL joins, REST pagination/validation, embeddings. Decide realistic calendar slots now.

**If you don't pass:** nothing is deducted. You get remediation items and a retake date (2 days later by default) with fresh problems. Close the remediation with real evidence, then retake.

**If you pass:** +25 XP (once per week) and your score becomes part of your history. Passing the weekly quiz is one *requirement* of later gates. It never unlocks a level by itself.

## Worked example
The scoring rule, implemented from scratch so you can predict your result before you submit:

```python
RUBRIC = {"dsa": 30, "recall": 20, "practical": 20, "design": 20, "reflection": 10}

def score_assessment(scores, applicable):
    """scores: points per section. Returns (total_out_of_100, passed)."""
    earned = sum(scores[s] for s in applicable)
    possible = sum(RUBRIC[s] for s in applicable)
    total = round(earned / possible * 100, 1)
    sections_ok = all(scores[s] / RUBRIC[s] >= 0.40 for s in applicable)
    return total, (total >= 75 and sections_ok)

week1 = ["dsa", "recall", "practical", "reflection"]          # design is not applicable yet

assert score_assessment({"dsa": 25, "recall": 16, "practical": 16, "reflection": 8}, week1) == (81.2, True)
assert score_assessment({"dsa": 30, "recall": 2, "practical": 20, "reflection": 10}, week1) == (77.5, False)   # recall at 10% fails the section minimum
assert score_assessment({"dsa": 22, "recall": 14, "practical": 14, "reflection": 7}, week1) == (71.2, False)   # under 75 overall
assert score_assessment({"dsa": 24, "recall": 16, "practical": 16, "reflection": 8}, week1) == (80.0, True)

def next_review_days(stage):
    """Spaced-review intervals used by Orbit: success moves you one stage later."""
    intervals = [1, 3, 7, 14, 30]
    return intervals[min(stage, len(intervals) - 1)]
assert [next_review_days(s) for s in range(6)] == [1, 3, 7, 14, 30, 30]
```

## Edge cases and common mistakes
- **Peeking during the assessment.** It only hurts you. The gate and every later week assume a true score.
- **Scoring generously.** If you couldn't explain it without notes, recall is not full marks.
- **Treating a fail as a setback.** It produces a precise to-do list and a fresh retake; that is the system working.
- **Skipping the review queue** on Day 7. Spaced repetition is what makes Week 1 stick by Week 5.
- **Not planning Week 2 on Day 7.** A plan without calendar slots is a wish.
- **Rounding up the total.** The pass line is exact: 74.9 is not 75.

## Practice
- Before starting, write your predicted score per section; compare with the real one afterwards (calibration is a skill).
- Run `score_assessment` on your honest numbers to confirm the result Orbit will show.
- Clear every review due in Orbit's Reviews tab using *recall* or *explain* methods and write a real note each time.
- Add two remediation tasks of your own (a concept to re-learn, a problem to redo) with dates, then block Week 2's study slots in your calendar.

## Recall check
**Q:** What is the pass condition for a weekly assessment?
**A:** At least 75 out of 100 overall and at least 40% in every applicable section.

**Q:** Why is the system-design section excluded from the Week 1 score?
**A:** It isn't applicable yet (it starts in Week 4); the total is rescaled across the applicable sections.

**Q:** What happens if you don't pass?
**A:** Nothing is deducted; remediation tasks are created and a retake is scheduled with fresh problems.

**Q:** What is the order of the Day 7 tasks?
**A:** Assessment → review mistakes and due reviews → record score and evidence → create remediation → plan next week.
