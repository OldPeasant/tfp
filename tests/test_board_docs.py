#!/usr/bin/env python3
"""Tests for the agent-facing docs on a migrated board (task p1-board-docs): AGENTS.md and the sub-agent
templates tell agents to read a task with `python tasks.py show <id>`, no instruction to read or commit a
`tasks/<id>.md` file stands without saying what to do on a migrated board, and the installed copies in
.claude/agents/ are the same as templates/claude-agents/. Static text checks only, no git.
Run: python3 tests/test_board_docs.py"""
import re, sys, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True

TEMPLATES = SRC / "templates" / "claude-agents"
INSTALLED = SRC / ".claude" / "agents"
# Role prompts of runners (agents.py triage), not sub-agents of task sessions: not installed in .claude/agents/
RUNNER_ROLES = {"triage.md"}
# Paths into the board that only exist on main before `tasks.py board init`.
TASK_PATH = re.compile(r"tasks/(<[^>`\s]*>|\{[^}`\s]*\}|\*\.md)")
# A block mentioning such a path is fine only if it also says what happens on a migrated board.
MIGRATED = re.compile(r"migrated board|own (`board`|branch `board`)|`board` branch", re.I)


def blocks(text):
    """Split Markdown into paragraphs and list items (a numbered step or bullet starts a new block)."""
    out, cur = [], []
    for line in text.splitlines():
        if not line.strip() or re.match(r"\s{0,3}(\d+\.|[-*])\s", line):
            if cur:
                out.append("\n".join(cur))
            cur = [line] if line.strip() else []
        else:
            cur.append(line)
    if cur:
        out.append("\n".join(cur))
    return out


def unsafe_task_paths(text):
    """Blocks that name a tasks/<id> style path without covering the migrated board."""
    return [b for b in blocks(text) if TASK_PATH.search(b) and not MIGRATED.search(b)]


def agent_facing():
    return [SRC / "AGENTS.md", *sorted(TEMPLATES.glob("*.md")), *sorted(INSTALLED.glob("*.md"))]


class Checker(unittest.TestCase):
    """The checker itself flags the pre-p1-board-docs wording, so the doc tests below are not vacuous."""

    def test_flags_old_test_writer_instruction(self):
        old = "If this repository uses TFP, identify the current claimed task and read:\n\n`tasks/<task-id>.md`\n"
        self.assertEqual(len(unsafe_task_paths(old)), 1)

    def test_flags_old_agents_intro(self):
        old = "# Task protocol\n\nWork is tracked in `tasks/*.md`, one file per task. Git is the only source.\n"
        self.assertEqual(len(unsafe_task_paths(old)), 1)

    def test_flags_brace_form_and_list_item(self):
        old = "1. Claim it.\n2. Edit `tasks/{id}.md`, commit and push it.\n3. Run done. On a migrated board ...\n"
        self.assertEqual(unsafe_task_paths(old), ["2. Edit `tasks/{id}.md`, commit and push it."])

    def test_accepts_path_explained_for_migrated_board(self):
        ok = ("7. Run `new`, then commit and push the new `tasks/<id>.md`. On a migrated board\n"
              "   `new` pushes the task to `board` itself.\n")
        self.assertEqual(unsafe_task_paths(ok), [])


