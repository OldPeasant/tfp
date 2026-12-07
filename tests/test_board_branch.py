#!/usr/bin/env python3
"""Tests for the board on its own branch (D12): `tasks.py board init` moves tasks/ from main to branch
`board` (one commit on each side), every read then comes from origin/board and every write is a plumbing
commit pushed to `board` without force (compare-and-swap, LOST RACE), `done` still pushes the code to main,
and a project that never migrated keeps its board on main. Runs tasks.py against a local bare remote in a
temp dir. Run: python3 tests/test_board_branch.py"""
import os, re, shutil, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
PY = sys.executable


def sh(cwd, *a, env=None, check=True, input=None):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env, input=input)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


def field(text, name):
    m = re.search(rf"^{name}:\s*(.*)$", text, re.M)
    return m.group(1).strip() if m else ""


class Project(unittest.TestCase):
    """A bare remote and a human's clone 'w' with tasks a, b (b depends on a), pushed to main."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tfp-board-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        sh(self.tmp, "git", "init", "-q", "--bare", "-b", "main", "remote.git")
        self.w = self.clone("w", "human")
        for f in ("tasks.py", "board.py", "agents.py"):
            shutil.copy(SRC / f, self.w / f)
        shutil.copytree(SRC / "dashboard", self.w / "dashboard", ignore=shutil.ignore_patterns("__pycache__"))
        self.tp(self.w, "new", "a", "Task A")
        self.tp(self.w, "new", "b", "Task B", "--deps", "a")
        for tid in ("a", "b"):  # one real criterion each, so verify/done have something to tick
            f = self.w / "tasks" / f"{tid}.md"
            f.write_text(f.read_text().replace("- [ ] \n", f"- [ ] {tid} works\n"))
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-qu", "origin", "main")

    def clone(self, name, who):
        sh(self.tmp, "git", "clone", "-q", "remote.git", name)
        d = self.tmp / name
        sh(d, "git", "config", "user.name", who)
        sh(d, "git", "config", "user.email", f"{who}@x")
        return d

    def env(self, d, who=None):
        e = {k: v for k, v in os.environ.items() if not k.startswith("TASK")}
        e["TASKS_ROOT"] = str(d)
        if who:
            e["TASK_OWNER"] = who
        return e

    def tp(self, d, *a, who=None, check=True):
        return sh(d, PY, "tasks.py", *a, env=self.env(d, who), check=check)

    def remote(self, *a, check=True):
        return sh(self.tmp / "remote.git", "git", *a, check=check)

    def on_remote(self, branch, path):
        p = self.remote("show", f"{branch}:{path}", check=False)
        return p.stdout if p.returncode == 0 else None

    def migrate(self):
        out = self.tp(self.w, "board", "init").stdout
        self.assertIn("MIGRATED", out)


class Unmigrated(Project):
    def test_board_stays_on_main_and_works_as_before(self):
        self.assertIn("not migrated", self.tp(self.w, "board", "where").stdout)
        ag = self.clone("ag", "agent-1")
        self.assertIn("CLAIMED a", self.tp(ag, "claim", "a").stdout)
        self.assertEqual(field(self.on_remote("main", "tasks/a.md"), "owner"), "agent-1")
        self.tp(ag, "verify", "a", "1", "ran it -> ok")
        (ag / "code.txt").write_text("code\n")
        sh(ag, "git", "add", "code.txt")
        sh(ag, "git", "commit", "-qm", "code for a")
        self.assertIn("DONE a", self.tp(ag, "done", "a", "--skip-check").stdout)
        self.assertEqual(field(self.on_remote("main", "tasks/a.md"), "status"), "done")
        self.assertEqual(self.on_remote("main", "code.txt"), "code\n")
        self.assertNotIn("board", self.remote("branch", "--list").stdout.split())
        self.assertIn("b ", self.tp(ag, "next").stdout)


class Migration(Project):
    def test_init_moves_tasks_in_one_commit_on_each_side(self):
        before = self.remote("rev-parse", "main").stdout.strip()
        files = {n: self.on_remote("main", f"tasks/{n}") for n in ("a.md", "b.md")}
        self.migrate()
        main, board = (self.remote("rev-parse", b).stdout.strip() for b in ("main", "board"))
        self.assertEqual(self.remote("rev-parse", f"{main}~1").stdout.strip(), before)  # one commit on main
        self.assertEqual(self.remote("rev-parse", f"{board}~1").stdout.strip(), before)  # one on board
        self.assertIsNone(self.on_remote("main", "tasks/a.md"))
        self.assertEqual(self.remote("ls-tree", "--name-only", "board").stdout.split(), ["tasks"])
        for n, text in files.items():
            self.assertEqual(self.on_remote("board", f"tasks/{n}"), text)
        self.assertFalse((self.w / "tasks").exists())
        self.assertIn("on branch origin/board", self.tp(self.w, "board", "where").stdout)
        self.assertIn("already", self.tp(self.w, "board", "init", check=False).stderr)

    def test_round_trip_claim_verify_done_on_migrated_board(self):
        self.migrate()
        ag = self.clone("ag", "agent-1")
        main0 = self.remote("rev-parse", "main").stdout.strip()
        self.assertIn("a ", self.tp(ag, "next").stdout)
        self.assertRegex(self.tp(ag, "list").stdout, r"a\s+todo")
        out = self.tp(ag, "claim", who="agent-1").stdout
        self.assertIn("CLAIMED a", out)
        self.assertIn("title: Task A", out)  # the task text is printed from the board
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)  # claim: board only
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "in_progress")
        self.assertIn("claim: a by agent-1", self.remote("log", "-1", "--format=%s", "board").stdout)
        self.tp(ag, "verify", "a", "1", "ran it -> ok", who="agent-1")
        self.tp(ag, "assume", "a", "chose X", who="agent-1")
        self.assertIn("- [x] a works", self.tp(ag, "show", "a").stdout)
        (ag / "code.txt").write_text("code\n")
        sh(ag, "git", "add", "code.txt")
        sh(ag, "git", "commit", "-qm", "code for a")
        self.assertIn("DONE a", self.tp(ag, "done", "a", "--skip-check", who="agent-1").stdout)
        self.assertEqual(self.on_remote("main", "code.txt"), "code\n")  # code to main, as today
        self.assertEqual(self.remote("log", "-1", "--format=%s", "main").stdout.strip(), "code for a")
        self.assertIsNone(self.on_remote("main", "tasks/a.md"))  # main never gets the board back
        board = self.on_remote("board", "tasks/a.md")
        self.assertEqual(field(board, "status"), "done")
        self.assertIn("ASSUMPTION", board)
        self.assertIn("done by agent-1", board)
        self.assertNotIn("tasks/", self.remote("log", "--name-only", "--format=", f"{main0}..main").stdout)
        self.assertIn("1 assumption(s) to review", self.tp(self.w, "assumptions", "--pull").stdout)
        self.assertIn("b ", self.tp(self.w, "next").stdout)  # b's dep is done on the board

    def test_new_freeze_heartbeat_release_and_dashboard_edit_write_to_board(self):
        self.migrate()
        self.assertIn("created c on branch origin/board", self.tp(self.w, "new", "c", "Task C").stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/c.md"), "title"), "Task C")
        self.assertIn("exists", self.tp(self.w, "new", "c", "Again", check=False).stderr)
        self.tp(self.w, "freeze", "replanning")
        self.assertEqual(self.on_remote("board", "tasks/FROZEN"), "replanning\n")
        self.assertIn("FROZEN", self.tp(self.w, "next").stdout)
        self.tp(self.w, "unfreeze")
        self.assertIsNone(self.on_remote("board", "tasks/FROZEN"))
        ag = self.clone("ag", "agent-1")
        env = {"TASK_LEASE": "600"}
        p = sh(ag, PY, "tasks.py", "claim", "a", env={**self.env(ag, "agent-1"), **env})
        self.assertIn("CLAIMED", p.stdout)
        lease = field(self.on_remote("board", "tasks/a.md"), "lease_until")
        p = sh(ag, PY, "tasks.py", "heartbeat", env={**self.env(ag, "agent-1"), "TASK_LEASE": "1200"})
        self.assertIn("HEARTBEAT a", p.stdout)
        self.assertNotEqual(field(self.on_remote("board", "tasks/a.md"), "lease_until"), lease)
        (ag / "wip.txt").write_text("half\n")
        sh(ag, "git", "add", "wip.txt")
        sh(ag, "git", "commit", "-qm", "half of a")
        self.assertIn("RELEASED a", self.tp(ag, "release", "a", "--note", "blocked", who="agent-1").stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "todo")
        self.assertIsNotNone(self.on_remote("wip/a", "wip.txt"))  # unfinished work: wip/, not main
        self.assertIsNone(self.on_remote("main", "wip.txt"))
        p = sh(self.w, PY, "dashboard/taskedit.py", "b", env=self.env(self.w),
               input="---\ntitle: Task B edited\ndeps: [a]\n---\n## Goal\nnew\n")
        self.assertIn("SAVED b: pushed to origin/board", p.stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/b.md"), "title"), "Task B edited")
        self.assertIsNone(self.on_remote("main", "tasks/b.md"))

    def test_watch_and_dashboard_read_the_board_branch(self):
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.tp(ag, "claim", "a", who="agent-1")
        out = self.tp(self.w, "watch", "--once").stdout
        self.assertIn("watching origin/board", out)
        html = (self.w / "board.html").read_text()
        self.assertIn("agent-1", html)
        code = ("import sys; from pathlib import Path; sys.path.insert(0, 'dashboard'); import server; "
                "server.load_modules(Path('.').resolve()); b = server.Board(20); print(b.ref()); "
                "d = server.snapshot(b.ref()); print(d['base'], sorted((t['id'], t['status']) for t in d['tasks']))")
        p = sh(self.w, PY, "-c", code, env=self.env(self.w), check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("origin/board", p.stdout)
        self.assertIn("main [('a', 'in_progress'), ('b', 'todo')]", p.stdout)


class ConcurrentClaims(Project):
    def test_concurrent_claims_on_board_one_wins(self):
        self.migrate()
        clones = [self.clone(f"ag{i}", f"agent-{i}") for i in range(5)]
        with ThreadPoolExecutor(len(clones)) as ex:
            res = list(ex.map(lambda i: self.tp(clones[i], "claim", "a", who=f"agent-{i}", check=False),
                              range(len(clones))))
        won = [i for i, p in enumerate(res) if "CLAIMED a" in p.stdout]
        self.assertEqual(len(won), 1, [(p.stdout, p.stderr) for p in res])
        for i, p in enumerate(res):
            if i not in won:
                self.assertIn("LOST RACE", p.stderr, p.stdout + p.stderr)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "owner"), f"agent-{won[0]}")
        claims = self.remote("log", "--format=%s", "board").stdout.count("claim: a by")
        self.assertEqual(claims, 1)
        self.assertIsNone(self.on_remote("main", "tasks/a.md"))

    def test_claim_that_loses_the_push_race_is_rejudged_on_the_winners_state(self):
        """Another agent's claim lands on `board` while ours is being pushed (a remote hook makes the race
        happen every time): our push is refused (no force), we re-read and report LOST RACE."""
        self.migrate()
        fast, slow = self.clone("fast", "agent-2"), self.clone("slow", "agent-1")
        before = self.remote("rev-parse", "board").stdout.strip()
        self.tp(fast, "claim", "a", who="agent-2")
        winner = self.remote("rev-parse", "board").stdout.strip()
        self.remote("update-ref", "refs/heads/board", before)  # the winner's claim lands during ours instead
        hook = self.tmp / "remote.git" / "hooks" / "pre-receive"
        hook.write_text(f"""#!/bin/sh
unset GIT_QUARANTINE_PATH
while read old new ref; do
  if [ "$ref" = refs/heads/board ] && [ ! -f raced ]; then
    touch raced
    git update-ref refs/heads/board {winner} {before}
  fi
done
exit 0
""")
        hook.chmod(0o755)
        p = self.tp(slow, "claim", "a", who="agent-1", check=False)
        self.assertTrue((self.tmp / "remote.git" / "raced").exists())
        self.assertIn("LOST RACE", p.stderr, p.stdout + p.stderr)
        self.assertIn("agent-2", p.stderr)
        self.assertEqual(self.remote("rev-parse", "board").stdout.strip(), winner)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "owner"), "agent-2")


if __name__ == "__main__":
    unittest.main()
