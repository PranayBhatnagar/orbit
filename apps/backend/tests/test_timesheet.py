"""Easy Timesheet: host detection, date presets, which commits count as 'mine', and how work is spread across
working days (leaves and weekends excluded)."""
import subprocess
from datetime import date

import pytest

from services import timesheet_service as T


@pytest.mark.parametrize("url,key", [
    ("https://dev.azure.com/Org/Proj/_git/repo", "azure"),
    ("https://github.com/a/b.git", "github"),
    ("git@gitlab.com:a/b.git", "gitlab"),
    ("https://bitbucket.org/a/b", "bitbucket"),
    ("https://git.example.org/a/b", "other"),
    ("", "none"),
])
def test_remote_hosts_are_classified(url, key):
    assert T.classify_remote(url)[0] == key


def test_presets():
    wed = date(2026, 12, 9)
    assert T.preset_range("this_week", wed) == (date(2026, 12, 7), wed)
    assert T.preset_range("last_week", wed) == (date(2026, 11, 30), date(2026, 12, 6))
    assert T.preset_range("this_month", wed) == (date(2026, 12, 1), wed)
    assert T.preset_range("last_month", wed) == (date(2026, 11, 1), date(2026, 11, 30))


def _git(path, *args, **env):
    import os
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, env={**os.environ, **env})


def test_only_my_non_merge_commits_in_range_are_collected(tmp_path):
    """Also covers a history whose newest commit is OLDER than the range (non-monotonic dates, as after a
    rebase): `git log --since` would stop at that commit and lose the in-range ones."""
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", ".")
    _git(repo, "config", "user.name", "Me")
    _git(repo, "config", "user.email", "me@example.com")

    def commit(when, msg, author):
        (repo / "f.txt").write_text(msg)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "--author", author, "-m", msg, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)

    commit("2026-12-02 09:00:00", "mine in range", "Me <me@example.com>")
    commit("2026-12-02 09:10:00", "teammate in range", "Dana <dana@example.com>")
    commit("2026-11-01 09:00:00", "mine but out of range", "Me <me@example.com>")

    got = T._my_commits(str(repo), date(2026, 12, 1), date(2026, 12, 6))
    assert [c["subject"] for c in got] == ["mine in range"]


# ── spreading work across working days ────────────────────────────────────────
import asyncio
import json
from datetime import datetime

# 2026-11-30 is a Monday
MON, TUE, WED, THU, FRI, SAT, SUN = (date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3),
                                    date(2026, 12, 4), date(2026, 12, 5), date(2026, 12, 6))
TODAY = date(2026, 12, 10)
WEEKDAYS = [1, 2, 3, 4, 5]


def _c(d, hh, mm, subject):
    return {"hash": f"{abs(hash(subject)) % 16**7:07x}", "ts": int(datetime(d.year, d.month, d.day, hh, mm).timestamp()), "subject": subject}


def _by_day(built):
    return {x["date"]: x for x in built["days"]}


def test_spread_sizes_differ_by_at_most_one_and_keep_order():
    for n in range(0, 40):
        for d in range(1, 12):
            slots = T.spread_evenly(list(range(n)), d)
            sizes = [len(x) for x in slots]
            assert sum(sizes) == n
            if n >= d:
                assert max(sizes) - min(sizes) <= 1, (n, d, sizes)
            assert [i for sl in slots for i in sl] == list(range(n))     # order preserved, nothing lost


def test_fewer_items_than_days_land_on_evenly_spaced_days():
    slots = T.spread_evenly(["a", "b"], 5)
    assert [len(x) for x in slots] == [0, 1, 0, 1, 0]


def test_working_days_skip_weekends_leaves_and_the_future():
    days = T.working_days(MON, date(2026, 12, 20), WEEKDAYS, {WED}, today=date(2026, 12, 4))
    assert days == [MON, TUE, THU, FRI]          # no Wed (leave), nothing after "today"
    assert SAT not in T.working_days(MON, SUN, WEEKDAYS, set(), TODAY)


