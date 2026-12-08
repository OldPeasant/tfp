#!/usr/bin/env python3
"""TFP (Task Flow Protocol) - git-native task board for humans and AI agents. Stdlib only.

One file per task in tasks/<id>.md. Git is the source of truth; a claim is a
commit that flips status todo -> in_progress and is pushed. If the push loses
the race, the claim is rolled back and you are told who won.

Leases: with TASK_LEASE=<seconds> set (agents.py does this), a claim records
`lease_until`, which the owner renews with `heartbeat`. An in_progress task whose
lease has expired is "stale" and can be claimed again (a takeover), so a crashed
machine cannot block the board. Claims without TASK_LEASE (humans) never expire.
"""
import argparse, atexit, calendar, json, os, re, shlex, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path

if __name__ == "__main__" and os.name == "nt" and not sys.flags.utf8_mode:  # Windows: UTF-8 for files,
    os.environ["PYTHONUTF8"] = "1"  # git output and every child process
    try:
        sys.exit(subprocess.call([sys.executable, *sys.argv]))
    except KeyboardInterrupt:
        sys.exit(130)

ROOT = Path(os.environ.get("TASKS_ROOT", ".")).resolve()
DIR = ROOT / "tasks"
# inbox (D13): proposed from outside the plan (`propose`), waits for a human to accept, merge or close it;
# never offered or claimed. Accepted -> todo; merged or closed -> dropped, with the reason in `closed:`.
INBOX = "inbox"
STATUSES = [INBOX, "todo", "in_progress", "done", "dropped"]
CLOSED = ("done", "dropped")  # finished for the board: nothing left to do
COLORS = {INBOX: "#dbeafe", "todo": "#e5e7eb", "in_progress": "#fde68a", "done": "#86efac", "dropped": "#f3f4f6"}
DEDUP_DAYS = 30  # a signature seen again within this many days of its item closing counts as that item (TASK_DEDUP_DAYS)
FREEZE = "FROZEN"  # tasks/FROZEN holds the reason while the board is frozen (no new claims)
# "- ASSUMPTION (<when> by <who>): <text>", reviewed: "- ASSUMPTION (<when> by <who>) [confirmed <when> by <who>]: ..."
# or "... [rejected <when> by <who>: <note>]: ..." (`confirm` / `reject` rewrite the line, so the history stays)
ASSUMPTION = re.compile(r"^- ASSUMPTION \((.+?) by ([^)]+)\)"
                        r"(?: \[(confirmed|rejected) (\S+ \S+) by ([^:\]]+)(?:: ([^\]]*))?\])?: (.*)$", re.M)
REVIEWED = {"confirm": "confirmed", "reject": "rejected"}
LEASE_FMT = "%Y-%m-%dT%H:%M:%SZ"
# Work item kinds (D29, phase 1). A task file without `kind:` is a feature, so existing boards keep working.
KINDS = ("feature", "bug", "chore", "infra", "incident", "proposal", "investigation")
DEFAULT_KIND = "feature"
DEFAULT_LEASE = 1200
# Model-aware picking. A task's `difficulty:` (1-4, default 2) says which model it needs: 1 = mechanical (Haiku),
# 2 = normal (Sonnet), 3 = hard (Opus), 4 = the best available model (Fable). An agent's models come from
# AGENT_MODELS (set by agents.py; unset = every model, as for a human). A difficulty-4 task is reserved for
# agents with a level-4 model while one is alive, unless it has been ready for RESERVE_GRACE seconds or has
# RESERVE_DEPENDENTS or more open dependents: the critical path never waits for the scarce model for long.
DIFFICULTIES = (1, 2, 3, 4)
DEFAULT_DIFFICULTY = 2
MODEL_LEVELS = {"haiku": 1, "sonnet": 2, "opus": 3, "fable": 4}  # a model name containing the key has that level
RESERVE_GRACE = 30 * 60
RESERVE_DEPENDENTS = 5
RESERVE_ALIVE = 5 * 60  # a level-4 agent counts as alive while its status is at most this old (seconds)


# ---------- model ----------
def parse(path):
    return parse_text(path.read_text(), path.stem, path)


def parse_text(text, tid, path=None):
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    meta, body = {}, text
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    deps, touches = ([d.strip() for d in meta.get(k, "").strip("[]").split(",") if d.strip()] for k in ("deps", "touches"))
    return dict(id=tid, path=path, title=meta.get("title", tid),
                status=meta.get("status", "todo"), owner=meta.get("owner", ""),
                lease_until=meta.get("lease_until", ""), attempts=int(meta.get("attempts") or 1),
                hold=meta.get("hold", ""), extended=meta.get("extended", ""), parent=meta.get("parent", ""),
                releases=int(meta.get("releases") or 0), subtasks=meta.get("subtasks", ""),
                quality=meta.get("quality", ""), quality_reason=meta.get("quality_reason", ""),
                kind=meta.get("kind") or DEFAULT_KIND, difficulty=difficulty_of(meta.get("difficulty", "")),
                difficulty_raw=meta.get("difficulty", ""),
                # inbox items (D13): where they came from, dedup signatures, how often (and last) seen, the triage proposal,
                # and for a closed one why (closed, closed_at, merged_into)
                source=meta.get("source", ""), proposal=meta.get("proposal", ""),
                signatures=[s.strip() for s in meta.get("signature", "").split(",") if s.strip()],
                occurrences=int(meta.get("occurrences") or 0), closed=meta.get("closed", ""),
                closed_at=meta.get("closed_at", ""), merged_into=meta.get("merged_into", ""),
                last_seen=meta.get("last_seen", ""),
                deps=deps, touches=touches, prio=int(meta.get("prio", "2") or 2), body=body)


def difficulty_of(raw):
    """The difficulty a `difficulty:` value means: 1-4, DEFAULT_DIFFICULTY when missing or invalid."""
    try:
        d = int(str(raw).strip())
    except ValueError:
        return DEFAULT_DIFFICULTY
    return d if d in DIFFICULTIES else DEFAULT_DIFFICULTY


def lease_end(t):
    """Lease expiry as epoch seconds; None if the task has no (valid) lease."""
    try:
        return calendar.timegm(time.strptime(t["lease_until"], LEASE_FMT))
    except ValueError:
        return None


def new_lease(secs):
    return time.strftime(LEASE_FMT, time.gmtime(time.time() + secs))


def is_stale(t):
    end = lease_end(t)
    return t["status"] == "in_progress" and end is not None and end < time.time()


def load(archived=False):
    """Every task on the active board, plus the archived items their deps name (flagged `archived`: so a
    dep on an archived item still resolves, D-archive), or with `archived` the whole archive too. A migrated
    board (branch `board`, D12) is read from the remote branch as last fetched (sync() fetches), through this
    process's own copy of its tasks/ (board_files())."""
    global DIR
    loc = board_loc()
    DIR = board_files(loc[0]) if loc else ROOT / "tasks"
    ts = {t["id"]: t for t in map(parse, sorted(DIR.glob("*.md")))}
    for t in ts.values():
        t["archived"] = False
    if archived:
        return with_archived(ts, archive_ids(loc[0] if loc else None), loc[0] if loc else None)
    return with_archived(ts, [d for t in ts.values() for d in t["deps"]], loc[0] if loc else None)


# ---------- the archive ----------
# Done and dropped items older than archive_days() move to tasks/archive/<yyyy>/<id>.md (`archive`, and after
# every `done`), so tasks/ stays small: load() reads tasks/*.md only and looks up archived items by id (one
# path per archive year), never by listing the archive, so its size doesn't slow anything down.
ARCHIVE = "archive"
ARCHIVE_DAYS = 30  # default; project setting: .taskarchive (first line, days), TASK_ARCHIVE_DAYS overrides


def archive_days(root=None):
    """Days a done/dropped item stays on the active board: $TASK_ARCHIVE_DAYS, else the first line of
    .taskarchive in the project root, else ARCHIVE_DAYS."""
    raw, where = os.environ.get("TASK_ARCHIVE_DAYS", "").strip(), "TASK_ARCHIVE_DAYS"
    f = Path(root or ROOT) / ".taskarchive"
    if not raw and f.exists():
        lines = [l.strip() for l in f.read_text().splitlines() if l.strip() and not l.startswith("#")]
        raw, where = (lines[0] if lines else ""), ".taskarchive"
    if not raw:
        return ARCHIVE_DAYS
    try:
        days = float(raw)
    except ValueError:
        days = -1
    if days < 0:
        sys.exit(f"{where} must be a number of days (0 or more), not '{raw}'")
    return days


def archive_years(ref=None):
    """The year folders of the archive (in tasks/ here, or on git `ref`), newest first."""
    if ref is None:
        d = DIR / ARCHIVE
        names = [p.name for p in d.iterdir() if p.is_dir()] if d.is_dir() else []
    else:
        names = git("ls-tree", "--name-only", "-z", f"{ref}:tasks/{ARCHIVE}", check=False).stdout.split("\0")
    return sorted((n for n in names if n.isdigit()), reverse=True)


def read_blobs(specs):
    """The contents of git objects `specs` (e.g. `ref:path`), in order; None for each that doesn't exist."""
    if not specs:
        return []
    p = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch"], capture_output=True, check=True,
                       input="".join(f"{s}\n" for s in specs).encode())
    data, pos, out = p.stdout, 0, []
    for _ in specs:  # "<sha> blob <size>\n<content>\n", or "<spec> missing\n"
        nl = data.index(b"\n", pos)
        head = data[pos:nl].split()
        if len(head) == 3 and head[1] == b"blob":
            size = int(head[2])
            out.append(data[nl + 1:nl + 1 + size].decode("utf-8", "replace"))
            pos = nl + 1 + size + 1
        else:
            out.append(None)
            pos = nl + 1
    return out


def with_archived(ts, ids, ref="board"):
    """Add the archived items among `ids` that aren't in ts to ts (flagged archived=True); returns ts.
    Looked up on the board (default: as load() reads it), in tasks/archive/ here (ref None), or on git `ref`
    (a migrated board, board.py); on a ref, they are also
    written to this process's copy of the board (DIR) when that is where ts came from, so `show` can print them."""
    want = sorted({i for i in ids if i not in ts and ID_RE.fullmatch(i)})
    if not want:
        return ts
    if ref == "board":
        loc = board_loc()
        ref = loc[0] if loc else None
    years = archive_years(ref)
    if not years:
        return ts
    if ref is None:
        for i in want:
            for y in years:
                p = DIR / ARCHIVE / y / f"{i}.md"
                if p.is_file():
                    ts[i] = dict(parse(p), archived=True)
                    break
        return ts
    specs = [(i, y) for i in want for y in years]
    copy = _board_dir and DIR == _board_dir[0] / "tasks"
    for (i, y), text in zip(specs, read_blobs([f"{ref}:tasks/{ARCHIVE}/{y}/{i}.md" for i, y in specs])):
        if text is None or i in ts:
            continue
        path = None
        if copy:
            path = DIR / ARCHIVE / y / f"{i}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            write(path, text)
        ts[i] = dict(parse_text(text, i, path), archived=True)
    return ts


def archive_ids(ref=None):
    """Every archived id, in tasks/archive/ here or on git `ref` (lists the whole archive: `list --all`)."""
    if ref is None:
        return [p.stem for p in (DIR / ARCHIVE).glob("*/*.md")]
    out = git("ls-tree", "-r", "--name-only", "-z", f"{ref}:tasks/{ARCHIVE}", check=False).stdout
    return [n.rsplit("/", 1)[-1][:-3] for n in out.split("\0") if n.endswith(".md")]


def active(ts):
    """The tasks on the active board: without the archived items load() added for their deps."""
    return {i: t for i, t in ts.items() if not t.get("archived")}


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:  # LF on every OS: no line-ending churn
        f.write(text)


def set_fields(t, **kw):
    text = t["path"].read_text()
    for k, v in kw.items():
        text, n = re.subn(rf"^{k}:.*$", lambda _: f"{k}: {v}", text, count=1, flags=re.M)
        if not n:
            text = text.replace("\n---\n", f"\n{k}: {v}\n---\n", 1)
    write(t["path"], text)


def analyze(ts):
    """Adds: stale, ready, dependents (transitive, open count), level (layer in graph), orphaned (dropped deps)."""
    rev = {i: [] for i in ts}
    for t in ts.values():
        for d in t["deps"]:
            if d in rev:
                rev[d].append(t["id"])

    def closure(i, seen=None):
        seen = set() if seen is None else seen
        for c in rev[i]:
            if c not in seen:
                seen.add(c)
                closure(c, seen)
        return seen

    memo = {}

    def level(i, stack=()):
        if i in stack:
            return 0
        if i not in memo:
            memo[i] = 1 + max([level(d, stack + (i,)) for d in ts[i]["deps"] if d in ts], default=-1)
        return memo[i]

    for i, t in ts.items():
        t["dependents"] = len([c for c in closure(i) if ts[c]["status"] not in CLOSED])
        t["level"] = level(i)
        t["stale"] = is_stale(t)
        t["ready"] = (t["status"] == "todo" or t["stale"]) and not t["hold"] and all(
            d in ts and ts[d]["status"] == "done" for d in t["deps"])
        t["orphaned"] = [d for d in t["deps"] if t["status"] not in CLOSED and ts.get(d, {}).get("status") == "dropped"]
    return ts


def assumption_entries(t):
    """Every assumption recorded on a task, in file order. `n` (from 1) names it for confirm/reject;
    `review` is "" while it waits for a human, else "confirmed" / "rejected"."""
    return [dict(n=n, at=m[0], who=m[1], review=m[2], reviewed_at=m[3], reviewed_by=m[4].strip(), note=m[5],
                 text=m[6]) for n, m in enumerate(ASSUMPTION.findall(t["body"]), 1)]


def assumptions(t):
    """[(when, who, text)] recorded with `tasks.py assume` that no human has confirmed or rejected yet."""
    return [(e["at"], e["who"], e["text"]) for e in assumption_entries(t) if not e["review"]]


def criteria(text):
    """The acceptance criteria of a task file: [(line index, mark, text)], mark " " = open, "x" = verified,
    "~" = skipped with a reason (both via `verify`). Empty boxes (the placeholder of `new`) don't count."""
    out, inside = [], False
    for i, line in enumerate(text.split("\n")):
        if line.startswith("## "):
            inside = line[3:].strip().lower().startswith("acceptance criteria")
        elif inside:
            m = re.match(r"- \[([ xX~])\] (.*\S)", line)
            if m:
                out.append((i, m[1].lower(), m[2]))
    return out


def criteria_entries(t):
    """The acceptance criteria of a parsed task, numbered from 1 as `verify` counts them, each with the
    evidence lines recorded under it (for the dashboard)."""
    lines = t["body"].split("\n")
    out = []
    for n, (i, mark, text) in enumerate(criteria(t["body"]), 1):
        ev, j = [], i + 1
        while j < len(lines) and lines[j].startswith("  "):
            ev.append(re.sub(r"^- ", "", lines[j].strip()))
            j += 1
        out.append(dict(n=n, mark=mark, text=text, evidence=ev))
    return out


def overlaps(a, b):
    """The paths two `touches` lists share: the same path, or one inside the other (the inner one)."""
    def norm(p):
        p = p.strip().strip("/")
        return "" if p == "." else p[2:] if p.startswith("./") else p
    out = set()
    for x in map(norm, a):
        for y in map(norm, b):
            if x == y or not x or not y or y.startswith(x + "/") or x.startswith(y + "/"):
                out.add(max(x, y, key=len) or "/")
    return sorted(out)


def crowded(t, ts, who):
    """[(task, paths)]: tasks someone else is working on now that touch the same files as t."""
    out = []
    for o in ts.values():
        if o["id"] != t["id"] and o["status"] == "in_progress" and not o["stale"] and o["owner"] != who:
            paths = overlaps(t["touches"], o["touches"])
            if paths:
                out.append((o, paths))
    return out


def overlap_warnings(ts):
    """Unfinished tasks that touch the same files but may run in parallel (neither depends on the other)."""
    def ancestors(i, seen=None):
        seen = set() if seen is None else seen
        for d in ts[i]["deps"]:
            if d in ts and d not in seen:
                seen.add(d)
                ancestors(d, seen)
        return seen
    open_ = sorted(i for i, t in ts.items() if t["status"] not in CLOSED and t["touches"])
    anc = {i: ancestors(i) for i in open_}
    out = []
    for n, i in enumerate(open_):
        for j in open_[n + 1:]:
            paths = overlaps(ts[i]["touches"], ts[j]["touches"])
            if paths and i not in anc[j] and j not in anc[i]:
                out.append(f"{i} and {j} both touch {', '.join(paths)} and may run in parallel: "
                           "add a dep between them, or split the files")
    return out


def problems(ts):
    out = []
    for t in ts.values():
        if t.get("archived"):  # closed and checked while it was on the board; its own deps aren't loaded
            continue
        if t["status"] not in STATUSES:
            out.append(f"{t['id']}: bad status '{t['status']}'")
        if t["status"] == "in_progress" and not t["owner"]:
            out.append(f"{t['id']}: in_progress without owner")
        if t["kind"] not in KINDS:
            out.append(f"{t['id']}: unknown kind '{t['kind']}' (want one of {', '.join(KINDS)})")
        if t["quality"] not in ("", "required", "exempt"):
            out.append(f"{t['id']}: bad quality '{t['quality']}' (want required or exempt)")
        if t["quality"] == "exempt" and not t["quality_reason"]:
            out.append(f"{t['id']}: quality: exempt needs a quality_reason (why there is no code to review)")
        if t["difficulty_raw"] and t["difficulty_raw"] not in map(str, DIFFICULTIES):
            out.append(f"{t['id']}: bad difficulty '{t['difficulty_raw']}' (want 1, 2, 3 or 4)")
        if t["lease_until"] and lease_end(t) is None:
            out.append(f"{t['id']}: bad lease_until '{t['lease_until']}' (want {LEASE_FMT})")
        for d in t["deps"]:
            if d not in ts:
                out.append(f"{t['id']}: unknown dependency '{d}'")
            elif ts[d]["status"] == "dropped" and t["status"] not in CLOSED:
                out.append(f"{t['id']}: depends on dropped '{d}' (archived): edit its deps or drop it too"
                           if ts[d].get("archived") else  # archived items are read-only: undrop refuses them
                           f"{t['id']}: depends on dropped '{d}': edit its deps, drop it too, or undrop {d}")
    color = {}

    def dfs(i, path):
        color[i] = 1
        for d in ts[i]["deps"]:
            if d not in ts:
                continue
            if color.get(d) == 1:
                out.append("cycle: " + " -> ".join(path + [i, d]))
            elif d not in color:
                dfs(d, path + [i])
        color[i] = 2
    for i in ts:
        if i not in color:
            dfs(i, [])
    return out


def skipped_here():
    """Paths this machine can't work on (TASK_SKIP_TOUCHES, comma-separated, e.g. `android` where no
    Android SDK is installed): tasks touching any of them are never offered or claimed here."""
    return [p.strip() for p in os.environ.get("TASK_SKIP_TOUCHES", "").split(",") if p.strip()]


def skipped(t):
    """The TASK_SKIP_TOUCHES paths task t touches ([] = it can be done here)."""
    skip = skipped_here()
    return overlaps(t["touches"], skip) if skip and t["touches"] else []


def is_chore(t):
    """Chores (`kind: chore`) are optional extras (more tests, small refactors): never before required work."""
    return t.get("kind") == "chore"


# D29: what is offered first, by kind. Lower class first; inside a class today's ranking (unblocks, prio, id).
# A proposal is never offered or claimable for implementation: an agent may draft it, a human decides.
KIND_CLASS = {"incident": 0, "bug": 1, "feature": 1, "investigation": 2, "infra": 2, "chore": 3}
NOT_OFFERED = ("proposal",)


