#!/usr/bin/env python3
"""agents.py - run N AI agents against the git task board. Stdlib only.

  python agents.py start 4            # 4 agents, each in its own clone, in the background
  python agents.py status             # who is alive, what they own, last log line
  python agents.py logs 2             # tail agent-2's log
  python agents.py stop              # now: ends the sessions (their tasks stay claimed)
  python agents.py stop --finish     # gently: no new tasks, finish the current ones, then exit
  python agents.py triage [--once]   # triage runner: a proposal for each new inbox item (a human confirms)

Each agent loops: pull -> (resume own in_progress task | claim best ready task) -> work -> done,
one fresh agent session per task, until every task is done. Needs an 'origin' remote.

Leases: claims are owned as <host>/agent-N and carry a lease (--lease, default 1200 s). While the
runner is alive it renews the lease every lease/4 s from a separate clone (<agent>.hb) and backs up the
agent's commits to origin/wip/<task>. If a machine dies, its lease runs out and another agent takes the
task over, starting from wip/<task>. If a runner finds its task was taken over (e.g. the laptop slept),
it kills the session and parks the local work on a lost/<time> branch in its clone, so it never reaches
main.

Usage limits: when a session fails with a usage limit (or 3 sessions fail in a row), the runner
releases its task (work saved to wip/<task>, a note says why) so agents on other machines continue it,
then waits until the limit resets (the time Claude reports, else --limit-wait) and carries on.

Task budget: after --task-budget sessions (default 2, ~30 min each) on one task, the next session is a
review: the agent must run `done` if that is all that is left, extend it once (nearly done), split it into
subtasks, hand it to another agent (release with a handoff note) or, only if a person is really needed,
put it on hold. A review that decides nothing releases the task too: being over budget alone never needs
a human. Releases are counted, so a task nobody can finish still ends up on hold after a few (tasks.py
MAX_RELEASES). The runner then
prefers other ready tasks for a while (--avoid, default 300 s) instead of reclaiming the one it gave up.

Push failures: when the remote keeps refusing a task's pushes (e.g. a token without `workflow` scope,
so GitHub rejects .github/workflows/*), tasks.py prints PUSH FAILED. If the task can't be given back
(release/hold fail) or `done` fails to push the same way in 3 sessions in a row, the runner starts no more
sessions on it: state `blocked` with the error in the status, and it retries the release every
--blocked-retry s (default 1800) until the push works again or a human takes the task away. A task blocked
by `done` is put on hold instead of released, so it can't come back to the same refused push; a refused `hold`
of the agent is retried as that hold, with its reason.

Chores (`kind: chore`, optional extras): never before required work, and only with spare tokens. The
runner records the latest `rate_limit_event` of each session (utilization and reset of the five-hour and
seven-day windows; shown by `status`) and takes a new chore only if, in both windows, it is on or under
pace (utilization <= elapsed share of the window) and keeps a reserve (25% while required tasks are open,
5% after); else sessions get TASK_NO_CHORES=<reason>. No numbers yet: allowed. A running chore is never
interrupted. Chores don't keep a runner waiting or alive on their own: once all required tasks are done
it waits for a chore it may take, and exits when none is ready or in progress.

Live status: the runner reads the agent's output as it streams, turns each step into a one-line
"doing" (e.g. `$ make check`, `editing backend/auth.py`), and force-pushes it every ~10-60 s as a
one-commit branch status/<host>/agent-N. `python tasks.py watch` shows these on any machine; main's
history is not touched.

Runs on Linux, macOS and Windows (on Windows: Git for Windows and Claude Code's native claude.exe).

Agent command (default: Claude Code headless). Override with --cmd or AGENT_CMD; the prompt is
appended as the last argument. --yolo adds --dangerously-skip-permissions: agents can then run
ANY command on this machine unattended, so use a VM/container.
"""
import argparse, json, math, os, re, shlex, shutil, signal, socket, subprocess, sys, time
sys.dont_write_bytecode = True  # importing tasks.py must not litter clones with __pycache__
from pathlib import Path

WINDOWS = os.name == "nt"
if WINDOWS and not sys.flags.utf8_mode:  # UTF-8 for files, logs, git output and every child process
    os.environ["PYTHONUTF8"] = "1"
    try:
        sys.exit(subprocess.call([sys.executable, *sys.argv]))
    except KeyboardInterrupt:
        sys.exit(130)

HERE = Path(__file__).resolve().parent
STREAM = "--output-format stream-json --verbose"  # one JSON event per step, so we can see progress live
# --settings: the agents' allow/deny rules live in their own file, which Claude Code never loads by itself,
# so a human's Claude session in the same checkout isn't bound by them (e.g. the agents' `git push` deny)
AGENT_SETTINGS = ".claude/agent-settings.json"
LEGACY_SETTINGS = ".claude/settings.json"  # projects set up before agent-settings.json existed
DEFAULT_CMD = f"claude -p {STREAM} --permission-mode acceptEdits --settings {AGENT_SETTINGS}"
YOLO_CMD = f"claude -p {STREAM} --dangerously-skip-permissions"
CLAIMED = re.compile(r"CLAIMED (\S+) as ")
LIMIT = re.compile(r"(usage|rate|session|weekly|5-hour)[ -]limit|limit (reached|exceeded)|hit your limit|"
                   r"too many requests|\b429\b", re.I)

PROMPT = """You are {name}, one of several AI agents building this project in parallel. Other agents work
at the same time in their own clones; git (origin) is the shared source of truth.
Read AGENTS.md and follow the task protocol exactly (python tasks.py ...).
{job}
Commit often: your commits are backed up so another agent can continue if this machine dies. Never
`git push` yourself (done does it). Run `git pull --rebase` every few commits so conflicts stay small; on a conflict follow AGENTS.md
"Merge conflicts". If a tasks.py command prints LOST, or REFUSED because the task is not yours, stop
immediately.
Nobody answers questions at night: when something is unclear, choose the most reasonable option, record it
with `python tasks.py assume <id> "<what you assumed and why>"`, and carry on.
Do exactly ONE task, then stop. Before finishing, verify each acceptance criterion by actually running
what it names and record it: `python tasks.py verify <id> <n> "<what you ran> -> <result>"` (AGENTS.md
"Evidence"; a test that was found but not run is no evidence). Finish with `python tasks.py done <id>`: it merges the latest main,
runs the project check on the result and pushes; you are finished only when it prints DONE. If you cannot finish, commit what you
have and run `python tasks.py release <id> --note "<what is done, what blocks>"` (your commits then go
to wip/<id>, not main)."""
JOB_RESUME = ("You already own task `{id}` (in_progress) from an earlier session: continue it, do not claim another. "
              "Read it with `python tasks.py show {id}` (on a board migrated to branch `board`, main has no tasks/).")
JOB_CONFLICT = ("\nYour clone is in the middle of an unfinished {op} with conflicts in: {files}. Resolve it first "
                "(AGENTS.md \"Merge conflicts\"): `git status` shows where you are.")
REVIEW = """You are {name}, one of several AI agents building this project in parallel (see AGENTS.md).
You have spent {n} sessions (about {mins} min) on task `{id}` without finishing it. That is longer than
a task should take, so do NOT continue implementing in this session. Instead:
1. Commit your current work (never git push).
2. Assess honestly: read the task (`python tasks.py show {id}`) and `git log`, work out what is done and what is left, run the check.
3. Choose exactly one, run it, then stop:
   - Finished (every acceptance criterion is verified, and the evidence `done` needs is committed):
     `python tasks.py done {id}`. Never hand off a task whose only remaining step is `done`. If `done`
     refuses or its check fails for a reason you cannot fix in a few minutes, choose another option
{extend}   - Too big: write the remaining work as 2-6 subtasks into a file (format: AGENTS.md "Too big or
     stuck"), then `python tasks.py split {id} --from <file> --note "<what is done so far>"`
   - Hand off (the task is still valid and resumable, e.g. only the final review or a small fix is
     left, but splitting it would be artificial): `python tasks.py release {id} --note "<what is done,
     exactly what is left>"`; another agent continues from your commits
   - Stuck, ONLY if a person is really needed (unclear requirement, missing dependency, a decision is
     needed, the check fails for reasons outside this task): `python tasks.py hold {id} "<what a human
     must decide or do>"`. Taking longer than planned is not a reason to hold.
If you choose nothing, the task is released for another agent with a generic note."""
AGENT_SESSION = "TASK_AGENT_SESSION"  # set in every agent session: tasks.py accept/merge/close refuse (tasks.AGENT_SESSION)
TRIAGE_ROLE = "templates/claude-agents/triage.md"  # the triage agent's prompt; a project's .claude/agents/triage.md wins
REVIEW_EXTEND = ('   - Nearly done (one more session will finish it): '
                 '`python tasks.py extend {id} --note "<what is left>"`\n')
