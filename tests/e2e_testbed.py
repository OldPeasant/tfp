#!/usr/bin/env python3
"""End-to-end test of the test bed harness (testbed/bin/testbed), project (b) on the local Docker or
Podman: `up b --no-deploy`, `deploy` (image built from a clean checkout and pushed to the shared
registry, compose project per env), FAULT_* pass-through, `status`, `load`, `reset-dev`, the
Prometheus targets and Loki labels, and that `down` leaves nothing behind.

The real demo repo (b) has no deploy files yet (tbb-deploy), so this uses a small fixture repo with the
same layout and interface (api/Dockerfile with the `shortlinks` CLI, web/Dockerfile,
deploy/compose.yaml, deploy/<env>.env): a fake API in Python that answers the endpoints the harness
uses. It checks the harness, not the app.

Slow (pulls images, ~2-5 min) and needs the test bed ports free, so it is not part of .taskcheck.
It ends with `testbed down` and fails if anything is left. Run: python3 tests/e2e_testbed.py
"""
import json, os, shutil, subprocess, sys, tempfile, time, unittest, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTBED = ROOT / "testbed" / "bin" / "testbed"
sys.dont_write_bytecode = True

FAKE_APP = r'''
import json, os, random, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
STATE = "/data/state.json"
def load():
    try:
        return json.load(open(STATE))
    except OSError:
        return None
def save(s):
    json.dump(s, open(STATE, "w"))
def log(**kw):
    kw.update(ts=time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()), service="shortlinks",
              version=os.environ.get("APP_VERSION"), env=os.environ.get("APP_ENV"), project="b")
    kw.setdefault("level", "info")
    print(json.dumps(kw), flush=True)
def baseline():
    return {"links": {f"seed-{i:03d}": 10 * i for i in range(1, 51)}, "created": 0}
cmd = sys.argv[1:] or ["serve"]
if cmd[0] == "migrate":
    log(msg="migrated"); sys.exit(0)
if cmd[0] == "seed":
    if "--reset" in cmd:
        if os.environ.get("APP_ENV") != "dev":
            log(msg="refused", level="error"); sys.exit(2)
        save(baseline())
    elif load() is None:
        save(baseline())
    log(msg="seeded", args=cmd[1:]); sys.exit(0)
FAULT = float(os.environ.get("FAULT_ERROR_RATE", "0"))
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a):
        pass
    def send(self, code, body=None, headers=()):
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        if self.path not in ("/metrics", "/healthz", "/readyz"):
            log(msg="request", method=self.command, path=self.path, status=code)
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); self.rfile.read(n)
        s = load(); s["created"] += 1; slug = "x%06d" % random.randrange(10**6)
        s["links"][slug] = 0; save(s); self.send(201, {"slug": slug})
    def do_GET(self):
        p = self.path
        if p == "/healthz" or p == "/readyz":
            return self.send(200, {"status": "ok"})
        if p == "/version":
            return self.send(200, {"version": os.environ["APP_VERSION"], "commit": os.environ["APP_COMMIT"],
                                   "env": os.environ["APP_ENV"], "project": "b"})
        if p == "/metrics":
            data = b"shortlinks_build_info 1\n"
            self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers()
            return self.wfile.write(data)
        if FAULT and random.random() < FAULT:
            return self.send(500, {"error": "injected_fault", "message": "x"})
        s = load()
        if p.startswith("/r/"):
            slug = p[3:]
            if slug not in s["links"]:
                return self.send(404, {"error": "not_found", "message": "x"})
            s["links"][slug] += 1; save(s)
            return self.send(302, None, [("Location", "https://example.com/")])
        if p == "/api/stats":
            top = sorted(s["links"].items(), key=lambda kv: (-kv[1], kv[0]))[:5]
            return self.send(200, {"links": len(s["links"]), "hits": sum(s["links"].values()), "hits_24h": 0,
                                   "top": [{"slug": k, "hits": v} for k, v in top]})
        return self.send(200, {"items": []})
log(msg="started")
ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), H).serve_forever()
'''

API_DOCKERFILE = """FROM docker.io/library/python:3.13-alpine
COPY app.py /app.py
RUN printf '#!/bin/sh\\nexec python3 -u /app.py "$@"\\n' > /usr/local/bin/shortlinks && chmod +x /usr/local/bin/shortlinks && mkdir /data
ENTRYPOINT ["shortlinks"]
CMD ["serve"]
"""

WEB_DOCKERFILE = """FROM docker.io/library/python:3.13-alpine
COPY index.html /site/index.html
CMD ["python3", "-m", "http.server", "8080", "-d", "/site"]
"""

