#!/usr/bin/env python3
"""Fast unit tests of the test bed harness (testbed/bin/testbed): port scheme against
testbed/environments.md section 2 and observability/prometheus.yml, version validation, clean
checkouts, FAULT_* pass-through, the load mix and `load` against a local stub server, `status`,
`down`/leftovers with a fake `docker`, CLI errors, port bindings of the shared stack and the sh
wrappers. No Docker, k3d or network access needed. Run: python3 tests/test_testbed_harness.py"""
import contextlib, io, itertools, json, os, random, re, shutil, socket, subprocess, sys, tarfile, tempfile, threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TESTBED_DIR = ROOT / "testbed"
OBS = TESTBED_DIR / "observability"
sys.dont_write_bytecode = True


def load_harness():
    loader = SourceFileLoader("testbed_harness", str(TESTBED_DIR / "bin" / "testbed"))
    spec = spec_from_loader("testbed_harness", loader)
    mod = module_from_spec(spec)
    loader.exec_module(mod)
    return mod


tb = load_harness()


def sh(cwd, *a, env=None, check=True):
    p = subprocess.run([str(x) for x in a], cwd=cwd, capture_output=True, text=True, env=env)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed:\n{p.stdout}{p.stderr}")
    return p


def quiet():
    """Swallow the harness's `testbed: ...` progress lines."""
    return contextlib.redirect_stdout(io.StringIO())


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ---------------------------------------------------------------- ports (environments.md section 2)

def environments_table():
    """{(row label, env): port} from the first table of environments.md section 2."""
    text = (TESTBED_DIR / "environments.md").read_text()
    section = text.split("## 2.", 1)[1].split("## 3.", 1)[0]
    rows = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[0].startswith("("):
            for env, cell in zip(("dev", "qa", "prod"), cells[1:]):
                rows[(cells[0], env)] = int(re.search(r":(\d+)$", cell).group(1))
    return rows


class Ports(unittest.TestCase):
    def test_port_functions_match_the_environments_table(self):
        table = environments_table()
        self.assertEqual(len(table), 15, table)  # 5 rows x 3 envs
        for env in tb.ENVS:
            self.assertEqual(tb.api_port("a", env), table[("(a) API", env)])
            self.assertEqual(tb.db_port("a", env), table[("(a) Postgres", env)])
            self.assertEqual(tb.api_port("b", env), table[("(b) API", env)])
            self.assertEqual(tb.web_port(env), table[("(b) frontend", env)])
            self.assertEqual(tb.db_port("b", env), table[("(b) Postgres", env)])
            self.assertEqual(tb.api_url("a", env), f"http://localhost:{table[('(a) API', env)]}")

    def test_scheme_literal_values(self):
        self.assertEqual([tb.api_port("a", e) for e in tb.ENVS], [8081, 8082, 8083])
        self.assertEqual([tb.api_port("b", e) for e in tb.ENVS], [8181, 8182, 8183])
        self.assertEqual([tb.web_port(e) for e in tb.ENVS], [8191, 8192, 8193])
        self.assertEqual([tb.db_port("a", e) for e in tb.ENVS], [5471, 5472, 5473])
        self.assertEqual([tb.db_port("b", e) for e in tb.ENVS], [5481, 5482, 5483])
        self.assertEqual(tb.compose_project("qa"), "tfp-testbed-b-qa")

    def test_prometheus_targets_and_labels_match_the_scheme_exactly(self):
        text = (OBS / "prometheus.yml").read_text()
        job = text.split("job_name: shortlinks", 1)[1].split("- job_name:", 1)[0]
        pairs = re.findall(r'targets:\s*\["([^"]+)"\]\s*\n\s*labels:\s*\{project:\s*(\w+),\s*env:\s*(\w+)\}',
                           job)
        got = sorted((t, p, e) for t, p, e in pairs)
        want = sorted((f"127.0.0.1:{tb.api_port(p, e)}", p, e) for p in tb.PROJECTS for e in tb.ENVS)
        self.assertEqual(got, want)
        self.assertEqual(len(re.findall(r"targets:", job)), 6, "a target without project/env labels")

    def test_k3d_cluster_maps_host_ports_to_nodeports_on_localhost(self):
        calls = []

        def fake_run(cmd, **kw):
            calls.append([str(c) for c in cmd])
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(tb, "cluster_exists", return_value=False), \
                mock.patch.object(tb, "run", side_effect=fake_run):
            tb.cluster_up()
        create = next(c for c in calls if c[:3] == ["k3d", "cluster", "create"])
        maps = [create[i + 1] for i, a in enumerate(create) if a == "-p"]
        self.assertEqual(sorted(maps), sorted(
            [f"127.0.0.1:{p}:{30000 + p % 1000}@server:0" for p in (8081, 8082, 8083, 5471, 5472, 5473)]))
        self.assertIn(tb.OBS_NETWORK, create)
        # the Kubernetes API is published on localhost only (CR-2)
        self.assertEqual(create[create.index("--api-port") + 1], "127.0.0.1:6550")

    def test_up_b_keeps_the_k3d_gateway_ports_while_the_cluster_exists(self):
        # CR-1: `up b` after `up a` must not recreate the shared stack without compose.k3d.yaml
        for exists, want in ((True, True), (False, False)):
            with self.subTest(cluster_exists=exists), \
                    mock.patch.object(tb, "compose_cmd", return_value=["docker", "compose"]), \
                    mock.patch.object(tb, "cluster_exists", return_value=exists), \
                    mock.patch.object(tb, "cluster_up") as cluster_up, \
                    mock.patch.object(tb, "obs_up") as obs_up, \
                    mock.patch.object(tb, "status", return_value=0), quiet():
                tb.up(["b"], no_deploy=True)
            obs_up.assert_called_once_with(with_k3d=want)
            cluster_up.assert_not_called()


# ---------------------------------------------------------------- versions and checkouts

class DemoRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tb-unit-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        repo = self.repo = self.tmp / "repo"
        repo.mkdir()
        g = ("git", "-c", "user.name=Test Bot", "-c", "user.email=bot@example.invalid")
        sh(repo, "git", "init", "-q", "-b", "main")
        (repo / "app.txt").write_text("v1\n")
        sh(repo, "git", "add", "-A")
        sh(repo, *g, "commit", "-qm", "v1")
        self.v1 = sh(repo, "git", "rev-parse", "HEAD").stdout.strip()
        sh(repo, "git", "branch", "feature")
        (repo / "app.txt").write_text("v2\n")
        sh(repo, *g, "commit", "-qam", "v2")
        self.v2 = sh(repo, "git", "rev-parse", "HEAD").stdout.strip()
        (repo / "app.txt").write_text("DIRTY working tree\n")  # must never be used
        (repo / "untracked.txt").write_text("not committed\n")
        env = mock.patch.dict(os.environ, {"TESTBED_REPO_B": str(repo),
                                           "TESTBED_CACHE": str(self.tmp / "cache")})
        env.start()
        self.addCleanup(env.stop)

    def test_branch_names_and_malformed_versions_are_rejected_before_any_git_call(self):
        for bad in ("main", "feature", "HEAD", self.v1[:11], self.v1[:13], self.v1,
                    self.v1[:12].upper(), "g" * 12, "", " " + self.v1[:11]):
            with self.subTest(version=bad), quiet():
                with self.assertRaisesRegex(tb.Fail, "not a version"):
                    tb.resolve_commit("b", bad)
        self.assertFalse((self.tmp / "cache").exists(), "validation must happen before fetching")

    def test_valid_version_resolves_to_the_full_sha(self):
        with quiet():
            self.assertEqual(tb.resolve_commit("b", self.v1[:12]), self.v1)
            self.assertEqual(tb.resolve_commit("b", self.v2[:12]), self.v2)

    def test_unknown_but_well_formed_version_fails(self):
        unknown = "0123456789ab" if not self.v1.startswith("0123456789ab") else "ba9876543210"
        with quiet(), self.assertRaisesRegex(tb.Fail, "not a commit of the demo repo"):
            tb.resolve_commit("b", unknown)

    def test_latest_main_is_the_12_char_head_of_main(self):
        with quiet():
            self.assertEqual(tb.latest_main("b"), self.v2[:12])

    def test_checkout_is_the_clean_commit_not_the_dirty_working_tree(self):
        with quiet():
            dest = tb.checkout("b", self.v1)
        self.assertEqual((dest / "app.txt").read_text(), "v1\n")
        self.assertFalse((dest / "untracked.txt").exists())
        self.assertFalse((dest / ".git").exists())
        self.assertEqual((dest / ".complete").read_text().strip(), self.v1)
        with quiet():
            self.assertEqual((tb.checkout("b", self.v2) / "app.txt").read_text(), "v2\n")

    def test_checkout_is_cached_and_a_partial_one_is_redone(self):
        with quiet():
            dest = tb.checkout("b", self.v1)
        (dest / "marker").write_text("cached")
        with quiet():
            self.assertTrue((tb.checkout("b", self.v1) / "marker").exists())
        (dest / ".complete").unlink()  # an interrupted extraction
        with quiet():
            again = tb.checkout("b", self.v1)
        self.assertFalse((again / "marker").exists())
        self.assertEqual((again / "app.txt").read_text(), "v1\n")

    def test_failing_git_archive_is_a_clean_fail(self):
        # CR-6: a Fail with a message, not a CalledProcessError traceback
        unknown = "0123456789ab" * 3 + "0123"
        with quiet(), self.assertRaisesRegex(tb.Fail, "git archive"):
            tb.checkout("b", unknown)


