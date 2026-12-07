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

    def test_without_chores_no_chore_section(self):
        for c in ("c1", "c2"):
            (self.w / "tasks" / f"{c}.md").unlink()
        page = self.html()
        self.assertNotIn("<h2>Chores", page)
        self.assertNotIn("chores:", page)


if __name__ == "__main__":
    unittest.main()
