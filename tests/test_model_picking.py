#!/usr/bin/env python3
"""Tests for model-aware picking (task `difficulty:` 1-4): which tasks an agent with given models
(AGENT_MODELS) is offered, the reservation of difficulty-4 tasks for live fable agents (status/* branches),
escalation on release/redo, `new --difficulty`, split inheritance, and the runner's per-task `--model`.
Runs tasks.py (and agents.py with a scripted fake agent) against a local bare remote in a temp dir.
Run: python3 tests/test_model_picking.py"""
import json, os, re, shlex, shutil, signal, subprocess, sys, tempfile, textwrap, time, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(SRC))
import agents  # noqa: E402  (pure helpers only: model_map, session_model, agent_argv)
import tasks as T  # noqa: E402


def sh(cwd, *a, env=None, check=True, input=None):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env, input=input)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


def field(text, name):
    m = re.search(rf"^{name}:\s*(.*)$", text, re.M)
    return m.group(1).strip() if m else ""


OPUS = "haiku,sonnet,opus"  # the usual agent: has Opus, no level-4 model
CLEAN = ("TASK_OWNER", "TASK_AVOID", "TASK_LEASE", "TASK_SKIP_TOUCHES", "TASK_NO_CHORES", "AGENT_MODELS",
         "GIT_COMMITTER_DATE", "GIT_AUTHOR_DATE")


class Board(unittest.TestCase):
    """A bare remote and a human's clone `w`. Subclasses list `tasks`: (id, difficulty or None, extra args)."""
    tasks = ()
    created_ago = 0  # seconds: backdate the commit that creates the tasks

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
        for tid, diff, *extra in self.tasks:
            self.tp("new", tid, f"Task {tid}", *(["--difficulty", str(diff)] if diff else []), *(extra[0] if extra else []))
        sh(self.w, "git", "add", "-A")
        when = f"@{int(time.time() - self.created_ago)} +0000"
        sh(self.w, "git", "commit", "-qm", "init", env={**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when})
        sh(self.w, "git", "push", "-q", "-u", "origin", "main")

    def env(self, models=None, who="x/agent-1", at=None):
        env = {k: v for k, v in os.environ.items() if k not in CLEAN}
        env.update(TASKS_ROOT=str(self.w), TASK_OWNER=who)
        if models is not None:
            env["AGENT_MODELS"] = models
        if at is not None:
            env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = f"@{int(at)} +0000"
        return env

    def tp(self, *a, models=None, who="x/agent-1", check=True, at=None):
        return sh(self.w, sys.executable, "tasks.py", *a, env=self.env(models, who, at), check=check)

    def ranked(self, models=None):
        code = "import tasks\nprint(' '.join(t['id'] for t in tasks.ranked(tasks.analyze(tasks.load()))))"
        return sh(self.w, sys.executable, "-c", code, env=self.env(models)).stdout.split()

    def next_ids(self, models=None):
        return [l.split()[0] for l in self.tp("next", "-n", "20", models=models).stdout.splitlines()
                if l and not l.startswith(("no ready", "hidden:"))]

    def claimed(self, models=None, who="x/agent-1"):
        out = self.tp("claim", models=models, who=who, check=False).stdout
        m = re.search(r"CLAIMED (\S+) as", out)
        return m.group(1) if m else None

    def remote_task(self, tid):
        return sh(self.tmp, "git", "--git-dir=remote.git", "show", f"main:tasks/{tid}.md").stdout

    def finish(self, tid, at=None):
        self.tp("claim", tid, "--force", who="human", at=at)
        self.tp("done", tid, "--force", "--skip-check", who="human", at=at)

    def agent_status(self, name, models, state="working", age=0):
        """Publish a status branch status/x/<name> as agents.py does, with `models`."""
        data = json.dumps(dict(owner=f"x/{name}", state=state, updated=int(time.time() - age), models=models))
        blob = sh(self.w, "git", "hash-object", "-w", "--stdin", input=data).stdout.strip()
        tree = sh(self.w, "git", "mktree", input=f"100644 blob {blob}\tstatus.json\n").stdout.strip()
        commit = sh(self.w, "git", "commit-tree", tree, "-m", "status").stdout.strip()
        sh(self.w, "git", "push", "-q", "-f", "origin", f"{commit}:refs/heads/status/x/{name}")
        sh(self.w, "git", "fetch", "-q", "origin")