class SafeMembers(unittest.TestCase):
    """CR-5: the extraction fallback for interpreters without tarfile.data_filter."""

    def setUp(self):
        self.dest = Path(tempfile.mkdtemp(prefix="tb-tar-"))
        self.addCleanup(shutil.rmtree, self.dest, True)

    def tar(self, *entries):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as t:
            for name, kind, target in entries:
                info = tarfile.TarInfo(name)
                if kind == "file":
                    info.size = 1
                    t.addfile(info, io.BytesIO(b"x"))
                    continue
                if kind == "dir":
                    info.type, info.mode = tarfile.DIRTYPE, 0o755
                elif kind == "sym":
                    info.type, info.linkname = tarfile.SYMTYPE, target
                elif kind == "hard":
                    info.type, info.linkname = tarfile.LNKTYPE, target
                elif kind == "fifo":
                    info.type = tarfile.FIFOTYPE
                t.addfile(info)
        buf.seek(0)
        return tarfile.open(fileobj=buf)

    def test_a_normal_archive_passes(self):
        with self.tar(("src", "dir", None), ("src/app.py", "file", None),
                      ("link", "sym", "src/app.py"), ("src/up", "sym", "../link"),
                      ("hard", "hard", "src/app.py")) as t:
            self.assertEqual(len(tb.safe_members(t, self.dest)), 5)

    def test_entries_escaping_dest_are_rejected(self):
        cases = {
            "absolute path": [("/etc/x", "file", None)],
            "dotdot": [("a/../../x", "file", None)],
            "symlink out": [("l", "sym", "../outside")],
            "absolute symlink": [("l", "sym", "/etc/passwd")],
            "hardlink out": [("h", "hard", "../outside")],
            "write through a symlink": [("d", "sym", "."), ("d/e", "sym", "..")],
            "file through a symlink": [("d", "sym", "src"), ("d/x", "file", None)],
            # CR-4 (2026-12-08): `d/..` normalizes to `.`, but on disk it resolves through d
            "symlink target through a symlink": [("d", "sym", "."), ("e", "sym", "d/..")],
            "symlink target through a nested symlink": [("s", "dir", None), ("s/d", "sym", "."),
                                                        ("s/e", "sym", "d/../..")],
            "hardlink target through a symlink": [("d", "sym", "."), ("x", "file", None),
                                                  ("h", "hard", "d/../x")],
            "special file": [("p", "fifo", None)],
            # CR-1 (tb-harness-hardening): the link passed through may come later in the archive
            "symlink target through a later symlink": [("a", "sym", "b/.."), ("b", "sym", ".")],
            "nested symlink target through a later symlink": [("s", "dir", None),
                                                              ("s/e", "sym", "d/../.."),
                                                              ("s/d", "sym", ".")],
            "hardlink target through a later symlink": [("x", "file", None), ("h", "hard", "d/../x"),
                                                        ("d", "sym", ".")],
            "file through a later symlink": [("d/x", "file", None), ("d", "sym", "src")],
            "entry at a symlink's path": [("d", "sym", "src"), ("d", "file", None)],
        }
        for case, entries in cases.items():
            with self.subTest(case=case), self.tar(*entries) as t, \
                    self.assertRaisesRegex(tb.Fail, "unsafe entry"):
                tb.safe_members(t, self.dest)

    def test_safe_link_targets_next_to_symlinks_are_still_accepted(self):
        # CR-4 must not reject ordinary repos: only intermediate components that are links count
        cases = {
            "link to a link": [("src", "dir", None), ("d", "sym", "src"), ("e", "sym", "d")],
            "dotdot through a real directory": [("src", "dir", None), ("src/x", "file", None),
                                                ("d", "sym", "."), ("f", "sym", "src/../src/x")],
            "dot prefix": [("src", "dir", None), ("src/x", "file", None), ("d", "sym", "."),
                           ("g", "sym", "./src/x")],
            "sibling via dotdot in a subdirectory": [("s", "dir", None), ("s/x", "file", None),
                                                     ("d", "sym", "s"), ("s/y", "sym", "../s/x")],
            "hardlink next to a symlink": [("src", "dir", None), ("src/x", "file", None),
                                           ("d", "sym", "src"), ("h", "hard", "src/x")],
        }
        for case, entries in cases.items():
            with self.subTest(case=case), self.tar(*entries) as t:
                self.assertEqual(len(tb.safe_members(t, self.dest)), len(entries))

    def test_rejection_does_not_depend_on_entry_order(self):
        # CR-1 (tb-harness-hardening): every order of an unsafe archive is rejected
        cases = {
            "symlink target through a symlink": [("a", "sym", "b/.."), ("b", "sym", ".")],
            "nested symlink target through a symlink": [("s", "dir", None),
                                                        ("s/e", "sym", "d/../.."),
                                                        ("s/d", "sym", ".")],
            "hardlink target through a symlink": [("x", "file", None), ("h", "hard", "d/../x"),
                                                  ("d", "sym", ".")],
            "file through a symlink": [("d/x", "file", None), ("d", "sym", "src")],
            "write through a symlink": [("d", "sym", "."), ("d/e", "sym", "..")],
            "entry at a symlink's path": [("d", "sym", "src"), ("d", "file", None)],
            "directory at a symlink's path": [("d", "sym", "src"), ("d", "dir", None)],
            "symlink listed twice": [("d", "sym", "src"), ("d", "sym", "src")],
            "symlink listed twice under another spelling": [("d", "sym", "src"),
                                                            ("./d", "sym", "src")],
            "file through a symlink spelled with ./": [("./d/x", "file", None),
                                                       ("d", "sym", "src")],
        }
        for case, entries in cases.items():
            for order in itertools.permutations(entries):
                with self.subTest(case=case, order=[e[0] for e in order]), \
                        self.tar(*order) as t, self.assertRaisesRegex(tb.Fail, "unsafe entry"):
                    tb.safe_members(t, self.dest)

    def test_ordinary_archives_pass_in_any_order(self):
        # the order-independent check must not reject a repo whose links precede their targets
        cases = {
            "link to a directory": [("src", "dir", None), ("src/x", "file", None),
                                    ("d", "sym", "src")],
            "link to a link": [("src", "dir", None), ("d", "sym", "src"), ("e", "sym", "d")],
            "dotdot through a real directory": [("src", "dir", None), ("src/x", "file", None),
                                                ("d", "sym", "."), ("f", "sym", "src/../src/x")],
            "sibling via dotdot in a subdirectory": [("s", "dir", None), ("s/x", "file", None),
                                                     ("d", "sym", "s"), ("s/y", "sym", "../s/x")],
            "hardlink next to a symlink": [("src", "dir", None), ("src/x", "file", None),
                                           ("d", "sym", "src"), ("h", "hard", "src/x")],
            "a directory listed twice": [("src", "dir", None), ("src/x", "file", None),
                                         ("src", "dir", None)],
        }
        for case, entries in cases.items():
            for order in itertools.permutations(entries):
                with self.subTest(case=case, order=[e[0] for e in order]), self.tar(*order) as t:
                    self.assertEqual([m.name for m in tb.safe_members(t, self.dest)],
                                     [e[0] for e in order])

    def test_accepted_members_extract_inside_dest(self):
        # what checkout() does with the fallback: extractall(members=safe_members(...))
        entries = [("d", "sym", "src"), ("e", "sym", "src/x"), ("src", "dir", None),
                   ("src/x", "file", None), ("h", "hard", "src/x")]
        trusted = {"filter": "fully_trusted"} if hasattr(tarfile, "data_filter") else {}
        with self.tar(*entries) as t:
            t.extractall(self.dest, members=tb.safe_members(t, self.dest), **trusted)
        root = os.path.realpath(self.dest)
        for name in ("d", "e", "src", "src/x", "h"):
            self.assertTrue(os.path.realpath(self.dest / name).startswith(root + os.sep), name)
        self.assertEqual((self.dest / "e").read_bytes(), b"x")
        self.assertEqual((self.dest / "h").read_bytes(), b"x")

    @unittest.skipUnless(hasattr(tarfile, "data_filter"), "needs tarfile.data_filter")
    def test_fallback_rejects_everything_the_data_filter_rejects(self):
        # the fallback stands in for extractall(filter="data"): it may be stricter, never laxer
        cases = {
            "symlink target through a symlink": [("d", "sym", "."), ("e", "sym", "d/..")],
            "symlink target through a nested symlink": [("s", "dir", None), ("s/d", "sym", "."),
                                                        ("s/e", "sym", "d/../..")],
            "hardlink target through a symlink": [("d", "sym", "."), ("x", "file", None),
                                                  ("h", "hard", "d/../x")],
            "link defined before the link it passes through": [("a", "sym", "b/.."),
                                                               ("b", "sym", ".")],
            "symlink out": [("l", "sym", "../outside")],
        }
        for case, entries in cases.items():
            with self.subTest(case=case):
                stdlib_dest = Path(tempfile.mkdtemp(prefix="tb-tar-std-"))
                self.addCleanup(shutil.rmtree, stdlib_dest, True)
                with self.tar(*entries) as t:
                    try:
                        t.extractall(stdlib_dest, filter="data")
                        stdlib_rejects = False
                    except tarfile.FilterError:
                        stdlib_rejects = True
                with self.tar(*entries) as t:
                    try:
                        tb.safe_members(t, self.dest)
                        fallback_rejects = False
                    except tb.Fail:
                        fallback_rejects = True
                if stdlib_rejects:
                    self.assertTrue(fallback_rejects, "fallback accepts what filter='data' rejects")