COMPOSE = """name: tfp-testbed-b
services:
  migrate:
    image: localhost:5001/tfp-testbed-b/api:${APP_VERSION}
    command: ["migrate"]
    environment: {APP_ENV: "${APP_ENV}", APP_VERSION: "${APP_VERSION}", APP_COMMIT: "${APP_COMMIT}"}
    volumes: [data:/data]
  seed:
    image: localhost:5001/tfp-testbed-b/api:${APP_VERSION}
    command: ["seed", "--if-empty"]
    environment: {APP_ENV: "${APP_ENV}", APP_VERSION: "${APP_VERSION}", APP_COMMIT: "${APP_COMMIT}"}
    volumes: [data:/data]
    depends_on:
      migrate: {condition: service_completed_successfully}
  api:
    image: localhost:5001/tfp-testbed-b/api:${APP_VERSION}
    environment:
      APP_ENV: "${APP_ENV}"
      APP_VERSION: "${APP_VERSION}"
      APP_COMMIT: "${APP_COMMIT}"
      FAULT_ERROR_RATE: "${FAULT_ERROR_RATE:-0}"
    ports: ["127.0.0.1:${API_PORT}:8080"]
    volumes: [data:/data]
    networks: [default, obs]
    depends_on:
      seed: {condition: service_completed_successfully}
  web:
    image: localhost:5001/tfp-testbed-b/web:${APP_VERSION}
    ports: ["127.0.0.1:${WEB_PORT}:8080"]
volumes:
  data: {}
networks:
  default: {}
  obs:
    name: tfp-testbed-obs
    external: true
"""


def sh(cwd, *a, env=None, check=True, timeout=900):
    p = subprocess.run([str(x) for x in a], cwd=cwd, capture_output=True, text=True, env=env,
                       timeout=timeout)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(map(str, a))} failed ({p.returncode}):\n{p.stdout}\n{p.stderr}")
    return p


