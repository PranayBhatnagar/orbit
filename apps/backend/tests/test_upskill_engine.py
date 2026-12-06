"""Behavioural tests for XP, gates, reviews, mastery, assessments, plan recovery, achievements, career."""
from conftest import add_xp, topic_id
from services import upskill_core as K
from services import upskill_gamify as G

PASS_W1 = {"sections": {"dsa": 25, "recall": 16, "practical": 16, "reflection": 8},
           "feedback": "Solid week; recall of hashing was the weakest part.", "evidence": "https://github.com/me/dsa/commit/abc123"}
DSA = {"title": "Two Sum", "approach": "One pass with a hash map of seen values", "time_complexity": "O(n)",
       "space_complexity": "O(n)", "independent": True, "difficulty": "easy"}


def xp_total(api):
    return api.get("/upskill/xp").json()["total_xp"]


def log_block(api, **kw):
    body = {"category": "dsa", "minutes": 60, "learned": "Learned the two-pointer technique on sorted arrays"}
    body.update(kw)
    return api.post("/upskill/blocks", json=body)


# ───────────────────────── XP values & anti-exploit ─────────────────────────

def test_each_xp_activity_awards_the_documented_amount(started, sql):
    api = started
    assert log_block(api).json()["xp"]["xp"] == 10                                     # focused session
    assert api.post("/upskill/dsa", json=DSA).json()["xp"]["xp"] == 10                  # DSA solve
    assert api.post("/upskill/artifacts", json={"title": "CRUD API", "url": "https://github.com/me/crud"}).json()["xp"]["xp"] == 15
    t = topic_id(api, "Big-O notation; time and space complexity")
    assert api.post(f"/upskill/topics/{t}/explain", json={"text": "Big-O describes how cost grows with input size, ignoring constants.", "without_notes": True}).json()["xp"]["xp"] == 10
    case = api.get("/upskill/design-cases").json()[0]
    r = api.patch(f"/upskill/design-cases/{case['id']}", json={"status": "completed", "sections": {"requirements": "Shorten URLs, redirect fast", "architecture": "API + KV store + cache", "tradeoffs": "Base62 vs hash: collisions vs length"}})
    assert r.json()["xp"]["xp"] == 15                                                   # design exercise
    assert api.post("/upskill/milestones/1/accept", json={"url": "https://github.com/me/starter"}).json()["xp"]["xp"] == 50
    assert api.post("/upskill/mocks", json={"kind": "coding", "feedback": "Good communication, missed an edge case.", "improvements": "Test empty input first."}).json()["xp"]["xp"] == 30
    a = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 1}).json()
    r = api.post(f"/upskill/assessments/{a['id']}/submit", json=PASS_W1).json()
    assert r["result"]["xp"]["xp"] == 25 and r["result"]["status"] == "passed"           # weekly assessment passed
    assert xp_total(api) == 10 + 10 + 15 + 10 + 15 + 50 + 30 + 25


def test_duplicate_xp_is_prevented_everywhere(started):
    api = started
    assert api.post("/upskill/dsa", json=DSA).status_code == 200
    assert api.post("/upskill/dsa", json={**DSA, "title": "two sum"}).status_code == 409      # same problem, any casing
    art = {"title": "CRUD API", "url": "https://github.com/me/crud"}
    assert api.post("/upskill/artifacts", json=art).json()["xp"]["awarded"] is True
    assert api.post("/upskill/artifacts", json={**art, "title": "Renamed"}).json()["xp"]["awarded"] is False   # same evidence
    t = topic_id(api, "Big-O notation; time and space complexity")
    ex = {"text": "Big-O describes how cost grows with input size, ignoring constants.", "without_notes": True}
    assert api.post(f"/upskill/topics/{t}/explain", json=ex).json()["xp"]["awarded"] is True
    assert api.post(f"/upskill/topics/{t}/explain", json=ex).json()["xp"]["awarded"] is False
    assert api.post("/upskill/milestones/2/accept", json={"notes": "CRUD API with persistence and pagination works."}).json()["xp"]["awarded"]
    assert api.post("/upskill/milestones/2/accept", json={"notes": "Resubmitting the same milestone again."}).json()["xp"]["awarded"] is False
    assert log_block(api).json()["xp"]["awarded"] is True
    second = log_block(api).json()                                                           # same category, same day
    assert second["xp"]["awarded"] is False and "already" in second["xp"]["reason"]
    assert xp_total(api) == 10 + 15 + 10 + 50 + 10


