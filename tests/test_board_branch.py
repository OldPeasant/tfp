#!/usr/bin/env python3
"""Tests for the board on its own branch (D12): `tasks.py board init` moves tasks/ from main to branch
`board` (one commit on each side), every read then comes from origin/board and every write is a plumbing
commit pushed to `board` without force (compare-and-swap, LOST RACE), `done` still pushes the code to main,
and a project that never migrated keeps its board on main. Runs tasks.py against a local bare remote in a
temp dir. Run: python3 tests/test_board_branch.py"""
import json, os, re, shutil, subprocess, sys, tempfile, time, unittest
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
    m = re.search(rf"^{name}:[ \t]*(.*)$", text, re.M)  # not \s*: an empty field must not read the next line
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

    def test_stray_board_branch_made_from_main_does_not_migrate(self):
        """A branch named `board` made from an unmigrated main (so it has tasks/ too), locally and on the
        remote: main still has tasks/, so the board stays on main and every write is pushed there."""
        sh(self.w, "git", "branch", "board")
        sh(self.w, "git", "push", "-q", "origin", "board")
        board0 = self.remote("rev-parse", "board").stdout.strip()
        ag = self.clone("ag", "agent-1")
        sh(ag, "git", "branch", "board", "origin/board")  # the local branch too
        self.assertIn("not migrated", self.tp(ag, "board", "where").stdout)
        self.assertIn("CLAIMED a", self.tp(ag, "claim", "a", who="agent-1").stdout)
        self.assertEqual(field(self.on_remote("main", "tasks/a.md"), "owner"), "agent-1")
        self.assertEqual(self.remote("rev-parse", "board").stdout.strip(), board0)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "todo")
        self.assertRegex(self.tp(ag, "list").stdout, r"a\s+in_progress")
        self.assertTrue((ag / "tasks" / "a.md").exists())  # still read from (and written to) main's tasks/


    def test_drop_hint_on_an_unmigrated_board_still_says_commit_and_push(self):
        out = self.tp(self.w, "drop", "a", "--note", "not wanted").stdout
        self.assertIn("now wait for a human: b", out)
        self.assertIn("Edit their deps (or drop them too), commit and push", out)
        self.assertNotIn("taskedit.py", out)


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

    def test_taskedit_create_puts_a_complete_task_on_board_in_one_push(self):
        """AGENTS.md step 7 on a migrated board: `taskedit.py <id> --create` with the task on stdin lands the whole
        task (title, deps, touches, body) as one commit on `board`, with protocol fields from the protocol, not
        from stdin; main is untouched, and an id that exists already is refused without a push."""
        self.migrate()
        ag = self.clone("ag", "agent-1")
        main0, board0 = (self.remote("rev-parse", b).stdout.strip() for b in ("main", "board"))
        text = ("---\ntitle: Task C\ndeps: [a, b]\ntouches: [src/c.py]\nkind: feature\nprio: 1\n"
                "status: in_progress\nowner: mallory\n---\n## Goal\nC works.\n\n## Acceptance criteria\n"
                "- [ ] c works\n")
        p = sh(ag, PY, "dashboard/taskedit.py", "c", "--create", env=self.env(ag, "agent-1"), input=text)
        self.assertIn("CREATED c: pushed to origin/board", p.stdout, p.stdout + p.stderr)
        board = self.remote("rev-parse", "board").stdout.strip()
        self.assertEqual(self.remote("rev-parse", f"{board}~1").stdout.strip(), board0)  # exactly one commit
        self.assertEqual(self.remote("diff-tree", "--no-commit-id", "--name-only", "-r", board).stdout.split(),
                         ["tasks/c.md"])
        self.assertIn("new task: c by agent-1", self.remote("log", "-1", "--format=%s", "board").stdout)
        c = self.on_remote("board", "tasks/c.md")
        self.assertEqual(field(c, "title"), "Task C")
        self.assertEqual(field(c, "deps"), "[a, b]")
        self.assertEqual(field(c, "touches"), "[src/c.py]")
        self.assertEqual(field(c, "status"), "todo")  # never taken from the file
        self.assertEqual(field(c, "owner"), "")
        self.assertIn("## Goal\nC works.", c)
        self.assertIn("- [ ] c works", c)
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertIsNone(self.on_remote("main", "tasks/c.md"))
        self.assertFalse((ag / "tasks").exists())  # no tasks/ folder on the agent's branch
        sh(self.w, "git", "fetch", "-q")
        self.assertIn("title: Task C", self.tp(self.w, "show", "c").stdout)  # another clone sees it complete
        for tid in ("c", "a"):  # just created, and one that came with the migration
            p = sh(ag, PY, "dashboard/taskedit.py", tid, "--create", env=self.env(ag, "agent-1"),
                   input="---\ntitle: Again\n---\n", check=False)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(f"REFUSED: a task '{tid}' exists already", p.stderr)
        self.assertEqual(self.remote("rev-parse", "board").stdout.strip(), board)  # the refusals pushed nothing
        self.assertEqual(field(self.on_remote("board", "tasks/c.md"), "title"), "Task C")

    def test_agents_md_step7_heredoc_run_by_bash_creates_the_task(self):
        """board-docs-heredoc: the `taskedit.py <id> --create <<'EOF'` block in AGENTS.md step 7, with its
        placeholders filled in and run by bash exactly as written in the raw file (no indentation stripped),
        creates the whole task on `board` (no scratch file)."""
        self.migrate()
        ag = self.clone("ag", "agent-1")
        doc = (SRC / "AGENTS.md").read_text(encoding="utf-8")
        m = re.search(r"^```\n(python dashboard/taskedit\.py <id> --create <<'EOF'\n.*?\nEOF)\n```$", doc, re.S | re.M)
        self.assertIsNotNone(m, "AGENTS.md step 7 has no taskedit --create heredoc block")
        cmd = m.group(1)  # verbatim: the raw AGENTS.md text must be copy-paste safe
        for old, new in (("<id>", "h"), ("<title>", "Heredoc task"), ("<folders/files>", "src/h.py")):
            cmd = cmd.replace(old, new)
        p = sh(ag, "bash", "-c", cmd, env=self.env(ag, "agent-1"))
        self.assertIn("CREATED h: pushed to origin/board", p.stdout, p.stdout + p.stderr)
        h = self.on_remote("board", "tasks/h.md")
        self.assertEqual(field(h, "title"), "Heredoc task")
        self.assertEqual(field(h, "deps"), "[a, b]")
        self.assertEqual(field(h, "touches"), "[src/h.py]")
        self.assertEqual(field(h, "status"), "todo")
        self.assertIn("templates/kinds/<kind>.md", h)
        self.assertNotIn("EOF", h)
        self.assertEqual(sh(ag, "git", "status", "--porcelain").stdout, "")  # no scratch file in the clone

    def test_agents_md_step7_heredoc_with_kind_chore_creates_a_chore(self):
        """board-docs-heredoc: the Chores section sends agents on a migrated board to step 7 with `kind: chore`;
        the step 7 heredoc with that optional front matter line added creates a chore on `board`."""
        self.migrate()
        ag = self.clone("ag", "agent-1")
        doc = (SRC / "AGENTS.md").read_text(encoding="utf-8")
        m = re.search(r"^```\n(python dashboard/taskedit\.py <id> --create <<'EOF'\n.*?\nEOF)\n```$", doc, re.S | re.M)
        self.assertIsNotNone(m, "AGENTS.md step 7 has no taskedit --create heredoc block")
        cmd = m.group(1)  # verbatim: the raw AGENTS.md text must be copy-paste safe
        for old, new in (("<id>", "k"), ("<title>", "Chore K"), ("<folders/files>", "src/k.py"),
                         ("deps: [a, b]", "deps: []\nkind: chore")):
            cmd = cmd.replace(old, new)
        p = sh(ag, "bash", "-c", cmd, env=self.env(ag, "agent-1"))
        self.assertIn("CREATED k: pushed to origin/board", p.stdout, p.stdout + p.stderr)
        k = self.on_remote("board", "tasks/k.md")
        self.assertEqual(field(k, "title"), "Chore K")
        self.assertEqual(field(k, "kind"), "chore")
        self.assertEqual(field(k, "status"), "todo")
        sh(self.w, "git", "fetch", "-q")
        self.assertIn("kind: chore", self.tp(self.w, "show", "k").stdout)

    def test_new_whose_push_keeps_failing_is_a_push_failure_not_a_lost_race(self):
        """A push that fails for another reason than a race (here: the push URL is unreachable, fetches
        still work) is retried with a pause and then reported as PUSH FAILED, not as a lost race."""
        self.migrate()
        board0 = self.remote("rev-parse", "board").stdout.strip()
        sh(self.w, "git", "config", "remote.origin.pushurl", str(self.tmp / "missing.git"))
        t0 = time.time()
        p = self.tp(self.w, "new", "c", "Task C", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("PUSH FAILED", p.stderr, p.stdout + p.stderr)
        self.assertNotIn("lost the push race", p.stderr)
        self.assertGreaterEqual(time.time() - t0, 4 * 2)  # RETRY_PAUSE between the 5 tries
        self.assertEqual(self.remote("rev-parse", "board").stdout.strip(), board0)
        sh(self.w, "git", "config", "--unset", "remote.origin.pushurl")
        self.assertIn("created c", self.tp(self.w, "new", "c", "Task C").stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/c.md"), "title"), "Task C")

    def test_new_that_loses_every_race_is_busy_not_a_push_failure(self):
        """Another agent's board push lands during each of our 5 tries (a hook moves `board` on every push):
        that is a lost race, so new says BUSY with the race hint (agents.py retries it), without the pause
        meant for push failures, and leaves no push failure behind for the runner."""
        self.migrate()
        remote_git = self.tmp / "remote.git"
        hook = remote_git / "hooks" / "pre-receive"
        hook.write_text("""#!/bin/sh
unset GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
while read old new ref; do
  if [ "$ref" = refs/heads/board ]; then
    echo x >> races
    c=$(git commit-tree "refs/heads/board^{tree}" -p refs/heads/board -m "another agent's board change")
    git update-ref refs/heads/board "$c"
  fi
done
exit 0
""")
        hook.chmod(0o755)
        t0 = time.time()
        p = self.tp(self.w, "new", "c", "Task C", check=False)
        secs = time.time() - t0
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("BUSY", p.stderr, p.stdout + p.stderr)
        self.assertIn("lost the push race", p.stderr)  # RACE_HINT: what agents.py looks for to retry
        self.assertNotIn("PUSH FAILED", p.stderr)
        self.assertEqual((remote_git / "races").read_text().count("x"), 5)
        self.assertLess(secs, 4 * 2)  # no RETRY_PAUSE (2 s) between lost races
        self.assertIsNone(self.on_remote("board", "tasks/c.md"))
        failure = sh(self.w, "git", "rev-parse", "--git-path", "tfp-push-failed").stdout.strip()
        self.assertFalse((self.w / failure).exists())
        hook.unlink()
        self.assertIn("created c", self.tp(self.w, "new", "c", "Task C").stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/c.md"), "title"), "Task C")

    def test_dashboard_save_task_says_where_the_edit_goes(self):
        """The dashboard's task editor names tasks/<id>.md on an unmigrated board, the board branch (not a
        tasks/ folder) once migrated."""
        code = ("import sys; from pathlib import Path; sys.path.insert(0, 'dashboard'); import server; "
                "server.load_modules(Path('.').resolve()); "
                "print(server.build('save_task', {'id': 'b', 'text': 'x'}, None)['display'])")
        p = sh(self.w, PY, "-c", code, env=self.env(self.w))
        self.assertEqual(p.stdout.strip(), "edit tasks/b.md, commit and push it")
        self.migrate()
        p = sh(self.w, PY, "-c", code, env=self.env(self.w))
        self.assertEqual(p.stdout.strip(), "edit b on branch origin/board and push it")

    def test_board_writes_leave_the_agents_branch_index_and_working_tree_alone(self):
        """Writes are plumbing commits on `board` (no checkout, a private index): the agent's staged and
        unstaged work, its branch and its HEAD are exactly as before, and main gets nothing."""
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.tp(ag, "claim", "a", who="agent-1")
        head0 = sh(ag, "git", "rev-parse", "HEAD").stdout.strip()
        main0 = self.remote("rev-parse", "main").stdout.strip()
        (ag / "staged.txt").write_text("staged work\n")
        sh(ag, "git", "add", "staged.txt")
        (ag / "loose.txt").write_text("not staged\n")
        self.tp(ag, "verify", "a", "1", "ran it -> ok", who="agent-1")
        self.tp(ag, "assume", "a", "picked the simple option", who="agent-1")
        self.assertIn("- [x] a works", self.on_remote("board", "tasks/a.md"))
        self.assertIn("ASSUMPTION", self.on_remote("board", "tasks/a.md"))
        self.assertEqual(sh(ag, "git", "diff", "--cached", "--name-only").stdout.split(), ["staged.txt"])
        self.assertEqual(sh(ag, "git", "rev-parse", "HEAD").stdout.strip(), head0)
        self.assertEqual(sh(ag, "git", "rev-parse", "--abbrev-ref", "HEAD").stdout.strip(), "main")
        self.assertEqual((ag / "loose.txt").read_text(), "not staged\n")
        self.assertFalse((ag / "tasks").exists())  # the board is never checked out into the clone
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        leftovers = list((ag / ".git").glob("tfp-board-index*"))
        self.assertEqual(leftovers, [])  # the private index is removed after each write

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

    def test_concurrent_claims_of_different_tasks_all_land(self):
        """Compare-and-swap without losing writes: claims of different tasks race on `board`, a loser of
        the push race retries on the winner's state and still gets its own task; every claim is kept."""
        self.migrate()
        self.tp(self.w, "new", "c", "Task C")
        self.tp(self.w, "new", "d", "Task D")
        wanted = ["a", "c", "d"]
        clones = [self.clone(f"ag{i}", f"agent-{i}") for i in range(len(wanted))]
        with ThreadPoolExecutor(len(clones)) as ex:
            res = list(ex.map(lambda i: self.tp(clones[i], "claim", wanted[i], who=f"agent-{i}", check=False),
                              range(len(clones))))
        for i, p in enumerate(res):
            self.assertIn(f"CLAIMED {wanted[i]}", p.stdout, p.stdout + p.stderr)
            self.assertEqual(field(self.on_remote("board", f"tasks/{wanted[i]}.md"), "owner"), f"agent-{i}")
        log = self.remote("log", "--format=%s", "board").stdout
        self.assertEqual(sum(log.count(f"claim: {t} by") for t in wanted), 3)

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


def race_hook(remote_git, branch, winner, before):
    """A pre-receive hook that, on the first push to `branch`, moves it from `before` to `winner` (another
    agent's push landing during ours), so our push loses the compare-and-swap exactly once."""
    hook = remote_git / "hooks" / "pre-receive"
    hook.write_text(f"""#!/bin/sh
unset GIT_QUARANTINE_PATH
while read old new ref; do
  if [ "$ref" = refs/heads/{branch} ] && [ ! -f raced-{branch} ]; then
    touch raced-{branch}
    git update-ref refs/heads/{branch} {winner} {before}
  fi
done
exit 0
""")
    hook.chmod(0o755)


class DoneOnBoard(Project):
    """`done` on a migrated board: code to main (fast-forward, retested if main moved), status to `board`."""

    def claimed_with_code(self, who="agent-1"):
        self.migrate()
        ag = self.clone("ag", who)
        self.tp(ag, "claim", "a", who=who)
        self.tp(ag, "verify", "a", "1", "ran it -> ok", who=who)
        (ag / "code.txt").write_text("code\n")
        sh(ag, "git", "add", "code.txt")
        sh(ag, "git", "commit", "-qm", "code for a")
        return ag

    def other_code_on_main(self, name="other"):
        """Another agent's finished code lands on main; returns (main before, main after)."""
        o = self.clone(name, "agent-9")
        before = self.remote("rev-parse", "main").stdout.strip()
        (o / f"{name}.txt").write_text("other\n")
        sh(o, "git", "add", f"{name}.txt")
        sh(o, "git", "commit", "-qm", f"code of {name}")
        sh(o, "git", "push", "-q", "origin", "main")
        return before, self.remote("rev-parse", "main").stdout.strip()

    def check_env(self, ag, script):
        runs = self.tmp / "runs"
        return {**self.env(ag, "agent-1"), "TASK_CHECK": f"echo run >> {runs}; {script}"}, runs

    def test_main_moving_during_the_check_triggers_a_retest(self):
        ag = self.claimed_with_code()
        o = self.clone("o", "agent-9")
        (o / "o.txt").write_text("other\n")
        sh(o, "git", "add", "o.txt")
        sh(o, "git", "commit", "-qm", "code of o")
        env, runs = self.check_env(ag, f"[ -f {self.tmp}/moved ] || {{ touch {self.tmp}/moved; "
                                        f"git -C {o} push -q origin main; }}")
        p = sh(ag, PY, "tasks.py", "done", "a", env=env, check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("main changed while checking; checking again", p.stdout)
        self.assertIn("DONE a", p.stdout)
        self.assertEqual(runs.read_text().count("run"), 2)  # the merged result was checked again
        log = self.remote("log", "--format=%s", "main").stdout.split("\n")
        self.assertEqual(log[:2], ["code for a", "code of o"])  # rebased on the other code, fast-forward
        board = self.on_remote("board", "tasks/a.md")
        self.assertEqual(field(board, "status"), "done")
        self.assertIn(f"passed in", board)
        self.assertIn(self.remote("rev-parse", "main").stdout.strip()[:9], board)  # the note names what was checked
        self.assertIsNone(self.on_remote("main", "tasks/a.md"))

    def test_code_push_losing_the_race_is_retested_not_pushed_unchecked(self):
        """main moves between the check and our code push (a hook makes it happen on the push itself): the
        push is refused without force, done catches up and checks the new merged result before pushing."""
        ag = self.claimed_with_code()
        before, winner = self.other_code_on_main()
        self.remote("update-ref", "refs/heads/main", before)
        race_hook(self.tmp / "remote.git", "main", winner, before)
        env, runs = self.check_env(ag, "true")
        p = sh(ag, PY, "tasks.py", "done", "a", env=env, check=False)
        self.assertTrue((self.tmp / "remote.git" / "raced-main").exists())
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("checking again", p.stdout)
        self.assertEqual(runs.read_text().count("run"), 2)
        self.assertEqual(self.remote("log", "--format=%s", "-2", "main").stdout.split("\n")[:2],
                         ["code for a", "code of other"])
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "done")
        self.assertEqual(self.remote("log", "--format=%s", "board").stdout.count("done: a by"), 1)

    def test_board_push_losing_the_race_lands_neither_then_both_on_retry(self):
        """Code and status go to main and `board` in one --atomic push: when the board side loses a race,
        the code does not land either; the retry (on the winner's board) lands both."""
        ag = self.claimed_with_code()
        main0 = self.remote("rev-parse", "main").stdout.strip()
        before = self.remote("rev-parse", "board").stdout.strip()
        self.tp(self.w, "new", "c", "Task C")  # another change lands on `board` during our done
        winner = self.remote("rev-parse", "board").stdout.strip()
        self.remote("update-ref", "refs/heads/board", before)
        sh(ag, "git", "fetch", "-q")
        remote_git = self.tmp / "remote.git"
        hook = remote_git / "hooks" / "pre-receive"
        hook.write_text(f"""#!/bin/sh
unset GIT_QUARANTINE_PATH
while read old new ref; do
  echo "$ref" >> pushed-refs
  if [ "$ref" = refs/heads/board ]; then
    if [ ! -f raced-board ]; then
      touch raced-board
      git update-ref refs/heads/board {winner} {before}
    else
      git rev-parse refs/heads/main > main-at-retry
    fi
  fi
done
exit 0
""")
        hook.chmod(0o755)
        p = self.tp(ag, "done", "a", "--skip-check", who="agent-1", check=False)
        self.assertTrue((remote_git / "raced-board").exists())
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("DONE a", p.stdout)
        refs = (remote_git / "pushed-refs").read_text().split()
        self.assertEqual(refs.count("refs/heads/main"), 2, refs)  # both attempts pushed code and status together
        self.assertEqual(refs.count("refs/heads/board"), 2, refs)
        self.assertEqual((remote_git / "main-at-retry").read_text().strip(), main0)  # the losing attempt landed no code
        self.assertEqual(self.remote("log", "--format=%s", "-1", "main").stdout.strip(), "code for a")
        self.assertEqual(self.remote("log", "--format=%s", "main").stdout.count("code for a"), 1)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "done")
        self.assertEqual(field(self.on_remote("board", "tasks/c.md"), "title"), "Task C")  # the winner's change stays
        self.assertEqual(self.remote("rev-parse", "board~1").stdout.strip(), winner)

    def test_done_whose_push_is_refused_lands_no_code_and_works_once_allowed(self):
        """The remote refuses the push (a hook declines it): with code and status in one --atomic push, main
        gets no code without the status, the task stays in_progress and `done` says nothing changed. Once the
        remote accepts pushes again, done lands both."""
        ag = self.claimed_with_code()
        main0 = self.remote("rev-parse", "main").stdout.strip()
        board0 = self.remote("rev-parse", "board").stdout.strip()
        hook = self.tmp / "remote.git" / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\necho 'board is closed' >&2\nexit 1\n")
        hook.chmod(0o755)
        p = self.tp(ag, "done", "a", "--skip-check", who="agent-1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("PUSH FAILED", p.stderr, p.stdout + p.stderr)
        self.assertIn("Nothing changed on the board", p.stderr)
        self.assertNotIn("DONE a", p.stdout)
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertEqual(self.remote("rev-parse", "board").stdout.strip(), board0)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "in_progress")
        hook.unlink()
        p = self.tp(ag, "done", "a", "--skip-check", who="agent-1", check=False)
        self.assertIn("DONE a", p.stdout, p.stdout + p.stderr)
        self.assertEqual(self.remote("log", "--format=%s", "-1", "main").stdout.strip(), "code for a")
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "done")
        self.assertEqual(self.remote("log", "--format=%s", "board").stdout.count("done: a by"), 1)

    def test_done_without_new_code_changes_only_the_board(self):
        """Nothing to push to main (HEAD is main): done lands the status on `board` alone, main stays."""
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.tp(ag, "claim", "a", who="agent-1")
        self.tp(ag, "verify", "a", "1", "ran it -> ok", who="agent-1")
        main0 = self.remote("rev-parse", "main").stdout.strip()
        p = self.tp(ag, "done", "a", "--skip-check", who="agent-1", check=False)
        self.assertIn("DONE a", p.stdout, p.stdout + p.stderr)
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "done")
        self.assertIsNone(self.on_remote("main", "tasks/a.md"))

    def test_done_with_a_tasks_folder_on_the_branch_is_refused_and_keeps_the_board_migrated(self):
        """A tasks/ folder back on the agent's branch (an old `new` commit replayed by a rebase, a task file
        made by hand) would un-migrate the project once it reached main: done refuses before the check and
        pushes nothing; with the folder removed, done works."""
        ag = self.claimed_with_code()
        (ag / "tasks").mkdir()
        (ag / "tasks" / "x.md").write_text("---\nid: x\nstatus: todo\n---\n# x\n")
        sh(ag, "git", "add", "tasks/x.md")
        sh(ag, "git", "commit", "-qm", "new task: x (old style)")
        main0 = self.remote("rev-parse", "main").stdout.strip()
        board0 = self.remote("rev-parse", "board").stdout.strip()
        env, runs = self.check_env(ag, "true")
        p = sh(ag, PY, "tasks.py", "done", "a", env=env, check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED", p.stderr)
        self.assertIn("tasks/ folder", p.stderr)
        self.assertIn("git rm -r -q tasks", p.stderr)
        self.assertIn("origin/board", p.stderr)
        self.assertFalse(runs.exists())  # refused before running the check
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertEqual(self.remote("rev-parse", "board").stdout.strip(), board0)
        self.assertIsNone(self.on_remote("main", "tasks/x.md"))
        self.assertIn("board on branch origin/board", self.tp(self.w, "board", "where").stdout)
        sh(ag, "git", "rm", "-r", "-q", "tasks")
        sh(ag, "git", "commit", "-qm", "tasks/ belongs on the board")
        p = sh(ag, PY, "tasks.py", "done", "a", env=env, check=False)
        self.assertIn("DONE a", p.stdout, p.stdout + p.stderr)
        self.assertIsNone(self.on_remote("main", "tasks/x.md"))
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "done")
        self.assertIn("board on branch origin/board", self.tp(self.w, "board", "where").stdout)

    def test_done_force_and_skip_check_do_not_bypass_the_tasks_folder_refusal(self):
        """--force and --skip-check skip criteria and the check, not the tasks/ refusal: main and board stay."""
        ag = self.claimed_with_code()
        (ag / "tasks").mkdir()
        (ag / "tasks" / "x.md").write_text("---\nid: x\nstatus: todo\n---\n# x\n")
        sh(ag, "git", "add", "tasks/x.md")
        sh(ag, "git", "commit", "-qm", "new task: x (old style)")
        main0 = self.remote("rev-parse", "main").stdout.strip()
        board0 = self.remote("rev-parse", "board").stdout.strip()
        p = self.tp(ag, "done", "a", "--force", "--skip-check", who="agent-1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED", p.stderr, p.stdout + p.stderr)
        self.assertIn("tasks/ folder", p.stderr)
        self.assertNotIn("DONE a", p.stdout)
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertEqual(self.remote("rev-parse", "board").stdout.strip(), board0)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "in_progress")

    def test_tasks_folder_committed_during_the_check_is_never_pushed_to_main(self):
        """A tasks/ folder that appears on the branch after done's first look (here: the check commits one)
        is caught by the push itself: nothing reaches main or `board`, the board stays migrated."""
        ag = self.claimed_with_code()
        main0 = self.remote("rev-parse", "main").stdout.strip()
        board0 = self.remote("rev-parse", "board").stdout.strip()
        marker = self.tmp / "stray-made"
        env, runs = self.check_env(ag, f"[ -f {marker} ] || {{ touch {marker}; mkdir -p tasks; "
                                        "printf -- '---\\nstatus: todo\\n---\\n' > tasks/x.md; "
                                        "git add tasks/x.md; git commit -qm stray; }")
        p = sh(ag, PY, "tasks.py", "done", "a", env=env, check=False)
        self.assertTrue(marker.exists())
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertIn("REFUSED", p.stderr, p.stdout + p.stderr)
        self.assertIn("tasks/ folder", p.stderr)
        self.assertNotIn("DONE a", p.stdout)
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertEqual(self.remote("rev-parse", "board").stdout.strip(), board0)
        self.assertIsNone(self.on_remote("main", "tasks/x.md"))
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "in_progress")
        self.assertIn("board on branch origin/board", self.tp(self.w, "board", "where").stdout)

    def test_done_by_someone_else_is_refused_and_pushes_no_code(self):
        ag = self.claimed_with_code()
        main0 = self.remote("rev-parse", "main").stdout.strip()
        p = self.tp(ag, "done", "a", "--skip-check", who="intruder", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED", p.stderr)
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "in_progress")