PUSH_FAIL_SESSIONS = 3  # sessions in a row whose `done` fails with the same push error: then blocked
JOB_CLAIMED = "\nThe runner claimed it for you just now (difficulty {d}); `tasks.py claim` said:\n{said}"
# Models: the runner claims a task itself, then runs the session on the model for the task's difficulty (one
# place: MODEL_MAP, overridable with --model-map). --models lists the models this agent may use; tasks.py reads
# them from AGENT_MODELS to pick fitting tasks (and to keep difficulty-4 tasks for agents with a level-4 model).
DEFAULT_MODELS = "haiku,sonnet,opus"
MODEL_MAP = {1: "haiku", 2: "sonnet", 3: "opus", 4: "claude-fable-5-1"}  # difficulty -> `claude --model` value
MODEL_ALIASES = ("haiku", "sonnet", "opus", "fable")  # bare names in --models: they only select a level


def model_map(spec, base=MODEL_MAP):
    """`base` (MODEL_MAP) with the overrides of --model-map ("1=haiku,4=claude-fable-5-1"); exits on a malformed
    one. With base={} only the overrides."""
    out = dict(base)
    for part in filter(None, (p.strip() for p in (spec or "").split(","))):
        k, _, v = part.partition("=")
        if k.strip() not in ("1", "2", "3", "4") or not v.strip():
            sys.exit(f"bad --model-map entry '{part}': want <difficulty 1-4>=<model>, e.g. 4=claude-fable-5-1")
        out[int(k)] = v.strip()
    return out


def model_list(spec, level):
    """The model names of --models ("haiku,sonnet,opus"); exits if one has no known level (`level`: tasks.model_level)."""
    models = [m.strip() for m in (spec or "").split(",") if m.strip()]
    bad = [m for m in models if not level(m)]
    if not models or bad:
        sys.exit(f"bad --models '{spec}': want a comma-separated list of haiku, sonnet, opus, fable (or full model "
                 f"names containing one of them)" + (f"; unknown: {', '.join(bad)}" if bad else ""))
    return models


def session_model(difficulty, models, mapping, level, overridden=()):
    """The `--model` for a task of `difficulty`: the level the difficulty asks for if the agent has a model of it,
    else the nearest stronger level it has, else its strongest. That level's full model name from --models (not a
    bare alias such as "opus") if the agent has one, unless --model-map sets the level (`overridden`); else
    mapped through `mapping` (MODEL_MAP)."""
    have = sorted({level(m) for m in models} - {None})
    lv = difficulty if difficulty in have else next((l for l in have if l > difficulty), have[-1])
    named = [m for m in models if level(m) == lv and m.strip().lower() not in (*MODEL_ALIASES, str(lv))]
    return named[0] if named and lv not in overridden else mapping[lv]


def has_model_flag(cmd):
    """True if an agent command line already chooses a model (--model x / --model=x): the runner adds none."""
    return any(x == "--model" or x.startswith("--model=") for x in shlex.split(cmd, posix=not WINDOWS))


def sh(*a, cwd=None, env=None):
    return subprocess.run(a, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def git_in(cwd, data, *a):
    """git with data on stdin, as bytes: text-mode pipes would turn \n into \r\n on Windows."""
    return subprocess.run(["git", *a], cwd=cwd, input=data.encode(), capture_output=True).stdout.decode().strip()


def one_line(s, n=140):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[:n - 1] + "\u2026"


def tool_doing(name, inp, clone):
    def rel(p):
        try:
            return os.path.relpath(p, clone) if p and os.path.isabs(p) else (p or "")
        except ValueError:  # Windows: another drive
            return p
    if name == "Bash":
        return "$ " + one_line(inp.get("command", ""))
    if name in ("Edit", "MultiEdit", "Write", "NotebookEdit"):
        return "editing " + rel(inp.get("file_path") or inp.get("notebook_path"))
    if name == "Read":
        return "reading " + rel(inp.get("file_path"))
    if name in ("Grep", "Glob"):
        return "searching " + one_line(inp.get("pattern", ""))
    if name == "TodoWrite":
        now = [t.get("content", "") for t in inp.get("todos") or [] if t.get("status") == "in_progress"]
        return "plan: " + one_line(now[0] if now else f"{len(inp.get('todos') or [])} steps")
    if name in ("Task", "Agent"):
        return "subagent: " + one_line(inp.get("description", ""))
    if name in ("WebFetch", "WebSearch"):
        return "web: " + one_line(inp.get("url") or inp.get("query") or "")
    return name


def limit_info(text):
    """(message, reset time as epoch or None) if a failed session's last output says we hit a usage
    limit. Understands 'limit reached|<epoch>' and '... resets 3pm' / 'resets at 15:40'."""
    hits = [l for l in text.splitlines()[-40:] if LIMIT.search(l)]
    if not hits:
        return None
    line = hits[-1]
    msg = (describe(line, ".")[0] or one_line(line)).removeprefix("failed: ")
    m = re.search(r"limit reached\|(\d{9,11})", line)
    if m:
        return msg, int(m.group(1))
    m = re.search(r"resets?\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*([ap]m)?\b", line, re.I)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
        h = h % 12 + (12 if ap == "pm" else 0) if ap else h
        if h < 24 and mi < 60:
            t = time.localtime()
            reset = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, h, mi, 0, 0, 0, -1))
            return msg, int(reset if reset > time.time() else reset + 86400)
    return msg, None


LIMIT_WINDOWS = {"five_hour": 5 * 3600, "seven_day": 7 * 86400}  # Claude's usage windows: name -> length (s)
RESERVE_OPEN, RESERVE_DONE = 0.25, 0.05  # share of each window kept for required work (open / all done)


def rate_limits(line):
    """A stream-json `rate_limit_event` line -> {window: {utilization, resetsAt}} for the windows it names
    (LIMIT_WINDOWS), else None. Other agent CLIs (--cmd) don't emit it: no numbers."""
    try:
        ev = json.loads(line)
        if not isinstance(ev, dict) or ev.get("type") != "rate_limit_event":
            return None
        wins = (ev.get("rate_limit_info") or {}).get("unifiedWindows") or {}
        return clean_limits(wins)
    except (ValueError, TypeError, AttributeError):
        return None


def limit_window(w):
    """{utilization, resetsAt} of one usage window if it has finite numbers for both, else None."""
    try:
        u, r = float(w["utilization"]), float(w["resetsAt"])
    except (KeyError, ValueError, TypeError, OverflowError):
        return None
    return {"utilization": u, "resetsAt": int(r)} if math.isfinite(u) and math.isfinite(r) else None


def clean_limits(limits):
    """The well-formed LIMIT_WINDOWS of limits (an event's windows, or what logs/<agent>.status.json holds:
    any shape), else None. A bad window is dropped, the others are kept."""
    if not isinstance(limits, dict):
        return None
    out = {k: limit_window(limits.get(k)) for k in LIMIT_WINDOWS}
    return {k: w for k, w in out.items() if w} or None


def chore_budget(limits, required_open, now=None):
    """Why this account's tokens allow no new chore now (None: they do). Per window,
    elapsed = 1 - time_to_reset / window_length; a chore needs utilization <= elapsed (on or under pace: the
    rest would expire unused at the reset) and utilization <= 1 - reserve (25% kept while required tasks are
    open, 5% once all are done). A window without numbers, or whose reset has passed (a fresh window, whose
    numbers we don't know yet), doesn't restrict. Required tasks are never gated by this."""
    now = time.time() if now is None else now
    reserve = RESERVE_OPEN if required_open else RESERVE_DONE
    for k, length in LIMIT_WINDOWS.items():
        w = (limits or {}).get(k)
        if not w or w["resetsAt"] <= now:
            continue
        u, elapsed = w["utilization"], 1 - min(w["resetsAt"] - now, length) / length
        if u > 1 - reserve:
            return (f"{k} window {u:.0%} used, over the {1 - reserve:.0%} left after the {reserve:.0%} reserve"
                    f"{' for open required tasks' if required_open else ''}")
        if u > elapsed:
            return f"{k} window {u:.0%} used at {elapsed:.0%} of the window: over pace"
    return None


def time_left(ts, now=None):
    """'2h05m' / '3d04h' until epoch ts."""
    s = max(0, int(ts - (time.time() if now is None else now)))
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    return f"{d}d{h:02d}h" if d else f"{h}h{m:02d}m"