def test_passive_activity_earns_nothing(started):
    api = started
    for path in ("/upskill/dashboard", "/upskill/curriculum", "/upskill/roadmap", "/upskill/days/1", "/upskill/gates",
                 "/upskill/achievements", "/upskill/reviews", "/upskill/topics/1"):
        assert api.get(path).status_code == 200
    assert api.post("/upskill/days/1/tasks/0", json={"done": True}).status_code == 200       # ticking a box
    assert api.patch("/upskill/topics/1", json={"status": "practicing", "confidence": 4}).status_code == 200
    assert api.post("/upskill/days/1/topics", json={"topic_id": 1}).status_code == 200
    assert xp_total(api) == 0
    assert log_block(api, minutes=5).json()["xp"]["awarded"] is False                        # too short
    assert log_block(api, learned="").json()["xp"]["awarded"] is False                       # nothing learned
    assert api.post("/upskill/dsa", json={**DSA, "independent": False}).json()["xp"]["awarded"] is False   # copied/assisted
    assert api.post("/upskill/artifacts", json={"title": "Thing", "notes": "short"}).status_code == 400    # no evidence
    t = topic_id(api, "Big-O notation; time and space complexity")
    assert api.post(f"/upskill/topics/{t}/explain", json={"text": "x" * 50, "without_notes": False}).status_code == 400
    assert xp_total(api) == 0


def test_assisted_solve_can_be_upgraded_once(started):
    api = started
    assert api.post("/upskill/dsa", json={**DSA, "independent": False}).json()["xp"]["awarded"] is False
    assert api.post("/upskill/dsa", json=DSA).json()["xp"]["awarded"] is True
    assert api.post("/upskill/dsa", json=DSA).status_code == 409
    assert xp_total(api) == 10


def test_daily_cap_limits_farming(started):
    api = started
    paid = 0
    for i in range(14):
        r = api.post("/upskill/dsa", json={**DSA, "title": f"Problem {i}"}).json()
        paid += r["xp"]["awarded"]
    assert paid == 10                       # default cap: 10 independent solves/day
    assert api.get("/upskill/dsa").json()["independent_count"] == 14   # all logged; only XP is capped


def test_xp_ledger_records_evidence_and_never_decreases(started):
    api = started
    api.post("/upskill/dsa", json=DSA)
    led = api.get("/upskill/xp").json()
    ev = led["items"][0]
    assert ev["activity"] == "dsa_solve" and "Two Sum" in ev["evidence"] and ev["xp"] == 10 and ev["ref_type"] == "dsa"
    before = xp_total(api)
    api.post("/upskill/dsa", json=DSA)                       # rejected repeat
    assert xp_total(api) >= before


# ───────────────────────── Levels, gates, no calendar unlocks ─────────────────────────

def test_level_requires_both_xp_and_gate(started, sql):
    api = started
    lv = api.get("/upskill/levels").json()
    assert lv["active_level"] == 0 and lv["rank"] == "Unranked"
    add_xp(sql, 50000)                                       # enormous XP, no gates
    lv = api.get("/upskill/levels").json()
    assert lv["active_level"] == 0
    assert lv["levels"][0]["state"] == "gate_pending"        # XP is there; the gate is pending
    dash = api.get("/upskill/dashboard").json()
    assert "gate is still pending" in dash["rank"]["pending_note"]


def test_calendar_progress_alone_never_unlocks_a_level(started, clock):
    api = started
    for n in range(1, 8):                                    # finish all of week 1 for real
        api.post("/upskill/blocks", json={"category": "dsa", "minutes": 120, "learned": f"Studied material for day {n}", "day_no": n})
        if n == 7:
            a = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 1}).json()
            api.post(f"/upskill/assessments/{a['id']}/submit", json=PASS_W1)
        assert api.post(f"/upskill/days/{n}/complete").status_code == 200
    clock.advance(200)                                       # …and let the calendar run on for 200 days
    lv = api.get("/upskill/levels").json()
    assert lv["active_level"] == 0                           # diagnostic never recorded → Initiate gate still open
    assert api.get("/upskill/dashboard").json()["challenge"]["weeks_done"] == 1


def test_gate_passed_but_xp_short_is_preserved_then_activates(started, sql):
    api = started
    # Level 1: goal set + diagnostic recorded
    a = api.post("/upskill/assessments/start", json={"kind": "diagnostic"}).json()
    api.post(f"/upskill/assessments/{a['id']}/submit", json={"feedback": "Baseline: arrays fine, graphs weak.", "evidence": "notes in repo/baseline.md"})
    assert api.get("/upskill/levels").json()["active_level"] == 1
    # force gate 2 passed with only 25 XP in the bank
    sql("UPDATE up_gates SET status='passed', passed_at='2026-01-06' WHERE level=2")
    lv = api.get("/upskill/levels").json()
    assert lv["active_level"] == 1 and lv["levels"][1]["state"] == "xp_pending"
    assert "activates at 150 XP" in api.get("/upskill/dashboard").json()["rank"]["pending_note"]
    add_xp(sql, 150)                                        # threshold reached → activates, gate was preserved
    lv = api.get("/upskill/levels").json()
    assert lv["active_level"] == 2 and lv["rank"] == "Apprentice"