def kind_class(t):
    """The ranking class of t's kind (D29): incident 0, bug/feature 1, investigation/infra 2, chore 3."""
    return KIND_CLASS.get(t.get("kind") or DEFAULT_KIND, KIND_CLASS[DEFAULT_KIND])


def is_incident(t):
    """Incidents are offered before anything else (D29), whatever else is ready."""
    return t.get("kind") == "incident"


def offerable(t):
    """False for kinds that are never offered for implementation (a proposal: a human accepts or rejects it)."""
    return t.get("kind") not in NOT_OFFERED


def no_chores():
    """Why this agent may take no chore now (TASK_NO_CHORES, set by the runner, e.g. token budget), or ""."""
    return os.environ.get("TASK_NO_CHORES", "").strip()


def required_ready(ts):
    """Required (non-chore) tasks this machine could claim now."""
    return [t for t in ts.values() if t["ready"] and not skipped(t) and not is_chore(t) and offerable(t)]


ACTIVE_WITHIN = 600  # an agent whose status branch was updated this recently (seconds) counts as active


def agent_statuses():
    """The status.json of every agent with a status/<owner> branch on the remote (see agents.py), as fetched."""
    r = remote() or "origin"
    refs = git("for-each-ref", "--format=%(refname)", f"refs/remotes/{r}/status/", check=False).stdout.split()
    out = []
    for ref in refs:
        try:
            s = json.loads(git("show", f"{ref}:status.json", check=False).stdout)
        except ValueError:
            continue
        if isinstance(s, dict):
            out.append(s)
    return out


def is_live(s, within):
    """True if an agent's status was updated within `within` seconds and it is not stopped or finished."""
    try:
        fresh = time.time() - float(s.get("updated") or 0) <= within
    except (ValueError, TypeError):
        return False
    return fresh and s.get("state") not in ("stopped", "finished")


def active_agents():
    """Agents running now, from the live status/<owner> branches (see agents.py): updated within ~10 min
    and not stopped or finished."""
    return sum(1 for s in agent_statuses() if is_live(s, ACTIVE_WITHIN))


def chore_cap(ts):
    """(cap, held): at most half of the active agents (rounded down, at least 1; none known counts as 1)
    may hold a chore at once, so there is always room for required work that becomes ready."""
    held = sum(1 for t in ts.values() if is_chore(t) and t["status"] == "in_progress" and not t["stale"])
    return max(1, active_agents() // 2), held


def chore_refusal(ts):
    """Why a chore can't be taken now (None: it can): required work ready, TASK_NO_CHORES, capacity.
    (A stale chore, whose lease expired, doesn't count as held, so it can be taken over.)"""
    req = required_ready(ts)
    if req:
        return f"required tasks are ready ({', '.join(t['id'] for t in req[:5])}): chores come after required work"
    if no_chores():
        return f"no chores for this agent now (TASK_NO_CHORES: {no_chores()})"
    cap, held = chore_cap(ts)
    if held >= cap:
        return (f"chore capacity reached: {held} chore(s) in progress, at most {cap} (half the active agents, "
                "so some stay free for required work)")
    return None


def model_level(name):
    """The level (1-4) of a model name ("sonnet", "claude-opus-5-5", "claude-fable-5-1"; a bare digit is a
    level), else None."""
    n = str(name).strip().lower()
    if n in map(str, DIFFICULTIES):
        return int(n)
    return next((lv for key, lv in MODEL_LEVELS.items() if key in n), None)


def agent_models():
    """This agent's model names (AGENT_MODELS, comma-separated, set by agents.py), or None when unset: a
    human (or an older runner) counts as having every model."""
    raw = os.environ.get("AGENT_MODELS", "")
    return [m.strip() for m in raw.split(",") if m.strip()] or None


def model_levels(models):
    """The sorted levels of `models`; None (every model) for None, an empty list or only unknown names."""
    return sorted({lv for lv in map(model_level, models or []) if lv}) or None


def ready_since(t):
    """When t became ready (epoch), from git: the later of the commit that created t and the commit that marked
    its last dependency done (or, if none says so, that last changed the dependency's file); a task can't be
    ready before it exists. None if git doesn't know."""
    ref = (board_loc() or [None])[0] or upstream() or "HEAD"

    def at(*a):
        out = git("log", ref, "-1", "--format=%ct", *a, check=False).stdout.split()
        return int(out[0]) if out else None
    times = [at("--diff-filter=A", "--", f"tasks/{t['id']}.md")]
    times += [at("--fixed-strings", f"--grep=done: {d} by") or at("--", f"tasks/{d}.md") for d in t["deps"]]
    return None if None in times else max(times)


def strong_agents():
    """Owners of live agents (status updated within RESERVE_ALIVE, not stopped or finished) with a level-4 model."""
    return sorted(str(s.get("owner") or "?") for s in agent_statuses() if is_live(s, RESERVE_ALIVE)
                  and isinstance(s.get("models"), list) and 4 in (model_levels(s["models"]) or []))


def reserved(t, strong):
    """True if difficulty-4 task t is kept for the level-4 agents `strong` (alive): it has neither waited
    RESERVE_GRACE since it became ready nor RESERVE_DEPENDENTS open dependents."""
    if t["difficulty"] < 4 or not strong or t["dependents"] >= RESERVE_DEPENDENTS:
        return False
    since = ready_since(t)
    return since is not None and time.time() - since <= RESERVE_GRACE


def fit_models(r, models, why=None):
    """The tasks of `r` (ranked, best first) that an agent with `models` should take: difficulty at most its
    strongest level + 1; at least its weakest level k (else k - 1, never lower), hardest first; a difficulty-4
    task only while no level-4 agent is alive to take it (see reserved()). `why` (a list) gets one line per
    kind of hidden task. With every model (levels None) r is returned unchanged."""
    levels = model_levels(models)
    if not levels:
        return r
    top, low, names = levels[-1], levels[0], ",".join(models)
    hidden = {}

    def hide(kind, t):
        hidden.setdefault(kind, []).append(t["id"])
    out = []
    for t in r:
        if t["difficulty"] > top + 1:
            hide("hard", t)
        else:
            out.append(t)
    strong = strong_agents() if top < 4 and any(t["difficulty"] == 4 and not is_incident(t) for t in out) else []
    for t in [t for t in out if not is_incident(t) and reserved(t, strong)]:  # an incident waits for nobody
        out.remove(t)
        hide("reserved", t)
    if low > 1:
        # an incident is never left to weaker models, and does not decide which other tasks are
        plain = [t for t in out if not is_incident(t)]
        fit = [t for t in plain if t["difficulty"] >= low] or [t for t in plain if t["difficulty"] >= low - 1]
        for t in plain:
            if t not in fit:
                hide("easy", t)
        fit = [t for t in out if t in fit or is_incident(t)]
        # stable: the kind class (D29) first, hardest first inside it, else the usual rank
        out = sorted(fit, key=lambda t: (kind_class(t), -t["difficulty"]))
    if why is not None:
        for kind, ids in hidden.items():
            n = f"{len(ids)} task{'s' * (len(ids) != 1)}"
            why.append({"reserved": f"{n} reserved for fable agents ({', '.join(strong)})",
                        "hard": f"{n} too hard for this agent's models ({names}): difficulty above {top + 1}",
                        "easy": f"{n} left to weaker models (this agent's weakest model is level {low})"}[kind]
                       + f": {', '.join(ids)}")
    return out


def ranked(ts, models=None, why=None):
    """Ready tasks, best first. By kind class first (D29): incident > bug = feature > investigation = infra >
    chore, then by unblocks, prio, id inside a class. A proposal is never offered. A chore is offered only when
    no required task is ready (and never with TASK_NO_CHORES), so a required task always ranks above every
    chore, whatever the difficulty. Then only the tasks that fit the agent's models (fit_models(); `models`
    None: AGENT_MODELS, [] or unset: every model; an incident is never reserved or left to weaker models)."""
    r = [t for t in ts.values() if t["ready"] and not skipped(t) and offerable(t)]
    if no_chores() or any(not is_chore(t) for t in r):
        r = [t for t in r if not is_chore(t)]
    r = sorted(r, key=lambda t: (kind_class(t), -t["dependents"], t["prio"], t["id"]))
    return fit_models(r, agent_models() if models is None else models, why)


def avoided():
    """Tasks this agent gave up over budget (TASK_AVOID, set by agents.py): offered last, so another
    agent continues them first; still offered when nothing else is ready."""
    return {i.strip() for i in os.environ.get("TASK_AVOID", "").split(",") if i.strip()}


def offered(ts, why=None):
    """ranked(), with the tasks this agent should leave to others moved to the end: first those that
    touch the same files as a task someone is working on (conflicts), last the ones it gave up."""
    skip, who = avoided(), me()
    r = ranked(ts, why=why)
    if any(is_chore(t) for t in r) and chore_refusal(ts):  # capacity reached: no chore to offer
        r = []  # ranked() offers chores only when nothing required is ready
    # stable: keeps the rank otherwise; an incident stays first (D29) even if crowded or given up
    return sorted(r, key=lambda t: (not is_incident(t), t["id"] in skip, bool(crowded(t, ts, who))))


# ---------- git ----------
def git(*a, check=True, env=None, input=None):
    p = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env, input=input)
    if check and p.returncode:
        sys.exit(f"git {' '.join(a)} failed:\n{p.stderr.strip()}")
    return p


PUSH_FAILURE = "tfp-push-failed"  # in the git dir: the push the remote refused last, read by agents.py
CMD, push_error = [""], [""]  # the tasks.py command running, git's error of the last failed push
push_moved = [False]  # the branch of the last failed push had moved past the commit we built on
REASON = [""]  # the reason of a `hold` running: the runner retries the hold with it once pushes work


def pushed(*a, base=None):
    """git push; returns True if it worked, else remembers git's error (on one line) for push_failed().
    `base` is (remote, branch, commit our push was built on). If the branch has moved past that commit
    when the push fails, the push lost a race whatever the remote says: a protected branch answers a
    race with GH006 ("protected branch hook declined") instead of "fetch first". `base` may also be a list of
    such tuples (an --atomic push of several branches): the push lost a race if any of them moved."""
    p = git("push", *a, check=False)
    push_moved[0] = False
    if p.returncode:
        push_error[0] = " | ".join(l.strip() for l in p.stderr.splitlines() if l.strip()) or f"exit {p.returncode}"
        for r, branch, sha in ([base] if base and isinstance(base, tuple) else base or []):
            now = git("ls-remote", r, f"refs/heads/{branch}", check=False).stdout.split()
            push_moved[0] = push_moved[0] or (bool(now) and now[0] != sha)
    return p.returncode == 0


def upstream_base():
    """(remote, branch, commit) of the upstream as we last fetched it: the `base` of a push of HEAD."""
    r, branch = upstream().split("/", 1)
    return r, branch, git("rev-parse", "@{u}").stdout.strip()


# git's words for a push that lost a race with another agent's push (retrying helps), and for a remote that
# refuses it (auth, permissions, a protected branch, a hook: retrying won't help). A refusal word wins; an
# error with neither (a network blip, an HTTP 500) is retried like a race but reported as a failure in the end.
RACE_ERRORS = ("non-fast-forward", "fetch first", "cannot lock ref", "failed to lock", "failed to update ref",
               "incorrect old value", "stale info", "(failed)")
REFUSED_ERRORS = ("hook declined", "denied", "permission", "protected branch", "authentication", "unauthorized",
                  "forbidden", "error: 403", "not allowed", "refusing", "denying", "push declined", "rule violation")
RACE_HINT = "lost the push race"  # in the message of a command whose pushes lost every race; agents.py retries it
# GitHub's protected-branch refusal (GH006) also comes, without a reason, for a valid fast-forward push now and
# then: retried like an unknown error, so it counts as a refusal (PUSH FAILED) only if it persists
TRANSIENT_ERRORS = ("gh006",)
RETRY_PAUSE = 2  # seconds before trying again after a push failure that was no lost race


def refused(err=None):
    """True if git's push error (default: the last failed push) is a refusal: retrying won't help.
    The last failed push is never a refusal if its branch had moved on (see pushed())."""
    if err is None and push_moved[0]:
        return False
    e = (push_error[0] if err is None else err).lower()
    return not any(w in e for w in TRANSIENT_ERRORS) and any(w in e for w in REFUSED_ERRORS)


def lost_race(err=None):
    """True if git's push error (default: the last failed push) is a lost race, not a refusal."""
    if err is None and push_moved[0]:
        return True
    e = (push_error[0] if err is None else err).lower()
    return any(w in e for w in RACE_ERRORS) and not refused(e)


def push_failed(tid, hint):
    """Exit with `PUSH FAILED: <git error>` and a hint, no traceback. Also leaves the failure in the git
    dir for the runner (agents.py), so it stops starting sessions on a task whose pushes keep failing."""
    err = push_error[0] or "unknown error"
    try:
        f = ROOT / git("rev-parse", "--git-path", PUSH_FAILURE).stdout.strip()
        f.write_text(json.dumps(dict(task=tid, cmd=CMD[0], error=err, at=int(time.time()),
                                     **({"reason": REASON[0]} if REASON[0] else {}))))
    except OSError:
        pass
    sys.exit(f"PUSH FAILED: {err}\n{hint}")


def upstream():
    p = git("rev-parse", "--abbrev-ref", "@{u}", check=False)
    return p.stdout.strip() if p.returncode == 0 else None


CONFLICT_HELP = """Your work is safe. Follow AGENTS.md "Merge conflicts":
  a. obvious fix: edit the files, `git add` them, `git rebase --continue` (or `git commit` for a merge)
  b. many conflicts: `git rebase --abort`, then `git merge origin/main` (resolve once, not per commit)
  c. unclear: `python tasks.py redo <id>` (saves this attempt, restarts from main; use it as a reference)
  d. the tasks disagree on design: `python tasks.py release <id> --note "..."` after (c)"""


def merge_state():
    """'rebase' / 'merge' if one is unfinished in ROOT (usually conflicts), else None."""
    for op, marker in (("rebase", "rebase-merge"), ("rebase", "rebase-apply"), ("merge", "MERGE_HEAD")):
        if (ROOT / git("rev-parse", "--git-path", marker).stdout.strip()).exists():
            return op
    return None


def conflicted():
    return git("diff", "--name-only", "--diff-filter=U", check=False).stdout.split()


def no_unfinished_merge():
    op = merge_state()
    if op:
        sys.exit(f"CONFLICT: a {op} is in progress (unresolved: {' '.join(conflicted()) or 'none'}); "
                 f"finish or abort it first.\n{CONFLICT_HELP}")


def sync():
    """Catch up with main: rebase our unpushed commits, or merge main if they contain a merge (a merged
    wip/<id>, or `git merge origin/main` after conflicts). A rebase would flatten that merge and replay
    every merged commit, with the very conflicts the merge resolved."""
    no_unfinished_merge()
    if not upstream():
        loc = board_loc()  # no main to catch up with, but a board on a remote still needs fetching
        if loc and loc[1]:
            git("fetch", "-q", loc[1], check=False)
        return
    fetched = git("fetch", "-q", check=False).returncode == 0  # failed: the pull below reports it
    if fetched and git("merge-base", "--is-ancestor", "@{u}", "HEAD", check=False).returncode == 0:
        return  # main is already in our history: nothing to catch up (and nothing to flatten)
    how = "--no-rebase" if git("rev-list", "--merges", "-n1", "@{u}..HEAD").stdout.strip() else "--rebase"
    if git("pull", how, "--no-edit", "--autostash", check=False).returncode:
        if merge_state():
            sys.exit(f"CONFLICT while catching up with main in: {' '.join(conflicted())}\n{CONFLICT_HELP}")
        git("pull", how, "--no-edit", "--autostash")  # not a conflict: fail with git's own message


def check_cmd(root=None):
    """The project's validation command: $TASK_CHECK, else the first line of .taskcheck (in `root`,
    default ROOT), else None."""
    if os.environ.get("TASK_CHECK"):
        return os.environ["TASK_CHECK"]
    f = Path(root or ROOT) / ".taskcheck"
    lines = [l.strip() for l in f.read_text().splitlines() if l.strip() and not l.startswith("#")] if f.exists() else []
    return lines[0] if lines else None


def check_limits():
    """(timeout, slow) in seconds for the check: TASK_CHECK_TIMEOUT (default 900: it must end well within
    an agent's 30-min session) and TASK_CHECK_SLOW (default 120: above this, `done` warns)."""
    return (int(os.environ.get("TASK_CHECK_TIMEOUT") or 900), int(os.environ.get("TASK_CHECK_SLOW") or 120))


def run_check(cmd, timeout=None, cwd=None):
    """Run .taskcheck in sh on every OS (on Windows: Git for Windows' bash), so one command line works
    for the whole team. Output is decoded as UTF-8 and never fails on bytes that aren't (a tool printing
    in the console's code page must not hide the failure). After `timeout` seconds the check and
    everything it started is killed; the result then has timed_out set."""
    argv = ["/bin/sh", "-c", cmd]
    if os.name == "nt":
        git_root = Path(git("--exec-path").stdout.strip()).parents[2]  # <Git>/mingw64/libexec/git-core
        bash = [b for b in (git_root / "bin" / "bash.exe", git_root / "usr" / "bin" / "bash.exe") if b.exists()]
        argv = [str(bash[0]), "-c", cmd] if bash else ["cmd", "/c", cmd]
    p = subprocess.Popen(argv, cwd=cwd or ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", errors="replace", start_new_session=os.name != "nt")
    timed_out = False
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:  # kill the whole tree: a test server left running would hold the pipes
        timed_out = True
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, 9)
        out, err = p.communicate()
    r = subprocess.CompletedProcess(argv, p.returncode, out, err)
    r.timed_out = timed_out
    return r


def dirty():
    return git("status", "--porcelain", "--untracked-files=no").stdout.strip()


def code_changed(since):
    """True if anything outside tasks/ changed between commit `since` and HEAD (heartbeats don't count)."""
    return git("diff", "--quiet", since, "HEAD", "--", ".", ":(exclude)tasks", check=False).returncode != 0


def me():
    return (os.environ.get("TASK_OWNER") or git("config", "user.name", check=False).stdout.strip()
            or "unknown")


def remote():
    u = upstream()
    return u.split("/", 1)[0] if u else None


def publish(paths, msg):
    """Commit the working-tree state of `paths` (task files) directly on top of the upstream branch and
    push only that commit, so a status change never carries unfinished local commits to main (only `done`
    pushes code, after the check). Local commits are then replayed on top of it. Returns False if the push
    lost a race. Either way the files are back as HEAD has them, so the caller can re-read and retry.
    On a migrated board the files are in this process's copy of it and go to branch `board` instead."""
    if board_loc():
        return publish_board(paths, msg)
    up = upstream()
    r, branch = up.split("/", 1)
    base = git("rev-parse", up).stdout.strip()
    rels = [Path(p).resolve().relative_to(ROOT).as_posix() for p in paths]
    index = ROOT / git("rev-parse", "--git-path", "tfp-index").stdout.strip()
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}  # a private index: the agent's staged work stays
    try:
        git("read-tree", base, env=env)
        for rel in rels:
            if (ROOT / rel).exists():
                blob = git("hash-object", "-w", "--", rel).stdout.strip()
                git("update-index", "--add", "--cacheinfo", f"100644,{blob},{rel}", env=env)
            else:
                git("update-index", "--force-remove", "--", rel, env=env)
        tree = git("write-tree", env=env).stdout.strip()
    finally:
        index.unlink(missing_ok=True)
    new = git("commit-tree", tree, "-p", base, "-m", msg).stdout.strip()
    ok = pushed("-q", r, f"{new}:refs/heads/{branch}", base=(r, branch, base))
    tracked = set(git("ls-tree", "-r", "--name-only", "HEAD", "--", *rels).stdout.split())
    if tracked:
        git("checkout", "HEAD", "--", *sorted(tracked))
    for rel in rels:
        if rel not in tracked:
            (ROOT / rel).unlink(missing_ok=True)
    if not ok:
        return False
    git("update-ref", f"refs/remotes/{up}", new)
    if git("rebase", "-q", "--autostash", "--onto", new, base, check=False).returncode:
        git("rebase", "--abort", check=False)
        print(f"warning: could not replay your local commits on top of {up}: run `git pull --rebase`",
              file=sys.stderr)
    return True