def get_json(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.load(r)


def status_of(url):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        return urllib.request.build_opener(NoRedirect).open(url, timeout=10).status
    except urllib.error.HTTPError as e:
        return e.code


class HarnessE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="testbed-e2e-"))
        repo = cls.tmp / "repo"
        (repo / "api").mkdir(parents=True)
        (repo / "web").mkdir()
        (repo / "deploy").mkdir()
        (repo / "api" / "app.py").write_text(FAKE_APP)
        (repo / "api" / "Dockerfile").write_text(API_DOCKERFILE)
        (repo / "web" / "Dockerfile").write_text(WEB_DOCKERFILE)
        (repo / "web" / "index.html").write_text("<h1>links</h1>\n")
        (repo / "deploy" / "compose.yaml").write_text(COMPOSE)
        for i, env in enumerate(("dev", "qa", "prod"), 1):
            (repo / "deploy" / f"{env}.env").write_text(
                f"APP_ENV={env}\nAPI_PORT=818{i}\nWEB_PORT=819{i}\nFAULT_ERROR_RATE=0\n")
        sh(repo, "git", "init", "-q", "-b", "main")
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "v1")
        cls.version = sh(repo, "git", "rev-parse", "HEAD").stdout.strip()[:12]
        (repo / "web" / "index.html").write_text("<h1>links v2</h1>\n")
        sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "v2")
        cls.main_version = sh(repo, "git", "rev-parse", "HEAD").stdout.strip()[:12]
        # A dirty working tree must never be built (environments.md section 3).
        (repo / "api" / "app.py").write_text("raise SystemExit('dirty tree was built')\n")
        cls.env = dict(os.environ, TESTBED_REPO_B=str(repo), TESTBED_CACHE=str(cls.tmp / "cache"))
        for k in [k for k in cls.env if k.startswith("FAULT_")]:
            del cls.env[k]

    @classmethod
    def tearDownClass(cls):
        try:
            cls.tb("down", check=False)
        finally:
            shutil.rmtree(cls.tmp, True)

    @classmethod
    def tb(cls, *args, env=None, check=True, timeout=900):
        p = sh(ROOT, sys.executable, TESTBED, *args, env=env or cls.env, check=check, timeout=timeout)
        print(f"\n### testbed {' '.join(args)} -> {p.returncode}\n{p.stdout[-3000:]}{p.stderr[-2000:]}",
              flush=True)
        return p

    def test_full_cycle(self):
        t0 = time.time()
        self.tb("up", "b", "--no-deploy")
        p = self.tb("status")
        self.assertRegex(p.stdout, r"grafana\s+up")
        self.assertRegex(p.stdout, r"registry\s+up")

        # deploy builds from the clean commit, pushes, starts the env and checks /version
        self.tb("deploy", "b", "dev", self.version)
        info = get_json("http://127.0.0.1:8181/version")
        self.assertEqual((info["version"], info["env"]), (self.version, "dev"))
        self.assertEqual(status_of("http://127.0.0.1:8181/r/seed-001"), 302)
        self.assertEqual(status_of("http://127.0.0.1:8191/"), 200)
        tags = get_json("http://127.0.0.1:5001/v2/tfp-testbed-b/api/tags/list")["tags"]
        self.assertIn(self.version, tags)

        # a FAULT_* variable of the harness's environment overrides the env file for this deploy
        self.tb("deploy", "b", "qa", self.version, env=dict(self.env, FAULT_ERROR_RATE="1"))
        self.assertEqual(status_of("http://127.0.0.1:8182/r/seed-001"), 500)
        self.assertEqual(status_of("http://127.0.0.1:8181/r/seed-001"), 302)
        self.tb("deploy", "b", "qa", self.version)  # without it: fault off again
        self.assertEqual(status_of("http://127.0.0.1:8182/r/seed-001"), 302)

        # bad input fails cleanly
        p = self.tb("deploy", "b", "qa", "main", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("not a version", p.stderr)
        p = self.tb("deploy", "b", "qa", "0123456789ab", check=False)
        self.assertEqual(p.returncode, 1)

        p = self.tb("status")
        self.assertRegex(p.stdout, rf"b\s+dev\s+http://localhost:8181\s+{self.version}\s+yes")
        self.assertRegex(p.stdout, rf"b\s+qa\s+http://localhost:8182\s+{self.version}\s+yes")

        # load: steady traffic, mostly resolves
        p = self.tb("load", "b", "dev", "--rps", "20", "--duration", "6")
        done = [l for l in p.stdout.splitlines() if "done:" in l][-1]
        total = int(done.split("done: ")[1].split()[0])
        self.assertGreater(total, 60, done)
        self.assertIn("302:", done)
        stats = get_json("http://127.0.0.1:8181/api/stats")
        self.assertGreater(stats["hits"], 12750)  # the load added hits

        # reset-dev: latest main build + baseline again
        p = self.tb("reset-dev", "b")
        self.assertIn("holds the baseline", p.stdout)
        info = get_json("http://127.0.0.1:8181/version")
        self.assertEqual(info["version"], self.main_version)
        stats = get_json("http://127.0.0.1:8181/api/stats")
        self.assertEqual((stats["links"], stats["hits"]), (50, 12750))

        # Prometheus scrapes the envs with project/env target labels; Loki has the app's logs
        deadline = time.time() + 90
        up_q = 'up{job="shortlinks",project="b",env="dev"}'
        while True:
            r = get_json("http://127.0.0.1:9090/api/v1/query?query=" + urllib.parse.quote(up_q))
            vals = [x["value"][1] for x in r["data"]["result"]]
            if vals == ["1"] or time.time() > deadline:
                break
            time.sleep(3)
        self.assertEqual(vals, ["1"], r)
        targets = get_json("http://127.0.0.1:9090/api/v1/targets")["data"]["activeTargets"]
        labels = {(t["labels"].get("project"), t["labels"].get("env")) for t in targets
                  if t["labels"]["job"] == "shortlinks"}
        self.assertEqual(labels, {(p, e) for p in "ab" for e in ("dev", "qa", "prod")})
        q = '{project="b",env="dev",service="shortlinks"}'
        while True:
            r = get_json("http://127.0.0.1:3100/loki/api/v1/query_range?limit=5&since=10m&query="
                         + urllib.parse.quote(q))
            streams = r["data"]["result"]
            if streams or time.time() > deadline:
                break
            time.sleep(3)
        self.assertTrue(streams, f"no logs in Loki for {q}")
        self.assertIn(streams[0]["stream"].get("level"), ("info", "error"))
        print(f"\ncycle took {time.time() - t0:.0f}s", flush=True)

        # down removes everything
        p = self.tb("down")
        self.assertIn("no test bed containers", p.stdout)
        docker = os.environ.get("TESTBED_DOCKER", "docker")  # the engine the harness drove
        left = sh(ROOT, docker, "ps", "-a", "--format", "{{.Names}}").stdout
        self.assertNotIn("tfp-testbed", left)
        vols = sh(ROOT, docker, "volume", "ls", "--format", "{{.Name}}").stdout
        self.assertNotIn("tfp-testbed", vols)


if __name__ == "__main__":
    unittest.main(verbosity=2)