def test_the_example_more_monday_less_tuesday_none_wednesday_thursday_one():
    """Mon 4 commits, Tue 1, Wed 0, Thu 1 -> with Wednesday on leave, 6 commits become 2 per working day."""
    commits = ([_c(MON, 9 + i, 0, f"mon {i}") for i in range(4)] + [_c(TUE, 10, 0, "tue")] + [_c(THU, 11, 0, "thu")])
    leaves = {WED: {"kind": "annual", "note": ""}}
    built = T.build_days({"Proj": commits}, MON, THU, WEEKDAYS, leaves, TODAY)
    days = _by_day(built)
    assert [len(days[d.isoformat()]["entries"][0]["commits"]) for d in (MON, TUE, THU)] == [2, 2, 2]
    assert days[WED.isoformat()]["kind"] == "leave" and days[WED.isoformat()]["entries"] == []
    assert built["totals"] == {"working_days": 3, "days_with_work": 3, "leave_days": 1, "commits": 6, "projects": 1}
    assert built["unassigned"] == 0


def test_commits_made_on_a_leave_day_move_to_working_days():
    commits = [_c(MON, 9, 0, "a"), _c(WED, 9, 0, "made on the leave day"), _c(FRI, 9, 0, "c")]
    built = T.build_days({"P": commits}, MON, FRI, WEEKDAYS, {WED: {"kind": "sick", "note": "flu"}}, TODAY)
    days = _by_day(built)
    assert days[WED.isoformat()]["entries"] == []                        # nothing lands on the leave day
    moved = [it for x in built["days"] for e in x["entries"] for it in e["commits"] if it["subject"] == "made on the leave day"]
    assert len(moved) == 1 and moved[0]["date"] == WED.isoformat() and moved[0]["moved"] is True
    assert built["totals"]["commits"] == 3                               # nothing lost


def test_weekend_commits_are_spread_onto_weekdays_too():
    commits = [_c(SAT, 10, 0, "saturday"), _c(SUN, 10, 0, "sunday"), _c(MON, 10, 0, "monday")]
    built = T.build_days({"P": commits}, MON, SUN, WEEKDAYS, {}, TODAY)
    # the only working day in Mon..Sun that has not passed the weekend is Mon..Fri; with 3 commits and 5 days
    # they are spread out, none on Saturday or Sunday, and none lost
    assert all(x["date"] not in (SAT.isoformat(), SUN.isoformat()) for x in built["days"])
    assert built["totals"]["commits"] == 3 and built["unassigned"] == 0
    assert built["totals"]["working_days"] == 5


def test_each_project_is_spread_independently():
    a = [_c(MON, 9, 0, f"a{i}") for i in range(4)]
    b = [_c(MON, 9, 30, f"b{i}") for i in range(2)]
    built = T.build_days({"A": a, "B": b}, MON, TUE, WEEKDAYS, {}, TODAY)
    days = _by_day(built)
    count = lambda d, proj: sum(len(e["commits"]) for e in days[d.isoformat()]["entries"] if e["project"] == proj)
    assert (count(MON, "A"), count(TUE, "A")) == (2, 2)
    assert (count(MON, "B"), count(TUE, "B")) == (1, 1)


def test_actual_mode_keeps_working_day_dates_and_only_moves_off_day_commits():
    commits = [_c(MON, 9, 0, "mon"), _c(WED, 9, 0, "on leave"), _c(SAT, 9, 0, "saturday")]
    built = T.build_days({"P": commits}, MON, SUN, WEEKDAYS, {WED: {"kind": "annual", "note": ""}}, TODAY, mode="actual")
    where = {it["subject"]: x["date"] for x in built["days"] for e in x["entries"] for it in e["commits"]}
    assert where["mon"] == MON.isoformat()                                # untouched
    assert where["on leave"] == THU.isoformat()                           # next working day
    assert where["saturday"] == FRI.isoformat()                           # nothing later: last working day


