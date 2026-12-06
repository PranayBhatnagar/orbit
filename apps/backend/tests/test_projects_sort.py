"""Projects are ordered by MY latest git commit (same definition of "mine" as Easy Timesheet)."""
import os
import subprocess
from datetime import datetime

from services.project_service import _last_activity_at, _last_commit_at

ME = "Me <me@example.com>"
TEAMMATE = "Dana <dana@example.com>"


def _git(path, *args, **env):
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, env={**os.environ, **env})


def _commit(repo, when, msg, author=ME):
    (repo / "f.txt").write_text(msg)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--author", author, "-m", msg, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)


def _repo(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", ".")
    _git(repo, "config", "user.name", "Me")
    _git(repo, "config", "user.email", "me@example.com")
    return repo


def _day(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def test_not_a_repo_or_missing_path_has_no_dates(tmp_path):
    for f in (_last_commit_at, _last_activity_at):
        assert f(None) is None
        assert f(str(tmp_path)) is None


def test_empty_repo_has_no_dates(tmp_path):
    repo = _repo(tmp_path)
    assert _last_commit_at(str(repo)) is None
    assert _last_activity_at(str(repo)) is None


def test_a_teammates_newer_commit_does_not_move_my_date(tmp_path):
    repo = _repo(tmp_path)
    _commit(repo, "2026-01-10 10:00:00", "mine", ME)
    _commit(repo, "2026-02-20 10:00:00", "teammate, newer", TEAMMATE)
    assert _day(_last_commit_at(str(repo))) == "2026-01-10"      # mine
    assert _day(_last_activity_at(str(repo))) == "2026-02-20"    # anyone


def test_repo_with_only_teammate_commits_has_no_date_of_mine(tmp_path):
    repo = _repo(tmp_path)
    _commit(repo, "2026-02-20 10:00:00", "teammate only", TEAMMATE)
    assert _last_commit_at(str(repo)) is None
    assert _last_activity_at(str(repo)) is not None


def test_my_commit_on_a_side_branch_counts(tmp_path):
    repo = _repo(tmp_path)
    _commit(repo, "2026-01-01 10:00:00", "old main commit")
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "2026-03-05 12:00:00", "newer commit on a side branch")
    _git(repo, "checkout", "-q", "-")   # back to the default branch, whose tip is the OLD commit
    assert _day(_last_commit_at(str(repo))) == "2026-03-05"


def test_history_with_out_of_order_dates_still_finds_my_newest(tmp_path):
    repo = _repo(tmp_path)
    _commit(repo, "2026-04-01 10:00:00", "newest by date, created first")
    _commit(repo, "2026-01-01 10:00:00", "older by date, created last (HEAD)")
    assert _day(_last_commit_at(str(repo))) == "2026-04-01"
