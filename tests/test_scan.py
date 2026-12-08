#!/usr/bin/env python3
"""Tests for scan.py (D26): a Trivy JSON report becomes inbox items, one per advisory and package, with
signature `<advisory>:<package>`, kind bug for HIGH/CRITICAL else chore, URGENT for critical; at most N new
items per run (the rest in the summary); re-running creates nothing new (dedup through `propose`).
Runs scan.py + tasks.py against a local bare remote in a temp dir (also with the board on its own branch).
Run: python3 tests/test_scan.py"""
import json, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True


def sh(cwd, *a, env=None, check=True):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


def vuln(adv, pkg, sev, ver="1.0.0", fixed="1.0.1", title=""):
    return {"VulnerabilityID": adv, "PkgName": pkg, "InstalledVersion": ver, "FixedVersion": fixed,
            "Severity": sev, "Title": title, "PrimaryURL": f"https://avd.aquasec.com/nvd/{adv.lower()}"}


REPORT = {"SchemaVersion": 2, "ArtifactName": ".", "Results": [
    {"Target": "package-lock.json", "Class": "lang-pkgs", "Type": "npm", "Vulnerabilities": [
        vuln("CVE-2021-23337", "lodash", "HIGH", "4.17.15", "4.17.21", "Command injection"),
        vuln("CVE-2020-8203", "lodash", "HIGH", "4.17.15", "4.17.19"),
        vuln("GHSA-35jh-r3h4-6jhm", "@babel/traverse", "CRITICAL", "7.20.0", "7.23.2"),
        vuln("CVE-2022-0001", "minimist", "MEDIUM"),
        vuln("CVE-2022-0002", "qs", "LOW")]},
    {"Target": "frontend/package-lock.json", "Class": "lang-pkgs", "Type": "npm", "Vulnerabilities": [
        vuln("CVE-2021-23337", "lodash", "CRITICAL", "4.17.10", "4.17.21")]},  # same advisory+package
    {"Target": "requirements.txt", "Class": "lang-pkgs", "Type": "pip"}]}  # clean: no Vulnerabilities


