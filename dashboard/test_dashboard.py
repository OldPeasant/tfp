#!/usr/bin/env python3
"""Tests for the dashboard server: python dashboard/test_dashboard.py

Each test run builds a throwaway origin + clone with this repo's tasks.py/board.py/agents.py, so nothing
touches your real repo or remote."""
import json, os, shutil, signal, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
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
            t("o", "hold", orphaned=["x", "y"]),  # held by dropped dependencies: no hold text of its own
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
        self.assertEqual((s["done"], s["total"]), (1, 6))  # required only: no chore, inbox or dropped
        self.assertEqual(s["counts"], {"done": 1, "in_progress": 1, "stale": 1, "hold": 2, "todo": 1})
        self.assertEqual((s["ready"], s["chores"], s["chores_done"], s["inbox"]), (1, 1, 0, 1))
        self.assertEqual([(h["id"], h["reason"]) for h in s["holds"]],
                         [("d", "needs a key"), ("o", "depends on dropped x, y")])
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
        # the same path twice, or the same parent/folder in different places: still unique names
        self.assertEqual(self.S.repo_names(["/a/x", "/a/x", "/a/x"]), ["a/x", "a/x (2)", "a/x (3)"])
        self.assertEqual(self.S.repo_names(["/1/b/x", "/2/b/x", "/c/y"]), ["b/x", "b/x (2)", "y"])

    def test_repo_names_suffix_never_takes_another_repos_name(self):
        # 'p/x (2)' is a real repo's name here: the second '/p/x' must skip it
        roots = ["/p/x", "/p/x", "/p/x (2)", "/z/x (2)"]
        names = self.S.repo_names(roots)
        self.assertEqual(names, ["p/x", "p/x (3)", "p/x (2)", "z/x (2)"])
        self.assertEqual(len(set(names)), len(roots))
        self.assertEqual(self.S.repo_names(["/a/x"]), ["x"])  # a single repo: just its folder name

    def test_a_hold_reason_wins_over_dropped_dependencies(self):
        st = dict(board=dict(tasks=[dict(id="k", title="K", status="todo", state="hold", hold="ask legal",
                                         orphaned=["gone"], kind="chore")]))
        self.assertEqual([(h["id"], h["reason"], h["kind"]) for h in self.S.summarize(st, 1000)["holds"]],
                         [("k", "ask legal", "chore")])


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


