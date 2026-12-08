#!/usr/bin/env python3
"""Tests for the archive of finished items (p1-archive): `tasks.py archive` (and every `done`) moves done and
dropped items closed over N days ago (.taskarchive / TASK_ARCHIVE_DAYS, default 30) to tasks/archive/<yyyy>/,
on main or on the board branch. Deps on archived items still resolve as done, `list` hides the archive,
`list --all` shows it, and `next` is no slower with 2000 archived items than with none (timing printed).
Runs tasks.py against a local bare remote in a temp dir. Run: python3 tests/test_archive.py"""
import os, re, shutil, statistics, subprocess, sys, tempfile, time, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
PY = sys.executable
OLD = "2025-03-04T05:06:07Z"  # closed long ago: archived into 2025/


def sh(cwd, *a, env=None, check=True):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


def field(text, name):
    m = re.search(rf"^{name}:[ \t]*(.*)$", text, re.M)
    return m.group(1).strip() if m else ""


def task(status="todo", deps="", closed_at="", extra=""):
    closed = f"closed_at: {closed_at}\n" if closed_at else ""
    return (f"---\ntitle: T\nstatus: {status}\nowner:\ndeps: [{deps}]\n{closed}{extra}prio: 2\n---\n"
            "## Goal\n\n## Acceptance criteria\n- [ ] it works\n\n## Notes\n")