def test_real_gate_path_level_2_needs_topics_quiz_evidence_and_assessment(started, sql):
    api = started
    a = api.post("/upskill/assessments/start", json={"kind": "diagnostic"}).json()
    api.post(f"/upskill/assessments/{a['id']}/submit", json={"feedback": "Baseline recorded honestly.", "evidence": "baseline.md"})
    g = lambda: next(x for x in api.get("/upskill/gates").json()["gates"] if x["level"] == 2)
    assert not g()["ready"]
    for title in ("Big-O notation; time and space complexity", "Array/list operations, traversal, indexing"):
        t = topic_id(api, title)
        api.post(f"/upskill/topics/{t}/evidence", json={"type": "solved_problem", "title": "Reverse an array in place", "url": "https://leetcode.com/problems/reverse-string"})
        api.patch(f"/upskill/topics/{t}", json={"status": "practicing"})
    assert api.post("/upskill/gates/2/evidence/complexity_explained", json={"notes": "x"}).status_code == 400   # needs substance
    assert api.post("/upskill/gates/2/evidence/complexity_explained", json={"notes": "Explained O(n) vs O(n^2) for my reverse/dedupe solutions."}).status_code == 200
    b = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 2}).json()
    api.post(f"/upskill/assessments/{b['id']}/submit", json=PASS_W1)
    assert not g()["ready"] and g()["requirements_met"] and not g()["assessment_passed"]       # still needs the gate assessment
    c = api.post("/upskill/assessments/start", json={"kind": "gate", "level": 2}).json()
    r = api.post(f"/upskill/assessments/{c['id']}/submit", json={"sections": {"dsa": 24, "recall": 15, "practical": 15, "design": 15, "reflection": 8},
                                                                  "feedback": "Gate attempt went well.", "evidence": "recording + repo link"}).json()
    assert r["result"]["status"] == "passed" and 2 in r["result"]["gates_passed"]
    lv = api.get("/upskill/levels").json()
    assert lv["levels"][1]["gate_passed"] and lv["active_level"] == 1      # XP is only 25 → still Level 1


def test_level_20_gate_uses_stricter_rules():
    rubric = __import__("services.upskill_content", fromlist=["x"]).load_content()["rubric"]
    ov = {"pass_total": 85, "pass_section_pct": 70, "track_min": 70}
    ok = {"dsa": 27, "recall": 17, "practical": 17, "design": 17, "reflection": 9}              # 87
    tracks = {str(i): 80 for i in range(1, 7)}
    app = list(ok)
    assert G.evaluate_scores(ok, app, rubric, ov, tracks)["passed"]
    assert not G.evaluate_scores({**ok, "dsa": 24, "recall": 17}, app, rubric, ov, tracks)["passed"]   # 84 < 85
    assert not G.evaluate_scores({**ok, "reflection": 6}, app, rubric, ov, tracks)["passed"]           # 60% section < 70
    assert not G.evaluate_scores(ok, app, rubric, ov, {**tracks, "3": 60})["passed"]                    # a track below 70


# ───────────────────────── Weekly assessments & remediation ─────────────────────────

def test_assessment_pass_fail_remediation_and_retake(started, clock):
    api = started
    xp0 = xp_total(api)
    a = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 5}).json()
    assert a["attempt_no"] == 1 and all(s["applicable"] for s in a["tasks"]) and len(a["tasks"]) == 5
    # 82/100 overall BUT recall section at 10% (<40%) → must fail
    bad = {"sections": {"dsa": 30, "recall": 2, "practical": 20, "design": 20, "reflection": 10}, "feedback": "Recall was very weak.", "evidence": "notes in repo/week5.md"}
    r = api.post(f"/upskill/assessments/{a['id']}/submit", json=bad).json()
    assert r["result"]["total"] == 82 and r["result"]["passed"] is False and r["status"] == "needs_remediation"
    assert any("Concept recall" in x for x in r["result"]["reasons"])
    assert r["result"]["retake_date"] == K.add_days(clock.s, 2)
    assert len(r["remediation"]) == 1 and "Concept recall" in r["remediation"][0]["title"]
    assert xp_total(api) == xp0                                       # no XP awarded, none deducted
    assert api.post(f"/upskill/assessments/{a['id']}/submit", json=bad).status_code == 409   # can't resubmit an attempt
    # remediation shows up and can be closed with a real resolution
    rem = api.get("/upskill/remediation").json()
    assert len(rem) == 1 and api.post(f"/upskill/remediation/{rem[0]['id']}/complete", json={"resolution": "ok"}).status_code == 400
    assert api.post(f"/upskill/remediation/{rem[0]['id']}/complete", json={"resolution": "Re-explained 3 concepts aloud and recorded it."}).status_code == 200
    # retake: a fresh attempt with a variant prompt, then pass
    b = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 5}).json()
    assert b["attempt_no"] == 2 and "Retake #1" in b["tasks"][0]["prompts"][0]
    good = {"sections": {"dsa": 24, "recall": 15, "practical": 16, "design": 15, "reflection": 8}, "feedback": "Better this time around.", "evidence": "link to solutions"}
    r2 = api.post(f"/upskill/assessments/{b['id']}/submit", json=good).json()
    assert r2["result"]["passed"] and r2["result"]["xp"]["xp"] == 25 and xp_total(api) == xp0 + 25
    assert len(api.get("/upskill/assessments?kind=weekly").json()) == 2          # attempt history
    assert api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 5}).status_code == 409   # one award per week
    wk = {w["week"]: w for w in api.get("/upskill/assessments/weekly").json()}[5]
    assert wk["status"] == "passed" and wk["attempts"] == 2 and wk["best"] == 82.0   # best total across attempts