class Difficulty(Board):
    # dependents: b4 <- top (so b4 unblocks 1), the rest unblock nothing; prio decides among equals
    tasks = (("e1", 1), ("n2", None), ("h3", 3), ("f4", 4), ("top", None, ["--deps", "f4"]))

    def test_default_and_new_flag(self):
        self.assertEqual(field(self.remote_task("e1"), "difficulty"), "1")
        self.assertEqual(field(self.remote_task("n2"), "difficulty"), "")  # not written: default 2
        ts = T.parse_text(self.remote_task("n2"), "n2")
        self.assertEqual(ts["difficulty"], 2)
        self.assertEqual(T.parse_text("---\ntitle: x\ndifficulty: 9\n---\n", "x")["difficulty"], 2)
        bad = self.tp("new", "zz", "Z", "--difficulty", "5", check=False)
        self.assertNotEqual(bad.returncode, 0)

    def test_check_reports_bad_difficulty(self):
        p = self.w / "tasks" / "n2.md"
        p.write_text(p.read_text().replace("prio: 2", "difficulty: hard\nprio: 2"))
        out = self.tp("check", check=False)
        self.assertIn("n2: bad difficulty 'hard'", out.stdout)

    def test_list_next_and_board_show_difficulty(self):
        lst = self.tp("list").stdout
        self.assertIn("DIFF", lst.splitlines()[0])
        self.assertRegex(lst, r"(?m)^h3\s+todo\s+0\s+3\s+yes")
        nxt = self.tp("next", "-n", "20").stdout
        self.assertRegex(nxt, r"(?m)^h3 .*diff 3 ")
        self.tp("graph")
        md = (self.w / "BOARD.md").read_text()
        self.assertIn("| Difficulty |", md)
        self.assertIn("| h3 | todo |  | 0 | 3 | yes |", md)
        html = (self.w / "board.html").read_text()
        self.assertIn(">Difficulty</th>", html)

    def test_unset_models_is_the_old_ranking(self):
        # f4 unblocks 1 (top), so it is first; the rest by prio (all 2), then id
        self.assertEqual(self.ranked(), ["f4", "e1", "h3", "n2"])
        self.assertEqual(self.ranked(""), ["f4", "e1", "h3", "n2"])  # empty AGENT_MODELS: unset
        self.assertEqual(self.ranked("haiku,sonnet,opus,fable"), ["f4", "e1", "h3", "n2"])  # level 1: no reorder

    def test_fable_only_takes_hard_tasks_hardest_first(self):
        self.assertEqual(self.ranked("fable"), ["f4"])
        nxt = self.tp("next", models="fable").stdout
        self.assertIn("hidden: 3 tasks left to weaker models", nxt)
        self.finish("f4")
        self.assertEqual(self.ranked("fable"), ["h3"])  # nothing of difficulty 4: falls back to 3, never lower
        self.finish("h3")
        self.assertEqual(self.ranked("fable"), [])
        self.assertIn("no ready task for this agent's models", self.tp("next", models="fable").stdout)

    def test_opus_only_prefers_highest_difficulty(self):
        self.assertEqual(self.ranked("opus"), ["f4", "h3"])
        self.assertEqual(self.ranked("claude-opus-5-5"), ["f4", "h3"])  # full model names work too

    def test_weak_agents_only_see_what_they_can_do(self):
        self.assertEqual(self.ranked("sonnet"), ["h3", "n2"])  # up to 3 (nothing stalls without Opus), not 1
        self.assertEqual(self.ranked("haiku"), ["e1", "n2"])  # up to 2
        self.assertIn("hidden: 2 tasks too hard for this agent's models (haiku): difficulty above 2",
                      self.tp("next", models="haiku").stdout)

    def test_claim_without_id_follows_the_filter_explicit_id_bypasses_it(self):
        self.assertEqual(self.claimed(models="fable"), "f4")
        self.assertEqual(self.claimed(models="fable", who="x/agent-2"), "h3")
        out = self.tp("claim", models="fable", who="x/agent-3", check=False)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("left to weaker models", out.stdout + out.stderr)
        self.assertIn("CLAIMED e1 as x/agent-3", self.tp("claim", "e1", models="fable", who="x/agent-3").stdout)
        self.assertIn("CLAIMED top", self.tp("claim", "top", "--force", models="haiku", who="x/agent-4").stdout)


class Escalation(Board):
    tasks = (("a", None), ("b", 3), ("c", 4))

    def test_release_raises_handoff_does_not(self):
        self.tp("claim", "a")
        self.tp("release", "a", "--note", "too hard")
        t = self.remote_task("a")
        self.assertEqual(field(t, "difficulty"), "3")
        self.assertIn("- release by x/agent-1: too hard (difficulty 2 -> 3)", t)
        self.tp("claim", "a")
        self.tp("release", "a", "--handoff", "--note", "usage limit")
        self.assertEqual(field(self.remote_task("a"), "difficulty"), "3")
        self.tp("claim", "a")
        self.tp("release", "a", "--note", "again")
        self.assertEqual(field(self.remote_task("a"), "difficulty"), "4")
        self.tp("claim", "a")
        self.tp("release", "a", "--note", "still")  # third counted release: on hold; difficulty stays at 4
        t = self.remote_task("a")
        self.assertEqual(field(t, "difficulty"), "4")
        self.assertIn("given back 3 times", field(t, "hold"))
        self.tp("unhold", "a")
        self.assertEqual(field(self.remote_task("a"), "difficulty"), "4")  # unhold doesn't reset it

    def test_hold_and_split_do_not_escalate(self):
        self.tp("claim", "b")
        self.tp("hold", "b", "need a human")
        self.assertEqual(field(self.remote_task("b"), "difficulty"), "3")

    def test_redo_raises(self):
        self.tp("claim", "b")
        (self.w / "x.txt").write_text("attempt\n")
        sh(self.w, "git", "add", "x.txt")
        sh(self.w, "git", "commit", "-qm", "attempt 1")
        out = self.tp("redo", "b").stdout
        self.assertIn("REDO b", out)
        t = self.remote_task("b")
        self.assertEqual(field(t, "difficulty"), "4")
        self.assertEqual(field(t, "attempts"), "2")
        self.assertIn("- redo by x/agent-1: attempt 2 (difficulty 3 -> 4)", t)
        self.assertEqual(field(t, "status"), "in_progress")


class Split(Board):
    tasks = (("big", 3),)

    def test_subtasks_inherit_unless_the_file_says(self):
        self.tp("claim", "big")
        f = self.tmp / "split.md"
        f.write_text("## s1: Part one\nGoal: one.\n- [ ] x\n## s2: Part two\ndeps: s1\ndifficulty: 1\nGoal: two.\n- [ ] y\n")
        self.tp("split", "big", "--from", str(f))
        s1, s2 = self.remote_task("s1"), self.remote_task("s2")
        self.assertEqual(field(s1, "difficulty"), "3")
        self.assertEqual(field(s2, "difficulty"), "1")
        self.assertNotIn("difficulty: 1\nGoal", s2)  # the line went to the front matter, not the body
        self.assertEqual(field(self.remote_task("big"), "difficulty"), "3")  # a split doesn't escalate
        f.write_text("## s3: A\ndifficulty: 7\n## s4: B\n")
        self.tp("claim", "s1")
        bad = self.tp("split", "s1", "--from", str(f), check=False)
        self.assertNotEqual(bad.returncode, 0)


