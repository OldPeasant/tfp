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
if "offline" in show:  # the remote goes away during the session: the runner can't read the inbox after it
    os.rename(os.environ["FAKE_REMOTE"], os.environ["FAKE_REMOTE"] + ".gone")
    sys.exit(0)
if "slow" in show:  # a session that hangs: the runner's --timeout (or its shutdown) stops it
    import time
    with open(os.environ["FAKE_LOG"], "a") as f:
        f.write(f"slow pid={os.getpid()}\n")
    time.sleep(60)
if "dirty" in show:  # a session that leaves a local commit, a stray edit and an untracked file in the clone
    open("junk-committed.txt", "w").write("x\n")
    subprocess.run(["git", "add", "junk-committed.txt"], capture_output=True)
    subprocess.run(["git", "commit", "-qm", "stray local commit"], capture_output=True)
    open("junk-untracked.txt", "w").write("y\n")
    open("tasks.py", "a").write("\n# stray edit\n")
    head = subprocess.run(["git", "log", "-1", "--format=%s"], capture_output=True, text=True).stdout.strip()
    with open(os.environ["FAKE_LOG"], "a") as f:
        f.write(f"dirty head: {head}\n")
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


class SessionArgv(unittest.TestCase):
    """triage_argv: Claude sessions get the file-editing tools denied; other commands run as given."""

    def test_claude_commands_deny_editing_tools_before_the_prompt(self):
        for cmd in (agents.DEFAULT_CMD, agents.YOLO_CMD, "claude -p", "/opt/bin/claude --verbose"):
            argv = agents.triage_argv(cmd, "PROMPT", "sonnet")
            self.assertIn("--disallowedTools=Edit,Write,NotebookEdit", argv, cmd)
            self.assertEqual(argv[-1], "PROMPT", cmd)  # `=` form: the variadic flag can't take the prompt
            self.assertEqual(argv[-2], "--disallowedTools=Edit,Write,NotebookEdit", cmd)
            self.assertIn("sonnet", argv, cmd)

    def test_other_commands_are_not_changed(self):
        for cmd in ("python3 fake_agent.py", "my-claude-wrapper -p", "codex exec"):
            self.assertEqual(agents.triage_argv(cmd, "PROMPT"), agents.agent_argv(cmd, "PROMPT"), cmd)


