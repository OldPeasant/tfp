#!/usr/bin/env python3
"""Tests for the inbox (D13, D26): `propose` creates an `inbox` item that `next`/`claim` never offer, a known
signature adds an occurrence instead of a new item (dedup, also for recently closed items), `triage` stores a
proposal, and a human runs `inbox`, `accept`, `merge` and `close`. The inbox shows apart, with its size, in
`list`, BOARD.md, board.html and the dashboard server's snapshot (dashboard/server.py; the Angular UI
in dashboard/web has no tests here).
Runs tasks.py against a local bare remote in a temp dir (also with the board on its own branch).
Run: python3 tests/test_inbox.py"""
import importlib.util, json, os, re, shlex, shutil, subprocess, sys, tempfile, time, unittest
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
        for f in ("tasks.py", "board.py", "agents.py"):  # agents.py: the dashboard server imports it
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

    # --- more edge cases (test-writer) ---
    def test_propose_refuses_empty_title_and_comma_in_signature(self):
        self.assertIn("title is empty", self.tp("propose", "a1", "   ", check=False).stderr)
        self.assertIn("can't contain ','", self.tp("propose", "a1", "T", "--signature", "S:1,S:2", check=False).stderr)
        self.assertFalse(self.remote_has("a1"))

    def test_open_item_wins_over_recently_closed_one(self):
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        self.tp("close", "a1", "--reason", "noise")
        self.assertIn("PROPOSED a2", self.tp("propose", "a2", "Again", "--signature", "S:1", TASK_DEDUP_DAYS="0").stdout)
        out = self.tp("propose", "a3", "Third", "--signature", "S:1").stdout  # a1 closed recently, a2 is open
        self.assertIn("is a2 (inbox)", out)
        self.assertEqual(self.field("a2", "occurrences"), "2")
        self.assertEqual(self.field("a1", "occurrences"), "1")
        self.assertFalse(self.remote_has("a3"))

    def test_bad_dedup_days_is_refused(self):
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        self.tp("close", "a1", "--reason", "noise")
        r = self.tp("propose", "a2", "Again", "--signature", "S:1", TASK_DEDUP_DAYS="soon", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("TASK_DEDUP_DAYS must be a number", r.stderr)
        self.assertFalse(self.remote_has("a2"))

    def test_done_item_within_window_dedups_and_can_be_merged_into(self):
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        self.tp("accept", "a1")
        self.tp("claim", "a1")
        self.tp("done", "a1", "--force", "--skip-check")
        out = self.tp("propose", "a2", "Again", "--signature", "S:1").stdout
        self.assertIn("DUPLICATE", out)
        self.assertIn("is a1 (done)", out)
        self.assertEqual(self.field("a1", "status"), "done")  # a done item stays done
        self.assertEqual(self.field("a1", "occurrences"), "2")
        self.assertFalse(self.remote_has("a2"))
        self.tp("propose", "b1", "Same as a1", "--signature", "S:9")
        self.assertIn("MERGED b1 into a1", self.tp("merge", "b1", "a1").stdout)  # into a done item: allowed
        self.assertEqual(self.field("a1", "status"), "done")
        self.assertEqual(self.field("a1", "signature"), "S:1, S:9")
        self.assertEqual(self.field("a1", "occurrences"), "3")

    def test_merge_refuses_dropped_target_and_non_inbox_source(self):
        self.tp("propose", "a1", "Finding")
        self.tp("propose", "a2", "Other")
        self.tp("close", "a1", "--reason", "noise")
        r = self.tp("merge", "a2", "a1", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("REFUSED", r.stderr)
        self.assertIn("noise", r.stderr)
        self.assertEqual(self.field("a2", "status"), "inbox")
        r = self.tp("merge", "base", "a2", check=False)  # base is on the plan, not in the inbox
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not in the inbox", r.stderr)
        self.assertEqual(self.field("base", "status"), "todo")
        self.assertEqual(self.field("a2", "occurrences"), "1")  # nothing moved to the target

    def test_triage_refusals_and_positional_close_reason(self):
        self.tp("propose", "a1", "Finding")
        self.tp("triage", "a1", "close", "known false positive")
        self.assertEqual(self.field("a1", "proposal"), "close known false positive")
        self.tp("triage", "a1", "accept")  # defaults: the item's own kind and prio
        self.assertEqual(self.field("a1", "proposal"), "accept kind=feature prio=2")
        for args in (("merge",), ("merge", "a1"), ("merge", "nope")):
            self.assertIn("merge needs", self.tp("triage", "a1", *args, check=False).stderr)
        self.assertIn("no such task", self.tp("triage", "nope", "close", "--reason", "x", check=False).stderr)
        self.assertEqual(self.field("a1", "proposal"), "accept kind=feature prio=2")  # refusals changed nothing

    def test_accept_over_another_proposal_and_clearing_deps(self):
        self.tp("propose", "a1", "Finding")
        self.tp("triage", "a1", "merge", "base")
        self.tp("accept", "a1")
        self.assertEqual(self.field("a1", "status"), "todo")
        self.assertEqual(self.field("a1", "proposal"), "")
        self.assertIn("proposal was: merge base", self.task("a1"))
        self.tp("propose", "a2", "Other")
        self.tp("triage", "a2", "accept", "--deps", "base")
        self.tp("accept", "a2", "--deps", "")  # '' overrides the proposed deps with none
        self.assertEqual(self.field("a2", "deps"), "[]")
        self.assertIn("no such task", self.tp("accept", "nope", check=False).stderr)
        self.tp("propose", "a3", "Third")
        r = self.tp("accept", "a3", "--prio", "x", check=False)  # argparse refuses a non-number prio
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--prio", r.stderr)
        self.assertEqual(self.field("a3", "status"), "inbox")

    def test_close_refusals(self):
        self.tp("propose", "a1", "Finding")
        self.assertIn("--reason is empty", self.tp("close", "a1", "--reason", "   ", check=False).stderr)
        self.assertEqual(self.field("a1", "status"), "inbox")
        self.assertIn("REFUSED", self.tp("close", "base", "--reason", "x", check=False).stderr)
        self.assertEqual(self.field("base", "status"), "todo")
        self.tp("close", "a1", "--reason", "dup of a ticket")
        r = self.tp("close", "a1", "--reason", "again", check=False)
        self.assertIn("REFUSED", r.stderr)
        self.assertIn("closed: dup of a ticket", r.stderr)
        self.assertEqual(self.field("a1", "closed"), "dup of a ticket")  # the first reason stays

    def test_inbox_lists_most_seen_first_with_details_and_closed_items(self):
        self.tp("propose", "a1", "Seen once", "--signature", "S:a")
        self.tp("propose", "b1", "Seen twice", "--signature", "S:b", "--source", "trivy nightly")
        self.tp("propose", "b2", "Seen twice again", "--signature", "S:b")
        self.tp("triage", "b1", "accept", "--note", "looks real")
        out = self.tp("inbox").stdout
        self.assertIn("inbox (2)", out)
        self.assertLess(out.index("\nb1 "), out.index("\na1 "))  # most seen first
        self.assertRegex(out, r"\nb1  \[feature\]  seen 2x \(last \d{4}-\d\d-\d\dT[\d:]+Z\)  Seen twice\n")  # CR-7
        self.assertRegex(out, r"\na1  \[feature\]  seen 1x  Seen once\n")  # never seen again: no last
        self.assertIn("source:    trivy nightly", out)
        self.assertIn("signature: S:b", out)
        self.assertIn("proposal:  accept kind=feature prio=2 (by x/agent-1: looks real)", out)
        self.assertIn("confirm:   python tasks.py accept b1", out)
        self.assertIn("proposal:  none yet", out)
        self.tp("merge", "a1", "b1")
        self.tp("close", "b1", "--reason", "accepted risk")
        out = self.tp("inbox", "--all").stdout
        self.assertIn("inbox (0): nothing waits for a human", out)
        self.assertIn("closed (2):", out)
        self.assertIn("merged into b1", out)
        self.assertIn("accepted risk", out)

    def test_undrop_merged_item_returns_to_inbox(self):
        self.tp("propose", "a1", "Finding")
        self.tp("propose", "a2", "Dup")
        self.tp("merge", "a2", "a1")
        self.assertIn("back in the inbox", self.tp("undrop", "a2").stdout)
        self.assertEqual(self.field("a2", "status"), "inbox")
        self.assertEqual(self.field("a2", "merged_into"), "")
        self.assertNotIn("a2", self.tp("next").stdout)

    # --- fixer: review findings CR-1..CR-7, TW-1, TW-2 ---
    def test_release_and_hold_refuse_inbox_items(self):  # CR-1: only accept puts an item on the plan
        self.tp("propose", "a1", "Finding")
        for args in (("release", "a1", "--force"), ("release", "a1"), ("hold", "a1", "why", "--force"), ("hold", "a1", "why")):
            r = self.tp(*args, check=False)
            self.assertNotEqual(r.returncode, 0, args)
            self.assertIn("REFUSED: a1 is in the inbox", r.stderr, args)
            self.assertEqual(self.field("a1", "status"), "inbox", args)
            self.assertFalse(self.field("a1", "hold"), args)
        self.assertNotIn("a1", self.tp("next").stdout)

    def test_drop_then_undrop_inbox_item_returns_to_inbox(self):  # CR-1 / TW-2
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        self.tp("triage", "a1", "accept")
        self.tp("drop", "a1", "--note", "plan changed")
        self.assertEqual(self.field("a1", "status"), "dropped")
        self.assertEqual(self.field("a1", "closed"), "dropped: plan changed")
        self.assertTrue(self.field("a1", "closed_at"))
        self.assertEqual(self.field("a1", "proposal"), "")
        self.assertIn("back in the inbox", self.tp("undrop", "a1").stdout)
        self.assertEqual(self.field("a1", "status"), "inbox")
        self.assertEqual((self.field("a1", "closed"), self.field("a1", "closed_at")), ("", ""))
        self.assertNotIn("a1", self.tp("next").stdout)
        self.tp("drop", "base", "--note", "not wanted")  # a task on the plan: closed_at only, back to todo
        self.assertTrue(self.field("base", "closed_at"))
        self.assertFalse(self.field("base", "closed"))
        self.assertIn("back on the board", self.tp("undrop", "base").stdout)
        self.assertEqual(self.field("base", "status"), "todo")
        self.assertFalse(self.field("base", "closed_at"))

    def test_occurrence_on_done_item_does_not_extend_its_window(self):  # CR-2 / TW-1
        old = f"@{int(time.time()) - 20 * 86400} +0000"
        dates = dict(GIT_COMMITTER_DATE=old, GIT_AUTHOR_DATE=old)
        self.tp("propose", "a1", "Finding", "--signature", "S:1", **dates)
        self.tp("accept", "a1", **dates)
        self.tp("claim", "a1", **dates)
        self.tp("done", "a1", "--force", "--skip-check", **dates)
        self.tp("verify", "a1", "1", "late note", check=False)  # a later edit of the file doesn't count either
        out = self.tp("propose", "a2", "Again", "--signature", "S:1").stdout  # 20 days < 30: an occurrence today
        self.assertIn("DUPLICATE: signature S:1 is a1 (done)", out)
        self.assertEqual(self.field("a1", "occurrences"), "2")
        out = self.tp("propose", "a3", "Again", "--signature", "S:1", TASK_DEDUP_DAYS="10").stdout
        self.assertIn("PROPOSED a3", out)  # closed 20 days ago, outside a 10-day window despite today's occurrence
        self.assertEqual(self.field("a1", "occurrences"), "2")

    def test_accept_and_triage_refuse_deps_off_the_plan(self):  # CR-6
        self.tp("propose", "a1", "Finding")
        self.tp("propose", "a2", "Waiting")
        self.tp("propose", "a3", "Closed")
        self.tp("close", "a3", "--reason", "noise")
        for dep, status in (("a2", "inbox"), ("a3", "dropped")):
            r = self.tp("triage", "a1", "accept", "--deps", dep, check=False)
            self.assertIn(f"not on the plan: {dep} ({status})", r.stderr)
            r = self.tp("accept", "a1", "--deps", f"base,{dep}", check=False)
            self.assertIn(f"not on the plan: {dep} ({status})", r.stderr)
            self.assertEqual(self.field("a1", "status"), "inbox")
        self.assertFalse(self.field("a1", "proposal"))  # nothing stored
        r = self.tp("triage", "a1", "merge", "a3", check=False)  # merge would refuse to confirm it
        self.assertIn("REFUSED: a3 is dropped (noise)", r.stderr)
        self.assertFalse(self.field("a1", "proposal"))
        self.tp("triage", "a1", "merge", "a2")  # into another inbox item: fine
        self.assertEqual(self.field("a1", "proposal"), "merge a2")

    def test_inbox_confirm_line_is_shell_quoted_and_notes_parse(self):  # CR-3, CR-7
        import shlex
        reason = 'x"; $(touch pwned) `id` -- it\'s fine'
        self.tp("propose", "a1", "Finding")
        self.tp("triage", "a1", "close", "--reason", reason, "--note", "from the scanner")
        out = self.tp("inbox").stdout
        line = next(l for l in out.splitlines() if "confirm:" in l)
        self.assertEqual(line.split("confirm:", 1)[1].strip(), f"python tasks.py close a1 --reason {shlex.quote(reason)}")
        self.assertEqual(shlex.split(line.split("confirm:", 1)[1])[-1], reason)
        self.assertIn(f"proposal:  close {reason} (by x/agent-1: from the scanner)", out)
        self.tp("triage", "a1", "close", "--reason", "a -- b")  # ' -- ' in the reason, no note
        out = self.tp("inbox").stdout
        self.assertIn("proposal:  close a -- b (by x/agent-1)\n", out)
        self.assertIn("--reason 'a -- b'", out)

    def test_first_duplicate_counts_the_item_as_seen_once(self):  # CR-7: occurrences start at 1
        self.tp("propose", "b1", "Finding", "--signature", "S:5")
        self.tp("merge", "b1", "base")  # base never had occurrences: seen once itself, plus b1
        self.assertEqual(self.field("base", "occurrences"), "2")
        self.assertIn("Recorded occurrence 3", self.tp("propose", "b2", "Again", "--signature", "S:5").stdout)
        if not self.migrated:  # an item with a signature but no occurrences: field
            (self.w / "tasks" / "s1.md").write_text("---\ntitle: S\nstatus: todo\nowner:\ndeps: []\nprio: 2\n"
                                                    "signature: S:6\n---\n")
            sh(self.w, "git", "add", "tasks/s1.md")
            sh(self.w, "git", "commit", "-qm", "s1")
            sh(self.w, "git", "push", "-q")
            self.assertIn("Recorded occurrence 2", self.tp("propose", "s2", "Again", "--signature", "S:6").stdout)
            self.assertEqual(self.field("s1", "occurrences"), "2")

    def test_concurrent_proposes_of_one_signature_make_one_item(self):  # CR-7: the dedup compare-and-swap
        # A second clone proposes S:1 as a2. Its pre-push hook first lets this clone propose S:1 as a1 (the
        # winner), so a2's push loses the race; the retry re-reads the board, finds a1 and adds an occurrence.
        sh(self.tmp, "git", "clone", "-q", "remote.git", "w2")
        w2 = self.tmp / "w2"
        sh(w2, "git", "config", "user.email", "other@t")
        sh(w2, "git", "config", "user.name", "other")
        env = " ".join(shlex.quote(f"{k}={v}") for k, v in self.env().items() if not k.startswith("GIT_"))
        hook = w2 / ".git" / "hooks" / "pre-push"
        hook.write_text("#!/bin/sh\n"
                        '[ -e "$0.ran" ] && exit 0\n'
                        'touch "$0.ran"\n'
                        f"cd {shlex.quote(str(self.w))} && env -i {env} {shlex.quote(sys.executable)} tasks.py "
                        "propose a1 Finding --signature S:1 >/dev/null 2>&1\n"
                        "exit 0\n")
        hook.chmod(0o755)
        r = sh(w2, sys.executable, "tasks.py", "propose", "a2", "Finding too", "--signature", "S:1", "--source", "scan 2",
               env={**self.env(), "TASKS_ROOT": str(w2), "TASK_OWNER": "x/agent-2"})
        self.assertTrue((w2 / ".git" / "hooks" / "pre-push.ran").exists())  # the race did happen
        self.assertIn("DUPLICATE: signature S:1 is a1", r.stdout)
        self.assertTrue(self.remote_has("a1"))
        self.assertFalse(self.remote_has("a2"))
        self.tp("inbox", "--pull")  # the occurrence came from w2: read the latest board here
        self.assertEqual(self.field("a1", "occurrences"), "2")
        self.assertIn("scan 2", self.task("a1"))

    def test_propose_reports_a_failing_push_as_push_failure(self):  # CR-5
        sh(self.w, "git", "remote", "set-url", "--push", "origin", str(self.tmp / "nowhere.git"))
        r = self.tp("propose", "a1", "Finding", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("PUSH FAILED", r.stderr)
        self.assertNotIn("lost the push race", r.stderr)
        self.assertFalse(self.remote_has("a1"))

    # --- test-writer, final revision: around the fixes ---
    def test_propose_reports_a_refused_push_as_push_failure(self):  # CR-5: the refused() branch
        hook = self.tmp / "remote.git" / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\necho 'policy: no pushes' >&2\nexit 1\n")
        hook.chmod(0o755)
        r = self.tp("propose", "a1", "Finding", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("PUSH FAILED", r.stderr)
        self.assertIn("the remote refuses the push", r.stderr)
        self.assertNotIn("lost the push race", r.stderr)
        hook.unlink()
        self.assertFalse(self.remote_has("a1"))

    def test_dropped_inbox_item_keeps_dedup_and_its_close_time(self):  # CR-1 + CR-2: drop records closed/closed_at
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        self.tp("drop", "a1", "--note", "plan changed")
        closed_at = self.field("a1", "closed_at")
        out = self.tp("propose", "a2", "Again", "--signature", "S:1").stdout
        self.assertIn("DUPLICATE: signature S:1 is a1 (closed: dropped: plan changed; it stays closed)", out)
        self.assertEqual(self.field("a1", "status"), "dropped")
        self.assertEqual(self.field("a1", "closed_at"), closed_at)  # an occurrence doesn't move the window
        self.assertFalse(self.remote_has("a2"))
        self.assertIn("dropped: plan changed", self.tp("inbox", "--all").stdout)  # listed with the closed items
        self.assertIn("PROPOSED a3", self.tp("propose", "a3", "Again", "--signature", "S:1", TASK_DEDUP_DAYS="0").stdout)

    def test_dropped_plan_task_dedups_from_its_drop_time(self):  # CR-2: drop of a task on the plan sets closed_at
        self.tp("propose", "a1", "Finding", "--signature", "S:1")
        self.tp("accept", "a1")
        self.tp("drop", "a1", "--note", "not wanted")
        self.assertFalse(self.field("a1", "closed"))  # not an inbox close: undrop puts it back on the board
        closed_at = self.field("a1", "closed_at")
        self.assertTrue(closed_at)
        self.assertIn("DUPLICATE: signature S:1 is a1 (dropped)", self.tp("propose", "a2", "X", "--signature", "S:1").stdout)
        self.assertEqual(self.field("a1", "closed_at"), closed_at)
        self.assertIn("PROPOSED a3", self.tp("propose", "a3", "X", "--signature", "S:1", TASK_DEDUP_DAYS="0").stdout)

    def test_done_window_uses_this_items_done_commit_not_a_longer_id(self):  # CR-2: `done: a1 ` vs `done: a10 `
        old = f"@{int(time.time()) - 20 * 86400} +0000"
        dates = dict(GIT_COMMITTER_DATE=old, GIT_AUTHOR_DATE=old)
        self.tp("propose", "a1", "Finding", "--signature", "S:1", **dates)
        self.tp("accept", "a1", **dates)
        self.tp("claim", "a1", **dates)
        self.tp("done", "a1", "--force", "--skip-check", **dates)
        self.tp("propose", "a10", "Other finding", "--signature", "S:10")  # done today, its id starts with a1
        self.tp("accept", "a10")
        self.tp("claim", "a10")
        self.tp("done", "a10", "--force", "--skip-check")
        out = self.tp("propose", "b1", "Again", "--signature", "S:1", TASK_DEDUP_DAYS="10").stdout
        self.assertIn("PROPOSED b1", out)  # a1 closed 20 days ago; a10's done commit must not count for a1
        self.assertIn("DUPLICATE: signature S:10 is a10 (done)",
                      self.tp("propose", "b2", "Again", "--signature", "S:10", TASK_DEDUP_DAYS="10").stdout)

    def test_done_item_without_done_commit_ignores_occurrence_commits(self):  # CR-2: the last-resort git log path
        if self.migrated:
            self.skipTest("writes a done task straight to main; the board branch only takes tasks.py commits")
        old = f"@{int(time.time()) - 20 * 86400} +0000"
        (self.w / "tasks" / "h1.md").write_text("---\ntitle: Hand-made\nstatus: done\nowner:\ndeps: []\nprio: 2\n"
                                                "signature: S:7\n---\n")
        sh(self.w, "git", "add", "tasks/h1.md")
        sh(self.w, "git", "commit", "-qm", "import old work", env={**os.environ, "GIT_COMMITTER_DATE": old,
                                                                    "GIT_AUTHOR_DATE": old})
        sh(self.w, "git", "push", "-q")
        self.assertIn("DUPLICATE: signature S:7 is h1 (done)", self.tp("propose", "x1", "X", "--signature", "S:7").stdout)
        out = self.tp("propose", "x2", "X", "--signature", "S:7", TASK_DEDUP_DAYS="10").stdout
        self.assertIn("PROPOSED x2", out)  # today's `seen:` commit on h1.md doesn't count as its close time

    def test_inbox_item_cannot_be_split_or_extended(self):  # CR-1: other give_back / ownership paths
        self.tp("propose", "a1", "Finding")
        plan = self.tmp / "split.md"
        plan.write_text("## s1: One\n- [ ] x\n## s2: Two\n- [ ] y\n")
        r = self.tp("split", "a1", "--from", str(plan), check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("REFUSED: a1 is in the inbox", r.stderr)
        self.assertFalse(self.remote_has("s1"))
        self.assertNotEqual(self.tp("extend", "a1", "--note", "x", check=False).returncode, 0)
        self.assertEqual(self.field("a1", "status"), "inbox")

    def test_status_and_check_with_inbox_items(self):
        self.tp("propose", "a1", "Finding", "--kind", "bug")
        self.tp("propose", "c1", "Extra test", "--kind", "chore")
        out = self.tp("status").stdout
        self.assertIn("inbox (1): a1 (bug)", out)
        self.assertIn("required done: 0/1", out)  # the bug in the inbox isn't required work yet
        self.assertIn("  inbox (1): c1", out)  # chores section
        r = self.tp("check", check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ok", r.stdout)

    def test_inbox_chore_never_offered_even_without_required_work(self):
        self.tp("propose", "c1", "Extra test", "--kind", "chore")
        self.tp("claim", "base")  # nothing required left: chores would be offered now
        self.assertNotIn("c1", self.tp("next").stdout)
        r = self.tp("claim", check=False)
        self.assertNotIn("CLAIMED c1", r.stdout)
        self.assertEqual(self.field("c1", "status"), "inbox")
        lst = self.tp("list").stdout
        self.assertIn("inbox (1", lst)
        self.assertNotIn("Chores", lst.split("inbox (1")[0])  # not listed as a chore on the plan
        self.tp("release", "base")

    def test_board_escapes_titles_and_shows_empty_inbox(self):
        self.tp("graph")
        md = (self.w / "BOARD.md").read_text()
        self.assertIn("## Inbox (0)", md)
        self.assertIn("Empty.", md)
        self.assertNotIn("in the inbox", (self.w / "board.html").read_text())
        self.tp("propose", "x1", "a|b <script>alert(1)</script>", "--source", "<img src=x onerror=alert(2)>")
        self.tp("graph")
        md = (self.w / "BOARD.md").read_text()
        row = next(l for l in md.splitlines() if l.startswith("| x1 |"))
        self.assertEqual(row.count("|"), 6)  # a '|' in the title can't add a column
        html = (self.w / "board.html").read_text()
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

    # --- dashboard snapshot (dashboard/server.py) ---
    def snapshot(self):
        code = ("import json, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import server as S; "
                "S.load_modules(Path(sys.argv[2])); b = S.Board(3600); b.refresh(); "
                "print(json.dumps(dict(data=b.data, error=b.error), default=str))")
        p = sh(self.w, sys.executable, "-I", "-B", "-c", code, str(SRC / "dashboard"), str(self.w), env=self.env())
        out = json.loads(p.stdout)
        self.assertIsNotNone(out["data"], out["error"])
        return out["data"]

    def test_dashboard_snapshot_shows_inbox_items_apart(self):
        self.tp("propose", "a1", "Finding", "--kind", "bug", "--source", "trivy", "--signature", "S:1")
        self.tp("propose", "a9", "Finding again", "--signature", "S:1")
        self.tp("triage", "a1", "close", "--reason", "noise")
        self.tp("propose", "a2", "Other")
        self.tp("close", "a2", "--reason", "not ours")
        self.tp("drop", "base", "--note", "plan changed")  # nothing left on the plan: only the inbox
        snap = self.snapshot()
        ids = {t["id"]: t for t in snap["tasks"]}
        a1 = ids["a1"]
        self.assertEqual((a1["status"], a1["state"]), ("inbox", "inbox"))
        self.assertEqual(a1["kind"], "bug")
        self.assertEqual(a1["source"], "trivy")
        self.assertEqual(a1["signatures"], ["S:1"])
        self.assertEqual(a1["occurrences"], 2)
        self.assertEqual(a1["proposal"], "close noise")
        self.assertEqual((a1["closed"], a1["merged_into"]), ("", ""))
        self.assertFalse(a1["ready"])
        a2 = ids["a2"]
        self.assertEqual(a2["state"], "dropped")
        self.assertEqual(a2["closed"], "not ours")
        self.assertTrue(a2["closed_at"])
        self.assertNotIn("a9", ids)  # deduplicated, never created
        self.assertEqual(snap["critical_path"], 0)  # inbox items are not remaining work
        self.assertEqual(snap["problems"], [])
        kinds = {(f["kind"], f["task"]) for f in snap["feed"]}
        self.assertLessEqual({("propose", "a1"), ("seen", "a1"), ("triage", "a1"), ("close", "a2")}, kinds)


class InboxRendering(unittest.TestCase):
    """board.py / tasks.py helpers in process (no git): critical path, the board.html section, proposals."""

    @classmethod
    def setUpClass(cls):
        def load(name):
            spec = importlib.util.spec_from_file_location(f"{name}_under_test", SRC / f"{name}.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
        cls.B, cls.T = load("board"), load("tasks")

    def test_critical_path_ignores_inbox_items(self):
        cp = self.B.critical_path
        self.assertEqual(cp({"i": dict(status="inbox", deps=[])}), 0)
        self.assertEqual(cp({"a": dict(status="todo", deps=[]), "i": dict(status="inbox", deps=["a"])}), 1)
        self.assertEqual(cp({"i": dict(status="inbox", deps=[]), "a": dict(status="todo", deps=["i"])}), 1)

    def test_inbox_html_counts_escapes_and_defaults(self):
        self.assertEqual(self.B.inbox_html([]), "")
        out = self.B.inbox_html([dict(id="x1", kind="bug", title="<b>t</b>", occurrences=0, source="", proposal=""),
                                 dict(id="x2", kind="feature", title="T", occurrences=3, source="scan", proposal="merge x1")])
        self.assertIn("Inbox (2)", out)
        self.assertIn("&lt;b&gt;t&lt;/b&gt;", out)
        self.assertNotIn("<b>t</b>", out)
        self.assertIn('<td class="num">1</td>', out)  # an item without occurrences was seen once
        self.assertIn('<td class="num">3</td>', out)
        self.assertIn("no proposal yet", out)
        self.assertIn("merge x1", out)

    def test_parse_proposal(self):
        pp = self.T.parse_proposal
        self.assertEqual(pp("accept kind=bug prio=1 deps=a,b"), dict(action="accept", kind="bug", prio="1", deps="a,b"))
        self.assertEqual(pp("accept"), dict(action="accept"))
        self.assertEqual(pp("accept owner=me"), dict(action="accept"))  # unknown keys are ignored
        self.assertEqual(pp("merge x1"), dict(action="merge", into="x1"))
        self.assertEqual(pp("close not reachable, see ticket"), dict(action="close", reason="not reachable, see ticket"))
        for text in ("", None, "   ", "bogus words"):
            self.assertEqual(pp(text), {})


class InboxMigrated(Inbox):
    """The same, with the board on its own branch (D12)."""
    migrated = True


if __name__ == "__main__":
    unittest.main()
