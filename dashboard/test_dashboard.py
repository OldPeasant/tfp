#!/usr/bin/env python3
"""Tests for the dashboard server: python dashboard/test_dashboard.py

Each test run builds a throwaway origin + clone with this repo's tasks.py/board.py/agents.py, so nothing
touches your real repo or remote."""
import json, os, shutil, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
PY = sys.executable


def run(*a, cwd, env=None, check=True):
    p = subprocess.run(a, cwd=cwd, capture_output=True, text=True, env=env)
    if check and p.returncode:
        raise AssertionError(f"{a} failed: {p.stdout}{p.stderr}")
    return p


class Sandbox:
    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tf-dash-"))
        self.origin, self.clone = self.dir / "origin.git", self.dir / "proj"
        run("git", "init", "-q", "--bare", "-b", "main", str(self.origin), cwd=self.dir)
        run("git", "clone", "-q", str(self.origin), str(self.clone), cwd=self.dir)
        for k, v in (("user.name", "alice"), ("user.email", "a@x")):
            run("git", "config", k, v, cwd=self.clone)
        for f in ("tasks.py", "board.py", "agents.py"):
            shutil.copy(SRC / f, self.clone / f)
        self.env = {**os.environ, "TASKS_ROOT": str(self.clone)}
        self.env.pop("TASK_OWNER", None)
        self.env.pop("TASK_LEASE", None)
        for tid, title, deps in (("spec", "Spec", ""), ("api", "API", "spec"), ("ui", "UI", "api")):
            self.tasks("new", tid, title, "--deps", deps, "--quality-exempt", "dashboard test fixture")
        run("git", "add", "-A", cwd=self.clone)
        run("git", "commit", "-qm", "init", cwd=self.clone)
        run("git", "push", "-qu", "origin", "main", cwd=self.clone)

    def tasks(self, *a, check=True):
        return run(PY, "tasks.py", *a, cwd=self.clone, env=self.env, check=check)

    def edit(self, tid, text, create=False):
        return subprocess.run([PY, str(HERE / "taskedit.py"), tid, *(["--create"] if create else [])], input=text,
                              cwd=self.clone, env=self.env, capture_output=True, text=True)

    def on_origin(self, tid):
        run("git", "fetch", "-q", cwd=self.clone)
        return run("git", "show", f"origin/main:tasks/{tid}.md", cwd=self.clone, check=False).stdout


