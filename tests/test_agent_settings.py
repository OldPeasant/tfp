#!/usr/bin/env python3
"""Tests for the agents' settings file: the default command `agents.py` builds passes
.claude/agent-settings.json with --settings, falls back to .claude/settings.json (older projects) with a
hint to rename it, and refuses to start when neither exists. Run: python3 tests/test_agent_settings.py"""
import contextlib, io, json, shutil, subprocess, sys, tempfile, unittest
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


if __name__ == "__main__":
    unittest.main()
