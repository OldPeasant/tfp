#!/usr/bin/env python3
"""Tests for the triage agent (D13): `agents.py triage` runs one session per inbox item without a proposal,
urgent items first, and the session records a proposal with `tasks.py triage`; accept, merge and close refuse
inside agent sessions (TASK_AGENT_SESSION). Runs tasks.py and agents.py with a scripted fake agent instead
of Claude against a local bare remote in a temp dir. Run: python3 tests/test_triage.py"""
import os, re, shlex, shutil, subprocess, sys, tempfile, textwrap, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SRC))
sys.dont_write_bytecode = True
import agents  # noqa: E402

# Proposes by simple rules on the item text; records the order it was asked in, and what accept said.
FAKE_AGENT = r'''
import os, re, subprocess, sys
prompt = sys.argv[-1]
tid = re.search(r"Triage exactly one item: `([^`]+)`", prompt).group(1)
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(f"{tid} session={os.environ.get('TASK_AGENT_SESSION', '')}\n")
def tp(*a):
    p = subprocess.run([sys.executable, "tasks.py", *a], capture_output=True, text=True)
    print(p.stdout + p.stderr, flush=True)
    return p.stdout + p.stderr
show = tp("show", tid)
if "silent" in show:
    sys.exit(0)  # a session that records nothing
if "try-accept" in show:  # an agent that oversteps: tasks.py must refuse
    with open(os.environ["FAKE_LOG"], "a") as f:
        f.write("accept said: " + tp("accept", tid).strip() + "\n")
if "same as" in show:
    tp("triage", tid, "merge", re.search(r"same as (\S+)", show).group(1), "--note", "duplicate")
elif "windows only" in show:
    tp("triage", tid, "close", "--reason", "Windows-only; we ship Linux only")
else:
    tp("triage", tid, "accept", "--kind", "bug", "--prio", "1" if "URGENT" in show else "2", "--note", "real bug")
'''


def sh(cwd, *a, env=None, check=True):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


def field(text, name):
    m = re.search(rf"^{name}:\s*(.*)$", text, re.M)
    return m.group(1).strip() if m else ""


class Inbox(unittest.TestCase):
    """A bare remote and a human's clone `w` with one todo task `base`; items() proposes inbox items."""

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
        self.tp("new", "base", "Existing work")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-q", "-u", "origin", "main")

    def env(self, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith("TASK")}
        env.update(TASKS_ROOT=str(self.w), **kw)
        return env

    def tp(self, *a, check=True, **kw):
        return sh(self.w, sys.executable, "tasks.py", *a, env=self.env(**kw), check=check)

    def propose(self, tid, title, *extra):
        out = self.tp("propose", tid, title, *extra).stdout
        self.assertRegex(out, r"^(PROPOSED|DUPLICATE)")

    def remote_task(self, tid):
        return sh(self.tmp, "git", "--git-dir=remote.git", "show", f"main:tasks/{tid}.md").stdout


class HumanOnly(Inbox):
    def setUp(self):
        super().setUp()
        self.propose("x", "Something", "--signature", "S1")
        self.tp("triage", "x", "close", "--reason", "noise")

    def test_accept_merge_close_refuse_in_agent_session(self):
        for cmd in (["accept", "x"], ["merge", "x", "base"], ["close", "x", "--reason", "r"]):
            p = self.tp(*cmd, check=False, TASK_AGENT_SESSION="agent-3")
            self.assertNotEqual(p.returncode, 0, cmd)
            self.assertIn("REFUSED", p.stderr, cmd)
            self.assertIn("agent session", p.stderr, cmd)
            self.assertEqual(field(self.remote_task("x"), "status"), "inbox", cmd)

    def test_triage_is_allowed_in_agent_session(self):
        out = self.tp("triage", "x", "accept", "--kind", "bug", TASK_AGENT_SESSION="triage").stdout
        self.assertIn("PROPOSED for x", out)

    def test_empty_variable_is_no_session_and_humans_can_confirm(self):
        out = self.tp("close", "x", "--reason", "noise", TASK_AGENT_SESSION="").stdout
        self.assertIn("CLOSED x", out)

    def test_runner_marks_its_sessions(self):
        src = (SRC / "agents.py").read_text()
        self.assertIn("os.environ[AGENT_SESSION] = a.name", src)  # cmd_run: every task session inherits it
        import tasks
        self.assertEqual(agents.AGENT_SESSION, tasks.AGENT_SESSION)