def test_every_day_on_leave_leaves_the_commits_unassigned():
    leaves = {d: {"kind": "annual", "note": ""} for d in (MON, TUE, WED, THU, FRI)}
    built = T.build_days({"P": [_c(MON, 9, 0, "x"), _c(TUE, 9, 0, "y")]}, MON, FRI, WEEKDAYS, leaves, TODAY)
    assert built["unassigned"] == 2 and built["totals"]["commits"] == 0 and built["totals"]["leave_days"] == 5


def test_custom_working_days_include_saturday():
    built = T.build_days({"P": [_c(MON, 9, 0, "x")]}, SAT, SAT, [1, 2, 3, 4, 5, 6], {}, TODAY)
    assert [x["date"] for x in built["days"]] == [SAT.isoformat()]


# ── settings and leaves stored in the database ───────────────────────────────

def test_settings_default_save_and_validation(db_path):
    run = asyncio.run
    assert run(T.get_settings()) == {"excluded_projects": [], "workdays": [1, 2, 3, 4, 5], "spread": "even"}
    saved = run(T.save_settings({"excluded_projects": ["Side", " Side ", "Other"], "workdays": [6, 1], "spread": "actual"}))
    assert saved == {"excluded_projects": ["Other", "Side"], "workdays": [1, 6], "spread": "actual"}
    assert run(T.get_settings()) == saved                                 # persisted
    with pytest.raises(ValueError):
        run(T.save_settings({"workdays": []}))
    with pytest.raises(ValueError):
        run(T.save_settings({"spread": "random"}))


def test_leaves_add_list_delete_and_validation(db_path):
    run = asyncio.run
    a = run(T.add_leave("2026-12-07", "2026-12-09", "annual", "Trip"))
    b = run(T.add_leave("2026-12-25", None, "holiday", ""))
    assert (a["days"], b["days"]) == (3, 1)
    assert [x["start_date"] for x in run(T.list_leaves())] == ["2026-12-25", "2026-12-07"]
    for args in (("2026-12-09", "2026-12-07"), ("nope", None), ("2026-12-01", "2026-12-02", "party")):
        with pytest.raises(ValueError):
            run(T.add_leave(*args))
    assert run(T.delete_leave(a["id"])) is True and run(T.delete_leave(a["id"])) is False
    assert len(run(T.list_leaves())) == 1


def test_leave_map_is_clipped_to_the_range(db_path):
    run = asyncio.run
    run(T.add_leave("2026-11-25", "2026-12-02", "annual", "long one"))
    m = T._leave_map(run(T.list_leaves()), MON, FRI)
    assert sorted(m) == [MON, TUE, WED]


def test_group_consecutive_makes_runs_and_dedupes():
    d = lambda n: date(2026, 12, n)
    assert T.group_consecutive([d(9), d(7), d(8), d(14), d(7), d(16), d(15)]) == [(d(7), d(9)), (d(14), d(16))]
    assert T.group_consecutive([]) == []


def test_picked_dates_become_runs_and_overlaps_are_skipped(db_path):
    run = asyncio.run
    out = run(T.add_leave_days(["2026-12-07", "2026-12-08", "2026-12-10"], "annual", "Trip"))
    assert out["days_added"] == 3 and out["days_skipped"] == 0
    assert [(x["start_date"], x["end_date"]) for x in out["created"]] == [("2026-12-07", "2026-12-08"), ("2026-12-10", "2026-12-10")]
    again = run(T.add_leave_days(["2026-12-08", "2026-12-09", "2026-12-10"], "sick", ""))
    assert again["days_added"] == 1 and again["days_skipped"] == 2            # only the 9th was new
    assert len(run(T.list_leaves())) == 3
    for bad in (([], "annual"), (["nope"], "annual"), (["2026-12-01"], "party")):
        with pytest.raises(ValueError):
            run(T.add_leave_days(*bad))


# ── generate step: summary mode and the "out of date" fingerprint ────────────