# ---------------------------------------------------------------- deploy settings and faults

class Faults(unittest.TestCase):
    def test_fault_overrides_pass_through_only_known_fault_settings(self):
        env = {"FAULT_ERROR_RATE": "0.2", "FAULT_LATENCY_MS": "300", "FAULT_UNKNOWN": "1", "PATH": "/bin"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(tb.fault_overrides(), {"FAULT_ERROR_RATE": "0.2", "FAULT_LATENCY_MS": "300"})
        with mock.patch.dict(os.environ, {"PATH": "/bin"}, clear=True):
            self.assertEqual(tb.fault_overrides(), {})

    def test_deploy_env_strips_inherited_faults_when_none_are_given(self):
        with mock.patch.dict(os.environ, {"FAULT_ERROR_RATE": "1", "FAULT_ROUTES": "/r", "HOME": "/h"},
                             clear=True):
            env = tb.deploy_env("3f9c2a1b7d4e", "3f9c2a1b7d4e" + "0" * 28, {})
        self.assertNotIn("FAULT_ERROR_RATE", env)
        self.assertNotIn("FAULT_ROUTES", env)
        self.assertEqual(env["HOME"], "/h")
        self.assertEqual(env["APP_VERSION"], "3f9c2a1b7d4e")
        self.assertEqual(env["APP_COMMIT"], "3f9c2a1b7d4e" + "0" * 28)

    def test_deploy_env_sets_given_faults(self):
        with mock.patch.dict(os.environ, {"FAULT_ERROR_RATE": "1"}, clear=True):
            env = tb.deploy_env("aaaaaaaaaaaa", "a" * 40, {"FAULT_LATENCY_MS": "50"})
        self.assertEqual(env.get("FAULT_LATENCY_MS"), "50")
        self.assertNotIn("FAULT_ERROR_RATE", env)

    def _deploy(self, project, environ):
        calls = []

        def fake_run(cmd, **kw):
            calls.append(([str(c) for c in cmd], kw))
            return subprocess.CompletedProcess(cmd, 0, "", "")

        src = Path("/nonexistent/src")
        with mock.patch.dict(os.environ, environ), \
                mock.patch.object(tb, "resolve_commit", return_value="3f9c2a1b7d4e" + "1" * 28), \
                mock.patch.object(tb, "checkout", return_value=src), \
                mock.patch.object(tb, "require_deploy_files"), \
                mock.patch.object(tb, "ensure_images"), \
                mock.patch.object(tb, "cluster_exists", return_value=True), \
                mock.patch.object(tb, "network_gateway", return_value="10.89.0.1"), \
                mock.patch.object(tb, "compose_cmd", return_value=["docker", "compose"]), \
                mock.patch.object(tb, "compose_supports_wait", return_value=True), \
                mock.patch.object(tb, "wait_serving") as waited, \
                mock.patch.object(tb, "run", side_effect=fake_run), quiet():
            tb.deploy(project, "qa", "3f9c2a1b7d4e")
        waited.assert_called_once_with(project, "qa", "3f9c2a1b7d4e")
        return calls

    def test_compose_deploy_passes_fault_variables_through_the_environment(self):
        (cmd, kw), = self._deploy("b", {"FAULT_ERROR_RATE": "0.2"})
        self.assertEqual(cmd[:2], ["docker", "compose"])
        self.assertIn("tfp-testbed-b-qa", cmd)
        self.assertIn("/nonexistent/src/deploy/qa.env", cmd)
        self.assertEqual(cmd[-3:], ["up", "-d", "--wait"])
        self.assertEqual(kw["env"]["FAULT_ERROR_RATE"], "0.2")
        self.assertEqual(kw["env"]["APP_VERSION"], "3f9c2a1b7d4e")

    def test_helm_deploy_sets_version_commit_and_faults(self):
        (cmd, _), = self._deploy("a", {"FAULT_ERROR_RATE": "0.2"})
        self.assertEqual(cmd[:4], ["helm", "upgrade", "--install", "shortlinks"])
        joined = " ".join(cmd)
        for part in ("--kube-context k3d-tfp-testbed-a", "-n qa", "--set image.tag=3f9c2a1b7d4e",
                     "--set-string env.APP_VERSION=3f9c2a1b7d4e",
                     "--set-string env.FAULT_ERROR_RATE=0.2", "values-qa.yaml", "--wait"):
            self.assertIn(part, joined)

    def test_deploy_rejects_unknown_project_or_env(self):
        for project, env in (("c", "dev"), ("a", "staging")):
            with self.subTest(project=project, env=env), self.assertRaises(tb.Fail):
                tb.deploy(project, env, "3f9c2a1b7d4e")


class WaitServing(unittest.TestCase):
    def _wait(self, version_body, ready=200, timeout=0.3):
        def fake_get(url, timeout=3.0):
            if url.endswith("/readyz"):
                return ready, ""
            return 200, json.dumps(version_body)

        with mock.patch.object(tb, "http_get", side_effect=fake_get), \
                mock.patch.object(tb.time, "sleep"), quiet() as out:
            tb.wait_serving("b", "qa", "3f9c2a1b7d4e", timeout=timeout)
        return out.getvalue()

    def test_ok_when_version_and_env_match(self):
        out = self._wait({"version": "3f9c2a1b7d4e", "env": "qa", "commit": "c" * 40})
        self.assertIn("OK b/qa serves 3f9c2a1b7d4e", out)

    def test_fails_when_the_old_version_keeps_answering(self):
        with self.assertRaisesRegex(tb.Fail, "reports 000000000000"):
            self._wait({"version": "000000000000", "env": "qa"})

    def test_fails_when_env_is_wrong_or_not_ready(self):
        with self.assertRaises(tb.Fail):
            self._wait({"version": "3f9c2a1b7d4e", "env": "prod"})
        with self.assertRaisesRegex(tb.Fail, "/readyz 503"):
            self._wait({"version": "3f9c2a1b7d4e", "env": "qa"}, ready=503)


class Baseline(unittest.TestCase):
    def _check(self, stats, status=200):
        with mock.patch.object(tb, "http_get", return_value=(status, json.dumps(stats))), quiet():
            tb.check_baseline("b")

    def test_baseline_values_of_the_spec_pass(self):
        top = [{"slug": f"seed-{i:03d}", "hits": 10 * i} for i in (50, 49, 48, 47, 46)]
        self._check({"links": 50, "hits": 12750, "top": top})

    def test_anything_else_fails(self):
        top = [{"slug": f"seed-{i:03d}", "hits": 10 * i} for i in (50, 49, 48, 47, 46)]
        for stats in ({"links": 51, "hits": 12750, "top": top},
                      {"links": 50, "hits": 12751, "top": top},
                      {"links": 50, "hits": 12750, "top": top[::-1]}):
            with self.subTest(stats=stats), self.assertRaisesRegex(tb.Fail, "baseline"):
                self._check(stats)
        with self.assertRaisesRegex(tb.Fail, "answered 500"):
            self._check({}, status=500)


# ---------------------------------------------------------------- load

class LoadMix(unittest.TestCase):
    def test_request_mix(self):
        rng = random.Random(7)
        reqs = [tb.pick_request(rng) for _ in range(5000)]
        slugs = set()
        for method, path, body in reqs:
            self.assertIn(method, ("GET", "POST"))
            self.assertTrue(path.startswith("/"), path)
            if method == "POST":
                self.assertEqual(path, "/api/links")
                self.assertEqual(set(body), {"url"}, "POST without slug")
                self.assertTrue(body["url"].startswith("https://example.com/"))
            else:
                self.assertIsNone(body)
            slugs.update(int(n) for n in re.findall(r"seed-(\d{3})", path))
        self.assertTrue(slugs)
        self.assertGreaterEqual(min(slugs), 1)
        self.assertLessEqual(max(slugs), 50)
        resolves = sum(1 for m, p, _ in reqs if p.startswith("/r/seed-"))
        self.assertGreater(resolves / len(reqs), 0.6)  # resolve is the hot path (weight 70)
        self.assertLess(resolves / len(reqs), 0.8)
        kinds = {re.sub(r"seed-\d+|missing-[a-z]+", "X", p.split("?")[0]) for _, p, _ in reqs}
        self.assertEqual(kinds, {"/r/X", "/api/links", "/api/links/X", "/api/links/X/stats", "/api/stats"})

    def test_same_seed_same_sequence(self):
        ra, rb = random.Random(3), random.Random(3)
        self.assertEqual([tb.pick_request(ra) for _ in range(50)], [tb.pick_request(rb) for _ in range(50)])


class StubApi:
    """A tiny HTTP server answering like the API: /healthz, 302 for /r/seed-*, JSON otherwise."""

    def __init__(self, healthz=200):
        self.paths = []
        self.lock = threading.Lock()
        stub = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def reply(self, code, headers=()):
                data = b"{}"
                self.send_response(code)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                with stub.lock:
                    stub.paths.append(("GET", self.path))
                if self.path == "/healthz":
                    return self.reply(healthz)
                if self.path.startswith("/r/seed-"):
                    return self.reply(302, [("Location", "/followed-redirect")])
                if self.path.startswith("/r/"):
                    return self.reply(404)
                return self.reply(200)

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                with stub.lock:
                    stub.paths.append(("POST", self.path))
                self.reply(201)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Load(unittest.TestCase):
    def run_load(self, port, **kw):
        args = dict(rps=20, duration=1.5, workers=2, report_every=0.5)
        args.update(kw)
        with mock.patch.object(tb, "api_port", return_value=port), quiet() as out:
            stats = tb.load("b", "dev", args["rps"], args["duration"], args["workers"],
                            report_every=args["report_every"])
        return stats, out.getvalue()

    def test_steady_traffic_at_roughly_the_requested_rate(self):
        stub = StubApi()
        self.addCleanup(stub.close)
        stats, out = self.run_load(stub.port)
        served = [p for p in stub.paths if p[1] != "/healthz"]
        self.assertEqual(stats.total, len(served))
        self.assertGreaterEqual(stats.total, 15, out)  # 20/s for 1.5 s = 30
        self.assertLessEqual(stats.total, 45, out)
        self.assertIn("302", stats.by_status)
        self.assertNotIn("error", stats.by_status)
        self.assertIn("done: ", out)

    def test_redirects_are_never_followed(self):
        stub = StubApi()
        self.addCleanup(stub.close)
        stats, _ = self.run_load(stub.port, rps=50, duration=1.0, workers=4)
        self.assertGreater(stats.by_status.get("302", 0), 0)
        self.assertNotIn(("GET", "/followed-redirect"), stub.paths)

    def test_fails_cleanly_when_healthz_is_unreachable(self):
        with self.assertRaisesRegex(tb.Fail, r"b/dev is not up .*unreachable"):
            self.run_load(free_port())

    def test_fails_cleanly_when_healthz_is_not_200(self):
        stub = StubApi(healthz=503)
        self.addCleanup(stub.close)
        with self.assertRaisesRegex(tb.Fail, "/healthz: 503"):
            self.run_load(stub.port)
        self.assertEqual(stub.paths, [("GET", "/healthz")])

    def test_rejects_non_positive_rate_or_workers_and_bad_names(self):
        for kw in ({"rps": 0}, {"rps": -1}, {"workers": 0}):
            with self.subTest(**kw), self.assertRaises(tb.Fail):
                self.run_load(free_port(), **kw)
        with self.assertRaises(tb.Fail):
            tb.load("c", "dev", 5, 1, 1)


# ---------------------------------------------------------------- status

class Status(unittest.TestCase):
    def test_status_reports_versions_mismatches_and_down_envs(self):
        answers = {
            "http://127.0.0.1:3000/api/health": (200, "{}"),
            "http://127.0.0.1:9090/-/ready": (200, ""),
            "http://127.0.0.1:3100/ready": (503, ""),
            "http://127.0.0.1:4318/v1/traces": (405, ""),
            "http://localhost:8181/version": (200, json.dumps(
                {"version": "3f9c2a1b7d4e", "env": "dev", "project": "b"})),
            "http://localhost:8181/readyz": (200, ""),
            "http://localhost:8191/": (200, "<h1>"),
            "http://localhost:8182/version": (200, json.dumps(
                {"version": "aaaaaaaaaaaa", "env": "prod", "project": "b"})),
            "http://localhost:8182/readyz": (503, ""),
        }

        def fake_get(url, timeout=3.0):
            return answers.get(url, (0, ""))

        with mock.patch.object(tb, "http_get", side_effect=fake_get), \
                mock.patch.object(tb, "have", return_value=False), quiet() as out:
            self.assertEqual(tb.status(), 0)
        text = out.getvalue()
        self.assertRegex(text, r"grafana\s+up")
        self.assertRegex(text, r"loki\s+down")
        self.assertRegex(text, r"tempo\s+down")
        self.assertRegex(text, r"otel-collector\s+up")  # any HTTP answer means it listens
        self.assertIn("k3d not installed", text)
        self.assertRegex(text, r"b\s+dev\s+http://localhost:8181\s+3f9c2a1b7d4e\s+yes\s+web :8191 200")
        self.assertRegex(text, r"b\s+qa\s+http://localhost:8182\s+aaaaaaaaaaaa\s+no\s+MISMATCH: reports b/prod")
        self.assertRegex(text, r"b\s+prod\s+http://localhost:8183\s+-\s+-")
        self.assertRegex(text, r"a\s+dev\s+http://localhost:8081\s+-\s+-")

    def test_http_get_unreachable_is_status_zero(self):
        self.assertEqual(tb.http_get(f"http://127.0.0.1:{free_port()}/x", timeout=1), (0, ""))
        self.assertEqual(tb.http_json(f"http://127.0.0.1:{free_port()}/x", timeout=1), (0, None))


# ---------------------------------------------------------------- down / leftovers with a fake docker

FAKE_DOCKER = r'''
import json, os, sys
STATE = os.environ["FAKE_DOCKER_STATE"]
s = json.load(open(STATE))
a = sys.argv[1:]
with open(STATE + ".log", "a") as f:
    f.write(json.dumps(a) + "\n")
def save():
    json.dump(s, open(STATE, "w"))
def label_filter():
    for i, x in enumerate(a):
        if x == "--filter" and a[i + 1].startswith("label=com.docker.compose.project="):
            return a[i + 1].split("=", 2)[2]
    return None
if a == ["--version"]:
    print("Docker version 27.0.0, build fake"); sys.exit(0)
if a[:2] == ["compose", "version"]:
    print("Docker Compose version v2.30.0"); sys.exit(0)
if s.get("engine_down"):
    print("Cannot connect to the Docker daemon", file=sys.stderr); sys.exit(1)
if a[0] == "compose":
    sys.exit(0)  # `compose down` does nothing here; the harness must clean up by label
if a[0] == "ps":
    proj = label_filter()
    for c in s["containers"]:
        if proj is None:
            print(c["name"])
        elif c.get("project") == proj:
            print(c["id"])
    sys.exit(0)
if a[0] == "rm":
    # Like Podman: a container that another existing container depends on ("deps") is refused,
    # unless that dependent was already removed earlier in the same call.
    refused = 0
    for x in [x for x in a[1:] if not x.startswith("-")]:
        c = next((c for c in s["containers"] if x in (c["name"], c["id"])), None)
        if c is None or c.get("sticky"):
            refused += c is not None
            continue
        if any(c["name"] in d.get("deps", ()) for d in s["containers"] if d is not c):
            refused += 1
            continue
        s["containers"].remove(c)
    save(); sys.exit(2 if refused else 0)
if a[0] in ("volume", "network"):
    kind = a[0] + "s"
    if a[1] == "ls":
        proj = label_filter()
        for n, p in s[kind].items():
            if proj is None or p == proj:
                print(n)
        sys.exit(0)
    if a[1] == "rm":
        for n in a[2:]:
            s[kind].pop(n, None)
        save(); sys.exit(0)
    if a[1] == "inspect":
        if a[2] in s["networks"]:
            print(json.dumps([{"Name": a[2], "IPAM": {"Config": [{"Gateway": "10.89.0.1"}]}}])); sys.exit(0)
        print("network not found", file=sys.stderr); sys.exit(1)
print("fake docker: unsupported " + " ".join(a), file=sys.stderr)
sys.exit(3)
'''


class FakeDockerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tb-docker-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.docker = self.tmp / "docker"
        self.docker.write_text(f"#!{sys.executable}\n" + FAKE_DOCKER)
        self.docker.chmod(0o755)
        self.state = self.tmp / "state.json"
        self.write_state({
            "containers": [
                {"name": "tfp-testbed-obs_loki_1", "id": "aa01", "project": "tfp-testbed-obs"},
                {"name": "tfp-testbed-obs_grafana_1", "id": "aa02", "project": "tfp-testbed-obs"},
                {"name": "k3d-tfp-testbed-registry", "id": "aa03"},
                {"name": "tfp-testbed-b-dev_api_1", "id": "bb01", "project": "tfp-testbed-b-dev"},
                {"name": "tfp-testbed-b-dev_db_1", "id": "bb02", "project": "tfp-testbed-b-dev"},
                {"name": "k3d-tfp-testbed-a-server-0", "id": "cc01"},
                {"name": "unrelated_app_1", "id": "dd01", "project": "unrelated"},
            ],
            "volumes": {"tfp-testbed-obs_loki": "tfp-testbed-obs", "tfp-testbed-b-dev_data": None,
                        "k3d-tfp-testbed-a-images": None, "unrelated_data": "unrelated"},
            "networks": {"tfp-testbed-obs": None, "tfp-testbed-b-dev_default": "tfp-testbed-b-dev",
                         "unrelated_default": "unrelated"},
        })
        patches = [mock.patch.dict(os.environ, {"TESTBED_DOCKER": str(self.docker),
                                                "FAKE_DOCKER_STATE": str(self.state),
                                                "TESTBED_DOCKER_SOCK": "/run/fake.sock"}),
                   mock.patch.object(tb, "have", side_effect=lambda t: False),
                   mock.patch.object(tb, "_compose_cmd", None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def write_state(self, s):
        self.state.write_text(json.dumps(s))

    def read_state(self):
        return json.loads(self.state.read_text())

    def docker_calls(self):
        log = Path(str(self.state) + ".log")
        return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []


class Down(FakeDockerCase):
    def test_leftovers_lists_everything_of_the_test_bed_and_nothing_else(self):
        left = tb.leftovers()
        text = "\n".join(left)
        for name in ("container tfp-testbed-obs_loki_1", "container k3d-tfp-testbed-registry",
                     "container k3d-tfp-testbed-a-server-0", "volume tfp-testbed-b-dev_data",
                     "volume k3d-tfp-testbed-a-images", "network tfp-testbed-obs",
                     "network tfp-testbed-b-dev_default"):
            self.assertIn(name, left)
        self.assertNotIn("unrelated", text)

    def test_down_removes_everything_and_keeps_unrelated_resources(self):
        with quiet() as out:
            tb.down()
        self.assertIn("down: no test bed containers", out.getvalue())
        s = self.read_state()
        self.assertEqual([c["name"] for c in s["containers"]], ["unrelated_app_1"])
        self.assertEqual(list(s["volumes"]), ["unrelated_data"])
        self.assertEqual(list(s["networks"]), ["unrelated_default"])
        self.assertEqual(tb.leftovers(), [])

    def test_down_is_idempotent_on_an_empty_machine(self):
        self.write_state({"containers": [], "volumes": {}, "networks": {}})
        with quiet() as out:
            tb.down()
        self.assertIn("down: no test bed containers", out.getvalue())

    def test_down_fails_when_something_cannot_be_removed(self):
        s = self.read_state()
        s["containers"][3]["sticky"] = True  # tfp-testbed-b-dev_api_1 refuses to go
        self.write_state(s)
        with quiet(), self.assertRaisesRegex(tb.Fail, "(?s)left these behind:.*tfp-testbed-b-dev_api_1"):
            tb.down()

    def test_unreachable_engine_fails_leftovers_and_down_instead_of_reporting_nothing_left(self):
        # CR-3 (2026-12-08): failing listings must not count as "nothing left"
        s = self.read_state()
        s["engine_down"] = True
        self.write_state(s)
        with self.assertRaisesRegex(tb.Fail, r"(?s)cannot check for leftovers: .* ps -a .*"
                                             r"container engine running.*Cannot connect"):
            tb.leftovers()
        with quiet() as out, self.assertRaisesRegex(tb.Fail, "cannot check for leftovers"):
            tb.down()
        self.assertNotIn("no test bed containers", out.getvalue())

    def test_leftovers_fails_when_only_a_later_listing_fails(self):
        real_run = tb.run

        def run(cmd, **kw):
            if cmd[1:3] == ["volume", "ls"]:
                return subprocess.CompletedProcess(cmd, 125, "", "volume listing broken")
            return real_run(cmd, **kw)

        with mock.patch.object(tb, "run", side_effect=run), \
                self.assertRaisesRegex(tb.Fail, r"(?s)volume ls .*volume listing broken"):
            tb.leftovers()

    def test_down_removes_k3d_node_volumes_without_k3d_installed(self):
        with quiet():
            tb.down()
        rms = [c for c in self.docker_calls() if c[:2] == ["volume", "rm"]]
        self.assertTrue(any("k3d-tfp-testbed-a-images" in c for c in rms), rms)


class RemoveComposeProject(FakeDockerCase):
    """e46ff96: Podman refuses to remove a container whose dependent comes later in the same
    `rm` call, so remove_compose_project retries (at most 5 passes)."""

    def project(self, n, name="tfp-testbed-b-qa", sticky=()):
        # a depends_on chain in `ps` order: db <- migrate <- seed <- api <- ... (dependents last)
        names = [f"{name}_s{i}_1" for i in range(n)]
        containers = [{"name": nm, "id": f"q{i:03d}", "project": name,
                       "deps": [names[i - 1]] if i else [], "sticky": nm in sticky}
                      for i, nm in enumerate(names)]
        self.write_state({"containers": containers + [
                              {"name": "unrelated_app_1", "id": "dd01", "project": "unrelated"}],
                          "volumes": {f"{name}_data": name, "unrelated_data": "unrelated"},
                          "networks": {f"{name}_default": name, "unrelated_default": "unrelated"}})

    def rm_calls(self):
        return [c for c in self.docker_calls() if c[0] == "rm"]

    def test_dependency_chain_is_removed_in_several_passes(self):
        self.project(3)  # db, migrate, api: Podman removes one per pass here
        with quiet():
            tb.remove_compose_project("tfp-testbed-b-qa")
        s = self.read_state()
        self.assertEqual([c["name"] for c in s["containers"]], ["unrelated_app_1"])
        self.assertEqual(len(self.rm_calls()), 3)
        for call in self.rm_calls():
            self.assertEqual(call[:3], ["rm", "-f", "-v"])
        self.assertEqual(list(s["volumes"]), ["unrelated_data"])
        self.assertEqual(list(s["networks"]), ["unrelated_default"])

    def test_a_project_without_dependencies_takes_one_rm(self):
        self.project(1)
        with quiet():
            tb.remove_compose_project("tfp-testbed-b-qa")
        self.assertEqual(len(self.rm_calls()), 1)
        self.assertEqual([c["name"] for c in self.read_state()["containers"]], ["unrelated_app_1"])

    def test_an_empty_project_calls_no_rm(self):
        self.project(0)
        with quiet():
            tb.remove_compose_project("tfp-testbed-b-qa")
        self.assertEqual(self.rm_calls(), [])

    def test_retries_are_bounded_when_a_container_never_goes(self):
        self.project(2, sticky=("tfp-testbed-b-qa_s1_1",))
        with quiet():
            tb.remove_compose_project("tfp-testbed-b-qa")  # does not raise, does not loop forever
        self.assertEqual(len(self.rm_calls()), 5)
        left = [c["name"] for c in self.read_state()["containers"]]
        self.assertIn("tfp-testbed-b-qa_s1_1", left)
        self.assertIn("tfp-testbed-b-qa_s0_1", left)  # its dependent is still there

    def test_down_clears_a_dependency_chain_and_reports_nothing_left(self):
        self.project(4, name="tfp-testbed-b-dev")
        with quiet() as out:
            tb.down()
        self.assertIn("down: no test bed containers", out.getvalue())
        self.assertEqual(tb.leftovers(), [])


FAKE_K3D = r'''
import json, os, sys
STATE = os.environ["FAKE_DOCKER_STATE"]
s = json.load(open(STATE))
a = sys.argv[1:]
with open(STATE + ".k3d.log", "a") as f:
    f.write(json.dumps(a) + "\n")
if a[:2] == ["cluster", "list"]:
    print(json.dumps([{"name": n} for n in s.get("clusters", [])])); sys.exit(0)
if a[:2] == ["cluster", "delete"]:
    s["clusters"] = [n for n in s.get("clusters", []) if n != a[2]]
    s["containers"] = [c for c in s["containers"] if not c["name"].startswith("k3d-" + a[2] + "-")]
    json.dump(s, open(STATE, "w")); sys.exit(0)
sys.exit(3)
'''


class DownWithK3d(FakeDockerCase):
    def setUp(self):
        super().setUp()
        k3d = self.tmp / "k3d"
        k3d.write_text(f"#!{sys.executable}\n" + FAKE_K3D)
        k3d.chmod(0o755)
        for p in (mock.patch.dict(os.environ, {"PATH": f"{self.tmp}{os.pathsep}{os.environ['PATH']}"}),
                  mock.patch.object(tb, "have", side_effect=lambda t: t == "k3d")):
            p.start()
            self.addCleanup(p.stop)

    def test_down_deletes_the_cluster_with_k3d(self):
        s = self.read_state()
        s["clusters"] = ["tfp-testbed-a", "someone-elses"]
        s["volumes"].pop("k3d-tfp-testbed-a-images")
        self.write_state(s)
        self.assertIn("k3d cluster tfp-testbed-a", tb.leftovers())
        with quiet():
            tb.down()
        self.assertEqual(self.read_state()["clusters"], ["someone-elses"])
        self.assertEqual(tb.leftovers(), [])

    def test_leftovers_reports_a_cluster_that_survived(self):
        s = self.read_state()
        s["clusters"] = ["tfp-testbed-a"]
        self.write_state(s)
        with mock.patch.object(tb, "cluster_exists", return_value=False), quiet(), \
                self.assertRaisesRegex(tb.Fail, "k3d cluster tfp-testbed-a"):
            tb.down()


# ---------------------------------------------------------------- Podman detection (374e9d3, e46ff96)

def completed(stdout="", stderr="", code=0):
    return lambda cmd, **kw: subprocess.CompletedProcess(cmd, code, stdout, stderr)


class IsPodman(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(tb, "_is_podman", None),
                  mock.patch.dict(os.environ, {"TESTBED_DOCKER": "/fake/docker"})):
            p.start()
            self.addCleanup(p.stop)

    def detect(self, answers):
        """answers: {"--version": (stdout, stderr) or an exception, "version": ...}."""
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            a = answers[cmd[1]]
            if isinstance(a, BaseException):
                raise a
            return subprocess.CompletedProcess(cmd, 0, *a)

        with mock.patch.object(tb.subprocess, "run", side_effect=fake_run):
            result = tb.is_podman()
        return result, calls

    def test_plain_podman_is_detected_from_dash_dash_version(self):
        got, calls = self.detect({"--version": ("podman version 5.8.0\n", "")})
        self.assertTrue(got)
        self.assertEqual(calls, [["/fake/docker", "--version"]])

    def test_podman_docker_shim_is_detected_from_docker_version(self):
        shim_version = ("Client:       Podman Engine\nVersion:      5.8.0\nAPI Version:  5.8.0\n", "")
        got, calls = self.detect({"--version": ("docker version 5.8.0\n", ""), "version": shim_version})
        self.assertTrue(got)
        self.assertEqual(calls, [["/fake/docker", "--version"], ["/fake/docker", "version"]])

    def test_podman_named_only_on_stderr_counts(self):
        got, _ = self.detect({"--version": ("docker version 5.8.0\n", ""),
                              "version": ("", "Emulate Docker CLI using podman.\n")})
        self.assertTrue(got)

    def test_docker_engine_is_not_podman(self):
        got, calls = self.detect({
            "--version": ("Docker version 27.3.1, build ce12230\n", ""),
            "version": ("Client: Docker Engine - Community\n Version: 27.3.1\n", "")})
        self.assertFalse(got)
        self.assertEqual(len(calls), 2)

    def test_docker_engine_with_daemon_down_is_not_podman(self):
        got, _ = self.detect({"--version": ("Docker version 27.3.1\n", ""),
                              "version": ("", "Cannot connect to the Docker daemon at unix:///var/run/docker.sock\n")})
        self.assertFalse(got)

    def test_missing_binary_or_timeout_is_not_podman_and_does_not_raise(self):
        for exc in (FileNotFoundError("docker"), subprocess.TimeoutExpired("docker", 30)):
            with self.subTest(exc=type(exc).__name__), mock.patch.object(tb, "_is_podman", None):
                got, calls = self.detect({"--version": exc, "version": ("Podman Engine", "")})
                self.assertFalse(got)
                self.assertEqual(len(calls), 1, "stops after the binary cannot be run")

    def test_hung_docker_is_bounded_by_a_timeout(self):
        seen = {}

        def fake_run(cmd, **kw):
            seen.update(kw)
            return subprocess.CompletedProcess(cmd, 0, "podman version 5.8.0", "")

        with mock.patch.object(tb.subprocess, "run", side_effect=fake_run):
            tb.is_podman()
        self.assertTrue(seen.get("timeout"), "a docker call without a timeout can hang the harness")

    def test_result_is_cached(self):
        with mock.patch.object(tb.subprocess, "run", side_effect=completed("podman version 5.8.0")) as r:
            self.assertTrue(tb.is_podman())
            self.assertTrue(tb.is_podman())
        self.assertEqual(r.call_count, 1)
        with mock.patch.object(tb.subprocess, "run", side_effect=AssertionError("not cached")):
            self.assertTrue(tb.is_podman())


class ComposeSupportsWait(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(tb, "compose_cmd", return_value=["docker", "compose"])
        p.start()
        self.addCleanup(p.stop)

    def test_never_under_podman_and_compose_is_not_asked(self):
        # podman-compose 1.6 has --wait but hangs on exited one-shot services (migrate, seed)
        with mock.patch.object(tb, "is_podman", return_value=True), \
                mock.patch.object(tb.subprocess, "run",
                                  side_effect=AssertionError("compose asked under Podman")):
            self.assertFalse(tb.compose_supports_wait())

    def test_docker_compose_v2_with_wait(self):
        with mock.patch.object(tb, "is_podman", return_value=False), \
                mock.patch.object(tb.subprocess, "run",
                                  side_effect=completed("      --wait   Wait for services\n")) as r:
            self.assertTrue(tb.compose_supports_wait())
        self.assertEqual(r.call_args[0][0], ["docker", "compose", "up", "--help"])

    def test_compose_without_wait(self):
        with mock.patch.object(tb, "is_podman", return_value=False), \
                mock.patch.object(tb.subprocess, "run", side_effect=completed("  -d, --detach\n")):
            self.assertFalse(tb.compose_supports_wait())

    def test_compose_deploy_under_podman_has_no_wait_and_still_waits_for_the_version(self):
        calls = []
        with mock.patch.object(tb, "resolve_commit", return_value="3f9c2a1b7d4e" + "1" * 28), \
                mock.patch.object(tb, "checkout", return_value=Path("/nonexistent/src")), \
                mock.patch.object(tb, "require_deploy_files"), \
                mock.patch.object(tb, "ensure_images"), \
                mock.patch.object(tb, "network_gateway", return_value="10.89.0.1"), \
                mock.patch.object(tb, "is_podman", return_value=True), \
                mock.patch.object(tb.subprocess, "run", side_effect=AssertionError("up --help asked")), \
                mock.patch.object(tb, "wait_serving") as waited, \
                mock.patch.object(tb, "run", side_effect=lambda cmd, **kw: calls.append(cmd)), quiet():
            tb.deploy("b", "dev", "3f9c2a1b7d4e")
        (cmd,) = calls
        self.assertEqual(cmd[-2:], ["up", "-d"])
        self.assertNotIn("--wait", cmd)
        waited.assert_called_once_with("b", "dev", "3f9c2a1b7d4e")


class EnsureImages(unittest.TestCase):
    def setUp(self):
        self.src = Path(tempfile.mkdtemp(prefix="tb-src-"))
        self.addCleanup(shutil.rmtree, self.src, True)
        for d in ("api", "web"):
            (self.src / d).mkdir()
            (self.src / d / "Dockerfile").write_text("FROM scratch\n")

    def ensure(self, podman, in_registry=False):
        calls = []
        with mock.patch.object(tb, "is_podman", return_value=podman), \
                mock.patch.object(tb, "image_in_registry", return_value=in_registry), \
                mock.patch.dict(os.environ, {"TESTBED_DOCKER": "docker"}), \
                mock.patch.object(tb, "run", side_effect=lambda cmd, **kw: calls.append([str(c) for c in cmd])), \
                quiet():
            tb.ensure_images("b", "3f9c2a1b7d4e", self.src)
        return calls

    def test_podman_pushes_to_the_plain_http_registry_with_tls_verify_off(self):
        pushes = [c for c in self.ensure(podman=True) if c[1] == "push"]
        self.assertEqual(sorted(pushes), sorted(
            [["docker", "push", "--tls-verify=false", f"localhost:5001/{tb.IMAGES['b'][n]}:3f9c2a1b7d4e"]
             for n in tb.IMAGES["b"]]))

    def test_docker_push_has_no_podman_flag(self):
        calls = self.ensure(podman=False)
        builds = [c for c in calls if c[1] == "build"]
        pushes = [c for c in calls if c[1] == "push"]
        self.assertEqual(len(builds), len(tb.IMAGES["b"]))
        self.assertEqual(len(pushes), len(tb.IMAGES["b"]))
        for c in pushes:
            self.assertNotIn("--tls-verify=false", c)

    def test_images_already_in_the_registry_are_not_rebuilt(self):
        self.assertEqual(self.ensure(podman=True, in_registry=True), [])

    def test_missing_dockerfile_is_a_clean_fail(self):
        (self.src / "web" / "Dockerfile").unlink()
        with self.assertRaisesRegex(tb.Fail, "web/Dockerfile missing"):
            self.ensure(podman=False)


class Network(unittest.TestCase):
    def gateway(self, code, stdout):
        with mock.patch.object(tb.subprocess, "run", side_effect=completed(stdout, code=code)):
            return tb.network_gateway(tb.OBS_NETWORK)

    def test_docker_and_podman_inspect_formats(self):
        docker = [{"Name": "tfp-testbed-obs", "IPAM": {"Config": [{"Subnet": "172.30.0.0/16",
                                                                   "Gateway": "172.30.0.1"}]}}]
        podman = [{"name": "tfp-testbed-obs", "subnets": [{"subnet": "10.89.1.0/24", "gateway": "10.89.1.1"}]}]
        self.assertEqual(self.gateway(0, json.dumps(docker)), "172.30.0.1")
        self.assertEqual(self.gateway(0, json.dumps(podman)), "10.89.1.1")
        self.assertEqual(self.gateway(0, json.dumps([{"name": "x"}])), "")
        self.assertIsNone(self.gateway(125, ""))

    def test_ensure_network_creates_it_once_and_fails_without_a_gateway(self):
        with mock.patch.object(tb, "network_gateway", side_effect=[None, "10.89.1.1"]), \
                mock.patch.object(tb, "run") as run, quiet():
            self.assertEqual(tb.ensure_network(), "10.89.1.1")
        self.assertEqual(run.call_args[0][0][-3:], ["network", "create", "tfp-testbed-obs"])
        with mock.patch.object(tb, "network_gateway", return_value=""), \
                self.assertRaisesRegex(tb.Fail, "gateway"):
            tb.ensure_network()


class DockerSock(unittest.TestCase):
    def test_docker_host_wins_then_rootless_podman_socket_then_none(self):
        with mock.patch.dict(os.environ, {"DOCKER_HOST": "unix:///tmp/fake/d.sock"}):
            self.assertEqual(tb.default_docker_sock(), "/tmp/fake/d.sock")
        with mock.patch.dict(os.environ, {"DOCKER_HOST": "", "XDG_RUNTIME_DIR": "/run/user/4242"}), \
                mock.patch.object(tb, "is_podman", return_value=True), \
                mock.patch.object(tb.os, "getuid", return_value=4242):
            self.assertEqual(tb.default_docker_sock(), "/run/user/4242/podman/podman.sock")
        with mock.patch.dict(os.environ, {"DOCKER_HOST": ""}), \
                mock.patch.object(tb, "is_podman", return_value=False):
            self.assertIsNone(tb.default_docker_sock())


# ---------------------------------------------------------------- up / reset-dev orchestration

class Up(unittest.TestCase):
    def test_project_a_without_k3d_tools_fails_before_touching_docker(self):
        with mock.patch.object(tb, "have", side_effect=lambda t: t != "helm"), \
                mock.patch.object(tb, "compose_cmd", side_effect=AssertionError("docker touched")), \
                self.assertRaisesRegex(tb.Fail, r"project a needs helm.*testbed up b"):
            tb.up(["a"], no_deploy=False)

    def test_up_deploys_latest_main_to_every_env_and_reports_failures(self):
        deployed = []

        def fake_deploy(project, env, version, faults=None):
            deployed.append((project, env, version))
            if env == "qa":
                raise tb.Fail("boom")

        with mock.patch.object(tb, "compose_cmd", return_value=["docker", "compose"]), \
                mock.patch.object(tb, "cluster_exists", return_value=False), \
                mock.patch.object(tb, "obs_up"), \
                mock.patch.object(tb, "latest_main", return_value="3f9c2a1b7d4e"), \
                mock.patch.object(tb, "deploy", side_effect=fake_deploy), \
                mock.patch.object(tb, "status", return_value=0) as status, quiet(), \
                self.assertRaisesRegex(tb.Fail, r"not deployed: b/qa$"):
            tb.up(["b"], no_deploy=False)
        self.assertEqual(deployed, [("b", e, "3f9c2a1b7d4e") for e in ("dev", "qa", "prod")])
        status.assert_called_once()

    def test_up_deploys_the_committed_settings_and_ignores_fault_variables_of_the_shell(self):
        # CR-2 (2026-12-08): FAULT_* pass-through is for `testbed/deploy` only
        with mock.patch.dict(os.environ, {"FAULT_ERROR_RATE": "0.5", "FAULT_LATENCY_MS": "300"}), \
                mock.patch.object(tb, "compose_cmd", return_value=["docker", "compose"]), \
                mock.patch.object(tb, "cluster_exists", return_value=False), \
                mock.patch.object(tb, "obs_up"), \
                mock.patch.object(tb, "latest_main", return_value="3f9c2a1b7d4e"), \
                mock.patch.object(tb, "deploy") as deploy, \
                mock.patch.object(tb, "status", return_value=0), quiet():
            tb.up(["b"], no_deploy=False)
        self.assertEqual(deploy.call_count, 3)
        for call in deploy.call_args_list:
            self.assertEqual(call.kwargs.get("faults"), {}, call)

    def test_up_compose_deploys_run_without_the_shells_fault_variables(self):
        # CR-2 end to end through the real deploy(): the compose process never sees FAULT_*
        runs = []

        def fake_run(cmd, **kw):
            runs.append(([str(c) for c in cmd], kw))
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.dict(os.environ, {"FAULT_ERROR_RATE": "0.5", "FAULT_LATENCY_MS": "300"}), \
                mock.patch.object(tb, "compose_cmd", return_value=["docker", "compose"]), \
                mock.patch.object(tb, "cluster_exists", return_value=False), \
                mock.patch.object(tb, "obs_up"), \
                mock.patch.object(tb, "latest_main", return_value="3f9c2a1b7d4e"), \
                mock.patch.object(tb, "resolve_commit", return_value="3f9c2a1b7d4e" + "1" * 28), \
                mock.patch.object(tb, "checkout", return_value=Path("/nonexistent/src")), \
                mock.patch.object(tb, "require_deploy_files"), \
                mock.patch.object(tb, "ensure_images"), \
                mock.patch.object(tb, "network_gateway", return_value="10.89.0.1"), \
                mock.patch.object(tb, "compose_supports_wait", return_value=False), \
                mock.patch.object(tb, "wait_serving"), \
                mock.patch.object(tb, "run", side_effect=fake_run), \
                mock.patch.object(tb, "status", return_value=0), quiet() as out:
            tb.up(["b"], no_deploy=False)
        self.assertEqual([c[c.index("-p") + 1] for c, _ in runs],
                         ["tfp-testbed-b-dev", "tfp-testbed-b-qa", "tfp-testbed-b-prod"])
        for cmd, kw in runs:
            self.assertFalse([k for k in kw["env"] if k.startswith("FAULT_")], cmd)
            self.assertEqual(kw["env"]["APP_VERSION"], "3f9c2a1b7d4e")
        self.assertNotIn("FAULT_", out.getvalue())

    def test_up_without_a_main_build_reports_the_project(self):
        with mock.patch.object(tb, "compose_cmd", return_value=["docker", "compose"]), \
                mock.patch.object(tb, "cluster_exists", return_value=False), \
                mock.patch.object(tb, "obs_up"), \
                mock.patch.object(tb, "latest_main", side_effect=tb.Fail("no main")), \
                mock.patch.object(tb, "deploy", side_effect=AssertionError("deployed")), \
                mock.patch.object(tb, "status", return_value=0), quiet(), \
                self.assertRaisesRegex(tb.Fail, r"not deployed: b$"):
            tb.up(["b"], no_deploy=False)


class ResetDev(unittest.TestCase):
    def test_b_redeploys_latest_main_without_faults_then_reseeds_and_checks_the_baseline(self):
        order = mock.Mock()
        calls = []
        sha = "3f9c2a1b7d4e" + "2" * 28

        def fake_run(cmd, **kw):
            order.run()
            calls.append(([str(c) for c in cmd], kw))

        with mock.patch.dict(os.environ, {"FAULT_ERROR_RATE": "0.5"}), \
                mock.patch.object(tb, "latest_main", return_value="3f9c2a1b7d4e"), \
                mock.patch.object(tb, "deploy", side_effect=lambda *a, **k: order.deploy(*a, **k)), \
                mock.patch.object(tb, "resolve_commit", return_value=sha), \
                mock.patch.object(tb, "checkout", return_value=Path("/nonexistent/src")), \
                mock.patch.object(tb, "compose_cmd", return_value=["docker", "compose"]), \
                mock.patch.object(tb, "run", side_effect=fake_run), \
                mock.patch.object(tb, "check_baseline", side_effect=lambda p: order.check_baseline(p)), \
                quiet():
            tb.reset_dev("b")
        self.assertEqual([c[0] for c in order.mock_calls], ["deploy", "run", "check_baseline"])
        self.assertEqual(order.mock_calls[0], mock.call.deploy("b", "dev", "3f9c2a1b7d4e", faults={}))
        (cmd, kw), = calls
        self.assertIn("tfp-testbed-b-dev", cmd)
        self.assertEqual(cmd[-6:], ["run", "--rm", "--no-deps", "api", "seed", "--reset"])
        self.assertNotIn("FAULT_ERROR_RATE", kw["env"])
        self.assertEqual(kw["env"]["APP_COMMIT"], sha)

    def test_a_runs_the_seed_reset_job(self):
        with mock.patch.object(tb, "latest_main", return_value="3f9c2a1b7d4e"), \
                mock.patch.object(tb, "deploy"), \
                mock.patch.object(tb, "resolve_commit", return_value="3f9c2a1b7d4e" + "2" * 28), \
                mock.patch.object(tb, "seed_reset_job") as job, \
                mock.patch.object(tb, "check_baseline") as base, quiet():
            tb.reset_dev("a")
        job.assert_called_once_with("3f9c2a1b7d4e")
        base.assert_called_once_with("a")

    def test_seed_reset_job_uses_the_running_image_and_env(self):
        dep = {"items": [{"spec": {"template": {"spec": {"serviceAccountName": "sa", "containers": [
            {"name": "app", "image": "localhost:5001/tfp-testbed-a/shortlinks:3f9c2a1b7d4e",
             "env": [{"name": "DATABASE_URL", "value": "postgres://fake"}]}]}}}}]}
        applied = []

        def fake_run(cmd, input=None, check=True, **kw):
            if "apply" in cmd:
                applied.append(json.loads(input))
            return subprocess.CompletedProcess(cmd, 0 if "apply" in cmd else (1 if "wait" in cmd else 0), "", "")

        with mock.patch.object(tb, "out", return_value=json.dumps(dep)), \
                mock.patch.object(tb, "run", side_effect=fake_run), quiet(), \
                self.assertRaisesRegex(tb.Fail, "did not complete"):
            tb.seed_reset_job("3f9c2a1b7d4e")
        (job,) = applied
        c = job["spec"]["template"]["spec"]["containers"][0]
        self.assertEqual(c["args"], ["seed", "--reset"])
        self.assertEqual(c["image"], "localhost:5001/tfp-testbed-a/shortlinks:3f9c2a1b7d4e")
        self.assertEqual(c["env"][0]["name"], "DATABASE_URL")
        self.assertEqual(job["metadata"]["namespace"], "dev")
        self.assertEqual(job["spec"]["template"]["spec"]["serviceAccountName"], "sa")

    def test_rejects_unknown_project(self):
        with self.assertRaises(tb.Fail):
            tb.reset_dev("c")


# ---------------------------------------------------------------- CLI

class Cli(unittest.TestCase):
    def main(self, *argv):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), quiet():
            try:
                code = tb.main(list(argv))
            except SystemExit as e:
                code = e.code
        return code, err.getvalue()

    def test_bad_arguments_exit_nonzero(self):
        for argv in ((), ("deploy", "c", "dev", "3f9c2a1b7d4e"), ("deploy", "a", "staging", "3f9c2a1b7d4e"),
                     ("deploy", "a", "dev"), ("reset-dev", "x"), ("load", "b", "test"),
                     ("load", "b", "dev", "--rps", "fast"), ("nope",)):
            with self.subTest(argv=argv):
                code, _ = self.main(*argv)
                self.assertNotEqual(code, 0)

    def test_branch_name_as_version_exits_1_with_a_message(self):
        code, err = self.main("deploy", "b", "qa", "main")
        self.assertEqual(code, 1)
        self.assertIn("not a version", err)

    def test_up_with_unknown_project_exits_1_before_touching_docker(self):
        with mock.patch.object(tb, "compose_cmd", side_effect=AssertionError("docker touched")):
            code, err = self.main("up", "c")
        self.assertEqual(code, 1)
        self.assertIn("unknown project c", err)

    def test_load_with_zero_rate_exits_1(self):
        code, err = self.main("load", "b", "dev", "--rps", "0")
        self.assertEqual(code, 1)
        self.assertIn("must be positive", err)


# ---------------------------------------------------------------- static files

class StaticFiles(unittest.TestCase):
    def port_bindings(self, path):
        bindings, in_ports = [], False
        for line in path.read_text().splitlines():
            stripped = line.strip()
            if stripped.startswith("ports:"):
                in_ports = True
                continue
            if in_ports and stripped.startswith("- "):
                bindings.append(stripped[2:].strip().strip("\"'"))
            elif in_ports and stripped and not stripped.startswith("#"):
                in_ports = False
        return bindings

    def test_every_published_port_is_on_localhost_or_the_obs_gateway(self):
        found = []
        for path in sorted(OBS.glob("*.yaml")):
            for b in self.port_bindings(path):
                found.append(b)
                host = b.rsplit(":", 2)[0]
                with self.subTest(file=path.name, binding=b):
                    self.assertTrue(host == "127.0.0.1" or host.startswith("${TESTBED_OBS_GATEWAY"), b)
        self.assertGreaterEqual(len(found), 8, found)  # 5 in compose.yaml, 3 in compose.k3d.yaml

    def test_host_network_services_listen_on_localhost_only(self):
        text = (OBS / "compose.yaml").read_text()
        self.assertIn("--web.listen-address=127.0.0.1:9090", text)
        self.assertIn("GF_SERVER_HTTP_ADDR: 127.0.0.1", text)
        self.assertIn("--server.http.listen-addr=127.0.0.1:12345", text)
        self.assertNotIn("0.0.0.0", text)

    def test_wrappers_call_the_harness_with_their_subcommand(self):
        for name in ("up", "down", "status", "deploy", "reset-dev", "load"):
            path = TESTBED_DIR / name
            with self.subTest(wrapper=name):
                text = path.read_text()
                self.assertTrue(text.startswith("#!/bin/sh\n"), text)
                self.assertIn(f'bin/testbed" {name} "$@"', text)

    def test_wrappers_are_executable(self):
        # README.md documents `testbed/up`, `testbed/down`, ...: they must run without `sh`.
        for name in ("up", "down", "status", "deploy", "reset-dev", "load"):
            with self.subTest(wrapper=name):
                self.assertTrue(os.access(TESTBED_DIR / name, os.X_OK), f"testbed/{name} is not executable")


if __name__ == "__main__":
    unittest.main(verbosity=2)