class Project(unittest.TestCase):
    """A bare remote and a human's clone 'w': old-done (closed 2025), old-dropped (2025), new-done (now),
    open (todo, depends on old-done), pushed to main."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tfp-archive-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        sh(self.tmp, "git", "init", "-q", "--bare", "-b", "main", "remote.git")
        self.w = self.clone("w", "human")
        for f in ("tasks.py", "board.py"):
            shutil.copy(SRC / f, self.w / f)
        shutil.copytree(SRC / "dashboard", self.w / "dashboard", ignore=shutil.ignore_patterns("__pycache__"))
        t = self.w / "tasks"
        t.mkdir()
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for name, text in (("old-done", task("done", closed_at=OLD)), ("old-dropped", task("dropped", closed_at=OLD)),
                           ("new-done", task("done", closed_at=now)), ("open", task("todo", deps="old-done"))):
            (t / f"{name}.md").write_text(text)
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-qu", "origin", "main")

    def clone(self, name, who):
        sh(self.tmp, "git", "clone", "-q", "remote.git", name)
        d = self.tmp / name
        sh(d, "git", "config", "user.name", who)
        sh(d, "git", "config", "user.email", f"{who}@x")
        return d

    def env(self, d, who=None, **extra):
        e = {k: v for k, v in os.environ.items() if not k.startswith("TASK")}
        e["TASKS_ROOT"] = str(d)
        if who:
            e["TASK_OWNER"] = who
        e.update(extra)
        return e

    def tp(self, d, *a, who=None, check=True, **extra):
        return sh(d, PY, "tasks.py", *a, env=self.env(d, who, **extra), check=check)

    def on_remote(self, branch, path):
        p = sh(self.tmp / "remote.git", "git", "show", f"{branch}:{path}", check=False)
        return p.stdout if p.returncode == 0 else None

    def migrate(self):
        self.assertIn("MIGRATED", self.tp(self.w, "board", "init").stdout)

    def board(self):
        return "board" if self.tp(self.w, "board", "where").stdout.startswith("board on branch") else "main"


class Archive(Project):
    def check_archive(self):
        """archive moves the old done/dropped items to tasks/archive/2025/ on the board, in one commit."""
        out = self.tp(self.w, "archive").stdout
        self.assertIn("ARCHIVED 2 item(s)", out)
        b = self.board()
        self.assertIsNone(self.on_remote(b, "tasks/old-done.md"))
        self.assertIsNone(self.on_remote(b, "tasks/old-dropped.md"))
        self.assertEqual(field(self.on_remote(b, "tasks/archive/2025/old-done.md"), "status"), "done")
        self.assertEqual(field(self.on_remote(b, "tasks/archive/2025/old-dropped.md"), "status"), "dropped")
        self.assertIsNotNone(self.on_remote(b, "tasks/new-done.md"))  # closed today: stays
        self.assertIn("nothing to archive", self.tp(self.w, "archive").stdout)
        # deps on an archived item still resolve as done
        self.assertIn("open ", self.tp(self.w, "next").stdout)
        self.assertEqual(self.tp(self.w, "check").stdout.strip(), "ok")
        listed = self.tp(self.w, "list").stdout
        self.assertNotIn("old-done", listed)
        self.assertIn("new-done", listed)
        everything = self.tp(self.w, "list", "--all").stdout
        self.assertIn("old-done", everything)
        self.assertIn("old-dropped", everything)
        self.assertIn("title: T", self.tp(self.w, "show", "old-done").stdout)
        self.assertIn("exists", self.tp(self.w, "new", "old-done", "again", check=False).stderr)
        self.assertNotIn("old-done", self.tp(self.w, "status").stdout)
        p = self.tp(self.w, "undrop", "old-dropped", check=False)
        self.assertNotEqual(p.returncode, 0)

    def test_unmigrated(self):
        self.check_archive()
        self.assertEqual(self.board(), "main")

    def test_migrated(self):
        self.migrate()
        self.check_archive()
        self.assertIsNone(self.on_remote("main", "tasks/archive/2025/old-done.md"))

    def test_claim_and_done_with_archived_dep(self):
        """An agent claims a task whose dep is archived, and done archives what is due (here: everything,
        TASK_ARCHIVE_DAYS=0, so the task it just finished too)."""
        self.migrate()
        self.tp(self.w, "archive")
        ag = self.clone("ag", "agent-1")
        self.assertIn("CLAIMED open", self.tp(ag, "claim", who="agent-1").stdout)
        self.tp(ag, "verify", "open", "1", "ran it -> ok", who="agent-1")
        out = self.tp(ag, "done", "open", "--skip-check", who="agent-1", TASK_ARCHIVE_DAYS="0").stdout
        self.assertIn("DONE open", out)
        self.assertIn("archived 2 item(s)", out)
        year = time.strftime("%Y", time.gmtime())
        done = self.on_remote("board", f"tasks/archive/{year}/open.md")
        self.assertEqual(field(done, "status"), "done")  # aged from its `done:` commit (no closed_at)
        self.assertIsNotNone(self.on_remote("board", f"tasks/archive/{year}/new-done.md"))

    def test_done_archives_with_default_days(self):
        """Default 30 days: done moves the old items, keeps the recent ones (unmigrated board)."""
        ag = self.clone("ag", "agent-1")
        self.tp(ag, "claim", "open", who="agent-1")
        self.tp(ag, "verify", "open", "1", "ran it -> ok", who="agent-1")
        out = self.tp(ag, "done", "open", "--skip-check", who="agent-1").stdout
        self.assertIn("archived 2 item(s)", out)
        self.assertIsNotNone(self.on_remote("main", "tasks/archive/2025/old-done.md"))
        self.assertIsNotNone(self.on_remote("main", "tasks/open.md"))

    def test_setting_file_env_and_bad_value(self):
        (self.w / ".taskarchive").write_text("# days\n0\n")
        self.assertIn("ARCHIVED 3 item(s)", self.tp(self.w, "archive", TASK_ARCHIVE_DAYS="").stdout)
        p = self.tp(self.w, "archive", check=False, TASK_ARCHIVE_DAYS="soon")
        self.assertIn("TASK_ARCHIVE_DAYS must be a number", p.stderr)

    def test_env_overrides_file(self):
        (self.w / ".taskarchive").write_text("0\n")
        self.assertIn("ARCHIVED 2 item(s)", self.tp(self.w, "archive", TASK_ARCHIVE_DAYS="30").stdout)

    def test_unreviewed_assumptions_keep_an_item(self):
        f = self.w / "tasks" / "old-done.md"
        f.write_text(f.read_text() + "- ASSUMPTION (2025-03-01 10:00+0000 by a): guessed\n")
        sh(self.w, "git", "commit", "-qam", "assume")
        sh(self.w, "git", "push", "-q")
        self.assertIn("ARCHIVED 1 item(s)", self.tp(self.w, "archive").stdout)
        self.assertIsNotNone(self.on_remote("main", "tasks/old-done.md"))

    def test_closed_time_from_commit_when_no_closed_at(self):
        """A done item without closed_at (closed before done recorded it) ages from its `done:` commit."""
        f = self.w / "tasks" / "legacy.md"
        f.write_text(task("todo"))
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "new legacy")
        f.write_text(task("done"))
        old = {**os.environ, "GIT_COMMITTER_DATE": "2024-06-01T00:00:00Z", "GIT_AUTHOR_DATE": "2024-06-01T00:00:00Z"}
        sh(self.w, "git", "commit", "-qam", "done: legacy by someone", env=old)
        sh(self.w, "git", "push", "-q")
        self.assertIn("legacy", self.tp(self.w, "archive").stdout)
        self.assertIsNotNone(self.on_remote("main", "tasks/archive/2024/legacy.md"))


class Timing(Project):
    """`next` with 2000 archived items is no slower than with an empty archive."""

    def median_next(self, runs=7):
        times = []
        for _ in range(runs):
            t0 = time.perf_counter()
            self.tp(self.w, "next")
            times.append(time.perf_counter() - t0)
        return statistics.median(times)

    def fill_archive(self, migrated, n=2000):
        """Commits 2000 archived items to the board (main, or a worktree of branch `board`)."""
        w = self.w
        if migrated:
            w = self.tmp / "bw"
            sh(self.w, "git", "fetch", "-q")
            sh(self.w, "git", "worktree", "add", "-q", "-b", "boardwork", str(w), "origin/board")
        d = w / "tasks" / "archive"
        for i in range(n):
            y = d / str(2020 + i % 5)
            y.mkdir(parents=True, exist_ok=True)
            (y / f"arch-{i}.md").write_text(task("done", deps=f"arch-{i - 1}" if i else "", closed_at=OLD))
        f = w / "tasks" / "open.md"  # an open task depending on archived items: they are looked up
        f.write_text(task("todo", deps="old-done,arch-0,arch-1999"))
        sh(w, "git", "add", "-A")
        sh(w, "git", "commit", "-qm", "2000 archived")
        sh(w, "git", "push", "-q", "origin", "HEAD:main" if not migrated else "HEAD:board")

    def measure(self, migrated):
        if migrated:
            self.migrate()
        self.tp(self.w, "next")  # warm up
        empty = self.median_next()
        self.fill_archive(migrated)
        self.assertIn("open ", self.tp(self.w, "next").stdout)
        full = self.median_next()
        print(f"\n  next ({'migrated' if migrated else 'unmigrated'} board): empty archive {empty * 1000:.0f} ms, "
              f"2000 archived {full * 1000:.0f} ms (median of 7)", file=sys.stderr)
        self.assertLessEqual(full, empty * 1.2 + 0.05)

    def test_unmigrated(self):
        self.measure(False)

    def test_migrated(self):
        self.measure(True)


if __name__ == "__main__":
    unittest.main()