def test_pass_needs_75_overall_and_evidence_and_valid_scores(started):
    api = started
    a = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 8}).json()
    r = api.post(f"/upskill/assessments/{a['id']}/submit", json={"sections": {"dsa": 22, "recall": 15, "practical": 15, "design": 15, "reflection": 7}, "feedback": "Close but not there yet.", "evidence": "n/a n/a n/a"}).json()
    assert r["result"]["total"] == 74 and not r["result"]["passed"]                   # 74 < 75
    b = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 8}).json()
    assert api.post(f"/upskill/assessments/{b['id']}/submit", json={"sections": {"dsa": 31, "recall": 15, "practical": 15, "design": 15, "reflection": 7}, "feedback": "x" * 12, "evidence": "y" * 12}).status_code == 400
    assert api.post(f"/upskill/assessments/{b['id']}/submit", json={"sections": {"dsa": 25, "recall": 15, "practical": 15, "design": 15, "reflection": 7}, "feedback": "", "evidence": "y" * 12}).status_code == 400


def test_early_weeks_are_lighter_and_later_weeks_cumulative(started):
    api = started
    w1 = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 1}).json()
    assert [s["key"] for s in w1["tasks"] if not s["applicable"]] == ["design"]       # lighter early on
    assert "design" not in w1["applicable"]
    assert [G.cumulative_weeks(n) for n in (1, 2, 8, 16, 24, 30)] == [[], [1], [3, 5], [4, 8, 12], [5, 10, 14, 19], [6, 12, 18, 24]]
    w30 = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 30}).json()
    dsa_prompts = " ".join(next(s for s in w30["tasks"] if s["key"] == "dsa")["prompts"])
    assert "Week 6" in dsa_prompts and "Week 24" in dsa_prompts                        # cumulative revisits


# ───────────────────────── Spaced repetition & mastery ─────────────────────────

def learn(api, title):
    t = topic_id(api, title)
    api.post(f"/upskill/topics/{t}/evidence", json={"type": "solved_problem", "title": "Solved it", "url": "https://example.com/solution"})
    return t


def review(api, t, outcome="success", method="recall"):
    return api.post(f"/upskill/topics/{t}/review", json={"outcome": outcome, "method": method, "notes": "Recalled the core idea without notes."})


def test_review_intervals_1_3_7_14_30(started, clock):
    api = started
    t = learn(api, "Binary search and search invariants")
    topic = lambda: api.get(f"/upskill/topics/{t}").json()
    assert topic()["next_review_date"] == K.add_days(clock.s, 1)
    assert review(api, t).status_code == 409                                    # not due yet
    expected = [3, 7, 14, 30, 30, 30]
    for step in expected:
        clock.set(topic()["next_review_date"])
        r = review(api, t).json()
        assert r["next_review_date"] == K.add_days(clock.s, step), (step, r)
    assert topic()["review_cycles"] >= 1 and topic()["review_stage"] == 4


def test_failed_review_goes_earlier_and_creates_remediation(started, clock):
    api = started
    t = learn(api, "Merge sort, quicksort, heapsort")
    clock.advance(1); review(api, t)                                            # stage 0 → 1 (due +3)
    clock.advance(3); review(api, t)                                            # stage 1 → 2 (due +7)
    clock.advance(7)
    r = review(api, t, outcome="fail").json()
    assert r["stage_before"] == 2 and r["stage_after"] == 1                     # shorter interval
    assert r["next_review_date"] == K.add_days(clock.s, 1) and r["remediation_id"]   # earlier review + remediation
    rem = api.get("/upskill/remediation").json()
    assert any(x["topic_id"] == t and x["source"] == "review" for x in rem)