class Runner(Inbox):
    """`agents.py triage --once` over a seeded inbox, with the fake agent."""

    def triage_argv(self, timeout=60):
        fake = self.tmp / "fake_agent.py"
        fake.write_text(textwrap.dedent(FAKE_AGENT))
        self.flog = self.tmp / "fake.log"
        env = self.env(FAKE_LOG=str(self.flog), FAKE_REMOTE=str(self.tmp / "remote.git"), AGENT_HOST="box")
        del env["TASKS_ROOT"]
        cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(fake))}"
        return [sys.executable, str(SRC / "agents.py"), "triage", "--once", "--model", "",
                "--cmd", cmd, "--clone", str(self.tmp / "triage"), "--timeout", str(timeout)], env

    def run_triage(self, timeout=60):
        argv, env = self.triage_argv(timeout)
        return sh(self.w, *argv, env=env)

    def test_unreadable_inbox_after_a_session_is_logged_and_not_counted(self):
        self.propose("net", "offline item", "--signature", "N")
        out = self.run_triage().stdout
        self.assertIn("net: could not read the inbox after its session", out)
        self.assertIn("pass done: 0 proposal(s) recorded\n", out)

    @unittest.skipIf(os.name == "nt", "POSIX executable script named claude")
    def test_runner_starts_a_claude_command_without_editing_tools(self):
        # an executable named `claude` (a stand-in, not Claude): the runner must build its argv with triage_argv
        bindir = self.tmp / "bin"
        bindir.mkdir()
        claude = bindir / "claude"
        claude.write_text(f"#!{sys.executable}\nimport os, sys\n"
                          "open(os.environ['FAKE_LOG'], 'a').write(repr(sys.argv[1:]) + '\\n')\n")
        claude.chmod(0o755)
        self.propose("one", "Null pointer", "--signature", "O")
        argv, env = self.triage_argv()
        argv[argv.index("--cmd") + 1] = f"{shlex.quote(str(claude))} -p"
        argv[argv.index("--model") + 1] = "sonnet"
        out = sh(self.w, *argv, env=env).stdout
        import ast
        got = ast.literal_eval(self.flog.read_text().splitlines()[0])
        self.assertEqual(got[:-1], ["-p", "--model", "sonnet", "--disallowedTools=Edit,Write,NotebookEdit"], out)
        self.assertIn("Triage exactly one item: `one`", got[-1])

    @unittest.skipIf(os.name == "nt", "POSIX signals")
    def test_ctrl_c_stops_the_runner_and_its_session(self):
        import signal, time
        self.propose("hang", "slow item", "--signature", "H")
        argv, env = self.triage_argv(timeout=120)
        runner = subprocess.Popen(argv, cwd=self.w, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True)
        self.addCleanup(lambda: runner.poll() is None and runner.kill())
        deadline = time.time() + 60
        while not (self.flog.exists() and "slow pid=" in self.flog.read_text()) and time.time() < deadline:
            time.sleep(0.1)
        pid = int(re.search(r"slow pid=(\d+)", self.flog.read_text()).group(1))
        self.addCleanup(lambda: agents.alive(pid) and os.kill(pid, signal.SIGKILL))
        runner.send_signal(signal.SIGINT)  # what Ctrl-C sends: KeyboardInterrupt in the runner
        out, _ = runner.communicate(timeout=30)
        self.assertEqual(runner.returncode, 0, out)
        self.assertIn("stopped", out)
        self.assertNotIn("Traceback", out)
        deadline = time.time() + 10
        while agents.alive(pid) and time.time() < deadline:
            time.sleep(0.1)
        self.assertFalse(agents.alive(pid), "the session outlived the runner")

    @unittest.skipIf(os.name == "nt", "POSIX signals")
    def test_sigterm_stops_the_runner_and_its_session(self):
        import signal, time
        self.propose("hang", "slow item", "--signature", "H")
        argv, env = self.triage_argv(timeout=120)
        runner = subprocess.Popen(argv, cwd=self.w, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True)
        self.addCleanup(lambda: runner.poll() is None and runner.kill())
        deadline = time.time() + 60
        while not (self.flog.exists() and "slow pid=" in self.flog.read_text()) and time.time() < deadline:
            time.sleep(0.1)
        pid = int(re.search(r"slow pid=(\d+)", self.flog.read_text()).group(1))
        runner.send_signal(signal.SIGTERM)
        out, _ = runner.communicate(timeout=30)
        self.assertEqual(runner.returncode, 0, out)
        self.assertIn("stopped", out)
        deadline = time.time() + 10
        while agents.alive(pid) and time.time() < deadline:
            time.sleep(0.1)
        self.assertFalse(agents.alive(pid), "the session outlived the runner")

    def test_session_timeout_is_stopped_and_other_items_continue(self):
        self.propose("hang", "slow item", "--signature", "H")
        self.propose("ok", "Null pointer", "--signature", "O")
        out = self.run_triage(timeout=3).stdout
        self.assertIn("hang: session timed out after 3s", out)
        self.assertIn("hang: no proposal recorded", out)
        self.assertEqual(field(self.remote_task("ok"), "proposal"), "accept kind=bug prio=2")
        self.assertEqual(field(self.remote_task("hang"), "proposal"), "")
        self.assertIn("1 proposal(s) recorded, 1 without", out)

    def test_session_leftovers_are_discarded_and_never_pushed(self):
        self.propose("mess", "dirty item", "--signature", "M")
        out = self.run_triage().stdout
        clone = self.tmp / "triage"
        self.assertIn("dirty head: stray local commit", self.flog.read_text())  # the mess was really made
        self.assertEqual(field(self.remote_task("mess"), "proposal"), "accept kind=bug prio=2", out)
        self.assertEqual(sh(clone, "git", "status", "--porcelain").stdout, "")
        self.assertEqual(sh(clone, "git", "rev-parse", "HEAD").stdout, sh(clone, "git", "rev-parse", "@{u}").stdout)
        self.assertFalse((clone / "junk-committed.txt").exists())
        self.assertFalse((clone / "junk-untracked.txt").exists())
        self.assertNotIn("stray edit", (clone / "tasks.py").read_text())
        log = sh(self.tmp, "git", "--git-dir=remote.git", "log", "--format=%s", "main").stdout
        self.assertNotIn("stray local commit", log)

    def test_second_run_reuses_the_clone_and_only_triages_new_items(self):
        self.propose("first", "Null pointer", "--signature", "F")
        self.run_triage()
        self.propose("second", "Another null pointer", "--signature", "S")
        self.flog.unlink()
        out = self.run_triage().stdout
        self.assertEqual([l.split()[0] for l in self.flog.read_text().splitlines()], ["second"], out)
        self.assertIn("pass done: 1 proposal(s) recorded", out)

    def test_no_origin_remote_refuses_to_start(self):
        lone = self.tmp / "lone"
        sh(self.tmp, "git", "init", "-q", "-b", "main", "lone")
        env = self.env()
        del env["TASKS_ROOT"]
        p = sh(lone, sys.executable, str(SRC / "agents.py"), "triage", "--once", "--cmd", "true",
               "--clone", str(self.tmp / "never"), env=env, check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("no 'origin' remote", p.stderr)
        self.assertFalse((self.tmp / "never").exists())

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


class UrgentAndQueueUnits(unittest.TestCase):
    """tasks.is_urgent / tasks.triage_queue on plain dicts (no board needed)."""

    def setUp(self):
        import tasks
        self.tasks = tasks

    def test_is_urgent_only_for_a_leading_urgent_word(self):
        urgent = ["URGENT: CVE-2 in libbar", "urgent: lowercase too", "  URGENT leading spaces", "Urgent"]
        not_urgent = ["Fix the URGENT thing later", "URGENTLY wanted feature", "", "Null pointer in parser"]
        for title in urgent:
            self.assertTrue(self.tasks.is_urgent({"title": title}), title)
        for title in not_urgent:
            self.assertFalse(self.tasks.is_urgent({"title": title}), title)

    def item(self, tid, title="Thing", status=None, proposal="", occurrences=1):
        return tid, {"id": tid, "title": title, "status": status or self.tasks.INBOX,
                     "proposal": proposal, "occurrences": occurrences}

    def test_queue_order_and_filter(self):
        ts = dict([
            self.item("b", occurrences=3),
            self.item("a", occurrences=3),  # ties on occurrences: by id
            self.item("c", occurrences=5),
            self.item("u2", "URGENT: second", occurrences=1),
            self.item("u1", "URGENT: first", occurrences=1),
            self.item("u9", "URGENT: seen most", occurrences=9),
            self.item("blank", proposal="   \n", occurrences=1),  # whitespace-only proposal: still waiting
            self.item("done", proposal="close noise", occurrences=99),
            self.item("todo", "URGENT: on the plan", status="todo", occurrences=99),
        ])
        self.assertEqual([t["id"] for t in self.tasks.triage_queue(ts)],
                         ["u9", "u1", "u2", "c", "a", "b", "blank"])

    def test_queue_empty(self):
        self.assertEqual(self.tasks.triage_queue({}), [])


class GuardEdges(Inbox):
    def setUp(self):
        super().setUp()
        self.propose("x", "Something", "--signature", "S1")
        self.tp("triage", "x", "accept", "--kind", "bug", "--prio", "2")

    def test_whitespace_only_variable_is_no_session(self):
        out = self.tp("accept", "x", TASK_AGENT_SESSION="  ").stdout
        self.assertEqual(field(self.remote_task("x"), "status"), "todo", out)

    def test_refusal_names_the_session_and_points_to_triage(self):
        p = self.tp("accept", "x", check=False, TASK_AGENT_SESSION="agent-7")
        self.assertIn("TASK_AGENT_SESSION=agent-7", p.stderr)
        self.assertIn("python tasks.py triage <id>", p.stderr)

    def test_refusal_comes_before_argument_checks(self):
        # even a call that would fail anyway (unknown id, merge into itself, empty reason) says REFUSED
        for cmd in (["accept", "no-such"], ["merge", "x", "x"], ["close", "x", "--reason", " "]):
            p = self.tp(*cmd, check=False, TASK_AGENT_SESSION="triage")
            self.assertNotEqual(p.returncode, 0, cmd)
            self.assertIn("REFUSED", p.stderr, cmd)

    def test_inbox_and_queue_still_work_in_agent_session(self):
        self.propose("y", "Other", "--signature", "S2")
        self.assertEqual(self.tp("inbox", "--queue", TASK_AGENT_SESSION="triage").stdout.split(), ["y"])
        self.assertIn("inbox (2)", self.tp("inbox", TASK_AGENT_SESSION="triage").stdout)


class RunnerQueueHelper(unittest.TestCase):
    def test_unreadable_board_gives_none(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("TASK")}
        env.update(TASKS_ROOT=str(d))
        self.assertIsNone(agents.triage_queue(d, env))  # not a git repo: --pull can't sync


if __name__ == "__main__":
    unittest.main()
