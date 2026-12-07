#!/usr/bin/env python3
"""Fast unit tests of the test bed harness (testbed/bin/testbed): port scheme against
testbed/environments.md section 2 and observability/prometheus.yml, version validation, clean
checkouts, FAULT_* pass-through, the load mix and `load` against a local stub server, `status`,
`down`/leftovers with a fake `docker`, CLI errors, port bindings of the shared stack and the sh
wrappers. No Docker, k3d or network access needed. Run: python3 tests/test_testbed_harness.py"""
import contextlib, io, json, os, random, re, shutil, socket, subprocess, sys, tarfile, tempfile, threading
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
                    info.type = tarfile.DIRTYPE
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
            "special file": [("p", "fifo", None)],
        }
        for case, entries in cases.items():
            with self.subTest(case=case), self.tar(*entries) as t, \
                    self.assertRaisesRegex(tb.Fail, "unsafe entry"):
                tb.safe_members(t, self.dest)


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
    gone = set(x for x in a[1:] if not x.startswith("-"))
    s["containers"] = [c for c in s["containers"]
                       if c.get("sticky") or not ({c["name"], c["id"]} & gone)]
    save(); sys.exit(0)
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


class Down(unittest.TestCase):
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