def update(tid, msg, guard, append=None, extra=None, with_code=False, **fields):
    """Compare-and-swap on one task file. Pull, let guard(t) veto (returns an error string) on the
    freshest state, commit the field change, push. The push only succeeds if nobody pushed in between;
    if it is rejected, drop our commit and start over, so the guard always judges the winner's state.
    `append` is a line (or append(t) returns it) added to the end of the file (the Notes section). `extra(t)` may write more files
    (returns their paths) that go into the same commit. Only the task files are pushed, never local code
    commits, unless `with_code` (done, after the check). Returns (task, error)."""
    for _ in range(5):
        sync()
        ts = analyze(load())
        if tid not in ts:
            sys.exit(f"no such task: {tid}")
        if ts[tid].get("archived"):  # loaded for a dep only: the archive is history, nothing changes there
            sys.exit(f"REFUSED: {tid} is archived (tasks/{ARCHIVE}/): it was done or dropped long ago")
        t = ts[tid]
        err = guard(t)
        if err:
            return t, err
        m = msg(t) if callable(msg) else msg
        set_fields(t, **fields)
        line = append(t) if callable(append) else append
        if line:
            write(t["path"], t["path"].read_text().rstrip("\n") + f"\n{line}\n")
        paths = [str(t["path"]), *map(str, extra(t) if extra else [])]
        if board_loc():  # the board has its own branch: code (done) to main, the task file to `board`,
            if publish_board(paths, m, with_code=with_code):  # both in one atomic push
                return t, None
        elif not git("status", "--porcelain", "--", *paths).stdout.strip():
            return t, None
        elif upstream() and not with_code:
            if publish(paths, m):
                return t, None
        else:
            git("add", *paths)
            git("commit", "-m", m, "--", *paths)
            if not upstream() or pushed(base=upstream_base()):
                return t, None
            git("reset", "--keep", "HEAD~1")  # forget our commit, re-read, re-judge
        if refused():
            break
        if not lost_race():
            time.sleep(RETRY_PAUSE)  # e.g. GH006 for a valid push: give the remote a moment
    if not lost_race():  # refused, or failed 5 times for another reason than a lost race
        push_failed(tid, f"Could not record '{m}' on the board: the remote refuses the push (auth, "
                    "permissions, a protected branch, a hook?), so retrying won't help. Nothing changed on the "
                    f"board. Only a human can fix it: stop working on {tid} and end the session.")
    sys.exit(f"BUSY: could not record '{m}' on the board: {RACE_HINT} 5 times (other agents pushed in between: "
             f"{push_error[0]}). Nothing changed on the board and {tid} is not blocked; try again.")


def owned_by_me(t):
    if t["status"] != "in_progress" or t["owner"] != me():
        return f"{t['id']} is {t['status']} (owner: {t['owner'] or '-'}), not owned by {me()}"
    return None


def frozen(ref=None):
    """The freeze reason, or None. With ref: as on that commit (the dashboard reads origin/main)."""
    ref = ref or (board_loc() or [None])[0]
    if ref:
        p = git("show", f"{ref}:tasks/{FREEZE}", check=False)
        return (p.stdout.strip() or "frozen") if p.returncode == 0 else None
    f = DIR / FREEZE
    return (f.read_text().strip() or "frozen") if f.exists() else None


def set_frozen(reason):
    """Create (reason) or remove (None) tasks/FROZEN in one pushed commit, retrying lost push races."""
    for _ in range(5):
        sync()
        load()  # a migrated board: refreshes this process's copy (DIR) of the fetched board
        f = DIR / FREEZE
        if (reason is None) == (not f.exists()):
            return False
        if reason is None:
            f.unlink()
        else:
            write(f, reason + "\n")
        m = f"{'freeze' if reason else 'unfreeze'}: board by {me()}"
        if board_loc():
            if publish_board([str(f)], m):
                return True
            continue
        if not upstream():
            git("add", "-A", "--", str(f))
            git("commit", "-qm", m, "--", str(f))
            return True
        if publish([str(f)], m):
            return True
    sys.exit("could not push after 5 attempts (network/auth problem?)")


def wip_branch(tid):
    return f"wip/{tid}"


# wip/<id> holds a task's unfinished work. It is force-pushed (rebased work replaces the older backup),
# but only as a compare-and-swap: a clone overwrites or deletes it only if the branch is what this clone
# pushed there last, or if every commit on it is already in what we push. Otherwise another agent saved
# work there that we don't have: a late backup from a machine whose task was taken over (it slept past
# its lease), or an owner that didn't merge wip/<id> after claiming. A blind `push -f` lost that work
# (found by model checking, paper/tla); this refuses instead, and the push itself is atomic
# (--force-with-lease against the value we just read).
def wip_record(tid):
    """File in the git dir: the commit this clone last pushed to wip/<tid>."""
    return ROOT / git("rev-parse", "--git-path", f"tfp-wip/{tid}").stdout.strip()


def forget_wip(tid):
    wip_record(tid).unlink(missing_ok=True)


def remote_wip(tid):
    """The commit on <remote>/wip/<tid>: '' if there is none, None if the remote can't be read."""
    p = git("ls-remote", "--heads", remote(), f"refs/heads/{wip_branch(tid)}", check=False)
    if p.returncode:
        push_error[0] = " | ".join(l.strip() for l in p.stderr.splitlines() if l.strip()) or "ls-remote failed"
        return None
    return p.stdout.split()[0] if p.stdout.split() else ""


def wip_safe(tid, now, src):
    """True if `src` may replace wip/<tid> at commit `now`: we pushed `now` ourselves, or every commit of
    `now` is in `src` (as the same change: rebased commits count, `git cherry`)."""
    rec = wip_record(tid)
    if not now or (rec.exists() and rec.read_text().strip() == now):
        return True
    if git("cat-file", "-e", f"{now}^{{commit}}", check=False).returncode:
        git("fetch", "-q", remote(), f"refs/heads/{wip_branch(tid)}", check=False)
    p = git("cherry", src, now, check=False)
    return p.returncode == 0 and not any(l.startswith("+") for l in p.stdout.splitlines())


def push_wip(tid, src="HEAD"):
    """Back up `src` to wip/<tid> as a compare-and-swap. Returns "ok", "behind" (wip/<tid> has commits
    `src` lacks: merge it first) or "failed" (push_error says why: a lost race or a refusal)."""
    now = remote_wip(tid)
    if now is None:
        return "failed"
    if not wip_safe(tid, now, src):
        return "behind"
    sha = git("rev-parse", src).stdout.strip()
    if not pushed("-q", f"--force-with-lease=refs/heads/{wip_branch(tid)}:{now}", remote(),
                  f"{sha}:refs/heads/{wip_branch(tid)}"):
        return "failed"
    rec = wip_record(tid)
    rec.parent.mkdir(parents=True, exist_ok=True)
    rec.write_text(sha + "\n")
    return "ok"


def delete_wip(tid, src="HEAD"):
    """Delete wip/<tid> once its work is in `src` (done: on main; redo: in the saved attempt). Commits on
    it that `src` lacks were saved by another agent: keep the branch and say so."""
    now = remote_wip(tid)
    if now and wip_safe(tid, now, src):
        git("push", "-q", f"--force-with-lease=refs/heads/{wip_branch(tid)}:{now}", remote(), "--delete",
            wip_branch(tid), check=False)
    elif now:
        print(f"note: kept {remote()}/{wip_branch(tid)}: it has commits that are not in this task's result "
              "(another agent saved work there); a human should look at them", file=sys.stderr)
    forget_wip(tid)


def attempts(tid):
    """Saved earlier attempts of a task (by `redo`), oldest first."""
    r = remote()
    out = (git("ls-remote", "--heads", r, f"{wip_branch(tid)}-attempt*", check=False).stdout if r
           else git("branch", "--list", "--format=refs/heads/%(refname:short)", f"{wip_branch(tid)}-attempt*").stdout)
    names = [l.split("refs/heads/", 1)[1] for l in out.splitlines() if "refs/heads/" in l]
    return sorted(names, key=lambda n: int(n.rsplit("attempt", 1)[1] or 0))


# ---------- the board on its own branch (D12) ----------
# A migrated project (`tasks.py board init`) keeps tasks/ on branch `board`, not on main: main holds code only.
# Reads come from <remote>/board as last fetched. Every change is one commit built with git plumbing on top
# of it (no checkout) and pushed without force, so the push is the same compare-and-swap as on main: it fails
# if anyone pushed to `board` in between, and update() retries on the winner's state (LOST RACE).
# A project without a `board` branch holding tasks/ keeps its board on main, as before (detected each time).
BOARD = "board"
_board_dir = []  # this process's own copy of the board's tasks/ (other tasks.py processes may run in the clone)


def board_loc():
    """(ref, remote) of the board when it has its own branch: ("refs/remotes/origin/board", "origin"), or
    ("refs/heads/board", None) in a project without any remote. None: the board is on main (not migrated).
    Migrated means: the board branch has tasks/ AND the code branch no longer has it (`board init` moves it),
    so a stray branch named `board` made from an unmigrated main (which still has tasks/) changes nothing."""
    def has(rev):
        return git("rev-parse", "--verify", "-q", rev, check=False).returncode == 0
    u = upstream()
    if u:
        r, branch = u.split("/", 1)
    else:
        remotes = git("remote", check=False).stdout.split()
        r = "origin" if "origin" in remotes else (remotes[0] if remotes else None)
        branch = git("rev-parse", "--abbrev-ref", "HEAD", check=False).stdout.strip()
    if r:  # the remote's board; the code branch as on the remote (HEAD if it has no such branch)
        ref, code = f"refs/remotes/{r}/{BOARD}", f"refs/remotes/{r}/{branch}"
        if not branch or not has(f"{code}^{{commit}}"):
            code = "HEAD"
    else:  # no remote at all: the local branch
        ref, code = f"refs/heads/{BOARD}", "HEAD"
    if has(f"{ref}:tasks") and not has(f"{code}:tasks"):
        return ref, r
    return None


def board_name():
    """The board's ref as people write it ("origin/board", or "board" without a remote); None if on main."""
    loc = board_loc()
    return loc[0].split("/", 2)[2] if loc else None


BOARD_EDIT = ("python tasks.py show <id> > t.md, edit t.md, python dashboard/taskedit.py <id> < t.md "
              "(or the dashboard's editor)")  # how a human edits a task on a migrated board


def stray_tasks():
    """On a migrated board, the refusal for code (HEAD) that has a tasks/ folder again (an old `new` commit
    replayed by a rebase, a hand-made task file), else None. Pushed to main, it would silently move the board
    back there for everyone: board_loc() counts a project as migrated only while main has no tasks/."""
    if not board_loc() or git("rev-parse", "--verify", "-q", "HEAD:tasks", check=False).returncode:
        return None
    return (f"REFUSED: your branch has a tasks/ folder, but the board is on branch {board_name()}: pushing it "
            f"to {code_branch()} would move the board back to {code_branch()} for every agent. Remove it from "
            "your branch (`git rm -r -q tasks`, commit) and run the command again. Tasks live on the board: add "
            f"one with python tasks.py new, read one with python tasks.py show <id>, edit one with: {BOARD_EDIT}.")


def code_branch():
    """The branch code goes to (main): the upstream's branch name, else the checked-out branch."""
    u = upstream()
    return u.split("/", 1)[1] if u else (git("rev-parse", "--abbrev-ref", "HEAD", check=False).stdout.strip() or "main")


def board_files(ref):
    """Write tasks/ as on `ref` into this process's own folder and return it. Rewritten on every load(), so
    it always shows `ref` (edits of a publish that lost its race are thrown away)."""
    if not _board_dir:
        d = tempfile.mkdtemp(prefix="tfp-board-")
        atexit.register(shutil.rmtree, d, True)
        _board_dir.append(Path(d))
    out = _board_dir[0] / "tasks"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    rows = [l.split("\t", 1) for l in git("ls-tree", "-z", f"{ref}:tasks").stdout.split("\0") if "\t" in l]
    blobs = [(info.split()[2], name) for info, name in rows if info.split()[1] == "blob"]
    if blobs:
        p = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch"], capture_output=True, check=True,
                           input="".join(f"{sha}\n" for sha, _ in blobs).encode())
        data, pos = p.stdout, 0
        for _, name in blobs:  # "<sha> blob <size>\n<content>\n" each
            nl = data.index(b"\n", pos)
            size = int(data[pos:nl].split()[2])
            (out / name).write_bytes(data[nl + 1:nl + 1 + size])
            pos = nl + 1 + size + 1
    return out


def publish_board(paths, msg, with_code=False):
    """Commit the files `paths` (in this process's copy of the board) on top of the board branch and push
    that commit without force: it lands only if nobody pushed to `board` in between. `with_code` (done):
    the code (HEAD) goes to main in the same --atomic push, a fast-forward like today, so either both land
    or neither does. Returns False if the push failed (push_error says why), True if it landed or nothing
    changed. Either way the copy then shows the board as it is (with our commit, or the old state for the
    caller to re-read and retry)."""
    ref, r = board_loc()
    base = git("rev-parse", ref).stdout.strip()
    index = ROOT / git("rev-parse", "--git-path", f"tfp-board-index.{os.getpid()}").stdout.strip()
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}  # a private index: the agent's staged work stays
    try:
        git("read-tree", base, env=env)
        for p in map(Path, paths):
            rel = "tasks/" + p.resolve().relative_to(DIR.resolve()).as_posix()
            if p.exists():
                blob = git("hash-object", "-w", "--", str(p)).stdout.strip()
                git("update-index", "--add", "--cacheinfo", f"100644,{blob},{rel}", env=env)
            else:
                git("update-index", "--force-remove", "--", rel, env=env)
        tree = git("write-tree", env=env).stdout.strip()
    finally:
        index.unlink(missing_ok=True)
    ok, new = True, None
    if tree != git("rev-parse", f"{base}^{{tree}}").stdout.strip():  # else: nothing to record
        new = git("commit-tree", tree, "-p", base, "-m", msg).stdout.strip()
    specs, bases = ([f"{new}:refs/heads/{BOARD}"], [(r, BOARD, base)]) if new else ([], [])
    code = None  # (upstream, HEAD) when the code goes to main too
    if with_code and r and upstream():
        head = git("rev-parse", "HEAD").stdout.strip()
        if head != git("rev-parse", "@{u}").stdout.strip():
            if stray_tasks():  # never push a tasks/ folder to main: it would un-migrate the board
                sys.exit(stray_tasks())
            code = (upstream(), head)
            specs.append(f"{head}:refs/heads/{code[0].split('/', 1)[1]}")
            bases.append(upstream_base())
    if r and specs:  # each ref a fast-forward without force: both compare-and-swaps hold
        ok = pushed("--atomic", "-q", r, *specs, base=bases)
        if ok and new:
            git("update-ref", ref, new, check=False)
        if ok and code:
            git("update-ref", f"refs/remotes/{code[0]}", code[1], check=False)
    elif new and not r:  # no remote: the local branch, still a compare-and-swap
        p = git("update-ref", ref, new, base, check=False)
        ok = p.returncode == 0
        push_error[0] = "" if ok else (p.stderr.strip() or "cannot lock ref: the board moved")
    board_files(ref)
    return ok


def cmd_board(a):
    """`board init`: move tasks/ from main to a new branch `board`, one commit on each side, pushed together
    (--atomic), so no agent ever sees the board in both places or in neither. `board where`: say where it is."""
    if a.action == "where":
        return print(f"board on branch {board_name()}" if board_loc() else
                     f"board on {code_branch()} (tasks/): not migrated")
    no_unfinished_merge()
    if dirty():
        sys.exit("REFUSED: uncommitted changes: commit or stash them first")
    sync()
    if board_loc():
        sys.exit(f"the board is on branch {board_name()} already")
    if git("rev-parse", "--verify", "-q", "HEAD:tasks", check=False).returncode:
        sys.exit("no tasks/ folder on this branch: nothing to move")
    if upstream() and git("rev-list", "--count", "@{u}..HEAD").stdout.strip() != "0":
        sys.exit(f"REFUSED: you have unpushed commits: push or move them first (only the move goes to {upstream()})")
    r = remote()
    if not r and git("remote", check=False).stdout.strip():
        sys.exit("REFUSED: this branch has no upstream: `git push -u <remote> <branch>` first")
    head, branch, who = git("rev-parse", "HEAD").stdout.strip(), code_branch(), me()
    entry = f"040000 tree {git('rev-parse', 'HEAD:tasks').stdout.strip()}\ttasks\n".encode()
    # as bytes: a text-mode pipe would turn \n into \r\n on Windows, and the entry would be named "tasks\r"
    p = subprocess.run(["git", "-C", str(ROOT), "mktree"], capture_output=True, input=entry)
    tree = p.stdout.decode().strip()
    # main's history is the board's parent: claims and dones from before the move stay readable (board.py
    # history, claimed_version); from now on only board commits follow
    board_c = (git("commit-tree", tree, "-p", head, "-m", f"board init: tasks/ moved here from {branch} by {who}",
                   check=False).stdout.strip() if p.returncode == 0 else "")
    if not board_c or git("rev-parse", "--verify", "-q", f"{board_c}:tasks", check=False).returncode:
        sys.exit(f"could not build the board commit (git mktree: {p.stderr.decode(errors='replace').strip()}); "
                 "nothing changed")
    git("rm", "-r", "-q", "--", "tasks")
    git("commit", "-qm", f"board init: tasks/ moved to branch {BOARD} by {who}")
    if r:
        if not pushed("--atomic", "-q", f"--force-with-lease=refs/heads/{BOARD}:", r,
                      f"{board_c}:refs/heads/{BOARD}", f"HEAD:refs/heads/{branch}", base=(r, branch, head)):
            git("reset", "-q", "--hard", head)
            sys.exit(f"REFUSED: could not push the move ({push_error[0]}); nothing changed. Try again.")
        git("fetch", "-q", r, check=False)
    else:  # create only (a `board` branch without tasks/ is not overwritten); else undo the move
        p = git("update-ref", f"refs/heads/{BOARD}", board_c, "", check=False)
        if p.returncode:
            git("reset", "-q", "--hard", head)
            sys.exit(f"REFUSED: could not create branch {BOARD} ({p.stderr.strip()}); nothing changed.")
    print(f"MIGRATED: the board is on branch {BOARD} now, {branch} holds code only. Agents, the runner and the "
          f"dashboard read it from {board_name()} after their next fetch (they need this tasks.py).")


def cmd_show(a):
    """Print a task file as it is on the board (on a migrated board there is no tasks/ folder to read)."""
    t = with_archived(load(), [a.id]).get(a.id) or sys.exit(f"no such task: {a.id}")
    print(t["path"].read_text(), end="")


# ---------- commands ----------
def cmd_new(a):
    if board_loc():  # migrated: the new task goes straight to `board` (there is no tasks/ here to commit)
        sync()
        for _ in range(5):
            if a.id in with_archived(load(), [a.id]):
                sys.exit("exists")
            write_new(a, DIR / f"{a.id}.md")
            if publish_board([str(DIR / f"{a.id}.md")], f"new task: {a.id} by {me()}"):
                return print(f"created {a.id} on branch {board_name()}")
            if refused():
                push_failed(a.id, "Could not add the task to the board: the remote refuses the push.")
            if not lost_race():  # e.g. a network error or GH006: give the remote a moment (as update())
                time.sleep(RETRY_PAUSE)
            git("fetch", "-q", check=False)
        if not lost_race():  # failed 5 times, not because other agents pushed in between
            push_failed(a.id, f"Could not add {a.id} to the board: the push keeps failing (network, the remote?). "
                        "Nothing changed on the board.")
        sys.exit(f"BUSY: could not add {a.id} to the board: {RACE_HINT} 5 times; try again.")
    DIR.mkdir(exist_ok=True)
    p = DIR / f"{a.id}.md"
    if p.exists() or a.id in with_archived({}, [a.id], None):  # an archived id stays taken: deps name it
        sys.exit("exists")
    write_new(a, p)
    print(f"created {p.relative_to(ROOT)}")