def test_review_must_be_active_recall_and_snooze_needs_reason(started, clock):
    api = started
    t = learn(api, "Linear search")
    clock.advance(1)
    assert api.post(f"/upskill/topics/{t}/review", json={"outcome": "success", "method": "reread", "notes": "just reread the notes"}).status_code == 400
    assert api.post(f"/upskill/topics/{t}/review", json={"outcome": "success", "method": "recall", "notes": "ok"}).status_code == 400
    assert api.post(f"/upskill/topics/{t}/snooze", json={"days": 2, "reason": ""}).status_code == 400
    r = api.post(f"/upskill/topics/{t}/snooze", json={"days": 2, "reason": "travelling"}).json()
    assert r["next_review_date"] == K.add_days(clock.s, 2)
    assert any(x["outcome"] == "snoozed" and x["reason"] == "travelling" for x in api.get(f"/upskill/topics/{t}").json()["reviews"])


def test_due_reviews_appear_in_daily_plan_and_dashboard(started, clock):
    api = started
    t = learn(api, "Linear search")
    clock.advance(1)
    day = api.get("/upskill/days/2").json()
    assert [r["id"] for r in day["reviews_due"]] == [t] and day["reviews_due_total"] == 1
    assert api.get("/upskill/dashboard").json()["reviews"]["due_count"] == 1
    assert api.get(f"/upskill/topics/{t}").json()["status"] == "in_progress"      # in_progress topics aren't 'review_due'
    api.patch(f"/upskill/topics/{t}", json={"status": "practicing"})
    assert api.get(f"/upskill/topics/{t}").json()["status"] == "review_due"


def test_completing_a_topic_never_auto_masters(started, clock):
    api = started
    t = topic_id(api, "Reverse list (iterative and recursive)")
    assert api.patch(f"/upskill/topics/{t}", json={"status": "mastered"}).status_code == 409
    assert api.patch(f"/upskill/topics/{t}", json={"status": "practicing"}).status_code == 200
    assert api.get(f"/upskill/topics/{t}").json()["status"] == "practicing"
    assert api.post(f"/upskill/topics/{t}/master").status_code == 409


def test_mastery_needs_all_five_criteria_including_a_later_review(started, clock):
    api = started
    t = topic_id(api, "Prefix sums and suffix sums")
    ev = lambda **k: api.post(f"/upskill/topics/{t}/evidence", json=k)
    ev(type="oral_explanation", title="Explained prefix sums", notes="Prefix sums precompute running totals so range queries are O(1).")
    ev(type="solved_problem", title="Range Sum Query", url="https://leetcode.com/problems/range-sum-query-immutable")
    ev(type="note", title="Edge cases", notes="Empty array, single element, off-by-one at the boundaries.", criteria=[3])
    ev(type="project_artifact", title="Used in dashboard stats", url="https://github.com/me/orbit/pull/1")
    m = api.get(f"/upskill/topics/{t}").json()["mastery"]
    assert m["missing"] == [5] and not m["can_master"]                          # all evidence in, no later review yet
    assert api.post(f"/upskill/topics/{t}/master").status_code == 409
    clock.advance(1); r1 = review(api, t).json()                                 # first review ≠ "later" review
    assert not r1["became_mastered"] and api.get(f"/upskill/topics/{t}").json()["status"] == "practicing"
    clock.advance(3); r2 = review(api, t, method="resolve").json()               # a LATER review passes
    assert r2["became_mastered"]
    full = api.get(f"/upskill/topics/{t}").json()
    assert full["base_status"] == "mastered" and full["mastered_at"]
    # a failed review drops it back to practicing (and evidence stays)
    clock.set(full["next_review_date"]); review(api, t, outcome="fail")
    assert api.get(f"/upskill/topics/{t}").json()["base_status"] == "practicing"


# ───────────────────────── Daily plan, reschedule, recovery ─────────────────────────

def test_complete_day_requires_real_work(started):
    api = started
    assert api.post("/upskill/days/1/complete").status_code == 409                       # nothing logged
    assert api.post("/upskill/days/1/complete", json={"partial": True}).status_code == 409
    api.post("/upskill/blocks", json={"category": "dsa", "minutes": 60, "learned": "Big-O intuition and loops", "day_no": 1})
    r = api.post("/upskill/days/1/complete")
    assert r.status_code == 409 and "60/90" in r.json()["detail"]                       # 50% of 180
    assert api.post("/upskill/days/1/complete", json={"partial": True}).json()["status"] == "partial"
    api.post("/upskill/days/1/reopen")
    api.post("/upskill/blocks", json={"category": "ai", "minutes": 40, "learned": "LLM tokens and context windows", "day_no": 1})
    assert api.post("/upskill/days/1/complete").json()["status"] == "completed"


def test_day7_needs_assessment_attempt(started):
    api = started
    api.post("/upskill/blocks", json={"category": "assessment", "minutes": 150, "learned": "Worked the weekly assessment tasks", "day_no": 7})
    r = api.post("/upskill/days/7/complete")
    assert r.status_code == 409 and "assessment" in r.json()["detail"]
    a = api.post("/upskill/assessments/start", json={"kind": "weekly", "week": 1}).json()
    api.post(f"/upskill/assessments/{a['id']}/submit", json={**PASS_W1, "sections": {"dsa": 5, "recall": 2, "practical": 2, "reflection": 1}})
    assert api.post("/upskill/days/7/complete").status_code == 200       # attempted (even if it needs remediation)