def limits_line(limits, now=None):
    """'5h 42% (reset in 2h10m), 7d 13% (reset in 4d03h)' for `status`; '' without numbers. A window whose
    reset has passed shows as '5h reset': its new numbers are unknown until the next rate_limit_event."""
    names, now = {"five_hour": "5h", "seven_day": "7d"}, time.time() if now is None else now
    return ", ".join(f"{names[k]} reset" if w["resetsAt"] <= now else
                     f"{names[k]} {w['utilization']:.0%} (reset in {time_left(w['resetsAt'], now)})"
                     for k, w in (clean_limits(limits) or {}).items())


def describe(line, clone):
    """One line of agent output -> (doing, final_result). Understands Claude Code's stream-json events;
    any other output (a custom --cmd) is shown as plain text."""
    line = line.strip()
    if not line:
        return None, None
    try:
        ev = json.loads(line)
    except ValueError:
        return one_line(line), None
    if not isinstance(ev, dict):
        return None, None
    if ev.get("type") == "result":
        r = one_line(ev.get("result") or ev.get("subtype") or "")
        if ev.get("is_error") or ev.get("subtype", "success") != "success":
            return "failed: " + r, None  # no final result: the runner backs off (rate limit, API error)
        return ("finished: " + r if r else None), r
    if ev.get("type") != "assistant":
        return None, None
    for c in reversed((ev.get("message") or {}).get("content") or []):
        if c.get("type") == "tool_use":
            return tool_doing(c.get("name", ""), c.get("input") or {}, clone), None
        if c.get("type") == "text" and c.get("text", "").strip():
            return "\u00bb " + one_line(c["text"]), None
    return None, None


def repo_root():
    p = sh("git", "rev-parse", "--show-toplevel")
    if p.returncode:
        sys.exit("run this inside your project's git repo")
    return Path(p.stdout.strip())


def base_dir(root):
    return root.parent / f"{root.name}-agents"


def state_file(root):
    return base_dir(root) / "agents.json"


def host(a=None):
    return getattr(a, "host", None) or os.environ.get("AGENT_HOST") or socket.gethostname().split(".")[0]


# ---------- processes (POSIX: sessions + signals; Windows: process groups + taskkill) ----------
def alive(pid):
    if WINDOWS:  # os.kill(pid, 0) would *terminate* the process on Windows
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def detached(breakaway=False):
    """Popen kwargs for a child that has its own process group and survives this terminal closing."""
    if not WINDOWS:
        return dict(start_new_session=True)
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    return dict(creationflags=flags | (subprocess.CREATE_BREAKAWAY_FROM_JOB if breakaway else 0))


def kill_tree(pid):
    """Stop a process and everything it started (the agent session: claude + its git, tests, servers)."""
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(pid, signal.SIGTERM)
        except OSError:
            pass


def stop_flag(base, name):
    return base / "logs" / f"{name}.stop"


def finish_flag(base, name):
    """`stop --finish`: claim nothing new, exit once we hold no task."""
    return base / "logs" / f"{name}.finish"


def agent_argv(cmd, prompt, model=None):
    """The session's argv: cmd, `--model <model>` (unless cmd chooses one itself), then the prompt."""
    argv = shlex.split(cmd, posix=not WINDOWS)
    if WINDOWS:
        argv = [x[1:-1] if len(x) > 1 and x[0] == x[-1] == '"' else x for x in argv]
    argv[0] = shutil.which(argv[0]) or argv[0]  # Windows: finds claude.exe (PATHEXT)
    return [*argv, *(["--model", model] if model and not has_model_flag(cmd) else []), prompt]


def default_cmd(root):
    """The default agent command for the repo at `root`, with the agents' settings file: AGENT_SETTINGS, else
    (older projects) LEGACY_SETTINGS plus a one-line hint to rename it. Exits with a message if neither exists."""
    if (root / AGENT_SETTINGS).is_file():
        return DEFAULT_CMD
    if (root / LEGACY_SETTINGS).is_file():
        print(f"hint: agents use {LEGACY_SETTINGS}, which also binds your own Claude sessions here; rename it: "
              f"git mv {LEGACY_SETTINGS} {AGENT_SETTINGS} (then commit and push)")
        return DEFAULT_CMD.replace(AGENT_SETTINGS, LEGACY_SETTINGS)
    sys.exit(f"missing {AGENT_SETTINGS}: the agents' permission rules (SETUP.md A.5). Commit and push it, "
             f"or pass --cmd / --yolo")


# ---------- launcher ----------
def cmd_start(a):
    root = repo_root()
    origin = sh("git", "remote", "get-url", "origin", cwd=root).stdout.strip()
    if not origin:
        sys.exit("no 'origin' remote: agents share state through it. Push the repo first.")
    if sh("git", "status", "--porcelain", cwd=root).stdout.strip():
        sys.exit("uncommitted changes: commit and push first, agents clone from origin")
    ahead = sh("git", "rev-list", "--count", "@{u}..HEAD", cwd=root)
    if ahead.returncode:
        sys.exit("branch has no upstream: run `git push -u origin <branch>` first")
    if ahead.stdout.strip() != "0":
        sys.exit("unpushed commits: git push first, agents clone from origin")
    if not (root / "tasks.py").exists() or not (list((root / "tasks").glob("*.md")) or on_board_branch(root)):
        sys.exit("need tasks.py and tasks/*.md committed in the repo (or on branch board: tasks.py board init)")
    branch = sh("git", "rev-parse", "--abbrev-ref", "HEAD", cwd=root).stdout.strip()
    models = ",".join(model_list(a.models, import_tasks(HERE).model_level))
    model_map(a.model_map)  # validate before anything starts
    cmd = a.cmd or os.environ.get("AGENT_CMD") or (YOLO_CMD if a.yolo else default_cmd(root))
    base = base_dir(root)
    (base / "logs").mkdir(parents=True, exist_ok=True)
    st = json.loads(state_file(root).read_text()) if state_file(root).exists() else {}
    for i in range(a.first, a.first + a.n):
        name = f"agent-{i}"
        owner = f"{host(a)}/{name}"  # unique across machines: the claim owner and git author
        if name in st and alive(st[name]["pid"]):
            print(f"{name} already running (pid {st[name]['pid']})")
            continue
        clone = base / name
        if not clone.exists():
            p = sh("git", "clone", "-b", branch, origin, str(clone))
            if p.returncode:
                sys.exit(p.stderr)
        sh("git", "config", "user.name", owner, cwd=clone)
        sh("git", "config", "user.email", f"{name}@agents.local", cwd=clone)
        stop_flag(base, name).unlink(missing_ok=True)
        finish_flag(base, name).unlink(missing_ok=True)
        log = open(base / "logs" / f"{name}.log", "a", encoding="utf-8")
        argv = [sys.executable, str(Path(__file__).resolve()), "run", name, str(clone), "--owner", owner,
                "--cmd", cmd, "--timeout", str(a.timeout), "--lease", str(a.lease), "--limit-wait", str(a.limit_wait),
                "--task-budget", str(a.task_budget), "--avoid", str(a.avoid), "--blocked-retry", str(a.blocked_retry),
                "--models", models, "--model-map", a.model_map or ""]
        io = dict(stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        try:  # Windows: leave the terminal's job object too, if allowed, so closing the terminal is safe
            proc = subprocess.Popen(argv, **io, **detached(breakaway=True))
        except OSError:
            proc = subprocess.Popen(argv, **io, **detached())
        st[name] = {"pid": proc.pid, "clone": str(clone), "owner": owner}
        print(f"started {name} pid {proc.pid} in {clone}")
        time.sleep(a.stagger)  # de-synchronise first claims
    state_file(root).write_text(json.dumps(st, indent=2))
    print(f"\nlogs: {base/'logs'}   status: python agents.py status   stop: python agents.py stop")


def load_state():
    root = repo_root()
    f = state_file(root)
    return root, (json.loads(f.read_text()) if f.exists() else {})


def cmd_status(a):
    root, st = load_state()
    if not st:
        return print("no agents started")
    os.environ["TASKS_ROOT"] = str(root)
    sys.path.insert(0, str(root))
    import tasks
    sh("git", "pull", "--rebase", "--autostash", cwd=root)
    ts = tasks.load()
    for name, s in st.items():
        owner = s.get("owner", name)
        mine = [t["id"] for t in ts.values() if t["owner"] == owner and t["status"] == "in_progress"]
        done = sum(1 for t in ts.values() if t["owner"] == owner and t["status"] == "done")
        lf = base_dir(root) / "logs" / f"{name}.log"
        last = lf.read_text().strip().splitlines()[-1][:90] if lf.exists() and lf.stat().st_size else ""
        sf = base_dir(root) / "logs" / f"{name}.status.json"
        try:
            sj = json.loads(sf.read_text()) if sf.exists() else {}
        except ValueError:
            sj = {}
        sj = sj if isinstance(sj, dict) else {}
        doing = sj.get("doing") if alive(s["pid"]) else None
        finishing = alive(s["pid"]) and finish_flag(base_dir(root), name).exists()
        print(f"{name}: {'ALIVE' if alive(s['pid']) else 'stopped':7}{' (finishing, then stops)' if finishing else ''} working on {mine or '-'}  finished {done}  | "
              f"{doing or last}")
        if isinstance(sj.get("models"), list) and sj["models"]:
            print(f"{'':9}models: {','.join(map(str, sj['models']))}")
        if limits_line(sj.get("limits")):  # the account's usage windows, from the last rate_limit_event
            print(f"{'':9}tokens: {limits_line(sj.get('limits'))}")
    n = {k: sum(1 for t in ts.values() if t["status"] == k) for k in tasks.STATUSES}
    print(f"\nboard: {n}")


def cmd_logs(a):
    """Last 60 lines of an agent's log, then follow it (like tail -f, on every OS)."""
    f = base_dir(repo_root()) / "logs" / f"agent-{a.n}.log"
    if not f.exists():
        sys.exit(f"no log yet: {f}")
    with open(f, encoding="utf-8", errors="replace") as fh:
        print("".join(fh.readlines()[-60:]), end="", flush=True)
        try:
            while True:
                line = fh.readline()
                if line:
                    print(line, end="", flush=True)
                else:
                    time.sleep(0.5)
        except KeyboardInterrupt:
            pass


def cmd_stop(a):
    """Ask each runner to stop (a flag file it checks every few seconds: it then ends its session and
    reports "stopped"); force-kill whatever is still running after 20 s. With --finish, only ask them to
    claim nothing new: each finishes (or gives back) the task it holds, then exits by itself."""
    root, st = load_state()
    base = base_dir(root)
    running = {n: s for n, s in st.items() if alive(s["pid"])}
    if a.finish:
        for name in running:
            finish_flag(base, name).touch()
        return print(f"asked {len(running)} agent(s) to finish their current task and then stop; no new claims.\n"
                     "`python agents.py status` shows who is still finishing; when all are 'stopped', you can shut\n"
                     "down without blocking anyone. Stop right away instead: python agents.py stop")
    for name in running:
        stop_flag(base, name).touch()
    end = time.time() + 20
    while time.time() < end and any(alive(s["pid"]) for s in running.values()):
        time.sleep(0.5)
    for name, s in running.items():
        if alive(s["pid"]):
            kill_tree(s["pid"])  # POSIX: the runner's group; its SIGTERM handler ends the session too
        stop_flag(base, name).unlink(missing_ok=True)
        print(f"stopped {name}")
    print("note: a task an agent held stays in_progress. `start` again resumes it; otherwise its lease\n"
          "expires and another agent takes it over (or free it now: python tasks.py release --force <id>)")


# ---------- per-agent loop ----------
def on_board_branch(root):
    """True if the board lives on its own branch origin/board (tasks.py board init), not in tasks/ on main.
    As tasks.py's board_loc(): origin/board has tasks/ and the upstream (main) no longer has, so a stray
    branch `board` made from an unmigrated main does not count."""
    sh("git", "fetch", "-q", "origin", cwd=root)
    has = lambda rev: sh("git", "rev-parse", "--verify", "-q", rev, cwd=root).returncode == 0
    return has("refs/remotes/origin/board:tasks") and not has("@{u}:tasks")


def import_tasks(clone):
    """The tasks.py next to this agents.py (same checkout, so the same version), working on `clone` via
    TASKS_ROOT. Not the clone's own copy: a clone that is behind main has an older tasks.py, and the runner
    would crash on whatever this agents.py needs that it lacks. Only without one here, the clone's."""
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here if (here / "tasks.py").exists() else clone))
    import tasks
    return tasks