class Reservation(Board):
    """f4 (difficulty 4) and n2; agent-1 has opus (no level 4), a fable agent may publish its status."""
    tasks = (("f4", 4), ("n2", None))

    def test_no_fable_agent_alive_opus_takes_it(self):
        self.assertEqual(self.ranked(OPUS), ["f4", "n2"])

    def test_live_fable_agent_reserves_it(self):
        self.agent_status("agent-9", ["fable"])
        self.assertEqual(self.ranked(OPUS), ["n2"])
        self.assertIn("hidden: 1 task reserved for fable agents (x/agent-9): f4", self.tp("next", models=OPUS).stdout)
        self.assertEqual(self.claimed(models=OPUS), "n2")
        self.assertEqual(self.ranked("fable"), ["f4"])  # the fable agent itself sees it
        self.assertEqual(self.ranked(), ["f4"])  # a human (no AGENT_MODELS): not filtered

    def test_stale_or_stopped_fable_agent_reserves_nothing(self):
        self.agent_status("agent-9", ["fable"], age=T.RESERVE_ALIVE + 60)
        self.assertEqual(self.ranked(OPUS), ["f4", "n2"])
        self.agent_status("agent-9", ["fable"], state="stopped")
        self.assertEqual(self.ranked(OPUS), ["f4", "n2"])
        self.agent_status("agent-9", ["haiku", "sonnet", "opus"])  # alive, but no level-4 model
        self.assertEqual(self.ranked(OPUS), ["f4", "n2"])

    def test_explicit_claim_bypasses_the_reservation(self):
        self.agent_status("agent-9", ["claude-fable-5-1"])
        self.assertEqual(self.ranked(OPUS), ["n2"])
        self.assertIn("CLAIMED f4 as x/agent-1", self.tp("claim", "f4", models=OPUS).stdout)


class ReservationExpired(Reservation):
    created_ago = T.RESERVE_GRACE + 300  # f4 has been ready (since it was created) for more than 30 min

    def test_live_fable_agent_reserves_it(self):
        self.agent_status("agent-9", ["fable"])
        self.assertEqual(self.ranked(OPUS), ["f4", "n2"])

    def test_explicit_claim_bypasses_the_reservation(self):
        pass


class ReservationReadySince(Board):
    """d4 depends on base: it is ready since base was done, not since it was created (long ago)."""
    tasks = (("base", 1), ("d4", 4, ["--deps", "base"]))
    created_ago = 3 * 3600

    def test_ready_since_the_dependency_was_done(self):
        self.agent_status("agent-9", ["fable"])
        self.finish("base")  # just now: reserved
        self.assertEqual(self.ranked(OPUS), [])
        out = sh(self.w, sys.executable, "-c", "import tasks\nprint(tasks.ready_since(tasks.load()['d4']))",
                 env=self.env()).stdout
        self.assertLess(abs(int(out) - time.time()), 120)

    def test_dependency_done_long_ago(self):
        self.agent_status("agent-9", ["fable"])
        self.finish("base", at=time.time() - T.RESERVE_GRACE - 120)
        self.assertEqual(self.ranked(OPUS), ["d4"])


class ReservationReadySinceCreated(Board):
    """base was done long ago, d4 (depending on it) is created just now: ready since its creation, so reserved."""
    tasks = (("base", 1),)
    created_ago = 3 * 3600

    def test_dependency_done_long_ago_task_created_just_now(self):
        self.agent_status("agent-9", ["fable"])
        self.finish("base", at=time.time() - 2 * 3600)
        self.tp("new", "d4", "Task d4", "--difficulty", "4", "--deps", "base")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "add d4")
        sh(self.w, "git", "push", "-q", "origin", "main")
        self.assertEqual(self.ranked(OPUS), [])  # still reserved for the fable agent
        self.assertEqual(self.ranked("fable"), ["d4"])
        out = sh(self.w, sys.executable, "-c", "import tasks\nprint(tasks.ready_since(tasks.load()['d4']))",
                 env=self.env()).stdout
        self.assertLess(abs(int(out) - time.time()), 120)


class ReservationDependents(Board):
    """f4 unblocks RESERVE_DEPENDENTS tasks: on the critical path, nobody waits for the fable agent."""
    tasks = (("f4", 4),) + tuple((f"x{i}", None, ["--deps", "f4"]) for i in range(T.RESERVE_DEPENDENTS))

    def test_many_dependents_override_the_reservation(self):
        self.agent_status("agent-9", ["fable"])
        self.assertEqual(self.ranked(OPUS), ["f4"])


class ChoresStillLast(Board):
    """The chore tier applies first: a fable agent with only easy required work gets no chore either."""
    tasks = (("easy", 1), ("ch", 4, ["--chore"]))

    def test_required_before_chores_whatever_the_difficulty(self):
        self.assertEqual(self.ranked("fable"), [])
        self.assertEqual(self.ranked(), ["easy"])
        self.finish("easy")
        self.assertEqual(self.ranked("fable"), ["ch"])


