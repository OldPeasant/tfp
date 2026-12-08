#!/usr/bin/env python3
"""Tests for the ranking across kinds (D29, task p1-priorities): incident > bug = feature > investigation =
infra > chore, today's ranking (unblocks, prio, id) inside a class, chore-tier rules unchanged, incidents
first for every agent (also one that waits on deps, whatever its models), proposals never offered or claimed.
Runs tasks.py against a local bare remote in a temp dir.
Run: python3 tests/test_priorities.py"""
import os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
CLEAN = ("TASK_OWNER", "TASK_AVOID", "TASK_LEASE", "TASK_SKIP_TOUCHES", "TASK_NO_CHORES", "AGENT_MODELS")


def sh(cwd, *a, env=None, check=True):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


def task(tid, kind=None, dependents=0, prio=2, difficulty=2, touches=()):
    """A ready task as analyze() leaves it, for ranked() on a hand-made board."""
    d = dict(id=tid, ready=True, dependents=dependents, prio=prio, difficulty=difficulty, touches=list(touches),
             status="todo", stale=False, owner="")
    if kind:
        d["kind"] = kind
    return d


class Priorities(unittest.TestCase):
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
        # base is done; everything else depends on it, so nothing is ready until it is done (tests decide)
        self.tp("new", "base", "Base")
        self.tp("new", "feat", "A feature", "--deps", "base", "--prio", "1")
        self.tp("new", "bug1", "A bug", "--deps", "base", "--kind", "bug", "--prio", "3")
        self.tp("new", "infra1", "Infra", "--deps", "base", "--kind", "infra", "--prio", "1")
        self.tp("new", "inv1", "Investigation", "--deps", "base", "--kind", "investigation", "--prio", "1")
        self.tp("new", "chore1", "A chore", "--deps", "base", "--chore", "--prio", "1")
        self.tp("new", "prop1", "A proposal", "--deps", "base", "--kind", "proposal", "--prio", "1")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-q", "-u", "origin", "main")

    def env(self, who="x/agent-1", **extra):
        env = {k: v for k, v in os.environ.items() if k not in CLEAN}
        env.update(TASKS_ROOT=str(self.w), TASK_OWNER=who, **extra)
        return env

    def tp(self, *a, who="x/agent-1", check=True, **extra):
        return sh(self.w, sys.executable, "tasks.py", *a, env=self.env(who, **extra), check=check)

    def py(self, code, **extra):
        return sh(self.w, sys.executable, "-c", "import tasks, time\nts = tasks.analyze(tasks.load())\n" + code,
                  env=self.env(**extra)).stdout.strip()

    def ranked_of(self, board, models="None", pre=""):
        """ranked() on a hand-made board (list of task() dicts), as a list of ids."""
        return eval(self.py(f"{pre}\nts = {{t['id']: t for t in {board!r}}}\n"
                            f"print([t['id'] for t in tasks.ranked(ts, {models})])"))

    def next_ids(self, **extra):
        return [l.split()[0] for l in self.tp("next", "-n", "20", **extra).stdout.splitlines()
                if l and not l.startswith(("no ready", "hidden:"))]

    def finish(self, tid):
        self.tp("claim", tid, "--force", who="human")
        self.tp("done", tid, "--force", "--skip-check", who="human")

    # ---- class order ----
    def test_kind_classes(self):
        self.assertEqual(self.py("print([tasks.kind_class(dict(kind=k)) for k in "
                                 "('incident', 'bug', 'feature', 'investigation', 'infra', 'chore')], "
                                 "tasks.kind_class({}))"), "[0, 1, 1, 2, 2, 3] 1")

    def test_class_beats_unblocks_and_prio(self):
        board = [task("i", "infra", dependents=9, prio=0), task("v", "investigation", dependents=9, prio=0),
                 task("f", "feature", prio=4), task("b", "bug", prio=4), task("x", "incident", prio=4)]
        self.assertEqual(self.ranked_of(board), ["x", "b", "f", "i", "v"])

    def test_bug_and_feature_share_a_class_ranked_by_todays_rules(self):
        board = [task("b", "bug", prio=3), task("f", "feature", prio=1), task("n", prio=2),  # n: no kind
                 task("f2", "feature", dependents=2, prio=4)]
        self.assertEqual(self.ranked_of(board), ["f2", "f", "n", "b"])  # unblocks, then prio, regardless of kind

    def test_investigation_and_infra_share_a_class(self):
        board = [task("v", "investigation", prio=1), task("i", "infra", prio=2), task("i2", "infra", prio=1)]
        self.assertEqual(self.ranked_of(board), ["i2", "v", "i"])  # same prio: id breaks the tie

    def test_cli_next_follows_the_kind_classes(self):
        self.finish("base")
        self.assertEqual(self.next_ids(), ["feat", "bug1", "infra1", "inv1"])  # no chore, no proposal

    # ---- chore-tier rules still apply ----
    def test_chore_only_when_no_required_task_is_ready(self):
        self.assertEqual(self.ranked_of([task("c", "chore", dependents=9, prio=0), task("i", "infra", prio=4)]),
                         ["i"])
        self.assertEqual(self.ranked_of([task("c", "chore")]), ["c"])
        self.assertEqual(self.ranked_of([task("c", "chore")], pre="import os; os.environ['TASK_NO_CHORES'] = 'b'"),
                         [])

    def test_chore_offered_when_only_a_proposal_is_ready(self):
        self.finish("base")
        for tid in ("feat", "bug1", "infra1", "inv1"):
            self.tp("claim", tid, who="x/agent-9")
        self.assertEqual(self.next_ids(), ["chore1"])  # the ready proposal is not required work to wait for
        self.assertEqual(self.py("print(tasks.chore_refusal(ts))"), "None")
        self.assertIn("CLAIMED chore1", self.tp("claim").stdout)

    # ---- incidents ----
    def test_incident_ranks_first_whatever_unblocks_and_prio(self):
        board = [task("f", dependents=20, prio=0), task("x", "incident", prio=9)]
        self.assertEqual(self.ranked_of(board), ["x", "f"])

    def test_incident_offered_to_a_runner_waiting_on_deps(self):
        # everything required waits for base (in progress elsewhere): the runner has nothing ready ...
        self.tp("claim", "base", who="x/agent-9")
        self.assertEqual(self.py("print([t['id'] for t in tasks.ranked(ts, ['sonnet'])])"), "[]")
        # ... until an incident arrives: it is offered at once and claim takes it, ahead of the chore
        self.tp("new", "inc1", "Prod down", "--kind", "incident", "--prio", "4")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "incident")
        sh(self.w, "git", "push", "-q")
        self.assertEqual(self.py("print([t['id'] for t in tasks.ranked(ts, ['sonnet'])])"), "['inc1']")
        self.assertEqual(self.next_ids(), ["inc1"])
        self.assertIn("CLAIMED inc1", self.tp("claim", AGENT_MODELS="opus").stdout)

    def test_incident_not_left_to_weaker_models(self):
        board = [task("h", difficulty=3), task("x", "incident", difficulty=1)]
        self.assertEqual(self.ranked_of(board, "['opus']"), ["x", "h"])  # an easy incident for an opus agent
        self.assertEqual(self.ranked_of([task("e", difficulty=1)] + board, "['opus']"), ["x", "h"])  # e: easy

    def test_hardest_first_stays_inside_the_kind_class(self):
        board = [task("i", "infra", difficulty=4), task("f", difficulty=3)]
        self.assertEqual(self.ranked_of(board, "['opus']"), ["f", "i"])

    def test_incident_does_not_stop_the_easier_fallback(self):  # TW-1
        f = task("f", "feature", difficulty=2)
        self.assertEqual(self.ranked_of([f], "['opus']"), ["f"])  # nothing at level 3: fallback to difficulty 2
        board = [f, task("x", "incident", difficulty=3)]
        self.assertEqual(self.ranked_of(board, "['opus']"), ["x", "f"])  # the incident first, f still offered
        out = self.py(f"ts = {{t['id']: t for t in {board!r}}}\nwhy = []\ntasks.ranked(ts, ['opus'], why)\nprint(why)")
        self.assertEqual(eval(out), [])  # nothing hidden as easy

    def test_incident_does_not_rescue_tasks_below_the_fallback(self):  # TW-1 follow-up
        # opus (level 3) falls back to difficulty 2 at most: a difficulty-1 feature stays hidden as easy,
        # whether or not an incident is ready; the incident is offered either way
        board = [task("f", "feature", difficulty=1), task("x", "incident", difficulty=3)]
        self.assertEqual(self.ranked_of(board, "['opus']"), ["x"])
        out = self.py(f"ts = {{t['id']: t for t in {board!r}}}\nwhy = []\ntasks.ranked(ts, ['opus'], why)\n"
                      "print(why)")
        why = eval(out)
        self.assertEqual(len(why), 1, why)
        self.assertIn("left to weaker models", why[0])
        self.assertEqual(why[0].rsplit(": ", 1)[1], "f")  # only f hidden, never the incident

    def test_only_an_easy_incident_is_still_offered_to_a_strong_agent(self):  # TW-1 follow-up: plain set empty
        self.assertEqual(self.ranked_of([task("x", "incident", difficulty=1)], "['opus']"), ["x"])
        board = [task("x", "incident", difficulty=1), task("y", "incident", difficulty=3)]
        self.assertEqual(self.ranked_of(board, "['opus']"), ["y", "x"])  # hardest first among incidents

    def test_plain_fit_decided_without_incidents(self):  # TW-1 follow-up: incidents don't change which plain tasks fit
        plain = [task("h", difficulty=3), task("m", difficulty=2)]
        self.assertEqual(self.ranked_of(plain, "['opus']"), ["h"])  # m: easy, h exists at level 3
        board = plain + [task("x", "incident", difficulty=1)]
        self.assertEqual(self.ranked_of(board, "['opus']"), ["x", "h"])

    def test_incident_never_reserved_for_fable_agents(self):
        pre = "tasks.strong_agents = lambda: ['x/fable']\ntasks.ready_since = lambda t: time.time()"
        board = [task("f", difficulty=4), task("x", "incident", difficulty=4)]
        self.assertEqual(self.ranked_of(board, "['opus']", pre), ["x"])  # f is reserved, the incident is not

    def test_incident_too_hard_for_the_models_is_still_hidden(self):
        self.assertEqual(self.ranked_of([task("x", "incident", difficulty=4)], "['haiku']"), [])

    def test_incident_stays_first_when_crowded_or_given_up(self):
        self.finish("base")
        self.tp("new", "inc1", "Prod down", "--kind", "incident", "--touches", "app.py")
        self.tp("new", "busy", "Busy", "--touches", "app.py")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "more")
        sh(self.w, "git", "push", "-q")
        self.tp("claim", "busy", who="x/agent-9")  # inc1 now touches the same files as work in progress
        self.assertEqual(self.next_ids(TASK_AVOID="inc1")[0], "inc1")
        self.assertEqual(self.next_ids(TASK_AVOID="feat")[-1], "feat")  # others still move to the end

    # ---- proposals ----
    def test_proposal_never_ranked(self):
        self.assertEqual(self.ranked_of([task("p", "proposal", dependents=9, prio=0)]), [])
        self.assertEqual(self.ranked_of([task("p", "proposal")], "['opus']"), [])

    def test_proposal_never_offered_or_claimed(self):
        self.finish("base")
        self.assertNotIn("prop1", self.next_ids())
        p = self.tp("claim", "prop1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("prop1 is a proposal: never claimed for implementation", p.stderr)
        for tid in ("feat", "bug1", "infra1", "inv1", "chore1"):
            self.finish(tid)
        self.assertEqual(self.next_ids(), [])  # only the proposal is left: nothing to offer
        p = self.tp("claim", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("no ready task", p.stderr)
        self.assertIn("status: todo", (self.w / "tasks" / "prop1.md").read_text())
        # a human may still hand it to someone to draft its ADR, on purpose
        self.assertIn("CLAIMED prop1", self.tp("claim", "prop1", "--force", who="human").stdout)

    # ---- added by test-writer: edges of the rules above ----
    def test_unknown_or_missing_kind_ranks_with_bug_and_feature(self):
        self.assertEqual(self.py("print(tasks.kind_class(dict(kind='epic')), tasks.kind_class(dict(kind=None)), "
                                 "tasks.kind_class(dict(kind='')))"), "1 1 1")

    def test_several_incidents_ranked_by_todays_rules(self):
        board = [task("x1", "incident", prio=3), task("x2", "incident", dependents=1, prio=4),
                 task("x3", "incident", prio=1), task("x0", "incident", prio=1), task("b", "bug", dependents=9, prio=0)]
        self.assertEqual(self.ranked_of(board), ["x2", "x0", "x3", "x1", "b"])

    def test_several_incidents_hardest_first_for_a_strong_agent(self):
        board = [task("f", difficulty=3), task("x1", "incident", difficulty=1), task("x3", "incident", difficulty=3)]
        self.assertEqual(self.ranked_of(board, "['opus']"), ["x3", "x1", "f"])

    def test_incident_with_unfinished_deps_is_not_offered(self):
        # deps still gate an incident (assumption): base is not done, so the incident is not ready
        self.tp("new", "inc1", "Prod down", "--kind", "incident", "--deps", "base")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "incident")
        sh(self.w, "git", "push", "-q")
        self.assertNotIn("inc1", self.next_ids())
        p = self.tp("claim", "inc1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("inc1 has unfinished dependencies", p.stderr)
        self.finish("base")
        self.assertEqual(self.next_ids()[0], "inc1")

    def test_ready_incident_keeps_chores_out(self):
        # chore-tier: an incident is required work, so no chore is offered or claimable while it is ready
        self.finish("base")
        for tid in ("feat", "bug1", "infra1", "inv1"):
            self.tp("claim", tid, who="x/agent-9")
        self.tp("new", "inc1", "Prod down", "--kind", "incident")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "incident")
        sh(self.w, "git", "push", "-q")
        self.assertEqual(self.next_ids(), ["inc1"])
        p = self.tp("claim", "chore1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("chore1 is a chore and can't be taken now: required tasks are ready (inc1)", p.stderr)

    def test_crowded_and_avoided_order_still_applies_among_incidents(self):
        board = [task("x1", "incident", prio=1), task("x2", "incident", prio=2), task("f", prio=0)]
        out = self.py(f"ts = {{t['id']: t for t in {board!r}}}\nprint([t['id'] for t in tasks.offered(ts)])",
                      TASK_AVOID="x1")
        self.assertEqual(eval(out), ["x2", "x1", "f"])  # x1 given up: after x2, still ahead of every non-incident

    def test_proposal_is_not_required_ready_work(self):
        board = [task("p", "proposal"), task("c", "chore")]
        out = self.py(f"ts = {{t['id']: t for t in {board!r}}}\nprint([t['id'] for t in tasks.required_ready(ts)])")
        self.assertEqual(eval(out), [])

    def test_proposal_claim_refused_also_when_already_taken(self):
        # once a human hands it out with --force, an agent's plain claim still names it a proposal (no takeover path)
        self.finish("base")
        self.tp("claim", "prop1", "--force", who="human")
        p = self.tp("claim", "prop1", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("prop1 is a proposal", p.stderr)


if __name__ == "__main__":
    unittest.main()
