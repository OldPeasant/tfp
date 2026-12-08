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

    # --- edge and error cases (test-writer) ---

    def test_similar_package_names_get_separate_items(self):
        # npm has both @babel/traverse and babel-traverse and one advisory covers both: two signatures,
        # so two inbox items (one per advisory and package), not one item plus a failure.
        self.report.write_text(json.dumps({"Results": [{"Target": "package-lock.json", "Vulnerabilities": [
            vuln("CVE-2023-45133", "@babel/traverse", "CRITICAL"),
            vuln("CVE-2023-45133", "babel-traverse", "CRITICAL")]}]}))
        r = self.scan(check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(set(self.inbox()), {"CVE-2023-45133:@babel/traverse", "CVE-2023-45133:babel-traverse"})

    def test_finding_back_after_dedup_window_is_proposed_again(self):
        # an item closed longer ago than TASK_DEDUP_DAYS is no dedup match any more (tasks.py: "it is
        # new"): the finding coming back must give a new inbox item, not fail on every run.
        self.report.write_text(json.dumps({"Results": [{"Target": "go.sum", "Vulnerabilities": [
            vuln("CVE-2024-1111", "golang.org/x/text", "LOW")]}]}))
        self.scan()
        (tid, _), = self.inbox().values()
        self.tp("close", tid, "--reason", "fixed", TASK_OWNER="human")
        r = self.scan(check=False, TASK_DEDUP_DAYS="-1")  # negative window: every close is "long ago"
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CVE-2024-1111:golang.org/x/text", self.inbox())

    def test_id_taken_by_an_unrelated_item_gets_another_id(self):
        # another item already uses the id scan.py derives: the finding gets the id + a signature hash
        self.report.write_text(json.dumps({"Results": [{"Vulnerabilities": [vuln("CVE-2024-2222", "qs", "LOW")]}]}))
        self.tp("propose", "sec-cve-2024-2222-qs", "Unrelated item with the same id")
        self.scan()
        tid, _ = self.inbox()["CVE-2024-2222:qs"]
        self.assertRegex(tid, r"^sec-cve-2024-2222-qs-[0-9a-f]{8}$")

    def test_failed_propose_is_reported_and_exits_nonzero(self):
        # propose refuses the finding (a signature can't contain ','): the summary lists it as FAILED
        self.report.write_text(json.dumps({"Results": [{"Vulnerabilities": [vuln("CVE-2024-2222", "q,s", "LOW")]}]}))
        r = self.scan(check=False)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("1 failed", r.stdout)
        failed = r.stdout.split("FAILED:")[1]
        self.assertIn("CVE-2024-2222:q,s", failed)
        self.assertIn("signature", failed)

    def test_dry_run_does_not_pull(self):
        # --dry-run reads the board as it is in this checkout: it doesn't catch up with the remote
        other = self.tmp / "other"
        sh(self.tmp, "git", "clone", "-q", "remote.git", str(other))
        (other / "extra.txt").write_text("x")
        sh(other, "git", "add", "extra.txt")
        sh(other, "git", "-c", "user.name=o", "-c", "user.email=o@t", "commit", "-qm", "other")
        sh(other, "git", "push", "-q", "origin", "main")
        head = sh(self.w, "git", "rev-parse", "HEAD").stdout
        self.assertIn("would propose 5 new", self.scan("--dry-run").stdout)
        self.assertEqual(sh(self.w, "git", "rev-parse", "HEAD").stdout, head)
        self.assertFalse((self.w / "extra.txt").exists())

    def test_missing_report_file(self):
        self.report.unlink()
        r = self.scan(check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot read", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_report_not_utf8_is_a_clean_error(self):
        # e.g. PowerShell `trivy ... > trivy.json` writes UTF-16: an error message, not a traceback
        self.report.write_bytes(json.dumps(REPORT).encode("utf-16"))
        r = self.scan(check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("not UTF-8", r.stderr)
        self.assertEqual(self.inbox(), {})

    def test_malformed_vulnerability_entries_do_not_crash(self):
        # wrong shapes inside Results: an error message or skipped entries, never a traceback
        for bad in ({"Results": [{"Vulnerabilities": ["CVE-1"]}]},
                    {"Results": [{"Vulnerabilities": {"VulnerabilityID": "CVE-1", "PkgName": "p"}}]},
                    {"Results": [{"Vulnerabilities": [None]}]}):
            self.report.write_text(json.dumps(bad))
            r = self.scan(check=False)
            self.assertNotIn("Traceback", r.stderr, bad)
        self.assertEqual(self.inbox(), {})

    def test_report_not_an_object_or_list(self):
        for bad in ("42", "null", '"text"', '{"Results": {"a": 1}}'):
            self.report.write_text(bad)
            r = self.scan(check=False)
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("not a Trivy JSON report", r.stderr, bad)

    def test_bad_cap_values(self):
        for bad in ("-1", "1.5", "ten"):
            r = self.scan("--max", bad, check=False)
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("bad cap", r.stderr, bad)
        r = self.scan(check=False, SCAN_MAX_NEW="-3")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("bad cap", r.stderr)
        self.assertEqual(self.inbox(), {})

    def test_max_overrides_project_setting(self):
        out = self.scan("--max", "3", SCAN_MAX_NEW="1").stdout
        self.assertEqual(len(self.inbox()), 3)
        self.assertIn("(cap 3)", out)

    def test_blank_project_setting_means_default(self):
        self.assertIn("(cap 10)", self.scan(SCAN_MAX_NEW="  ").stdout)

    def test_cap_zero_proposes_nothing_and_lists_all(self):
        out = self.scan("--max", "0").stdout
        self.assertEqual(self.inbox(), {})
        self.assertIn("proposed 0 new", out)
        self.assertIn("5 over the cap", out)

    def test_dry_run_with_known_items_records_nothing(self):
        self.scan("--max", "1")
        before = self.inbox()
        out = self.scan("--dry-run").stdout
        after = self.inbox()
        self.assertEqual(set(after), set(before))
        (sig, (_, meta)), = before.items()
        self.assertEqual(after[sig][1].get("occurrences"), meta.get("occurrences"))  # no occurrence added
        self.assertIn("would propose 4 new", out)
        self.assertIn("1 already on the board", out)
        self.assertIn("Would propose:", out)


class ScanMigrated(Scan):
    migrated = True


class CiSnippets(unittest.TestCase):
    """The CI snippets are thin (they call the commands only); the GitLab one skips the job's own commits.
    Static checks only: no CI runner here."""

    def read(self, name):
        return (SRC / "templates" / "ci" / name).read_text()

    def test_snippets_run_scan_and_import_only(self):
        for name in ("github-scan.yml", "gitlab-scan.yml"):
            text = self.read(name)
            self.assertIn("python3 scan.py import trivy.json", text, name)
            self.assertRegex(text, r"(?m)^\s+SCAN_MAX_NEW: \"10\"", name)  # the project setting, in the job env
            self.assertRegex(text, r"trivy|trivy-action", name)
            self.assertNotIn("tasks.py propose", text, name)  # thin: scan.py does the work
            self.assertNotIn("\t", text, name)  # YAML: no tabs

    def test_gitlab_rule_skips_own_commits_only(self):
        text = self.read("gitlab-scan.yml")
        rule = re.search(r"\$CI_COMMIT_AUTHOR =~ /(.+)/\s*\n\s*when: never", text)
        self.assertIsNotNone(rule, "never-rule for the job's own commits")
        name = re.search(r'user\.name "([^"]+)"', text).group(1)
        pattern = re.compile(rule.group(1))
        # GitLab's CI_COMMIT_AUTHOR is "Name <email>"
        self.assertTrue(pattern.search(f"{name} <{name}@gitlab.example.test>"))
        for human in ("Erika Example <erika@example.test>", "dependency-scanner <x@example.test>",
                      "Bot dependency-scan <x@example.test>"):
            self.assertFalse(pattern.search(human), human)
        # only push pipelines are skipped: schedules and manual runs must still scan even when main's
        # newest commit is the scan's own (otherwise the scheduled scan silently never runs)
        line = text[text.rindex("\n", 0, rule.start()) + 1:rule.end()]
        self.assertRegex(line, r'-\s*if:\s*\$CI_PIPELINE_SOURCE\s*==\s*"push"\s*&&\s*\$CI_COMMIT_AUTHOR', line)
        for src in ("schedule", "web", "api", "trigger"):
            self.assertNotIn(f'"{src}"', line, src)
        self.assertEqual(text.count("when: never"), 1, "exactly one never-rule")
        # the never-rule must come before the rule that runs the job
        self.assertLess(text.index("when: never"), text.index("$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH"))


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

    def test_free_id_avoids_taken_ids(self):
        F = self.s.Finding
        f = F("CVE-1", "p")
        self.assertEqual(self.s.free_id(f, set()), "sec-cve-1-p")
        a = self.s.free_id(f, {"sec-cve-1-p"})
        self.assertRegex(a, r"^sec-cve-1-p-[0-9a-f]{8}$")
        b = self.s.free_id(f, {"sec-cve-1-p", a})
        self.assertEqual(b, a + "-2")
        self.assertEqual(self.s.free_id(f, {"sec-cve-1-p", a, b}), a + "-3")
        long = F("CVE-1", "p" * 100)
        taken = {self.s.item_id(long)}
        for _ in range(3):
            i = self.s.free_id(long, taken)
            self.assertNotIn(i, taken)
            self.assertLessEqual(len(i), self.s.ID_MAX)
            self.assertRegex(i, r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")
            taken.add(i)

    def test_unknown_severity(self):
        fs = self.s.parse_trivy({"Results": [{"Vulnerabilities": [
            {"VulnerabilityID": "X-1", "PkgName": "p", "Severity": "weird"},
            {"VulnerabilityID": "", "PkgName": "p"}]}]})  # no advisory id: skipped
        self.assertEqual(len(fs), 1)
        self.assertEqual((fs[0].severity, fs[0].kind, fs[0].urgent), ("UNKNOWN", "chore", False))

    # --- added by test-writer ---

    def test_merge_keeps_most_severe_in_any_order(self):
        F = self.s.Finding
        for order in (("CRITICAL", "LOW"), ("LOW", "CRITICAL")):
            fs = self.s.merge_findings([F("CVE-1", "p", order[0], ["1.0"], "", "", "", ["a.lock"]),
                                        F("CVE-1", "p", order[1], ["1.0", "2.0"], "2.1", "T", "u", ["a.lock", "b.lock"])])
            self.assertEqual(len(fs), 1)
            f = fs[0]
            self.assertEqual(f.severity, "CRITICAL", order)
            self.assertEqual(f.installed, ["1.0", "2.0"])
            self.assertEqual(f.targets, ["a.lock", "b.lock"])
            self.assertEqual((f.fixed, f.title, f.url), ("2.1", "T", "u"))

    def test_merge_sorts_most_severe_first_then_by_id(self):
        F = self.s.Finding
        fs = self.s.merge_findings([F("CVE-3", "a", "LOW"), F("CVE-2", "b", "UNKNOWN"), F("CVE-9", "a", "CRITICAL"),
                                    F("CVE-1", "z", "MEDIUM"), F("CVE-1", "a", "MEDIUM"), F("CVE-5", "a", "HIGH")])
        self.assertEqual([f.signature for f in fs],
                         ["CVE-9:a", "CVE-5:a", "CVE-1:a", "CVE-1:z", "CVE-3:a", "CVE-2:b"])

    def test_severity_is_case_and_space_insensitive(self):
        self.assertEqual(self.s.norm_severity(" critical "), "CRITICAL")
        self.assertEqual(self.s.norm_severity("High"), "HIGH")
        self.assertEqual(self.s.norm_severity(None), "UNKNOWN")
        F = self.s.Finding
        self.assertEqual([(F("X", "p", s).kind, F("X", "p", s).urgent) for s in self.s.SEVERITIES],
                         [("bug", True), ("bug", False), ("chore", False), ("chore", False), ("chore", False)])

    def test_parse_trivy_skips_non_dict_results_and_missing_fields(self):
        fs = self.s.parse_trivy([None, "x", {"Target": "a.lock"}, {"Vulnerabilities": [
            {"VulnerabilityID": "CVE-1", "PkgName": "  p \n"},  # no versions, severity, target
            {"VulnerabilityID": "CVE-2"}]}])  # no package: skipped
        self.assertEqual(len(fs), 1)
        f = fs[0]
        self.assertEqual((f.advisory, f.package, f.severity, f.installed, f.targets, f.fixed),
                         ("CVE-1", "p", "UNKNOWN", [], [], ""))

    def test_parse_trivy_rejects_non_report(self):
        for bad in ({}, {"Results": None}, {"Results": {}}, 5, "x", None):
            with self.assertRaises(ValueError):
                self.s.parse_trivy(bad)

    def test_item_id_short_and_exactly_at_limit(self):
        F = self.s.Finding
        self.assertEqual(self.s.item_id(F("CVE-2021-23337", "lodash")), "sec-cve-2021-23337-lodash")
        self.assertEqual(self.s.item_id(F("GHSA-x", "--@@Weird__Pkg..")), "sec-ghsa-x-weird-pkg")
        exact = F("CVE-1", "p" * (self.s.ID_MAX - len("sec-cve-1-")))
        self.assertEqual(self.s.item_id(exact), "sec-cve-1-" + exact.package)  # at the limit: not cut
        over = F("CVE-1", "p" * (self.s.ID_MAX - len("sec-cve-1-") + 1))
        self.assertEqual(len(self.s.item_id(over)), self.s.ID_MAX)
        self.assertRegex(self.s.item_id(over), r"-[0-9a-f]{8}$")

    def test_long_id_cut_at_a_dash_stays_valid(self):
        F = self.s.Finding
        f = F("CVE-1", "a" * 40 + "-" + "b" * 30)  # the cut lands just after the dash
        i = self.s.item_id(f)
        self.assertLessEqual(len(i), self.s.ID_MAX)
        self.assertRegex(i, r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_title_urgent_and_truncated(self):
        F = self.s.Finding
        t = self.s.item_title(F("CVE-1", "p", "CRITICAL", ["1.0", "1.1"], "1.2", "Bad thing"))
        self.assertEqual(t, "URGENT: Critical CVE-1 in p 1.0, 1.1 (fixed in 1.2): Bad thing")
        self.assertEqual(self.s.item_title(F("CVE-1", "p", "LOW")), "Low CVE-1 in p")
        long = self.s.item_title(F("CVE-1", "p", "HIGH", title="x" * 300))
        self.assertEqual(len(long), 150)
        self.assertTrue(long.endswith("..."))
        self.assertTrue(self.s.item_title(F("CVE-1", "p", "CRITICAL", title="x" * 300)).startswith("URGENT: "))

    def test_source_line(self):
        F = self.s.Finding
        self.assertEqual(self.s.item_source("trivy", F("CVE-1", "p", "HIGH", url="https://e.test/1", targets=["a", "b"])),
                         "trivy HIGH in a, b https://e.test/1")
        self.assertEqual(self.s.item_source("trivy", F("CVE-1", "p")), "trivy UNKNOWN")

    def test_max_new(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {"SCAN_MAX_NEW": "7"}):
            self.assertEqual(self.s.max_new(None), 7)
            self.assertEqual(self.s.max_new("2"), 2)
            self.assertEqual(self.s.max_new("0"), 0)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.s.max_new(None), 10)
        for bad in ("-1", "x", "2.0"):
            with self.assertRaises(SystemExit):
                self.s.max_new(bad)


if __name__ == "__main__":
    unittest.main()