def write_new(a, p):
    touches = f"touches: [{a.touches}]\n" if a.touches else ""
    if a.quality_exempt is not None and not a.quality_exempt.strip():
        sys.exit("--quality-exempt needs a reason (why this task produces no code to test and review)")
    exempt = f"quality: exempt\nquality_reason: {a.quality_exempt.strip()}\n" if a.quality_exempt else ""
    kind = new_kind(a)
    line = "" if kind == DEFAULT_KIND else f"kind: {kind}\n"  # no kind: is a feature (and reads as before)
    diff = f"difficulty: {a.difficulty}\n" if a.difficulty else ""
    write(p, f"---\ntitle: {a.title}\nstatus: todo\nowner:\ndeps: [{a.deps}]\n{touches}{line}{exempt}{diff}"
             f"prio: {a.prio}\n---\n" + kind_template(kind))


def new_kind(a):
    """The kind for `new`: --kind, or chore for --chore (its alias), else feature. Unknown kinds are refused."""
    kind = (a.kind or "").strip()
    if a.chore and kind and kind != "chore":
        sys.exit(f"--chore means --kind chore: it can't be combined with --kind {kind}")
    kind = kind or ("chore" if a.chore else DEFAULT_KIND)
    if kind not in KINDS:
        sys.exit(f"unknown kind '{kind}': want one of {', '.join(KINDS)}")
    return kind


GENERIC_TEMPLATE = "## Goal\n\n## Acceptance criteria\n- [ ] \n\n## Notes\n"


def kind_template(kind):
    """The starting body of a new task of this kind: the project's templates/kinds/<kind>.md (to adapt them),
    else the one next to tasks.py (TFP's), else an empty Goal / Acceptance criteria / Notes skeleton."""
    for d in (ROOT, Path(__file__).resolve().parent):
        f = d / "templates" / "kinds" / f"{kind}.md"
        if f.is_file():
            text = f.read_text()
            return text if text.endswith("\n") else text + "\n"
    return GENERIC_TEMPLATE


def kind_filter(a, ts):
    """--kind of list/status/graph: refuses an unknown kind; the tasks of that kind (all of them without it)."""
    k = getattr(a, "kind", None)
    if not k:
        return ts
    if k not in KINDS:
        sys.exit(f"unknown kind '{k}': want one of {', '.join(KINDS)}")
    return {i: t for i, t in ts.items() if t["kind"] == k}


def progress(ts):
    """Required progress, chores excluded: 'done/total' over the required tasks that weren't dropped."""
    req = [t for t in ts.values() if not is_chore(t) and t["status"] not in ("dropped", INBOX)]
    return f"{sum(t['status'] == 'done' for t in req)}/{len(req)}"


def cmd_list(a):
    ts = analyze(load(archived=a.all))  # the archive only with --all
    shown = kind_filter(a, ts if a.all else active(ts))
    header = f"{'ID':24} {'STATUS':12} {'OWNER':20} {'UNBLOCKS':8} DIFF READY  {'KIND':13} TITLE"
    print(header)
    inbox = [t for t in shown.values() if t["status"] == INBOX]  # not part of the plan yet: `inbox` lists them
    for chores in (False, True):
        items = [t for t in sorted(shown.values(), key=lambda t: (t["level"], -t["dependents"], t["id"]))
                 if is_chore(t) == chores and t["status"] != INBOX and not (a.status and t["status"] != a.status)]
        if chores:
            if not items:
                break
            print(f"\nChores (optional, only taken when no required task is ready):\n{header}")
        for t in items:
            st = "HOLD" if t["hold"] else "stale" if t["stale"] else t["status"]
            print(f"{t['id']:24} {st:12} {t['owner'][:20]:20} {t['dependents']:<8} {t['difficulty']:<4} "
                  f"{'yes' if t['ready'] else '-':6} {t['kind']:13} {t['title']}")
        if not chores:
            print(f"\nrequired done: {progress(ts if a.all else active(ts))}")
    if inbox and a.status in (None, INBOX):
        print(f"\ninbox ({len(inbox)}, waiting for a human: python tasks.py inbox): "
              + ", ".join(t["id"] for t in sorted(inbox, key=lambda t: t["id"])))


def cmd_next(a):
    sync()
    if frozen():
        return print(f"FROZEN: {frozen()}\nThe board is frozen while humans change the plan: claim nothing new. "
                     "Finish a task you already own; otherwise stop.")
    ts, why = analyze(load()), []
    r, who = offered(ts, why), me()
    if not r:
        print("no ready tasks (all claimed, done, or blocked)" if not why else "no ready task for this agent's models")
    for t in r[:a.n]:
        stale = f"  (stale: takeover from {t['owner']})" if t["stale"] else ""
        gave_up = "  (you gave it up: leave it to another agent if you can)" if t["id"] in avoided() else ""
        busy = "".join(f"  (same files as {o['id']}, in progress: {', '.join(p)})" for o, p in crowded(t, ts, who))
        print(f"{t['id']:24} unblocks {t['dependents']:<3} prio {t['prio']}  diff {t['difficulty']}  "
              f"{t['title']}{stale}{gave_up}{busy}")
    for w in why:
        print(f"hidden: {w}")


def cmd_claim(a):
    sync()
    if frozen() and not a.force:
        sys.exit(f"FROZEN: {frozen()}\nThe board is frozen while humans change the plan: claim nothing new, "
                 "stop. (Humans: --force claims anyway.)")
    ts, why = analyze(load()), []
    r = [] if a.id else offered(ts, why)  # by explicit id: no model filter, no reservation
    tid = a.id or (r[0]["id"] if r else None)
    if not tid or tid not in ts:
        sys.exit("no such / no ready task" + "".join(f"\nhidden: {w}" for w in why))
    who = a.who or me()
    prev = {}

    def guard(t):
        if t["status"] == "dropped":
            return f"{tid} was dropped (the plan changed): pick another task: python tasks.py next"
        if t["status"] == INBOX:  # also with --force: only a human's `accept` puts it on the plan
            return (f"{tid} is in the inbox: not part of the plan until a human accepts it "
                    f"(python tasks.py accept {tid}). Pick another task: python tasks.py next")
        if not offerable(t) and not a.force:  # a human accepts or rejects a proposal, nobody implements it
            return (f"{tid} is a {t['kind']}: never claimed for implementation; a human accepts or rejects it. "
                    "Pick another task: python tasks.py next (Humans: --force claims it to draft its ADR.)")
        if t["status"] != "todo" and not t["stale"]:
            return (f"LOST RACE: {tid} is already {t['status']} (owner: {t['owner']}). "
                    "Pick another task: python tasks.py next")
        if t["hold"] and not a.force:
            return f"{tid} is on hold: {t['hold']}"
        if not t["ready"] and not a.force:
            return f"{tid} has unfinished dependencies: {[d for d in t['deps'] if ts.get(d, {}).get('status') != 'done']}"
        if skipped(t) and not a.force:
            return (f"{tid} touches {', '.join(skipped(t))}, which this machine skips (TASK_SKIP_TOUCHES): "
                    "leave it to another machine. Pick another task: python tasks.py next")
        if is_chore(t) and not a.force:
            why = chore_refusal(analyze(load()))  # the freshest board: update() just synced
            if why:
                return f"{tid} is a chore and can't be taken now: {why}. Pick another task: python tasks.py next"
        prev["owner"] = t["owner"] if t["stale"] else ""
        return None

    lease = int(os.environ.get("TASK_LEASE", "0") or 0)
    t, err = update(tid, lambda t: f"claim: {tid} by {who}" + (f" (takeover from {prev['owner']})" if prev["owner"] else ""),
                    guard, status="in_progress", owner=who, lease_until=new_lease(lease) if lease else "")
    if err:
        sys.exit(err)
    forget_wip(tid)  # a backup this clone pushed in an earlier ownership no longer counts as ours
    print(f"CLAIMED {tid} as {who}" + (f" (took over from {prev['owner']}, whose lease expired)" if prev["owner"] else ""))
    r = remote()
    if r and git("ls-remote", "--exit-code", "--heads", r, wip_branch(tid), check=False).returncode == 0:
        print(f"\nEarlier unfinished work for this task is on {r}/{wip_branch(tid)}. Start from it:\n"
              f"  git fetch {r} && git merge {r}/{wip_branch(tid)}")
    for b in attempts(tid):
        print(f"\nAbandoned earlier attempt (reference only, do not merge): git diff HEAD...{r or ''}{'/' if r else ''}{b}")
    for o, paths in crowded(t, analyze(load()), who):
        print(f"\nHeads-up: {o['id']} ({o['owner']}) is in progress and touches the same files ({', '.join(paths)}). "
              "Run `git pull --rebase` often, keep your changes there small, and don't redo what it does.")
    print(f"\n{t['path'].read_text()}")


def open_criteria(tid):
    """REFUSED message if tid has acceptance criteria nobody verified (or skipped with a reason), else None."""
    t = load().get(tid)
    left = [f"  #{n} {c}" for n, (_, mark, c) in enumerate(criteria(t["path"].read_text()) if t else [], 1)
            if mark == " "]
    return None if not left else (
        f"REFUSED: {tid} has acceptance criteria that nobody verified:\n" + "\n".join(left) +
        f"\nCheck each one, then: python tasks.py verify {tid} <n> \"<what you ran and its result>\". Only what "
        "actually ran counts: a test that was found but not run, a build that was not tried, or \"should work\" "
        f"is no evidence. If one can't be met or verified here: python tasks.py verify {tid} <n> --skip "
        "\"<why>\" (and `assume` what follows from it), or hold the task if a person is needed.")


# ---------- quality gate ----------
# Opt-in: a project switches it on by committing docs/QUALITY.md (template: templates/quality/QUALITY.md).
# Then every task must have committed review evidence before `done` accepts it (docs/QUALITY.md):
# reviews/<id>/tests.md (test-writer), review.md (code-reviewer), fixes.md (fixer, when fixes were
# required) and quality.json (the parent's record). Only a task classified `quality: exempt` with a
# `quality_reason:` when it was claimed skips it. --force and --skip-check never do.
QUALITY_SCHEMA = 1
QUALITY_DOC = "docs/QUALITY.md"
REPORT = {"test-writer": "tests.md", "code-reviewer": "review.md", "fixer": "fixes.md"}
REPORT_SECTION = {"tests.md": "## Coverage", "review.md": "## Review conclusion", "fixes.md": "## Final status"}
PLACEHOLDER = re.compile(r"<(?:YYYY-MM-DD|task-id[^>]*|resolved Git scope|sources used|hash[^>]*|count|"
                         r"command[^>]*|path|number|Pass / Fail[^>]*|bug title|finding-id|title|"
                         r"current task or supplied scope|P[0-3] count)>|\bTODO\b|\bTBD\b|lorem ipsum", re.I)
# A quoted HTML element (`<title>Slow</title>`) is content, not an unfilled template placeholder like `<title>`.
HTML_ELEMENT = re.compile(r"<([A-Za-z][\w-]*)>[^<>\n]*</\1>")
MIN_REPORT_CHARS = 200  # non-whitespace characters: a heading and "ok" is not a report
RESOLVED = {"fixed", "invalid", "out_of_scope", "deferred", "accepted"}  # "open" = unresolved
FIXED_ONLY = {"P0", "P1"}  # blocking severities: must be fixed or shown invalid
QUALITY_EXCLUDE = (":(exclude)tasks", ":(exclude)reviews")  # bookkeeping, not code: may change after review


def committed(path, ref="HEAD"):
    """Content of `path` in commit `ref`, or None."""
    p = git("show", f"{ref}:{path}", check=False)
    return p.stdout if p.returncode == 0 else None


def task_patch_id(head, base):
    """Stable patch-id of the task's code change base..head (tasks/ and reviews/ excluded), "" if none.
    It survives rebases and merges of main, and changes when the task's own code changes."""
    diff = git("diff", "-U0", "--no-color", "--no-ext-diff", base, head, "--", ".", *QUALITY_EXCLUDE).stdout
    if not diff.strip():
        return ""
    p = subprocess.run(["git", "-C", str(ROOT), "patch-id", "--stable"], input=diff, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return p.stdout.split()[0] if p.stdout.split() else ""


def claimed_version(tid):
    """The task file as it was when it was last claimed (the claim commit on main), or None."""
    ref = (board_loc() or [None])[0] or upstream() or "HEAD"
    sha = git("log", ref, "-n1", "--format=%H", "--fixed-strings", f"--grep=claim: {tid} by", check=False).stdout.strip()
    text = committed(f"tasks/{tid}.md", sha) if sha else None
    return parse_text(text, tid) if text else None


def quality_exemption(t):
    """(exempt, error): an exemption counts only if it was classified at planning, i.e. was already in the
    task file when it was claimed; a worker adding it to its own task does not count."""
    if t["quality"] != "exempt":
        return False, None
    c = claimed_version(t["id"])
    if not c or c["quality"] != "exempt" or not c["quality_reason"]:
        return False, (f"{t['id']} says `quality: exempt`, but it was not classified so (with a quality_reason) "
                       "when it was claimed. Exemptions are decided while planning the board, not by the worker.")
    return True, None


def quality_errors(tid, ref="HEAD"):
    """Everything missing or stale in the committed review evidence of task `tid` at `ref`."""
    d, errs = f"reviews/{tid}", []
    raw = committed(f"{d}/quality.json", ref)
    if raw is None:
        return [f"{d}/quality.json is missing" + (" (it exists but is not committed)"
                                                  if (ROOT / d / "quality.json").exists() else "")]
    try:
        q = __import__("json").loads(raw)
    except ValueError as e:
        return [f"{d}/quality.json is not valid JSON: {e}"]
    if not isinstance(q, dict):
        return [f"{d}/quality.json must be a JSON object"]
    if q.get("schema") != QUALITY_SCHEMA:
        errs.append(f"quality.json: schema must be {QUALITY_SCHEMA}")
    if q.get("task") != tid:
        errs.append(f"quality.json: task is {q.get('task')!r}, not {tid!r} (evidence of another task?)")
    helpers = q.get("helpers") if isinstance(q.get("helpers"), dict) else {}
    fixes = q.get("fixes_required")
    if not isinstance(fixes, bool):
        errs.append("quality.json: fixes_required must be true or false")
    needed = ["test-writer", "code-reviewer"] + (["fixer"] if fixes else [])
    for h in needed:
        e = helpers.get(h) if isinstance(helpers.get(h), dict) else {}
        if e.get("status") != "completed":
            errs.append(f"quality.json: helpers.{h}.status is {e.get('status')!r}, must be \"completed\" "
                        f"(invoke the {h} sub-agent)")
        path = f"{d}/{REPORT[h]}"
        if e.get("report") != path:
            errs.append(f"quality.json: helpers.{h}.report must be {path!r}")
        text = committed(path, ref)
        if text is None:
            errs.append(f"{path} is missing" + (" (it exists but is not committed)" if (ROOT / path).exists() else ""))
            continue
        if len(re.sub(r"\s", "", text)) < MIN_REPORT_CHARS:
            errs.append(f"{path} is empty or too short to be a report")
        ph = PLACEHOLDER.search(HTML_ELEMENT.sub("", text))
        if ph:
            errs.append(f"{path} still contains the placeholder {ph[0]!r}")
        if not re.search(rf"^Task:\s*[`*]*{re.escape(tid)}(?![\w-])", text, re.M):
            errs.append(f"{path} does not name the task {tid!r} (a 'Task: {tid} ...' line)")
        if REPORT_SECTION[REPORT[h]] not in text:
            errs.append(f"{path} has no '{REPORT_SECTION[REPORT[h]]}' section")
    if fixes is False:
        e = helpers.get("fixer") if isinstance(helpers.get("fixer"), dict) else {}
        if e.get("status") != "not_required" or not str(e.get("reason", "")).strip():
            errs.append('quality.json: without fixes, helpers.fixer must be {"status": "not_required", '
                        '"reason": "<why>"}')
    findings = q.get("findings")
    if not isinstance(findings, list):
        errs.append("quality.json: findings must be a list (empty when there were none)")
        findings = []
    for f in findings:
        f = f if isinstance(f, dict) else {}
        fid, disp, sev = f.get("id", "?"), f.get("disposition"), str(f.get("severity", "")).upper()
        if disp not in RESOLVED:
            errs.append(f"finding {fid}: disposition {disp!r} is unresolved (want one of {', '.join(sorted(RESOLVED))})")
        elif sev in FIXED_ONLY and disp not in ("fixed", "invalid"):
            errs.append(f"finding {fid}: {sev} is blocking, so it must be fixed or shown invalid, not {disp!r}")
        elif disp != "fixed" and not str(f.get("note", "")).strip():
            errs.append(f"finding {fid}: a {disp!r} finding needs a note saying why")
        if disp == "fixed" and fixes is False:
            errs.append(f"finding {fid} is fixed, so fixes_required must be true (with a fixer report)")
    val = q.get("validation")
    if not isinstance(val, list) or not val:
        errs.append("quality.json: validation must list the final commands run and their results")
    else:
        for v in val:
            v = v if isinstance(v, dict) else {}
            if not str(v.get("command", "")).strip() or v.get("result") != "pass":
                errs.append(f"validation {v.get('command')!r}: result is {v.get('result')!r}, must be \"pass\"")
    rev = str(q.get("reviewed_revision", ""))
    if not re.fullmatch(r"[0-9a-f]{40}", rev):
        errs.append("quality.json: reviewed_revision must be the full commit hash the helpers reviewed")
    elif git("cat-file", "-e", f"{rev}^{{commit}}", check=False).returncode:
        errs.append(f"reviewed_revision {rev[:9]} is not a known commit: review the current code again")
    else:
        main = upstream() or ref
        then = git("merge-base", rev, main, check=False).stdout.strip()
        now = git("merge-base", ref, main, check=False).stdout.strip()
        if not then or not now or task_patch_id(rev, then) != task_patch_id(ref, now):
            errs.append(f"the task's code changed after the review of {rev[:9]} (only reviews/ and tasks/ may "
                        "change afterwards): run test-writer and code-reviewer on the current code, then update "
                        "the reports and reviewed_revision")
    return errs


def quality_enabled():
    """The gate is on when docs/QUALITY.md is committed, on HEAD or on main: deleting it in a task's
    own commits does not switch it off."""
    return any(committed(QUALITY_DOC, r) is not None for r in ("HEAD", upstream()) if r)


def quality_gate(tid):
    """REFUSED message if the task's committed review evidence is missing, incomplete or stale, else None."""
    t = load().get(tid)
    if not t or not quality_enabled():
        return None
    exempt, err = quality_exemption(t)
    if err:
        return f"REFUSED: {err}"
    if exempt:
        print(f"quality gate: {tid} is exempt ({t['quality_reason']})", flush=True)
        return None
    errs = quality_errors(tid)
    return None if not errs else (
        f"REFUSED: {tid} has no complete, current review evidence:\n" + "\n".join(f"  - {e}" for e in errs) +
        f"\nRun the quality workflow (AGENTS.md \"Quality gate\"): the test-writer writes reviews/{tid}/tests.md, "
        f"the code-reviewer reviews/{tid}/review.md, the fixer reviews/{tid}/fixes.md when fixes are needed; "
        f"you record reviews/{tid}/quality.json (docs/QUALITY.md) and commit them with the code. "
        "--force and --skip-check do not bypass this.")


def checked_ok(cmd, tid, cwd=None, what="your work merged with the latest main", run=""):
    """Run the check (in `cwd`, default ROOT); exit with REFUSED if it fails or times out, else return
    how many seconds it took (warning if that is slow). `run` (e.g. " (run 2/3)") goes into messages."""
    timeout, slow = check_limits()
    t0 = time.time()
    p = run_check(cmd, timeout, cwd=cwd)
    secs = round(time.time() - t0)
    tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-40:])
    if p.timed_out:
        sys.exit(f"{tail}\n\nREFUSED: `{cmd}`{run} did not finish within {timeout}s (TASK_CHECK_TIMEOUT), so "
                 "nothing was verified. If your change made it hang or slow (a server left running, a "
                 "test waiting for input), fix that and run done again. Otherwise the check itself is too "
                 f"slow for every done: python tasks.py hold {tid} \"the check takes over {timeout}s: "
                 "make .taskcheck faster\".")
    if p.returncode:
        sys.exit(f"{tail}\n\nREFUSED: `{cmd}`{run} fails on {what} "
                 f"(exit {p.returncode}). Fix it (another task may have changed what you depend on), "
                 f"commit, and run done again. If you cannot, see AGENTS.md \"Merge conflicts\" (c)/(d).")
    if secs > slow:
        print(f"warning: the check took {secs}s (aim for < {slow}s, TASK_CHECK_SLOW): it runs on every "
              "done and every sync; move slow suites (e2e, full builds) out of .taskcheck", flush=True)
    return secs


