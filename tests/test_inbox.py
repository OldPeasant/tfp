#!/usr/bin/env python3
"""Tests for the inbox (D13, D26): `propose` creates an `inbox` item that `next`/`claim` never offer, a known
signature adds an occurrence instead of a new item (dedup, also for recently closed items), `triage` stores a
proposal, and a human runs `inbox`, `accept`, `merge` and `close`. The inbox shows apart, with its size, in
`list`, BOARD.md, board.html and the dashboard snapshot.
Runs tasks.py against a local bare remote in a temp dir (also with the board on its own branch).
Run: python3 tests/test_inbox.py"""
import os, re, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True


def sh(cwd, *a, env=None, check=True):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


class Inbox(unittest.TestCase):
    migrated = False

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        sh(self.tmp, "git", "init", "-q", "--bare", "-b", "main", "remote.git")
        sh(self.tmp, "git", "clone", "-q", "remote.git", "w")
        self.w = self.tmp / "w"
        sh(self.w, "git", "config", "user.email", "human@t")
        sh(self.w, "git", "config", "user.name", "human")
        for f in ("tasks.py", "board.py"):
            shutil.copy(SRC / f, self.w / f)
        shutil.copytree(SRC / "templates" / "kinds", self.w / "templates" / "kinds")
        (self.w / "tasks").mkdir()
        (self.w / "tasks" / "base.md").write_text("---\ntitle: Base\nstatus: todo\nowner:\ndeps: []\nprio: 2\n---\n")
        (self.w / ".gitignore").write_text("BOARD.md\nboard.html\n")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-q", "-u", "origin", "main")
        if self.migrated:
            self.tp("board", "init")

    def env(self, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith("TASK_")}
        env.update(TASKS_ROOT=str(self.w), TASK_OWNER="x/agent-1", **kw)
        return env

    def tp(self, *a, check=True, **kw):
        return sh(self.w, sys.executable, "tasks.py", *a, env=self.env(**kw), check=check)

    def task(self, tid):
        return self.tp("show", tid).stdout

    def field(self, tid, k):
        m = re.search(rf"^{k}: ?(.*)$", self.task(tid), re.M)
        return m and m[1]

    def remote_has(self, tid):
        ref = "origin/board" if self.migrated else "origin/main"
        sh(self.w, "git", "fetch", "-q")
        return sh(self.w, "git", "cat-file", "-e", f"{ref}:tasks/{tid}.md", check=False).returncode == 0

    # --- propose ---
    def test_propose_creates_inbox_item_never_offered(self):
        out = self.tp("propose", "cve-1", "Upgrade lodash", "--kind", "bug", "--source", "trivy",
                      "--signature", "GHSA-1:lodash").stdout
        self.assertIn("PROPOSED cve-1", out)
        self.assertTrue(self.remote_has("cve-1"))  # pushed, like other board changes
        self.assertEqual(self.field("cve-1", "status"), "inbox")
        self.assertEqual(self.field("cve-1", "kind"), "bug")
        self.assertEqual(self.field("cve-1", "source"), "trivy")
        self.assertEqual(self.field("cve-1", "signature"), "GHSA-1:lodash")
        self.assertNotIn("cve-1", self.tp("next").stdout)
        r = self.tp("claim", "cve-1", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("inbox", r.stderr)
        r = self.tp("claim", "cve-1", "--force", check=False)  # not even with --force
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("CLAIMED base", self.tp("claim").stdout)  # claim without id skips it too
        self.tp("release", "base")

    def test_propose_refuses_bad_input(self):
        self.assertIn("unknown kind", self.tp("propose", "x", "X", "--kind", "nope", check=False).stderr)
        self.assertIn("bad id", self.tp("propose", "X Y", "X", check=False).stderr)
        self.assertIn("exists", self.tp("propose", "base", "X", check=False).stderr)

    # --- dedup ---
    def test_same_signature_adds_occurrence(self):
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        out = self.tp("propose", "a2", "Finding again", "--signature", "S:1", "--source", "scan 2").stdout
        self.assertIn("DUPLICATE", out)
        self.assertIn("a1", out)
        self.assertFalse(self.remote_has("a2"))
        self.assertEqual(self.field("a1", "occurrences"), "2")
        self.assertIn("OCCURRENCE", self.task("a1"))
        self.assertIn("scan 2", self.task("a1"))

    def test_signature_on_accepted_item_dedups(self):
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        self.tp("accept", "a1")
        self.assertIn("DUPLICATE", self.tp("propose", "a2", "Again", "--signature", "S:1").stdout)
        self.assertEqual(self.field("a1", "status"), "todo")

    def test_closed_item_keeps_reason_and_dedup_honours_it(self):
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        self.assertIn("CLOSED", self.tp("close", "a1", "--reason", "not reachable in our code").stdout)
        self.assertEqual(self.field("a1", "status"), "dropped")
        self.assertEqual(self.field("a1", "closed"), "not reachable in our code")
        out = self.tp("propose", "a2", "Again", "--signature", "S:1").stdout
        self.assertIn("DUPLICATE", out)
        self.assertIn("not reachable in our code", out)
        self.assertEqual(self.field("a1", "status"), "dropped")  # stays closed
        self.assertEqual(self.field("a1", "occurrences"), "2")
        self.assertFalse(self.remote_has("a2"))
        self.assertIn("not reachable in our code", self.tp("inbox", "--all").stdout)

    def test_long_closed_item_no_longer_dedups(self):
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        self.tp("close", "a1", "--reason", "no action")
        out = self.tp("propose", "a2", "Again", "--signature", "S:1", TASK_DEDUP_DAYS="0").stdout
        self.assertIn("PROPOSED a2", out)

    # --- triage proposals ---
    def test_triage_stores_proposals(self):
        self.tp("propose", "a1", "Finding")
        self.tp("triage", "a1", "accept", "--kind", "bug", "--prio", "1", "--deps", "base", "--note", "real bug")
        self.assertEqual(self.field("a1", "proposal"), "accept kind=bug prio=1 deps=base")
        self.assertEqual(self.field("a1", "status"), "inbox")  # a proposal changes nothing else
        self.tp("triage", "a1", "merge", "base")
        self.assertEqual(self.field("a1", "proposal"), "merge base")
        self.tp("triage", "a1", "close", "--reason", "expected behaviour")
        self.assertEqual(self.field("a1", "proposal"), "close expected behaviour")
        out = self.tp("inbox").stdout
        self.assertIn("inbox (1)", out)
        self.assertIn("proposal:  close expected behaviour", out)
        self.assertIn("python tasks.py close a1", out)
        self.assertIn("TRIAGE", self.task("a1"))
        self.assertIn("unknown kind", self.tp("triage", "a1", "accept", "--kind", "x", check=False).stderr)
        self.assertIn("unknown dependency", self.tp("triage", "a1", "accept", "--deps", "nope", check=False).stderr)
        self.assertNotEqual(self.tp("triage", "a1", "close", check=False).returncode, 0)  # no reason
        self.assertNotEqual(self.tp("triage", "base", "close", "--reason", "x", check=False).returncode, 0)

    # --- human confirmation ---
    def test_accept_uses_proposal_and_overrides(self):
        self.tp("propose", "a1", "Finding")
        self.tp("triage", "a1", "accept", "--kind", "bug", "--prio", "1", "--deps", "base")
        self.assertIn("ACCEPTED a1", self.tp("accept", "a1").stdout)
        self.assertEqual(self.field("a1", "status"), "todo")
        self.assertEqual(self.field("a1", "kind"), "bug")
        self.assertEqual(self.field("a1", "prio"), "1")
        self.assertEqual(self.field("a1", "deps"), "[base]")
        self.tp("propose", "a2", "Other")
        self.tp("triage", "a2", "accept", "--kind", "bug", "--prio", "1")
        self.tp("accept", "a2", "--kind", "chore", "--prio", "3")
        self.assertEqual(self.field("a2", "kind"), "chore")
        self.assertEqual(self.field("a2", "prio"), "3")
        self.assertIn("overrides", self.task("a2"))
        self.assertIn("a2", self.tp("next").stdout + self.tp("list").stdout)
        self.assertIn("REFUSED", self.tp("accept", "a2", check=False).stderr)  # not in the inbox any more

    def test_merge_moves_signature_and_occurrences(self):
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        self.tp("propose", "a2", "Same thing", "--signature", "S:2")
        self.assertIn("MERGED a2 into a1", self.tp("merge", "a2", "a1").stdout)
        self.assertEqual(self.field("a2", "status"), "dropped")
        self.assertEqual(self.field("a2", "merged_into"), "a1")
        self.assertEqual(self.field("a1", "signature"), "S:1, S:2")
        self.assertEqual(self.field("a1", "occurrences"), "2")
        out = self.tp("propose", "a3", "Again", "--signature", "S:2").stdout
        self.assertIn("a1", out)  # dedup finds the open item it was merged into
        self.assertEqual(self.field("a1", "occurrences"), "3")
        self.assertNotEqual(self.tp("merge", "a1", "a1", check=False).returncode, 0)
        self.assertNotEqual(self.tp("merge", "a1", "nope", check=False).returncode, 0)

    def test_undrop_closed_item_returns_to_inbox(self):
        self.tp("propose", "a1", "Finding")
        self.tp("close", "a1", "--reason", "noise")
        self.assertIn("back in the inbox", self.tp("undrop", "a1").stdout)
        self.assertEqual(self.field("a1", "status"), "inbox")
        self.assertEqual(self.field("a1", "closed"), "")

    # --- shown apart ---
    def test_inbox_shown_apart_with_size(self):
        self.tp("propose", "a1", "Finding one", "--kind", "bug")
        self.tp("propose", "a2", "Finding two")
        lst = self.tp("list").stdout
        self.assertIn("inbox (2", lst)
        self.assertIn("required done: 0/1", lst)  # inbox items are not part of the plan
        self.tp("graph")
        md = (self.w / "BOARD.md").read_text()
        self.assertIn("## Inbox (2)", md)
        self.assertIn("| a1 | bug |", md)
        self.assertNotIn("a1[", md.split("## Inbox")[0])  # not in the graph or the task table
        self.assertIn("Required tasks done: 0/1", md)
        html = (self.w / "board.html").read_text()
        self.assertIn("Inbox (2)", html)
        self.assertIn("2</b> in the inbox", html)


class InboxMigrated(Inbox):
    """The same, with the board on its own branch (D12)."""
    migrated = True


if __name__ == "__main__":
    unittest.main()