class FakeChild:
    """Stands in for a repo's own dashboard (the child server.py): records every request, answers /api/state."""

    def __init__(self, state):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        fake = self
        self.state, self.requests = state, []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                fake.requests.append(("GET", self.path, self.headers.get("X-TFP-Token")))
                self.reply(200, fake.state)

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                fake.requests.append(("POST", self.path, self.headers.get("X-TFP-Token")))
                self.reply(202, {"ok": True})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    def wait_for(self, method, path, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            hits = [r for r in self.requests if r[:2] == (method, path)]
            if hits:
                return hits
            time.sleep(0.02)
        raise AssertionError(f"{method} {path} never arrived: {self.requests}")


def board_state(owner="lap/agent-1", hold=None, task="b"):
    """A minimal /api/state of one repo's dashboard (fictitious data)."""
    tasks = [dict(id="a", title="A", status="done", state="done", kind="feature"),
             dict(id=task, title=task.upper(), status="in_progress", state="in_progress", owner=owner, kind="feature")]
    if hold:
        tasks.append(dict(id="h", title="H", status="todo", state="hold", hold=hold, kind="feature"))
    return dict(error=None, fetched_at=1, local=dict(agents=[]), board=dict(
        ref="origin/main", head="abc", offline_after=180, tasks=tasks,
        agents=[dict(owner=owner, state="working", task=task, doing="pytest", updated=995)]))


class RepoChild(unittest.TestCase):
    """Repo: the overview's handle on one child dashboard (start, poll, restart, stop), with fake children."""

    def setUp(self):
        sys.path.insert(0, str(HERE))
        import server as S
        self.S = S
        self.repos = []

    def tearDown(self):
        for r in self.repos:
            r.stop()

    def repo(self, *scripts, port=None, name=None):
        """A Repo whose child runs the given python -c scripts, one per start (the last one again after that)."""
        r = self.S.Repo(tempfile.gettempdir(), port or free_ports(1), 20, name=name)
        starts = []

        def argv():
            starts.append(1)
            return [PY, "-c", scripts[min(len(starts), len(scripts)) - 1]]
        r.argv, r.starts = argv, starts
        self.repos.append(r)
        return r

    def test_a_child_that_exits_keeps_showing_why_until_restart_after(self):
        r = self.repo("print('fatal: not a TFP clone'); raise SystemExit(3)", "import time; time.sleep(60)",
                      name="odd name/x")
        r.RESTART_AFTER = 3600
        r.poll()  # the first poll starts the child
        first = r.proc
        first.wait(10)
        self.assertEqual(Path(r.log).parent, Path(tempfile.gettempdir()))
        self.assertTrue(Path(r.log).name.startswith("tfp-dashboard-odd_name_x-"), r.log)  # no '/' or ' ' in the name
        r.poll()
        self.assertIn("stopped (exit 3)", r.error)
        self.assertIn("fatal: not a TFP clone", r.error)
        s = r.summary(1000)
        self.assertEqual((s["starting"], s["ok"]), (False, False))
        r.poll()  # before RESTART_AFTER: no new child, the error stays
        self.assertIs(r.proc, first)
        self.assertEqual(len(r.starts), 1)
        self.assertIn("exit 3", r.error)
        old_log = r.log
        r.RESTART_AFTER = 0
        r.poll()  # due: started again
        self.assertEqual(len(r.starts), 2)
        self.assertIsNot(r.proc, first)
        self.assertIsNone(r.proc.poll())
        self.assertFalse(Path(old_log).exists())  # the old log is gone, not leaked
        r.poll()  # the new child runs but doesn't answer yet (connection refused): still the last exit's reason
        self.assertIn("exit 3", r.error)
        self.assertIsNone(r.state)
        log = r.log
        r.stop()
        self.assertIsNotNone(r.proc.poll())
        self.assertFalse(Path(log).exists())

    def test_a_starting_child_is_not_an_error(self):
        r = self.repo("import time; time.sleep(60)")
        r.poll()
        r.poll()
        self.assertIsNone(r.error)
        self.assertTrue(r.summary(1000)["starting"])

    def test_poll_reads_the_child_state_with_its_own_token_and_reports_a_lost_child(self):
        fake = FakeChild(board_state(hold="needs a fictitious key"))
        try:
            r = self.repo("import time; time.sleep(60)", port=fake.port)
            r.poll()
            self.assertIsNone(r.error)
            self.assertEqual(fake.requests[-1], ("GET", "/api/state", r.token))
            s = r.summary(1000)
            self.assertEqual((s["ok"], s["starting"], s["done"], s["total"]), (True, False, 1, 3))
            self.assertEqual([h["reason"] for h in s["holds"]], ["needs a fictitious key"])
            polled = r.polled_at
            fake.close()
            r.poll()  # it answered before, now it doesn't: an error, the last board stays
            self.assertIn("does not answer", r.error)
            r.proc.kill()
            r.proc.wait(10)
            r.poll()
            self.assertIn("stopped (exit", r.error)
            s = r.summary(1000)  # its child is gone: its last board and agents are no longer shown as live
            self.assertEqual((s["ok"], s["done"], s["agents"], s["agents_live"], s["polled_at"], s["starting"]),
                             (False, 0, [], 0, polled, False))
            self.assertEqual(self.S.overview([r], 1000)["agents"], [])
        finally:
            fake.close() if fake.srv.socket.fileno() != -1 else None

    def test_a_dead_child_no_longer_counts_its_agents_as_running_until_it_answers_again(self):
        st = board_state()
        st["local"] = dict(agents=[dict(name="agent-2", owner="lap/agent-2", alive=True,
                                        status=dict(state="working", task="b", doing="npm test", updated=999))])
        fake = FakeChild(st)
        try:
            r = self.repo("import time; time.sleep(60)", port=fake.port, name="alpha")
            r.RESTART_AFTER = 3600
            r.poll()
            s = r.summary(1000)
            self.assertEqual((s["ok"], s["agents_live"]), (True, 2))
            self.assertEqual(sorted(a["owner"] for a in self.S.overview([r], 1000)["agents"]),
                             ["lap/agent-1", "lap/agent-2"])
            r.proc.kill()
            r.proc.wait(10)
            r.poll()
            ov = self.S.overview([r], 1000)
            s = ov["repos"][0]
            self.assertEqual((s["ok"], s["starting"], s["agents_live"], s["holds"], s["total"]), (False, False, 0, [], 0))
            self.assertIn("stopped (exit", s["error"])
            self.assertEqual(ov["agents"], [])
            r.poll()  # still before RESTART_AFTER: stays down, no stale board comes back
            self.assertIsNone(r.state)
            r.RESTART_AFTER = 0
            r.poll()  # restarted; the (fake) child answers on the next poll
            self.assertEqual(len(r.starts), 2)
            r.poll()
            s = r.summary(1000)
            self.assertEqual((s["ok"], s["error"], s["agents_live"]), (True, None, 2))
        finally:
            fake.close()

    def test_children_get_no_terminal_and_no_ssh_prompts(self):
        from unittest import mock
        seen = []
        real = subprocess.Popen

        def popen(argv, **kw):
            seen.append(kw)
            return real(argv, **kw)
        r = self.repo("import time; time.sleep(60)")
        cases = [({}, "ssh -o BatchMode=yes"), ({"GIT_SSH_COMMAND": "ssh -i k"}, "ssh -i k -o BatchMode=yes"),
                 ({"GIT_SSH_COMMAND": "ssh -o BatchMode=no"}, "ssh -o BatchMode=no"), ({"GIT_SSH": "/bin/myssh"}, None),
                 ({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.sshCommand", "GIT_CONFIG_VALUE_0": "ssh -p 2222"},
                  "ssh -p 2222 -o BatchMode=yes")]  # core.sshCommand is kept, not overridden
        cases += [({"GIT_SSH": "/bin/myssh", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.sshCommand",
                    "GIT_CONFIG_VALUE_0": "ssh -p 2222"}, "ssh -p 2222 -o BatchMode=yes"),  # git prefers core.sshCommand
                  ({"GIT_SSH_COMMAND": "ssh -obatchmode=yes"}, "ssh -obatchmode=yes")]  # any spelling: not added twice
        for extra, want in cases:
            env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_SSH", "GIT_CONFIG"))}
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")  # no ssh command of the user's own
            with mock.patch.dict(os.environ, dict(env, **extra), clear=True), \
                    mock.patch.object(self.S.subprocess, "Popen", popen):
                r.stop()
                r.start()
            kw = seen[-1]
            self.assertTrue(kw["start_new_session"])
            self.assertEqual((kw["env"].get("GIT_SSH_COMMAND"), kw["env"]["GIT_TERMINAL_PROMPT"]), (want, "0"), extra)
        proc = r.proc
        r.stop()  # its own session: stop() still ends it
        self.assertIsNotNone(proc.poll())

    def test_refresh_repo_forwards_to_the_child_and_wakes_its_poll(self):
        from unittest import mock
        fake = FakeChild(board_state())
        try:
            r = self.S.Repo("/x/proj", fake.port, 20)
            with mock.patch.object(self.S, "time", mock.Mock(sleep=lambda s: None, time=time.time)):
                self.S.refresh_repo(r)
            self.assertEqual(fake.requests, [("POST", "/api/refresh", r.token)])
            self.assertTrue(r.wake.is_set())
            gone = self.S.Repo("/x/gone", free_ports(1), 20)  # a child that doesn't answer: no exception
            self.S.refresh_repo(gone)
            self.assertTrue(gone.wake.is_set())
        finally:
            fake.close()


class OverviewHttp(unittest.TestCase):
    """The overview server in-process, with fake children: refresh forwarding, read-only, auth, agents by repo."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(HERE))
        import server as S
        cls.S = S
        # the same <host>/agent-N name works in both repos
        cls.fakes = [FakeChild(board_state(task="b")), FakeChild(board_state(task="z", hold="pick a licence"))]
        cls.repos = [S.Repo(f"/fict/{n}", f.port, 20) for n, f in zip(("alpha", "beta"), cls.fakes)]
        for r, f in zip(cls.repos, cls.fakes):
            r.state = f.state  # no child process: only the overview's HTTP side is under test
        cls.srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
        cls.srv.daemon_threads = True
        cls.port = cls.srv.server_address[1]
        cls.srv.repos, cls.srv.board, cls.srv.jobs, cls.srv.verbose, cls.srv.token = cls.repos, None, None, False, "tok"
        cls.srv.hosts = {f"127.0.0.1:{cls.port}"}
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        for f in cls.fakes:
            f.close()

    def call(self, path, body=None, token="tok", host=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None)
        if token:
            req.add_header("X-TFP-Token", token)
        if host:
            req.add_header("Host", host)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read() or b"{}")

    def test_refresh_is_forwarded_to_every_repo_with_its_own_token(self):
        n = [len(f.requests) for f in self.fakes]
        self.assertEqual(self.call("/api/refresh", {})[0], 202)
        for f, r, k in zip(self.fakes, self.repos, n):
            f.wait_for("POST", "/api/refresh")
            self.assertEqual([x for x in f.requests[k:] if x[0] == "POST"], [("POST", "/api/refresh", r.token)])
            self.assertNotEqual(r.token, "tok")  # the overview's token is never handed to a child, nor vice versa

    def test_auth_host_and_no_actions(self):
        self.assertEqual(self.call("/api/refresh", {}, token=None)[0], 401)
        self.assertEqual(self.call("/api/refresh", {}, token="wrong")[0], 401)
        self.assertEqual(self.call("/api/overview", host="evil.example:80")[0], 403)
        self.assertEqual(self.call("/api/overview", token="wrong")[0], 401)
        for path in ("/api/action", "/api/agents"):
            self.assertEqual(self.call(path, {"action": "check"})[0], 404, path)
        for path in ("/api/jobs", "/api/state", "/api/tasks/b/text", "/api/agents/agent-1/log"):
            self.assertEqual(self.call(path)[0], 404, path)
        self.assertEqual(self.call("/api/refresh", token="tok", body=None)[0], 404)  # GET: no such endpoint

    def test_agents_are_qualified_by_repo(self):
        code, ov = self.call("/api/overview")
        self.assertEqual(code, 200)
        self.assertEqual([(r["name"], r["port"]) for r in ov["repos"]], [("alpha", self.fakes[0].port), ("beta", self.fakes[1].port)])
        self.assertEqual([(a["repo"], a["port"], a["owner"], a["task"]) for a in ov["agents"]],
                         [("alpha", self.fakes[0].port, "lap/agent-1", "b"), ("beta", self.fakes[1].port, "lap/agent-1", "z")])
        self.assertEqual([[h["reason"] for h in r["holds"]] for r in ov["repos"]], [[], ["pick a licence"]])


class AgentRows(unittest.TestCase):
    """repo_agents: what the combined agents view shows per agent (state, task, last activity, token windows)."""

    def setUp(self):
        sys.path.insert(0, str(HERE))
        import server as S
        self.S = S

    def test_status_branch_details(self):
        lim = {"five_hour": {"utilization": 0.4, "resets_at": 5000}}
        st = dict(board=dict(offline_after=60, tasks=[dict(id="w", title="Work", status="in_progress", owner="srv/agent-5")], agents=[
            "garbage", dict(state="working"),  # malformed entries are skipped
            dict(owner="srv/agent-4", state="blocked", task="w", updated=1),  # blocked: never "offline"
            dict(owner="srv/agent-5", state="waiting", task=None, doing="idle", updated=990, limits=lim),
            dict(owner="srv/agent-6", state="working", task="w", doing="x", doing_at=900, updated=930),  # 70 s > 60
            dict(owner="srv/agent-7", state="finished", task="w", updated=10),  # finished with a task: still listed
        ]))
        ag = {a["owner"]: a for a in self.S.repo_agents(st, 1000)}
        self.assertEqual(set(ag), {"srv/agent-4", "srv/agent-5", "srv/agent-6", "srv/agent-7"})
        self.assertEqual((ag["srv/agent-4"]["state"], ag["srv/agent-4"]["alive"]), ("blocked", True))
        a5 = ag["srv/agent-5"]
        self.assertEqual((a5["task"], a5["title"], a5["limits"], a5["at"], a5["here"]), ("w", "Work", lim, 990, False))
        a6 = ag["srv/agent-6"]
        self.assertEqual((a6["state"], a6["alive"], a6["doing"], a6["at"]), ("offline", False, None, 900))
        self.assertEqual((ag["srv/agent-7"]["state"], ag["srv/agent-7"]["alive"]), ("finished", False))
        self.assertEqual([a["owner"] for a in self.S.repo_agents(st, 1000)][:2], ["srv/agent-4", "srv/agent-5"])  # alive first
        self.assertEqual(self.S.summarize(st, 1000)["agents_live"], 2)

    def test_local_agent_overrides_its_status_branch(self):
        lim_old, lim_new = {"five_hour": {"utilization": 0.9}}, {"five_hour": {"utilization": 0.1}}
        st = dict(board=dict(tasks=[], agents=[dict(owner="lap/agent-1", state="working", task="t", doing="old",
                                                   updated=999, limits=lim_old)]),
                  local=dict(agents=[
                      dict(name="agent-1", owner="lap/agent-1", alive=True,
                           status=dict(state="limited", task="t", doing="waiting for the reset", updated=1000, limits=lim_new)),
                      dict(name="agent-2", alive=True, status=None),  # just started: no status yet, owner falls back to name
                      dict(name="agent-3", owner="lap/agent-3", alive=True, status=None),  # started again: no status yet
                  ]))
        st["board"]["agents"] += [dict(owner="lap/agent-3", state="stopped", task=None, updated=10)]  # its last run's
        ag = {a["owner"]: a for a in self.S.repo_agents(st, 1000)}
        a1 = ag["lap/agent-1"]
        self.assertEqual((a1["state"], a1["doing"], a1["limits"], a1["at"], a1["here"]),
                         ("limited", "waiting for the reset", lim_new, 1000, True))
        a2 = ag["agent-2"]
        self.assertEqual((a2["state"], a2["alive"], a2["here"], a2["task"]), ("starting", True, True, None))
        a3 = ag["lap/agent-3"]  # the old run's pushed 'stopped' (stale too) is not this run's state
        self.assertEqual((a3["state"], a3["alive"], a3["here"]), ("starting", True, True))
        self.assertEqual(self.S.summarize(st, 1000)["agents_live"], 3)  # limited and starting agents are running

    def test_a_restarted_local_agent_is_starting_whatever_its_old_run_pushed(self):
        st = dict(board=dict(offline_after=60, tasks=[dict(id="t", title="T", status="in_progress", owner="lap/agent-2")],
                             agents=[dict(owner="lap/agent-1", state="working", task="t", updated=100),  # silent: offline
                                     dict(owner="lap/agent-2", state="finished", task=None, updated=990),
                                     dict(owner="lap/agent-3", state="stopped", updated=990),
                                     dict(owner="lap/agent-4", state="working", task="t", updated=995)]),
                  local=dict(agents=[
                      dict(name="agent-1", owner="lap/agent-1", alive=True, status=None),
                      dict(name="agent-2", owner="lap/agent-2", alive=True, status=dict(doing="git fetch", updated=1000)),
                      dict(name="agent-3", owner="lap/agent-3", alive=True, status=dict(state="working", task="t")),
                      dict(name="agent-4", owner="lap/agent-4", alive=False, status=None),  # pushed 'working', not running
                  ]))
        ag = {a["owner"]: a for a in self.S.repo_agents(st, 1000)}
        self.assertEqual((ag["lap/agent-1"]["state"], ag["lap/agent-1"]["alive"]), ("starting", True))
        a2 = ag["lap/agent-2"]  # a status without a state: still starting, but its activity is shown
        self.assertEqual((a2["state"], a2["alive"], a2["doing"], a2["at"], a2["task"]), ("starting", True, "git fetch", 1000, "t"))
        self.assertEqual(ag["lap/agent-3"]["state"], "working")  # its own status wins over the pushed 'stopped'
        a4 = ag["lap/agent-4"]
        self.assertEqual((a4["state"], a4["alive"], a4["doing"]), ("stopped", False, None))
        self.assertEqual(self.S.summarize(st, 1000)["agents_live"], 3)

    def test_overview_without_repos_state(self):
        r = self.S.Repo("/fict/empty", 1, 20)
        ov = self.S.overview([r], now=1000)
        self.assertEqual((ov["now"], ov["agents"], ov["repos"][0]["starting"]), (1000, [], True))


def push_status(clone, owner, **status):
    """Publish status.json on refs/heads/status/<owner> like agents.py does (fictitious agent)."""
    data = json.dumps(dict(owner=owner, **status))
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], input=data, cwd=clone, capture_output=True, text=True).stdout.strip()
    tree = subprocess.run(["git", "mktree"], input=f"100644 blob {blob}\tstatus.json\n", cwd=clone, capture_output=True,
                          text=True).stdout.strip()
    commit = run("git", "commit-tree", tree, "-m", f"status {owner}", cwd=clone).stdout.strip()
    run("git", "push", "-q", "-f", "origin", f"{commit}:refs/heads/status/{owner}", cwd=clone)


class CombinedAgents(unittest.TestCase):
    """End to end: agents from status branches and from this machine's agents state file, stale tasks, refresh
    forwarded to the repo dashboards, and children stopped with the overview."""

    @classmethod
    def setUpClass(cls):
        cls.a, cls.b = Sandbox(), Sandbox()
        now = int(time.time())
        env = {**cls.a.env, "TASK_LEASE": "1", "TASK_OWNER": "srv/agent-8"}
        run(PY, "tasks.py", "claim", "spec", cwd=cls.a.clone, env=env)  # its lease ends in 1 s: stale
        claimed = time.time()
        push_status(cls.a.clone, "srv/agent-9", state="working", task="spec", doing="pytest -k api", doing_at=now,
                    updated=now, limits={"five_hour": {"utilization": 0.25, "resets_at": now + 3600}})
        push_status(cls.a.clone, "srv/agent-3", state="working", task="api", doing="x", updated=now - 3600)  # offline
        cls.dead = subprocess.Popen([PY, "-c", "pass"])
        cls.dead.wait()
        for sb, agents in ((cls.a, {"agent-1": dict(pid=os.getpid(), owner="lap/agent-1")}),
                           (cls.b, {"agent-1": dict(pid=os.getpid(), owner="lap/agent-1"),
                                    "agent-2": dict(pid=cls.dead.pid, owner="lap/agent-2")})):
            base = sb.dir / "proj-agents"
            (base / "logs").mkdir(parents=True)
            (base / "agents.json").write_text(json.dumps(agents))
            (base / "logs" / "agent-1.status.json").write_text(json.dumps(dict(
                owner="lap/agent-1", state="working", task=None, doing=f"editing in {sb.dir.name}", doing_at=now, updated=now)))
        time.sleep(max(0, claimed + 2.1 - time.time()))  # the lease (whole seconds) has ended before the board is read
        cls.port = free_ports(3)
        env = {**os.environ, "TFP_DASHBOARD_TOKEN": "tok"}
        env.pop("TASKS_ROOT", None)
        cls.proc = subprocess.Popen([PY, str(HERE / "server.py"), "--repo", str(cls.a.clone), "--repo", str(cls.b.clone),
                                     "--port", str(cls.port), "--no-browser", "-n", "3600"],
                                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    @classmethod
    def tearDownClass(cls):
        if cls.proc.poll() is None:
            cls.proc.terminate()
        out = cls.proc.communicate(timeout=20)[0]
        if os.environ.get("TEST_VERBOSE"):
            print(out)
        for d in (cls.a.dir, cls.b.dir):
            shutil.rmtree(d, ignore_errors=True)

    get = Combined.get

    def post(self, path):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method="POST", data=b"{}",
                                     headers={"X-TFP-Token": "tok"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status

    def overview(self, until):
        ov = None
        for i in range(400):
            try:
                ov = self.get("/api/overview")[1]
                if until(ov):
                    return ov
                if i % 5 == 4 and any(r["starting"] for r in ov["repos"]):
                    self.post("/api/refresh")  # wakes the poll of a repo whose dashboard didn't answer yet
            except (urllib.error.URLError, ConnectionError):
                pass
            time.sleep(0.1)
        self.fail(f"overview never got there: {json.dumps(ov, indent=1)[:3000]}")

    def ready(self, o):
        return all(r["ok"] for r in o["repos"])

    def test_1_agents_of_all_repos_from_status_branches_and_this_machine(self):
        ov = self.overview(self.ready)
        a, b = ov["repos"]
        rows = {(x["repo"], x["owner"]): x for x in ov["agents"]}
        self.assertEqual(set(rows), {(a["name"], "lap/agent-1"), (a["name"], "srv/agent-9"), (a["name"], "srv/agent-3"),
                                     (b["name"], "lap/agent-1"), (b["name"], "lap/agent-2")})
        remote = rows[(a["name"], "srv/agent-9")]  # another machine: what its status branch says
        self.assertEqual((remote["here"], remote["alive"], remote["state"], remote["task"], remote["title"], remote["doing"]),
                         (False, True, "working", "spec", "Spec", "pytest -k api"))
        self.assertEqual(remote["limits"]["five_hour"]["utilization"], 0.25)
        self.assertEqual(remote["port"], a["port"])
        off = rows[(a["name"], "srv/agent-3")]
        self.assertEqual((off["state"], off["alive"], off["doing"]), ("offline", False, None))
        for repo in (a, b):  # the same name in both repos, each with its own activity
            here = rows[(repo["name"], "lap/agent-1")]
            self.assertEqual((here["here"], here["alive"], here["state"]), (True, True, "working"))
            self.assertEqual(here["doing"], f"editing in {Path(repo['root']).parent.name}")
        gone = rows[(b["name"], "lap/agent-2")]
        self.assertEqual((gone["here"], gone["alive"], gone["state"]), (True, False, "stopped"))
        self.assertEqual((a["agents_live"], b["agents_live"]), (2, 1))

    def test_2_stale_tasks_are_listed(self):
        ov = self.overview(self.ready)
        a = ov["repos"][0]
        self.assertEqual([(s["id"], s["owner"]) for s in a["stale"]], [("spec", "srv/agent-8")])
        self.assertEqual(a["counts"].get("stale"), 1)
        self.assertEqual(ov["repos"][1]["stale"], [])

    def test_3_refresh_on_the_overview_refreshes_each_repo_board(self):
        self.overview(self.ready)
        self.b.tasks("hold", "api", "fictitious licence question")  # pushed; the child (fetch every hour) doesn't know yet
        time.sleep(0.5)
        self.assertEqual(self.get("/api/overview")[1]["repos"][1]["holds"], [])
        self.assertEqual(self.post("/api/refresh"), 202)
        ov = self.overview(lambda o: o["repos"][1]["holds"])
        self.assertEqual([(h["id"], h["reason"]) for h in ov["repos"][1]["holds"]], [("api", "fictitious licence question")])

    def own_overview(self, **popen):
        """Starts a second combined dashboard on fresh ports and waits until it serves: (proc, port, overview, new logs).
        Cleanup stops it with SIGTERM first, so even a failing test doesn't leave its repo dashboards running."""
        self.overview(self.ready)  # the shared overview's logs exist already: only the new ones count below
        glob = lambda: set(Path(tempfile.gettempdir()).glob(f"tfp-dashboard-{self.a.dir.name}_proj-*.log"))
        before = glob()
        port = free_ports(3)
        env = {**os.environ, "TFP_DASHBOARD_TOKEN": "tok"}
        env.pop("TASKS_ROOT", None)
        proc = subprocess.Popen([PY, str(HERE / "server.py"), "--repo", str(self.a.clone), "--repo", str(self.b.clone),
                                 "--port", str(port), "--no-browser", "-n", "3600"],
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **popen)
        self.addCleanup(self.stop_own, proc)
        ov = None
        for _ in range(400):
            try:
                ov = self.get("/api/overview", port=port)[1]
                if all(r["ok"] for r in ov["repos"]):
                    break
            except (urllib.error.URLError, ConnectionError):
                pass
            time.sleep(0.1)
        else:
            self.fail(f"overview never got ready: {json.dumps(ov)[:2000]}")
        logs = glob() - before
        self.assertEqual(len(logs), 1)
        return proc, port, ov, logs

    @staticmethod
    def stop_own(proc):
        """SIGTERM first, so atexit stops the children (they run in their own sessions); SIGKILL only as a fallback."""
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
        proc.communicate(timeout=20)

    def assert_children_gone(self, ov, logs):
        import socket
        for r in ov["repos"]:
            with socket.socket() as s:
                self.assertNotEqual(s.connect_ex(("127.0.0.1", r["port"])), 0, f"{r['name']} still serves")
        self.assertFalse(any(p.exists() for p in logs))

    @unittest.skipUnless(hasattr(signal, "SIGHUP"), "no SIGHUP on this platform")
    def test_8_closing_the_terminal_stops_every_repo_dashboard(self):
        """SIGHUP (terminal or ssh session closed) cleans up like SIGTERM: the children run in their own sessions."""
        proc, _, ov, logs = self.own_overview()
        proc.send_signal(signal.SIGHUP)
        proc.wait(20)
        self.assert_children_gone(ov, logs)

    @unittest.skipUnless(hasattr(signal, "SIGHUP"), "no SIGHUP on this platform")
    def test_8_nohup_keeps_every_repo_dashboard_running_when_the_terminal_closes(self):
        """Started with `nohup` (SIGHUP ignored), the overview outlives the terminal; SIGTERM still stops it all."""
        proc, port, ov, logs = self.own_overview(preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN))
        proc.send_signal(signal.SIGHUP)
        time.sleep(0.5)
        self.assertIsNone(proc.poll(), "the overview exited on an ignored SIGHUP")
        self.assertEqual(len(self.get("/api/overview", port=port)[1]["repos"]), 2)
        proc.terminate()
        proc.wait(20)
        self.assert_children_gone(ov, logs)

    def test_9_stopping_the_overview_stops_every_repo_dashboard(self):
        import socket
        ov = self.overview(self.ready)
        logs = set(Path(tempfile.gettempdir()).glob(f"tfp-dashboard-{self.a.dir.name}_proj-*.log"))
        self.assertEqual(len(logs), 1)
        self.proc.terminate()
        self.proc.wait(20)
        for r in ov["repos"]:
            with socket.socket() as s:
                self.assertNotEqual(s.connect_ex(("127.0.0.1", r["port"])), 0, f"{r['name']} still serves")
        self.assertFalse(any(p.exists() for p in logs))


if __name__ == "__main__":
    unittest.main(verbosity=2)