# ---------- chores: the extras branch ----------
# A chore's code never reaches main. `done` merges it into the long-lived `extras` branch instead: extras is
# created from main, main is merged into it first (only main -> extras, never back), then the chore as one
# merge commit `chore: <id>: <title>` (revertable / cherry-pickable on its own). The check runs several
# times on that result, extras is pushed (a plain push: compare-and-swap), and only the task file's status
# change goes to main (plus task files the chore's commits changed, published first). Humans decide what of
# extras to take into main.
EXTRAS = "extras"
CHORE_MERGE = "chore: "  # subject prefix of the one merge commit per chore on extras
EXTRAS_RETURN = "tfp-extras-branch"  # in the git dir while done checks extras detached: the branch to go back to


def return_from_extras():
    """A done on a chore that was killed while checking left this clone detached on extras (EXTRAS_RETURN
    says where it came from): go back to that branch before any command, else nothing gets published."""
    p = git("rev-parse", "--git-path", EXTRAS_RETURN, check=False)
    mark = ROOT / p.stdout.strip()
    if p.returncode or not p.stdout.strip() or not mark.is_file():
        return
    branch = mark.read_text().strip()
    if branch and git("symbolic-ref", "-q", "HEAD", check=False).returncode:  # still detached
        if git("checkout", "-q", "-f", branch, check=False).returncode:
            sys.exit(f"ERROR: a done that was stopped while checking left this clone on {EXTRAS}, and going back "
                     f"failed: run `git checkout -f {branch}`")
        print(f"note: a done that was stopped while checking left this clone on {EXTRAS}: back on {branch}",
              file=sys.stderr, flush=True)
    mark.unlink(missing_ok=True)


def chore_checks():
    """How often `done` runs the check on a chore before it may reach extras: TASK_CHORE_CHECKS, default 3
    (a flaky test must not reach extras)."""
    try:
        return max(1, int(os.environ.get("TASK_CHORE_CHECKS") or 3))
    except ValueError:
        return 3


def fetch_extras(r):
    """Update refs/remotes/<r>/extras from the remote. Returns its commit, '' if there is no extras branch
    yet, None if the remote can't be read (push_error says why)."""
    p = git("ls-remote", "--heads", r, f"refs/heads/{EXTRAS}", check=False)
    if p.returncode:
        push_error[0] = " | ".join(l.strip() for l in p.stderr.splitlines() if l.strip()) or "ls-remote failed"
        return None
    sha = p.stdout.split()[0] if p.stdout.split() else ""
    if sha:
        git("fetch", "-q", r, f"+refs/heads/{EXTRAS}:refs/remotes/{r}/{EXTRAS}")
    else:
        git("update-ref", "-d", f"refs/remotes/{r}/{EXTRAS}", check=False)
    return sha


def extras_summary():
    """One line for `status`: how far extras is ahead of main, or None (no remote, no extras branch)."""
    r, up = remote(), upstream()
    if not r or not fetch_extras(r):
        return None
    ref = f"refs/remotes/{r}/{EXTRAS}"

    def chores(rng):
        return sum(s.startswith(CHORE_MERGE) for s in git("log", "--merges", "--format=%s", rng).stdout.splitlines())
    files = git("diff", "--name-only", f"{up}...{ref}").stdout.split()  # what the chores changed, not main's news
    return (f"extras: {chores(f'{up}..{ref}')} chore(s) ahead of main, {len(files)} file(s) changed; "
            f"{chores(ref)} chore(s) merged into extras in total")


def build_extras(t, chore, main, old, runs, skip_check):
    """In a temporary worktree: extras (`old`, else `main`) + main + the chore as one merge commit. That is
    checked `runs` times in ROOT (detached on it: only ROOT has the ignored deps, node_modules, .venv), then
    ROOT goes back to its branch. Returns (commit to push, what was checked); exits with REFUSED on a
    conflict or failure."""
    tid = t["id"]
    wt = Path(tempfile.mkdtemp(prefix=f"tfp-extras-{tid}-"))
    try:
        git("worktree", "add", "-q", "--detach", str(wt), old or main)

        def wgit(*a):
            return git("-C", str(wt), *a, check=False)
        if wgit("merge-base", "--is-ancestor", main, "HEAD").returncode:
            if wgit("merge", "-q", "--no-ff", "--no-edit", "-m", f"Merge main into {EXTRAS}", main).returncode:
                files = wgit("diff", "--name-only", "--diff-filter=U").stdout.split()
                sys.exit(f"REFUSED: merging main into {EXTRAS} conflicts in: {' '.join(files)}. That is not "
                         f"your chore's fault: a human must merge main into {EXTRAS} by hand. Run: python tasks.py "
                         f"hold {tid} \"main no longer merges cleanly into {EXTRAS}\"")
        if git("rev-list", "--count", f"{main}..{chore}").stdout.strip() == "0":
            print(f"note: {tid} has no code commits: nothing of it to merge into {EXTRAS}", flush=True)
        elif old and not any(s.startswith("+") for s in git("cherry", old, chore, main).stdout.splitlines()):
            # every commit of the chore has an equal patch on extras: an earlier done pushed it, then failed
            print(f"note: {EXTRAS} already has all of {tid}'s commits (an earlier done got that far): not merging "
                  "it again", flush=True)
        else:
            if wgit("merge", "-q", "--no-ff", "-m", f"{CHORE_MERGE}{tid}: {t['title']}", chore).returncode:
                files = wgit("diff", "--name-only", "--diff-filter=U").stdout.split()
                sys.exit(f"REFUSED: your chore conflicts with {EXTRAS} (another chore changed the same lines) in: "
                         f"{' '.join(files)}. Your work is safe. Either adapt it: `git fetch {remote()} {EXTRAS}` and "
                         f"`git merge {remote()}/{EXTRAS}`, resolve, commit, run done again; or start over on top of "
                         f"it: python tasks.py redo {tid}")
        new = wgit("rev-parse", "HEAD").stdout.strip()
    finally:
        git("worktree", "remove", "--force", str(wt), check=False)
        shutil.rmtree(wt, ignore_errors=True)
        git("worktree", "prune", check=False)
    if skip_check:
        return new, "check skipped (--skip-check)"
    branch = (git("symbolic-ref", "-q", "--short", "HEAD", check=False).stdout.strip()
              or git("rev-parse", "HEAD").stdout.strip())
    mark = ROOT / git("rev-parse", "--git-path", EXTRAS_RETURN).stdout.strip()
    mark.write_text(branch + "\n")  # if done is killed while detached, the next tasks.py goes back (main())
    p = git("checkout", "-q", "--detach", new, check=False)  # clean: done refused a dirty clone
    if p.returncode:  # e.g. an untracked file in the way
        mark.unlink(missing_ok=True)
        sys.exit(f"{p.stderr.strip()}\n\nREFUSED: could not check out {EXTRAS} with your chore merged ({new[:9]}) "
                 "in this clone to check it. Nothing changed; move the files git names out of the way and run "
                 "done again.")

    def stop(sig, _):  # a kill (runner, shell-tool timeout) must still run the finally below
        raise SystemExit(f"stopped by signal {sig} while checking {EXTRAS}")
    prev = {s: signal.signal(s, stop) for s in (getattr(signal, n, None) for n in ("SIGTERM", "SIGHUP")) if s}
    try:
        cmd = check_cmd()  # the merged commit's .taskcheck
        if not cmd:
            return new, "no check configured"
        total = 0
        for i in range(1, runs + 1):
            print(f"checking {EXTRAS} with {tid} merged ({i}/{runs}): {cmd}", flush=True)
            total += checked_ok(cmd, tid, what=f"{EXTRAS} with your chore merged", run=f" (run {i}/{runs})")
        return new, f"`{cmd}` passed {runs}x in {total}s"
    finally:  # also after a REFUSED (sys.exit) from checked_ok; -f: only the check can have changed files
        for s, h in prev.items():
            signal.signal(s, h)
        if git("checkout", "-q", "-f", branch, check=False).returncode:
            sys.exit(f"ERROR: could not return this clone to {branch} after checking {EXTRAS}: run `git checkout "
                     f"-f {branch}` before anything else. Nothing was pushed.")
        mark.unlink(missing_ok=True)


def publish_chore_board(tid, up):
    """The chore's own commits may change task files (`tasks.py new` output committed as AGENTS.md says, a
    hand-edited task). Those are board changes: publish them to main (like every status change) before
    extras is built, so they are on main's board and reach extras only through "merge main into extras"
    (never as the chore's own change, which would conflict with later board edits on main). Returns False
    if the push failed (lost race or refused: the caller re-syncs and retries). Nothing to do on a migrated
    board: main has no tasks/ there (`new` writes to the board branch, stray_tasks() refuses code adding it)."""
    if board_loc():
        return True
    files = git("diff", "--name-only", "--no-renames", up, "HEAD", "--", "tasks")
    files = [f for f in files.stdout.splitlines() if f.strip()]
    if not files:
        return True
    print(f"publishing {len(files)} task file(s) changed by {tid} to main: {' '.join(files)}", flush=True)
    return publish([ROOT / f for f in files], f"board: task files from chore {tid}")


def done_chore(a, t):
    """`done` for a chore: its code goes to extras (see above), only the task file to main, and this clone
    is reset to main afterwards, so the chore's commits never reach main from here either."""
    r, up = remote(), upstream()
    if not up:
        sys.exit(f"REFUSED: {a.id} is a chore: its work goes to the {EXTRAS} branch of the remote, and this "
                 "clone has no upstream (git push -u origin main)")
    runs = chore_checks()
    if not a.skip_check and not check_cmd():
        print(f"warning: no check configured (.taskcheck or TASK_CHECK); merging into {EXTRAS} untested")
    for _ in range(5):
        sync()
        err = quality_gate(a.id) or (None if a.force else owned_by_me(load()[a.id]))
        if err:
            sys.exit(err if err.startswith("REFUSED") else f"REFUSED: {err}")
        if not publish_chore_board(a.id, up):
            if refused():
                push_failed(a.id, f"The remote refuses pushes to main (auth, permissions, a protected branch, a "
                            f"hook?): the task files {a.id} changed could not be published. {a.id} is not done.")
            failed = "main"
            if lost_race():
                print(f"publishing {a.id}'s task files lost a race; trying again", flush=True)
            else:
                print(f"publishing {a.id}'s task files to main failed ({push_error[0]}); trying again", flush=True)
                time.sleep(RETRY_PAUSE)  # as for extras below: give the remote a moment
            continue
        failed = EXTRAS
        chore, main = (git("rev-parse", x).stdout.strip() for x in ("HEAD", up))
        old = fetch_extras(r)
        if old is None:
            push_failed(a.id, f"Could not read the {EXTRAS} branch of {r}: nothing changed. Try done again.")
        new, checked = build_extras(load()[a.id], chore, main, old, runs, a.skip_check)
        if new == old or pushed("-q", r, f"{new}:refs/heads/{EXTRAS}", base=(r, EXTRAS, old)):
            break
        if refused():
            push_failed(a.id, f"The remote refuses pushes to {EXTRAS} (auth, permissions, a protected branch, a "
                        f"hook?): retrying won't help. {a.id} is not done; only a human can fix it.")
        if lost_race():
            print(f"{EXTRAS} changed while checking; merging again", flush=True)
        else:
            print(f"pushing {EXTRAS} failed ({push_error[0]}); trying again", flush=True)
            time.sleep(RETRY_PAUSE)  # e.g. GH006 for a valid push: give the remote a moment
    else:
        if not lost_race():
            push_failed(a.id, f"Could not push {failed} 5 times (not a lost race): {a.id} is not done. Run done "
                        "again later; if it keeps failing, a human must look at the remote.")
        sys.exit(f"BUSY: {failed} kept changing (other agents pushed): {RACE_HINT} 5 times; {a.id} is not "
                 "done. Run done again.")
    git("update-ref", f"refs/remotes/{r}/{EXTRAS}", new)
    print(f"merged {a.id} into {EXTRAS} ({new[:9]})", flush=True)

    def note(t):
        cs = criteria(t["path"].read_text())
        skipped = [f"#{n}" for n, (_, mark, _) in enumerate(cs, 1) if mark == "~"]
        return (f"- done by {me()} (chore, merged into {EXTRAS} as {new[:9]}): {checked}; criteria verified "
                f"{sum(m == 'x' for _, m, _ in cs)}/{len(cs)}" + (f", skipped {' '.join(skipped)}" if skipped else ""))
    _, err = update(a.id, f"done: {a.id} by {me()}", lambda t: None if a.force else owned_by_me(t),
                    append=note, status="done", lease_until="")  # only the task file goes to main
    if err:
        sys.exit(f"REFUSED: {err}. The task is no longer yours: stop working on it. (Its work is on {EXTRAS} "
                 f"as {new[:9]} already: a human may revert it there.)")
    git("reset", "-q", "--hard", "@{u}")  # the chore's commits are on extras: never let them reach main
    delete_wip(a.id, src=new)
    print(f"DONE {a.id} (on {EXTRAS}, not main)")
    auto_archive(a.id)


def cmd_done(a):
    """Catch up with main, check every acceptance criterion was verified and the review evidence is
    complete and current, run the project check on the merged result, then mark done and push, with a
    note of what was checked. If main moved (code, not just task files) while the check ran, check again."""
    no_unfinished_merge()
    if dirty():
        sys.exit("REFUSED: uncommitted changes. Commit your work first (it is pushed with `done`).")
    sync()
    err = stray_tasks() or (None if a.force else open_criteria(a.id))  # before the check: it can't pass
    if err:
        sys.exit(err)
    t = load().get(a.id)
    if t and is_chore(t):
        return done_chore(a, t)
    cmd = None if a.skip_check else check_cmd()
    if not cmd and not a.skip_check:
        print("warning: no check configured (.taskcheck or TASK_CHECK); marking done without testing the merge")
    for _ in range(3):
        sync()
        tested = git("rev-parse", "HEAD").stdout.strip()
        err = quality_gate(a.id)  # on the merged result, every round: no option skips it
        if err:
            sys.exit(err)
        checked = "check skipped (--skip-check)" if a.skip_check else "no check configured"
        if cmd:
            print(f"checking merged result: {cmd}", flush=True)
            secs = checked_ok(cmd, a.id)
            checked = f"`{cmd}` passed in {secs}s on {tested[:9]}"

        def guard(t):
            err = None if a.force else owned_by_me(t)
            return err or ("RETEST" if cmd and code_changed(tested) else None)

        def note(t):
            cs = criteria(t["path"].read_text())
            skipped = [f"#{n}" for n, (_, mark, _) in enumerate(cs, 1) if mark == "~"]
            return (f"- done by {me()}: {checked}; criteria verified {sum(m == 'x' for _, m, _ in cs)}/{len(cs)}"
                    + (f", skipped {' '.join(skipped)}" if skipped else ""))
        t, err = update(a.id, f"done: {a.id} by {me()}", guard, append=note, with_code=True, status="done",
                        lease_until="")  # archive_days counts from this commit (closed_times)
        if err != "RETEST":
            break
        print("main changed while checking; checking again")
    else:
        sys.exit("main keeps changing; run done again")
    if err:
        sys.exit(f"REFUSED: {err}. The task is no longer yours: stop working on it.")
    if remote():  # the backup is on main now; abandoned attempts (wip/<id>-attemptN) are kept as history
        delete_wip(a.id)
    print(f"DONE {a.id}")
    auto_archive(a.id)


def cmd_redo(a):
    """Give up on merging this attempt: save it to wip/<id>-attemptN, reset to the latest main, keep the
    task. The saved attempt is a reference for re-implementing, not something to merge."""
    ts = load()
    if a.id not in ts:
        sys.exit(f"no such task: {a.id}")
    if upstream():  # judge ownership on the board as it is now, not on this clone's possibly stale copy
        git("fetch", "-q", check=False)  # (no sync: redo is what you run when catching up with main fails)
        if board_loc():
            ts = load()  # the fetched board
        p = git("show", f"@{{u}}:tasks/{a.id}.md", check=False)
        if p.returncode == 0 and not board_loc():
            ts[a.id] = {**ts[a.id], **parse_text(p.stdout, a.id)}
    if owned_by_me(ts[a.id]):
        sys.exit(f"REFUSED: {owned_by_me(ts[a.id])}")
    op = merge_state()
    if op:
        git(op, "--abort")
        print(f"aborted the unfinished {op}")
    if git("status", "--porcelain").stdout.strip():
        git("add", "-A")
        git("commit", "-qm", f"redo {a.id}: snapshot of abandoned attempt")
    base = upstream() or "HEAD"
    if upstream():
        git("fetch", "-q")
    if git("rev-list", "--count", f"{base}..HEAD").stdout.strip() == "0":
        sys.exit("nothing to redo: no local work beyond main")
    n = 1 + max([int(b.rsplit("attempt", 1)[1]) for b in attempts(a.id)], default=0)
    if n + 1 >= MAX_ATTEMPTS:
        print(f"{a.id} has had {n} attempts: putting it on hold for a human instead of attempt {n + 1}")
    n = save_attempt(a.id, n)
    b = f"{wip_branch(a.id)}-attempt{n}"
    if remote():
        delete_wip(a.id, b)  # the conflicting backup: its work is in the attempt now
    git("reset", "-q", "--hard", base)
    up = {}

    def guard(t):  # the attempt failed on this model: the next one runs on a stronger one
        err = owned_by_me(t)
        if not err:
            up.clear()
            up.update(escalated(t))
            if up:
                set_fields(t, difficulty=up["difficulty"])
        return err
    _, err = update(a.id, f"redo: {a.id} attempt {n + 1} by {me()}", guard, attempts=n + 1,  # for the board
                    append=lambda t: f"- redo by {me()}: attempt {n + 1}" + (f" {up['line']}" if up else ""))
    ref = f"{remote()}/{b}" if remote() else b
    if err:
        sys.exit(f"REFUSED: {err}. Your attempt is saved as {ref}; the task is no longer yours: stop working on it.")
    if n + 1 >= MAX_ATTEMPTS:
        give_back(a.id, "hold", f"{n} attempts saved ({wip_branch(a.id)}-attempt1..{n}), none mergeable",
                  count=False, hold=f"{n} failed attempts: needs a human decision")
        sys.exit(f"ON HOLD {a.id}: {n} attempts failed. Stop working on it.")
    print(f"REDO {a.id}: attempt saved as {ref}; your clone is now at the latest main and you still own the task.\n"
          f"Re-implement the task here. Use the old attempt as a reference, don't merge it:\n"
          f"  git diff HEAD...{ref}   # what the attempt changed\n"
          f"  git show {ref}:<path>   # one file as the attempt had it\n"
          f"  git checkout {ref} -- <test files>   # its tests often carry over unchanged")


