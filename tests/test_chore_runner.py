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


def window_event(name, u, resets_at):
    """A rate_limit_event naming only one window (the event's `unifiedWindows` may omit the other)."""
    return json.dumps({"type": "rate_limit_event", "rate_limit_info": {
        "status": "allowed", "unifiedWindows": {name: {"utilization": u, "resetsAt": resets_at}}}})


class PaceReserveEdges(unittest.TestCase):
    """Boundaries of the pace/reserve rule and of parsing/formatting the recorded numbers."""

    def budget(self, line, required_open=False, now=NOW):
        return agents.chore_budget(agents.rate_limits(line), required_open, now=now)

    def test_reserve_boundary_while_required_open(self):  # 1 - 25% = 75% usable for chores
        self.assertIsNone(self.budget(event(0.75, 0.90), required_open=True))
        why = self.budget(event(0.76, 0.90), required_open=True)
        self.assertIn("reserve", why)
        self.assertIn("open required tasks", why)
        self.assertIsNone(self.budget(event(0.76, 0.90)))  # all required done: only the 5% reserve

    def test_reserve_boundary_once_all_required_done(self):  # 1 - 5% = 95%
        self.assertIsNone(self.budget(event(0.95, 0.99)))
        why = self.budget(event(0.951, 0.99))
        self.assertIn("reserve", why)
        self.assertNotIn("open required tasks", why)

    def test_pace_boundary(self):  # exactly half the five-hour window elapsed
        self.assertIsNone(self.budget(event(0.49, 0.50)))
        self.assertIsNone(self.budget(event(0.50, 0.50)))
        self.assertIn("over pace", self.budget(event(0.51, 0.50)))

    def test_reserve_reported_before_pace(self):  # over both: the reserve is the reason given
        why = self.budget(event(0.90, 0.50), required_open=True)
        self.assertIn("reserve", why)
        self.assertNotIn("pace", why)

    def test_reset_further_away_than_window_length_counts_as_window_start(self):
        far = {"five_hour": {"utilization": 0.01, "resetsAt": NOW + 2 * H5}}
        self.assertIn("over pace", agents.chore_budget(far, False, now=NOW))
        far["five_hour"]["utilization"] = 0.0
        self.assertIsNone(agents.chore_budget(far, False, now=NOW))

    def test_reset_exactly_now_does_not_restrict(self):
        self.assertIsNone(agents.chore_budget({"five_hour": {"utilization": 0.99, "resetsAt": NOW}}, True, now=NOW))

    def test_single_window_and_recorded_at_key(self):
        lim = {"seven_day": {"utilization": 0.60, "resetsAt": int(NOW + 0.6 * D7)}, "at": NOW}
        self.assertIn("seven_day", agents.chore_budget(lim, False, now=NOW))
        lim = {"five_hour": {"utilization": 0.02, "resetsAt": int(NOW + 0.9 * H5)}, "at": NOW}
        self.assertIsNone(agents.chore_budget(lim, True, now=NOW))

    def test_parse_skips_incomplete_and_unknown_windows(self):
        line = json.dumps({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
            "five_hour": {"utilization": None, "resetsAt": NOW + 60},
            "seven_day": {"utilization": 0.2, "resetsAt": NOW + 600},
            "opus_weekly": {"utilization": 0.9, "resetsAt": NOW + 600}}}})
        self.assertEqual(agents.rate_limits(line), {"seven_day": {"utilization": 0.2, "resetsAt": NOW + 600}})
        no_reset = json.dumps({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
            "five_hour": {"utilization": 0.2}}}})
        self.assertIsNone(agents.rate_limits(no_reset))
        self.assertIsNone(agents.rate_limits(window_event("opus_weekly", 0.5, NOW + 60)))
        listed = json.dumps({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": [1, 2]}})
        self.assertIsNone(agents.rate_limits(listed))
        floaty = agents.rate_limits(window_event("five_hour", 1, NOW + 60.7))
        self.assertEqual(floaty, {"five_hour": {"utilization": 1.0, "resetsAt": NOW + 60}})

    def test_time_left(self):
        self.assertEqual(agents.time_left(NOW - 10, now=NOW), "0h00m")  # past: never negative
        self.assertEqual(agents.time_left(NOW + 3599, now=NOW), "0h59m")
        self.assertEqual(agents.time_left(NOW + 2 * 86400 + 3 * 3600 + 59, now=NOW), "2d03h")

    def test_limits_line_single_window(self):
        lim = {"seven_day": {"utilization": 0.13, "resetsAt": NOW + 3 * 86400 + 12 * 3600}, "at": NOW}
        self.assertEqual(agents.limits_line(lim, now=NOW), "7d 13% (reset in 3d12h)")
        self.assertEqual(agents.limits_line({}, now=NOW), "")
        self.assertEqual(agents.limits_line({"at": NOW}, now=NOW), "")

    def test_parse_ignores_non_finite_numbers_per_window(self):  # CR-3/TW-2
        good = '"seven_day": {"utilization": 0.2, "resetsAt": %d}' % (NOW + 600)
        for bad in ('{"utilization": 0.5, "resetsAt": 1e400}', '{"utilization": 0.5, "resetsAt": Infinity}',
                    '{"utilization": NaN, "resetsAt": %d}' % (NOW + 60), '{"utilization": "n/a", "resetsAt": 1}',
                    '{"utilization": 0.5, "resetsAt": [1]}', '"x"', '[0.5, 1]'):
            line = '{"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {"five_hour": %s, %s}}}' % (bad, good)
            self.assertEqual(agents.rate_limits(line), {"seven_day": {"utilization": 0.2, "resetsAt": NOW + 600}}, bad)
        self.assertIsNone(agents.rate_limits(window_event("five_hour", 0.5, float("inf"))))

    def test_clean_limits_keeps_only_well_formed_windows(self):  # CR-4/TW-1: what status.json may hold
        ok = {"utilization": 0.3, "resetsAt": NOW + 60}
        for bad in (None, "x", [1, 2], 7, {}, {"at": NOW}, {"five_hour": {"utilization": 0.9}},
                    {"five_hour": "x", "seven_day": [1]}, {"five_hour": {"utilization": float("nan"), "resetsAt": NOW}}):
            self.assertIsNone(agents.clean_limits(bad), bad)
            self.assertEqual(agents.limits_line(bad, now=NOW), "")
            self.assertIsNone(agents.chore_budget(agents.clean_limits(bad), True, now=NOW))
        self.assertEqual(agents.clean_limits({"five_hour": {"resetsAt": 1}, "seven_day": ok, "at": NOW}), {"seven_day": ok})

    def test_limits_line_expired_window_shows_reset(self):  # CR-5: not the old usage
        lim = {"five_hour": {"utilization": 0.97, "resetsAt": NOW - 60},
               "seven_day": {"utilization": 0.13, "resetsAt": NOW + 3 * 86400 + 12 * 3600}}
        self.assertEqual(agents.limits_line(lim, now=NOW), "5h reset, 7d 13% (reset in 3d12h)")
        self.assertNotIn("97%", agents.limits_line(lim, now=NOW))

    def test_limits_line_reset_exactly_now_and_both_expired(self):  # CR-5: matches chore_budget's "no numbers"
        lim = {"five_hour": {"utilization": 0.99, "resetsAt": NOW}, "seven_day": {"utilization": 0.99, "resetsAt": NOW - 1}}
        self.assertEqual(agents.limits_line(lim, now=NOW), "5h reset, 7d reset")
        self.assertIsNone(agents.chore_budget(lim, True, now=NOW))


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


class OnlyProposalLeft(ChoreRunner):
    """CR-1 (p1-priorities): all required work and the chore done; only a todo proposal is open. A proposal is
    never offered (a human decides it): it is not required work, so the runner exits as all done, not blocked."""
    def prepare(self, w):
        super().prepare(w)
        self.tp("new", "p", "A proposal", "--kind", "proposal")
        f = w / "tasks" / "c.md"
        f.write_text(f.read_text().replace("status: todo", "status: done", 1))

    def test_exits_as_all_done_not_blocked(self):
        self.wait_exit()
        log = self.log.read_text()
        self.assertIn("all tasks done, exiting", log)
        self.assertNotIn("blocked", log)
        self.assertEqual(self.seen(), [])
        self.assertEqual(self.status_json()["state"], "finished")
        self.assertEqual(self.state("p")["status"], "todo")


class OnlyForceClaimedProposalLeft(ChoreRunner):
    """CR-1 follow-up (p1-priorities): all required work and the chore done; a human handed the only open
    proposal to another agent with `claim --force` (in progress, to draft its ADR). It is still not required
    work for this runner: it exits as all done instead of waiting for it."""
    def prepare(self, w):
        super().prepare(w)
        self.tp("new", "p", "A proposal", "--kind", "proposal")
        f = w / "tasks" / "c.md"
        f.write_text(f.read_text().replace("status: todo", "status: done", 1))

    def before_start(self):
        super().before_start()
        self.tp("claim", "p", "--force", who="x/agent-9")

    def test_exits_as_all_done_not_waiting(self):
        self.wait_exit()
        log = self.log.read_text()
        self.assertIn("all tasks done, exiting", log)
        self.assertNotIn("blocked", log)
        self.assertNotIn("waiting for", log)
        self.assertEqual(self.seen(), [])
        self.assertEqual(self.status_json()["state"], "finished")
        self.assertEqual(self.state("p")["status"], "in_progress")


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


class HeldChoreResumedOverBudget(ChoreRunner):
    """A chore we already hold is resumed (not interrupted) although the recorded numbers are over pace."""
    mode = "finish"

    def setUp(self):
        type(self).limits = limits_now(0.60, 0.40)
        super().setUp()

    def before_start(self):
        super().before_start()
        self.tp("claim", "c", who=OWNER)

    def test_resumes_the_chore_without_no_chores_verdict(self):
        self.wait_exit()
        log = self.log.read_text()
        self.assertIn("session start: resume c", log)
        self.assertEqual(self.seen(), [["c", ""]])  # the resumed session isn't told TASK_NO_CHORES
        self.assertEqual(self.state("c")["status"], "done")
        self.assertIn("all tasks done, exiting", log)


class LimitsMergedAcrossEvents(ChoreRunner):
    """Seeded numbers from an earlier run, then two events naming only the five-hour window: the latest
    five-hour numbers win, the seven-day window is kept."""
    mode = "finish"

    def setUp(self):
        import time
        now = time.time()
        self.reset7 = int(now + 0.5 * D7)
        type(self).limits = {"five_hour": {"utilization": 0.01, "resetsAt": int(now + 0.5 * H5)},
                             "seven_day": {"utilization": 0.33, "resetsAt": self.reset7}}
        self.reset5 = int(now + 0.8 * H5)
        type(self).fake_event = "\n".join([
            window_event("five_hour", 0.10, self.reset5),
            json.dumps({"type": "system", "subtype": "init"}),
            window_event("five_hour", 0.15, self.reset5)])
        super().setUp()

    def test_latest_numbers_per_window(self):
        self.wait_exit()
        self.assertEqual(self.seen(), [["c", ""]])  # seeded numbers under pace: allowed
        lim = self.status_json()["limits"]
        self.assertEqual(lim["five_hour"], {"utilization": 0.15, "resetsAt": self.reset5})
        self.assertEqual(lim["seven_day"], {"utilization": 0.33, "resetsAt": self.reset7})
        self.assertIsInstance(lim.get("at"), int)


class ChoreCapacityReached(ChoreRunner):
    """All required done; another agent holds chore c and the cap (half the active agents, at least 1) is
    reached: the ready chore d is not taken; the runner waits instead of exiting."""
    def prepare(self, w):
        super().prepare(w)
        self.tp("new", "d", "Chore D", "--chore")

    def before_start(self):
        super().before_start()
        self.tp("claim", "c", who="x/agent-9")

    def test_waits_at_capacity(self):
        self.wait_for("waiting log", lambda: "no chore for now" in self.log.read_text())
        self.assertIn("chore capacity reached", self.log.read_text())
        self.assertIsNone(self.proc.poll())
        self.assertEqual(self.seen(), [])
        self.assertEqual(self.state("d")["status"], "todo")
        self.assertEqual(self.status_json()["state"], "waiting")


class FrozenWithChoreReady(ChoreRunner):
    """All required done, a chore ready, the board frozen: no chore is taken, the runner neither exits."""
    def before_start(self):
        super().before_start()
        self.tp("freeze", "replanning the chores")

    def test_waits_while_frozen(self):
        self.wait_for("frozen log", lambda: "board frozen, waiting" in self.log.read_text())
        self.assertIsNone(self.proc.poll())
        self.assertEqual(self.seen(), [])
        self.assertEqual(self.state("c")["status"], "todo")
        self.assertNotIn("all tasks done", self.log.read_text())


class FinishFlagWithChoreReady(ChoreRunner):
    """`stop --finish` with only a chore ready: no new chore is claimed, the runner stops."""
    def before_start(self):
        super().before_start()
        (self.clone.parent / "logs" / "agent-1.finish").touch()

    def test_stops_without_taking_the_chore(self):
        self.wait_exit()
        self.assertIn("stopped: finished current work", self.log.read_text())
        self.assertEqual(self.seen(), [])
        self.assertEqual(self.state("c")["status"], "todo")
        self.assertFalse((self.clone.parent / "logs" / "agent-1.finish").exists())


class FinishWhileWaitingForBudget(ChoreRunner):
    """Waiting (over pace) for a chore it may take, the runner honours `stop --finish` promptly."""
    def setUp(self):
        type(self).limits = limits_now(0.60, 0.40)
        super().setUp()

    def test_finish_flag_ends_the_wait(self):
        self.wait_for("waiting log", lambda: "no chore for now" in self.log.read_text())
        (self.clone.parent / "logs" / "agent-1.finish").touch()
        self.wait_exit(timeout=60)
        self.assertIn("stopped: finished current work", self.log.read_text())
        self.assertEqual(self.seen(), [])


class WaitsForChoreInProgressElsewhere(ChoreRunner):
    """All required done, the only chore held by another agent: wait (no exit); once it is done, exit."""
    def before_start(self):
        super().before_start()
        self.tp("claim", "c", who="x/agent-9")

    def test_waits_then_exits_when_the_chore_is_done(self):
        self.wait_for("waiting log", lambda: "waiting for the ones in progress" in self.log.read_text())
        self.assertIsNone(self.proc.poll())
        f = self.w / "tasks" / "c.md"
        f.write_text(f.read_text().replace("status: in_progress", "status: done", 1))
        sh(self.w, "git", "commit", "-qam", "agent-9 finished c")
        sh(self.w, "git", "push", "-q")
        self.wait_exit(timeout=120)  # re-checks every 60 s
        self.assertIn("all tasks done, exiting", self.log.read_text())
        self.assertEqual(self.seen(), [])


class BlockedRequiredWhileChoreRuns(ChoreRunner):
    """Required a and b depend on each other (cyclic); another agent's chore is running. A running chore is
    not required work in progress: the runner reports blocked instead of waiting for it."""
    tasks = (("a", "Task A", "1"), ("b", "Task B", "2"))
    a_open = True

    def prepare(self, w):
        super().prepare(w)
        for tid, dep in (("a", "b"), ("b", "a")):
            f = w / "tasks" / f"{tid}.md"
            f.write_text(f.read_text().replace("deps: []", f"deps: [{dep}]", 1))

    def before_start(self):
        super().before_start()
        self.tp("claim", "c", who="x/agent-9")

    def test_reports_blocked(self):
        self.wait_exit()
        log = self.log.read_text()
        self.assertIn("blocked/cyclic", log)
        self.assertNotIn("waiting for others", log)
        self.assertEqual(self.seen(), [])
        self.assertEqual(self.status_json()["state"], "blocked")


class OnlySkippedChoreLeft(ChoreRunner):
    """CR-1: all required done; the only ready chore touches a path this machine skips (TASK_SKIP_TOUCHES):
    it can never be taken here, so the runner exits instead of waiting for it."""
    env_extra = {"TASK_SKIP_TOUCHES": "android"}

    def prepare(self, w):
        super().prepare(w)
        f = w / "tasks" / "c.md"
        f.write_text(f.read_text().replace("deps: []\n", "deps: []\ntouches: [android]\n", 1))

    def test_exits_as_all_done(self):
        self.wait_exit()
        log = self.log.read_text()
        self.assertIn("all tasks done, exiting", log)
        self.assertNotIn("waiting for the ones in progress", log)
        self.assertEqual(self.seen(), [])
        self.assertEqual(self.state("c")["status"], "todo")


class CorruptSeededLimits(ChoreRunner):
    """CR-4/TW-1: malformed limits in logs/<agent>.status.json count as no numbers: the chore is taken."""
    mode = "finish"
    limits = {"five_hour": {"utilization": 0.99}, "seven_day": "x"}

    def test_takes_the_chore_and_exits(self):
        self.wait_exit()
        log = self.log.read_text()
        self.assertIn("all tasks done, exiting", log)
        self.assertNotIn("Traceback", log)
        self.assertEqual(self.seen(), [["c", ""]])
        self.assertEqual(self.state("c")["status"], "done")


class PartlyCorruptSeededLimits(ChoreRunner):
    """CR-4: a malformed window in status.json is dropped, but the valid one beside it still gates the chore."""
    def setUp(self):
        type(self).limits = {"five_hour": limits_now(0.60, 0.40)["five_hour"], "seven_day": "x"}
        super().setUp()

    def test_valid_window_still_gates(self):
        self.wait_for("waiting log", lambda: "no chore for now" in self.log.read_text())
        log = self.log.read_text()
        self.assertIn("over pace", log)
        self.assertNotIn("Traceback", log)
        self.assertIsNone(self.proc.poll())
        self.assertEqual(self.seen(), [])
        self.assertEqual(self.state("c")["status"], "todo")


class NonDictSeededStatus(ChoreRunner):
    """CR-4: a status.json that is valid JSON but not an object counts as no numbers at runner startup."""
    mode = "finish"

    def before_start(self):
        (self.clone.parent / "logs" / "agent-1.status.json").write_text("[1, 2]")

    def test_takes_the_chore_and_exits(self):
        self.wait_exit()
        log = self.log.read_text()
        self.assertIn("all tasks done, exiting", log)
        self.assertNotIn("Traceback", log)
        self.assertEqual(self.seen(), [["c", ""]])
        self.assertEqual(self.state("c")["status"], "done")


class StatusShowsLimits(Board):
    def test_status_prints_windows_and_time_to_reset(self):
        base = self.tmp / "w-agents"
        (base / "logs").mkdir(parents=True)
        (base / "agents.json").write_text(json.dumps({"agent-1": {"pid": 2 ** 22 + 12345, "clone": str(base / "agent-1"),
                                                                    "owner": OWNER}}))
        (base / "logs" / "agent-1.status.json").write_text(json.dumps({"limits": limits_now(0.42, 0.10, 0.13, 0.5)}))
        out = sh(self.w, sys.executable, str(SRC / "agents.py"), "status").stdout
        self.assertRegex(out, r"agent-1: stopped.*\n\s+tokens: 5h 42% \(reset in 4h(29|30)m\), 7d 13% \(reset in 3d1[12]h\)")

    def test_status_survives_missing_or_unreadable_numbers(self):
        base = self.tmp / "w-agents"
        (base / "logs").mkdir(parents=True)
        (base / "agents.json").write_text(json.dumps({"agent-1": {"pid": 2 ** 22 + 12345, "clone": str(base / "agent-1"),
                                                                    "owner": OWNER}}))
        sf = base / "logs" / "agent-1.status.json"
        for content in ("{not json", json.dumps({"state": "waiting", "limits": None}), "[1, 2]",
                        json.dumps({"limits": [1]}), json.dumps({"limits": {"five_hour": {"utilization": 0.5}}})):
            sf.write_text(content)
            out = sh(self.w, sys.executable, str(SRC / "agents.py"), "status").stdout  # exit 0 checked by sh
            self.assertIn("agent-1: stopped", out)
            self.assertNotIn("tokens:", out)


if __name__ == "__main__":
    unittest.main()