def test_reschedule_preserves_original_plan_and_logs_moves(started, clock):
    api = started
    before = api.get("/upskill/days/3").json()
    assert api.post("/upskill/days/3/reschedule", json={"to_date": "2026-02-01", "reason": ""}).status_code == 400
    r = api.post("/upskill/days/3/reschedule", json={"to_date": "2026-02-01", "reason": "Travel that week", "kind": "defer"})
    assert r.status_code == 200
    after = api.get("/upskill/days/3").json()
    assert after["plan_text"] == before["plan_text"] and after["tasks"] == before["tasks"]       # assignment untouched
    assert after["original_date"] == before["scheduled_date"] and after["scheduled_date"] == "2026-02-01"
    assert after["moved"] and after["move_count"] == 1
    assert after["reschedules"][0]["reason"] == "Travel that week" and after["reschedules"][0]["kind"] == "defer"
    assert api.post("/upskill/days/3/reschedule", json={"to_date": "2026-01-01", "reason": "past", "kind": "defer"}).status_code == 400


def test_recovery_shifts_plan_one_day_per_date_without_pileup(started, clock):
    api = started
    clock.advance(5)                                            # days 1-5 missed
    plan = api.get("/upskill/recovery").json()
    assert plan["missed"] == 5 and plan["moves"][0] == {"day_no": 1, "from": "2026-01-05", "to": clock.s}
    assert api.post("/upskill/recover", json={"reason": ""}).status_code == 400
    r = api.post("/upskill/recover", json={"reason": "Was ill for five days"}).json()
    assert r["moved"] == 210
    days = [api.get(f"/upskill/days/{n}").json() for n in (1, 2, 3, 210)]
    assert [d["scheduled_date"] for d in days[:3]] == [K.add_days(clock.s, i) for i in range(3)]
    assert len({d["scheduled_date"] for d in days}) == 4          # no two days share a date
    assert days[0]["original_date"] == "2026-01-05"               # original schedule preserved
    assert api.get("/upskill/dashboard").json()["outstanding"]["backlog"] == []
    assert api.post("/upskill/recover", json={"reason": "again"}).status_code == 409   # nothing left to recover
    assert api.get("/upskill/days/1").json()["reschedules"][0]["kind"] == "recover"


def test_study_blocks_default_template_and_customisation(started):
    api = started
    day = api.get("/upskill/days/1").json()
    assert day["planned_minutes"] == {"dsa": 60, "design_cs": 40, "ai": 40, "practical": 30, "revision": 10} and day["planned_total"] == 180
    assert api.get("/upskill/days/7").json()["planned_total"] == 180
    assert api.patch("/upskill/settings", json={"study_minutes": {"dsa": 90}}).json()["study_minutes"]["dsa"] == 90
    assert api.patch("/upskill/settings", json={"study_minutes": {"dsa": 9000}}).status_code == 400
    assert api.get("/upskill/days/1").json()["planned_total"] == 210
    assert api.get("/upskill/roadmap").json()["weeks"][0]["days"][0]["plan_text"] == day["plan_text"]   # plan itself unchanged
    api.post("/upskill/settings/reset")
    assert api.get("/upskill/days/1").json()["planned_total"] == 180


def test_xp_thresholds_configurable_and_validated(started):
    api = started
    bad = [0, 100] + [50] * 18
    assert api.patch("/upskill/settings", json={"rank_thresholds": bad}).status_code == 400          # decreasing
    assert api.patch("/upskill/settings", json={"rank_thresholds": [5] + [10] * 19}).status_code == 400   # must start at 0
    new = [0] + [i * 100 for i in range(1, 20)]
    assert api.patch("/upskill/settings", json={"rank_thresholds": new}).json()["rank_thresholds"] == new


def test_linked_topics_are_suggested_not_auto_linked(started):
    api = started
    day = api.get("/upskill/days/9").json()                      # Day 9: prefix and suffix sums; SQL joins …
    assert day["linked_topics"] == []
    assert any("Prefix sums" in s["title"] for s in day["suggested_topics"])
    t = next(s["id"] for s in day["suggested_topics"] if "Prefix sums" in s["title"])
    api.post("/upskill/days/9/topics", json={"topic_id": t})
    d2 = api.get("/upskill/days/9").json()
    assert [l["id"] for l in d2["linked_topics"]] == [t] and t not in [s["id"] for s in d2["suggested_topics"]]


# ───────────────────────── Streaks ─────────────────────────

