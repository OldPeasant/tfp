#!/usr/bin/env python3
"""Tests for board.html (`tasks.py graph` / `watch`): agent cards show the usage windows (`limits`) an agent
publishes in its status.json, and the progress counts required tasks only, with chores listed apart.
Runs tasks.py against a local bare remote in a temp dir.
Run: python3 tests/test_board_limits.py"""
import json, os, re, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(SRC))
import board  # noqa: E402


def sh(cwd, *a, env=None, check=True, input=None):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env, input=input)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


class LimitRows(unittest.TestCase):
    NOW = 1_000_000

    def test_both_windows_with_time_to_reset(self):
        rows = board.limit_rows({"five_hour": {"utilization": 0.42, "resetsAt": self.NOW + 2 * 3600 + 300},
                                 "seven_day": {"utilization": 0.13, "resetsAt": self.NOW + 3 * 86400},
                                 "at": self.NOW}, self.NOW)
        self.assertEqual(rows, [("5h", 0.42, "resets in 2 h 05 min"), ("7d", 0.13, "resets in 72 h 00 min")])

    def test_passed_reset_has_unknown_numbers(self):
        rows = board.limit_rows({"five_hour": {"utilization": 0.9, "resetsAt": self.NOW - 1}}, self.NOW)
        self.assertEqual(rows, [("5h", None, "reset, new numbers unknown")])

    def test_malformed_windows_are_left_out(self):
        for limits in (None, [], "x", {"five_hour": None}, {"five_hour": {"utilization": "a", "resetsAt": 1}},
                       {"five_hour": {"utilization": float("nan"), "resetsAt": self.NOW + 9}},
                       {"seven_day": {"utilization": 0.1, "resetsAt": float("inf")}}, {"five_hour": {}}):
            self.assertEqual(board.limit_rows(limits, self.NOW), [], limits)
            self.assertEqual(board.limits_html(limits, self.NOW), "", limits)
        rows = board.limit_rows({"five_hour": {"utilization": 0.5}, "seven_day": {"utilization": 0.2,
                                                                                  "resetsAt": self.NOW + 60}}, self.NOW)
        self.assertEqual([r[0] for r in rows], ["7d"])  # the bad window is dropped, the good one kept

    def test_html_escapes_and_caps_bar(self):
        h = board.limits_html({"five_hour": {"utilization": 1.3, "resetsAt": self.NOW + 60}}, self.NOW)
        self.assertIn("130%", h)
        self.assertIn("width:100%", h)
        self.assertIn("b-bad", h)

    def test_bar_level_thresholds(self):
        def lvl(u):
            h = board.limits_html({"five_hour": {"utilization": u, "resetsAt": self.NOW + 60}}, self.NOW)
            return re.search(r'class="b-(\w+)"', h).group(1)
        self.assertEqual(lvl(0.0), "done")
        self.assertEqual(lvl(0.74), "done")
        self.assertEqual(lvl(0.75), "warn")
        self.assertEqual(lvl(0.89), "warn")
        self.assertEqual(lvl(0.9), "bad")

    def test_negative_utilization_clamped_and_unknown_keys_ignored(self):
        rows = board.limit_rows({"five_hour": {"utilization": -0.2, "resetsAt": self.NOW + 60},
                                 "opus_weekly": {"utilization": 0.5, "resetsAt": self.NOW + 60}, "at": self.NOW},
                                self.NOW)
        self.assertEqual(rows, [("5h", 0.0, "resets in 1 min")])  # only the known windows are shown

    def test_numeric_strings_are_accepted(self):
        rows = board.limit_rows({"seven_day": {"utilization": "0.25", "resetsAt": str(self.NOW + 3600)}}, self.NOW)
        self.assertEqual([(r[0], r[1]) for r in rows], [("7d", 0.25)])

    def test_reset_exactly_now_is_unknown_and_renders_dash(self):
        limits = {"five_hour": {"utilization": 0.5, "resetsAt": self.NOW}}
        self.assertEqual(board.limit_rows(limits, self.NOW), [("5h", None, "reset, new numbers unknown")])
        h = board.limits_html(limits, self.NOW)
        self.assertIn('<span class="num">-</span>', h)
        self.assertIn('class="b-none" style="width:0%"', h)

    def test_is_chore(self):
        self.assertTrue(board.is_chore({"kind": "chore"}))
        self.assertFalse(board.is_chore({}))
        self.assertFalse(board.is_chore({"kind": ""}))
        self.assertFalse(board.is_chore({"kind": "Chore"}))