CONTRACT = next((p for p in (SRC / "templates" / "quality" / "QUALITY.md", SRC / "docs" / "QUALITY.md")
                 if p.exists()), None)
FILLER = "Checked every acceptance criterion against the diff and the spec; commands and results below. " * 3


@unittest.skipUnless(CONTRACT, "no quality contract template in this checkout")
class QualityGateOnBoard(Project):
    """The review-evidence gate (docs/QUALITY.md on main) with the board on its own branch: evidence is
    committed with the code on main, the planned exemption is read from the claim commit on `board`."""

    def setUp(self):
        super().setUp()
        (self.w / "docs").mkdir()
        shutil.copy(CONTRACT, self.w / "docs" / "QUALITY.md")
        self.tp(self.w, "new", "c", "Write the ADR", "--quality-exempt", "documentation only")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "gate on")
        sh(self.w, "git", "push", "-q")

    def evidence(self, d, tid):
        r = d / "reviews" / tid
        r.mkdir(parents=True)
        for name, section in (("tests.md", "## Coverage"), ("review.md", "## Review conclusion")):
            (r / name).write_text(f"# Report\n\nTask: {tid}\n\n{FILLER}\n\n{section}\n\nAll good.\n")
        q = dict(schema=1, task=tid, reviewed_revision=sh(d, "git", "rev-parse", "HEAD").stdout.strip(),
                 helpers={"test-writer": {"status": "completed", "report": f"reviews/{tid}/tests.md"},
                          "code-reviewer": {"status": "completed", "report": f"reviews/{tid}/review.md"},
                          "fixer": {"status": "not_required", "reason": "no findings"}},
                 fixes_required=False, findings=[], validation=[{"command": "true", "result": "pass"}])
        (r / "quality.json").write_text(json.dumps(q))
        sh(d, "git", "add", "-A")
        sh(d, "git", "commit", "-qm", f"{tid}: review evidence")

    def test_evidence_is_required_and_then_accepted(self):
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.tp(ag, "claim", "a", who="agent-1")
        self.tp(ag, "verify", "a", "1", "ran it -> ok", who="agent-1")
        (ag / "code.txt").write_text("code\n")
        sh(ag, "git", "add", "code.txt")
        sh(ag, "git", "commit", "-qm", "code for a")
        p = self.tp(ag, "done", "a", "--skip-check", who="agent-1", check=False)
        self.assertIn("reviews/a/quality.json is missing", p.stderr)
        self.assertIsNone(self.on_remote("main", "code.txt"))
        self.evidence(ag, "a")
        self.assertIn("DONE a", self.tp(ag, "done", "a", "--skip-check", who="agent-1").stdout)
        self.assertIsNotNone(self.on_remote("main", "reviews/a/quality.json"))
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "status"), "done")

    def test_planned_exemption_is_read_from_the_claim_on_the_board(self):
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.tp(ag, "claim", "c", who="agent-1")
        (ag / "adr.md").write_text("decision\n")
        sh(ag, "git", "add", "adr.md")
        sh(ag, "git", "commit", "-qm", "adr")
        p = self.tp(ag, "done", "c", "--skip-check", who="agent-1", check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("quality gate: c is exempt (documentation only)", p.stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/c.md"), "status"), "done")

    def test_exemption_claimed_before_the_migration_still_counts(self):
        """The board commit's parent is main: a claim recorded on main before `board init` stays readable."""
        ag = self.clone("ag", "agent-1")
        self.tp(ag, "claim", "c", who="agent-1")
        sh(self.w, "git", "pull", "-q", "--rebase")
        self.migrate()
        sh(ag, "git", "pull", "-q", "--rebase")
        (ag / "adr.md").write_text("decision\n")
        sh(ag, "git", "add", "adr.md")
        sh(ag, "git", "commit", "-qm", "adr")
        p = self.tp(ag, "done", "c", "--skip-check", who="agent-1", check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("c is exempt", p.stdout)

    def test_exemption_added_after_the_claim_does_not_count(self):
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.tp(ag, "claim", "a", who="agent-1")
        self.tp(ag, "verify", "a", "1", "ran it -> ok", who="agent-1")
        # the worker hand-edits its own task on the board branch (taskedit refuses tasks in progress)
        hand = self.clone("hand", "agent-1")
        sh(hand, "git", "checkout", "-q", "-b", "edit", "origin/board")
        f = hand / "tasks" / "a.md"
        f.write_text(f.read_text().replace("prio:", "quality: exempt\nquality_reason: trust me\nprio:", 1))
        sh(hand, "git", "commit", "-qam", "a: exempt myself")
        sh(hand, "git", "push", "-q", "origin", "edit:board")
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "quality"), "exempt")
        (ag / "code.txt").write_text("code\n")
        sh(ag, "git", "add", "code.txt")
        sh(ag, "git", "commit", "-qm", "code for a")
        p = self.tp(ag, "done", "a", "--skip-check", who="agent-1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("was not classified so", p.stderr)
        self.assertIsNone(self.on_remote("main", "code.txt"))


class GiveBackOnBoard(Project):
    """redo, split, hold, unhold, drop, undrop on a migrated board: task changes to `board`, work to wip/."""

    def claim_with_work(self, ag, tid="a"):
        self.tp(ag, "claim", tid, who="agent-1")
        (ag / "work.txt").write_text("half\n")
        sh(ag, "git", "add", "work.txt")
        sh(ag, "git", "commit", "-qm", f"half of {tid}")

    def test_redo_saves_the_attempt_and_keeps_the_task(self):
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.claim_with_work(ag)
        main0 = self.remote("rev-parse", "main").stdout.strip()
        p = self.tp(ag, "redo", "a", who="agent-1", check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("REDO a", p.stdout)
        self.assertEqual(self.on_remote("wip/a-attempt1", "work.txt"), "half\n")
        board = self.on_remote("board", "tasks/a.md")
        self.assertEqual(field(board, "attempts"), "2")
        self.assertEqual(field(board, "owner"), "agent-1")
        self.assertEqual(field(board, "status"), "in_progress")
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertEqual(sh(ag, "git", "rev-parse", "HEAD").stdout.strip(), main0)  # clone reset to main
        self.assertFalse((ag / "tasks").exists())

    def test_redo_of_a_task_owned_by_another_agent_is_refused(self):
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.claim_with_work(ag)
        p = self.tp(ag, "redo", "a", who="agent-2", check=False)
        self.assertIn("REFUSED", p.stderr)
        self.assertNotIn("wip/a-attempt1", self.remote("branch", "--list").stdout)

    def test_split_writes_subtasks_to_the_board_and_work_to_wip(self):
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.claim_with_work(ag)
        plan = self.tmp / "split.md"
        plan.write_text("## a1: First half\n- [ ] one\n## a2: Second half\ndeps: a1\n- [ ] two\n")
        p = self.tp(ag, "split", "a", "--from", str(plan), "--note", "half done", who="agent-1", check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("SPLIT a into a1, a2", p.stdout)
        a = self.on_remote("board", "tasks/a.md")
        self.assertEqual(field(a, "status"), "todo")
        self.assertEqual(field(a, "deps"), "[a1, a2]")
        self.assertEqual(field(self.on_remote("board", "tasks/a1.md"), "parent"), "a")
        self.assertEqual(field(self.on_remote("board", "tasks/a2.md"), "deps"), "[a1]")
        self.assertIn("split: a by agent-1", self.remote("log", "-1", "--format=%s", "board").stdout)
        self.assertEqual(self.remote("show", "--name-only", "--format=", "board").stdout.split(),
                         ["tasks/a.md", "tasks/a1.md", "tasks/a2.md"])  # one commit with all three
        self.assertEqual(self.on_remote("wip/a", "work.txt"), "half\n")
        self.assertIsNone(self.on_remote("main", "work.txt"))
        self.assertIsNone(self.on_remote("main", "tasks/a1.md"))
        self.assertIn("a1 ", self.tp(ag, "next").stdout)

    def test_hold_unhold_drop_undrop(self):
        self.migrate()
        main0 = self.remote("rev-parse", "main").stdout.strip()
        self.assertIn("ON HOLD b", self.tp(self.w, "hold", "b", "needs a decision").stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/b.md"), "hold"), "needs a decision")
        self.assertIn("UNHELD b", self.tp(self.w, "unhold", "b").stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/b.md"), "hold"), "")
        ag = self.clone("ag", "agent-1")
        self.claim_with_work(ag)
        self.assertIn("ON HOLD a", self.tp(ag, "hold", "a", "stuck", who="agent-1").stdout)
        a = self.on_remote("board", "tasks/a.md")
        self.assertEqual((field(a, "status"), field(a, "owner"), field(a, "hold")), ("todo", "", "stuck"))
        self.assertEqual(self.on_remote("wip/a", "work.txt"), "half\n")
        self.assertIn("DROPPED b", self.tp(self.w, "drop", "b", "--note", "not wanted").stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/b.md"), "status"), "dropped")
        self.assertIn("dropped already", self.tp(self.w, "drop", "b", "--note", "x", check=False).stderr)
        self.assertIn("UNDROPPED b", self.tp(self.w, "undrop", "b").stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/b.md"), "status"), "todo")
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)  # none of it touched main

    def test_drop_hint_points_at_the_board_not_at_a_tasks_folder(self):
        """Dropping a task others depend on asks a human to edit their deps: on a migrated board, not by
        committing tasks/ to main (that would un-migrate the project)."""
        self.migrate()
        out = self.tp(self.w, "drop", "a", "--note", "not wanted").stdout
        self.assertIn("now wait for a human: b", out)
        self.assertIn("origin/board", out)
        self.assertIn("taskedit.py", out)
        self.assertNotIn("commit and push", out)

    def test_board_edit_recipe_from_the_drop_hint_updates_deps_on_the_board(self):
        """The edit recipe the hints give (show > file, edit, taskedit.py < file) really edits the task on
        `board`, and main gets no tasks/ folder."""
        self.migrate()
        self.tp(self.w, "drop", "a", "--note", "not wanted")
        self.assertIn("b: depends on dropped a", self.tp(self.w, "status").stdout)
        main0 = self.remote("rev-parse", "main").stdout.strip()
        text = self.tp(self.w, "show", "b").stdout
        text = re.sub(r"^deps:.*$", "deps: []", text, count=1, flags=re.M)
        p = sh(self.w, PY, "dashboard/taskedit.py", "b", env=self.env(self.w), input=text)
        self.assertIn("SAVED b", p.stdout, p.stdout + p.stderr)
        self.assertEqual(field(self.on_remote("board", "tasks/b.md"), "deps"), "[]")
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertIsNone(self.on_remote("main", "tasks/b.md"))
        self.assertNotIn("depends on dropped", self.tp(self.w, "status").stdout)  # no longer waits for a human

    def test_graph_and_status_read_the_board_branch(self):
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.tp(ag, "claim", "a", who="agent-1")
        sh(self.w, "git", "fetch", "-q")
        self.assertIn("wrote BOARD.md", self.tp(self.w, "graph").stdout)
        self.assertIn("| a | in_progress | agent-1 |", (self.w / "BOARD.md").read_text())
        self.assertIn("agent-1", (self.w / "board.html").read_text())
        self.assertRegex(self.tp(self.w, "list").stdout, r"a\s+in_progress")
        self.assertIn("no such task", self.tp(self.w, "show", "zzz", check=False).stderr)


class StaleClone(Project):
    def test_clone_made_before_the_migration_follows_the_board(self):
        """An agent's clone from before `board init` still has tasks/ on its main: after its next fetch it
        reads and writes the board branch, and catching up with main removes its tasks/."""
        old = self.clone("old", "agent-1")
        self.migrate()
        self.assertIn("CLAIMED a", self.tp(old, "claim", "a", who="agent-1").stdout)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "owner"), "agent-1")
        self.assertFalse((old / "tasks").exists())
        self.assertIsNone(self.on_remote("main", "tasks/a.md"))

    def test_watch_in_a_clone_that_has_not_fetched_the_migration(self):
        """watch fetches before it picks the ref, so a clone that has not seen the migration yet shows the
        board branch at once, not main's (now empty) tasks/."""
        old = self.clone("old", "agent-1")
        self.migrate()
        self.assertIn("watching origin/board", self.tp(old, "watch", "--once").stdout)

    def test_dashboard_in_a_clone_that_has_not_fetched_the_migration(self):
        """The dashboard server fetches before it picks the ref (CR-7): its first refresh in a clone from
        before `board init` shows the board branch with every task, not main's emptied tasks/."""
        old = self.clone("old", "agent-1")
        self.migrate()
        self.tp(self.w, "claim", "a", who="human")
        code = ("import sys; from pathlib import Path; sys.path.insert(0, 'dashboard'); import server; "
                "server.load_modules(Path('.').resolve()); b = server.Board(20); b.refresh(); "
                "print(b.ref(), b.error); print(sorted((t['id'], t['status']) for t in b.data['tasks']))")
        p = sh(old, PY, "-c", code, env=self.env(old), check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("origin/board None", p.stdout)
        self.assertIn("[('a', 'in_progress'), ('b', 'todo')]", p.stdout)

    def test_branch_without_upstream_still_fetches_the_board(self):
        """A local branch with no upstream: writes go to origin/board, so reads and retries must fetch it,
        or a stale copy loses every compare-and-swap (BUSY) instead of seeing the winner."""
        self.migrate()
        ag = self.clone("ag", "agent-1")
        sh(ag, "git", "checkout", "-q", "--no-track", "-b", "feature", "origin/main")
        self.assertNotEqual(sh(ag, "git", "rev-parse", "--abbrev-ref", "@{u}", check=False).returncode, 0)
        other = self.clone("other", "agent-2")
        self.tp(other, "claim", "a", who="agent-2")  # ag's origin/board is stale now
        p = self.tp(ag, "claim", "a", who="agent-1", check=False)
        self.assertIn("LOST RACE: a is already in_progress (owner: agent-2)", p.stderr, p.stdout + p.stderr)
        self.assertNotIn("BUSY", p.stderr)
        self.assertEqual(field(self.on_remote("board", "tasks/a.md"), "owner"), "agent-2")


class NoRemote(unittest.TestCase):
    """A project without a remote: `board init` makes a local branch `board`, writes are local CAS commits."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tfp-board-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = self.tmp / "w"
        sh(self.tmp, "git", "init", "-q", "-b", "main", "w")
        sh(self.w, "git", "config", "user.name", "human")
        sh(self.w, "git", "config", "user.email", "human@x")
        shutil.copy(SRC / "tasks.py", self.w / "tasks.py")
        shutil.copy(SRC / "board.py", self.w / "board.py")
        self.tp("new", "a", "Task A")
        f = self.w / "tasks" / "a.md"
        f.write_text(f.read_text().replace("- [ ] \n", "- [ ] a works\n"))
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")

    def tp(self, *a, who="agent-1", check=True):
        e = {k: v for k, v in os.environ.items() if not k.startswith("TASK")}
        e.update(TASKS_ROOT=str(self.w), TASK_OWNER=who)
        return sh(self.w, PY, "tasks.py", *a, env=e, check=check)

    def at(self, ref, path):
        p = sh(self.w, "git", "show", f"{ref}:{path}", check=False)
        return p.stdout if p.returncode == 0 else None

    def test_local_board_branch_round_trip(self):
        head0 = sh(self.w, "git", "rev-parse", "HEAD").stdout.strip()
        self.assertIn("MIGRATED", self.tp("board", "init").stdout)
        self.assertEqual(sh(self.w, "git", "rev-parse", "board~1").stdout.strip(), head0)
        self.assertEqual(sh(self.w, "git", "rev-parse", "main~1").stdout.strip(), head0)
        self.assertIsNone(self.at("main", "tasks/a.md"))
        self.assertIn("board on branch board", self.tp("board", "where").stdout)
        self.assertIn("CLAIMED a", self.tp("claim", "a").stdout)
        self.assertEqual(field(self.at("board", "tasks/a.md"), "status"), "in_progress")
        self.tp("verify", "a", "1", "ran it -> ok")
        (self.w / "code.txt").write_text("code\n")
        sh(self.w, "git", "add", "code.txt")
        sh(self.w, "git", "commit", "-qm", "code for a")
        self.assertIn("DONE a", self.tp("done", "a", "--skip-check").stdout)
        self.assertEqual(field(self.at("board", "tasks/a.md"), "status"), "done")
        self.assertIsNone(self.at("main", "tasks/a.md"))
        self.assertEqual(sh(self.w, "git", "rev-parse", "--abbrev-ref", "HEAD").stdout.strip(), "main")
        self.assertIn("created b on branch board", self.tp("new", "b", "Task B").stdout)
        self.assertEqual(sh(self.w, "git", "status", "--porcelain").stdout.strip(), "")

    def test_init_with_an_existing_board_branch_without_tasks_undoes_the_move(self):
        """A local `board` branch that is something else (no tasks/): init does not overwrite it, and main
        gets its tasks/ back instead of being left half-migrated."""
        head0 = sh(self.w, "git", "rev-parse", "HEAD").stdout.strip()
        sh(self.w, "git", "checkout", "-q", "--orphan", "board")
        sh(self.w, "git", "rm", "-rqf", ".")
        (self.w / "x.txt").write_text("unrelated\n")
        sh(self.w, "git", "add", "x.txt")
        sh(self.w, "git", "commit", "-qm", "unrelated board")
        theirs = sh(self.w, "git", "rev-parse", "HEAD").stdout.strip()
        sh(self.w, "git", "checkout", "-qf", "main")
        p = self.tp("board", "init", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED: could not create branch board", p.stderr)
        self.assertEqual(sh(self.w, "git", "rev-parse", "board").stdout.strip(), theirs)
        self.assertEqual(sh(self.w, "git", "rev-parse", "HEAD").stdout.strip(), head0)
        self.assertTrue((self.w / "tasks" / "a.md").exists())
        self.assertIn("not migrated", self.tp("board", "where").stdout)


class InitRefusals(Project):
    def assert_nothing_moved(self, main0):
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertNotIn("board", self.remote("branch", "--list").stdout.split())
        self.assertIsNotNone(self.on_remote("main", "tasks/a.md"))

    def test_dirty_tree_is_refused(self):
        main0 = self.remote("rev-parse", "main").stdout.strip()
        f = self.w / "tasks" / "a.md"
        f.write_text(f.read_text() + "edit\n")
        p = self.tp(self.w, "board", "init", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED: uncommitted changes", p.stderr)
        self.assert_nothing_moved(main0)
        self.assertIn("edit", f.read_text())  # the change is kept

    def test_unpushed_commits_are_refused(self):
        main0 = self.remote("rev-parse", "main").stdout.strip()
        (self.w / "code.txt").write_text("unfinished\n")
        sh(self.w, "git", "add", "code.txt")
        sh(self.w, "git", "commit", "-qm", "unfinished")
        p = self.tp(self.w, "board", "init", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED: you have unpushed commits", p.stderr)
        self.assert_nothing_moved(main0)
        self.assertEqual(sh(self.w, "git", "log", "-1", "--format=%s").stdout.strip(), "unfinished")

    def test_no_tasks_folder_is_refused(self):
        sh(self.w, "git", "rm", "-rq", "tasks")
        sh(self.w, "git", "commit", "-qm", "no board")
        sh(self.w, "git", "push", "-q")
        p = self.tp(self.w, "board", "init", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("nothing to move", p.stderr)
        self.assertNotIn("board", self.remote("branch", "--list").stdout.split())

    def test_existing_remote_board_branch_without_tasks_is_not_overwritten(self):
        """A `board` branch that is something else (no tasks/): the atomic push refuses to overwrite it and
        the local move is undone, so main keeps its tasks/."""
        o = self.clone("o", "someone")
        sh(o, "git", "checkout", "-q", "--orphan", "board")
        sh(o, "git", "rm", "-rqf", ".")
        (o / "x.txt").write_text("unrelated\n")
        sh(o, "git", "add", "x.txt")
        sh(o, "git", "commit", "-qm", "unrelated board")
        sh(o, "git", "push", "-q", "origin", "board")
        theirs = self.remote("rev-parse", "board").stdout.strip()
        main0 = self.remote("rev-parse", "main").stdout.strip()
        p = self.tp(self.w, "board", "init", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED: could not push the move", p.stderr)
        self.assertEqual(self.remote("rev-parse", "board").stdout.strip(), theirs)
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)
        self.assertTrue((self.w / "tasks" / "a.md").exists())
        self.assertEqual(sh(self.w, "git", "rev-parse", "HEAD").stdout.strip(), main0)

    def test_main_moving_during_the_push_lands_neither_ref_then_retry_migrates(self):
        """Someone pushes to main while the move is being pushed (a hook makes it happen on the push itself):
        the --atomic push lands neither `board` nor main's move, the local main is restored, and running
        init again (on the new main) migrates."""
        o = self.clone("o", "agent-9")
        (o / "other.txt").write_text("other\n")
        sh(o, "git", "add", "other.txt")
        sh(o, "git", "commit", "-qm", "code of other")
        main0 = self.remote("rev-parse", "main").stdout.strip()
        sh(o, "git", "push", "-q", "origin", "main")
        winner = self.remote("rev-parse", "main").stdout.strip()
        self.remote("update-ref", "refs/heads/main", main0)
        race_hook(self.tmp / "remote.git", "main", winner, main0)
        p = self.tp(self.w, "board", "init", check=False)
        self.assertTrue((self.tmp / "remote.git" / "raced-main").exists())
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED: could not push the move", p.stderr)
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), winner)  # only the other push landed
        self.assertNotIn("board", self.remote("branch", "--list").stdout.split())
        self.assertIsNotNone(self.on_remote("main", "tasks/a.md"))
        self.assertEqual(sh(self.w, "git", "rev-parse", "HEAD").stdout.strip(), main0)  # local main restored
        self.assertTrue((self.w / "tasks" / "a.md").exists())
        self.assertIn("not migrated", self.tp(self.w, "board", "where").stdout)
        self.migrate()  # the retry catches up with main first
        self.assertEqual(self.remote("rev-parse", "main~1").stdout.strip(), winner)
        self.assertIsNone(self.on_remote("main", "tasks/a.md"))
        self.assertIsNotNone(self.on_remote("board", "tasks/a.md"))


class MainCommandsOnBoard(Project):
    """Board writes that main gained while this task was in progress (extend, confirm/reject, done of a
    chore to `extras`) also go to `board` on a migrated project, never to a tasks/ folder on main."""

    def test_extend_confirm_and_reject_write_to_board_only(self):
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.tp(ag, "claim", "a", who="agent-1")
        self.tp(ag, "assume", "a", "first choice", who="agent-1")
        self.tp(ag, "assume", "a", "second choice", who="agent-1")
        main0 = self.remote("rev-parse", "main").stdout.strip()
        self.assertIn("EXTENDED a", self.tp(ag, "extend", "a", "--note", "almost there", who="agent-1").stdout)
        board = self.on_remote("board", "tasks/a.md")
        self.assertEqual(field(board, "extended"), "agent-1")
        self.assertIn("extended by agent-1: almost there", board)
        p = self.tp(ag, "extend", "a", "--note", "again", who="agent-1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("extended for you already", p.stderr)  # judged on the board's state
        self.assertIn("CONFIRMED a #1", self.tp(self.w, "confirm", "a", "1", who="Erika Muster").stdout)
        self.assertIn("REJECTED a #2", self.tp(self.w, "reject", "a", "2", "--note", "use the other one",
                                               who="Erika Muster").stdout)
        board = self.on_remote("board", "tasks/a.md")
        self.assertRegex(board, r"\[confirmed \S+ \S+ by Erika Muster\]: first choice")
        self.assertRegex(board, r"\[rejected \S+ \S+ by Erika Muster: use the other one\]: second choice")
        self.assertIn("0 assumption(s) to review", self.tp(self.w, "assumptions", "--pull").stdout)
        log = self.remote("log", "--format=%s", "-3", "board").stdout.split("\n")
        self.assertEqual(log[:3], ["reject: a by Erika Muster", "confirm: a by Erika Muster", "extend: a by agent-1"])
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)  # main holds code only
        self.assertIsNone(self.on_remote("main", "tasks/a.md"))
        self.assertFalse((self.w / "tasks").exists())

    def test_done_of_a_chore_puts_code_on_extras_and_status_on_board(self):
        """A chore's code goes to `extras` as on an unmigrated board; its status goes to `board`, and main
        gets neither the chore's code nor a tasks/ folder."""
        self.migrate()
        self.assertIn("created c", self.tp(self.w, "new", "c", "Chore C", "--chore", "--quality-exempt",
                                           "fixture: test chore").stdout)
        ag = self.clone("ag", "agent-1")
        main0 = self.remote("rev-parse", "main").stdout.strip()
        self.assertIn("CLAIMED c", self.tp(ag, "claim", "c", "--force", who="agent-1").stdout)
        (ag / "test_c.txt").write_text("more tests\n")
        sh(ag, "git", "add", "test_c.txt")
        sh(ag, "git", "commit", "-qm", "chore c: more tests")
        p = self.tp(ag, "done", "c", "--skip-check", who="agent-1", check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("DONE c (on extras, not main)", p.stdout)
        self.assertEqual(self.remote("rev-parse", "main").stdout.strip(), main0)  # neither code nor status
        self.assertIsNone(self.on_remote("main", "test_c.txt"))
        self.assertIsNone(self.on_remote("main", "tasks/c.md"))
        self.assertEqual(self.on_remote("extras", "test_c.txt"), "more tests\n")
        self.assertIsNone(self.on_remote("extras", "tasks/c.md"))  # extras is built from main: no board there
        self.assertEqual(self.remote("log", "-1", "--format=%s", "extras").stdout.strip(), "chore: c: Chore C")
        board = self.on_remote("board", "tasks/c.md")
        self.assertEqual(field(board, "status"), "done")
        self.assertIn("merged into extras as", board)
        self.assertEqual(self.remote("log", "-1", "--format=%s", "board").stdout.strip(), "done: c by agent-1")
        self.assertEqual(sh(ag, "git", "rev-parse", "HEAD").stdout.strip(), main0)  # clone back on main
        self.assertIn("extras: 1 chore(s) ahead of main", self.tp(ag, "status", who="agent-1").stdout)


class RunnerDetection(Project):
    def test_agents_on_board_branch(self):
        code = ("import sys; from pathlib import Path; sys.path.insert(0, '.'); import agents; "
                "print(agents.on_board_branch(Path('.').resolve()))")
        self.assertEqual(sh(self.w, PY, "-c", code, env=self.env(self.w)).stdout.strip(), "False")
        self.migrate()
        ag = self.clone("ag", "agent-1")
        self.assertEqual(sh(ag, PY, "-c", code, env=self.env(ag)).stdout.strip(), "True")

    def test_stray_board_branch_is_not_a_migrated_board_for_the_runner(self):
        """Same rule as tasks.py (CR-2): origin/board made from an unmigrated main (main still has tasks/)."""
        code = ("import sys; from pathlib import Path; sys.path.insert(0, '.'); import agents; "
                "print(agents.on_board_branch(Path('.').resolve()))")
        sh(self.w, "git", "push", "-q", "origin", "main:refs/heads/board")
        self.assertEqual(sh(self.w, PY, "-c", code, env=self.env(self.w)).stdout.strip(), "False")


if __name__ == "__main__":
    unittest.main()
