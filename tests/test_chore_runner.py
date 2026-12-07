#!/usr/bin/env python3
"""Tests for the runner's chore handling (agents.py): recording `rate_limit_event`s, the pace/reserve rule
for taking a new chore (TASK_NO_CHORES), and the exit / blocked logic ignoring chores.
The rule is fed with recorded stream-json lines; the runner runs with a scripted fake agent against a local
bare remote (see test_overbudget.py). Run: python3 tests/test_chore_runner.py"""
import json, os, sys, textwrap, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.dont_write_bytecode = True
import agents  # noqa: E402
from test_overbudget import OWNER, SRC, Board, Runner, sh  # noqa: E402

NOW = 1790700000
H5, D7 = 5 * 3600, 7 * 86400


def event(u5, elapsed5, u7=0.0, elapsed7=0.5, now=NOW):
    """A rate_limit_event line as Claude Code's stream-json prints it."""
    return json.dumps({"type": "rate_limit_event", "rate_limit_info": {
        "status": "allowed", "rateLimitType": "five_hour", "unifiedWindows": {
            "five_hour": {"utilization": u5, "resetsAt": int(now + (1 - elapsed5) * H5)},
            "seven_day": {"utilization": u7, "resetsAt": int(now + (1 - elapsed7) * D7)}}}})


class PaceReserve(unittest.TestCase):
    def budget(self, line, required_open=False):
        return agents.chore_budget(agents.rate_limits(line), required_open, now=NOW)

    def test_under_pace_is_allowed(self):  # 0.02 used at 10% of the window
        self.assertIsNone(self.budget(event(0.02, 0.10, 0.02, 0.10)))
        self.assertIsNone(self.budget(event(0.02, 0.10, 0.02, 0.10), required_open=True))

    def test_over_pace_is_not(self):  # 0.60 used at 40% of the window
        why = self.budget(event(0.60, 0.40))
        self.assertIn("five_hour", why)
        self.assertIn("pace", why)

    def test_seven_day_window_counts_too(self):
        why = self.budget(event(0.10, 0.50, 0.60, 0.40))
        self.assertIn("seven_day", why)

    def test_reserve_while_required_open(self):  # 0.80 at 90%: on pace, but within the 25% reserve
        why = self.budget(event(0.80, 0.90), required_open=True)
        self.assertIn("reserve", why)
        self.assertIsNone(self.budget(event(0.80, 0.90)))  # all required done: only 5% reserve
        self.assertIn("reserve", self.budget(event(0.96, 0.99)))

    def test_on_pace_exactly_is_allowed(self):
        self.assertIsNone(self.budget(event(0.50, 0.50, 0.25, 0.25)))

    def test_no_numbers_is_allowed(self):
        self.assertIsNone(agents.chore_budget(None, True, now=NOW))
        self.assertIsNone(agents.chore_budget({}, True, now=NOW))

    def test_window_that_has_reset_does_not_restrict(self):
        lim = agents.rate_limits(event(0.99, 0.99))
        self.assertIsNotNone(agents.chore_budget(lim, False, now=NOW))
        self.assertIsNone(agents.chore_budget(lim, False, now=NOW + D7))

    def test_parse(self):
        lim = agents.rate_limits(event(0.02, 0.10))
        self.assertEqual(lim["five_hour"], {"utilization": 0.02, "resetsAt": int(NOW + 0.9 * H5)})
        self.assertIn("seven_day", lim)
        for line in ("", "not json", "[1]", json.dumps({"type": "result", "result": "x"}),
                     json.dumps({"type": "rate_limit_event", "rate_limit_info": {}}),
                     json.dumps({"type": "rate_limit_event", "rate_limit_info": None})):
            self.assertIsNone(agents.rate_limits(line), line)
        only5 = json.dumps({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
            "five_hour": {"utilization": 0.3, "resetsAt": NOW + 60}}}})
        self.assertEqual(list(agents.rate_limits(only5)), ["five_hour"])

    def test_limits_line(self):
        lim = agents.rate_limits(event(0.42, 0.10, 0.13, 0.5))
        s = agents.limits_line(lim, now=NOW)
        self.assertIn("5h 42% (reset in 4h30m)", s)
        self.assertIn("7d 13% (reset in 3d12h)", s)
        self.assertEqual(agents.limits_line(None), "")


