#!/usr/bin/env python3
"""Tests for wip/<id>, the backup branch of a task's unfinished work: it is replaced only by a clone that
pushed it there last or already has all its commits, so another agent's saved work is never overwritten.
Also: `redo` saves an attempt only for the task's current owner and never overwrites another attempt
branch. The first test is the behaviour the TLA+ model found (paper/tla): a machine sleeps after a heartbeat, past
its lease; another agent takes the task over and releases it; the woken runner's backup used to
force-push over that agent's saved work. Runs tasks.py against a local bare remote with two agent clones.
Run: python3 tests/test_wip_backup.py"""
import os, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True


def sh(cwd, *a, env=None, check=True):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


class WipBackup(unittest.TestCase):
    """A bare remote with task `a`, a human's clone and two agent clones A and B."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        sh(self.tmp, "git", "init", "-q", "--bare", "-b", "main", "remote.git")
        self.human = self.clone("human")
        for f in ("tasks.py", "board.py"):
            shutil.copy(SRC / f, self.human / f)
        self.tp(self.human, "human", "new", "a", "Task A", "--quality-exempt", "test fixture")
        sh(self.human, "git", "add", "-A")
        sh(self.human, "git", "commit", "-qm", "init")
        sh(self.human, "git", "push", "-q", "-u", "origin", "main")
        self.A, self.B = self.clone("A"), self.clone("B")

    def clone(self, name):
        sh(self.tmp, "git", "clone", "-q", "remote.git", name)
        c = self.tmp / name
        sh(c, "git", "config", "user.email", f"{name}@t")
        sh(c, "git", "config", "user.name", name)
        sh(c, "git", "pull", "-q", check=False)
        return c

    def env(self, clone, who, **extra):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("TASK_", "TASKS_"))}
        e.update(TASKS_ROOT=str(clone), TASK_OWNER=who, **extra)
        return e

    def tp(self, clone, who, *a, check=True, **extra):
        return sh(clone, sys.executable, "tasks.py", *a, env=self.env(clone, who, **extra), check=check)

    def backup(self, clone, who):
        """What the runner does after a successful heartbeat (agents.py): back the clone up to wip/a."""
        return sh(clone, sys.executable, "-c", "import tasks; print(tasks.push_wip('a'))",
                  env=self.env(clone, who)).stdout.strip()

    def commit(self, clone, name):
        (clone / name).write_text(f"{name}\n")
        sh(clone, "git", "add", name)
        sh(clone, "git", "commit", "-qm", f"work: {name}")

    def human_pushes(self, name):
        sh(self.human, "git", "pull", "-q", "--rebase")
        self.commit(self.human, name)
        sh(self.human, "git", "push", "-q")

    def merge_wip(self, clone):
        sh(clone, "git", "fetch", "-q")
        sh(clone, "git", "merge", "-q", "--no-edit", "origin/wip/a")

    def wip_files(self):
        p = sh(self.tmp, "git", "--git-dir=remote.git", "ls-tree", "--name-only", "wip/a", check=False)
        return set(p.stdout.split()) if p.returncode == 0 else None

    def takeover(self):
        """A claims `a` with a 1 s lease and lets it expire; B takes the task over."""
        self.tp(self.A, "A", "claim", "a", TASK_LEASE="1")
        self.commit(self.A, "a1.txt")
        return lambda: (time.sleep(2), self.assertIn("took over", self.tp(self.B, "B", "claim", "a").stdout))

    def test_late_backup_does_not_overwrite_new_owners_saved_work(self):
        take = self.takeover()
        take()                                   # A's machine slept past its lease
        self.commit(self.B, "b1.txt")
        self.tp(self.B, "B", "release", "a", "--note", "handing on")  # B's work is saved to wip/a
        self.assertIn("b1.txt", self.wip_files())
        self.commit(self.A, "a2.txt")            # A wakes up; its runner backs up as after a heartbeat
        self.assertEqual(self.backup(self.A, "A"), "behind")
        self.assertIn("b1.txt", self.wip_files())
        self.assertNotIn("a2.txt", self.wip_files())

    def test_own_backup_is_replaced_after_a_rebase(self):
        self.tp(self.A, "A", "claim", "a")
        self.commit(self.A, "a1.txt")
        self.assertEqual(self.backup(self.A, "A"), "ok")
        self.human_pushes("unrelated.txt")
        sh(self.A, "git", "pull", "-q", "--rebase")  # rebased: the old backup is no ancestor of HEAD
        self.commit(self.A, "a2.txt")
        self.assertEqual(self.backup(self.A, "A"), "ok")  # it is the backup this clone pushed
        self.assertTrue({"a1.txt", "a2.txt"} <= self.wip_files())

    def test_backup_with_the_same_commits_rebased_is_allowed_without_record(self):
        self.tp(self.A, "A", "claim", "a")
        self.commit(self.A, "a1.txt")
        self.assertEqual(self.backup(self.A, "A"), "ok")
        self.human_pushes("unrelated.txt")
        sh(self.A, "git", "pull", "-q", "--rebase")
        rec = sh(self.A, "git", "rev-parse", "--git-path", "tfp-wip/a").stdout.strip()
        (self.A / rec).unlink()                  # e.g. a fresh clone: only the content counts
        self.assertEqual(self.backup(self.A, "A"), "ok")  # a1 is in HEAD as the same change

    def test_new_owner_must_merge_wip_before_saving_over_it(self):
        self.tp(self.A, "A", "claim", "a")
        self.commit(self.A, "a1.txt")
        self.tp(self.A, "A", "release", "a", "--note", "handing on")
        self.tp(self.B, "B", "claim", "a")       # B ignores "merge wip/a first"
        self.commit(self.B, "b1.txt")
        p = self.tp(self.B, "B", "release", "a", "--note", "giving up", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Merge them first", p.stderr)
        self.assertIn("a1.txt", self.wip_files())  # A's saved work is untouched
        self.assertNotIn("b1.txt", self.wip_files())
        self.merge_wip(self.B)
        self.tp(self.B, "B", "release", "a", "--note", "giving up")
        self.assertTrue({"a1.txt", "b1.txt"} <= self.wip_files())

    def test_done_deletes_wip_once_its_work_is_on_main(self):
        self.tp(self.A, "A", "claim", "a")
        self.commit(self.A, "a1.txt")
        self.assertEqual(self.backup(self.A, "A"), "ok")
        self.assertIn("DONE a", self.tp(self.A, "A", "done", "a", "--force").stdout)
        self.assertIsNone(self.wip_files())

    def test_done_keeps_wip_with_another_agents_commits(self):
        take = self.takeover()
        self.assertEqual(self.backup(self.A, "A"), "ok")  # A's heartbeat and backup, then its machine sleeps
        take()
        self.merge_wip(self.B)
        self.commit(self.A, "a2.txt")            # A wakes up: wip/a is still its own backup, so it may replace it
        self.assertEqual(self.backup(self.A, "A"), "ok")
        self.commit(self.B, "b1.txt")
        p = self.tp(self.B, "B", "done", "a", "--force")
        self.assertIn("DONE a", p.stdout)
        self.assertIn("kept origin/wip/a", p.stderr)
        self.assertIn("a2.txt", self.wip_files())  # A's late work is not deleted with the branch

    def test_redo_by_an_agent_whose_task_was_taken_over_is_refused(self):
        take = self.takeover()
        take()                                   # A's clone still believes it owns `a`
        p = self.tp(self.A, "A", "redo", "a", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("REFUSED", p.stderr)
        self.assertTrue((self.A / "a1.txt").exists())  # A's clone is not reset: its work is still there
        branches = sh(self.tmp, "git", "--git-dir=remote.git", "branch", "--list", "wip/*").stdout
        self.assertNotIn("attempt", branches)

    def test_an_attempt_branch_is_never_overwritten(self):
        self.tp(self.B, "B", "claim", "a")
        self.commit(self.B, "b1.txt")
        sh(self.B, "git", "push", "-q", "origin", "HEAD:refs/heads/wip/a-attempt1")  # another agent's attempt
        theirs = sh(self.tmp, "git", "--git-dir=remote.git", "rev-parse", "wip/a-attempt1").stdout
        self.commit(self.A, "a1.txt")
        n = sh(self.A, sys.executable, "-c", "import tasks; print(tasks.save_attempt('a', 1))",
               env=self.env(self.A, "A")).stdout.strip()  # as if A had listed the attempts a moment earlier
        self.assertEqual(n, "2")
        self.assertEqual(sh(self.tmp, "git", "--git-dir=remote.git", "rev-parse", "wip/a-attempt1").stdout, theirs)
        files = sh(self.tmp, "git", "--git-dir=remote.git", "ls-tree", "--name-only", "wip/a-attempt2").stdout
        self.assertIn("a1.txt", files)

    def test_redo_saves_the_attempt_and_keeps_the_task(self):
        self.tp(self.A, "A", "claim", "a")
        self.commit(self.A, "a1.txt")
        out = self.tp(self.A, "A", "redo", "a").stdout
        self.assertIn("REDO a", out)
        files = sh(self.tmp, "git", "--git-dir=remote.git", "ls-tree", "--name-only", "wip/a-attempt1").stdout
        self.assertIn("a1.txt", files)
        self.assertIn("owner: A", sh(self.tmp, "git", "--git-dir=remote.git", "show", "main:tasks/a.md").stdout)


if __name__ == "__main__":
    unittest.main()
