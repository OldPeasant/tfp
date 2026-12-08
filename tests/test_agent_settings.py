#!/usr/bin/env python3
"""Tests for the agents' settings file: the default command `agents.py` builds passes
.claude/agent-settings.json with --settings, falls back to .claude/settings.json (older projects) with a
hint to rename it, and refuses to start when neither exists. Run: python3 tests/test_agent_settings.py"""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, unittest
from unittest import mock
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(SRC))
import agents  # noqa: E402


def sh(cwd, *a):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


class DefaultCmd(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / ".claude").mkdir()

    def put(self, rel):
        (self.root / rel).write_text('{"permissions": {}}\n')

    def build(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cmd = agents.default_cmd(self.root)
        return cmd, out.getvalue()

    def test_agent_settings(self):
        self.put(".claude/agent-settings.json")
        self.put(".claude/settings.json")  # a human's own settings don't change what agents get
        cmd, out = self.build()
        self.assertIn("--settings .claude/agent-settings.json", cmd)
        self.assertNotIn(".claude/settings.json", cmd)
        self.assertEqual(out, "")

    def test_legacy_fallback_with_hint(self):
        self.put(".claude/settings.json")
        cmd, out = self.build()
        self.assertIn("--settings .claude/settings.json", cmd)
        self.assertNotIn("agent-settings.json", cmd)
        self.assertEqual(len(out.strip().splitlines()), 1, out)
        self.assertIn("git mv .claude/settings.json .claude/agent-settings.json", out)

    def test_missing_fails_clearly(self):
        with self.assertRaises(SystemExit) as e:
            self.build()
        self.assertIn("missing .claude/agent-settings.json", str(e.exception.code))

    def test_directory_is_not_a_settings_file(self):
        (self.root / ".claude" / "agent-settings.json").mkdir()
        with self.assertRaises(SystemExit):
            self.build()


class TfpOwnSettings(unittest.TestCase):
    """TFP's own repo: the agents' rules (with a hard push deny) are in agent-settings.json only."""

    def test_push_denied_for_agents(self):
        perms = json.loads((SRC / ".claude" / "agent-settings.json").read_text())["permissions"]
        self.assertIn("Bash(git push:*)", perms.get("deny", []))
        self.assertNotIn("Bash(git push:*)", perms.get("ask", []) + perms.get("allow", []))

    def test_no_agent_rules_in_settings_json(self):
        f = SRC / ".claude" / "settings.json"
        if f.exists():
            perms = json.loads(f.read_text()).get("permissions", {})
            self.assertNotIn("Bash(git push:*)", perms.get("deny", []) + perms.get("ask", []))


class StartRefuses(unittest.TestCase):
    """`agents.py start` in a pushed repo without any settings file exits with the message, cloning nothing."""

    def test_start_without_settings(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        sh(tmp, "git", "init", "-q", "--bare", "-b", "main", "remote.git")
        sh(tmp, "git", "clone", "-q", "remote.git", "w")
        w = tmp / "w"
        sh(w, "git", "config", "user.email", "t@t")
        sh(w, "git", "config", "user.name", "human")
        shutil.copy(SRC / "tasks.py", w / "tasks.py")
        (w / "tasks").mkdir()
        (w / "tasks" / "t.md").write_text("---\ntitle: t\nstatus: todo\n---\n")
        sh(w, "git", "add", "-A")
        sh(w, "git", "commit", "-qm", "init")
        sh(w, "git", "push", "-q", "-u", "origin", "main")
        p = subprocess.run([sys.executable, str(SRC / "agents.py"), "start", "1", "--stagger", "0"], cwd=w,
                           capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("missing .claude/agent-settings.json", p.stderr)
        self.assertFalse((tmp / "w-agents" / "agent-1").exists())


class StartCommand(unittest.TestCase):
    """`agents.py start` in-process against a pushed scratch repo: which `--cmd` each agent runner gets. The
    runner processes are not launched (Popen of `agents.py run` is intercepted), so no `claude` is run."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        sh(self.tmp, "git", "init", "-q", "--bare", "-b", "main", "remote.git")
        sh(self.tmp, "git", "clone", "-q", "remote.git", "w")
        self.w = self.tmp / "w"
        sh(self.w, "git", "config", "user.email", "t@t")
        sh(self.w, "git", "config", "user.name", "human")
        shutil.copy(SRC / "tasks.py", self.w / "tasks.py")
        (self.w / "tasks").mkdir()
        (self.w / "tasks" / "t.md").write_text("---\ntitle: t\nstatus: todo\n---\n")
        (self.w / ".claude").mkdir()
        cwd = os.getcwd()
        os.chdir(self.w)
        self.addCleanup(os.chdir, cwd)
        env = mock.patch.dict(os.environ, {"AGENT_HOST": "testhost"})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("AGENT_CMD", None)

    def commit(self, *settings):
        for rel in settings:
            (self.w / rel).write_text('{"permissions": {"deny": ["Bash(git push:*)"]}}\n')
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-q", "-u", "origin", "main")

    def start(self, *args):
        """Run `agents.py start <args>`; returns (the --cmd of each runner it would launch, stdout)."""
        launched, real = [], subprocess.Popen

        class FakeProc:
            pid = 999999999  # not a live process

        def popen(argv, *a, **kw):  # git calls go through; the agent runner is only recorded
            if len(argv) > 2 and argv[2] == "run":
                launched.append(argv[argv.index("--cmd") + 1])
                return FakeProc()
            return real(argv, *a, **kw)

        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["agents.py", "start", *args, "--stagger", "0"]), \
                mock.patch.object(agents.subprocess, "Popen", popen), contextlib.redirect_stdout(out):
            agents.main()
        return launched, out.getvalue()

    def test_default_uses_agent_settings(self):
        self.commit(".claude/agent-settings.json")
        cmds, out = self.start("2")
        self.assertEqual(cmds, [agents.DEFAULT_CMD] * 2)
        self.assertIn("--settings .claude/agent-settings.json", cmds[0])
        self.assertNotIn("hint:", out)

    def test_legacy_hint_once_and_runners_get_settings_json(self):
        self.commit(".claude/settings.json")
        cmds, out = self.start("2")
        self.assertEqual(len(cmds), 2)
        for c in cmds:
            self.assertIn("--settings .claude/settings.json", c)
            self.assertIn("--permission-mode acceptEdits", c)
        self.assertEqual(out.count("hint:"), 1, out)  # one hint per start, not per agent

    def test_cmd_flag_bypasses_settings_check(self):
        self.commit()
        cmds, _ = self.start("1", "--cmd", "my-agent -p")
        self.assertEqual(cmds, ["my-agent -p"])

    def test_agent_cmd_env_bypasses_settings_check(self):
        self.commit()
        os.environ["AGENT_CMD"] = "env-agent -p"
        cmds, _ = self.start("1")
        self.assertEqual(cmds, ["env-agent -p"])

    def test_cmd_flag_wins_over_agent_cmd_env(self):
        self.commit()
        os.environ["AGENT_CMD"] = "env-agent -p"
        cmds, _ = self.start("1", "--cmd", "flag-agent -p")
        self.assertEqual(cmds, ["flag-agent -p"])

    def test_yolo_bypasses_settings_check(self):
        self.commit()
        cmds, _ = self.start("1", "--yolo")
        self.assertEqual(cmds, [agents.YOLO_CMD])
        self.assertNotIn("--settings", cmds[0])

    def test_missing_settings_message_names_the_way_out(self):
        self.commit()
        with self.assertRaises(SystemExit) as e:
            self.start("1")
        msg = str(e.exception.code)
        self.assertIn("missing .claude/agent-settings.json", msg)
        self.assertIn("--cmd", msg)
        self.assertIn("--yolo", msg)
        self.assertFalse((self.tmp / "w-agents" / "agent-1").exists())


if __name__ == "__main__":
    unittest.main()
