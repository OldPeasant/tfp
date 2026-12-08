#!/usr/bin/env python3
"""Tests for chores (`kind: chore`): optional tasks that never rank above required work, are not offered
with TASK_NO_CHORES, and are capped at half of the active agents (counted from the live status/*
branches). Runs tasks.py against a local bare remote in a temp dir.
Run: python3 tests/test_chores.py"""
import json, os, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True


def sh(cwd, *a, env=None, check=True, input=None):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env, input=input)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


class Chores(unittest.TestCase):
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
        # base (done) <- req (required, prio 3); c1 and c2 are chores; c1 "unblocks" 2 with prio 1, so it
        # would rank first without the tier; blocked chores depend on c1.
        self.tp("new", "base", "Base")
        self.tp("new", "req", "Required", "--deps", "base", "--prio", "3")
        self.tp("new", "c1", "Chore one", "--chore", "--prio", "1")
        self.tp("new", "c2", "Chore two", "--chore")
        self.tp("new", "c3", "Chore three", "--chore", "--deps", "c1")
        self.tp("new", "c4", "Chore four", "--chore", "--deps", "c1")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-q", "-u", "origin", "main")

    def env(self, no_chores=None, who="x/agent-1"):
        env = {k: v for k, v in os.environ.items()
               if k not in ("TASK_OWNER", "TASK_AVOID", "TASK_LEASE", "TASK_SKIP_TOUCHES", "TASK_NO_CHORES")}
        env.update(TASKS_ROOT=str(self.w), TASK_OWNER=who)
        if no_chores is not None:
            env["TASK_NO_CHORES"] = no_chores
        return env

    def tp(self, *a, no_chores=None, who="x/agent-1", check=True):
        return sh(self.w, sys.executable, "tasks.py", *a, env=self.env(no_chores, who), check=check)

    def py(self, code, no_chores=None):
        return sh(self.w, sys.executable, "-c", "import tasks\nts = tasks.analyze(tasks.load())\n" + code,
                  env=self.env(no_chores)).stdout.strip()

    def ranked_ids(self, no_chores=None):
        return self.py("print(' '.join(t['id'] for t in tasks.ranked(ts)))", no_chores).split()

    def next_ids(self, no_chores=None):
        return [l.split()[0] for l in self.tp("next", no_chores=no_chores).stdout.splitlines()
                if not l.startswith("no ready")]

    def finish(self, tid):
        # claim refuses a task someone else holds (LOST RACE, even with --force); done --force doesn't need it
        if "\nstatus: todo\n" in (self.w / "tasks" / f"{tid}.md").read_text():
            self.tp("claim", tid, "--force", who="human")
        self.tp("done", tid, "--force", "--skip-check", who="human")

    def agent_status(self, name, state="working", age=0, raw=None):
        """Publish a live status branch for agent `name`, like agents.py does (raw: status.json as given;
        raw="" publishes a branch without status.json)."""
        data = raw if raw is not None else json.dumps(dict(owner=f"x/{name}", state=state,
                                                           updated=int(time.time() - age)))
        blob = sh(self.w, "git", "hash-object", "-w", "--stdin", input=data).stdout.strip()
        entry = f"100644 blob {blob}\tstatus.json\n" if raw != "" else ""
        tree = sh(self.w, "git", "mktree", input=entry).stdout.strip()
        commit = sh(self.w, "git", "commit-tree", tree, "-m", "status").stdout.strip()
        sh(self.w, "git", "push", "-q", "-f", "origin", f"{commit}:refs/heads/status/x/{name}")
        sh(self.w, "git", "fetch", "-q", "origin")

    # ---- marking ----
    def test_new_chore_writes_kind_and_is_chore_reads_it(self):
        self.assertIn("kind: chore", (self.w / "tasks" / "c1.md").read_text())
        self.assertNotIn("kind:", (self.w / "tasks" / "req.md").read_text())
        self.assertEqual(self.py("print(sorted(i for i, t in ts.items() if tasks.is_chore(t)))"),
                         "['c1', 'c2', 'c3', 'c4']")

    # ---- tier ranking ----
    def test_ready_required_task_hides_every_chore(self):
        # base is ready (required): no chore is offered, although c1 unblocks more and has a better prio
        self.assertEqual(self.ranked_ids(), ["base"])
        self.assertEqual(self.next_ids(), ["base"])

    def test_chores_offered_only_when_no_required_task_is_ready(self):
        self.tp("claim", "base", who="x/agent-9")  # in progress, not ready: req waits for it
        self.assertEqual(self.ranked_ids(), ["c1", "c2"])  # c1: more dependents, better prio
        self.finish("base")
        self.assertEqual(self.ranked_ids(), ["req"])
        self.assertEqual(self.next_ids(), ["req"])
        out = self.tp("claim").stdout
        self.assertIn("CLAIMED req", out)

    def test_claim_without_id_takes_a_chore_when_nothing_required_is_ready(self):
        self.tp("claim", "base", who="x/agent-9")
        self.assertIn("CLAIMED c1 as x/agent-1", self.tp("claim").stdout)

    def test_required_task_ranks_above_chores_whatever_prio_and_dependents(self):
        code = ("ts = {t['id']: t for t in [dict(id='r', ready=True, dependents=0, prio=9, touches=[], difficulty=2),"
                " dict(id='c', kind='chore', ready=True, dependents=50, prio=0, touches=[], difficulty=2)]}\n"
                "print([t['id'] for t in tasks.ranked(ts)])")
        self.assertEqual(self.py(code), "['r']")

    # ---- TASK_NO_CHORES ----
    def test_no_chores_env_offers_no_chore(self):
        self.tp("claim", "base", who="x/agent-9")
        self.assertEqual(self.ranked_ids(no_chores="token budget"), [])
        self.assertEqual(self.next_ids(no_chores="token budget"), [])
        p = self.tp("claim", no_chores="token budget", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("no ready task", p.stderr)
        p = self.tp("claim", "c2", no_chores="token budget", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("TASK_NO_CHORES: token budget", p.stderr)

    def test_no_chores_env_keeps_required_tasks(self):
        self.assertEqual(self.ranked_ids(no_chores="budget"), ["base"])

    # ---- capacity ----
    def test_claim_chore_by_id_refused_while_required_task_ready_unless_forced(self):
        p = self.tp("claim", "c2", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("required tasks are ready (base)", p.stderr)
        self.assertIn("CLAIMED c2", self.tp("claim", "c2", "--force").stdout)

    def test_no_known_agent_counts_as_one(self):
        self.tp("claim", "base", who="x/agent-9")
        self.assertEqual(self.py("print(tasks.chore_cap(ts))"), "(1, 0)")
        self.tp("claim", "c1", who="x/agent-2")
        self.assertEqual(self.py("print(tasks.chore_cap(ts))"), "(1, 1)")
        self.assertEqual(self.next_ids(), [])  # c2 ready but over the cap
        p = self.tp("claim", check=False)
        self.assertIn("no ready task", p.stderr)
        p = self.tp("claim", "c2", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("chore capacity reached: 1 chore(s) in progress, at most 1", p.stderr)
        self.assertIn("CLAIMED c2", self.tp("claim", "c2", "--force").stdout)

    def test_cap_is_half_of_active_agents_rounded_down(self):
        for n in range(1, 6):
            self.agent_status(f"agent-{n}")
        self.agent_status("agent-6", state="stopped")
        self.agent_status("agent-7", state="finished")
        self.agent_status("agent-8", age=3600)  # not updated for an hour: gone
        self.tp("claim", "base", who="x/agent-9")
        self.assertEqual(self.py("print(tasks.active_agents(), tasks.chore_cap(ts))"), "5 (2, 0)")
        self.assertIn("CLAIMED c1", self.tp("claim", who="x/agent-1").stdout)
        self.assertIn("CLAIMED c2", self.tp("claim", who="x/agent-2").stdout)
        self.finish("c1")  # c3, c4 ready now; c2 still held, and agent-3 takes one more
        self.assertIn("CLAIMED c3", self.tp("claim", who="x/agent-3").stdout)
        p = self.tp("claim", "c4", who="x/agent-4", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("at most 2", p.stderr)

    def test_three_agents_allow_one_chore(self):
        for n in range(1, 4):
            self.agent_status(f"agent-{n}")
        self.assertEqual(self.py("print(tasks.chore_cap(ts))"), "(1, 0)")

    def test_stale_chore_does_not_count_as_held(self):
        self.tp("claim", "base", who="x/agent-9")
        env = self.env(who="x/agent-2")
        env["TASK_LEASE"] = "1"
        sh(self.w, sys.executable, "tasks.py", "claim", "c1", env=env)
        time.sleep(2)
        self.assertEqual(self.py("print(tasks.chore_cap(ts))"), "(1, 0)")
        self.assertIn("CLAIMED c1 as x/agent-1 (took over", self.tp("claim", "c1").stdout)

    def test_malformed_or_missing_status_data_does_not_count_as_an_agent(self):
        self.agent_status("agent-1")
        self.agent_status("agent-2")
        self.agent_status("bad-json", raw="not json {")
        self.agent_status("bad-list", raw="[1, 2]")
        self.agent_status("bad-null", raw="null")
        self.agent_status("bad-updated", raw='{"state": "working", "updated": "soon"}')
        self.agent_status("no-updated", raw='{"state": "working"}')
        self.agent_status("no-file", raw="")
        self.assertEqual(self.py("print(tasks.active_agents(), tasks.chore_cap(ts))"), "2 (1, 0)")

    def test_stale_required_task_is_ready_so_chores_wait(self):
        env = self.env(who="x/agent-9")
        env["TASK_LEASE"] = "1"
        sh(self.w, sys.executable, "tasks.py", "claim", "base", env=env)
        time.sleep(2)  # agent-9's lease expired: base can be taken over, so it is required work that is ready
        self.assertEqual(self.ranked_ids(), ["base"])
        p = self.tp("claim", "c2", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("required tasks are ready (base)", p.stderr)

    def test_splitting_a_chore_keeps_its_subtasks_chores(self):
        # A split chore must not turn into required work (ranked above chores, counted in required progress).
        self.tp("claim", "c2", "--force")
        plan = self.tmp / "split-plan.md"
        plan.write_text("## c2-a: First half\n- [ ] tests for part a\n## c2-b: Second half\n- [ ] tests for part b\n")
        self.tp("split", "c2", "--from", str(plan), "--note", "too big")
        self.assertEqual(self.py("print([tasks.is_chore(ts[i]) for i in ('c2', 'c2-a', 'c2-b')])"),
                         "[True, True, True]")
        self.assertIn("required done: 0/2", self.tp("status").stdout)

    def test_splitting_a_required_task_keeps_its_subtasks_required(self):
        # The other side of the split rule: subtasks of required work stay required and still hide every chore.
        self.tp("claim", "base")
        plan = self.tmp / "split-plan.md"
        plan.write_text("## base-a: First half\n- [ ] part a\n## base-b: Second half\n- [ ] part b\n")
        self.tp("split", "base", "--from", str(plan), "--note", "too big")
        self.assertEqual(self.py("print([tasks.is_chore(ts[i]) for i in ('base', 'base-a', 'base-b')])"),
                         "[False, False, False]")
        self.assertNotIn("kind:", (self.w / "tasks" / "base-a.md").read_text())
        self.assertEqual(sorted(self.ranked_ids()), ["base-a", "base-b"])

    # ---- progress and sections ----
    def test_status_list_and_board_keep_chores_apart(self):
        self.finish("base")  # 1 of the 2 required tasks done; the done chore c2 must not count
        self.finish("c2")
        st = self.tp("status").stdout
        head, _, chores = st.partition("chores (optional")
        self.assertIn("required done: 1/2", head)
        self.assertNotIn("c1", head)
        self.assertNotIn("c2", head)
        self.assertIn("done (1): c2", chores)
        self.assertIn("todo (3): c1, c3, c4", chores)
        out = self.tp("list").stdout
        req, _, chores = out.partition("Chores (optional")
        self.assertIn("required done: 1/2", req)
        self.assertNotIn("c2", req)
        self.assertIn("c2", chores)
        self.tp("graph")
        board = (self.w / "BOARD.md").read_text()
        top, _, chores = board.partition("## Chores")
        self.assertIn("Required tasks done: 1/2", top)
        self.assertNotIn("| c2 |", top)
        self.assertIn("| c2 | done |", chores)

    def test_without_chores_there_is_no_chore_section(self):
        for c in ("c1", "c2", "c3", "c4"):
            (self.w / "tasks" / f"{c}.md").unlink()
        self.assertNotIn("chores", self.tp("status").stdout.lower())
        self.assertNotIn("Chores", self.tp("list").stdout)


if __name__ == "__main__":
    unittest.main()