FAKE_AGENT = r'''
import json, os, subprocess, sys
prompt, mode = sys.argv[-1], os.environ.get("FAKE_MODE", "")
def tp(*a):
    p = subprocess.run([sys.executable, "tasks.py", *a], capture_output=True, text=True)
    print(p.stdout + p.stderr, flush=True)
    return p.stdout
def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True)
def finish(tid):  # the task is done (without tasks.py done: no check to run here)
    f = f"tasks/{tid}.md"
    text = open(f).read().replace("status: in_progress", "status: done", 1)
    open(f, "w").write(text)
    git("commit", "-qam", f"finished {tid}")
    git("pull", "-q", "--rebase")
    git("push", "-q")
if os.environ.get("FAKE_EVENT"):
    print(os.environ["FAKE_EVENT"], flush=True)
if "You already own task `" in prompt:
    tid = prompt.split("You already own task `")[1].split("`")[0]
else:
    out = tp("claim")
    tid = out.split("CLAIMED ")[1].split()[0] if "CLAIMED " in out else None
with open(os.path.join("..", "seen.txt"), "a") as f:
    f.write(f"{tid}|{os.environ.get('TASK_NO_CHORES', '')}\n")
if tid and mode == "finish":
    finish(tid)
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "ok"}), flush=True)
'''


class ChoreRunner(Runner):
    """Required task a (done unless `a_open`), chore c; optionally seeded limits from an earlier run."""
    tasks = (("a", "Task A", "1"),)
    fake_agent, budget = FAKE_AGENT, 100
    a_open, limits, fake_event = False, None, ""

    def prepare(self, w):
        self.tp("new", "c", "Chore C", "--chore")
        if not self.a_open:
            f = w / "tasks" / "a.md"
            f.write_text(f.read_text().replace("status: todo", "status: done", 1))

    def setUp(self):
        os.environ["FAKE_EVENT"] = self.fake_event or ""  # the runner's env is built from ours
        self.addCleanup(os.environ.pop, "FAKE_EVENT", None)
        super().setUp()

    def before_start(self):
        if self.limits:  # what the runner recorded in its last run on this account
            (self.clone.parent / "logs" / "agent-1.status.json").write_text(json.dumps({"limits": self.limits}))

    def wait_exit(self, timeout=90):
        try:
            self.proc.wait(timeout=timeout)
        except Exception:
            self.fail(f"runner did not exit; log:\n{self.log.read_text()}")

    def seen(self):
        f = self.clone.parent / "seen.txt"
        return [l.split("|", 1) for l in f.read_text().splitlines()] if f.exists() else []

    def status_json(self):
        return json.loads((self.clone.parent / "logs" / "agent-1.status.json").read_text())


def limits_now(u5, elapsed5, u7=0.0, elapsed7=0.5):
    import time
    return agents.rate_limits(event(u5, elapsed5, u7, elapsed7, now=time.time()))


class ChoreAfterRequiredDone(ChoreRunner):
    mode = "finish"
    fake_event = None  # set in setUp: recorded with the current time

    def setUp(self):
        import time
        type(self).fake_event = event(0.60, 0.40, now=time.time())  # the chore's session reports: over pace
        super().setUp()

    def test_takes_chore_records_limits_then_exits_when_no_chore_left(self):
        # no numbers yet: allowed; the chore is taken, finished, and the runner exits ("all tasks done")
        self.wait_exit()
        self.assertEqual(self.state("c")["status"], "done")
        self.assertEqual(self.seen(), [["c", ""]])
        log = self.log.read_text()
        self.assertIn("all tasks done, exiting", log)
        lim = self.status_json()["limits"]
        self.assertEqual(lim["five_hour"]["utilization"], 0.60)
        self.assertIn("seven_day", lim)


class ChoreWithMoreLeft(ChoreRunner):
    mode = "finish"

    def prepare(self, w):
        super().prepare(w)
        self.tp("new", "d", "Chore D", "--chore")

    def setUp(self):
        import time
        type(self).fake_event = event(0.60, 0.40, now=time.time())
        super().setUp()

    def test_over_pace_after_a_chore_waits_instead_of_taking_the_next(self):
        self.wait_for("one chore done", lambda: "done" in (self.state("c")["status"], self.state("d")["status"]))
        self.wait_for("waiting log", lambda: "no chore for now" in self.log.read_text())
        self.assertIn("over pace", self.log.read_text())
        self.assertIsNone(self.proc.poll())  # a chore is ready: waits and re-checks, doesn't exit
        self.assertEqual(len(self.seen()), 1, self.seen())
        st = self.status_json()
        self.assertEqual(st["state"], "waiting")
        self.assertEqual(st["limits"]["five_hour"]["utilization"], 0.60)