MAX_RELEASES, MAX_ATTEMPTS = 3, 4  # beyond this a task goes on hold for a human instead of bouncing on


def save_attempt(tid, n):
    """Save HEAD as wip/<tid>-attempt<n>, or the next free number: an attempt branch is only ever created,
    never overwritten (another agent may have saved its attempt under the same number a moment ago).
    Returns the number used."""
    for _ in range(20):
        b = f"{wip_branch(tid)}-attempt{n}"
        if not remote():
            if git("rev-parse", "--verify", "-q", f"refs/heads/{b}", check=False).returncode:
                git("branch", b, "HEAD")
                return n
        else:
            git("branch", "-f", b, "HEAD")
            if pushed("-q", f"--force-with-lease=refs/heads/{b}:", remote(), f"{b}:refs/heads/{b}"):
                return n
            if refused():
                push_failed(tid, f"Could not save your attempt as {remote()}/{b}: the remote refuses it. Your "
                            f"commits are still here. Only a human can fix it: stop working on {tid}.")
            git("branch", "-D", b, check=False)
        n += 1
    sys.exit(f"could not save the attempt of {tid}: no free wip/{tid}-attemptN after 20 tries")


def save_work(tid):
    """Move unpushed commits to wip/<tid> (never main) before giving a task back."""
    sync()
    ts = load()
    if tid not in ts:
        sys.exit(f"no such task: {tid}")
    ahead = git("rev-list", "--count", "@{u}..HEAD", check=False).stdout.strip() if upstream() else ""
    if ahead in ("0", ""):
        return ts
    if owned_by_me(ts[tid]):
        sys.exit(f"REFUSED: you have {ahead} unpushed commit(s) and {tid} is not your task; "
                 "push or move them first, or they would land on main with the release.")
    if dirty():
        sys.exit(f"REFUSED: commit your changes first; they will be saved to {wip_branch(tid)}, not main.")
    for _ in range(5):  # races with our own runner's backup, or another agent saving to the same branch
        res = push_wip(tid)
        if res == "behind":
            sys.exit(f"REFUSED: {remote()}/{wip_branch(tid)} has commits your clone doesn't have (another agent "
                     f"saved work there). Merge them first, then try again:\n  git fetch {remote()} && "
                     f"git merge {remote()}/{wip_branch(tid)}")
        ok = res == "ok"
        if ok or refused():
            break
        time.sleep(1)
    if not ok and lost_race():
        sys.exit(f"BUSY: could not save your {ahead} commit(s) to {remote()}/{wip_branch(tid)}: {RACE_HINT} 5 times "
                 f"({push_error[0]}). {tid} is unchanged on the board (still yours); try again.")
    if not ok:
        push_failed(tid, f"Could not save your {ahead} commit(s) to {remote()}/{wip_branch(tid)}: the remote refuses "
                    f"them, so retrying won't help. {tid} is unchanged on the board (still yours) and your commits are "
                    "still here, unpushed. Only a human can fix it (e.g. a token without `workflow` scope cannot push "
                    f".github/workflows/*). Stop working on {tid} and end the session; the runner waits for the fix.")
    git("reset", "-q", "--keep", "@{u}")
    print(f"saved {ahead} unfinished commit(s) to {remote()}/{wip_branch(tid)} (not main)")
    return ts


def escalated(t):
    """Fields that raise t's difficulty by one (max 4) after a failed attempt (a counted release, a redo), so
    the next attempt runs on a stronger model; `line` says so for the task's log. {} if it is 4 already."""
    d = t["difficulty"]
    return {} if d >= max(DIFFICULTIES) else dict(difficulty=d + 1, line=f"(difficulty {d} -> {d + 1})")


def give_back(tid, verb, note, force=False, count=True, extra=None, **fields):
    """Release a task (status todo, no owner) with a note. Counts releases: the MAX_RELEASES-th puts
    the task on hold, so a task nobody can finish stops bouncing between agents."""
    inbox = (f"REFUSED: {tid} is in the inbox, not claimed work: only a human's accept puts it on the plan "
             f"(python tasks.py inbox: accept, merge or close it)")
    if load().get(tid, {}).get("status") == INBOX:  # before save_work: an inbox item has no work to save
        sys.exit(inbox)
    save_work(tid)
    held = {}

    def fields_for(t):
        n = t["releases"] + (1 if count else 0)
        auto = count and not fields.get("hold") and n >= MAX_RELEASES
        held["auto"] = auto
        up = escalated(t) if verb == "release" and count else {}  # it failed on this model: a stronger one next
        held["line"] = up.pop("line", "")
        return dict(fields, releases=n, **up, **({"hold": f"given back {n} times; last: {note}"[:200]} if auto else {}))

    def guard(t):
        if t["status"] == INBOX:  # not even with --force: it would land on the plan (todo) without accept
            return inbox
        err = None if force else owned_by_me(t)
        if not err:
            set_fields(t, **fields_for(t))
        return err

    def line(t):
        text = " ".join(filter(None, (note, held.get("line"))))
        return f"- {verb} by {me()}: {text}" if text else None
    t, err = update(tid, f"{verb}: {tid} by {me()}", guard, append=line,
                    extra=extra, status="todo", owner="", lease_until="", extended="")
    if err:
        sys.exit(err if err == inbox else f"REFUSED: {err}. Use --force for someone else's task.")
    if held.get("auto"):
        print(f"ON HOLD {tid}: given back {MAX_RELEASES} times, a human has to look at it (tasks.py unhold)")
    return t


def cmd_release(a):
    give_back(a.id, "release", a.note, force=a.force, count=not a.handoff)
    print(f"RELEASED {a.id}")


def cmd_hold(a):
    """Stop agents from working on a task until a human has looked at it (`unhold`)."""
    ts = load()
    if a.id in ts and ts[a.id]["status"] == "todo":  # not claimed: just mark it
        _, err = update(a.id, f"hold: {a.id} by {me()}", lambda t: None, append=f"- hold by {me()}: {a.reason}",
                        hold=a.reason[:200])
    else:
        give_back(a.id, "hold", a.reason, force=a.force, count=False, hold=a.reason[:200])
    print(f"ON HOLD {a.id}: {a.reason}")


def cmd_unhold(a):
    _, err = update(a.id, f"unhold: {a.id} by {me()}", lambda t: None if t["hold"] else f"{a.id} is not on hold",
                    append=f"- unhold by {me()}: {a.note}" if a.note else None, hold="", releases=0, extended="")
    if err:
        sys.exit(err)
    print(f"UNHELD {a.id}: agents can pick it up again")


def cmd_extend(a):
    """One more session for a task that is nearly done (once per agent and task)."""
    def guard(t):
        return owned_by_me(t) or (f"REFUSED: {a.id} was extended for you already: split it or put it on hold"
                                  if t["extended"] == me() else None)
    _, err = update(a.id, f"extend: {a.id} by {me()}", guard, append=f"- extended by {me()}: {a.note}", extended=me())
    if err:
        sys.exit(err)
    print(f"EXTENDED {a.id}: one more session")


def parse_split(text):
    """Sections '## <id>: <title>' with an optional 'deps: a, b' line; the rest is the task body."""
    subs = []
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        m = re.match(r"\s*([a-z0-9][a-z0-9-]*)\s*:\s*(.+)", head)
        if not m:
            sys.exit(f"bad section header '## {head}': want '## <id>: <title>' (id: a-z, 0-9, -)")
        deps = re.search(r"^deps:\s*(.*)$", body, re.M)
        diff = re.search(r"^difficulty:\s*(.*?)\s*$", body, re.M)
        if diff and diff.group(1) not in map(str, DIFFICULTIES):
            sys.exit(f"bad 'difficulty: {diff.group(1)}' in section '{m.group(1)}': want 1, 2, 3 or 4")
        body = re.sub(r"^(deps|difficulty):.*\n?", "", body, flags=re.M).strip()
        subs.append(dict(id=m.group(1), title=m.group(2).strip(), body=body,
                         difficulty=int(diff.group(1)) if diff else None,
                         deps=[d.strip() for d in deps.group(1).split(",") if d.strip()] if deps else []))
    return subs


def cmd_split(a):
    """Replace a too-big task by subtasks (one commit): the original waits for them and then only
    integrates and verifies. The work so far is saved to wip/<id> for the subtasks."""
    if not Path(a.file).is_file():
        sys.exit(f"no such file: {a.file}")
    subs = parse_split(Path(a.file).read_text(encoding="utf-8"))
    if not 2 <= len(subs) <= 6:
        sys.exit("split into 2-6 subtasks (sections '## <id>: <title>' in the file)")
    ids = [s["id"] for s in subs]
    ts = load()
    if a.id not in ts:
        sys.exit(f"no such task: {a.id}")
    if ts[a.id]["parent"]:
        sys.exit(f"REFUSED: {a.id} is already a subtask of {ts[a.id]['parent']}: don't split further, "
                 f"put it on hold: python tasks.py hold {a.id} \"<why>\"")
    with_archived(ts, ids + [d for s in subs for d in s["deps"]])  # archived ids are taken, and fine as deps
    clash = [i for i in ids if i in ts or ids.count(i) > 1]
    if clash:
        sys.exit(f"task ids already exist or repeat: {clash}")
    bad = [d for s in subs for d in s["deps"] if d not in ids and d not in ts]
    if bad:
        sys.exit(f"unknown deps: {bad}")

    def create(t):
        paths = []
        for s in subs:
            p = DIR / f"{s['id']}.md"
            deps = ", ".join(t["deps"] + s["deps"])
            goal, _, crit = s["body"].partition("- [")  # checklist lines become the acceptance criteria
            crit = f"\n## Acceptance criteria\n- [{crit.rstrip()}\n" if crit else ""
            # subtasks keep the kind (a split chore stays optional work); a feature needs no kind: line
            kind = "" if t["kind"] == DEFAULT_KIND else f"kind: {t['kind']}\n"
            diff = s["difficulty"] or t["difficulty"]  # the parent's, unless the split file says otherwise
            write(p, f"---\ntitle: {s['title']}\nstatus: todo\nowner:\ndeps: [{deps}]\n{kind}difficulty: {diff}\n"
                     f"prio: {t['prio']}\n"
                     f"parent: {a.id}\n---\n## Goal\nPart of `{a.id}` ({t['title']}), which was split.\n"
                     f"{goal.strip()}\n{crit}\n## Notes\n- Work done on `{a.id}` before the split is on "
                     f"`origin/{wip_branch(a.id)}` (if it exists): merge it first if your part builds on it.\n")
            paths.append(p)
        return paths
    note = (f"into {', '.join(ids)}. {a.note or ''} Once they are done, this task is only integration: "
            f"merge what is left on {wip_branch(a.id)} (if anything), verify the acceptance criteria end to end, done.")
    give_back(a.id, "split", " ".join(note.split()), count=False, extra=create,
              deps=f"[{', '.join(ts[a.id]['deps'] + ids)}]", subtasks=", ".join(ids))
    print(f"SPLIT {a.id} into {', '.join(ids)}. {a.id} now waits for them; whoever claims it then "
          f"integrates and verifies its acceptance criteria.")


def cmd_drop(a):
    """The plan changed and the task is no longer wanted. An agent working on it stops at its next
    heartbeat (within ~5 min); its work so far stays on wip/<id>. Reversible with `undrop`."""
    ts = load()
    if a.id not in ts:
        sys.exit(f"no such task: {a.id}")
    if ts[a.id]["status"] == "in_progress" and ts[a.id]["owner"] == me():
        save_work(a.id)  # my unpushed commits go to wip/<id>, not main
    stamp = time.strftime(LEASE_FMT, time.gmtime())  # when it closed: the dedup window counts from here

    def guard(t):
        if t["status"] == "done":
            return (f"REFUSED: {a.id} is done: its code is on main already. Add a task that removes or "
                    "changes it (python tasks.py new ...)")
        if t["status"] == "dropped":
            return f"{a.id} is dropped already"
        if t["status"] == "in_progress" and t["owner"] != me() and not t["stale"] and not a.force:
            return (f"REFUSED: {a.id} is in progress (owner: {t['owner']}). --force drops it anyway: that "
                    f"agent stops within ~5 min, its work stays on {wip_branch(a.id)}")
        if t["status"] == INBOX:  # closed from the inbox, like `close`: undrop puts it back there, not on the plan
            set_fields(t, closed=one_line(f"dropped: {a.note}"), proposal="")
        return None
    _, err = update(a.id, f"drop: {a.id} by {me()}", guard, append=f"- dropped by {me()}: {a.note}",
                    status="dropped", owner="", lease_until="", hold="", extended="", closed_at=stamp)
    if err:
        sys.exit(err)
    print(f"DROPPED {a.id}")
    orphans = [t["id"] for t in analyze(load()).values() if a.id in t["orphaned"]]
    if orphans:
        how = (f"Edit their deps (or drop them too) on branch {board_name()}, not in a tasks/ folder on "
               f"{code_branch()}: {BOARD_EDIT}" if board_loc() else "Edit their deps (or drop them too), commit and push")
        print(f"These tasks depend on {a.id} and now wait for a human: {', '.join(orphans)}\n"
              f"{how}, then check: python tasks.py check")


def cmd_undrop(a):
    back = []

    def extra(t):  # a closed, merged or dropped inbox item goes back to the inbox: only `accept` puts it on the plan
        if t["closed"]:
            set_fields(t, status=INBOX, closed="", closed_at="", merged_into="")
            back.append(1)
        elif t["closed_at"]:
            set_fields(t, closed_at="")
        return []
    _, err = update(a.id, f"undrop: {a.id} by {me()}",
                    lambda t: None if t["status"] == "dropped" else f"{a.id} is {t['status']}, not dropped",
                    append=f"- undropped by {me()}: {a.note}" if a.note else None, extra=extra, status="todo", releases=0)
    if err:
        sys.exit(err)
    print(f"UNDROPPED {a.id}: back in the inbox (python tasks.py inbox)" if back else
          f"UNDROPPED {a.id}: back on the board; earlier work (if any) is on {wip_branch(a.id)}")


def cmd_freeze(a):
    """Stop all new claims while humans change the plan. Running tasks carry on (hold/drop --force
    stops them); nothing else changes."""
    print(f"FROZEN: {a.reason}" if set_frozen(a.reason[:300]) else f"already frozen: {frozen()}")
    busy = [f"{t['id']}[{t['owner']}]" for t in load().values() if t["status"] == "in_progress"]
    if busy:
        print(f"still running (they finish unless you hold/drop them with --force): {', '.join(busy)}")


def cmd_unfreeze(a):
    print("UNFROZEN: agents claim tasks again" if set_frozen(None) else "not frozen")


# ---------- inbox (D13): proposed from outside the plan, confirmed by a human ----------
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]*")


def one_line(s):
    return " ".join((s or "").split())


def when_now():
    return time.strftime("%Y-%m-%d %H:%M%z")


def dedup_days():
    try:
        return float(os.environ.get("TASK_DEDUP_DAYS", "") or DEDUP_DAYS)
    except ValueError:
        sys.exit(f"TASK_DEDUP_DAYS must be a number of days, not '{os.environ['TASK_DEDUP_DAYS']}'")


def closed_time(t):
    """When a done/dropped item closed (epoch s): its closed_at (close, merge, drop), else the time of the
    commit that closed it (`done: <id> ...`, `drop: <id> ...`), else of the last commit of its file that
    was no occurrence (`seen:`): occurrences must not move the dedup window. None if unknown."""
    try:
        return calendar.timegm(time.strptime(t["closed_at"], LEASE_FMT))
    except ValueError:
        pass
    ref = (board_loc() or ["HEAD"])[0]
    out = git("log", "-1", "--format=%ct", "-E", f"--grep=^(done|drop): {t['id']} ", ref, check=False).stdout.strip()
    if out.isdigit():
        return int(out)
    log = git("log", "--format=%ct %s", ref, "--", f"tasks/{t['id']}.md", check=False).stdout.splitlines()
    out = next((line.split(" ", 1)[0] for line in log if not line.partition(" ")[2].startswith("seen: ")), "")
    return int(out) if out.isdigit() else None


def closed_times(items):
    """closed_time() of many closed items at once ({id: epoch s or None}): their closed_at, else one pass
    over the `done:`/`drop:` commits for all of them, else closed_time()'s own fallback per item."""
    out, rest = {}, []
    for t in items:
        try:
            out[t["id"]] = calendar.timegm(time.strptime(t["closed_at"], LEASE_FMT))
        except ValueError:
            rest.append(t)
    if rest:
        ref = (board_loc() or ["HEAD"])[0]
        seen = {}
        for line in git("log", "--format=%ct %s", "-E", "--grep=^(done|drop): ", ref, check=False).stdout.splitlines():
            ct, _, subject = line.partition(" ")
            m = re.match(r"(?:done|drop): (\S+) ", subject)
            if m and ct.isdigit():
                seen.setdefault(m.group(1), int(ct))  # newest first: the commit that closed it last
        for t in rest:
            out[t["id"]] = seen.get(t["id"]) or closed_time(t)
    return out


def archivable(ts, days, now=None):
    """[(task, year)] of the active done/dropped items closed at least `days` days ago, with the (UTC) year
    they closed in. An item whose closing time can't be told, or with assumptions still to review, stays."""
    now = time.time() if now is None else now
    closed = [t for t in active(ts).values() if t["status"] in CLOSED]
    times = closed_times(closed) if closed else {}
    return [(t, time.strftime("%Y", time.gmtime(times[t["id"]]))) for t in closed
            if times.get(t["id"]) is not None and times[t["id"]] <= now - days * 86400
            and not assumptions(t)]  # assumptions a human hasn't reviewed keep it on the board


def publish_files(paths, msg):
    """publish_file() for several files (new, changed or removed) in one commit."""
    if board_loc():
        return publish_board(paths, msg)
    if upstream():
        return publish(paths, msg)
    git("add", "-A", "--", *paths)
    git("commit", "-qm", msg, "--", *paths)
    return True


def archive_board(exclude=None):
    """Move every archivable item (but `exclude`) to tasks/archive/<yyyy>/ in one pushed commit, retrying
    lost races. An id the archive has already (in any year) stays on the board, with a warning: an archived
    file is never overwritten. Returns the ids moved ([] if none)."""
    days = archive_days()
    for _ in range(5):
        sync()
        moving = [(t, y) for t, y in archivable(load(), days) if t["id"] != exclude]
        clash = with_archived({}, [t["id"] for t, _ in moving])
        if clash:
            print(f"warning: not archived, the archive has these ids already: {', '.join(sorted(clash))} "
                  "(they stay on the board)", file=sys.stderr)
            moving = [(t, y) for t, y in moving if t["id"] not in clash]
        if not moving:
            return []
        paths = []
        for t, year in moving:
            dest = DIR / ARCHIVE / year / f"{t['id']}.md"
            dest.parent.mkdir(parents=True, exist_ok=True)
            write(dest, t["path"].read_text())
            t["path"].unlink()
            paths += [str(t["path"]), str(dest)]
        if publish_files(paths, f"archive: {len(moving)} item(s) closed over {days:g} days ago by {me()}"):
            return [t["id"] for t, _ in moving]
        if refused():
            sys.exit(f"could not archive: the remote refuses the push ({push_error[0]})")
        if not lost_race():
            time.sleep(RETRY_PAUSE)
    sys.exit(f"BUSY: could not archive: {RACE_HINT} 5 times; try again")