def park(clone, log):
    """Move local work that belongs to no task we own (lease lost, released, crash) onto a local
    lost/<time> branch and reset to origin, so it never reaches main with the next task."""
    for op, marker in (("rebase", "rebase-merge"), ("rebase", "rebase-apply"), ("merge", "MERGE_HEAD")):
        if (clone / sh("git", "rev-parse", "--git-path", marker, cwd=clone).stdout.strip()).exists():
            sh("git", op, "--abort", cwd=clone)
    dirty = sh("git", "status", "--porcelain", cwd=clone).stdout.strip()
    ahead = sh("git", "rev-list", "--count", "@{u}..HEAD", cwd=clone).stdout.strip()
    if not dirty and ahead in ("0", ""):
        return
    if dirty:
        sh("git", "add", "-A", cwd=clone)
        sh("git", "commit", "-qm", "wip snapshot (task no longer owned)", cwd=clone)
    branch = f"lost/{time.strftime('%Y%m%d-%H%M%S')}"
    sh("git", "branch", branch, cwd=clone)
    sh("git", "reset", "-q", "--hard", "@{u}", cwd=clone)
    log(f"parked local work that belongs to no task we own on branch {branch} in {clone}")


def cmd_run(a):
    clone = Path(a.clone)
    hb = clone.parent / f"{a.name}.hb"  # heartbeats commit here, never in the agent's working tree
    os.environ.update(TASKS_ROOT=str(clone), TASK_OWNER=a.owner, TASK_LEASE=str(a.lease))
    os.environ[AGENT_SESSION] = a.name  # tasks.py accept/merge/close refuse in agent sessions: a human confirms
    # git has no network timeout: a stalled HTTPS fetch would block heartbeats and sessions forever
    os.environ.setdefault("GIT_HTTP_LOW_SPEED_LIMIT", "1000")
    os.environ.setdefault("GIT_HTTP_LOW_SPEED_TIME", "60")
    if not WINDOWS and not shutil.which("python"):  # agents type `python tasks.py`; some systems only have python3
        shim = clone.parent / "bin"
        shim.mkdir(exist_ok=True)
        if not (shim / "python").exists():
            (shim / "python").symlink_to(sys.executable)
        os.environ["PATH"] = f"{shim}{os.pathsep}{os.environ['PATH']}"
    tasks = import_tasks(clone)
    models, mapping = model_list(a.models, tasks.model_level), model_map(a.model_map)
    overridden = set(model_map(a.model_map, {}))  # levels --model-map sets: they win over full names in --models
    os.environ["AGENT_MODELS"] = ",".join(models)  # tasks.py (claim, next) picks tasks that fit them
    log = lambda m: print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)
    log(f"{a.name} up as {a.owner}; lease {a.lease}s; models {','.join(models)}; cmd: {a.cmd}"
        + (" (chooses its own --model)" if has_model_flag(a.cmd) else ""))
    if not hb.exists():
        origin = sh("git", "remote", "get-url", "origin", cwd=clone).stdout.strip()
        branch = sh("git", "rev-parse", "--abbrev-ref", "HEAD", cwd=clone).stdout.strip()
        p = sh("git", "clone", "-q", "-b", branch, origin, str(hb))
        if p.returncode:
            sys.exit(p.stderr)
    sh("git", "config", "user.name", a.owner, cwd=hb)
    sh("git", "config", "user.email", f"{a.name}@agents.local", cwd=hb)
    every = max(a.lease / 4, 1)
    held, last = set(), [0.0]

    def beat():
        """Renew our leases (throttled) and back up our commits to wip/<task>. Returns ids we lost."""
        if time.time() - last[0] < every:
            return set()
        last[0] = time.time()
        p = sh(sys.executable, "tasks.py", "heartbeat", *sorted(held), cwd=hb,
               env={**os.environ, "TASKS_ROOT": str(hb)})
        if p.returncode:
            log("heartbeat failed (offline?): " + (p.stderr or p.stdout).strip()[-200:])
            return set()
        lines = [l.split(" ", 2) for l in p.stdout.splitlines() if l.strip()]
        held.clear()
        held.update(w[1] for w in lines if w[0] == "HEARTBEAT")
        lost = {w[1] for w in lines if w[0] == "LOST"}
        for w in lines:
            if w[0] == "LOST":
                log(f"LOST {w[1]}: {w[2] if len(w) > 2 else ''}")
        ahead = sh("git", "rev-list", "--count", "@{u}..HEAD", cwd=clone).stdout.strip()
        if ahead not in ("0", "") and not tasks.merge_state():  # mid-rebase HEAD is half-done: keep the old backup
            for tid in held:
                if tasks.push_wip(tid) == "behind":  # another agent saved work there: never overwrite it
                    log(f"backup of {tid} skipped: wip/{tid} has commits this clone doesn't have (merge them)")
        return lost

    status = dict(owner=a.owner, state="starting", task=None, doing=None, doing_at=None, updated=0, limits=None,
                  models=models)  # other agents' tasks.py reads `models`: difficulty-4 tasks wait for a fable agent
    pushed = [0.0, None]
    status_file = clone.parent / "logs" / f"{a.name}.status.json"
    try:  # the account's usage windows from our last run: still valid until they reset (chore_budget)
        status["limits"] = clean_limits(json.loads(status_file.read_text()).get("limits"))
    except (OSError, ValueError, AttributeError):
        pass

    def publish(force=False, **kw):
        """Push our live status to origin as branch status/<owner> (a single force-pushed commit, built
        in the heartbeat clone without touching any working tree). At most every 10 s; at least every 60 s."""
        status.update(kw)
        now, key = time.time(), (status["state"], status["task"], status["doing"])
        if not force and now - pushed[0] < 60 and (key == pushed[1] or now - pushed[0] < 10):
            return
        status["updated"] = int(now)
        data = json.dumps(status)
        status_file.write_text(data)
        blob = git_in(hb, data, "hash-object", "-w", "--stdin")
        tree = git_in(hb, f"100644 blob {blob}\tstatus.json\n", "mktree")
        commit = sh("git", "commit-tree", tree, "-m", f"status {a.owner}", cwd=hb).stdout.strip()
        if commit and sh("git", "push", "-q", "-f", "origin", f"{commit}:refs/heads/status/{a.owner}", cwd=hb).returncode == 0:
            pushed[:] = [now, key]

    def idle(secs, task=None, **kw):
        publish(force=True, task=task, doing_at=int(time.time()), **kw)
        end = time.time() + secs
        while time.time() < end:
            time.sleep(min(5, max(end - time.time(), 0)))
            if stop_flag(clone.parent, a.name).exists():
                shutdown()
            if finish_flag(clone.parent, a.name).exists() and not owned():
                finished()
            publish()

    def hand_off(reason):
        """We can't work for a while (usage limit): give our tasks back, with the work saved to
        wip/<task> by `release`, so agents on other machines continue them instead of waiting."""
        for t in [t for t in tasks.load().values() if t["status"] == "in_progress" and t["owner"] == a.owner]:
            tid = t["id"]  # give_up() aborts an unfinished merge and commits a dirty tree first
            note = f"handed off by {a.owner}: {one_line(reason, 120)}"
            last = give_up(tid, ["release", tid, "--handoff", "--note", note], "hand-off")
            if last is None:
                continue  # still ours: stays in `held`, the blocked loop (or the next round) retries it
            log(f"handed off {tid}: {last}")
            held.discard(tid)

    def wait_limited(reason, reset, limited):
        now = time.time()
        until = min(max(reset + 60 if reset else now + a.limit_wait, now + 60), now + 6 * 3600)
        hhmm = time.strftime("%H:%M", time.localtime(until))
        what = "usage limit" if limited else "sessions keep failing"
        log(f"{what} ({reason}): waiting until {hhmm}")
        tid = next(iter(blocked), None)
        if tid:  # a hand-off the remote refused: keep showing the blocked task and its error meanwhile
            return idle(until - now, task=tid, state="blocked", error=blocked[tid][0],
                        doing=f"pushes for {tid} fail, a human must fix it; {what} too, waiting until {hhmm}")
        idle(until - now, state="limited" if limited else "paused",
             doing=f"{what}, retrying at {hhmm}: {one_line(reason, 80)}")

    def push_failure(since):
        """The push failure tasks.py recorded (task, cmd, error) since `since` (epoch), else None. Consumed."""
        f = clone / sh("git", "rev-parse", "--git-path", tasks.PUSH_FAILURE, cwd=clone).stdout.strip()
        try:
            pf = json.loads(f.read_text(encoding="utf-8"))
            f.unlink()
        except (OSError, ValueError):
            return None
        return pf if isinstance(pf, dict) and pf.get("at", 0) >= int(since) else None

    def block(tid, err, hold=None):
        """Pushes for this task keep failing (e.g. a token GitHub won't let push .github/workflows/*): no more
        sessions on it. The main loop retries the release every --blocked-retry s until a push works again
        or a human takes the task away (release --force, drop). With a hold reason (a `done` push streak, or
        the agent's own refused `hold`) the retry is `hold <reason>` instead: a release would let the task
        bounce back to the same push, or drop a hold the agent asked for."""
        if tid not in blocked:
            log(f"BLOCKED on {tid}: pushes fail ({one_line(err, 200)}); no more sessions on it until a human fixes "
                f"it or the push works again (retrying every {a.blocked_retry // 60} min)")
        blocked[tid] = [err, time.time() + a.blocked_retry, hold or blocked.get(tid, [None] * 3)[2]]
        publish(force=True, state="blocked", task=tid, error=err, doing_at=int(time.time()),
                doing=f"pushes for {tid} fail, a human must fix it: {one_line(err, 100)}")

    def owned_ids():
        return {t["id"] for t in owned()}

    def give_up(tid, cmd, label):
        """Run `tasks.py <cmd>` (release/hold of tid). If it fails for another reason than a refused push (e.g. a
        conflict while catching up), save the work to wip/<task> ourselves, reset to @{u} and run it again.
        Returns its last output line if the task is no longer ours; else logs "<label> FAILED", blocks the task
        (the remote refuses our pushes: the work stays here, it is not reset away) and returns None. If its
        pushes only lost every race to other agents, it returns None without blocking: the next round retries.
        A dirty tree is committed first (`release`/`hold` refuse it, and the reset would lose it)."""
        if tasks.merge_state():
            sh("git", tasks.merge_state(), "--abort", cwd=clone)
        if sh("git", "status", "--porcelain", cwd=clone).stdout.strip():  # else the reset below would lose it
            sh("git", "add", "-A", cwd=clone)
            sh("git", "commit", "-qm", f"wip: {tid} (before {label})", cwd=clone)

        def run():
            t0 = time.time()
            for _ in range(3):  # pushes that lost every race to other agents: not refused, try again
                p = sh(sys.executable, "tasks.py", *cmd, cwd=clone)
                if tasks.merge_state():
                    sh("git", tasks.merge_state(), "--abort", cwd=clone)
                if not p.returncode or tasks.RACE_HINT not in p.stdout + p.stderr:
                    break
                time.sleep(5)
            return p, push_failure(t0)
        p, pf = run()
        err = None
        if p.returncode and not pf and tid in owned_ids():
            ahead = sh("git", "rev-list", "--count", "@{u}..HEAD", cwd=clone).stdout.strip()
            w = None if ahead in ("0", "") else tasks.push_wip(tid)
            if w == "behind":
                err = f"wip/{tid} has commits this clone doesn't have; not overwritten (merge them first)"
            elif w == "failed":
                err = tasks.push_error[0] or "push to wip failed"
            else:
                sh("git", "fetch", "-q", cwd=clone)
                sh("git", "reset", "-q", "--hard", "@{u}", cwd=clone)
                p, pf = run()
        out = (p.stdout + p.stderr).strip().splitlines() or ["?"]
        if not err and p.returncode == 0 and tid not in owned_ids():
            return out[-1]
        if not err and not pf and any(tasks.RACE_HINT in l for l in out):  # not refused: nothing for a human
            log(f"{label} of {tid} lost every push race to other agents, trying again later: "
                f"{one_line(next(l for l in out if tasks.RACE_HINT in l), 300)}")
            if tid in blocked:
                blocked[tid][1] = time.time() + 60  # blocked before: retry soon, not after --blocked-retry
            return None
        err = err or (pf.get("error", "?") if pf else next(  # the error, not the last line of a help text
            (l for l in out if l.startswith(("PUSH FAILED", "BUSY", "CONFLICT", "REFUSED", "git ", "no such task"))), out[-1]))
        log(f"{label} FAILED for {tid} (exit {p.returncode}): {one_line(err, 300)}")
        block(tid, err)
        return None

    def force_release(tid, note, handoff=False):
        """A review that decided nothing: commit what is there and give the task to another agent. Over
        budget is not a reason for a human; a counted release still holds it after MAX_RELEASES.
        Returns True if the task is no longer ours; else (the release could not push) the task is blocked,
        unless its pushes only lost races (then the next round tries again).
        (give_up() aborts an unfinished merge and commits a dirty tree first.)"""
        last = give_up(tid, ["release", tid, "--note", note, *(["--handoff"] if handoff else [])], "release")
        if last is not None:
            log(f"released {tid} for another agent: {last}")
        return last is not None

    child = [None]
    fails = 0  # failed sessions in a row
    spent = {}  # task id -> [sessions, seconds] since this runner claimed it (budget: --task-budget sessions)
    avoid = {}  # task id -> until (epoch): gave it up over budget, so let another agent continue it first
    # task id -> [push error, next retry (epoch), hold reason or None]: still ours, but the remote refuses our
    # pushes; the retry is `hold <reason>` if there is one (see block()), else a release
    blocked = {}
    push_fails = {}  # task id -> [error, sessions in a row whose `done` failed to push with it]
    claimed = {}  # task id -> what `claim` said (wip/<id> to merge, heads-ups): told to the task's first session

    def claim_next():
        """`tasks.py claim` (no id: the best ready task for our models; TASK_AVOID'ed ones last), retried when it
        loses a race. Returns (task id, what claim said before the task file) or (None, why not)."""
        env = {**os.environ, "TASK_AVOID": ",".join(sorted(avoid))}
        out = ""
        for _ in range(3):
            p = sh(sys.executable, "tasks.py", "claim", cwd=clone, env=env)
            out = (p.stdout + p.stderr).strip()
            m = CLAIMED.search(out)
            if m and not p.returncode:
                log(f"claimed {m.group(1)}")
                return m.group(1), out.split("\n---\n", 1)[0].strip()
            if "LOST RACE" not in out and tasks.RACE_HINT not in out:
                break
        log(f"claim: {one_line(out, 300)}")
        return None, out or "claim printed nothing"

    def shutdown(*_):  # `agents.py stop` (flag file, or SIGTERM on POSIX): end the session too
        if child[0] and child[0].poll() is None:
            kill_tree(child[0].pid)
        publish(force=True, state="stopped", doing=None)
        stop_flag(clone.parent, a.name).unlink(missing_ok=True)
        finish_flag(clone.parent, a.name).unlink(missing_ok=True)
        log("stopped")
        sys.exit(0)

    def owned():
        return [t for t in tasks.load().values() if t["status"] == "in_progress" and t["owner"] == a.owner]

    def finished():  # `agents.py stop --finish`, and we hold no task (any more)
        publish(force=True, state="stopped", task=None, doing=None)
        finish_flag(clone.parent, a.name).unlink(missing_ok=True)
        log("stopped: finished current work (stop --finish)")
        sys.exit(0)
    signal.signal(signal.SIGTERM, shutdown)

    while True:
        if stop_flag(clone.parent, a.name).exists():
            shutdown()
        sh("git", "pull", "--rebase", "--autostash", cwd=clone)
        ts = tasks.analyze(tasks.load())
        # a proposal is never offered (a human decides it): it neither keeps us alive nor makes us "blocked"
        required = [t for t in ts.values() if not tasks.is_chore(t) and tasks.offerable(t)]
        required_open = any(t["status"] not in tasks.CLOSED for t in required)
        chores_left = any(tasks.is_chore(t) and ((t["ready"] and not tasks.skipped(t)) or t["status"] == "in_progress")
                          for t in ts.values())  # a chore this machine skips (TASK_SKIP_TOUCHES) is never ours
        if not required_open and not chores_left:  # chores never keep a runner alive on their own...
            publish(force=True, state="finished", task=None, doing=None)
            return log("all tasks done, exiting")
        mine = [t for t in ts.values() if t["status"] == "in_progress" and t["owner"] == a.owner]
        # our verdict on taking a new chore, for this loop, the runner's claim and that task's first session
        # (TASK_NO_CHORES); a chore we already hold is not interrupted, the token check only applies to taking the next one
        no_chore = None if mine else chore_budget(status["limits"], required_open)
        if no_chore:
            os.environ["TASK_NO_CHORES"] = f"token budget: {no_chore}"
        else:
            os.environ.pop("TASK_NO_CHORES", None)
        ready = tasks.ranked(ts, models)  # without chores under TASK_NO_CHORES; only tasks that fit our models
        if any(tasks.is_chore(t) for t in ready) and tasks.chore_refusal(ts):
            no_chore = no_chore or tasks.chore_refusal(ts)  # capacity: chores are offered only if nothing required is
            ready = []
        if not mine:
            park(clone, log)
            if finish_flag(clone.parent, a.name).exists():
                finished()
        held.update(t["id"] for t in mine)
        beat()
        for tid in [tid for tid in blocked if tid not in {t["id"] for t in mine}]:
            log(f"{tid} is no longer ours (a human released or dropped it?): not blocked any more")
            del blocked[tid]
            status["error"] = None
        tid = next((t["id"] for t in mine if t["id"] in blocked), None)
        if tid:  # no session on it: wait (renewing the lease), retry the release now and then
            err, retry, hold = blocked[tid]
            if time.time() < retry:
                hhmm = time.strftime("%H:%M", time.localtime(retry))
                idle(min(60, retry - time.time()), task=tid, state="blocked", error=err,
                     doing=f"pushes for {tid} fail, a human must fix it; retry at {hhmm}: {one_line(err, 80)}")
                continue
            if hold:  # a `done` streak or the agent's own hold: a release would drop it, a human must look
                log(f"retrying to put {tid} on hold (blocked: pushes failed): {one_line(hold, 120)}")
                held_out = give_up(tid, ["hold", tid, hold], "hold")
                if held_out is not None:
                    log(f"put {tid} on hold for a human: {held_out}")
                gone = held_out is not None
            else:
                log(f"retrying to release {tid} (blocked: pushes failed)")
                gone = force_release(tid, f"handed back by {a.owner}: pushes had failed ({one_line(err, 120)}); "
                                          f"continue from wip/{tid}", handoff=True)
            if gone:
                del blocked[tid]
                push_fails.pop(tid, None)
                held.discard(tid)
                status["error"] = None
            continue
        if not mine and tasks.frozen():
            log(f"board frozen, waiting: {tasks.frozen()}")
            idle(60, state="waiting", doing=f"board frozen (plan change): {one_line(tasks.frozen(), 80)}")
            continue
        if not mine and not ready and not required_open:  # ...but chores (ready or in progress) are left
            why = no_chore or "no chore ready, waiting for the ones in progress"
            log(f"all required tasks done; no chore for now ({why}), re-checking")
            # pace improves as a window runs out; another agent's chore may finish or free a capacity slot
            idle(300 if no_chore else 60, state="waiting", doing=f"all required tasks done; no chore now: {one_line(why, 90)}")
            continue
        if not mine and not ready and [t for t in tasks.ranked(ts, []) if not tasks.is_chore(t)]:
            why = []  # required tasks are ready, just none for our models: wait for them, never "blocked"
            tasks.ranked(ts, models, why)
            log(f"ready tasks, none for this agent's models ({','.join(models)}): {'; '.join(why) or '-'}")
            idle(30, state="waiting", doing=f"no ready task for models {','.join(models)}: {one_line('; '.join(why), 90)}")
            continue
        if not mine and not ready:  # required work left, none of it (or a chore we may take) ready
            # chores are not what we wait for: neither held nor running ones count here
            on_hold = [t["id"] for t in required if t["status"] not in tasks.CLOSED and (t["hold"] or t["orphaned"])]
            required_running = any(t["status"] == "in_progress" for t in required)
            if on_hold and not required_running:
                log(f"nothing to do until a human unholds: {', '.join(on_hold)}")
                idle(60, state="waiting", doing=f"waiting for a human: {', '.join(on_hold)} on hold")
                continue
            if not required_running:
                publish(force=True, state="blocked", task=None, doing="nothing ready: blocked or cyclic deps?")
                return log("nothing ready, nothing in progress, not all done: blocked/cyclic? run `tasks.py check`")
            log("nothing ready, waiting for others...")
            idle(30, state="waiting", doing="waiting for dependencies to finish")
            continue
        now = time.time()
        for tid in [tid for tid, until in avoid.items() if until <= now]:
            del avoid[tid]
        if not mine and avoid and all(t["id"] in avoid for t in ready):
            log(f"only {', '.join(t['id'] for t in ready)} ready, which we gave up over budget: "
                "leaving it to another agent for now")
            idle(30, state="waiting", doing="leaving tasks we gave up to other agents: " + ", ".join(sorted(avoid)))
            continue
        if not mine:  # claim here, not in the session: the session's model depends on the task's difficulty
            tid, said = claim_next()
            if tid:
                spent[tid] = [0, 0]  # a fresh budget
                claimed[tid] = (said, os.environ.get("TASK_NO_CHORES", ""))  # for its first session
                held.add(tid)
                publish(force=True, state="working", task=tid, doing=f"claimed {tid}", doing_at=int(time.time()))
            else:
                idle(30, state="waiting", doing=f"nothing claimed: {one_line(said, 100)}")
            continue  # the next round resumes it (on the model for its difficulty)
        diff = mine[0]["difficulty"]
        model = None if has_model_flag(a.cmd) else session_model(diff, models, mapping, tasks.model_level, overridden)
        job = JOB_RESUME.format(id=mine[0]["id"])
        said, verdict = claimed.pop(mine[0]["id"], (None, ""))
        if said is not None:
            job += JOB_CLAIMED.format(d=diff, said=said)
        if tasks.merge_state():
            job += JOB_CONFLICT.format(op=tasks.merge_state(), files=" ".join(tasks.conflicted()) or "-")
        prompt = PROMPT.format(name=a.name, job=job)
        review = None  # over budget: this session must decide extend / split / release / hold instead of coding
        tid = mine[0]["id"]
        n, secs = spent.get(tid, [0, 0])
        extended = mine[0]["extended"] == a.owner
        if n >= a.task_budget + extended:
            review = (tid, extended)
            prompt = REVIEW.format(name=a.name, id=tid, n=n, mins=int(secs // 60),
                                   extend="" if extended else REVIEW_EXTEND.format(id=tid))
        log("session start: " + (f"REVIEW {review[0]} (over budget)" if review else f"resume {mine[0]['id']}")
            + f" (difficulty {diff}, model {model or 'chosen by --cmd'})")
        t0 = time.time()
        out = clone.parent / "logs" / f"{a.name}.session.txt"
        publish(force=True, state="working", task=mine[0]["id"], error=None,
                doing="reviewing: over budget" if review else "resuming", doing_at=int(t0))
        final, buf, errored = [None], [""], [False]

        def drain(reader):
            buf[0] += reader.read()
            *lines, buf[0] = buf[0].split("\n")
            for line in lines:
                m = CLAIMED.search(line)
                if m and m.group(1) in ts:
                    status["task"] = m.group(1)
                    held.add(m.group(1))
                rl = rate_limits(line)
                if rl:  # the latest numbers per window (an event may name only some), published with the status
                    status["limits"] = {**(status["limits"] or {}), **rl, "at": int(time.time())}
                doing, result = describe(line, clone)
                if doing and doing.startswith("failed: "):
                    errored[0] = True
                if doing:
                    status.update(doing=doing, doing_at=int(time.time()))
                if result is not None:
                    final[0] = result
            publish()

        with open(out, "w", encoding="utf-8") as f, open(out, encoding="utf-8", errors="replace") as reader:
            env = {**os.environ, "TASK_AVOID": ",".join(sorted(avoid))}  # claim without id skips these
            if verdict:  # the first session of a task the runner just claimed: told what the claim was told
                env["TASK_NO_CHORES"] = verdict
            child[0] = p = subprocess.Popen(agent_argv(a.cmd, prompt, model), cwd=clone, stdout=f, env=env,
                                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **detached())
            why = None
            while p.poll() is None:
                try:
                    p.wait(timeout=min(5, every))
                except subprocess.TimeoutExpired:
                    pass
                drain(reader)
                if p.poll() is not None:
                    break
                if stop_flag(clone.parent, a.name).exists():
                    shutdown()
                lost = beat()
                why = ("task taken over: " + ", ".join(sorted(lost))) if lost else (
                    f"timed out after {a.timeout}s; will resume" if time.time() - t0 > a.timeout else None)
                if why:
                    kill_tree(p.pid)
                    p.wait()
            drain(reader)
        child[0] = None
        tail = final[0] or " | ".join(filter(None, (describe(l, clone)[0] for l in
                                                    out.read_text(encoding="utf-8", errors="replace").splitlines()[-3:])))
        log(f"session {'killed, ' + why if why else f'exit {p.returncode}'}: {one_line(tail, 300)}")
        failed = not why and (p.returncode != 0 or errored[0])
        fails = fails + 1 if failed else 0
        # a push tasks.py could not do in this session; read before force_release() below, whose own refused
        # release would overwrite it (and lose e.g. the reason of a hold the agent chose in its review)
        pf = push_failure(t0)
        if not failed and not (why or "").startswith("task taken over"):
            now_mine = {t["id"]: t for t in tasks.load().values()
                        if t["status"] == "in_progress" and t["owner"] == a.owner}
            for tid in now_mine:
                if review and tid == review[0]:
                    continue  # a review is not work on the task: it doesn't use up budget
                if tid not in {t["id"] for t in mine}:  # claimed in this session: a fresh budget
                    spent[tid] = [0, 0]
                s = spent.setdefault(tid, [0, 0])
                s[0], s[1] = s[0] + 1, s[1] + time.time() - t0
            # the review's own release/hold was refused: no release over it (it would be refused too); blocked below
            refused = bool(review and pf and pf.get("task") == review[0] and pf.get("cmd") != "done")
            if review and review[0] in now_mine and not refused:
                tid, was_extended = review
                if (was_extended or now_mine[tid]["extended"] != a.owner) and force_release(  # nothing decided
                        tid, f"over budget after {spent[tid][0]} sessions (~{int(spent[tid][1] // 60)} min) and a "
                             f"review that decided nothing; still resumable: continue from wip/{tid} (see git log)"):
                    now_mine.pop(tid)
            if review and review[0] not in now_mine and review[0] not in blocked:  # released (by the review or by us), split or held
                avoid[review[0]] = time.time() + a.avoid
                spent.pop(review[0], None)
                held.discard(review[0])  # else the next heartbeat reports it LOST and kills the next session
        if pf and pf.get("task") in {t["id"] for t in owned()}:
            tid, err = pf["task"], pf.get("error", "?")
            if pf.get("cmd") != "done":  # release/hold/...: the task can't even be given back
                block(tid, err, hold=pf.get("reason") if pf.get("cmd") == "hold" else None)
            else:
                key = re.sub(r"\b[0-9a-f]{7,40}\b", "<sha>", err)  # the same error, whatever commit
                n = push_fails[tid][1] + 1 if push_fails.get(tid, [None])[0] == key else 1
                push_fails[tid] = [key, n]
                log(f"done could not push {tid} ({n}/{PUSH_FAIL_SESSIONS} sessions in a row): {one_line(err, 200)}")
                if n >= PUSH_FAIL_SESSIONS:
                    block(tid, err, hold=f"done failed to push {PUSH_FAIL_SESSIONS} sessions in a row (by {a.owner}): "
                                         f"{one_line(err, 120)}")
        elif not why:
            push_fails.clear()  # a session without a push failure: the streak is over
        limit = limit_info(out.read_text(encoding="utf-8", errors="replace")) if failed else None
        if limit or fails >= 3:  # out of tokens (or broken for a while): hand the work to other machines
            reason = limit[0] if limit else f"{fails} failed sessions in a row: {one_line(tail, 100)}"
            hand_off(reason)
            wait_limited(reason, limit[1] if limit else None, bool(limit))
            fails = 0
        elif not why and time.time() - t0 < 20 and (p.returncode or final[0] is None):  # crashed
            idle(30, task=status["task"], state="backoff", doing=f"session ended after {int(time.time() - t0)}s "
                 f"(rate limit or error?): {one_line(tail, 80)}; retrying")


# ---------- triage runner (D13): proposals for inbox items, a human confirms them ----------
def triage_prompt(clone, name, tid):
    """The triage role's prompt for one item: the project's .claude/agents/triage.md if it has one, else the
    template next to this agents.py; without its front matter, {name} and {id} filled in."""
    own = clone / ".claude" / "agents" / "triage.md"
    text = (own if own.is_file() else HERE / TRIAGE_ROLE).read_text(encoding="utf-8")
    m = re.match(r"---\n.*?\n---\n", text, re.S)
    return text[m.end():].strip().replace("{name}", name).replace("{id}", tid) if m else \
        text.strip().replace("{name}", name).replace("{id}", tid)


TRIAGE_DENIED = "Edit,Write,NotebookEdit"  # the triage role proposes; it never edits files


def triage_argv(cmd, prompt, model=None):
    """agent_argv for a triage session. If the command runs Claude, its file-editing tools are denied
    (`--disallowedTools=`: the `=` form, so the variadic flag can't swallow the prompt). Other commands run as
    given: they get no tool restriction."""
    argv = agent_argv(cmd, prompt, model)
    if Path(argv[0]).stem.lower() == "claude":
        argv.insert(-1, f"--disallowedTools={TRIAGE_DENIED}")
    return argv


def triage_queue(clone, env):
    """Inbox items without a proposal, urgent first (tasks.py inbox --pull --queue). None: the board can't be read."""
    p = sh(sys.executable, str(HERE / "tasks.py"), "inbox", "--pull", "--queue", cwd=clone, env=env)
    if p.returncode:
        return None
    return [x.strip() for x in p.stdout.splitlines() if x.strip()]


def cmd_triage(a):
    """Triage runner: one role, one prompt. Clones origin to <repo>-agents/triage (once), then in a loop: for
    each inbox item without a proposal, urgent first, one agent session that records a proposal with
    `tasks.py triage`. It never accepts, merges or closes (tasks.py refuses inside agent sessions). A Claude
    command gets Edit/Write/NotebookEdit denied (triage_argv); any other --cmd runs without that restriction.
    Ctrl-C or SIGTERM stops the current session too."""
    root = repo_root()
    base = base_dir(root)
    clone = Path(a.clone) if a.clone else base / "triage"
    name, owner = "triage", f"{host(a)}/triage"
    if not clone.exists():
        origin = sh("git", "remote", "get-url", "origin", cwd=root).stdout.strip()
        if not origin:
            sys.exit("no 'origin' remote: the triage runner shares the board through it. Push the repo first.")
        branch = sh("git", "rev-parse", "--abbrev-ref", "HEAD", cwd=root).stdout.strip()
        p = sh("git", "clone", "-q", "-b", branch, origin, str(clone))
        if p.returncode:
            sys.exit(p.stderr)
    sh("git", "config", "user.name", owner, cwd=clone)
    sh("git", "config", "user.email", f"{name}@agents.local", cwd=clone)
    cmd = a.cmd or os.environ.get("AGENT_CMD") or (YOLO_CMD if a.yolo else default_cmd(clone))
    env = {k: v for k, v in os.environ.items() if k not in ("TASK_LEASE", "TASK_AVOID")}
    env.update(TASKS_ROOT=str(clone), TASK_OWNER=owner, **{AGENT_SESSION: name})
    if not WINDOWS and not shutil.which("python"):  # the prompt says `python tasks.py`
        shim = clone.parent / "bin"
        shim.mkdir(exist_ok=True)
        if not (shim / "python").exists():
            (shim / "python").symlink_to(sys.executable)
        env["PATH"] = f"{shim}{os.pathsep}{env.get('PATH', '')}"
    log = lambda m: print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)
    log(f"triage runner up as {owner} in {clone}; cmd: {cmd}" + (f"; model {a.model}" if a.model else ""))
    child = [None]

    def shutdown(*_):  # Ctrl-C / SIGTERM: the session runs detached, so stop it too (no orphan session)
        if child[0] and child[0].poll() is None:
            kill_tree(child[0].pid)
        log("stopped")
        sys.exit(0)
    signal.signal(signal.SIGTERM, shutdown)
    try:
        triage_loop(a, clone, name, cmd, env, log, child)
    except KeyboardInterrupt:
        shutdown()