def test_streak_rules_rest_day_bridge_and_no_shaming():
    from datetime import date
    d = lambda n: f"2026-01-{n:02d}"
    q = {d(1), d(2), d(3), d(5), d(6)}
    s = K.compute_streaks(q, {d(4)}, date(2026, 1, 6))                    # rest day on the 4th bridges the gap
    assert s["current"] == 5 and s["best"] == 5
    s = K.compute_streaks(q, set(), date(2026, 1, 6))                     # no rest day → run broke, restarted
    assert s["current"] == 2 and s["best"] == 3
    s = K.compute_streaks({d(1), d(2)}, set(), date(2026, 1, 3))          # today not studied yet → streak still alive
    assert s["current"] == 2 and not s["today_counted"]
    s = K.compute_streaks({d(1), d(2)}, set(), date(2026, 1, 9))          # long gap: current resets, best is kept
    assert s["current"] == 0 and s["best"] == 2


def test_rest_day_limit_and_streak_badges(started, clock):
    api = started
    for i in range(7):
        api.post("/upskill/blocks", json={"category": "dsa", "minutes": 60, "learned": f"Studied on day {i+1} of the run"})
        clock.advance(1)
    st = api.get("/upskill/dashboard").json()["streak"]
    assert st["current"] == 7 and st["best"] == 7
    keys = {a["key"] for a in api.get("/upskill/achievements").json()["items"] if a["unlocked"]}
    assert "streak_7" in keys and "streak_30" not in keys
    assert api.post("/upskill/rest-days", json={"reason": "recovery"}).status_code == 200
    assert api.post("/upskill/rest-days", json={"date": K.add_days(clock.s, 2), "reason": "second"}).status_code == 409


# ───────────────────────── Achievements ─────────────────────────

def test_dsa_solve_badges_unlock_at_exact_thresholds(started):
    api = started
    api.patch("/upskill/settings", json={"daily_caps": {"dsa_solve": 50}})
    unlocked = lambda: {a["key"] for a in api.get("/upskill/achievements").json()["items"] if a["unlocked"]}
    for i in range(9):
        api.post("/upskill/dsa", json={**DSA, "title": f"P{i}"})
    assert "dsa_10" not in unlocked()
    api.post("/upskill/dsa", json={**DSA, "title": "P9"})
    assert "dsa_10" in unlocked() and "dsa_25" not in unlocked()
    ach = {a["key"]: a for a in api.get("/upskill/achievements").json()["items"]}
    assert ach["dsa_25"]["progress"] == {"have": 10, "need": 25}


def test_artifact_tag_and_milestone_unlock_build_ai_badges(started):
    api = started
    unlocked = lambda: {a["key"] for a in api.get("/upskill/achievements").json()["items"] if a["unlocked"]}
    api.post("/upskill/artifacts", json={"title": "Doc Q&A", "url": "https://github.com/me/rag", "tag": "rag"})
    assert "ai_rag" in unlocked() and "ai_agent" not in unlocked()
    api.post("/upskill/milestones/7/accept", json={"notes": "Tool-calling workflow with logs and safety review."})
    assert "ai_agent" in unlocked()
    assert api.post("/upskill/artifacts", json={"title": "x", "url": "https://x.io", "tag": "bogus"}).status_code == 400


# ───────────────────────── Projects & interview prep ─────────────────────────

def test_design_case_rules(started):
    api = started
    cases = {c["slug"]: c for c in api.get("/upskill/design-cases").json()}
    url = cases["url-shortener"]
    assert api.patch(f"/upskill/design-cases/{url['id']}", json={"status": "completed"}).status_code == 409        # no content
    ok = {"sections": {"requirements": "Shorten, redirect, analytics, 100M urls", "architecture": "API gateway, KV store, cache", "tradeoffs": "Hash vs counter ids: collisions vs coordination"}}
    assert api.patch(f"/upskill/design-cases/{url['id']}", json={**ok, "status": "defended"}).status_code == 409   # defence notes needed
    r = api.patch(f"/upskill/design-cases/{url['id']}", json={**ok, "status": "defended", "feedback": "Challenged on collisions; answered with counter+base62 and key ranges."})
    assert r.status_code == 200 and r.json()["xp"]["awarded"]
    assert api.patch(f"/upskill/design-cases/{url['id']}", json={"status": "in_progress"}).status_code == 409        # never rolled back
    assert "design_first" in {a["key"] for a in api.get("/upskill/achievements").json()["items"] if a["unlocked"]}


def test_star_stories_ready_only_with_all_four_parts(started):
    api = started
    s = api.get("/upskill/stories").json()[0]
    part = "x" * 25
    r = api.patch(f"/upskill/stories/{s['id']}", json={"situation": part, "task": part, "action": part}).json()
    assert r["ready"] is False
    assert api.patch(f"/upskill/stories/{s['id']}", json={"result": part}).json()["ready"] is True