def cmd_archive(a):
    no_unfinished_merge()
    moved = archive_board()
    where = f"tasks/{ARCHIVE}/<yyyy>/" + (f" on branch {board_name()}" if board_loc() else "")
    print(f"ARCHIVED {len(moved)} item(s) to {where}: {', '.join(moved)}" if moved else
          f"nothing to archive (done/dropped items move after {archive_days():g} days)")


def auto_archive(done_id=None):
    """After `done`: archive what is due, but not the task just finished (`done_id`): the runner's heartbeat
    must still find it on the board. Never fails the done (it is recorded already): says why instead."""
    try:
        moved = archive_board(done_id)
    except (SystemExit, Exception) as e:  # e.g. a git error: the done stands either way
        return print(f"note: archiving skipped ({e}); run python tasks.py archive later", file=sys.stderr)
    if moved:
        print(f"archived {len(moved)} item(s) closed over {archive_days():g} days ago: {', '.join(moved)}")


def dedup_match(ts, sig):
    """The item a signature belongs to: an open one (inbox, todo, in progress) first, else the one closed
    most recently within TASK_DEDUP_DAYS (default 30). None: it is new (or its item closed long ago)."""
    hits = [t for t in ts.values() if sig in t["signatures"]]
    live = sorted((t for t in hits if t["status"] not in CLOSED), key=lambda t: (t["status"] != INBOX, t["id"]))
    if live:
        return live[0]
    since = time.time() - dedup_days() * 86400
    recent = [(ct, t["id"]) for t in hits if t["status"] in CLOSED for ct in [closed_time(t)] if ct and ct >= since]
    return ts[max(recent)[1]] if recent else None


def parse_proposal(text):
    """A stored triage proposal -> dict(action=accept|merge|close, ...); {} if none. Stored as one line:
    `accept kind=bug prio=1 deps=a,b`, `merge <id>` or `close <reason>`."""
    verb, _, rest = (text or "").strip().partition(" ")
    if verb == "accept":
        out = dict(action="accept")
        for tok in rest.split():
            k, _, v = tok.partition("=")
            if k in ("kind", "prio", "deps"):
                out[k] = v
        return out
    if verb == "merge":
        return dict(action="merge", into=rest.strip())
    if verb == "close":
        return dict(action="close", reason=rest.strip())
    return {}


def accept_fields(kind, prio, deps, ts, tid):
    """Validated (kind, prio, deps) for accepting tid, or exits with what is wrong."""
    if kind not in KINDS:
        sys.exit(f"unknown kind '{kind}': want one of {', '.join(KINDS)}")
    try:
        prio = int(prio)
    except (TypeError, ValueError):
        sys.exit(f"prio must be a number, not '{prio}'")
    deps = [d.strip() for d in (deps or "").split(",") if d.strip()]
    with_archived(ts, deps)  # a dep on an archived (done) item resolves as done
    bad = [d for d in deps if d not in ts or d == tid]
    if bad:
        sys.exit(f"unknown dependency: {', '.join(bad)}")
    off = [f"{d} ({ts[d]['status']})" for d in deps if ts[d]["status"] in (INBOX, "dropped")]
    if off:  # it could never become ready: an inbox item isn't on the plan, a dropped one never gets done
        sys.exit(f"REFUSED: dependency not on the plan: {', '.join(off)}")
    return kind, prio, deps


def publish_file(p, msg):
    """Commit one new or changed task file (this process's board copy, or tasks/) and push it like update()
    does. True: recorded; False: the push lost a race (the caller re-reads and retries)."""
    if board_loc():
        return publish_board([str(p)], msg)
    if upstream():
        return publish([str(p)], msg)
    git("add", str(p))  # a clone without a remote: a local commit, as update() does
    git("commit", "-qm", msg, "--", str(p))
    return True


def cmd_propose(a):
    """A new item from outside the plan (a scanner, an ops agent, a person): it waits in the inbox until a
    human accepts it. A signature already on an open or recently closed item adds an occurrence there."""
    if not ID_RE.fullmatch(a.id):
        sys.exit(f"bad id '{a.id}': use a-z, 0-9 and -")
    kind = (a.kind or DEFAULT_KIND).strip()
    if kind not in KINDS:
        sys.exit(f"unknown kind '{kind}': want one of {', '.join(KINDS)}")
    sig, source, title, who = one_line(a.signature), one_line(a.source), one_line(a.title), me()
    if "," in sig:
        sys.exit("a signature can't contain ',' (e.g. GHSA-xxxx:lodash)")
    if not title:
        sys.exit("the title is empty")
    for _ in range(5):
        sync()
        ts = analyze(load())
        m = dedup_match(ts, sig) if sig else None
        if m:
            return seen_again(m, sig, source, a.id)
        old = ts.get(a.id) or with_archived({}, [a.id]).get(a.id)  # archived ids stay taken
        if old:
            sys.exit(f"exists: {a.id} is {old['status']}{' (archived)' if old['archived'] else ''} "
                     "(a new item needs another id)")
        p = DIR / f"{a.id}.md"
        DIR.mkdir(exist_ok=True)
        line = "" if kind == DEFAULT_KIND else f"kind: {kind}\n"
        write(p, f"---\ntitle: {title}\nstatus: {INBOX}\nowner:\ndeps: []\n{line}prio: 2\n"
                 + (f"source: {source}\n" if source else "") + (f"signature: {sig}\n" if sig else "")
                 + f"occurrences: 1\n---\n" + kind_template(kind) + f"- PROPOSED ({when_now()} by {who})"
                 + (f": {source}" if source else "") + "\n")
        if publish_file(p, f"propose: {a.id} by {who}"):
            return print(f"PROPOSED {a.id}: in the inbox until a human accepts it (python tasks.py inbox)")
        if refused():
            push_failed(a.id, "Could not add the item to the inbox: the remote refuses the push.")
        if not lost_race():
            time.sleep(RETRY_PAUSE)
    if not lost_race():  # failed 5 times, not because others pushed in between (as cmd_new)
        push_failed(a.id, f"Could not add {a.id} to the inbox: the push keeps failing (network, the remote?). "
                    "Nothing changed on the board.")
    sys.exit(f"BUSY: could not add {a.id} to the inbox: {RACE_HINT} 5 times; try again.")


def seen_again(m, sig, source, proposed_as):
    """Dedup: the signature belongs to m. Count one more occurrence on m; a closed m stays closed."""
    stamp = time.strftime(LEASE_FMT, time.gmtime())
    count = []

    def extra(t):
        count.append(max(t["occurrences"], 1) + 1)  # an item without occurrences: it was seen once
        set_fields(t, occurrences=count[-1], last_seen=stamp)
        return []
    note = f"{source} " if source else ""
    t, err = update(m["id"], f"seen: {m['id']} by {me()}", lambda t: None, extra=extra,
                    append=f"- OCCURRENCE ({when_now()} by {me()}): {note}(signature {sig}, proposed as {proposed_as})")
    if err:
        sys.exit(err)
    state = (f"closed: {t['closed']}; it stays closed" if t["closed"] else
             f"{t['status']}, merged into {t['merged_into']}" if t["merged_into"] else t["status"])
    print(f"DUPLICATE: signature {sig} is {m['id']} ({state}). Recorded occurrence {count[-1]}; no new item.")


# Agent sessions (agents.py: the task runners and the triage runner) carry this variable. accept, merge and close
# refuse to run with it: a human confirms the triage agent's proposals (D13). A guard against mistakes, not
# security: an agent could unset it (real enforcement: the sandbox, phase 2, and roles, phase 3).
AGENT_SESSION = "TASK_AGENT_SESSION"
URGENT_RE = re.compile(r"\s*URGENT\b", re.I)  # scan.py marks critical findings `URGENT: ...` (D26)


def human_only(cmd):
    who = os.environ.get(AGENT_SESSION, "").strip()
    if who:
        sys.exit(f"REFUSED: `{cmd}` is for a human, and this runs inside an agent session ({AGENT_SESSION}={who}). "
                 f"Agents only propose: python tasks.py triage <id> accept|merge|close ...")


def is_urgent(t):
    """An inbox item to triage before the others: its title starts with URGENT (critical advisories)."""
    return bool(URGENT_RE.match(t["title"]))


def triage_queue(ts):
    """Inbox items without a triage proposal, in the order to triage them: urgent first, then the most often
    seen, then by id."""
    return sorted((t for t in ts.values() if t["status"] == INBOX and not t["proposal"].strip()),
                  key=lambda t: (not is_urgent(t), -t["occurrences"], t["id"]))


def inbox_guard(tid):
    def guard(t):
        if t["status"] != INBOX:
            return f"REFUSED: {tid} is {t['status']}, not in the inbox" + (f" (closed: {t['closed']})" if t["closed"] else "")
        return None
    return guard


def cmd_triage(a):
    """Store a triage proposal on an inbox item (the triage agent's output). It changes nothing else: a
    human confirms it with accept / merge / close."""
    ts = analyze(load())
    if a.id not in ts:
        sys.exit(f"no such task: {a.id}")
    if a.action == "accept":
        t = ts[a.id]
        kind, prio, deps = accept_fields(a.kind or t["kind"], a.prio if a.prio is not None else t["prio"], a.deps, ts, a.id)
        text = f"accept kind={kind} prio={prio}" + (f" deps={','.join(deps)}" if deps else "")
    elif a.action == "merge":
        into = (a.target or "").strip()
        if into and into != a.id and (ts.get(into) or with_archived({}, [into]).get(into) or {}).get("archived"):
            sys.exit(f"REFUSED: {into} is archived (read-only): propose a merge into an item on the board, "
                     "or close this one")
        if not into or into not in ts or into == a.id:
            sys.exit(f"merge needs an existing other item to merge into: triage {a.id} merge <id>")
        if ts[into]["status"] == "dropped":  # the same rule as `merge`, which would refuse to confirm it
            sys.exit(f"REFUSED: {into} is dropped" + (f" ({ts[into]['closed']})" if ts[into]["closed"] else "")
                     + ": propose a merge into an open or done item, or close this one")
        text = f"merge {into}"
    else:
        reason = one_line(a.reason or a.target)
        if not reason:
            sys.exit(f"close needs a reason: triage {a.id} close --reason \"<why no action>\"")
        text = f"close {reason}"
    note = one_line(a.note)
    _, err = update(a.id, f"triage: {a.id} by {me()}", inbox_guard(a.id), proposal=text,
                    append=f"- TRIAGE ({when_now()} by {me()}): {text}" + (f" -- {note}" if note else ""))
    if err:
        sys.exit(err)
    print(f"PROPOSED for {a.id}: {text} (a human confirms: python tasks.py inbox)")


def cmd_inbox(a):
    """Inbox items waiting for a human, each with its triage proposal (--all: also the closed ones)."""
    if a.pull:
        sync()
    ts = analyze(load())
    if a.queue:  # for the triage runner (agents.py triage): the ids waiting for a proposal, urgent first
        for t in triage_queue(ts):
            print(t["id"])
        return
    items = sorted((t for t in ts.values() if t["status"] == INBOX), key=lambda t: (-t["occurrences"], t["id"]))
    print(f"inbox ({len(items)})" + (": nothing waits for a human" if not items else ""))
    for t in items:
        p = parse_proposal(t["proposal"])
        triage = re.findall(r"^- TRIAGE \((.+?) by ([^)]+)\): (.*)$", t["body"], re.M)
        last = f" (last {t['last_seen']})" if t["last_seen"] else ""  # the latest duplicate (seen_again)
        print(f"\n{t['id']}  [{t['kind']}]{'  URGENT' if is_urgent(t) else ''}  seen {max(t['occurrences'], 1)}x{last}  {t['title']}")
        if t["source"]:
            print(f"  source:    {t['source']}")
        if t["signatures"]:
            print(f"  signature: {', '.join(t['signatures'])}")
        if p:
            by = ""
            if triage:  # the last TRIAGE line is `<proposal>[ -- <note>]`; the proposal itself may contain ' -- '
                rest = triage[-1][2]
                head = t["proposal"] + " -- "
                note = rest[len(head):] if rest.startswith(head) else ""
                by = f" (by {triage[-1][1]}{': ' + note if note else ''})"
            print(f"  proposal:  {t['proposal']}{by}")
            q = shlex.quote  # the reason comes from outside (finding text, via the triage agent): never shell syntax
            cmd = {"accept": f"accept {q(t['id'])}", "merge": f"merge {q(t['id'])} {q(p.get('into', ''))}",
                   "close": f"close {q(t['id'])} --reason {q(p.get('reason', ''))}"}[p["action"]]
            print(f"  confirm:   python tasks.py {cmd}")
        else:
            print(f"  proposal:  none yet (accept {t['id']} / merge {t['id']} <into> / close {t['id']} --reason ...)")
    if a.all:
        closed = sorted((t for t in ts.values() if t["closed"]), key=lambda t: (t["closed_at"], t["id"]), reverse=True)
        print(f"\nclosed ({len(closed)}):" if closed else "\nclosed: none")
        for t in closed:
            print(f"  {t['id']}  {t['closed_at'] or '?'}  seen {max(t['occurrences'], 1)}x  {t['closed']}  -- {t['title']}")


def cmd_accept(a):
    """A human puts an inbox item on the plan (todo), with the triage proposal's kind/prio/deps unless
    overridden here."""
    human_only("accept")
    ts = analyze(load())
    if a.id not in ts:
        sys.exit(f"no such task: {a.id}")
    t = ts[a.id]
    p = parse_proposal(t["proposal"])
    pa = p if p.get("action") == "accept" else {}
    kind, prio, deps = accept_fields(a.kind or pa.get("kind") or t["kind"],
                                     a.prio if a.prio is not None else pa.get("prio") or t["prio"],
                                     a.deps if a.deps is not None else pa.get("deps", ""), ts, a.id)
    over = [] if not p or p["action"] == "accept" else [f"proposal was: {t['proposal']}"]
    over += [f"{k} {v}" for k, v in (("kind", a.kind), ("prio", a.prio), ("deps", a.deps)) if v is not None]
    _, err = update(a.id, f"accept: {a.id} by {me()}", inbox_guard(a.id),
                    append=f"- ACCEPTED ({when_now()} by {me()}): kind {kind}, prio {prio}, deps "
                           f"{','.join(deps) or '-'}" + (f" (overrides: {'; '.join(over)})" if over else ""),
                    status="todo", kind=kind, prio=prio, deps=f"[{', '.join(deps)}]", proposal="")
    if err:
        sys.exit(err)
    print(f"ACCEPTED {a.id}: todo, kind {kind}, prio {prio}" + (f", deps {', '.join(deps)}" if deps else ""))


def cmd_merge(a):
    """A human merges an inbox item into another item: it closes (dropped, `merged_into`), and the other
    one takes over its signatures and occurrences, so dedup finds the other one from now on."""
    human_only("merge")
    if a.id == a.into:
        sys.exit("can't merge an item into itself")
    stamp = time.strftime(LEASE_FMT, time.gmtime())

    def guard(t):
        target = load().get(a.into) or with_archived({}, [a.into]).get(a.into)  # the fresh board update() loaded
        if not target:
            return f"no such task: {a.into}"
        if target.get("archived"):
            return f"REFUSED: {a.into} is archived (read-only): merge into an item on the board, or close this one"
        if target["status"] == "dropped":
            return (f"REFUSED: {a.into} is dropped" + (f" ({target['closed']})" if target["closed"] else "")
                    + ": merge into an open or done item, or close this one")
        return inbox_guard(a.id)(t)

    def extra(t):
        target = parse(DIR / f"{a.into}.md")
        sigs = target["signatures"] + [s for s in t["signatures"] if s not in target["signatures"]]
        fields = dict(occurrences=max(target["occurrences"], 1) + max(t["occurrences"], 1))
        if sigs:
            fields["signature"] = ", ".join(sigs)
        set_fields(target, **fields)
        write(target["path"], target["path"].read_text().rstrip("\n") +
              f"\n- MERGED ({when_now()} by {me()}): {a.id} ({t['title']}), seen {max(t['occurrences'], 1)}x\n")
        return [target["path"]]
    _, err = update(a.id, f"merge: {a.id} by {me()} into {a.into}", guard, extra=extra,
                    append=f"- MERGED ({when_now()} by {me()}) into {a.into}", status="dropped",
                    closed=f"merged into {a.into}", closed_at=stamp, merged_into=a.into, proposal="")
    if err:
        sys.exit(err)
    print(f"MERGED {a.id} into {a.into}")


def cmd_close(a):
    """A human closes an inbox item with a reason (no action needed). The reason stays on the item, and a
    signature seen again within TASK_DEDUP_DAYS counts there instead of opening a new item."""
    human_only("close")
    reason = one_line(a.reason)
    if not reason:
        sys.exit("--reason is empty: say why no action is needed")
    _, err = update(a.id, f"close: {a.id} by {me()}", inbox_guard(a.id),
                    append=f"- CLOSED ({when_now()} by {me()}): {reason}", status="dropped", closed=reason,
                    closed_at=time.strftime(LEASE_FMT, time.gmtime()), proposal="")
    if err:
        sys.exit(err)
    print(f"CLOSED {a.id}: {reason}")


def cmd_assume(a):
    """Record a decision taken without a human, so humans can review it later (`assumptions`)."""
    when = time.strftime("%Y-%m-%d %H:%M%z")
    text = " ".join(a.text.split())
    _, err = update(a.id, f"assume: {a.id} by {me()}", lambda t: None,
                    append=f"- ASSUMPTION ({when} by {me()}): {text}")
    if err:
        sys.exit(err)
    print(f"RECORDED assumption on {a.id}")


def cmd_verify(a):
    """Tick acceptance criterion n, with the evidence under it (what ran, and its result); with --skip,
    mark it as not met or not verifiable here, with why. Without n: list the criteria, numbered."""
    if a.n is None:
        t = load().get(a.id) or sys.exit(f"no such task: {a.id}")
        cs = criteria(t["path"].read_text())
        for n, (_, mark, text) in enumerate(cs, 1):
            print(f"#{n} [{mark}] {text}")
        return print("" if cs else f"{a.id} has no acceptance criteria")
    if not a.text:
        sys.exit("say what you ran and its result (or with --skip: why it can't be met or verified here)")
    when, mark = time.strftime("%Y-%m-%d %H:%M%z"), "~" if a.skip else "x"
    evidence = " ".join(a.text.split())

    def guard(t):
        err = None if a.force else owned_by_me(t)
        if err:
            return err
        text = t["path"].read_text()
        cs = criteria(text)
        if not 1 <= a.n <= len(cs):
            return f"{a.id} has {len(cs)} acceptance criteria (list them: python tasks.py verify {a.id})"
        lines, (i, _, crit) = text.split("\n"), cs[a.n - 1]
        lines[i] = f"- [{mark}] {crit}"
        j = i + 1
        while j < len(lines) and lines[j].startswith("  "):  # after earlier evidence for this criterion
            j += 1
        lines.insert(j, f"  - {'skipped' if a.skip else 'verified'} ({when} by {me()}): {evidence}")
        write(t["path"], "\n".join(lines))
        return None
    t, err = update(a.id, f"verify: {a.id} #{a.n} by {me()}", guard)
    if err:
        sys.exit(f"REFUSED: {err}")
    left = sum(m == " " for _, m, _ in criteria(t["path"].read_text()))
    print(f"{'SKIPPED' if a.skip else 'VERIFIED'} {a.id} #{a.n}" + (f" ({left} still to verify)" if left else ""))