class AgentFacingDocs(unittest.TestCase):
    def test_files_exist(self):
        names = {p.name for p in TEMPLATES.glob("*.md")}
        self.assertTrue({"code-reviewer.md", "test-writer.md", "fixer.md"} <= names, names)

    def test_no_task_path_instruction_breaks_on_a_migrated_board(self):
        for path in agent_facing():
            with self.subTest(path=str(path.relative_to(SRC))):
                self.assertEqual(unsafe_task_paths(path.read_text(encoding="utf-8")), [])

    def test_agents_md_reads_tasks_with_show(self):
        text = (SRC / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("python tasks.py show <id>", text)
        self.assertIn("python tasks.py board where", text)

    def test_agents_md_step7_explains_new_on_a_migrated_board(self):
        text = (SRC / "AGENTS.md").read_text(encoding="utf-8")
        step7 = next((b for b in blocks(text) if b.startswith("7. ")), None)
        self.assertIsNotNone(step7, "AGENTS.md has no step 7")
        self.assertIn("tasks.py new", step7)
        self.assertRegex(step7, MIGRATED)
        self.assertRegex(step7, r"`new` commits and pushes the task to `board` itself")
        # review CR-1: on a migrated board a task is created complete in one push, not new + a later edit;
        # board-docs-heredoc: via a heredoc, since a headless agent may not be allowed to write /tmp/<id>.md
        self.assertIn("python dashboard/taskedit.py <id> --create <<'EOF'", step7)
        self.assertNotIn("/tmp/", step7)

    def test_agents_md_step7_heredoc_is_a_valid_task(self):
        """The heredoc in step 7, as bash passes it on stdin, parses as front matter with title/deps/touches."""
        text = (SRC / "AGENTS.md").read_text(encoding="utf-8")
        m = re.search(r"--create <<'EOF'\n(.*?)\nEOF\n", text, re.S)  # EOF at column 0 ends the heredoc
        self.assertIsNotNone(m, "AGENTS.md has no taskedit --create heredoc")
        stdin = m.group(1) + "\n"  # verbatim, as bash passes it
        sys.path.insert(0, str(SRC / "dashboard"))
        try:
            from taskedit import split_front
        finally:
            sys.path.pop(0)
        fields, body = split_front(stdin)
        self.assertEqual([k for k, _ in fields], ["title", "deps", "touches"])
        self.assertIn("templates/kinds/<kind>.md", body)

    def test_agents_md_chores_point_to_step7_on_a_migrated_board(self):
        """`new --chore` on a migrated board pushes an empty, claimable chore: the Chores section says so."""
        text = (SRC / "AGENTS.md").read_text(encoding="utf-8")
        chores = text.split("## Chores", 1)[1].split("\n## ", 1)[0]
        self.assertRegex(chores, MIGRATED)
        self.assertIn("see step 7", chores)
        self.assertIn("kind: chore", chores)

    def test_agents_md_chores_bullets_that_file_tasks_name_the_migrated_board_route(self):
        """Review CR-1 (board-docs-heredoc): every Chores bullet that tells an agent to file a task with `new`
        (a bug a test reveals, an improvement seen on a required task) also names step 7's `taskedit.py --create`
        for a migrated board, where `new` pushes an empty, claimable skeleton."""
        text = (SRC / "AGENTS.md").read_text(encoding="utf-8")
        chores = text.split("## Chores", 1)[1].split("\n## ", 1)[0]
        bullets = ["- " + b for b in chores.split("\n- ")[1:]]
        filing = [b for b in bullets if re.search(r"\(`new[` ]", b)]
        self.assertEqual(len(filing), 2, bullets)  # the bug bullet and the "While on a required task" bullet
        for b in filing:
            self.assertIn("step 7's `taskedit.py --create` on a migrated board", " ".join(b.split()), b)

    def test_scratch_task_files_stay_out_of_the_working_tree(self):
        """Review CR-3: `show <id> > t.md` in the repo root can be committed by a later `git add -A`."""
        for name in ("AGENTS.md", "README.md", "SETUP.md"):
            with self.subTest(name=name):
                self.assertNotRegex((SRC / name).read_text(encoding="utf-8"), r"> t\.md|< t\.md")

    def test_setup_allow_list_permits_taskedit(self):
        """Review CR-2: agents are told to run dashboard/taskedit.py; SETUP's allow list must permit it."""
        setup = (SRC / "SETUP.md").read_text(encoding="utf-8")
        self.assertIn('"Bash(python dashboard/taskedit.py:*)"', setup)
        self.assertIn('"Bash(python3 dashboard/taskedit.py:*)"', setup)

    def test_sub_agent_templates_read_tasks_with_show(self):
        for path in sorted(TEMPLATES.glob("*.md")):
            with self.subTest(path=path.name):
                self.assertIn("`python tasks.py show <task-id>`", path.read_text(encoding="utf-8"))

    def test_installed_sub_agents_match_templates(self):
        tmpl = {p.name: p.read_bytes() for p in TEMPLATES.glob("*.md") if p.name not in RUNNER_ROLES}
        inst = {p.name: p.read_bytes() for p in INSTALLED.glob("*.md")}
        self.assertEqual(sorted(inst), sorted(tmpl))
        for name in tmpl:
            with self.subTest(name=name):
                self.assertTrue(inst[name] == tmpl[name], f".claude/agents/{name} differs from the template")

    def test_documented_commands_exist(self):
        """The docs send agents to `tasks.py show`, `tasks.py board init|where` and dashboard/taskedit.py."""
        src = (SRC / "tasks.py").read_text(encoding="utf-8")
        self.assertIn('add_parser("show"', src)
        self.assertRegex(src, r'add_parser\("board".*\n.*choices=\["init", "where"\]')
        self.assertTrue((SRC / "dashboard" / "taskedit.py").is_file())


class HumanDocs(unittest.TestCase):
    def test_readme_and_setup_document_board_init_and_where(self):
        for name in ("README.md", "SETUP.md"):
            with self.subTest(name=name):
                text = (SRC / name).read_text(encoding="utf-8")
                self.assertIn("tasks.py board init", text)
        readme = (SRC / "README.md").read_text(encoding="utf-8")
        self.assertIn("tasks.py board where", readme)
        section = readme.split("## The board on its own branch", 1)
        self.assertEqual(len(section), 2, "README has no 'The board on its own branch' section")
        section = section[1].split("\n## ", 1)[0]
        self.assertIn("When to migrate", section)
        # freeze comes before board init in the migration steps
        self.assertIn("tasks.py freeze", section)
        self.assertLess(section.index("tasks.py freeze"), section.index("python tasks.py board init`; it prints"))
        setup = (SRC / "SETUP.md").read_text(encoding="utf-8")
        self.assertIn("tasks.py board where", setup)
        self.assertIn("`freeze` first", setup)

    def test_readme_creates_tasks_on_a_migrated_board_with_a_heredoc(self):
        """board-docs-heredoc criterion 1: README's migrated-board paragraph shows the heredoc form of
        `taskedit.py --create`, and no longer the scratch-file form (`--create < /tmp/<id>.md`)."""
        readme = (SRC / "README.md").read_text(encoding="utf-8")
        section = readme.split("## The board on its own branch", 1)[1].split("\n## ", 1)[0]
        self.assertIn("python dashboard/taskedit.py <id> --create <<'EOF'", section)
        self.assertIn("AGENTS.md step 7", section)
        self.assertNotRegex(readme, r"--create\s*<\s*/tmp/")


if __name__ == "__main__":
    unittest.main()