class ModelChoice(unittest.TestCase):
    """agents.py: the --model of a session for a task's difficulty."""
    lv = staticmethod(T.model_level)

    def m(self, d, models, mapping=None):
        return agents.session_model(d, models.split(","), mapping or agents.MODEL_MAP, self.lv)

    def test_exact_stronger_strongest(self):
        full = "haiku,sonnet,opus"
        self.assertEqual([self.m(d, full) for d in (1, 2, 3, 4)], ["haiku", "sonnet", "opus", "opus"])
        self.assertEqual([self.m(d, "sonnet,opus") for d in (1, 2, 3, 4)], ["sonnet", "sonnet", "opus", "opus"])
        self.assertEqual([self.m(d, "haiku") for d in (1, 2, 3, 4)], ["haiku"] * 4)
        self.assertEqual([self.m(d, "haiku,opus") for d in (1, 2, 3)], ["haiku", "opus", "opus"])
        self.assertEqual([self.m(d, "fable") for d in (1, 3, 4)], ["claude-fable-5-1"] * 3)

    def test_model_map_overrides(self):
        mp = agents.model_map("4=claude-fable-9,1=claude-haiku-5-5")
        self.assertEqual(mp, {1: "claude-haiku-5-5", 2: "sonnet", 3: "opus", 4: "claude-fable-9"})
        self.assertEqual(self.m(4, "opus,fable", mp), "claude-fable-9")
        for bad in ("5=x", "1=", "x"):
            with self.assertRaises(SystemExit):
                agents.model_map(bad)
        with self.assertRaises(SystemExit):
            agents.model_list("haiku,gpt", T.model_level)
        self.assertEqual(agents.model_list(agents.DEFAULT_MODELS, T.model_level), ["haiku", "sonnet", "opus"])

    def test_full_names_in_models_are_used_as_given_unless_model_map_sets_the_level(self):
        models = "haiku,claude-opus-4-1,claude-fable-5-0"
        self.assertEqual([self.m(d, models) for d in (1, 3, 4)], ["haiku", "claude-opus-4-1", "claude-fable-5-0"])
        self.assertEqual(self.m(2, models), "claude-opus-4-1")  # nearest stronger, as given
        spec = "3=claude-opus-9"
        sm = lambda d: agents.session_model(d, models.split(","), agents.model_map(spec), self.lv,
                                            set(agents.model_map(spec, {})))
        self.assertEqual([sm(d) for d in (1, 3, 4)], ["haiku", "claude-opus-9", "claude-fable-5-0"])
        self.assertEqual(agents.model_map(spec, {}), {3: "claude-opus-9"})

    def test_argv_adds_model_unless_cmd_has_one(self):
        self.assertEqual(agents.agent_argv("echo -p", "do it", "opus")[1:], ["-p", "--model", "opus", "do it"])
        self.assertEqual(agents.agent_argv("echo -p --model haiku", "go", "opus")[1:], ["-p", "--model", "haiku", "go"])
        self.assertEqual(agents.agent_argv("echo --model=haiku", "go", "opus")[1:], ["--model=haiku", "go"])
        self.assertEqual(agents.agent_argv("echo", "go")[1:], ["go"])


FAKE_AGENT = r'''
import json, os, subprocess, sys
prompt = sys.argv[-1]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(sys.argv[1:-1] + [prompt.split("`")[1] if "`" in prompt else ""]) + "\n")
tid = prompt.split("You already own task `")[1].split("`")[0]
subprocess.run([sys.executable, "tasks.py", "done", tid, "--force", "--skip-check"], capture_output=True)
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "done"}), flush=True)
'''