class SeededOverPace(ChoreRunner):
    def setUp(self):
        type(self).limits = limits_now(0.60, 0.40)
        super().setUp()

    def test_recorded_numbers_from_an_earlier_run_gate_the_chore(self):
        self.wait_for("waiting log", lambda: "no chore for now" in self.log.read_text())
        self.assertEqual(self.state("c")["status"], "todo")
        self.assertEqual(self.seen(), [])
        self.assertIsNone(self.proc.poll())


class RequiredNeverGated(ChoreRunner):
    a_open = True

    def setUp(self):
        type(self).limits = limits_now(0.80, 0.90)  # on pace, but inside the 25% reserve
        super().setUp()

    def test_required_task_taken_and_session_told_no_chores(self):
        self.wait_for("a claimed", lambda: self.seen())
        self.assertEqual(self.state("a")["owner"], OWNER)
        tid, why = self.seen()[0]
        self.assertEqual(tid, "a")
        self.assertIn("reserve", why)
        self.assertEqual(self.state("c")["status"], "todo")


class ChoreWhileWaitingForDeps(ChoreRunner):
    """Required b depends on a, which another agent is working on: instead of waiting, take the chore."""
    tasks = (("a", "Task A", "1"), ("b", "Task B", "2"))
    a_open = True

    def prepare(self, w):
        super().prepare(w)
        f = w / "tasks" / "b.md"
        f.write_text(f.read_text().replace("deps: []", "deps: [a]", 1))

    def before_start(self):
        super().before_start()
        self.tp("claim", "a", who="x/agent-9")

    def test_takes_chore_instead_of_waiting(self):
        self.wait_for("chore claimed", lambda: self.seen())
        self.assertEqual(self.seen()[0][0], "c")
        self.assertEqual(self.state("c")["owner"], OWNER)
        self.assertNotIn("waiting for others", self.log.read_text())


class OnlyChoresBlocked(ChoreRunner):
    """All required done; the only chore depends on a dropped chore: nothing ready or in progress -> exit."""
    def prepare(self, w):
        super().prepare(w)
        self.tp("new", "x", "Chore X", "--chore")
        f = w / "tasks" / "x.md"
        f.write_text(f.read_text().replace("status: todo", "status: dropped", 1))
        f = w / "tasks" / "c.md"
        f.write_text(f.read_text().replace("deps: []", "deps: [x]", 1))

    def test_exits_as_all_done(self):
        self.wait_exit()
        self.assertIn("all tasks done, exiting", self.log.read_text())
        self.assertNotIn("blocked", self.log.read_text())
        self.assertEqual(self.seen(), [])


class RequiredBlockedChoreRunning(ChoreRunner):
    """Required b waits for a, which is on hold; another agent's chore is running. Chores aren't what we wait
    for: this is the human-hold case, not 'waiting for dependencies'."""
    tasks = (("a", "Task A", "1"), ("b", "Task B", "2"))
    a_open = True

    def prepare(self, w):
        super().prepare(w)
        f = w / "tasks" / "b.md"
        f.write_text(f.read_text().replace("deps: []", "deps: [a]", 1))

    def before_start(self):
        super().before_start()
        self.tp("hold", "a", "which database?")
        self.tp("claim", "c", who="x/agent-9")

    def test_waits_for_human_not_for_the_chore(self):
        self.wait_for("hold log", lambda: "until a human unholds: a" in self.log.read_text())
        self.assertEqual(self.seen(), [])


class StatusShowsLimits(Board):
    def test_status_prints_windows_and_time_to_reset(self):
        base = self.tmp / "w-agents"
        (base / "logs").mkdir(parents=True)
        (base / "agents.json").write_text(json.dumps({"agent-1": {"pid": 2 ** 22 + 12345, "clone": str(base / "agent-1"),
                                                                    "owner": OWNER}}))
        (base / "logs" / "agent-1.status.json").write_text(json.dumps({"limits": limits_now(0.42, 0.10, 0.13, 0.5)}))
        out = sh(self.w, sys.executable, str(SRC / "agents.py"), "status").stdout
        self.assertRegex(out, r"agent-1: stopped.*\n\s+tokens: 5h 42% \(reset in 4h(29|30)m\), 7d 13% \(reset in 3d1[12]h\)")


if __name__ == "__main__":
    unittest.main()