def triage_loop(a, clone, name, cmd, env, log, child):
    """cmd_triage's passes; child[0] is the running session (for shutdown)."""
    while True:
        queue = triage_queue(clone, env)
        if queue is None:
            log("could not read the inbox (offline?)")
            queue = []
        tried, done = set(), 0
        while queue:
            tid = queue[0]
            if tid in tried:  # its session left no proposal: next pass
                queue = [q for q in queue if q not in tried]
                continue
            tried.add(tid)
            log(f"triaging {tid} ({len(queue)} waiting)")
            p = child[0] = subprocess.Popen(
                triage_argv(cmd, triage_prompt(clone, name, tid), a.model), cwd=clone, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace", **detached())
            try:
                out, _ = p.communicate(timeout=a.timeout)
            except subprocess.TimeoutExpired:
                kill_tree(p.pid)
                out, _ = p.communicate()
                log(f"{tid}: session timed out after {a.timeout}s")
            said = [l for l in (out or "").splitlines() if "PROPOSED for " in l or "REFUSED" in l]
            for line in said[-3:]:
                log(f"{tid}: {one_line(line, 300)}")
            # the session may have left edits or commits in the clone: the runner's clone only follows origin
            sh("git", "fetch", "-q", "origin", cwd=clone)
            sh("git", "reset", "-q", "--hard", "@{u}", cwd=clone)
            sh("git", "clean", "-qfd", cwd=clone)
            queue = triage_queue(clone, env)
            if queue is None:  # unknown whether it recorded one: not counted, the next pass sees it
                tried.discard(tid)
                log(f"{tid}: could not read the inbox after its session (offline?); pass ended")
                break
            if tid in queue:
                log(f"{tid}: no proposal recorded; retried on the next pass")
            else:
                done += 1
            queue = [q for q in queue if q not in tried]
        log(f"pass done: {done} proposal(s) recorded" + (f", {len(tried) - done} without" if len(tried) > done else ""))
        if a.once:
            return
        time.sleep(a.interval)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="c", required=True)
    s = sp.add_parser("start"); s.add_argument("n", type=int); s.add_argument("--cmd")
    s.add_argument("--yolo", action="store_true"); s.add_argument("--timeout", type=int, default=1800)
    s.add_argument("--lease", type=int, default=1200, help="seconds a dead agent's task stays blocked")
    s.add_argument("--first", type=int, default=1, help="number of first agent (to add more later)")
    s.add_argument("--stagger", type=float, default=3)
    s.add_argument("--host", help="name for this machine in owner names (default: $AGENT_HOST or hostname)")
    s.add_argument("--limit-wait", type=int, default=900, help="seconds to wait after a usage limit when "
                   "Claude doesn't say when it resets")
    s.add_argument("--task-budget", type=int, default=2, help="sessions per task before the agent must "
                   "review it: extend (once), split, hand off or hold")
    s.add_argument("--avoid", type=int, default=300, help="seconds an agent leaves a task it gave up over "
                   "budget to other agents before it may claim it again")
    s.add_argument("--blocked-retry", type=int, default=1800, help="seconds between retries of a task whose "
                   "pushes the remote refuses (blocked: no sessions on it meanwhile)")
    s.add_argument("--models", default=DEFAULT_MODELS, help="models these agents may use (comma-separated: haiku, "
                   "sonnet, opus, fable, or full model names containing one of them); each task runs on the one for its "
                   "difficulty: a full name as given, a bare one through the difficulty -> model mapping")
    s.add_argument("--model-map", default="", help="override the difficulty -> model mapping, e.g. "
                   "1=haiku,2=sonnet,3=opus,4=claude-fable-5-1 (wins over full names in --models)")
    s.set_defaults(f=cmd_start)
    sp.add_parser("status").set_defaults(f=cmd_status)
    s = sp.add_parser("stop"); s.set_defaults(f=cmd_stop)
    s.add_argument("--finish", action="store_true", help="claim no new tasks; each agent finishes its current "
                   "one, then exits (safe to shut down once all are stopped)")
    s = sp.add_parser("logs"); s.add_argument("n", type=int); s.set_defaults(f=cmd_logs)
    s = sp.add_parser("run"); s.add_argument("name"); s.add_argument("clone")
    s.add_argument("--owner", required=True); s.add_argument("--lease", type=int, default=1200)
    s.add_argument("--cmd", required=True); s.add_argument("--timeout", type=int, default=1800)
    s.add_argument("--limit-wait", type=int, default=900); s.add_argument("--task-budget", type=int, default=2)
    s.add_argument("--avoid", type=int, default=300); s.add_argument("--blocked-retry", type=int, default=1800)
    s.add_argument("--models", default=DEFAULT_MODELS); s.add_argument("--model-map", default="")
    s.set_defaults(f=cmd_run)
    s = sp.add_parser("triage", help="triage runner: proposes accept/merge/close for each inbox item without a "
                      "proposal, urgent first (a human confirms: tasks.py inbox)")
    s.add_argument("--once", action="store_true", help="one pass over the inbox, then exit")
    s.add_argument("--interval", type=int, default=600, help="seconds between passes (default 600)")
    s.add_argument("--cmd", help="session command (default: as for start); a claude command gets Edit, Write "
                   "and NotebookEdit denied, any other command runs without that restriction")
    s.add_argument("--yolo", action="store_true")
    s.add_argument("--model", default="sonnet", help="model of the triage sessions (default sonnet; '' = the "
                   "command's default)")
    s.add_argument("--timeout", type=int, default=900, help="seconds per item before its session is stopped")
    s.add_argument("--host", help="name for this machine in the owner name (default: $AGENT_HOST or hostname)")
    s.add_argument("--clone", help="the runner's own clone (default <repo>-agents/triage)")
    s.set_defaults(f=cmd_triage)
    a = p.parse_args(); a.f(a)


if __name__ == "__main__":
    main()
