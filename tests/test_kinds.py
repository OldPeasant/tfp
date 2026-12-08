#!/usr/bin/env python3
"""Tests for work item kinds (`kind:` front matter, D29): `new --kind` (and its alias `--chore`), refusing
unknown kinds, a missing kind meaning `feature`, the per-kind templates, and the kind shown and filtered in
`list`, `status`, `graph` (BOARD.md, board.html) and the dashboard snapshot.
Runs tasks.py against a local bare remote in a temp dir.
Run: python3 tests/test_kinds.py"""
import os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True


def sh(cwd, *a, env=None, check=True):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


class Kinds(unittest.TestCase):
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
        shutil.copytree(SRC / "templates" / "kinds", self.w / "templates" / "kinds")

    def env(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("TASK_")}
        env.update(TASKS_ROOT=str(self.w), TASK_OWNER="x/agent-1")
        return env

    def tp(self, *a, check=True):
        return sh(self.w, sys.executable, "tasks.py", *a, env=self.env(), check=check)

    def task(self, tid):
        return (self.w / "tasks" / f"{tid}.md").read_text()

    def publish(self):
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-q", "-u", "origin", "main")

    # --- new ---
    def test_new_writes_kind_and_its_template(self):
        self.tp("new", "inv", "Why slow", "--kind", "investigation")
        text = self.task("inv")
        self.assertIn("\nkind: investigation\n", text)
        self.assertIn("Written finding", text)
        self.assertIn("evidence", text)
        self.tp("new", "inc", "Outage", "--kind", "incident")
        self.assertIn("Follow-up items filed", self.task("inc"))

    def test_every_kind_has_a_template_with_criteria(self):
        for kind in ("feature", "bug", "chore", "infra", "incident", "proposal", "investigation"):
            body = (SRC / "templates" / "kinds" / f"{kind}.md").read_text()
            self.assertIn("## Acceptance criteria\n- [ ] ", body, kind)
            self.tp("new", f"t-{kind}", kind.title(), "--kind", kind)
            if kind != "feature":
                self.assertIn(f"\nkind: {kind}\n", self.task(f"t-{kind}"))
            self.assertTrue(self.task(f"t-{kind}").endswith(body), kind)

    def test_living_spec_criteria_and_adr_template(self):
        """p1-living-spec: feature/bug/infra items ask for SPEC.md / ADR; a proposal drafts an ADR."""
        crit = "- [ ] SPEC.md / ADR updated (`docs/adr/`), or not affected (say why in Notes).\n"
        for kind in ("feature", "bug", "infra"):
            self.tp("new", f"s-{kind}", kind.title(), "--kind", kind)
            self.assertIn(crit, self.task(f"s-{kind}").split("## Acceptance criteria\n", 1)[1], kind)
        for kind in ("chore", "incident", "investigation"):
            self.assertNotIn("SPEC.md / ADR", (SRC / "templates" / "kinds" / f"{kind}.md").read_text(), kind)
        self.tp("new", "s-prop", "Prop", "--kind", "proposal")
        prop = self.task("s-prop")
        self.assertIn("ADR draft `docs/adr/NNNN-<title>.md`", prop)
        self.assertIn("`Status: proposed`", prop)
        self.assertIn("`Status: accepted`", prop)
        adr = SRC / "templates" / "adr"
        tmpl = (adr / "0000-template.md").read_text()
        self.assertIn("- Status: proposed", tmpl)
        for section in ("## Context", "## Options", "## Decision", "## Consequences"):
            self.assertIn(section, tmpl)
        readme = (adr / "README.md").read_text()
        for status in ("`proposed`", "`accepted`", "`rejected`", "`superseded by NNNN`"):
            self.assertIn(status, readme)
        self.assertIn("## Living spec and ADRs", (SRC / "AGENTS.md").read_text())

    def test_default_kind_is_feature(self):
        self.tp("new", "f", "Feature")
        self.assertNotIn("kind:", self.task("f"))  # no kind: is a feature, as in files written before kinds
        self.assertIn("Tests cover the new behaviour", self.task("f"))  # the feature template
        self.tp("new", "f2", "Feature", "--kind", "feature")
        self.assertNotIn("kind:", self.task("f2"))
        self.assertIn("feature", self.tp("list", "--kind", "feature").stdout)

    def test_chore_flag_is_an_alias(self):
        self.tp("new", "c", "Chore", "--chore")
        self.assertIn("\nkind: chore\n", self.task("c"))
        self.tp("new", "c2", "Chore", "--chore", "--kind", "chore")
        self.assertIn("\nkind: chore\n", self.task("c2"))
        p = self.tp("new", "c3", "Chore", "--chore", "--kind", "bug", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((self.w / "tasks" / "c3.md").exists())

    def test_unknown_kind_refused(self):
        p = self.tp("new", "x", "X", "--kind", "release", check=False)  # release comes in phase 3 (D29)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("unknown kind 'release'", p.stderr)
        self.assertFalse((self.w / "tasks" / "x.md").exists())
        for cmd in ("list", "status", "graph"):
            p = self.tp(cmd, "--kind", "nope", check=False)
            self.assertNotEqual(p.returncode, 0, cmd)
            self.assertIn("unknown kind", p.stderr, cmd)

    def test_unknown_kind_in_a_file_is_a_problem(self):
        self.tp("new", "a", "A", "--kind", "bug")
        p = self.w / "tasks" / "a.md"
        p.write_text(p.read_text().replace("kind: bug", "kind: epic"))
        r = self.tp("check", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown kind 'epic'", r.stdout)

    def test_missing_kind_means_feature(self):
        (self.w / "tasks").mkdir()
        (self.w / "tasks" / "old.md").write_text("---\ntitle: Old\nstatus: todo\nowner:\ndeps: []\nprio: 2\n---\n")
        self.assertEqual(self.tp("check").stdout.strip(), "ok")
        self.assertIn("feature", self.tp("list", "--kind", "feature").stdout)
        out = sh(self.w, sys.executable, "-c", "import tasks; print(tasks.load()['old']['kind'])", env=self.env()).stdout
        self.assertEqual(out.strip(), "feature")

    def test_template_fallback_without_templates(self):
        shutil.rmtree(self.w / "templates")
        self.tp("new", "b", "Bug", "--kind", "bug")
        self.assertIn("## Acceptance criteria\n- [ ] \n", self.task("b"))
        self.assertIn("\nkind: bug\n", self.task("b"))

    def test_project_template_overrides(self):
        (self.w / "templates" / "kinds" / "bug.md").write_text("## Goal\n\n## Acceptance criteria\n- [ ] project rule\n")
        self.tp("new", "b", "Bug", "--kind", "bug")
        self.assertIn("- [ ] project rule", self.task("b"))

    # --- display and filters ---
    def board(self):
        self.tp("new", "f1", "Feature one")
        self.tp("new", "b1", "Bug one", "--kind", "bug")
        self.tp("new", "i1", "Incident one", "--kind", "incident", "--deps", "f1")
        self.tp("new", "c1", "Chore one", "--chore")
        self.publish()

    def test_list_shows_and_filters_kind(self):
        self.board()
        out = self.tp("list").stdout
        self.assertIn("KIND", out.splitlines()[0])
        self.assertRegex(out, r"(?m)^b1\s+todo\s+.*\sbug\s+Bug one$")
        self.assertRegex(out, r"(?m)^f1\s+todo\s+.*\sfeature\s+Feature one$")
        out = self.tp("list", "--kind", "bug").stdout
        ids = [ln.split()[0] for ln in out.splitlines()[1:] if ln.strip() and not ln.startswith(("required", "ID", "Chores"))]
        self.assertEqual(ids, ["b1"])
        out = self.tp("list", "--kind", "chore").stdout
        self.assertIn("c1", out)
        self.assertNotIn("f1", out)

    def test_status_shows_and_filters_kind(self):
        self.board()
        out = self.tp("status").stdout
        self.assertIn("b1 (bug)", out)
        self.assertIn("i1 (incident)", out)
        out = self.tp("status", "--kind", "incident").stdout
        self.assertIn("i1 (incident)", out)
        self.assertNotIn("b1", out)
        self.assertNotIn("c1", out)

    def test_graph_shows_and_filters_kind(self):
        self.board()
        self.tp("graph")
        md = (self.w / "BOARD.md").read_text()
        self.assertIn("| Task | Status | Owner | Unblocks | Difficulty | Ready | Kind |", md)
        self.assertIn("| b1 | todo |  | 0 | 2 | yes | bug |", md)
        self.assertIn("| f1 | todo |  | 1 | 2 | yes | feature |", md)
        self.assertIn('["[incident] Incident one"]', md)  # the graph labels non-feature kinds
        html = (self.w / "board.html").read_text()
        self.assertIn('class="kind k-incident"', html)
        self.tp("graph", "--kind", "bug")
        md = (self.w / "BOARD.md").read_text()
        self.assertIn("# Task board (bug only)", md)
        self.assertIn("| b1 | todo |  | 0 | 2 | yes | bug |", md)
        self.assertNotIn("| f1 |", md)
        self.assertNotIn("i1", md)

    def test_split_keeps_kind(self):
        self.board()
        self.tp("claim", "b1")
        (self.w / "split.md").write_text("## b1-a: Part A\n- [ ] a\n## b1-b: Part B\n- [ ] b\n")
        self.tp("split", "b1", "--from", "split.md")
        sh(self.w, "git", "pull", "-q", "--rebase")
        self.assertIn("\nkind: bug\n", self.task("b1-a"))

    # --- edge cases ---
    def test_kind_value_is_trimmed_and_case_sensitive(self):
        self.tp("new", "b", "Bug", "--kind", " bug ")
        self.assertIn("\nkind: bug\n", self.task("b"))
        self.tp("new", "c", "Chore", "--chore", "--kind", " chore ")
        self.assertIn("\nkind: chore\n", self.task("c"))
        p = self.tp("new", "B", "Bug", "--kind", "Bug", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("unknown kind 'Bug'", p.stderr)
        self.assertFalse((self.w / "tasks" / "B.md").exists())

    def test_refusal_messages_name_the_valid_kinds(self):
        p = self.tp("new", "x", "X", "--kind", "epic", check=False)
        self.assertIn("feature, bug, chore, infra, incident, proposal, investigation", p.stderr)
        p = self.tp("new", "y", "Y", "--chore", "--kind", "bug", check=False)
        self.assertIn("--chore means --kind chore", p.stderr)

    def test_empty_kind_line_means_feature(self):
        (self.w / "tasks").mkdir()
        (self.w / "tasks" / "e.md").write_text("---\ntitle: E\nstatus: todo\nowner:\ndeps: []\nkind:\nprio: 2\n---\n")
        self.assertEqual(self.tp("check").stdout.strip(), "ok")
        self.assertRegex(self.tp("list", "--kind", "feature").stdout, r"(?m)^e\s+.*\sfeature\s+E$")

    def test_every_kind_passes_check(self):
        for kind in ("feature", "bug", "chore", "infra", "incident", "proposal", "investigation"):
            self.tp("new", f"t-{kind}", kind.title(), "--kind", kind)
        self.assertEqual(self.tp("check").stdout.strip(), "ok")

    def test_templates_next_to_tasks_py_when_project_has_none(self):
        """The project (TASKS_ROOT) has no templates/kinds: new falls back to the ones next to tasks.py."""
        tool = self.tmp / "tool"
        tool.mkdir()
        for f in ("tasks.py", "board.py"):
            shutil.move(str(self.w / f), tool / f)
        shutil.move(str(self.w / "templates"), tool / "templates")
        sh(self.w, sys.executable, str(tool / "tasks.py"), "new", "inv", "Why", "--kind", "investigation", env=self.env())
        self.assertIn("Written finding", self.task("inv"))
        # the project's own template wins over the one next to tasks.py
        (self.w / "templates" / "kinds").mkdir(parents=True)
        (self.w / "templates" / "kinds" / "investigation.md").write_text("## Goal\nproject investigation")  # no final newline
        sh(self.w, sys.executable, str(tool / "tasks.py"), "new", "inv2", "Why", "--kind", "investigation", env=self.env())
        self.assertTrue(self.task("inv2").endswith("---\n## Goal\nproject investigation\n"))
        # a kind missing from the project falls through to the one next to tasks.py, not the empty skeleton
        sh(self.w, sys.executable, str(tool / "tasks.py"), "new", "inc", "Down", "--kind", "incident", env=self.env())
        self.assertIn("Follow-up items filed", self.task("inc"))

    def test_list_kind_combines_with_status_and_hides_empty_chores(self):
        self.board()
        self.tp("claim", "b1")
        out = self.tp("list", "--kind", "bug", "--status", "todo").stdout
        self.assertNotRegex(out, r"(?m)^b1\s")
        out = self.tp("list", "--kind", "bug", "--status", "in_progress").stdout
        self.assertRegex(out, r"(?m)^b1\s+in_progress\s")
        self.assertNotIn("Chores", self.tp("list", "--kind", "bug").stdout)
        out = self.tp("list", "--kind", "chore").stdout
        self.assertNotRegex(out, r"(?m)^(f1|b1|i1)\s")
        self.assertIn("required done:", out)  # progress still counts the whole board

    def test_status_kind_header_and_chore_has_no_kind_suffix(self):
        self.board()
        out = self.tp("status").stdout
        self.assertNotIn("c1 (chore)", out)  # chores have their own section
        self.assertNotIn("f1 (feature)", out)
        self.assertNotIn("kind ", out.splitlines()[0])
        out = self.tp("status", "--kind", "bug").stdout
        self.assertEqual(out.splitlines()[0], "kind bug: 1 of 4 tasks")
        self.assertIn("required done:", out)
        out = self.tp("status", "--kind", "chore").stdout
        self.assertIn("c1", out)
        self.assertNotIn("b1", out)

    def test_graph_kind_filter_drops_edges_to_hidden_tasks_but_not_board_html(self):
        self.board()
        self.tp("graph")
        self.assertIn("f1 --> i1", (self.w / "BOARD.md").read_text())
        self.tp("graph", "--kind", "incident")
        md = (self.w / "BOARD.md").read_text()
        self.assertIn("i1[", md)
        self.assertNotIn("f1", md)  # neither node nor edge of the hidden feature
        html = (self.w / "board.html").read_text()
        for tid in ("f1", "b1", "i1", "c1"):  # board.html always shows the whole board
            self.assertIn(f"<b>{tid}</b>", html, tid)
        self.assertIn('<span class="kind k-bug">bug</span>', html)
        self.assertNotIn('k-feature', html)
        self.assertNotIn('k-chore', html)

    def test_board_html_escapes_unknown_kind(self):
        (self.w / "tasks").mkdir()
        (self.w / "tasks" / "x.md").write_text(
            '---\ntitle: X\nstatus: todo\nowner:\ndeps: []\nkind: a"><script>alert(1)</script>\nprio: 2\n---\n')
        self.publish()
        self.tp("graph")
        html = (self.w / "board.html").read_text()
        self.assertNotIn("<script>alert(1)", html)
        self.assertIn("&lt;script&gt;", html)

    def test_split_of_feature_writes_no_kind_and_chore_stays_chore(self):
        self.board()
        self.tp("claim", "f1")
        (self.w / "split.md").write_text("## f1-a: Part A\n- [ ] a\n## f1-b: Part B\n- [ ] b\n")
        self.tp("split", "f1", "--from", "split.md")
        sh(self.w, "git", "pull", "-q", "--rebase")
        self.assertNotIn("kind:", self.task("f1-a"))
        self.tp("claim", "c1", "--force")  # a chore is not offered while required work is ready
        (self.w / "split2.md").write_text("## c1-a: Part A\n- [ ] a\n## c1-b: Part B\n- [ ] b\n")
        self.tp("split", "c1", "--from", "split2.md")
        sh(self.w, "git", "pull", "-q", "--rebase")
        self.assertIn("\nkind: chore\n", self.task("c1-a"))

    def test_board_reader_has_kind(self):
        """board.tasks_at is what the dashboard server's snapshot sends to the app (its `kind` field)."""
        self.board()
        out = sh(self.w, sys.executable, "-c",
                 "import tasks, board; ts = board.tasks_at(tasks, 'HEAD'); print(ts['b1']['kind'], ts['f1']['kind'])",
                 env=self.env()).stdout.split()
        self.assertEqual(out, ["bug", "feature"])


if __name__ == "__main__":
    unittest.main()