def cmd_assumptions(a):
    """Assumptions waiting for a human (with --all: reviewed ones too), newest first."""
    if a.pull:
        sync()
    rows = sorted(((e["at"], i, e) for i, t in (load(archived=True) if a.all else active(load())).items()
                   for e in assumption_entries(t)
                   if a.all or not e["review"]), key=lambda r: (r[0], r[1], r[2]["n"]), reverse=True)
    for w, i, e in rows:
        rev = (f"  [{e['review']} by {e['reviewed_by']}" + (f": {e['note']}" if e["note"] else "") + "]"
               if e["review"] else "")
        print(f"{w}  {i:24} #{e['n']} {e['who']}{rev}\n    {e['text']}")
    n_open = sum(1 for _, _, e in rows if not e["review"])
    print(f"{n_open} assumption(s) to review" + (f", {len(rows) - n_open} reviewed" if a.all else "")
          + ("; python tasks.py confirm <id> <n> if it is right, reject <id> <n> --note \"...\" if not "
             "(then edit or add a task to change it)" if n_open else ""))


def cmd_review_assumption(a):
    """A human confirms or rejects assumptions: the line stays in the task's Notes, marked, and leaves the
    list of assumptions to review."""
    verdict = REVIEWED[a.cmd]
    note = " ".join((getattr(a, "note", None) or "").split()).replace("[", "(").replace("]", ")")
    if verdict == "rejected" and not note:
        sys.exit("say why with --note (what is wrong, what should happen instead)")
    if not a.n and not a.all:
        sys.exit(f"which assumption? give its number (python tasks.py assumptions shows #n) or --all")
    who = me().replace(":", " ").replace("]", ")")
    when = time.strftime("%Y-%m-%d %H:%M%z")
    picked = []

    def guard(t):
        es = assumption_entries(t)
        want = sorted({e["n"] for e in es if not e["review"]} if a.all else set(a.n))
        if not want:
            return f"{a.id} has no assumptions to review"
        missing = [n for n in want if not 1 <= n <= len(es)]
        if missing:
            return f"{a.id} has {len(es)} assumption(s), no #{', #'.join(map(str, missing))}"
        twice = [f"#{n} is {es[n - 1]['review']} already" for n in want if es[n - 1]["review"]]
        if twice:
            return f"{a.id}: {', '.join(twice)}"
        picked[:] = want
        return None

    def mark(t):
        lines, k = t["path"].read_text().split("\n"), 0
        tag = f"{verdict} {when} by {who}" + (f": {note}" if note else "")
        for i, line in enumerate(lines):
            m = ASSUMPTION.match(line)
            if m:
                k += 1
                if k in picked:
                    lines[i] = f"- ASSUMPTION ({m[1]} by {m[2]}) [{tag}]: {m[7]}"
        write(t["path"], "\n".join(lines))
        return []
    _, err = update(a.id, lambda t: f"{a.cmd}: {a.id} by {me()}", guard, extra=mark)
    if err:
        sys.exit(err)
    print(f"{verdict.upper()} {a.id} #{', #'.join(map(str, picked))}"
          + (f"\nTo change what was built, edit the task (if not started) or add one: python tasks.py new ..."
             if verdict == "rejected" else ""))


def cmd_heartbeat(a):
    """Renew the lease on every in_progress task I own (plus any ids given, to learn if I lost them).
    Prints one line per task: HEARTBEAT <id> <until> | DONE <id> | LOST <id> <why>."""
    sync()
    who, ts = me(), analyze(load())
    lease = int(os.environ.get("TASK_LEASE", "0") or 0) or DEFAULT_LEASE
    ids = set(a.ids) | {i for i, t in ts.items() if t["status"] == "in_progress" and t["owner"] == who}
    ts = with_archived(ts, ids)  # done and archived since the last beat (another agent's done archived it)
    for i in sorted(ids):
        if i not in ts:
            print(f"LOST {i} no such task")
            continue
        if ts[i].get("archived"):  # read-only: no lease to renew
            print(f"DONE {i}" if ts[i]["status"] == "done" and ts[i]["owner"] == who else f"LOST {i} archived")
            continue
        until = new_lease(lease)
        t, err = update(i, f"heartbeat: {i} by {who}", owned_by_me, lease_until=until)
        if not err:
            print(f"HEARTBEAT {i} {until}")
        elif t["status"] == "done" and t["owner"] == who:
            print(f"DONE {i}")
        else:
            print(f"LOST {i} {err}")


def cmd_check(a):
    ts = load()
    ps = problems(ts)
    print("\n".join(ps) or "ok")
    for w in overlap_warnings(ts) if not ps else []:  # advice, not an error
        print(f"warning: {w}")
    sys.exit(1 if ps else 0)


def cmd_graph(a):
    if a.pull:
        sync()
    ts = analyze(load())
    shown = kind_filter(a, active(ts))  # BOARD.md only: board.html always shows the whole (active) board
    inbox = sorted((t for t in shown.values() if t["status"] == INBOX), key=lambda t: (-t["occurrences"], t["id"]))
    shown = {i: t for i, t in shown.items() if t["status"] != INBOX}  # not on the plan yet: a section of its own
    # Mermaid (renders on GitHub / GitLab)
    md = ["# Task board" + (f" ({a.kind} only)" if a.kind else ""), "", "```mermaid", "graph LR"]
    for t in shown.values():
        who = f"<br/>@{t['owner']}" if t["owner"] else ""
        kind = "" if t["kind"] == DEFAULT_KIND else f"[{t['kind']}] "
        md.append(f'  {t["id"].replace("-", "_")}["{kind}{t["title"]}{who}"]:::{t["status"]}')
    for t in shown.values():
        for d in t["deps"]:
            if d in shown:
                md.append(f'  {d.replace("-", "_")} --> {t["id"].replace("-", "_")}')
    md += [f"  classDef todo fill:{COLORS['todo']}", f"  classDef in_progress fill:{COLORS['in_progress']}",
           f"  classDef done fill:{COLORS['done']}", f"  classDef dropped fill:{COLORS['dropped']}", "```", "",
           f"Required tasks done: {progress(active(ts))}", ""]
    for chores in (False, True):
        items = [t for t in sorted(shown.values(), key=lambda t: (-t["dependents"], t["id"])) if is_chore(t) == chores]
        if chores:
            if not items:
                break
            md += ["", "## Chores", "", "Optional extras, only taken when no required task is ready.", ""]
        md += ["| Task | Status | Owner | Unblocks | Difficulty | Ready | Kind |", "|---|---|---|---|---|---|---|"]
        for t in items:
            md.append(f"| {t['id']} | {t['status']} | {t['owner']} | {t['dependents']} | {t['difficulty']} | "
                      f"{'yes' if t['ready'] else ''} | {t['kind']} |")
    md += ["", f"## Inbox ({len(inbox)})", "", "Proposed from outside the plan: not claimable until a human accepts "
           "them (`python tasks.py inbox`).", ""]
    if inbox:
        md += ["| Item | Kind | Seen | Proposal | Title |", "|---|---|---|---|---|"]
        md += [f"| {t['id']} | {t['kind']} | {max(t['occurrences'], 1)} | {t['proposal'].replace('|', '/') or '-'} | "
               f"{t['title'].replace('|', '/')} |" for t in inbox]
    else:
        md.append("Empty.")
    (ROOT / "BOARD.md").write_text("\n".join(md) + "\n")
    board().write(sys.modules[__name__], ROOT / "board.html", board_name() or "HEAD", ts=ts)
    print("wrote BOARD.md and board.html")


def board():
    return companion("board")


def companion(name):
    """Import board.py / repos.py from next to this file."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.dont_write_bytecode = True
    try:
        return __import__(name)
    except ImportError:
        sys.exit(f"{name}.py not found next to tasks.py: copy it from TFP")


def cmd_repos(a):
    companion("repos").main(sys.modules[__name__], a)


def cmd_watch(a):
    """Live dashboard from origin: fetch every N seconds, rewrite board.html. Never touches your
    working tree or branch, so it is safe to run in any clone, even one you are working in."""
    b, me_ = board(), sys.modules[__name__]
    out, shown = ROOT / "board.html", None
    while True:  # fetch first, then pick the ref: a migration (main -> board) shows up on the next round
        rem = remote() or (board_loc() or (None, None))[1]
        if rem:
            git("fetch", "-q", "--prune", rem, check=False)
        ref = board_name() or upstream() or "HEAD"
        if ref != shown:
            print(f"{'' if shown is None else chr(10)}watching {ref}: open {out.as_uri()} in a browser (Ctrl-C to stop)")
            shown = ref
        ts = b.write(me_, out, ref, refresh=None if a.once else a.interval)
        n = {k: sum(1 for t in ts.values() if t["status"] == k) for k in STATUSES}
        print(f"\r[{time.strftime('%H:%M:%S')}] done {n['done']}/{len(ts)}, in progress {n['in_progress']}, "
              f"stale {sum(t['stale'] for t in ts.values())}   ", end="", flush=True)
        if a.once:
            return print()
        time.sleep(a.interval)


def cmd_status(a):
    ts = active(analyze(load()))
    shown = kind_filter(a, ts)
    if a.kind:
        print(f"kind {a.kind}: {len(shown)} of {len(ts)} tasks")

    def show(t):
        kind = "" if t["kind"] in (DEFAULT_KIND, "chore") else f" ({t['kind']})"  # chores have their own section
        return (f"{t['id']}{kind}" +(f"[{t['owner']}]" if t["owner"] else "") + (" STALE" if t["stale"] else "")
                + (" HOLD" if t["hold"] else ""))
    for k in STATUSES:
        items = [t for t in shown.values() if t["status"] == k and not is_chore(t)]
        print(f"{k} ({len(items)}): " + ", ".join(map(show, items)))
    print(f"required done: {progress(ts)}")
    chores = [t for t in shown.values() if is_chore(t)]
    if chores:
        print("\nchores (optional, after required work):")
        for k in STATUSES:
            items = [t for t in chores if t["status"] == k]
            if items:
                print(f"  {k} ({len(items)}): " + ", ".join(map(show, items)))
    ex = extras_summary()
    if ex:
        print(("" if chores else "\n") + ex)
    if frozen():
        print(f"\nFROZEN (no new claims): {frozen()}   (python tasks.py unfreeze)")
    held = [t for t in ts.values() if t["hold"]]
    orphans = [t for t in ts.values() if t["orphaned"]]
    if held or orphans:
        print("\nneeds a human:\n" + "\n".join(
            [f"  {t['id']}: {t['hold']}   (python tasks.py unhold {t['id']})" for t in held] +
            [f"  {t['id']}: depends on dropped {', '.join(t['orphaned'])}   (edit its deps, or drop it)" for t in orphans]))
    n = sum(len(assumptions(t)) for t in ts.values())
    if n:
        print(f"\n{n} assumption(s) to review: python tasks.py assumptions")


def main():
    for f in (sys.stdout, sys.stderr):  # a console that can't show a character must not hide the output
        if hasattr(f, "reconfigure"):
            f.reconfigure(errors="backslashreplace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("new"); s.add_argument("id"); s.add_argument("title")
    s.add_argument("--deps", default=""); s.add_argument("--prio", type=int, default=2)
    s.add_argument("--touches", default="", help="files/folders it changes, e.g. frontend/src/app/state,docs/adr: "
                   "agents then avoid working on two such tasks at once")
    s.add_argument("--quality-exempt", metavar="REASON", help="classify a non-implementation task (no code to "
                   "test or review) as exempt from the review-evidence gate, with the reason; decided while planning")
    s.add_argument("--kind", help=f"work item kind: {', '.join(KINDS)} (default {DEFAULT_KIND}); the task "
                   "starts with the kind's template (templates/kinds/<kind>.md)")
    s.add_argument("--chore", action="store_true", help="same as --kind chore: optional extra work (more tests, "
                   "a small behaviour-preserving refactor), only offered when no required task is ready")
    s.add_argument("--difficulty", type=int, choices=DIFFICULTIES, help="1 mechanical (Haiku), 2 normal (Sonnet, "
                   "the default), 3 hard (Opus), 4 needs the best available model (Fable)")
    s.set_defaults(f=cmd_new)
    s = sp.add_parser("list"); s.add_argument("--status"); s.add_argument("--kind", help="only this kind")
    s.add_argument("--all", action="store_true", help=f"also the archive (done/dropped items, tasks/{ARCHIVE}/)")
    s.set_defaults(f=cmd_list)
    s = sp.add_parser("next"); s.add_argument("-n", type=int, default=5); s.set_defaults(f=cmd_next)
    s = sp.add_parser("claim"); s.add_argument("id", nargs="?"); s.add_argument("--who")
    s.add_argument("--force", action="store_true"); s.set_defaults(f=cmd_claim)
    for n, f in (("done", cmd_done), ("release", cmd_release)):
        s = sp.add_parser(n); s.add_argument("id"); s.set_defaults(f=f)
        s.add_argument("--force", action="store_true", help="someone else's task" +
                       (", or acceptance criteria nobody verified" if n == "done" else ""))
        if n == "done":
            s.add_argument("--skip-check", action="store_true", help="don't run the project check")
        if n == "release":
            s.add_argument("--note", help="why: appended to the task's Notes section")
            s.add_argument("--handoff", action="store_true", help="not the task's fault (e.g. usage limit): "
                           "doesn't count towards putting it on hold")
    s = sp.add_parser("redo"); s.add_argument("id"); s.set_defaults(f=cmd_redo)
    s = sp.add_parser("hold", help="stop agents working on a task until a human looks at it")
    s.add_argument("id"); s.add_argument("reason"); s.add_argument("--force", action="store_true"); s.set_defaults(f=cmd_hold)
    s = sp.add_parser("unhold"); s.add_argument("id"); s.add_argument("--note"); s.set_defaults(f=cmd_unhold)
    s = sp.add_parser("extend", help="one more session for a nearly finished task (once)")
    s.add_argument("id"); s.add_argument("--note", required=True); s.set_defaults(f=cmd_extend)
    s = sp.add_parser("split", help="replace a too-big task by subtasks described in a file")
    s.add_argument("id"); s.add_argument("--from", dest="file", required=True); s.add_argument("--note")
    s.set_defaults(f=cmd_split)
    s = sp.add_parser("drop", help="the plan changed: remove a task from the board (stops its agent with --force)")
    s.add_argument("id"); s.add_argument("--note", required=True); s.add_argument("--force", action="store_true")
    s.set_defaults(f=cmd_drop)
    s = sp.add_parser("undrop"); s.add_argument("id"); s.add_argument("--note"); s.set_defaults(f=cmd_undrop)
    s = sp.add_parser("freeze", help="no new claims until unfreeze (while humans change the plan)")
    s.add_argument("reason"); s.set_defaults(f=cmd_freeze)
    sp.add_parser("unfreeze").set_defaults(f=cmd_unfreeze)
    s = sp.add_parser("propose", help="add an item from outside the plan to the inbox (a human accepts it); a "
                      "signature already on an open or recently closed item adds an occurrence there instead")
    s.add_argument("id"); s.add_argument("title")
    s.add_argument("--kind", help=f"suggested kind: {', '.join(KINDS)} (default {DEFAULT_KIND})")
    s.add_argument("--source", help="where it comes from (scanner, report, link)")
    s.add_argument("--signature", help="dedup key, e.g. <advisory>:<package>"); s.set_defaults(f=cmd_propose)
    s = sp.add_parser("triage", help="store a triage proposal on an inbox item (a human confirms it)")
    s.add_argument("id"); s.add_argument("action", choices=["accept", "merge", "close"])
    s.add_argument("target", nargs="?", help="merge: the item to merge into")
    s.add_argument("--kind"); s.add_argument("--prio", type=int); s.add_argument("--deps", help="comma-separated")
    s.add_argument("--reason", help="close: why no action is needed"); s.add_argument("--note", help="why (shown in inbox)")
    s.set_defaults(f=cmd_triage)
    s = sp.add_parser("inbox", help="items waiting for a human, with their triage proposals")
    s.add_argument("--all", action="store_true", help="also closed items and their reasons")
    s.add_argument("--queue", action="store_true", help="only the ids still waiting for a triage proposal, urgent first")
    s.add_argument("--pull", action="store_true"); s.set_defaults(f=cmd_inbox)
    s = sp.add_parser("accept", help="(human) put an inbox item on the plan as todo, as proposed unless overridden")
    s.add_argument("id"); s.add_argument("--kind"); s.add_argument("--prio", type=int)
    s.add_argument("--deps", help="comma-separated ('' for none)"); s.set_defaults(f=cmd_accept)
    s = sp.add_parser("merge", help="(human) merge an inbox item into another item (duplicate)")
    s.add_argument("id"); s.add_argument("into"); s.set_defaults(f=cmd_merge)
    s = sp.add_parser("close", help="(human) close an inbox item: no action, with the reason (dedup keeps it)")
    s.add_argument("id"); s.add_argument("--reason", required=True); s.set_defaults(f=cmd_close)
    s = sp.add_parser("assume", help="record an assumption taken without a human, for later review")
    s.add_argument("id"); s.add_argument("text"); s.set_defaults(f=cmd_assume)
    s = sp.add_parser("verify", help="tick an acceptance criterion with its evidence (no n: list them)")
    s.add_argument("id"); s.add_argument("n", nargs="?", type=int); s.add_argument("text", nargs="?")
    s.add_argument("--skip", action="store_true", help="can't be met or verified here: text says why")
    s.add_argument("--force", action="store_true", help="someone else's task"); s.set_defaults(f=cmd_verify)
    s = sp.add_parser("assumptions", help="list assumptions waiting for a human, newest first")
    s.add_argument("--pull", action="store_true")
    s.add_argument("--all", action="store_true", help="also confirmed and rejected ones"); s.set_defaults(f=cmd_assumptions)
    for n in REVIEWED:
        s = sp.add_parser(n, help=f"{n} assumptions on a task (a human reviewed them): they leave the list")
        s.add_argument("id"); s.add_argument("n", nargs="*", type=int, help="assumption numbers (#n in `assumptions`)")
        s.add_argument("--all", action="store_true", help="every assumption on the task still to review")
        if n == "reject":
            s.add_argument("--note", required=True, help="what is wrong, what should happen instead")
        s.set_defaults(f=cmd_review_assumption)
    s = sp.add_parser("heartbeat"); s.add_argument("ids", nargs="*"); s.set_defaults(f=cmd_heartbeat)
    sp.add_parser("check").set_defaults(f=cmd_check)
    s = sp.add_parser("status"); s.add_argument("--kind", help="only this kind"); s.set_defaults(f=cmd_status)
    s = sp.add_parser("graph"); s.add_argument("--pull", action="store_true")
    s.add_argument("--kind", help="BOARD.md shows only this kind (board.html shows everything)")
    s.set_defaults(f=cmd_graph)
    s = sp.add_parser("repos", help="sync folders with the original repos (see repos.py)")
    s.add_argument("action", choices=["add", "list", "pull", "sync", "push"]); s.add_argument("args", nargs="*")
    s.add_argument("--branch", default="main"); s.add_argument("--every", help="repeat, e.g. 30m")
    s.add_argument("--skip-check", action="store_true"); s.set_defaults(f=cmd_repos)
    s = sp.add_parser("board", help="init: move tasks/ from main to its own branch `board`; where: say where it is")
    s.add_argument("action", choices=["init", "where"]); s.set_defaults(f=cmd_board)
    s = sp.add_parser("archive", help="move done/dropped items closed over N days ago (.taskarchive, default "
                      f"{ARCHIVE_DAYS}) to tasks/{ARCHIVE}/<yyyy>/ (done does it too)")
    s.set_defaults(f=cmd_archive)
    s = sp.add_parser("show", help="print a task file as it is on the board")
    s.add_argument("id"); s.set_defaults(f=cmd_show)
    s = sp.add_parser("watch"); s.add_argument("-n", "--interval", type=int, default=20)
    s.add_argument("--once", action="store_true", help="write board.html once and exit"); s.set_defaults(f=cmd_watch)
    a = p.parse_args()
    CMD[0], REASON[0] = a.cmd, (a.reason if a.cmd == "hold" else "")
    return_from_extras()
    a.f(a)


if __name__ == "__main__":
    main()
