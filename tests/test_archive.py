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
        TASK_ARCHIVE_DAYS=0), but not the task it just finished: the runner's heartbeat must still find it
        (CR-2). A later `archive` moves it."""
        self.migrate()
        self.tp(self.w, "archive")
        ag = self.clone("ag", "agent-1")
        self.assertIn("CLAIMED open", self.tp(ag, "claim", who="agent-1").stdout)
        self.tp(ag, "verify", "open", "1", "ran it -> ok", who="agent-1")
        out = self.tp(ag, "done", "open", "--skip-check", who="agent-1", TASK_ARCHIVE_DAYS="0").stdout
        self.assertIn("DONE open", out)
        self.assertIn("archived 1 item(s)", out)
        year = time.strftime("%Y", time.gmtime())
        self.assertIsNone(self.on_remote("board", f"tasks/archive/{year}/open.md"))
        self.assertEqual(field(self.on_remote("board", "tasks/open.md"), "status"), "done")  # stays on the board
        self.assertIsNotNone(self.on_remote("board", f"tasks/archive/{year}/new-done.md"))
        self.assertIn("ARCHIVED 1 item(s)", self.tp(ag, "archive", who="agent-1", TASK_ARCHIVE_DAYS="0").stdout)
        done = self.on_remote("board", f"tasks/archive/{year}/open.md")
        self.assertEqual(field(done, "status"), "done")  # aged from its `done:` commit (no closed_at)
        # the runner still holds the id: an archived done task is DONE for its owner, not LOST (CR-2)
        self.assertIn("DONE open", self.tp(ag, "heartbeat", "open", who="agent-1").stdout)
        self.assertIn("LOST open archived", self.tp(ag, "heartbeat", "open", who="agent-2").stdout)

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


class ArchivedDepsElsewhere(Project):
    """Other commands that name an archived item (test-writer additions): a chore's done, split, accept,
    taskedit.py, board.html / board.py, the dashboard snapshot, assumptions --all, concurrent archives."""

    def taskedit(self, d, tid, text, *flags, who="agent-1"):
        return subprocess.run([PY, "dashboard/taskedit.py", tid, *flags], cwd=d, env=self.env(d, who), input=text,
                              capture_output=True, text=True)

    def archived(self, migrated):
        if migrated:
            self.migrate()
        self.assertIn("ARCHIVED 2 item(s)", self.tp(self.w, "archive").stdout)
        return self.board()

    def test_done_of_a_chore_archives_too(self):
        """done_chore() ends with auto_archive(), like done of a required task."""
        self.assertIn("created tasks/c.md", self.tp(self.w, "new", "c", "Chore C", "--chore").stdout)
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "new chore c")
        sh(self.w, "git", "push", "-q")
        ag = self.clone("ag", "agent-1")
        self.assertIn("CLAIMED c", self.tp(ag, "claim", "c", "--force", who="agent-1").stdout)
        (ag / "test_c.txt").write_text("more tests\n")
        sh(ag, "git", "add", "test_c.txt")
        sh(ag, "git", "commit", "-qm", "chore c: more tests")
        p = self.tp(ag, "done", "c", "--skip-check", who="agent-1", check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("DONE c (on extras, not main)", p.stdout)
        self.assertIn("archived 2 item(s)", p.stdout)
        self.assertIsNotNone(self.on_remote("main", "tasks/archive/2025/old-done.md"))
        self.assertIsNotNone(self.on_remote("main", "tasks/archive/2025/old-dropped.md"))
        self.assertIsNone(self.on_remote("main", "tasks/old-done.md"))
        self.assertEqual(field(self.on_remote("main", "tasks/c.md"), "status"), "done")  # closed today: stays

    def check_split(self, migrated):
        self.archived(migrated)
        ag = self.clone("ag", "agent-1")
        self.assertIn("CLAIMED open", self.tp(ag, "claim", "open", who="agent-1").stdout)
        f = self.tmp / "split.md"
        f.write_text("## old-done: reuses an archived id\n- [ ] x\n## part-b: B\n- [ ] y\n")
        p = self.tp(ag, "split", "open", "--from", str(f), who="agent-1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("already exist", p.stderr)
        self.assertIn("old-done", p.stderr)
        f.write_text("## part-a: A\ndeps: old-dropped\n- [ ] x\n## part-b: B\ndeps: part-a, old-done\n- [ ] y\n")
        p = self.tp(ag, "split", "open", "--from", str(f), "--note", "too big", who="agent-1", check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("SPLIT open", p.stdout)
        b = self.board()
        self.assertIn("old-done", field(self.on_remote(b, "tasks/part-b.md"), "deps"))
        self.assertIn("old-dropped", field(self.on_remote(b, "tasks/part-a.md"), "deps"))
        self.assertIsNone(self.on_remote(b, "tasks/old-done.md"))  # the archive is not touched by the split
        self.assertIsNotNone(self.on_remote(b, "tasks/archive/2025/old-done.md"))
        # part-a depends on an archived *dropped* item: an orphan, as with a dropped item on the board
        self.assertIn("part-a: depends on dropped old-dropped", self.tp(ag, "status", who="agent-1").stdout)
        p = self.tp(ag, "check", who="agent-1", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("part-a: depends on dropped 'old-dropped' (archived): edit its deps or drop it too", p.stdout)
        self.assertNotIn("undrop", p.stdout)  # TW-1: undrop refuses archived items, so it isn't suggested
        self.assertNotIn("part-b", p.stdout)  # its archived dep is done: fine

    def test_split_unmigrated(self):
        self.check_split(False)

    def test_split_migrated(self):
        self.check_split(True)

    def check_accept(self, migrated):
        self.archived(migrated)
        self.assertIn("PROPOSED i1", self.tp(self.w, "propose", "i1", "Finding").stdout)
        p = self.tp(self.w, "triage", "i1", "accept", "--deps", "old-done", check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        p = self.tp(self.w, "accept", "i1", check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("ACCEPTED i1", p.stdout)
        b = self.board()
        t = self.on_remote(b, "tasks/i1.md")
        self.assertEqual((field(t, "status"), field(t, "deps")), ("todo", "[old-done]"))
        self.assertIn("i1 ", self.tp(self.w, "next").stdout)  # the archived dep counts as done
        self.assertIn("PROPOSED i2", self.tp(self.w, "propose", "i2", "Other").stdout)
        p = self.tp(self.w, "accept", "i2", "--deps", "never-existed", check=False)
        self.assertIn("unknown dependency", p.stderr)  # the archive lookup doesn't make every id valid

    def test_accept_unmigrated(self):
        self.check_accept(False)

    def test_accept_migrated(self):
        self.check_accept(True)

    def check_taskedit(self, migrated):
        self.archived(migrated)
        ag = self.clone("ag", "agent-1")
        b = self.board()
        before = sh(self.tmp / "remote.git", "git", "rev-parse", b).stdout
        for tid in ("old-done", "old-dropped"):  # a dep names old-done (loaded); old-dropped isn't loaded
            p = self.taskedit(ag, tid, "---\ntitle: Again\n---\n", "--create")
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("REFUSED", p.stderr)
            self.assertIn(tid, p.stderr)
        p = self.taskedit(ag, "old-done", "---\ntitle: Edited\n---\n")  # editing an archived item
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("archived", p.stderr)
        self.assertEqual(sh(self.tmp / "remote.git", "git", "rev-parse", b).stdout, before)  # nothing pushed
        p = self.taskedit(ag, "c", "---\ntitle: Task C\ndeps: [old-done, new-done]\n---\n## Goal\nC.\n", "--create")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("CREATED c", p.stdout)
        self.assertEqual(field(self.on_remote(b, "tasks/c.md"), "deps"), "[old-done, new-done]")
        self.assertIsNone(self.on_remote(b, "tasks/old-done.md"))  # not copied back out of the archive
        sh(self.w, "git", "pull", "-q", check=False)
        self.assertIn("c ", self.tp(self.w, "next").stdout)

    def test_taskedit_unmigrated(self):
        self.check_taskedit(False)

    def test_taskedit_migrated(self):
        self.check_taskedit(True)

    def check_board_html(self, migrated):
        self.archived(migrated)
        self.tp(self.w, "graph")
        md = (self.w / "BOARD.md").read_text()
        self.assertNotIn("old_done[", md)  # not a node of the graph
        self.assertNotIn("old_dropped", md)
        self.assertNotIn("| old-done |", md)
        self.assertIn("Required tasks done: 1/2", md)  # new-done and open: the archive isn't counted
        html = (self.w / "board.html").read_text()
        self.assertIn('<span class="dep-done">old-done</span>', html)  # the dep shows as done
        self.assertNotIn("old-dropped", html)
        self.assertEqual(html.count("old-done"), 1, "the archived item has no row of its own")
        # board.py's own reading of a ref (watch, dashboard): tasks_at() looks the archived dep up on the ref
        ref = "origin/board" if migrated else "origin/main"
        code = ("import sys; from pathlib import Path; sys.path.insert(0, '.'); import tasks as T, board as B; "
                f"ts = B.tasks_at(T, {ref!r}); "
                "print(sorted((i, t['status'], t['archived'], t['ready']) for i, t in ts.items())); "
                f"B.write(T, Path('at.html'), {ref!r})")
        out = sh(self.w, PY, "-c", code, env=self.env(self.w)).stdout
        self.assertEqual(out.strip(), str(sorted([("new-done", "done", False, False), ("old-done", "done", True, False),
                                                  ("open", "todo", False, True)])))
        html = (self.w / "at.html").read_text()
        self.assertIn('<span class="dep-done">old-done</span>', html)
        self.assertEqual(html.count("old-done"), 1)

    def test_board_html_unmigrated(self):
        self.check_board_html(False)

    def test_board_html_migrated(self):
        self.check_board_html(True)

    def test_dashboard_snapshot_sends_archived_deps(self):
        """The snapshot sends the archived items deps name (flagged archived, done), so the web app resolves
        those deps by id (CR-3); archived items no dep names are not sent."""
        shutil.copy(SRC / "agents.py", self.w / "agents.py")
        self.archived(True)
        code = ("import json, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import server as S; "
                "S.load_modules(Path(sys.argv[2])); b = S.Board(3600); b.refresh(); "
                "print(json.dumps(dict(data=b.data, error=b.error), default=str))")
        import json
        p = sh(self.w, PY, "-I", "-B", "-c", code, str(self.w / "dashboard"), str(self.w), env=self.env(self.w))
        out = json.loads(p.stdout)
        self.assertIsNotNone(out["data"], out["error"])
        ids = {t["id"]: t for t in out["data"]["tasks"]}
        self.assertEqual(sorted(ids), ["new-done", "old-done", "open"])
        self.assertEqual((ids["old-done"]["archived"], ids["old-done"]["status"]), (True, "done"))
        self.assertFalse(ids["open"]["archived"])
        self.assertTrue(ids["open"]["ready"])  # its dep is archived, and done
        self.assertEqual(out["data"]["problems"], [])

    def test_dashboard_levels_and_overview_without_archived(self):
        """CR-3: when every item on the board depends on an archived one, the snapshot's levels still start
        at 0 (the web graph lays out no empty first column), and the overview numbers don't count the
        archived items the snapshot sends."""
        shutil.copy(SRC / "agents.py", self.w / "agents.py")
        self.archived(False)
        sh(self.w, "git", "pull", "-q")
        sh(self.w, "git", "rm", "-q", "tasks/new-done.md")
        sh(self.w, "git", "commit", "-qm", "only open is left on the board")
        sh(self.w, "git", "push", "-q")
        code = ("import json, sys, time; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import server as S; "
                "S.load_modules(Path(sys.argv[2])); b = S.Board(3600); b.refresh(); "
                "s = S.summarize(dict(board=b.data), time.time()) if b.data else None; "
                "print(json.dumps(dict(data=b.data, error=b.error, summary=s), default=str))")
        import json
        p = sh(self.w, PY, "-I", "-B", "-c", code, str(self.w / "dashboard"), str(self.w), env=self.env(self.w))
        out = json.loads(p.stdout)
        self.assertIsNotNone(out["data"], out["error"])
        ids = {t["id"]: t for t in out["data"]["tasks"]}
        self.assertEqual(sorted(ids), ["old-done", "open"])
        self.assertTrue(ids["old-done"]["archived"])
        self.assertEqual(ids["open"]["level"], 0)  # 1 on the raw board: its dep is archived
        s = out["summary"]
        self.assertEqual((s["total"], s["done"], s["counts"]), (1, 0, {"todo": 1}))

    def check_assumptions_all(self, migrated):
        f = self.w / "tasks" / "old-done.md"
        f.write_text(f.read_text() + "- ASSUMPTION (2025-03-01 10:00+0000 by a): picked sqlite\n")
        sh(self.w, "git", "commit", "-qam", "assume")
        sh(self.w, "git", "push", "-q")
        self.assertIn("CONFIRMED old-done #1", self.tp(self.w, "confirm", "old-done", "1", who="Erika Muster").stdout)
        board = self.archived(migrated)  # reviewed: it is archived
        self.assertIsNotNone(self.on_remote(board, "tasks/archive/2025/old-done.md"))
        self.assertNotIn("picked sqlite", self.tp(self.w, "assumptions").stdout)
        out = self.tp(self.w, "assumptions", "--all").stdout
        self.assertIn("picked sqlite", out)
        self.assertIn("old-done", out)

    def test_assumptions_all_unmigrated(self):
        self.check_assumptions_all(False)

    def test_assumptions_all_migrated(self):
        self.check_assumptions_all(True)

    def test_show_of_an_archived_item_no_dep_names(self):
        """show finds archived items that no active dep names (old-dropped), on both kinds of board."""
        for migrated in (False, True):
            if migrated:
                self.migrate()
            else:
                self.archived(False)
            out = self.tp(self.w, "show", "old-dropped").stdout
            self.assertEqual(field(out, "status"), "dropped")
        self.assertIn("no such task", self.tp(self.w, "show", "never-existed", check=False).stderr)

    def check_race(self, migrated):
        """Two clones archive at the same time (and a third adds a task): every file ends up exactly once."""
        if migrated:
            self.migrate()
        clones = [self.clone(n, n) for n in ("a1", "a2", "a3")]
        procs = [subprocess.Popen([PY, "tasks.py", "archive"], cwd=c, env=self.env(c, c.name),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for c in clones[:2]]
        procs.append(subprocess.Popen([PY, "tasks.py", "new", "fresh", "Fresh"], cwd=clones[2],
                                      env=self.env(clones[2], "a3"), stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True))
        outs = [p.communicate(timeout=120) for p in procs]
        for p, (o, e) in zip(procs, outs):
            self.assertEqual(p.returncode, 0, o + e)
        if not migrated:  # unmigrated, `new` only writes the file: publish it
            sh(clones[2], "git", "add", "-A")
            sh(clones[2], "git", "commit", "-qm", "new task: fresh")
            sh(clones[2], "git", "pull", "-q", "--rebase")
            sh(clones[2], "git", "push", "-q")
        archived = sum(int(re.search(r"ARCHIVED (\d+)", o).group(1)) for o, _ in outs[:2] if "ARCHIVED" in o)
        self.assertEqual(archived, 2, outs)  # one of them moved both, or each moved some: never twice
        b = self.board()
        sh(self.tmp / "remote.git", "git", "rev-parse", b)
        tree = sh(self.tmp / "remote.git", "git", "ls-tree", "-r", "--name-only", b, "tasks").stdout.split()
        self.assertEqual(sorted(tree), ["tasks/archive/2025/old-done.md", "tasks/archive/2025/old-dropped.md",
                                        "tasks/fresh.md", "tasks/new-done.md", "tasks/open.md"])
        self.assertEqual(field(self.on_remote(b, "tasks/archive/2025/old-done.md"), "status"), "done")
        sh(self.w, "git", "pull", "-q", check=False)
        self.assertEqual(self.tp(self.w, "check").stdout.strip(), "ok")

    def test_race_unmigrated(self):
        self.check_race(False)

    def test_race_migrated(self):
        self.check_race(True)


class ArchivedIdsStayTaken(Project):
    """Review fixes: archived ids are never reused nor overwritten (CR-1), and merging into an archived
    item is refused (CR-4). Both kinds of board."""

    def archived(self, migrated):
        if migrated:
            self.migrate()
        self.assertIn("ARCHIVED", self.tp(self.w, "archive").stdout)
        return self.board()

    def remote_rev(self, b):
        return sh(self.tmp / "remote.git", "git", "rev-parse", b).stdout

    def check_propose(self, migrated):
        b = self.archived(migrated)
        before = self.remote_rev(b)
        for tid in ("old-done", "old-dropped"):  # a dep names old-done (loaded); old-dropped isn't loaded
            p = self.tp(self.w, "propose", tid, "Again", check=False)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(f"exists: {tid} is {tid.split('-')[1]} (archived)", p.stderr)
            self.assertIsNone(self.on_remote(b, f"tasks/{tid}.md"))
        self.assertEqual(self.remote_rev(b), before)

    def test_propose_unmigrated(self):
        self.check_propose(False)

    def test_propose_migrated(self):
        self.check_propose(True)

    def check_scan(self, migrated):
        """A finding whose id is archived gets another id from scan.py import (the archived one is kept)."""
        shutil.copy(SRC / "scan.py", self.w / "scan.py")
        (self.w / "tasks" / "sec-cve-1-pkg.md").write_text(task("done", closed_at=OLD))
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "an old finding, closed")
        sh(self.w, "git", "push", "-q")
        b = self.archived(migrated)
        old = self.on_remote(b, "tasks/archive/2025/sec-cve-1-pkg.md")
        self.assertIsNotNone(old)
        report = self.tmp / "trivy.json"
        report.write_text('{"SchemaVersion": 2, "Results": [{"Target": "x", "Vulnerabilities": [{"VulnerabilityID": '
                          '"CVE-1", "PkgName": "pkg", "Severity": "HIGH", "InstalledVersion": "1"}]}]}')
        p = sh(self.w, PY, "scan.py", "import", str(report), env=self.env(self.w, "ci"), check=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PROPOSED sec-cve-1-pkg-", p.stdout)
        self.assertIsNone(self.on_remote(b, "tasks/sec-cve-1-pkg.md"))
        self.assertEqual(self.on_remote(b, "tasks/archive/2025/sec-cve-1-pkg.md"), old)
        names = sh(self.tmp / "remote.git", "git", "ls-tree", "--name-only", f"{b}:tasks").stdout.split()
        new = [n for n in names if n.startswith("sec-cve-1-pkg-")]
        self.assertEqual(len(new), 1, names)
        self.assertEqual(field(self.on_remote(b, f"tasks/{new[0]}"), "status"), "inbox")

    def test_scan_unmigrated(self):
        self.check_scan(False)

    def test_scan_migrated(self):
        self.check_scan(True)

    def check_never_overwrites(self, migrated):
        """An active item with an archived id (made by hand) stays on the board with a warning: neither the
        archived file of the same year is overwritten, nor a second copy goes to another year."""
        b = self.archived(migrated)
        kept = self.on_remote(b, "tasks/archive/2025/old-done.md")
        h = self.clone("h", "human")
        if migrated:
            sh(h, "git", "checkout", "-q", "board")
        (h / "tasks" / "old-done.md").write_text(task("done", closed_at=OLD).replace("title: T", "title: Reused"))
        (h / "tasks" / "old-dropped.md").write_text(task("dropped", closed_at="2024-01-02T03:04:05Z"))
        sh(h, "git", "add", "-A")
        sh(h, "git", "commit", "-qm", "reused ids by hand")
        sh(h, "git", "push", "-q", "origin", "HEAD")
        p = self.tp(self.w, "archive")
        self.assertIn("nothing to archive", p.stdout)
        self.assertIn("warning: not archived", p.stderr)
        self.assertIn("old-done", p.stderr)
        self.assertIn("old-dropped", p.stderr)
        self.assertEqual(self.on_remote(b, "tasks/archive/2025/old-done.md"), kept)
        self.assertIsNone(self.on_remote(b, "tasks/archive/2024/old-dropped.md"))
        self.assertIn("title: Reused", self.on_remote(b, "tasks/old-done.md"))
        self.assertIsNotNone(self.on_remote(b, "tasks/old-dropped.md"))

    def test_never_overwrites_unmigrated(self):
        self.check_never_overwrites(False)

    def test_never_overwrites_migrated(self):
        self.check_never_overwrites(True)

    def check_merge(self, migrated):
        b = self.archived(migrated)
        self.assertIn("PROPOSED i1", self.tp(self.w, "propose", "i1", "Finding").stdout)
        before = self.remote_rev(b)
        for into in ("old-done", "old-dropped"):  # loaded through a dep, and not loaded
            for cmd in (("merge", "i1", into), ("triage", "i1", "merge", into)):
                p = self.tp(self.w, *cmd, check=False)
                self.assertNotEqual(p.returncode, 0, cmd)
                self.assertIn(f"REFUSED: {into} is archived", p.stderr, cmd)
                self.assertNotIn("Traceback", p.stderr, cmd)
        self.assertEqual(self.remote_rev(b), before)
        self.assertEqual(field(self.on_remote(b, "tasks/i1.md"), "status"), "inbox")

    def test_merge_unmigrated(self):
        self.check_merge(False)

    def test_merge_migrated(self):
        self.check_merge(True)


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