class Runner(Board):
    """`agents.py run` with a fake agent that records its argv and finishes the task it was given."""
    tasks = (("h3", 3), ("e1", 1))
    models, extra, extra_args = "haiku,sonnet,opus", (), ()

    def before_runner(self):
        """Hook: runs after the board is set up, before the runner starts."""

    def setUp(self):
        super().setUp()
        self.before_runner()
        base = self.tmp / "agents"
        (base / "logs").mkdir(parents=True)
        self.clone, self.log, self.calls = base / "agent-1", base / "logs" / "agent-1.log", self.tmp / "calls.jsonl"
        sh(self.tmp, "git", "clone", "-q", "remote.git", str(self.clone))
        sh(self.clone, "git", "config", "user.email", "a@t")
        sh(self.clone, "git", "config", "user.name", "box/agent-1")
        fake = self.tmp / "fake_agent.py"
        fake.write_text(textwrap.dedent(FAKE_AGENT))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("TASK", "AGENT_"))}
        env.update(FAKE_LOG=str(self.calls), AGENT_HOST="box")
        cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(fake))}" + "".join(self.extra)
        out = open(self.log, "w")
        self.addCleanup(out.close)
        self.proc = subprocess.Popen(
            [sys.executable, str(SRC / "agents.py"), "run", "agent-1", str(self.clone), "--owner", "box/agent-1",
             "--cmd", cmd, "--lease", "120", "--models", self.models, *self.extra_args],
            stdout=out, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        self.addCleanup(self.kill)

    def kill(self):
        if self.proc.poll() is None:
            os.killpg(self.proc.pid, signal.SIGKILL)
            self.proc.wait()

    def calls_made(self):
        return [json.loads(l) for l in self.calls.read_text().splitlines()] if self.calls.exists() else []

    def wait_for(self, what, cond, timeout=90):
        end = time.time() + timeout
        while time.time() < end and self.proc.poll() is None:
            if cond():
                return
            time.sleep(0.5)
        if cond():
            return
        self.fail(f"timed out waiting for {what}; runner log:\n{self.log.read_text()}")

    def status(self):
        return json.loads(sh(self.tmp, "git", "--git-dir=remote.git", "show", "status/box/agent-1:status.json").stdout)


class RunnerModels(Runner):
    def test_each_task_runs_on_the_model_for_its_difficulty(self):
        self.wait_for("both tasks done", lambda: len(self.calls_made()) >= 2 and self.proc.poll() is not None)
        calls = self.calls_made()
        self.assertEqual(calls[0], ["--model", "haiku", "e1"], calls)  # claimed by the runner: the usual rank (id)
        self.assertEqual(calls[1], ["--model", "opus", "h3"], calls)
        self.assertEqual(self.status()["models"], ["haiku", "sonnet", "opus"])
        self.assertIn("models haiku,sonnet,opus", self.log.read_text())


class RunnerCustomModel(Runner):
    tasks = (("h3", 3),)
    extra = (" --model sonnet",)

    def test_custom_cmd_with_model_gets_none_added(self):
        self.wait_for("done", lambda: self.calls_made() and self.proc.poll() is not None)
        self.assertEqual(self.calls_made()[0], ["--model", "sonnet", "h3"])


class RunnerFiltered(Runner):
    """A fable-only runner with only an easy task ready waits (never "blocked"); a human then finishes it."""
    tasks = (("e1", 1),)
    models = "fable"

    def test_waits_instead_of_exiting(self):
        self.wait_for("waiting", lambda: "none for this agent's models" in self.log.read_text())
        time.sleep(1)
        self.assertIsNone(self.proc.poll(), self.log.read_text())
        self.assertEqual(self.status()["state"], "waiting")
        self.assertEqual(self.calls_made(), [])
        self.finish("e1")
        self.wait_for("exit: all done", lambda: self.proc.poll() is not None)
        self.assertIn("all tasks done", self.log.read_text())


# ---------- added by the test-writer: edge cases of the acceptance criteria ----------


class Constants(unittest.TestCase):
    def test_reservation_constants_at_the_top_of_tasks_py(self):
        self.assertEqual(T.RESERVE_GRACE, 30 * 60)
        self.assertEqual(T.RESERVE_DEPENDENTS, 5)
        self.assertEqual(T.DEFAULT_DIFFICULTY, 2)
        src = (SRC / "tasks.py").read_text()
        head = src[:src.index("# ---------- model ----------")]
        for name in ("RESERVE_GRACE", "RESERVE_DEPENDENTS", "DEFAULT_DIFFICULTY"):
            self.assertRegex(head, rf"(?m)^{name} = ")

    def test_difficulty_is_not_the_graph_level(self):
        t = T.parse_text("---\ntitle: x\ndifficulty: 3\n---\n", "x")
        self.assertEqual(t["difficulty"], 3)
        ts = T.analyze({"x": t})
        self.assertEqual(ts["x"]["level"], 0)  # analyze()'s layer, untouched by difficulty
        self.assertEqual(ts["x"]["difficulty"], 3)

    def test_model_levels(self):
        self.assertEqual([T.model_level(m) for m in ("haiku", "Sonnet", "claude-opus-5-5", "claude-fable-5-1", "3")],
                         [1, 2, 3, 4, 3])
        self.assertIsNone(T.model_level("gpt-5"))
        self.assertIsNone(T.model_levels([]))
        self.assertIsNone(T.model_levels(["gpt-5"]))  # only unknown names: every model, as for a human


class FallbackToKMinus1(Board):
    """Weakest model level k > 1 with nothing of difficulty >= k ready: k - 1, never lower."""
    tasks = (("e1", 1), ("n2", None))

    def test_opus_only_falls_back_to_2_never_1(self):
        self.assertEqual(self.ranked("opus"), ["n2"])
        self.assertIn("hidden: 1 task left to weaker models (this agent's weakest model is level 3): e1",
                      self.tp("next", models="opus").stdout)
        self.finish("n2")
        self.assertEqual(self.ranked("opus"), [])

    def test_sonnet_opus_avoids_1_until_nothing_else(self):
        self.assertEqual(self.ranked("sonnet,opus"), ["n2"])
        self.finish("n2")
        self.assertEqual(self.ranked("sonnet,opus"), ["e1"])  # k - 1 = 1


class HardestFirstThenUsualRank(Board):
    """Among eligible tasks a strong agent prefers the highest difficulty, then (-dependents, prio, id)."""
    tasks = (("f4", 4), ("h3b", 3), ("h3a", 3, ["--prio", "1"]), ("h3z", 3), ("child", None, ["--deps", "h3z"]),
             ("n2", None))

    def test_order(self):
        self.assertEqual(self.ranked("opus"), ["f4", "h3z", "h3a", "h3b"])  # f4 first despite 0 dependents

    def test_default_agent_keeps_the_old_ranking(self):
        # no reservation in play, weakest model level 1: exactly the ranking of a human (no AGENT_MODELS)
        self.assertEqual(self.ranked(OPUS), self.ranked())
        self.assertEqual(self.ranked(), ["h3z", "h3a", "f4", "h3b", "n2"])


class EscalationEdges(Board):
    tasks = (("a", None), ("c", 4))

    def test_release_at_4_stays_and_logs_no_change(self):
        self.tp("claim", "c")
        self.tp("release", "c", "--note", "hard")
        t = self.remote_task("c")
        self.assertEqual(field(t, "difficulty"), "4")
        self.assertIn("- release by x/agent-1: hard\n", t + "\n")
        self.assertNotIn("(difficulty", t)

    def test_release_without_note_still_logs_the_raise(self):
        self.tp("claim", "a")
        self.tp("release", "a")
        t = self.remote_task("a")
        self.assertEqual(field(t, "difficulty"), "3")
        self.assertIn("- release by x/agent-1: (difficulty 2 -> 3)", t)

    def test_handoff_logs_no_raise(self):
        self.tp("claim", "a")
        self.tp("release", "a", "--handoff", "--note", "usage limit")
        t = self.remote_task("a")
        self.assertEqual(field(t, "difficulty"), "")  # still the default 2, not written
        self.assertNotIn("(difficulty", t)

    def test_forced_release_by_a_human_escalates_too(self):
        self.tp("claim", "a")
        self.tp("release", "a", "--force", "--note", "taking it back", who="human")
        self.assertEqual(field(self.remote_task("a"), "difficulty"), "3")

    def test_escalated_task_leaves_the_weak_agent_and_runs_on_opus(self):
        self.assertIn("a", self.ranked("haiku"))
        self.tp("claim", "a")
        self.tp("release", "a", "--note", "failed on sonnet")  # 2 -> 3
        self.assertNotIn("a", self.ranked("haiku"))  # haiku-only sees up to difficulty 2
        d = T.parse_text(self.remote_task("a"), "a")["difficulty"]
        self.assertEqual(agents.session_model(d, OPUS.split(","), agents.MODEL_MAP, T.model_level), "opus")

    def test_redo_at_4_stays(self):
        self.tp("claim", "c")
        (self.w / "x.txt").write_text("attempt\n")
        sh(self.w, "git", "add", "x.txt")
        sh(self.w, "git", "commit", "-qm", "attempt 1")
        self.tp("redo", "c")
        t = self.remote_task("c")
        self.assertEqual(field(t, "difficulty"), "4")
        self.assertIn("- redo by x/agent-1: attempt 2\n", t + "\n")
        self.assertNotIn("(difficulty", t)


class SplitInheritsDefault(Board):
    tasks = (("big", None),)

    def test_parent_without_difficulty_line_gives_2(self):
        self.tp("claim", "big")
        f = self.tmp / "split.md"
        f.write_text("## s1: Part one\nGoal: one.\n## s2: Part two\ndifficulty: 4\ndeps: s1\nGoal: two.\n")
        self.tp("split", "big", "--from", str(f))
        s1, s2 = self.remote_task("s1"), self.remote_task("s2")
        self.assertEqual(field(s1, "difficulty"), "2")
        self.assertEqual(field(s2, "difficulty"), "4")
        self.assertEqual(field(s2, "deps"), "[s1]")  # difficulty before deps: both read
        self.assertNotIn("difficulty:", s2.split("---", 2)[2])  # not left in the body


class ReservationEdges(Board):
    tasks = (("f4", 4), ("g4", 4), ("n2", None))

    def test_finished_agent_reserves_nothing(self):
        self.agent_status("agent-9", ["fable"], state="finished")
        self.assertEqual(self.ranked(OPUS), ["f4", "g4", "n2"])

    def test_status_just_under_5_min_old_still_reserves(self):
        self.agent_status("agent-9", ["fable"], age=T.RESERVE_ALIVE - 60)
        self.assertEqual(self.ranked(OPUS), ["n2"])

    def test_waiting_fable_agent_reserves(self):
        self.agent_status("agent-9", ["fable"], state="waiting")
        self.assertEqual(self.ranked(OPUS), ["n2"])

    def test_agent_with_fable_among_its_models_sees_them(self):
        self.agent_status("agent-9", ["fable"])
        self.assertEqual(self.ranked("opus,fable"), ["f4", "g4"])  # weakest 3: no n2
        self.assertEqual(self.ranked("haiku,sonnet,opus,claude-fable-5-1"), ["f4", "g4", "n2"])

    def test_next_explains_in_one_line_with_count_and_owners(self):
        self.agent_status("agent-9", ["fable"])
        self.agent_status("agent-8", ["opus", "fable"])
        out = self.tp("next", models=OPUS).stdout
        hidden = [l for l in out.splitlines() if l.startswith("hidden:")]
        self.assertEqual(hidden, ["hidden: 2 tasks reserved for fable agents (x/agent-8, x/agent-9): f4, g4"])
        self.assertRegex(out, r"(?m)^n2 ")

    def test_claim_without_id_skips_reserved_and_reports_when_nothing_left(self):
        self.agent_status("agent-9", ["fable"])
        self.assertEqual(self.claimed(models=OPUS), "n2")
        out = self.tp("claim", models=OPUS, who="x/agent-2", check=False)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("reserved for fable agents (x/agent-9)", out.stdout + out.stderr)

    def test_malformed_status_branches_are_ignored(self):
        for name, data in (("agent-7", "not json"), ("agent-6", json.dumps(["fable"])),
                           ("agent-5", json.dumps(dict(owner="x/agent-5", state="working", updated=int(time.time()),
                                                       models="fable"))),
                           ("agent-4", json.dumps(dict(owner="x/agent-4", state="working", updated="soon",
                                                       models=["fable"])))):
            blob = sh(self.w, "git", "hash-object", "-w", "--stdin", input=data).stdout.strip()
            tree = sh(self.w, "git", "mktree", input=f"100644 blob {blob}\tstatus.json\n").stdout.strip()
            commit = sh(self.w, "git", "commit-tree", tree, "-m", "status").stdout.strip()
            sh(self.w, "git", "push", "-q", "-f", "origin", f"{commit}:refs/heads/status/x/{name}")
        sh(self.w, "git", "fetch", "-q", "origin")
        self.assertEqual(self.ranked(OPUS), ["f4", "g4", "n2"])  # none of them is a live fable agent


class ReservationAlmostExpired(Board):
    """Ready for just under 30 min: still reserved."""
    tasks = (("f4", 4), ("n2", None))
    created_ago = T.RESERVE_GRACE - 120

    def test_still_reserved(self):
        self.agent_status("agent-9", ["fable"])
        self.assertEqual(self.ranked(OPUS), ["n2"])


class ReservationFourDependents(Board):
    """One dependent short of RESERVE_DEPENDENTS: still reserved."""
    tasks = (("f4", 4),) + tuple((f"x{i}", None, ["--deps", "f4"]) for i in range(T.RESERVE_DEPENDENTS - 1))

    def test_still_reserved(self):
        self.agent_status("agent-9", ["fable"])
        self.assertEqual(self.ranked(OPUS), [])
        self.assertEqual(self.ranked("fable"), ["f4"])


class ChoreTierOnTop(Board):
    """Required before chores whatever the difficulty, for a usual agent too."""
    tasks = (("req1", 1), ("ch3", 3, ["--chore"]))

    def test_required_easy_before_hard_chore(self):
        self.assertEqual(self.ranked(OPUS), ["req1"])
        self.assertEqual(self.ranked("sonnet,opus"), ["req1"])  # k - 1 fallback to the required task, no chore
        self.assertEqual(self.claimed(models="sonnet,opus"), "req1")


class BoardShowsDifficultyAndModels(Board):
    tasks = (("h3", 3), ("n2", None))

    def test_board_html_difficulty_cell_and_agent_models(self):
        self.agent_status("agent-9", ["opus", "fable"])
        self.tp("graph")
        html = (self.w / "board.html").read_text()
        row = re.search(r"<tr><td><b>h3</b>.*?</tr>", html, re.S).group(0)
        self.assertRegex(row, r'<td class="num"></td><td class="num">3</td>')  # unblocks (none), difficulty
        row = re.search(r"<tr><td><b>n2</b>.*?</tr>", html, re.S).group(0)
        self.assertRegex(row, r'<td class="num"></td><td class="num">2</td>')  # the default
        self.assertIn("models opus,fable", html)


class AgentsStatusShowsModels(Board):
    def test_status_prints_models(self):
        base = self.tmp / "w-agents"
        (base / "logs").mkdir(parents=True)
        (base / "agents.json").write_text(json.dumps({"agent-1": {"pid": 2 ** 22 + 12345, "owner": "box/agent-1"}}))
        (base / "logs" / "agent-1.status.json").write_text(json.dumps(dict(owner="box/agent-1", state="waiting",
                                                                             models=["sonnet", "opus"])))
        env = {k: v for k, v in os.environ.items() if k not in CLEAN and k != "TASKS_ROOT"}
        out = sh(self.w, sys.executable, str(SRC / "agents.py"), "status", env=env).stdout
        self.assertRegex(out, r"(?m)^\s+models: sonnet,opus$")


class AgentsStartValidatesModels(Board):
    tasks = (("n2", None),)

    def start(self, *a):
        env = {k: v for k, v in os.environ.items() if k not in CLEAN and k != "TASKS_ROOT"}
        env["AGENT_CMD"] = "true"
        return sh(self.w, sys.executable, str(SRC / "agents.py"), "start", "1", "--cmd", "true", *a, env=env,
                  check=False)

    def test_bad_models_or_map_start_nothing(self):
        shutil.copy(SRC / "agents.py", self.w / "agents.py")
        sh(self.w, "git", "add", "agents.py")
        sh(self.w, "git", "commit", "-qm", "agents.py")
        sh(self.w, "git", "push", "-q")
        for args, msg in ((["--models", "gpt"], "bad --models"), (["--models", ""], "bad --models"),
                          (["--model-map", "5=x"], "bad --model-map entry")):
            p = self.start(*args)
            self.assertNotEqual(p.returncode, 0, p.stdout)
            self.assertIn(msg, p.stdout + p.stderr)
            self.assertFalse((self.tmp / "w-agents" / "agents.json").exists())


class HasModelFlag(unittest.TestCase):
    def test_only_the_model_option_counts(self):
        self.assertTrue(agents.has_model_flag("claude -p --model opus"))
        self.assertTrue(agents.has_model_flag("claude --model=opus -p"))
        self.assertFalse(agents.has_model_flag("claude -p --models opus"))
        self.assertFalse(agents.has_model_flag("claude -p --model-map x"))
        self.assertFalse(agents.has_model_flag("claude -p 'use --model opus'"))  # inside an argument


class DocsGuidance(unittest.TestCase):
    def test_agents_md(self):
        text = (SRC / "AGENTS.md").read_text()
        self.assertIn("--difficulty", text)
        self.assertRegex(text, r"Record your guess with `assume`")
        self.assertRegex(text, r"Never lower a\s+task's difficulty")
        self.assertRegex(text, r"(?s)deps: auth-model\s+difficulty: 1")  # the split file example

    def test_team_md(self):
        text = (SRC / "TEAM.md").read_text()
        self.assertRegex(text, r"python agents\.py start 2 --host \S+")
        self.assertRegex(text, r"python agents\.py start 1 --first 3 --host \S+ --models fable")
        self.assertIn("share one subscription limit", text)


class RunnerReservedWaitsThenTakesIt(Runner):
    """An opus runner with only a reserved difficulty-4 task waits; once the fable agent stops, it takes the
    task and runs it on its strongest model (opus)."""
    tasks = (("f4", 4),)

    def before_runner(self):
        self.agent_status("agent-9", ["fable"])

    def test_waits_while_reserved_then_takes_it_on_opus(self):
        self.wait_for("waiting", lambda: "reserved for fable agents (x/agent-9)" in self.log.read_text())
        self.assertIsNone(self.proc.poll(), self.log.read_text())
        self.assertEqual(self.status()["state"], "waiting")
        self.assertEqual(self.calls_made(), [])
        self.assertNotIn("blocked", self.status()["state"])
        self.agent_status("agent-9", ["fable"], state="stopped")
        self.wait_for("f4 done", lambda: self.calls_made() and self.proc.poll() is not None)
        self.assertEqual(self.calls_made()[0], ["--model", "opus", "f4"])


class RunnerFallbackToStronger(Runner):
    """A sonnet,opus runner: a difficulty-1 task runs on sonnet (the nearest stronger model it has)."""
    tasks = (("e1", 1),)
    models = "sonnet,opus"

    def test_runs_on_sonnet(self):
        self.wait_for("done", lambda: self.calls_made() and self.proc.poll() is not None)
        self.assertEqual(self.calls_made()[0], ["--model", "sonnet", "e1"])
        self.assertEqual(self.status()["models"], ["sonnet", "opus"])


class RunnerModelMap(Runner):
    """--model-map overrides the model name the session gets."""
    tasks = (("h3", 3),)
    extra_args = ("--model-map", "3=claude-opus-9-9")

    def test_mapped_name(self):
        self.wait_for("done", lambda: self.calls_made() and self.proc.poll() is not None)
        self.assertEqual(self.calls_made()[0], ["--model", "claude-opus-9-9", "h3"])


# ---------- added by the test-writer (re-run on 395b6e3): the CR-2 / CR-3 fixes ----------


class ReadySinceLatestOfAll(Board):
    """CR-2: ready since = the latest of the task's creation and every dependency's done time."""
    tasks = (("a", 1), ("b", 1), ("d4", 4, ["--deps", "a,b"]))
    created_ago = 3 * 3600

    def ready_since(self):
        out = sh(self.w, sys.executable, "-c", "import tasks\nprint(tasks.ready_since(tasks.load()['d4']))",
                 env=self.env()).stdout
        return int(out)

    def test_one_dependency_done_long_ago_the_other_just_now(self):
        self.agent_status("agent-9", ["fable"])
        self.finish("a", at=time.time() - 2 * 3600)
        self.finish("b")  # just now: d4 became ready now, not when a was done
        self.assertLess(abs(self.ready_since() - time.time()), 120)
        self.assertEqual(self.ranked(OPUS), [])
        self.assertEqual(self.ranked("fable"), ["d4"])

    def test_all_old_not_reserved(self):
        self.agent_status("agent-9", ["fable"])
        self.finish("b", at=time.time() - 2 * 3600)
        self.finish("a", at=time.time() - 3600)
        self.assertLess(abs(self.ready_since() - (time.time() - 3600)), 120)
        self.assertEqual(self.ranked(OPUS), ["d4"])


class ReadySinceHandEditedDependency(Board):
    """CR-2 fallback: a dependency closed by a hand-edited commit (no `done: <id> by` message) counts from the
    commit that last changed its file."""
    tasks = (("base", 1), ("d4", 4, ["--deps", "base"]))
    created_ago = 3 * 3600

    def close_by_hand(self, at):
        p = self.w / "tasks" / "base.md"
        p.write_text(re.sub(r"(?m)^status:.*$", "status: done", p.read_text(), count=1))
        when = f"@{int(at)} +0000"
        sh(self.w, "git", "commit", "-qam", "close base by hand",
           env={**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when})
        sh(self.w, "git", "push", "-q", "origin", "main")

    def test_hand_closed_just_now_is_reserved(self):
        self.agent_status("agent-9", ["fable"])
        self.close_by_hand(time.time())
        self.assertEqual(self.ranked(OPUS), [])
        self.assertEqual(self.ranked("fable"), ["d4"])

    def test_hand_closed_long_ago_is_not_reserved(self):
        self.agent_status("agent-9", ["fable"])
        self.close_by_hand(time.time() - T.RESERVE_GRACE - 600)
        self.assertEqual(self.ranked(OPUS), ["d4"])


class SessionModelNames(unittest.TestCase):
    """CR-3: which name the session gets for a level: a full name from --models as given, a bare alias (any
    case) or a bare level digit through the mapping, --model-map (overridden levels) over full names."""
    lv = staticmethod(T.model_level)

    def sm(self, d, models, spec="", overridden=None):
        ov = set(agents.model_map(spec, {})) if overridden is None else overridden
        return agents.session_model(d, models.split(","), agents.model_map(spec), self.lv, ov)

    def test_bare_aliases_in_any_case_and_digits_go_through_the_mapping(self):
        self.assertEqual(self.sm(3, "Haiku,OPUS"), "opus")
        self.assertEqual(self.sm(1, "Haiku,OPUS"), "haiku")
        self.assertEqual(self.sm(3, "1,3"), "opus")
        self.assertEqual(self.sm(4, "4"), "claude-fable-5-1")
        self.assertEqual(self.sm(4, "Fable", "4=claude-fable-9"), "claude-fable-9")

    def test_first_full_name_of_the_level_wins_and_aliases_do_not_shadow_it(self):
        self.assertEqual(self.sm(3, "opus,claude-opus-4-1,claude-opus-4-5"), "claude-opus-4-1")
        self.assertEqual(self.sm(3, "claude-opus-4-5,opus"), "claude-opus-4-5")

    def test_full_name_of_another_level_does_not_leak(self):
        self.assertEqual(self.sm(1, "haiku,claude-opus-4-1"), "haiku")
        self.assertEqual(self.sm(2, "sonnet,claude-opus-4-1"), "sonnet")

    def test_model_map_only_wins_for_the_levels_it_sets(self):
        models = "claude-haiku-4-5,claude-opus-4-1"
        self.assertEqual(self.sm(1, models, "3=claude-opus-9"), "claude-haiku-4-5")
        self.assertEqual(self.sm(3, models, "3=claude-opus-9"), "claude-opus-9")
        self.assertEqual(self.sm(2, models, "3=claude-opus-9"), "claude-opus-9")  # nearest stronger: level 3, mapped

    def test_default_overridden_keeps_full_names(self):
        self.assertEqual(agents.session_model(3, ["claude-opus-4-1"], agents.MODEL_MAP, self.lv), "claude-opus-4-1")

    def test_model_map_base_empty_returns_only_overrides(self):
        self.assertEqual(agents.model_map("", {}), {})
        self.assertEqual(agents.model_map("1=a, 4=b", {}), {1: "a", 4: "b"})
        self.assertEqual(agents.model_map("2=x"), {**agents.MODEL_MAP, 2: "x"})
        self.assertEqual(agents.MODEL_MAP[2], "sonnet")  # the default mapping is not mutated
        with self.assertRaises(SystemExit):
            agents.model_map("9=x", {})


class RunnerFullModelNames(Runner):
    """CR-3 end to end: full names in --models reach the session as given; --model-map wins for its level."""
    tasks = (("f4", 4), ("h3", 3), ("e1", 1))
    models = "haiku,claude-opus-4-1,claude-fable-5-0"
    extra_args = ("--model-map", "3=claude-opus-9-9")

    def test_sessions_get_full_names_or_the_mapped_override(self):
        self.wait_for("all done", lambda: len(self.calls_made()) >= 3 and self.proc.poll() is not None)
        got = {c[-1]: c[1] for c in self.calls_made()}
        self.assertEqual(got, {"f4": "claude-fable-5-0", "h3": "claude-opus-9-9", "e1": "haiku"}, self.calls_made())
        self.assertEqual(self.status()["models"], ["haiku", "claude-opus-4-1", "claude-fable-5-0"])


class RunnerFullOpusName(Runner):
    """CR-3: without --model-map a full opus name is used as given (also as the nearest stronger model)."""
    tasks = (("n2", 2),)
    models = "haiku,claude-opus-4-1"

    def test_full_name_as_given(self):
        self.wait_for("done", lambda: self.calls_made() and self.proc.poll() is not None)
        self.assertEqual(self.calls_made()[0], ["--model", "claude-opus-4-1", "n2"])



if __name__ == "__main__":
    unittest.main()