def test_mock_interview_needs_feedback_and_full_loop_needs_score(started):
    api = started
    assert api.post("/upskill/mocks", json={"kind": "coding", "feedback": "", "improvements": ""}).status_code == 400
    assert api.post("/upskill/mocks", json={"kind": "full_loop", "feedback": "Detailed feedback from the panel.", "improvements": "Slow down on trade-offs."}).status_code == 400
    assert api.post("/upskill/mocks", json={"kind": "full_loop", "score": 82, "feedback": "Detailed feedback from the panel.", "improvements": "Slow down on trade-offs."}).status_code == 200
    m = api.get("/upskill/mocks").json()
    assert m["count"] == 1 and m["avg_score"] == 82
    assert "career_first_mock" in {a["key"] for a in api.get("/upskill/achievements").json()["items"] if a["unlocked"]}


def test_capstone_items_need_evidence_and_all_16_for_acceptance(started):
    api = started
    assert api.patch("/upskill/capstone/items/1", json={"done": True}).status_code == 409
    for i in range(1, 17):
        assert api.patch(f"/upskill/capstone/items/{i}", json={"done": True, "notes": f"Evidence for item {i} in docs/"}).status_code == 200
        cap = api.get("/upskill/capstone").json()
        assert cap["accepted"] == (i == 16)


def test_project_deep_dive_polished_needs_every_item_and_rehearsal(started):
    api = started
    pid = api.post("/upskill/projects", json={"name": "Orbit", "kind": "primary", "is_ai": False}).json()["id"]
    p = api.get("/upskill/projects").json()[0]
    assert p["total"] == 11 + 9 + 6 and p["filled"] == 0 and not p["polished"]         # modules 1, 2, 4
    api.patch(f"/upskill/projects/{pid}", json={"is_ai": True})
    assert api.get("/upskill/projects").json()[0]["total"] == 11 + 9 + 11 + 6          # + AI module
    api.patch(f"/upskill/projects/{pid}", json={"sections": {i["key"]: "A concrete, specific answer " * 2 for i in p["items"]}})
    assert not api.get("/upskill/projects").json()[0]["polished"]                      # AI items still missing
    full = api.get("/upskill/projects").json()[0]
    api.patch(f"/upskill/projects/{pid}", json={"sections": {i["key"]: "A concrete, specific answer " * 2 for i in full["items"]}, "rehearsed": True})
    assert api.get("/upskill/projects").json()[0]["polished"]


def test_milestone_needs_evidence(started):
    api = started
    assert api.post("/upskill/milestones/3/accept", json={"notes": "done"}).status_code == 400
    assert api.post("/upskill/milestones/3/accept", json={"url": "https://github.com/me/semantic-search"}).status_code == 200
    ms = {m["week"]: m for m in api.get("/upskill/milestones").json()}
    assert ms[3]["status"] == "accepted" and ms[4]["status"] == "pending" and len(ms) == 30


def test_weekly_reflection_roundtrip(started):
    api = started
    assert api.put("/upskill/reflections/1", json={"answers": {"0": "Hash maps", "9": "Finish graphs"}}).json()["saved"] == 2
    assert api.get("/upskill/reflections/1").json()["answers"] == {"0": "Hash maps", "9": "Finish graphs"}
    assert api.put("/upskill/reflections/1", json={"answers": {"99": "bad"}}).status_code == 400


def test_dashboard_has_every_required_section(started):
    d = started.get("/upskill/dashboard").json()
    for k in ("challenge", "rank", "today", "week", "tracks", "reviews", "streak", "achievements", "outstanding", "milestone", "weekly_assessment"):
        assert k in d
    assert len(d["tracks"]) == 6 and d["rank"]["next"]["rank"] == "Initiate"
    assert d["today"]["planned_total"] == 180 and d["milestone"]["deliverable"] == "baseline and starter repository"
    assert d["week"]["target_rank"] == "Initiate" and d["rank"]["xp_today"] == 0


# ───────────────────────── Existing-feature integration ─────────────────────────

def test_next_best_action_surfaces_due_reviews_only_after_start(api, db_path, clock, monkeypatch):
    import asyncio
    from services import nba_service
    monkeypatch.setattr(nba_service, "DB_PATH", db_path)          # never read the real notifi.db in tests
    assert asyncio.run(nba_service._upskill_suggestions("office")) == []           # challenge not started → silent
    api.post("/upskill/start", json={"goal": "Become a strong AI/backend engineer"})
    t = topic_id(api, "Linear search")
    api.post(f"/upskill/topics/{t}/evidence", json={"type": "note", "title": "Practised", "notes": "Wrote linear search in Python."})
    sug = asyncio.run(nba_service._upskill_suggestions("home"))
    assert any(s["type"] == "upskill" and "1 spaced review" in s["title"] for s in sug)
    assert max(s["score"] for s in asyncio.run(nba_service._upskill_suggestions("home"))) > \
           max(s["score"] for s in asyncio.run(nba_service._upskill_suggestions("office")))      # Home weights growth higher