@pytest.fixture
def one_project(db_path, tmp_path, monkeypatch):
    """A work project backed by a real temp git repo with 3 of my commits (Mon, Tue, Thu of the week of 2026-11-30)."""
    repo = tmp_path / "proj"
    repo.mkdir()
    for args in (("init", "-q", "."), ("config", "user.name", "Me"), ("config", "user.email", "me@example.com")):
        _git(repo, *args)

    def commit(when, msg):
        (repo / "f.txt").write_text(msg)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", msg, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)

    for when, msg in (("2026-11-30 09:00:00", "one"), ("2026-12-01 09:00:00", "two"), ("2026-12-03 09:00:00", "three")):
        commit(when, msg)

    async def fake_projects():
        return [{"name": "Proj", "kind": "work", "folder_path": str(repo), "status": "active"}]

    from services import project_service
    monkeypatch.setattr(project_service, "list_projects", fake_projects)
    return repo, commit


def _run(since, until, **kw):
    kw.setdefault("describe", False)          # never reach the real AI from tests
    return asyncio.run(T.easy_timesheet(date.fromisoformat(since), date.fromisoformat(until), today=date(2026, 12, 10), **kw))


def test_summary_mode_builds_no_days_but_counts_everything(one_project):
    s = _run("2026-11-30", "2026-12-04", summary=True)
    assert "days" not in s and "totals" not in s
    assert s["summary"] == {"working_days": 5, "leave_days": 0, "commits": 3, "projects": 1}
    full = _run("2026-11-30", "2026-12-04")
    assert full["inputs_hash"] == s["inputs_hash"]                      # same inputs, same fingerprint
    assert full["totals"]["commits"] == 3 and len(full["days"]) == 5


def test_fingerprint_changes_when_leave_projects_or_commits_change(one_project):
    repo, commit = one_project
    base = _run("2026-11-30", "2026-12-04", summary=True)["inputs_hash"]
    assert _run("2026-11-30", "2026-12-04", summary=True)["inputs_hash"] == base          # stable

    asyncio.run(T.add_leave_days(["2026-12-02"], "annual", ""))
    after_leave = _run("2026-11-30", "2026-12-04", summary=True)
    assert after_leave["inputs_hash"] != base and after_leave["summary"]["leave_days"] == 1

    asyncio.run(T.save_settings({"workdays": [1, 2, 3, 4, 5, 6]}))
    after_days = _run("2026-11-30", "2026-12-04", summary=True)["inputs_hash"]
    assert after_days != after_leave["inputs_hash"]

    commit("2026-12-04 09:00:00", "a brand new commit")
    after_commit = _run("2026-11-30", "2026-12-04", summary=True)
    assert after_commit["inputs_hash"] != after_days and after_commit["summary"]["commits"] == 4

    asyncio.run(T.save_settings({"excluded_projects": ["Proj"]}))
    off = _run("2026-11-30", "2026-12-04", summary=True)
    assert off["inputs_hash"] != after_commit["inputs_hash"] and off["summary"]["commits"] == 0


# ── writing the entries ──────────────────────────────────────────────────────

def test_basic_description_spells_out_conventional_prefixes():
    text = T.basic_description(["fix(client): fail release builds closed (AB#1912)", "docs: add security review", "Deploy to GKE"])
    assert text == "Worked on: Bug fix (client): fail release builds closed (AB#1912); Documentation: add security review; Deploy to GKE."
    assert T.basic_description([]) == ""


def test_commit_details_returns_body_and_file_names_only(tmp_path):
    repo = tmp_path / "d"
    repo.mkdir()
    for args in (("init", "-q", "."), ("config", "user.name", "Me"), ("config", "user.email", "me@example.com")):
        _git(repo, *args)
    (repo / "api").mkdir()
    (repo / "api" / "main.py").write_text("print('x')\n")
    (repo / "README.md").write_text("hi\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Add API", "-m", "Explains the new endpoint\nand the README")
    full = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    d = T._commit_details(str(repo), [full])[full[:7]]
    assert d["body"] == "Explains the new endpoint and the README"
    assert sorted(d["files"]) == ["README.md", "api/main.py"]            # names only, never the code


