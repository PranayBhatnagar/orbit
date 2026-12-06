---
id: w01-git-commits-branches
title: Git: commits and branches
week: 1
days: [5]
covers: ["5.2"]
topics: ["Git fundamentals and working tree/index/commit", "Branching strategies", "Commit conventions"]
minutes: 45
summary: The three areas of Git, how to make small meaningful commits, and how branches let you work on something without breaking main.
---

## Why this matters
Your DSA repo, your milestones and your capstone are all evidence. And Git is how that evidence is recorded and shared. Clean small commits make your progress visible, let you undo mistakes safely, and are exactly what interviewers look at on a GitHub profile.

## Core ideas
**Three areas.**
1. **Working tree**: the files as they are on disk right now.
2. **Index (staging area)**: what you have selected for the *next* commit (`git add`).
3. **Repository**: the permanent history of commits (`git commit`).

`git status` shows the difference between them; `git diff` shows unstaged changes, `git diff --staged` shows what will be committed.

**A commit** is a snapshot of the staged files plus a message, an author and a pointer to its parent. Commits form a chain; a **branch** is just a movable name pointing at one commit, and `HEAD` points at the branch you're on.

**Everyday commands**
```text
git init                       # start a repo
git status                     # what changed?
git add file.py                # stage specific files   (git add -A stages everything)
git commit -m "Add two_sum (hash map, O(n))"
git log --oneline              # compact history
git switch -c feature/x        # create + move to a new branch
git switch main                # go back
git merge feature/x            # bring a branch's commits into the current branch
git restore file.py            # discard unstaged edits to a file
```

**Good commits**
- **Small and focused:** one logical change per commit (e.g. one solved problem).
- **Message:** imperative, specific, ≤ ~70 characters for the first line. `Add valid_anagram (Counter, O(n))`, not `stuff` or `fix`.
- Conventional prefixes (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`) are a common team convention; consistency matters more than which style.

**Branches.** Keep `main` working. Do each piece of work on a short-lived branch (`feature/two-sum`), then merge. A merge that can't simply move the pointer forward creates a **merge commit**; `--no-ff` forces one to record that a branch existed.

**`.gitignore`.** List files that must never be committed: secrets (`.env`, credentials), virtualenvs, `__pycache__`, `node_modules`, build output. Look at Orbit's own `.gitignore` for a real example.

## Worked example
Drive Git from Python in a throw-away directory so you can see exactly what each command does:

```python
import os
import subprocess
import tempfile

def git(*args, cwd):
    cmd = ["git", "-c", "user.name=Test", "-c", "user.email=t@example.com", "-c", "init.defaultBranch=main", *args]
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()

def write(path, text):
    with open(path, "w") as f:
        f.write(text)

with tempfile.TemporaryDirectory() as repo:
    git("init", cwd=repo)
    write(os.path.join(repo, "notes.md"), "day 1\n")
    assert "?? notes.md" in git("status", "--porcelain", cwd=repo)          # untracked: working tree only

    git("add", "notes.md", cwd=repo)
    assert "A  notes.md" in git("status", "--porcelain", cwd=repo)          # staged: in the index
    git("commit", "-m", "Add day 1 notes", cwd=repo)
    assert git("rev-list", "--count", "HEAD", cwd=repo) == "1"              # committed: in the repository

    git("switch", "-c", "feature/two-sum", cwd=repo)
    write(os.path.join(repo, "two_sum.py"), "def two_sum(): ...\n")
    git("add", "-A", cwd=repo)
    git("commit", "-m", "Add two_sum stub", cwd=repo)
    assert git("branch", "--show-current", cwd=repo) == "feature/two-sum"

    git("switch", "main", cwd=repo)
    assert not os.path.exists(os.path.join(repo, "two_sum.py"))             # that work lives only on the branch

    git("merge", "--no-ff", "feature/two-sum", "-m", "Merge two_sum", cwd=repo)
    assert os.path.exists(os.path.join(repo, "two_sum.py"))                 # now it's on main
    assert len(git("log", "--oneline", cwd=repo).splitlines()) == 3         # 2 commits + the merge commit
```

## Edge cases and common mistakes
- **Committing secrets.** Once pushed, assume leaked: rotate the key. Add to `.gitignore` *before* the first commit.
- **`git add -A` blindly**: stages build output and scratch files. Check `git status` first.
- **Giant "WIP" commits**: impossible to review or revert cleanly.
- **Committing directly to `main`** while experimenting: use a branch.
- **`git reset --hard` / `git clean -fd`**: destroy uncommitted work. Don't run them until you understand them.
- **Forgetting that a branch is just a pointer**. Deleting a merged branch doesn't delete its commits.

## Practice
- In your DSA repo: create `.gitignore` (venv, `__pycache__`, `.env`), then commit each Day 1–5 problem separately with a descriptive message.
- Create `feature/valid-anagram`, add the solution, switch to `main`, confirm the file is absent, then merge it.
- Run `git log --oneline` and rewrite (mentally) any message that is vague.
- Read Orbit's `.gitignore` and explain why each entry is there.

## Recall check
**Q:** What are Git's three areas and which command moves changes between them?
**A:** Working tree → index with `git add`; index → repository with `git commit`.

**Q:** What is a branch?
**A:** A movable name that points at a commit; `HEAD` points at the branch you're currently on.

**Q:** What makes a good commit message?
**A:** A short imperative first line describing one focused change, specific enough to understand without opening the diff.

**Q:** Why add `.env` to `.gitignore` before the first commit?
**A:** So secrets never enter history; once committed and pushed they must be treated as leaked.