class TaskEdit(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox()

    def tearDown(self):
        shutil.rmtree(self.sb.dir, ignore_errors=True)

    def test_create_ignores_protocol_fields_and_pushes(self):
        p = self.sb.edit("perf", "---\ntitle: Perf\nstatus: done\nowner: mallory\ndeps: [api]\nprio: 1\n---\n## Goal\nFast\n", create=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        text = self.sb.on_origin("perf")
        self.assertIn("status: todo", text)
        self.assertNotIn("mallory", text)
        self.assertIn("deps: [api]", text)
        self.assertIn("Fast", text)

    def test_create_refuses_unknown_dep_cycle_and_existing_id(self):
        self.assertIn("unknown dependency", self.sb.edit("x", "---\ntitle: X\ndeps: [nope]\n---\n", create=True).stderr)
        self.assertIn("exists already", self.sb.edit("api", "---\ntitle: X\n---\n", create=True).stderr)
        self.assertIn("cycle", self.sb.edit("spec", "---\ntitle: Spec\ndeps: [ui]\n---\n").stderr)

    def test_edit_refuses_unknown_kind_and_keeps_a_known_one(self):
        p = self.sb.edit("x", "---\ntitle: X\nkind: epic\n---\n", create=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("unknown kind 'epic'", p.stderr)
        self.assertEqual(self.sb.on_origin("x"), "")
        p = self.sb.edit("b", "---\ntitle: B\nkind: bug\n---\n## Goal\nBroken\n", create=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("kind: bug", self.sb.on_origin("b"))

    def test_edit_keeps_status_and_refuses_running_or_done_tasks(self):
        self.sb.tasks("hold", "ui", "unclear")
        p = self.sb.edit("ui", "---\ntitle: UI shell\nstatus: done\nhold:\ndeps: [api]\n---\nnew body\n")
        self.assertEqual(p.returncode, 0, p.stderr)
        text = self.sb.on_origin("ui")
        self.assertIn("title: UI shell", text)
        self.assertIn("hold: unclear", text)
        self.assertIn("status: todo", text)
        self.sb.tasks("claim", "spec")
        self.assertIn("in progress", self.sb.edit("spec", "---\ntitle: S\n---\n").stderr)
        self.sb.tasks("done", "spec", "--skip-check")
        self.assertIn("is done", self.sb.edit("spec", "---\ntitle: S\n---\n").stderr)

    def test_edit_does_not_push_unfinished_local_commits(self):
        (self.sb.clone / "wip.txt").write_text("half done")
        run("git", "add", "wip.txt", cwd=self.sb.clone)
        run("git", "commit", "-qm", "wip", cwd=self.sb.clone)
        self.assertEqual(self.sb.edit("ui", "---\ntitle: UI 2\ndeps: [api]\n---\n").returncode, 0)
        self.assertEqual(run("git", "show", "origin/main:wip.txt", cwd=self.sb.clone, check=False).returncode, 128)
        self.assertTrue((self.sb.clone / "wip.txt").exists())


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sb = Sandbox()
        sys.path.insert(0, str(HERE))
        import server as S
        cls.S = S
        S.load_modules(cls.sb.clone)
        os.environ.pop("TASK_OWNER", None)
        board = S.Board(3600)
        cls.srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
        cls.srv.board, cls.srv.jobs, cls.srv.verbose, cls.srv.token = board, S.Jobs(board), False, "tok"
        cls.port = cls.srv.server_address[1]
        cls.srv.hosts = {f"127.0.0.1:{cls.port}"}
        board.refresh()
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        shutil.rmtree(cls.sb.dir, ignore_errors=True)

    def call(self, path, body=None, token="tok", host=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None)
        if token:
            req.add_header("X-TFP-Token", token)
        if host:
            req.add_header("Host", host)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read() or b"{}")

    def act(self, action, **params):
        code, job = self.call("/api/action", {"action": action, "params": params})
        self.assertEqual(code, 200, job)
        for _ in range(200):
            j = next(j for j in self.call("/api/jobs")[1] if j["id"] == job["id"])
            if j["state"] in ("ok", "failed"):
                return j
            time.sleep(0.05)
        self.fail("job did not finish")

    def test_auth(self):
        self.assertEqual(self.call("/api/state", token=None)[0], 401)
        self.assertEqual(self.call("/api/state", token="wrong")[0], 401)
        self.assertEqual(self.call("/api/state", host="evil.example:80")[0], 403)
        self.assertEqual(self.call("/api/action", {"action": "check"}, token=None)[0], 401)

    def test_state(self):
        code, st = self.call("/api/state")
        self.assertEqual(code, 200)
        ids = {t["id"]: t for t in st["board"]["tasks"]}
        self.assertLessEqual({"spec", "api", "ui"}, set(ids))
        self.assertEqual(ids["api"]["deps"], ["spec"])
        self.assertEqual(ids["api"]["unblocks_direct"], ["ui"])
        self.assertFalse(ids["ui"]["ready"])
        self.assertIn(ids["ui"]["state"], ("todo", "hold"))
        self.assertEqual(st["local"]["me"], "alice")
        self.assertEqual(ids["api"]["kind"], "feature")  # no kind: line is a feature (the app's kind filter)

    def test_validation(self):
        for action, params in (("claim", {"id": "--force"}), ("hold", {"id": "ui"}), ("drop", {"id": "ui"}),
                               ("nope", {}), ("agents_start", {"n": 99}), ("agents_start", {"n": 1, "host": "a b"}),
                               ("repos", {"what": "add", "folder": "../x", "url": "u"}), ("agent_stop", {"name": "x; rm"}),
                               ("confirm", {"id": "api"}), ("confirm", {"id": "api", "n": "1; rm"}),
                               ("reject", {"id": "api", "n": 1}), ("verify", {"id": "api", "n": 1}),
                               ("verify", {"id": "api", "text": "x"})):
            code, r = self.call("/api/action", {"action": action, "params": params})
            self.assertEqual(code, 400, (action, params, r))

    def test_argv_never_goes_through_a_shell(self):
        spec = self.S.build("hold", {"id": "ui", "reason": "a; rm -rf / `x` $(y)"}, None)
        self.assertEqual(spec["argv"][1:], ["tasks.py", "hold", "ui", "a; rm -rf / `x` $(y)"])

    def test_claim_release_and_refusal(self):
        j = self.act("claim", id="spec")
        self.assertEqual(j["state"], "ok", j["output"])
        self.assertIn("CLAIMED spec as alice", j["output"])
        self.assertIn("owner: alice", self.sb.on_origin("spec"))
        j = self.act("claim", id="ui")
        self.assertEqual(j["state"], "failed")
        self.assertIn("unfinished dependencies", j["output"])
        j = self.act("release", id="spec", note="later")
        self.assertEqual(j["state"], "ok", j["output"])
        self.assertIn("status: todo", self.sb.on_origin("spec"))

    def test_confirm_and_reject_assumptions(self):
        for text in ("REST, not GraphQL", "ids are UUIDs"):
            self.assertEqual(self.act("assume", id="api", text=text)["state"], "ok")
        j = self.act("confirm", id="api", n=1)
        self.assertEqual(j["state"], "ok", j["output"])
        j = self.act("reject", id="api", n=2, note="numeric ids")
        self.assertEqual(j["state"], "ok", j["output"])
        self.assertIn("[confirmed ", self.sb.on_origin("api"))
        for _ in range(100):  # the board refreshes in the background after each job
            api = next(t for t in self.call("/api/state")[1]["board"]["tasks"] if t["id"] == "api")
            got = {a["text"]: (a["n"], a["review"], a["note"]) for a in api["assumptions"]}
            if got.get("ids are UUIDs", (0, ""))[1]:
                break
            self.call("/api/refresh", {})
            time.sleep(0.1)
        self.assertEqual(got["REST, not GraphQL"][:2], (1, "confirmed"))
        self.assertEqual(got["ids are UUIDs"], (2, "rejected", "numeric ids"))
        self.assertEqual(self.act("confirm", id="api", n=1)["state"], "failed")  # already confirmed

    def test_verify_criteria_and_done_gate(self):
        r = self.sb.edit("crit", "---\ntitle: Criteria\ndeps: []\ntouches: [frontend]\n---\n## Goal\n\n"
                                 "## Acceptance criteria\n- [ ] login works\n- [ ] image builds\n\n## Notes\n", create=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.act("claim", id="crit")["state"], "ok")
        j = self.act("done", id="crit")
        self.assertEqual(j["state"], "failed")
        self.assertIn("nobody verified", j["output"])
        j = self.act("verify", id="crit", n=1, text="playwright login -> 3 passed")
        self.assertEqual(j["state"], "ok", j["output"])
        self.assertEqual(self.act("verify", id="crit", n=2, text="no docker", skip=True)["state"], "ok")
        self.assertIn("- [x] login works\n  - verified (", self.sb.on_origin("crit"))
        for _ in range(100):
            crit = next((t for t in self.call("/api/state")[1]["board"]["tasks"] if t["id"] == "crit"), None)
            if crit and crit["criteria"][1]["mark"] == "~":
                break
            self.call("/api/refresh", {})
            time.sleep(0.1)
        self.assertEqual([(c["n"], c["mark"], c["text"]) for c in crit["criteria"]],
                         [(1, "x", "login works"), (2, "~", "image builds")])
        self.assertIn("playwright login -> 3 passed", crit["criteria"][0]["evidence"][0])
        self.assertEqual(crit["touches"], ["frontend"])
        self.assertEqual(self.act("release", id="crit")["state"], "ok")

    def test_act_as(self):
        self.assertEqual(self.act("act_as", who="bob")["state"], "ok")
        try:
            j = self.act("claim", id="spec")
            self.assertIn("CLAIMED spec as bob", j["output"])
            self.act("release", id="spec")
        finally:
            self.act("act_as", who="")

    def test_split_removes_its_temp_file(self):
        self.act("claim", id="spec")
        before = set(Path(tempfile.gettempdir()).glob("split-spec-*"))
        j = self.act("split", id="spec", text="## spec-a: A\n- [ ] a\n## spec-b: B\ndeps: spec-a\n- [ ] b\n")
        self.assertEqual(j["state"], "ok", j["output"])
        self.assertIn("deps: [spec-a]", self.sb.on_origin("spec-b"))
        self.assertEqual(set(Path(tempfile.gettempdir()).glob("split-spec-*")), before)


def free_ports(n):
    """A base port with the n ports from it free (the combined dashboard uses --port and the next ones)."""
    import random, socket
    for _ in range(50):
        base = random.randint(20000, 40000)
        socks = []
        try:
            for p in range(base, base + n):
                s = socket.socket()
                socks.append(s)
                s.bind(("127.0.0.1", p))
            return base
        except OSError:
            continue
        finally:
            for s in socks:
                s.close()
    raise RuntimeError("no free ports")


class Summary(unittest.TestCase):
    """The overview numbers and the combined agents list, from a repo dashboard's /api/state."""

    def setUp(self):
        sys.path.insert(0, str(HERE))
        import server as S
        self.S = S

    def state(self):
        t = lambda tid, state, **kw: dict(dict(id=tid, title=tid.upper(), status="todo", state=state, owner="", kind="feature",
                                               hold="", ready=False, lease_end=None), **kw)
        return dict(error=None, fetched_at=100, local=dict(agents=[
            dict(name="agent-1", owner="lap/agent-1", alive=True, status=dict(state="working", task="b", doing="pytest", doing_at=990)),
            dict(name="agent-2", owner="lap/agent-2", alive=False, status=dict(state="working", doing="old")),
        ]), board=dict(ref="origin/main", head="abc", offline_after=180, problems=[], frozen=None, tasks=[
            t("a", "done", status="done", owner="lap/agent-1"),
            t("b", "in_progress", status="in_progress", owner="lap/agent-1"),
            t("c", "stale", status="in_progress", owner="srv/agent-1"),
            t("d", "hold", hold="needs a key"),
            t("e", "todo", ready=True),
            t("f", "dropped", status="dropped"),
            t("g", "todo", kind="chore", ready=True),
            t("h", "inbox", status="inbox"),
        ], agents=[
            dict(owner="lap/agent-1", state="working", task="b", doing="older", updated=900),
            dict(owner="srv/agent-1", state="working", task="c", doing="x", updated=500),  # silent > 180 s: offline
            dict(owner="srv/agent-2", state="working", task="e", doing="tests", updated=995, limits={"five_hour": None}),
            dict(owner="srv/agent-3", state="stopped", task=None, updated=10),  # an old runner, nothing to show
        ]))

    def test_counts_holds_and_stale(self):
        s = self.S.summarize(self.state(), 1000)
        self.assertEqual((s["done"], s["total"]), (1, 5))  # required only: no chore, inbox or dropped
        self.assertEqual(s["counts"], {"done": 1, "in_progress": 1, "stale": 1, "hold": 1, "todo": 1})
        self.assertEqual((s["ready"], s["chores"], s["chores_done"], s["inbox"]), (1, 1, 0, 1))
        self.assertEqual([(h["id"], h["reason"]) for h in s["holds"]], [("d", "needs a key")])
        self.assertEqual([(x["id"], x["owner"]) for x in s["stale"]], [("c", "srv/agent-1")])
        self.assertEqual(s["agents_live"], 2)

    def test_agents_merge_local_and_status_branches(self):
        ag = {a["owner"]: a for a in self.S.repo_agents(self.state(), 1000)}
        self.assertEqual(set(ag), {"lap/agent-1", "lap/agent-2", "srv/agent-1", "srv/agent-2"})
        a1 = ag["lap/agent-1"]  # here and alive: the local status is fresher than the pushed one
        self.assertEqual((a1["here"], a1["alive"], a1["state"], a1["doing"], a1["at"], a1["task"], a1["title"]),
                         (True, True, "working", "pytest", 990, "b", "B"))
        a2 = ag["lap/agent-2"]  # here, not running
        self.assertEqual((a2["here"], a2["alive"], a2["state"], a2["doing"]), (True, False, "stopped", None))
        r1 = ag["srv/agent-1"]  # another machine, silent
        self.assertEqual((r1["here"], r1["alive"], r1["state"], r1["doing"], r1["task"]), (False, False, "offline", None, "c"))
        r2 = ag["srv/agent-2"]
        self.assertEqual((r2["here"], r2["alive"], r2["state"], r2["task"]), (False, True, "working", "e"))

    def test_no_state_yet(self):
        s = self.S.summarize(None, 1000)
        self.assertEqual((s["ok"], s["total"], s["agents"], s["holds"]), (False, 0, [], []))

    def test_starting_is_not_an_error(self):
        r = self.S.Repo("/x/proj", 1, 20)
        s = r.summary(1000)
        self.assertEqual((s["starting"], s["error"], s["ok"]), (True, None, False))
        r.error = "its dashboard stopped (exit 1): not a git repo"
        self.assertFalse(r.summary(1000)["starting"])
        r.state, r.error = self.state(), None
        s = r.summary(1000)
        self.assertEqual((s["starting"], s["ok"], s["name"]), (False, True, "proj"))

    def test_repo_names_qualify_duplicates(self):
        self.assertEqual(self.S.repo_names(["/a/x", "/b/x", "/c/y"]), ["a/x", "b/x", "y"])


class Combined(unittest.TestCase):
    """`server.py --repo A --repo B --repo C`: one overview, a full dashboard per repo, one broken repo."""

    @classmethod
    def setUpClass(cls):
        cls.a, cls.b = Sandbox(), Sandbox()
        cls.b.tasks("hold", "ui", "waits for a decision")
        run("git", "remote", "set-url", "origin", str(cls.b.dir / "gone.git"), cwd=cls.b.clone)  # fetch fails
        cls.c = Path(tempfile.mkdtemp(prefix="tf-dash-plain-"))  # a folder that is not a TFP clone
        cls.port = free_ports(4)
        env = {**os.environ, "TFP_DASHBOARD_TOKEN": "tok"}
        env.pop("TASKS_ROOT", None)
        cls.proc = subprocess.Popen([PY, str(HERE / "server.py"), "--repo", str(cls.a.clone), "--repo", str(cls.b.clone),
                                     "--repo", str(cls.c), "--port", str(cls.port), "--no-browser", "-n", "3600"],
                                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        out = cls.proc.communicate(timeout=10)[0]
        if os.environ.get("TEST_VERBOSE"):
            print(out)
        for d in (cls.a.dir, cls.b.dir, cls.c):
            shutil.rmtree(d, ignore_errors=True)

    def get(self, path, port=None, token="tok"):
        req = urllib.request.Request(f"http://127.0.0.1:{port or self.port}{path}")
        if token:
            req.add_header("X-TFP-Token", token)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                body = r.read()
                return r.status, (json.loads(body) if path.startswith("/api/") else body.decode())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read() or b"{}")

    def overview(self, until):
        ov = None
        for _ in range(300):
            try:
                ov = self.get("/api/overview")[1]
                if until(ov):
                    return ov
            except (urllib.error.URLError, ConnectionError):
                pass
            time.sleep(0.1)
        self.fail(f"overview never got there: {json.dumps(ov, indent=1)[:3000]}")

    def test_overview_lists_every_repo_and_isolates_the_broken_one(self):
        ov = self.overview(lambda o: o["repos"][0]["ok"] and o["repos"][1]["ok"] and o["repos"][2]["error"]
                           and "stopped" in o["repos"][2]["error"])
        a, b, c = ov["repos"]
        self.assertEqual([r["port"] for r in ov["repos"]], [self.port + 1, self.port + 2, self.port + 3])
        self.assertEqual((a["done"], a["total"], a["error"], a["fetch_error"]), (0, 3, None, None))
        self.assertEqual([a["name"], b["name"]], [f"{self.a.dir.name}/proj", f"{self.b.dir.name}/proj"])  # both are "proj"
        self.assertIn("could not fetch", b["fetch_error"])  # offline origin: shown, its last board still there
        self.assertEqual([h["id"] for h in b["holds"]], ["ui"])
        self.assertIn("waits for a decision", b["holds"][0]["reason"])
        self.assertFalse(c["ok"])
        self.assertIn("is not a git repo", c["error"])
        self.assertEqual(ov["agents"], [])

    def test_each_repo_has_its_own_full_board(self):
        ov = self.overview(lambda o: o["repos"][0]["ok"])
        page = self.get("/", port=ov["repos"][0]["port"], token=None)[1]
        self.assertIn('name="tfp-token"', page)
        self.assertNotIn("tfp-mode", page)  # the child is an ordinary single-repo dashboard
        self.assertIn('content="overview"', self.get("/", token=None)[1])

    def test_overview_is_read_only_and_needs_the_token(self):
        self.assertEqual(self.get("/api/overview", token=None)[0], 401)
        self.assertEqual(self.get("/api/state")[0], 404)
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/action", method="POST",
                                     data=b'{"action": "check"}', headers={"X-TFP-Token": "tok"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(e.exception.code, 404)
        e.exception.close()


class SingleRepoUnchanged(unittest.TestCase):
    def test_one_repo_flag_is_the_single_repo_dashboard(self):
        sb = Sandbox()
        port = free_ports(1)
        env = {**os.environ, "TFP_DASHBOARD_TOKEN": "tok"}
        p = subprocess.Popen([PY, str(HERE / "server.py"), "--repo", str(sb.clone), "--port", str(port), "--no-browser"],
                             env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            for _ in range(200):
                try:
                    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/state", headers={"X-TFP-Token": "tok"})
                    with urllib.request.urlopen(req, timeout=10) as r:
                        st = json.loads(r.read())
                    break
                except (urllib.error.URLError, ConnectionError):
                    time.sleep(0.1)
            else:
                self.fail("single-repo dashboard did not start")
            self.assertEqual({t["id"] for t in st["board"]["tasks"]}, {"spec", "api", "ui"})
            self.assertEqual(st["local"]["root"], str(sb.clone.resolve()))
        finally:
            p.terminate()
            p.communicate(timeout=10)
            shutil.rmtree(sb.dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
