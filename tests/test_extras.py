#!/usr/bin/env python3
"""Tests for `done` on a chore: its code lands on the long-lived `extras` branch as one merge commit per
chore (main merged in first, never back), the check runs several times, main never gets the chore's code
(only its task file), and `status` shows how far extras is ahead of main. `repos sync` stays main-only.
Runs tasks.py against a local bare remote in a temp dir. Run: python3 tests/test_extras.py"""
import os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True

EXEMPT = ("--quality-exempt", "fixture for the extras tests")


def sh(cwd, *a, env=None, check=True):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


class Extras(unittest.TestCase):
    """A bare remote, a clone 'w' with chores c1, c2 and a required task req (no criteria to verify).
    Chores are claimed with --force: the ready required task would hold them back (tests/test_chores.py)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        sh(self.tmp, "git", "init", "-q", "--bare", "-b", "main", "remote.git")
        sh(self.tmp, "git", "clone", "-q", "remote.git", "w")
        self.w = self.tmp / "w"
        sh(self.w, "git", "config", "user.email", "t@t")
        sh(self.w, "git", "config", "user.name", "human")
        for f in ("tasks.py", "board.py"):
            shutil.copy(SRC / f, self.w / f)
        self.tp("new", "req", "Required", *EXEMPT)
        self.tp("new", "c1", "Chore one", "--chore", *EXEMPT)
        self.tp("new", "c2", "Chore two", "--chore", *EXEMPT)
        for tid in ("req", "c1", "c2"):  # no criteria: these tests are about where the work goes
            f = self.w / "tasks" / f"{tid}.md"
            f.write_text(f.read_text().split("## Acceptance criteria")[0])
        (self.w / ".taskcheck").write_text("true\n")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-q", "-u", "origin", "main")

    def tp(self, *a, who="agent-1", check=True, **env):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("TASK_", "TASKS_"))}
        e.update(TASK_OWNER=who, **env)
        return sh(self.w, sys.executable, "tasks.py", *a, env=e, check=check)

    def rgit(self, *a, check=True):
        return sh(self.tmp, "git", "--git-dir=remote.git", *a, check=check)

    def ref(self, branch):
        p = self.rgit("rev-parse", "-q", "--verify", f"refs/heads/{branch}", check=False)
        return p.stdout.strip() if p.returncode == 0 else None

    def commit(self, name, text="x\n", msg=None):
        (self.w / name).write_text(text)
        sh(self.w, "git", "add", name)
        sh(self.w, "git", "commit", "-qm", msg or f"add {name}")

    def push_to_main_from_other_clone(self, name):
        sh(self.tmp, "git", "clone", "-q", "remote.git", "o")
        o = self.tmp / "o"
        sh(o, "git", "config", "user.email", "o@t")
        sh(o, "git", "config", "user.name", "other")
        (o / name).write_text("main work\n")
        sh(o, "git", "add", name)
        sh(o, "git", "commit", "-qm", f"main: {name}")
        sh(o, "git", "push", "-q")
        shutil.rmtree(o)

    def test_done_on_chore_creates_extras_and_leaves_main_without_its_code(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        out = self.tp("done", "c1").stdout
        self.assertIn("DONE c1 (on extras, not main)", out)
        extras = self.ref("extras")
        self.assertTrue(extras)
        # main: the task file is done, the chore's file is not there
        self.assertIn("status: done", self.rgit("show", "main:tasks/c1.md").stdout)
        self.assertIn("merged into extras as", self.rgit("show", "main:tasks/c1.md").stdout)
        self.assertNotIn("test_c1.txt", self.rgit("ls-tree", "--name-only", "main").stdout)
        self.assertIn("test_c1.txt", self.rgit("ls-tree", "--name-only", "extras").stdout)
        # one merge commit for the chore, its first parent the main it was created from
        subj, parents = self.rgit("log", "-1", "--format=%s|%P", "extras").stdout.strip().split("|")
        self.assertEqual(subj, "chore: c1: Chore one")
        self.assertEqual(len(parents.split()), 2)
        # extras never merged back into main
        self.assertNotEqual(self.rgit("merge-base", "--is-ancestor", extras, "main", check=False).returncode, 0)
        # the clone is back on main: the chore's commit is not pending to be pushed there
        self.assertEqual(sh(self.w, "git", "rev-list", "--count", "@{u}..HEAD").stdout.strip(), "0")
        self.assertFalse((self.w / "test_c1.txt").exists())
        self.assertEqual(self.rgit("branch", "--list", "wip/c1").stdout.strip(), "")

    def test_each_chore_is_one_merge_commit_and_main_is_merged_in_first(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.commit("test_c1b.txt")
        self.tp("done", "c1")
        self.push_to_main_from_other_clone("main_news.txt")
        self.tp("claim", "c2", "--force")
        self.commit("test_c2.txt")
        self.tp("done", "c2")
        first = self.rgit("log", "--first-parent", "--format=%s", "extras").stdout.splitlines()
        self.assertEqual(first[0], "chore: c2: Chore two")
        self.assertEqual(first[1], "Merge main into extras")
        self.assertEqual(first[2], "chore: c1: Chore one")
        files = self.rgit("ls-tree", "--name-only", "extras").stdout.split()
        for f in ("test_c1.txt", "test_c1b.txt", "test_c2.txt", "main_news.txt"):
            self.assertIn(f, files)
        # main as c2's done found it (before its own task-file commit) is merged into extras
        self.assertEqual(self.rgit("merge-base", "--is-ancestor", "main~1", "extras", check=False).returncode, 0)
        main_files = self.rgit("ls-tree", "--name-only", "main").stdout.split()
        self.assertNotIn("test_c2.txt", main_files)
        # revert one chore on its own: the other stays
        sh(self.tmp, "git", "clone", "-q", "-b", "extras", "remote.git", "x")
        x = self.tmp / "x"
        sh(x, "git", "-c", "user.email=x@t", "-c", "user.name=x", "revert", "--no-edit", "-m", "1",
           ":/chore: c1:")
        self.assertFalse((x / "test_c1.txt").exists())
        self.assertTrue((x / "test_c2.txt").exists())

    def test_check_runs_three_times_by_default_and_is_configurable(self):
        self.commit("count.sh", 'echo run >> "$COUNT_FILE"\n')
        sh(self.w, "git", "push", "-q")
        count = self.tmp / "count"
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        out = self.tp("done", "c1", TASK_CHECK="sh count.sh", COUNT_FILE=str(count)).stdout
        self.assertEqual(count.read_text().count("run"), 3)
        self.assertIn("(3/3)", out)
        count.unlink()
        self.tp("claim", "c2", "--force")
        self.commit("test_c2.txt")
        self.tp("done", "c2", TASK_CHECK="sh count.sh", COUNT_FILE=str(count), TASK_CHORE_CHECKS="5")
        self.assertEqual(count.read_text().count("run"), 5)

    def test_a_flaky_check_refuses_and_nothing_moves(self):
        # passes the first time, fails the second: refused, extras not created, main unchanged
        script = 'if [ -e "$FLAG" ]; then exit 1; fi; touch "$FLAG"\n'
        self.commit("flaky.sh", script)
        sh(self.w, "git", "push", "-q")
        self.tp("claim", "c1", "--force")
        main_before = self.ref("main")
        self.commit("test_c1.txt")
        p = self.tp("done", "c1", check=False, TASK_CHECK="sh flaky.sh", FLAG=str(self.tmp / "flag"))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED", p.stderr)
        self.assertIn("(run 2/3)", p.stderr)
        self.assertIsNone(self.ref("extras"))
        self.assertEqual(self.ref("main"), main_before)
        self.assertIn("status: in_progress", self.rgit("show", "main:tasks/c1.md").stdout)
        self.assertTrue((self.w / "test_c1.txt").exists())  # the work stays in the clone
        self.assertEqual(sh(self.w, "git", "worktree", "list").stdout.count("\n"), 1)  # temp worktree gone
        # the check ran in the clone, detached on the merged commit: it is back on its branch
        self.assertEqual(sh(self.w, "git", "symbolic-ref", "--short", "HEAD").stdout.strip(), "main")
        self.assertEqual(sh(self.w, "git", "status", "--porcelain", "--untracked-files=no").stdout.strip(), "")
        mark = sh(self.w, "git", "rev-parse", "--git-path", "tfp-extras-branch").stdout.strip()
        self.assertFalse((self.w / mark).exists())  # restored: no marker left for the next command

    def test_check_runs_in_the_clone_with_its_ignored_dependencies(self):
        # ignored dependency dirs (node_modules, .venv) exist only in the clone, not in a fresh worktree
        self.commit(".gitignore", "deps/\n")
        sh(self.w, "git", "push", "-q")
        (self.w / "deps").mkdir()
        (self.w / "deps" / "installed").write_text("yes\n")
        self.tp("claim", "c2", "--force")  # puts test_c2.txt on extras only: the clone is back on main after
        self.commit("test_c2.txt")
        self.tp("done", "c2")
        self.assertFalse((self.w / "test_c2.txt").exists())
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        # deps/ really ignored; test_c2.txt only exists on the merge of extras and c1, not on c1's own HEAD
        check = "git check-ignore -q deps/installed && test -e deps/installed && test -e test_c1.txt && test -e test_c2.txt"
        out = self.tp("done", "c1", TASK_CHECK=check).stdout
        self.assertIn("DONE c1 (on extras, not main)", out)
        self.assertIn("test_c1.txt", self.rgit("ls-tree", "--name-only", "extras").stdout.split())
        self.assertEqual(sh(self.w, "git", "symbolic-ref", "--short", "HEAD").stdout.strip(), "main")
        self.assertTrue((self.w / "deps" / "installed").exists())

    def test_untracked_file_in_the_way_of_the_check_is_refused_and_nothing_changes(self):
        # the clone can't check out the merged commit to check it: refused before any check or push
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.tp("done", "c1")
        extras = self.ref("extras")
        (self.w / "test_c1.txt").write_text("a stray local file\n")  # untracked here, tracked on extras
        self.tp("claim", "c2", "--force")
        main_before = self.ref("main")
        self.commit("test_c2.txt")
        p = self.tp("done", "c2", check=False, TASK_CHECK="touch ran", TASK_CHORE_CHECKS="1")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED: could not check out extras", p.stderr)
        self.assertIn("test_c1.txt", p.stderr)  # git names the file in the way
        self.assertFalse((self.w / "ran").exists())  # the check never ran
        self.assertEqual(self.ref("extras"), extras)
        self.assertEqual(self.ref("main"), main_before)
        self.assertIn("status: in_progress", self.rgit("show", "main:tasks/c2.md").stdout)
        self.assertEqual(sh(self.w, "git", "symbolic-ref", "--short", "HEAD").stdout.strip(), "main")
        self.assertEqual((self.w / "test_c1.txt").read_text(), "a stray local file\n")
        self.assertTrue((self.w / "test_c2.txt").exists())
        self.assertEqual(sh(self.w, "git", "worktree", "list").stdout.count("\n"), 1)  # temp worktree gone

    def push_c1_merge_to_extras_by_hand(self):
        """An earlier done pushed `chore: c1: ...` to extras but failed to mark c1 done (simulated by hand,
        from another clone: same patch as the clone's test_c1.txt commit, other commit id)."""
        o = self.other_clone("o")
        sh(o, "git", "checkout", "-qb", "c1work")
        (o / "test_c1.txt").write_text("x\n")
        sh(o, "git", "add", "test_c1.txt")
        sh(o, "git", "commit", "-qm", "add test_c1.txt")
        sh(o, "git", "checkout", "-q", "main")
        sh(o, "git", "merge", "-q", "--no-ff", "-m", "chore: c1: Chore one", "c1work")
        sh(o, "git", "push", "-q", "origin", "HEAD:refs/heads/extras")
        return self.ref("extras")

    def test_done_again_after_extras_was_pushed_does_not_merge_the_chore_twice(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        extras = self.push_c1_merge_to_extras_by_hand()
        out = self.tp("done", "c1").stdout
        self.assertIn("extras already has all of c1's commits", out)
        self.assertIn("DONE c1 (on extras, not main)", out)
        subjects = self.rgit("log", "--format=%s", "extras").stdout.splitlines()
        self.assertEqual(sum(s.startswith("chore: c1: ") for s in subjects), 1)
        self.assertEqual(self.ref("extras"), extras)  # main was already in it: nothing new to push
        self.assertIn("status: done", self.rgit("show", "main:tasks/c1.md").stdout)

    def test_done_again_with_a_new_commit_after_extras_was_pushed_merges_the_new_commit(self):
        # as above, but the agent committed more work before running done again: it must not be dropped
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.push_c1_merge_to_extras_by_hand()
        self.commit("test_c1_more.txt")
        out = self.tp("done", "c1").stdout
        self.assertNotIn("already has", out)
        self.assertIn("DONE c1 (on extras, not main)", out)
        files = self.rgit("ls-tree", "--name-only", "extras").stdout.split()
        self.assertIn("test_c1.txt", files)
        self.assertIn("test_c1_more.txt", files)
        self.assertNotIn("test_c1_more.txt", self.rgit("ls-tree", "--name-only", "main").stdout.split())
        subjects = self.rgit("log", "--first-parent", "--format=%s", "extras").stdout.splitlines()
        self.assertEqual(subjects[0], "chore: c1: Chore one")  # a second merge: it carries new changes
        self.assertIn("status: done", self.rgit("show", "main:tasks/c1.md").stdout)

    def test_a_clone_left_detached_by_a_killed_done_goes_back_to_its_branch(self):
        # done was killed while checking extras: the marker names the branch, HEAD is still detached
        mark = self.w / sh(self.w, "git", "rev-parse", "--git-path", "tfp-extras-branch").stdout.strip()
        mark.write_text("main\n")
        sh(self.w, "git", "checkout", "-q", "--detach", "HEAD")
        p = self.tp("status")
        self.assertIn("back on main", p.stderr)
        self.assertEqual(sh(self.w, "git", "symbolic-ref", "--short", "HEAD").stdout.strip(), "main")
        self.assertFalse(mark.exists())
        # a stale marker on a clone that is on its branch is just removed, silently
        mark.write_text("main\n")
        p = self.tp("status")
        self.assertNotIn("back on", p.stderr)
        self.assertFalse(mark.exists())

    def test_a_clone_that_cannot_go_back_stops_every_command_and_keeps_the_marker(self):
        mark = self.w / sh(self.w, "git", "rev-parse", "--git-path", "tfp-extras-branch").stdout.strip()
        mark.write_text("no-such-branch\n")
        sh(self.w, "git", "checkout", "-q", "--detach", "HEAD")
        p = self.tp("status", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("ERROR", p.stderr)
        self.assertIn("git checkout -f no-such-branch", p.stderr)
        self.assertNotIn("required done:", p.stdout)  # the command itself did not run
        self.assertTrue(mark.exists())  # the next command tries again
        self.assertNotEqual(sh(self.w, "git", "symbolic-ref", "-q", "HEAD", check=False).returncode, 0)

    @unittest.skipIf(os.name == "nt", "SIGTERM to the parent from sh: POSIX only")
    def test_done_terminated_during_the_check_goes_back_to_its_branch(self):
        # the runner (or a shell-tool timeout) sends SIGTERM to done while the check runs in the detached clone
        self.tp("claim", "c1", "--force")
        main_before = self.ref("main")
        self.commit("test_c1.txt")
        p = self.tp("done", "c1", check=False, TASK_CHECK='kill -TERM "$PPID"; sleep 3', TASK_CHORE_CHECKS="1")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("stopped by signal", p.stderr)
        self.assertEqual(sh(self.w, "git", "symbolic-ref", "--short", "HEAD").stdout.strip(), "main")
        mark = sh(self.w, "git", "rev-parse", "--git-path", "tfp-extras-branch").stdout.strip()
        self.assertFalse((self.w / mark).exists())
        self.assertIsNone(self.ref("extras"))  # stopped before the push
        self.assertEqual(self.ref("main"), main_before)
        self.assertIn("status: in_progress", self.rgit("show", "main:tasks/c1.md").stdout)
        self.assertTrue((self.w / "test_c1.txt").exists())

    def test_task_files_committed_by_a_chore_go_to_main_not_only_extras(self):
        # AGENTS.md step 7: a missing task is created with `tasks.py new` and committed with the chore's code
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.tp("new", "found", "Found while on c1", *EXEMPT)
        sh(self.w, "git", "add", "tasks/found.md")
        sh(self.w, "git", "commit", "-qm", "new task: found")
        out = self.tp("done", "c1").stdout
        self.assertIn("DONE c1 (on extras, not main)", out)
        self.assertIn("title: Found while on c1", self.rgit("show", "main:tasks/found.md").stdout)
        main_files = self.rgit("ls-tree", "-r", "--name-only", "main").stdout.split()
        self.assertNotIn("test_c1.txt", main_files)  # main keeps none of the chore's code
        self.assertIn("status: done", self.rgit("show", "main:tasks/c1.md").stdout)
        subjects = self.rgit("log", "--format=%s", "extras").stdout.splitlines()
        self.assertEqual(sum(s.startswith("chore: c1: ") for s in subjects), 1)
        self.assertIn("test_c1.txt", self.rgit("ls-tree", "--name-only", "extras").stdout.split())
        # the task file reached extras through main, not as the chore's change
        chore_merge = self.rgit("log", "-1", "--format=%H", "--grep=^chore: c1: ", "extras").stdout.strip()
        changed = self.rgit("diff", "--name-only", f"{chore_merge}^1", chore_merge).stdout.split()
        self.assertEqual(changed, ["test_c1.txt"])
        # main changes that task file later: it still merges cleanly into extras on the next chore
        self.tp("claim", "found")
        self.tp("release", "found", "--note", "edited on main after c1")
        self.tp("claim", "c2", "--force")
        self.commit("test_c2.txt")
        self.assertIn("DONE c2 (on extras, not main)", self.tp("done", "c2").stdout)
        self.assertEqual(self.rgit("show", "extras:tasks/found.md").stdout,
                         self.rgit("show", "main~1:tasks/found.md").stdout)
        self.assertIn("edited on main after c1", self.rgit("show", "extras:tasks/found.md").stdout)

    def chore_merge_changes(self, tid):
        merge = self.rgit("log", "-1", "--format=%H", f"--grep=^chore: {tid}: ", "extras").stdout.strip()
        self.assertTrue(merge, f"no chore merge for {tid} on extras")
        return sorted(self.rgit("diff", "--name-only", f"{merge}^1", merge).stdout.split())

    def test_a_hand_edited_task_file_goes_to_main_and_later_main_edits_merge_into_extras(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        req = self.w / "tasks" / "req.md"
        req.write_text(req.read_text().rstrip("\n") + "\n- hand-edited by the c1 chore (fictitious note)\n")
        sh(self.w, "git", "commit", "-qam", "edit req by hand")
        out = self.tp("done", "c1").stdout
        self.assertIn("publishing 1 task file(s) changed by c1 to main: tasks/req.md", out)
        self.assertIn("DONE c1 (on extras, not main)", out)
        self.assertIn("hand-edited by the c1 chore", self.rgit("show", "main:tasks/req.md").stdout)
        self.assertIn("board: task files from chore c1", self.rgit("log", "--format=%s", "main").stdout)
        self.assertNotIn("test_c1.txt", self.rgit("ls-tree", "-r", "--name-only", "main").stdout.split())
        self.assertEqual(self.chore_merge_changes("c1"), ["test_c1.txt"])  # not the task file
        # main edits that same task file afterwards: the next chore's "merge main into extras" is clean
        self.tp("claim", "req")
        self.tp("release", "req", "--note", "released on main after c1")
        self.tp("claim", "c2", "--force")
        self.commit("test_c2.txt")
        self.assertIn("DONE c2 (on extras, not main)", self.tp("done", "c2").stdout)
        on_extras = self.rgit("show", "extras:tasks/req.md").stdout
        self.assertIn("hand-edited by the c1 chore", on_extras)
        self.assertIn("released on main after c1", on_extras)
        self.assertEqual(self.chore_merge_changes("c2"), ["test_c2.txt"])

    def test_a_task_file_deleted_by_a_chore_is_deleted_on_main(self):
        self.tp("new", "obsolete", "Obsolete task (fictitious)", *EXEMPT)
        sh(self.w, "git", "add", "tasks/obsolete.md")
        sh(self.w, "git", "commit", "-qm", "new task: obsolete")
        sh(self.w, "git", "push", "-q")
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        sh(self.w, "git", "rm", "-q", "tasks/obsolete.md")
        sh(self.w, "git", "commit", "-qm", "remove obsolete task")
        out = self.tp("done", "c1").stdout
        self.assertIn("DONE c1 (on extras, not main)", out)
        main_files = self.rgit("ls-tree", "-r", "--name-only", "main").stdout.split()
        self.assertNotIn("tasks/obsolete.md", main_files)
        self.assertIn("tasks/req.md", main_files)  # only that file went
        self.assertNotIn("test_c1.txt", main_files)
        self.assertNotIn("tasks/obsolete.md", self.rgit("ls-tree", "-r", "--name-only", "extras").stdout.split())
        self.assertEqual(self.chore_merge_changes("c1"), ["test_c1.txt"])
        self.assertIn("status: done", self.rgit("show", "main:tasks/c1.md").stdout)

    def test_a_chore_without_task_file_changes_publishes_no_board_commit(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        out = self.tp("done", "c1").stdout
        self.assertNotIn("publishing", out)
        self.assertNotIn("board: task files from chore", self.rgit("log", "--format=%s", "main").stdout)
        self.assertIn("DONE c1 (on extras, not main)", out)

    def test_a_chore_whose_only_commits_are_task_files_merges_no_code_into_extras(self):
        self.tp("claim", "c1", "--force")
        self.tp("new", "found", "Found while on c1", *EXEMPT)
        sh(self.w, "git", "add", "tasks/found.md")
        sh(self.w, "git", "commit", "-qm", "new task: found")
        main_before = self.ref("main")
        out = self.tp("done", "c1").stdout
        self.assertIn("DONE c1 (on extras, not main)", out)
        self.assertIn("c1 has no code commits", out)
        self.assertIn("title: Found while on c1", self.rgit("show", "main:tasks/found.md").stdout)
        self.assertNotIn("chore: c1", self.rgit("log", "--format=%s", "extras").stdout)
        # extras was created from main after the task file was published
        self.assertEqual(self.rgit("merge-base", "--is-ancestor", main_before, "extras", check=False).returncode, 0)
        self.assertIn("tasks/found.md", self.rgit("ls-tree", "-r", "--name-only", "extras").stdout.split())

    def install_main_hook(self, body):
        hook = self.tmp / "remote.git" / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nwhile read old new ref; do\n"
                        '  if [ "$ref" = refs/heads/main ] && '
                        'git log -1 --format=%s "$new" | grep -q "^board: task files from chore"; then\n'
                        f"{body}\n  fi\ndone\nexit 0\n")
        hook.chmod(0o755)

    def test_remote_refusing_the_task_file_push_fails_without_touching_extras(self):
        self.install_main_hook('    echo "main is protected" >&2; exit 1')
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.tp("new", "found", "Found while on c1", *EXEMPT)
        sh(self.w, "git", "add", "tasks/found.md")
        sh(self.w, "git", "commit", "-qm", "new task: found")
        main_before = self.ref("main")
        p = self.tp("done", "c1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("PUSH FAILED", p.stderr)
        self.assertIn("could not be published", p.stderr)
        self.assertEqual(self.ref("main"), main_before)
        self.assertIsNone(self.ref("extras"))
        self.assertIn("status: in_progress", self.rgit("show", "main:tasks/c1.md").stdout)
        # the chore's work stays in the clone, task file included
        self.assertTrue((self.w / "test_c1.txt").exists())
        self.assertTrue((self.w / "tasks" / "found.md").exists())
        self.assertEqual(sh(self.w, "git", "status", "--porcelain", "--untracked-files=no").stdout.strip(), "")

    def test_lost_race_publishing_task_files_is_retried_on_top_of_the_winner(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.tp("new", "found", "Found while on c1", *EXEMPT)
        sh(self.w, "git", "add", "tasks/found.md")
        sh(self.w, "git", "commit", "-qm", "new task: found")
        o = self.other_clone("o")
        (o / "main_work.txt").write_text("main work\n")
        sh(o, "git", "add", "main_work.txt")
        sh(o, "git", "commit", "-qm", "main: main_work.txt")
        winner = sh(o, "git", "rev-parse", "HEAD").stdout.strip()
        flag = self.tmp / "raced"
        # the first publish attempt: another agent's push lands on main just before ours is accepted
        self.install_main_hook(
            f'    if [ ! -e "{flag}" ]; then touch "{flag}"\n'
            "      unset GIT_DIR GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES\n"
            f'      git -C "{o}" push -q origin HEAD:refs/heads/main || exit 2\n'
            '      echo "raced" >&2; exit 1\n    fi')
        out = self.tp("done", "c1").stdout
        self.assertTrue(flag.exists())
        self.assertIn("publishing c1's task files lost a race; trying again", out)
        self.assertIn("DONE c1 (on extras, not main)", out)
        self.assertEqual(self.rgit("merge-base", "--is-ancestor", winner, "main", check=False).returncode, 0)
        self.assertIn("title: Found while on c1", self.rgit("show", "main:tasks/found.md").stdout)
        self.assertEqual(self.rgit("log", "--format=%s", "main").stdout.count("board: task files from chore c1"), 1)
        main_files = self.rgit("ls-tree", "-r", "--name-only", "main").stdout.split()
        self.assertIn("main_work.txt", main_files)
        self.assertNotIn("test_c1.txt", main_files)
        self.assertEqual(self.chore_merge_changes("c1"), ["test_c1.txt"])
        self.assertIn("status: done", self.rgit("show", "main:tasks/c1.md").stdout)

    def chore_with_new_task_file(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.tp("new", "found", "Found while on c1", *EXEMPT)
        sh(self.w, "git", "add", "tasks/found.md")
        sh(self.w, "git", "commit", "-qm", "new task: found")

    GH006 = '    echo "error: GH006: Protected branch update failed for refs/heads/main." >&2; exit 1'

    def test_transient_failure_publishing_task_files_is_reported_by_its_cause_and_retried(self):
        self.chore_with_new_task_file()
        flag = self.tmp / "failed_once"
        # GitHub's GH006 for a valid push, once: neither a refusal nor a lost race
        self.install_main_hook(f'    if [ ! -e "{flag}" ]; then touch "{flag}"\n{self.GH006}\n    fi')
        out = self.tp("done", "c1").stdout
        self.assertTrue(flag.exists())
        self.assertIn("publishing c1's task files to main failed (", out)
        self.assertIn("GH006", out)
        self.assertNotIn("lost a race", out)
        self.assertIn("DONE c1 (on extras, not main)", out)
        self.assertIn("title: Found while on c1", self.rgit("show", "main:tasks/found.md").stdout)
        self.assertEqual(self.rgit("log", "--format=%s", "main").stdout.count("board: task files from chore c1"), 1)
        self.assertEqual(self.chore_merge_changes("c1"), ["test_c1.txt"])

    def test_persistent_non_race_failure_publishing_task_files_names_main_and_leaves_extras_alone(self):
        self.chore_with_new_task_file()
        self.install_main_hook(self.GH006)  # every attempt: retried 5 times, then PUSH FAILED (not BUSY)
        main_before = self.ref("main")
        p = self.tp("done", "c1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout.count("publishing c1's task files to main failed ("), 5)
        self.assertNotIn("lost a race", p.stdout)
        self.assertIn("PUSH FAILED", p.stderr)
        self.assertIn("Could not push main 5 times (not a lost race)", p.stderr)
        self.assertNotIn("extras", p.stderr)
        self.assertNotIn("BUSY", p.stderr)
        self.assertEqual(self.ref("main"), main_before)
        self.assertIsNone(self.ref("extras"))
        self.assertIn("status: in_progress", self.rgit("show", "main:tasks/c1.md").stdout)
        self.assertTrue((self.w / "tasks" / "found.md").exists())

    def test_publishing_task_files_losing_every_race_is_busy_on_main(self):
        self.chore_with_new_task_file()
        o = self.other_clone("o")
        # every attempt: another agent's push lands on main just before ours is accepted
        self.install_main_hook(
            "    unset GIT_DIR GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES\n"
            f'    git -C "{o}" pull -q --no-rebase && git -C "{o}" commit -q --allow-empty -m "main: other" '
            f'&& git -C "{o}" push -q origin HEAD:refs/heads/main || exit 2\n'
            '    echo "raced" >&2; exit 1')
        p = self.tp("done", "c1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout.count("publishing c1's task files lost a race; trying again"), 5)
        self.assertIn("BUSY: main kept changing (other agents pushed): lost the push race 5 times", p.stderr)
        self.assertNotIn("PUSH FAILED", p.stderr)
        self.assertIsNone(self.ref("extras"))
        self.assertIn("status: in_progress", self.rgit("show", "main:tasks/c1.md").stdout)

    def test_required_task_still_goes_to_main(self):
        self.tp("claim", "req")
        self.commit("feature.txt")
        self.assertIn("DONE req", self.tp("done", "req").stdout)
        self.assertIn("feature.txt", self.rgit("ls-tree", "--name-only", "main").stdout)
        self.assertIsNone(self.ref("extras"))

    def test_chore_conflicting_with_extras_is_refused(self):
        self.tp("claim", "c1", "--force")
        self.commit("shared.txt", "one\n")
        self.tp("done", "c1")
        extras = self.ref("extras")
        self.tp("claim", "c2", "--force")
        self.commit("shared.txt", "two\n")
        p = self.tp("done", "c2", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("conflicts with extras", p.stderr)
        self.assertEqual(self.ref("extras"), extras)
        self.assertIn("status: in_progress", self.rgit("show", "main:tasks/c2.md").stdout)

    def test_status_shows_extras_ahead_of_main(self):
        self.assertNotIn("extras:", self.tp("status").stdout)
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.commit("test_c1b.txt")
        self.tp("done", "c1")
        self.tp("claim", "c2", "--force")
        self.commit("test_c2.txt")
        self.tp("done", "c2")
        self.push_to_main_from_other_clone("main_news.txt")  # main's news are not "extras ahead"
        out = self.tp("status").stdout
        self.assertIn("extras: 2 chore(s) ahead of main, 3 file(s) changed; 2 chore(s) merged into extras in total",
                      out)

    def other_clone(self, name, *args):
        sh(self.tmp, "git", "clone", "-q", *args, "remote.git", name)
        o = self.tmp / name
        sh(o, "git", "config", "user.email", "o@t")
        sh(o, "git", "config", "user.name", "other")
        return o

    def test_lost_push_race_on_extras_is_retried_on_top_of_the_winner(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.tp("done", "c1")
        # another chore lands on extras while c2's check runs: c2's push loses and is rebuilt on top of it
        o = self.other_clone("o", "-b", "extras")
        (o / "other_chore.txt").write_text("other\n")
        sh(o, "git", "add", "other_chore.txt")
        sh(o, "git", "commit", "-qm", "chore: cx: another chore")
        winner = sh(o, "git", "rev-parse", "HEAD").stdout.strip()
        self.tp("claim", "c2", "--force")
        self.commit("test_c2.txt")
        flag = self.tmp / "raced"
        race = f'if [ ! -e "{flag}" ]; then touch "{flag}"; git -C "{o}" push -q origin HEAD:refs/heads/extras; fi'
        out = self.tp("done", "c2", TASK_CHECK=race, TASK_CHORE_CHECKS="1").stdout
        self.assertIn("extras changed while checking; merging again", out)
        self.assertIn("DONE c2 (on extras, not main)", out)
        self.assertEqual(self.rgit("merge-base", "--is-ancestor", winner, "extras", check=False).returncode, 0)
        self.assertEqual(self.rgit("log", "-1", "--format=%s", "extras").stdout.strip(), "chore: c2: Chore two")
        files = self.rgit("ls-tree", "--name-only", "extras").stdout.split()
        for f in ("test_c1.txt", "other_chore.txt", "test_c2.txt"):
            self.assertIn(f, files)
        self.assertNotIn("test_c2.txt", self.rgit("ls-tree", "--name-only", "main").stdout.split())
        self.assertIn("status: done", self.rgit("show", "main:tasks/c2.md").stdout)

    def test_remote_refusing_extras_push_fails_without_marking_done(self):
        hook = self.tmp / "remote.git" / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\nwhile read old new ref; do\n  if [ "$ref" = refs/heads/extras ]; then '
                        'echo "extras is protected" >&2; exit 1; fi\ndone\nexit 0\n')
        hook.chmod(0o755)
        self.tp("claim", "c1", "--force")
        main_before = self.ref("main")
        self.commit("test_c1.txt")
        p = self.tp("done", "c1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("PUSH FAILED", p.stderr)
        self.assertIn("refuses pushes to extras", p.stderr)
        self.assertIsNone(self.ref("extras"))
        self.assertEqual(self.ref("main"), main_before)
        self.assertIn("status: in_progress", self.rgit("show", "main:tasks/c1.md").stdout)
        self.assertTrue((self.w / "test_c1.txt").exists())  # the work stays in the clone

    def test_chore_without_code_commits_marks_done_and_merges_nothing(self):
        self.tp("claim", "c1", "--force")
        main_before = self.ref("main")
        out = self.tp("done", "c1").stdout
        self.assertIn("c1 has no code commits", out)
        self.assertIn("DONE c1 (on extras, not main)", out)
        self.assertEqual(self.ref("extras"), main_before)  # created from main, no empty chore merge
        self.assertNotIn("chore: c1", self.rgit("log", "--format=%s", "extras").stdout)
        self.assertIn("status: done", self.rgit("show", "main:tasks/c1.md").stdout)

    def test_chore_no_longer_owned_is_refused_before_touching_extras(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.tp("drop", "c1", "--note", "not wanted any more", "--force", who="human")
        p = self.tp("done", "c1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED", p.stderr)
        self.assertIn("not owned by agent-1", p.stderr)
        self.assertIsNone(self.ref("extras"))
        self.assertIn("status: dropped", self.rgit("show", "main:tasks/c1.md").stdout)
        self.assertTrue((self.w / "test_c1.txt").exists())

    def test_ownership_lost_during_check_is_refused_and_says_work_is_on_extras(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        o = self.other_clone("o")
        drop = (f'cd "{o}" && TASK_OWNER=human "{sys.executable}" tasks.py drop c1 --note taken-away --force '
                '>/dev/null 2>&1; true')
        p = self.tp("done", "c1", check=False, TASK_CHECK=drop, TASK_CHORE_CHECKS="1")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("no longer yours", p.stderr)
        self.assertIn("on extras", p.stderr)
        self.assertIn("test_c1.txt", self.rgit("ls-tree", "--name-only", "extras").stdout.split())
        self.assertIn("status: dropped", self.rgit("show", "main:tasks/c1.md").stdout)
        self.assertNotIn("test_c1.txt", self.rgit("ls-tree", "--name-only", "main").stdout.split())

    def test_main_conflicting_with_extras_is_refused_with_hold_hint(self):
        self.tp("claim", "c1", "--force")
        self.commit("shared.txt", "chore version\n")
        self.tp("done", "c1")
        extras = self.ref("extras")
        self.push_to_main_from_other_clone("shared.txt")  # main adds the same file differently
        self.tp("claim", "c2", "--force")
        self.commit("test_c2.txt")
        p = self.tp("done", "c2", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("merging main into extras conflicts in: shared.txt", p.stderr)
        self.assertIn("hold c2", p.stderr)
        self.assertEqual(self.ref("extras"), extras)
        self.assertIn("status: in_progress", self.rgit("show", "main:tasks/c2.md").stdout)
        self.assertEqual(sh(self.w, "git", "worktree", "list").stdout.count("\n"), 1)  # temp worktree gone
        self.assertEqual(sh(self.w, "git", "symbolic-ref", "--short", "HEAD").stdout.strip(), "main")

    def test_status_and_done_without_a_remote(self):
        self.tp("claim", "c1", "--force")
        self.commit("test_c1.txt")
        self.tp("done", "c1")
        self.assertIn("extras: 1 chore(s) ahead of main", self.tp("status").stdout)
        # unreachable remote: status still works, just without the extras line
        sh(self.w, "git", "remote", "set-url", "origin", str(self.tmp / "missing.git"))
        p = self.tp("status")
        self.assertNotIn("extras:", p.stdout)
        # no remote at all: status works; done on a chore refuses (extras lives on the remote)
        sh(self.w, "git", "remote", "remove", "origin")
        p = self.tp("status")
        self.assertIn("required done:", p.stdout)
        self.assertNotIn("extras:", p.stdout)
        self.tp("claim", "c2", "--force")
        self.commit("test_c2.txt")
        p = self.tp("done", "c2", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("is a chore", p.stderr)
        self.assertIn("no upstream", p.stderr)

    def test_chore_checks_setting(self):
        def runs(value):
            e = {k: v for k, v in os.environ.items() if not k.startswith(("TASK_", "TASKS_"))}
            if value is not None:
                e["TASK_CHORE_CHECKS"] = value
            return sh(self.w, sys.executable, "-c", "import tasks; print(tasks.chore_checks())", env=e).stdout.strip()
        self.assertEqual(runs(None), "3")
        self.assertEqual(runs(""), "3")
        self.assertEqual(runs("5"), "5")
        self.assertEqual(runs("1"), "1")
        self.assertEqual(runs("0"), "1")  # always at least once
        self.assertEqual(runs("-2"), "1")
        self.assertEqual(runs("abc"), "3")

    def test_repos_sync_publishes_main_only(self):
        # repos.py pushes what it split from HEAD after resetting the clone to its upstream (main)
        src = (SRC / "repos.py").read_text()
        self.assertNotIn("extras", src)
        self.assertIn('T.git("reset", "-q", "--hard", "@{u}")', src)


if __name__ == "__main__":
    unittest.main()