def _days(*entries):
    return [{"date": "2026-12-01", "weekday": "Tuesday", "kind": "work", "entries": [
        {"project": proj, "summary": subjects, "commits": [{"hash": f"h{i}", "subject": sub} for i, sub in enumerate(subjects)]}
        for proj, subjects in entries]}]


@pytest.fixture
def ai_on(monkeypatch):
    from services.task_parser_service import task_parser_service as tp
    monkeypatch.setattr(tp, "available", lambda: True)


def test_ai_text_is_attached_by_key_and_em_dashes_are_scrubbed(ai_on, monkeypatch):
    seen = {}

    async def fake(prompt):
        seen["prompt"] = prompt
        return json.dumps({"entries": [{"key": "2026-12-01|Proj", "description": "Implemented the parser \u2014 and covered the edge cases in the invoice module."}]})

    monkeypatch.setattr(T, "_call_model", fake)
    days = _days(("Proj", ["Add parser"]))
    info = asyncio.run(T.write_descriptions(days, {"Proj": {"h0": {"body": "handles empty lines", "files": ["billing/parser.py"]}}}))
    e = days[0]["entries"][0]
    assert e["description_source"] == "ai" and "\u2014" not in e["description"] and e["description"].startswith("Implemented the parser,")
    assert info["source"] == "ai"
    # the model is shown the real material: subject, commit body and changed file names
    assert "Add parser" in seen["prompt"] and "handles empty lines" in seen["prompt"] and "billing/parser.py" in seen["prompt"]
    assert "KEY: 2026-12-01|Proj" in seen["prompt"]


def test_entries_the_model_skips_fall_back_to_the_commit_messages(ai_on, monkeypatch):
    async def fake(prompt):
        return json.dumps({"entries": [{"key": "2026-12-01|A", "description": "Wrote a proper sentence about the A work today."}]})

    monkeypatch.setattr(T, "_call_model", fake)
    days = _days(("A", ["one"]), ("B", ["fix: two"]))
    info = asyncio.run(T.write_descriptions(days, {}))
    a, b = days[0]["entries"]
    assert (a["description_source"], b["description_source"]) == ("ai", "basic")
    assert b["description"] == "Worked on: Bug fix: two."
    assert "1 of 2" in info["note"]


def test_model_failure_or_garbage_uses_the_fallback_and_says_so(ai_on, monkeypatch):
    async def boom(prompt):
        raise RuntimeError("network")

    async def garbage(prompt):
        return "not json"

    for fake in (boom, garbage):
        monkeypatch.setattr(T, "_call_model", fake)
        days = _days(("A", ["one"]))
        info = asyncio.run(T.write_descriptions(days, {}))
        assert days[0]["entries"][0]["description_source"] == "basic" and info["source"] == "basic"
        assert "could not be reached" in info["note"]


def test_without_ai_the_fallback_is_used(monkeypatch):
    from services.task_parser_service import task_parser_service as tp
    monkeypatch.setattr(tp, "available", lambda: False)
    days = _days(("A", ["docs: update guide"]))
    info = asyncio.run(T.write_descriptions(days, {}))
    assert days[0]["entries"][0]["description"] == "Worked on: Documentation: update guide." and "not set up" in info["note"]


def test_full_timesheet_carries_descriptions_and_a_content_note(one_project, ai_on, monkeypatch):
    async def fake(prompt):
        import re as _re
        keys = _re.findall(r"KEY: (\S+\|Proj)", prompt)
        return json.dumps({"entries": [{"key": k, "description": f"Wrote the entry for {k} with enough words to count."} for k in keys]})

    monkeypatch.setattr(T, "_call_model", fake)
    out = asyncio.run(T.easy_timesheet(date(2026, 11, 30), date(2026, 12, 4), today=date(2026, 12, 10)))
    entries = [e for d in out["days"] for e in d["entries"]]
    assert entries and all(e["description_source"] == "ai" and e["description"].startswith("Wrote the entry") for e in entries)
    assert out["content"]["source"] == "ai"