class Scan(unittest.TestCase):
    migrated = False

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        sh(self.tmp, "git", "init", "-q", "--bare", "-b", "main", "remote.git")
        sh(self.tmp, "git", "clone", "-q", "remote.git", "w")
        self.w = self.tmp / "w"
        sh(self.w, "git", "config", "user.email", "ci@t")
        sh(self.w, "git", "config", "user.name", "ci")
        for f in ("tasks.py", "board.py", "scan.py"):
            shutil.copy(SRC / f, self.w / f)
        shutil.copytree(SRC / "templates" / "kinds", self.w / "templates" / "kinds")
        (self.w / "tasks").mkdir()
        (self.w / "tasks" / "base.md").write_text("---\ntitle: Base\nstatus: todo\nowner:\ndeps: []\nprio: 2\n---\n")
        (self.w / ".gitignore").write_text("BOARD.md\nboard.html\ntrivy.json\n")
        sh(self.w, "git", "add", "-A")
        sh(self.w, "git", "commit", "-qm", "init")
        sh(self.w, "git", "push", "-q", "-u", "origin", "main")
        if self.migrated:
            self.tp("board", "init")
        self.report = self.w / "trivy.json"
        self.report.write_text(json.dumps(REPORT))

    def env(self, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("TASK_", "SCAN_"))}
        env.update(TASKS_ROOT=str(self.w), TASK_OWNER="ci")
        env.update(kw)
        return env

    def tp(self, *a, check=True, **kw):
        return sh(self.w, sys.executable, "tasks.py", *a, env=self.env(**kw), check=check)

    def scan(self, *a, check=True, **kw):
        return sh(self.w, sys.executable, "scan.py", "import", str(self.report), *a, env=self.env(**kw), check=check)

    def inbox(self):
        """{signature: (id, front matter dict)} of the inbox items on the remote board."""
        sh(self.w, "git", "fetch", "-q")
        ref = "origin/board" if self.migrated else "origin/main"
        names = sh(self.w, "git", "ls-tree", "--name-only", f"{ref}:tasks").stdout.split()
        out = {}
        for n in names:
            text = sh(self.w, "git", "show", f"{ref}:tasks/{n}").stdout
            meta = dict(re.findall(r"^(\w+): ?(.*)$", text.split("\n---\n")[0], re.M))
            if meta.get("status") == "inbox":
                out[meta.get("signature")] = (n[:-3], meta)
        return out

    def test_one_item_per_advisory_and_package(self):
        out = self.scan().stdout
        items = self.inbox()
        self.assertEqual(set(items), {"CVE-2021-23337:lodash", "CVE-2020-8203:lodash",
                                      "GHSA-35jh-r3h4-6jhm:@babel/traverse", "CVE-2022-0001:minimist",
                                      "CVE-2022-0002:qs"})  # the lodash advisory found twice: one item
        self.assertIn("5 findings", out)
        self.assertIn("proposed 5 new", out)
        _, lodash = items["CVE-2021-23337:lodash"]
        self.assertEqual(lodash["kind"], "bug")  # the most severe occurrence counts: CRITICAL
        self.assertTrue(lodash["title"].startswith("URGENT: Critical CVE-2021-23337 in lodash"))
        self.assertIn("4.17.15, 4.17.10", lodash["title"])
        self.assertIn("package-lock.json, frontend/package-lock.json", lodash["source"])
        self.assertIn("trivy CRITICAL", lodash["source"])

    def test_kind_and_urgent_by_severity(self):
        self.scan()
        items = self.inbox()
        expect = {"CVE-2020-8203:lodash": ("bug", False), "GHSA-35jh-r3h4-6jhm:@babel/traverse": ("bug", True),
                  "CVE-2022-0001:minimist": ("chore", False), "CVE-2022-0002:qs": ("chore", False)}
        for sig, (kind, urgent) in expect.items():
            tid, meta = items[sig]
            self.assertEqual(meta.get("kind"), kind, sig)
            self.assertEqual(meta["title"].startswith("URGENT:"), urgent, sig)
            self.assertRegex(tid, r"^[a-z0-9][a-z0-9-]*$")
        self.assertEqual(items["GHSA-35jh-r3h4-6jhm:@babel/traverse"][0], "sec-ghsa-35jh-r3h4-6jhm-babel-traverse")

    def test_cap_reports_the_rest(self):
        out = self.scan("--max", "2").stdout
        items = self.inbox()
        self.assertEqual(len(items), 2)
        # the most severe first: both criticals
        self.assertEqual(set(items), {"CVE-2021-23337:lodash", "GHSA-35jh-r3h4-6jhm:@babel/traverse"})
        self.assertIn("3 over the cap", out)
        for sig in ("CVE-2020-8203:lodash", "CVE-2022-0001:minimist", "CVE-2022-0002:qs"):
            self.assertIn(sig, out.split("Over the cap")[1])
        # next run: the known ones don't count, two more new ones
        out = self.scan("--max", "2").stdout
        self.assertEqual(len(self.inbox()), 4)
        self.assertIn("proposed 2 new", out)
        self.assertIn("2 already on the board", out)
        self.assertIn("1 over the cap", out)

    def test_cap_project_setting(self):
        out = self.scan(SCAN_MAX_NEW="1").stdout
        self.assertEqual(len(self.inbox()), 1)
        self.assertIn("(cap 1)", out)
        r = self.scan(SCAN_MAX_NEW="many", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("bad cap", r.stderr)

    def test_default_cap_is_10(self):
        many = {"Results": [{"Target": "go.sum", "Vulnerabilities": [
            vuln(f"CVE-2024-{i:04d}", "golang.org/x/net", "LOW") for i in range(12)]}]}
        self.report.write_text(json.dumps(many))
        out = self.scan().stdout
        self.assertEqual(len(self.inbox()), 10)
        self.assertIn("2 over the cap", out)

    def test_rerun_creates_nothing_new(self):
        self.scan()
        before = self.inbox()
        out = self.scan().stdout
        after = self.inbox()
        self.assertEqual(set(before), set(after))
        self.assertEqual({s: v[0] for s, v in before.items()}, {s: v[0] for s, v in after.items()})
        self.assertIn("proposed 0 new", out)
        self.assertIn("5 already on the board", out)
        self.assertEqual(after["CVE-2022-0002:qs"][1]["occurrences"], "2")  # dedup counted it

    def test_closed_item_stays_closed(self):
        self.scan("--max", "1")
        (tid, _), = self.inbox().values()
        self.tp("close", tid, "--reason", "not exploitable here", TASK_OWNER="human")
        out = self.scan("--max", "0").stdout
        self.assertIn("1 already on the board", out)
        self.assertEqual(self.inbox(), {})

    def test_dry_run_changes_nothing(self):
        out = self.scan("--dry-run", "--max", "3").stdout
        self.assertEqual(self.inbox(), {})
        self.assertIn("would propose 3 new", out)
        self.assertIn("2 over the cap", out)

    def test_empty_and_bad_reports(self):
        self.report.write_text(json.dumps({"SchemaVersion": 2, "Results": []}))
        self.assertIn("no findings", self.scan().stdout)
        self.report.write_text("{oops")
        r = self.scan(check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not JSON", r.stderr)
        self.report.write_text(json.dumps({"foo": 1}))
        r = self.scan(check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not a Trivy JSON report", r.stderr)
        self.assertEqual(self.inbox(), {})

    def test_old_trivy_format(self):
        self.report.write_text(json.dumps(REPORT["Results"]))  # schema 1: a bare list of results
        self.scan()
        self.assertEqual(len(self.inbox()), 5)


class ScanMigrated(Scan):
    migrated = True


class Unit(unittest.TestCase):
    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("scan", SRC / "scan.py")
        self.s = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.s)

    def test_long_ids_stay_valid_and_unique(self):
        F = self.s.Finding
        a = F("GHSA-aaaa-bbbb-cccc", "github.com/some-org/some-very-long-module-name/v2/subpackage/one")
        b = F("GHSA-aaaa-bbbb-cccc", "github.com/some-org/some-very-long-module-name/v2/subpackage/two")
        ia, ib = self.s.item_id(a), self.s.item_id(b)
        self.assertNotEqual(ia, ib)
        for i in (ia, ib):
            self.assertLessEqual(len(i), self.s.ID_MAX)
            self.assertRegex(i, r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")

    def test_unknown_severity(self):
        fs = self.s.parse_trivy({"Results": [{"Vulnerabilities": [
            {"VulnerabilityID": "X-1", "PkgName": "p", "Severity": "weird"},
            {"VulnerabilityID": "", "PkgName": "p"}]}]})  # no advisory id: skipped
        self.assertEqual(len(fs), 1)
        self.assertEqual((fs[0].severity, fs[0].kind, fs[0].urgent), ("UNKNOWN", "chore", False))


if __name__ == "__main__":
    unittest.main()