class BoardHtml(unittest.TestCase):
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
        self.tp("new", "base", "Base")
        self.tp("new", "req", "Required", "--deps", "base")
        self.tp("new", "c1", "Chore one", "--chore")
        self.tp("new", "c2", "Chore two", "--chore")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-q", "-u", "origin", "main")

    def tp(self, *a, who="x/agent-1"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("TASK")}
        env.update(TASKS_ROOT=str(self.w), TASK_OWNER=who)
        return sh(self.w, sys.executable, "tasks.py", *a, env=env)

    def agent_status(self, name, **extra):
        data = json.dumps(dict(owner=f"x/{name}", state="working", updated=int(time.time()), **extra))
        blob = sh(self.w, "git", "hash-object", "-w", "--stdin", input=data).stdout.strip()
        tree = sh(self.w, "git", "mktree", input=f"100644 blob {blob}\tstatus.json\n").stdout.strip()
        commit = sh(self.w, "git", "commit-tree", tree, "-m", "status").stdout.strip()
        sh(self.w, "git", "push", "-q", "-f", "origin", f"{commit}:refs/heads/status/x/{name}")
        sh(self.w, "git", "fetch", "-q", "origin")

    def html(self):
        self.tp("graph")
        return (self.w / "board.html").read_text()

    def card(self, page, name):
        m = re.search(r'<div class="panel agent">(?:(?!<div class="panel agent">).)*?' + re.escape(name) + r'.*?</div></div>(?=<div class="panel agent">|</div>\s*\n)',
                      page, re.S)
        self.assertTrue(m, f"no card for {name}")
        return m.group(0)

    def test_agent_card_shows_both_windows(self):
        now = time.time()
        self.agent_status("agent-1", limits={"five_hour": {"utilization": 0.42, "resetsAt": int(now + 7500)},
                                             "seven_day": {"utilization": 0.13, "resetsAt": int(now + 86400 * 4)},
                                             "at": int(now)})
        self.agent_status("agent-2")  # another CLI: no limits, no rows
        page = self.html()
        c1, c2 = self.card(page, "agent-1"), self.card(page, "agent-2")
        self.assertIn('class="limits"', c1)
        self.assertRegex(c1, r"5h</span>.*42%.*resets in 2 h 0\d min")
        self.assertRegex(c1, r"7d</span>.*13%.*resets in 9\d h \d\d min")
        self.assertNotIn('class="limits"', c2)

    def test_progress_counts_required_only_and_chores_listed_apart(self):
        self.tp("claim", "base", "--force", who="human")
        self.tp("done", "base", "--force", "--skip-check", who="human")
        self.tp("claim", "c2", "--force", who="human")
        self.tp("done", "c2", "--force", "--skip-check", who="human")
        page = self.html()
        self.assertIn("<b>1/2</b> done", page)  # base and req; the done chore c2 doesn't count
        self.assertIn("chores: 1/2 done", page)
        tasks_part, _, chores_part = page.partition("<h2>Chores")
        self.assertNotIn("<b>c1</b>", tasks_part)
        self.assertNotIn("<b>c2</b>", tasks_part)
        self.assertIn("<b>c1</b>", chores_part.partition("<h2>Activity")[0])
        self.assertIn("<b>c2</b>", chores_part.partition("<h2>Activity")[0])
        self.assertIn("width:50.00%", page)  # the progress bar: 1 of 2 required done

    def test_todo_and_ready_counts_exclude_chores(self):
        page = self.html()
        # required: base (todo, ready), req (todo, waits for base); the ready chores c1, c2 don't count
        self.assertIn("<b>2</b> todo (1 ready)", page)
        self.assertIn("<b>0/2</b> done", page)
        self.assertIn("chores: 0/2 done", page)

    def test_chore_in_progress_not_counted_as_in_progress(self):
        self.tp("claim", "c1", "--force", who="x/agent-3")
        page = self.html()
        self.assertIn("<b>0</b> in progress", page)
        self.tp("claim", "base", "--force", who="x/agent-4")
        page = self.html()
        self.assertIn("<b>1</b> in progress", page)  # only the required task
        self.assertIn("<b>1</b> todo (0 ready)", page)

    def test_owner_without_status_has_no_limits(self):
        self.tp("claim", "base", "--force", who="human")
        page = self.html()
        card = self.card(page, "human")
        self.assertIn("no live status", card)
        self.assertNotIn('class="limits"', card)

    def test_dropped_tasks_left_out_of_both_counts(self):
        self.tp("drop", "c1", "--note", "not wanted", who="human")
        self.tp("drop", "req", "--note", "not wanted", who="human")
        page = self.html()
        self.assertIn("chores: 0/1 done", page)  # c2 only
        self.assertIn("<b>0/1</b> done", page)  # base only
        self.assertIn("1 dropped", page)  # the dropped required task; the dropped chore is not counted there

    def test_only_dropped_chores_hide_chore_count(self):
        self.tp("drop", "c1", "--note", "x", who="human")
        self.tp("drop", "c2", "--note", "x", who="human")
        page = self.html()
        self.assertNotIn("chores:", page)
        self.assertNotIn(" dropped</span>", page)  # dropped chores are not required work

    def test_chore_title_is_escaped(self):
        self.tp("new", "c3", "<img src=x onerror=alert(1)> & co", "--chore")
        page = self.html()
        chores_part = page.partition("<h2>Chores")[2].partition("<h2>Activity")[0]
        self.assertIn("<b>c3</b>", chores_part)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt; &amp; co", chores_part)
        self.assertNotIn("<img src=x", page)

    def test_without_chores_no_chore_section(self):
        for c in ("c1", "c2"):
            (self.w / "tasks" / f"{c}.md").unlink()
        page = self.html()
        self.assertNotIn("<h2>Chores", page)
        self.assertNotIn("chores:", page)

    def test_longest_chain_counts_required_only(self):
        for i in ("base", "req"):
            self.tp("claim", i, "--force", who="human")
            self.tp("done", i, "--force", "--skip-check", who="human")
        page = self.html()  # all required work done, chores c1 and c2 still open
        self.assertIn("longest remaining chain: <b>0</b>", page)
        self.assertIn("chores: 0/2 done", page)

    def chore_chain(self):
        """Adds chores c3 -> c4 on top of c1, so the open chores form a chain of 3, longer than base -> req (2)."""
        self.tp("new", "c3", "Chore three", "--chore", "--deps", "c1")
        self.tp("new", "c4", "Chore four", "--chore", "--deps", "c3")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "chore chain")
        sh(self.w, "git", "push", "-q", "origin", "main")

    def test_longest_chain_ignores_a_longer_chore_chain(self):
        self.chore_chain()
        page = self.html()
        self.assertIn("longest remaining chain: <b>2</b>", page)  # base -> req, not c1 -> c3 -> c4
        self.assertIn("chores: 0/4 done", page)

    def snapshot_critical_path(self):
        shutil.copy(SRC / "agents.py", self.w / "agents.py")
        code = ("import json, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import server as S; "
                "S.load_modules(Path(sys.argv[2])); print(json.dumps(S.snapshot('origin/main')['critical_path']))")
        env = {k: v for k, v in os.environ.items() if not k.startswith("TASK")}
        out = sh(self.w, sys.executable, "-I", "-c", code, str(SRC / "dashboard"), str(self.w), env=env).stdout
        return json.loads(out.strip().splitlines()[-1])

    def test_dashboard_snapshot_chain_counts_required_only(self):
        self.chore_chain()
        self.assertEqual(self.snapshot_critical_path(), 2)  # the Angular "longest chain to go"
        for i in ("base", "req"):
            self.tp("claim", i, "--force", who="human")
            self.tp("done", i, "--force", "--skip-check", who="human")
        self.assertEqual(self.snapshot_critical_path(), 0)  # required work done, chores still open


if __name__ == "__main__":
    unittest.main()