class Queue(Inbox):
    def test_urgent_first_then_most_seen_and_only_untriaged(self):
        self.propose("b-low", "Low thing", "--signature", "B")
        self.propose("a-often", "Often seen", "--signature", "A")
        self.propose("a-often-2", "Often seen again", "--signature", "A")  # occurrence 2 on a-often
        self.propose("z-crit", "URGENT: critical advisory", "--signature", "Z")
        self.propose("c-done", "Already triaged", "--signature", "C")
        self.tp("triage", "c-done", "close", "--reason", "noise")
        self.assertEqual(self.tp("inbox", "--queue").stdout.split(), ["z-crit", "a-often", "b-low"])
        self.assertIn("URGENT", self.tp("inbox").stdout.split("z-crit", 1)[1].splitlines()[0])

    def test_empty_inbox(self):
        self.assertEqual(self.tp("inbox", "--queue").stdout, "")


class Prompt(unittest.TestCase):
    def test_template_without_front_matter_with_id_and_name(self):
        clone = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, clone, True)
        text = agents.triage_prompt(clone, "triage", "cve-1")
        self.assertFalse(text.startswith("---"))
        self.assertIn("Triage exactly one item: `cve-1`", text)
        self.assertIn("python tasks.py triage cve-1 merge", text)
        self.assertNotIn("{id}", text)
        self.assertNotIn("{name}", text)

    def test_project_role_file_wins(self):
        clone = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, clone, True)
        (clone / ".claude" / "agents").mkdir(parents=True)
        (clone / ".claude" / "agents" / "triage.md").write_text("---\nname: triage\n---\nOwn role for {id}.\n")
        self.assertEqual(agents.triage_prompt(clone, "triage", "q"), "Own role for q.")


class Runner(Inbox):
    """`agents.py triage --once` over a seeded inbox, with the fake agent."""

    def run_triage(self):
        fake = self.tmp / "fake_agent.py"
        fake.write_text(textwrap.dedent(FAKE_AGENT))
        self.flog = self.tmp / "fake.log"
        env = self.env(FAKE_LOG=str(self.flog), AGENT_HOST="box")
        del env["TASKS_ROOT"]
        cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(fake))}"
        return sh(self.w, sys.executable, str(SRC / "agents.py"), "triage", "--once", "--model", "",
                  "--cmd", cmd, "--clone", str(self.tmp / "triage"), "--timeout", "60", env=env)

    def test_seeded_inbox_gets_one_proposal_per_item_urgent_first(self):
        self.propose("dup", "Login fails, same as base", "--signature", "D")
        self.propose("noise", "Crash on windows only", "--signature", "N")
        self.propose("bug1", "Null pointer in parser", "--signature", "B1")
        self.propose("crit", "URGENT: CVE-1 in libfoo (CRITICAL)", "--signature", "CVE-1:libfoo", "--kind", "bug")
        self.propose("pushy", "Agent tries to accept: try-accept", "--signature", "P")
        out = self.run_triage().stdout
        sessions = [l.split()[0] for l in self.flog.read_text().splitlines() if " session=" in l]
        self.assertEqual(sessions[0], "crit", out)
        self.assertEqual(sorted(sessions), ["bug1", "crit", "dup", "noise", "pushy"])
        self.assertTrue(all(l.endswith("session=triage") for l in self.flog.read_text().splitlines() if " session=" in l))
        self.assertIn("accept said: REFUSED", self.flog.read_text())
        expect = {"dup": "merge base", "noise": "close Windows-only; we ship Linux only",
                  "bug1": "accept kind=bug prio=2", "crit": "accept kind=bug prio=1", "pushy": "accept kind=bug prio=2"}
        for tid, proposal in expect.items():
            t = self.remote_task(tid)
            self.assertEqual(field(t, "status"), "inbox", tid)  # proposals only: nothing accepted
            self.assertEqual(field(t, "proposal"), proposal, tid)
            self.assertIn("by box/triage", t, tid)
        self.assertIn("pass done: 5 proposal(s) recorded", out)
        self.assertEqual(self.tp("inbox", "--pull", "--queue").stdout, "")

    def test_item_without_proposal_is_tried_once_per_pass(self):
        self.propose("quiet", "silent item", "--signature", "Q")
        self.propose("ok", "Null pointer", "--signature", "O")
        out = self.run_triage().stdout
        sessions = [l.split()[0] for l in self.flog.read_text().splitlines()]
        self.assertEqual(sorted(sessions), ["ok", "quiet"])
        self.assertIn("quiet: no proposal recorded", out)
        self.assertIn("1 proposal(s) recorded, 1 without", out)

    def test_already_triaged_items_get_no_session(self):
        self.propose("old", "Null pointer", "--signature", "O")
        self.tp("triage", "old", "close", "--reason", "noise")
        out = self.run_triage().stdout
        self.assertFalse(self.flog.exists(), out)
        self.assertIn("pass done: 0 proposal(s)", out)


if __name__ == "__main__":
    unittest.main()
