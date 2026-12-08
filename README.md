# TFP (Task Flow Protocol): git-native task board for human + AI-agent teams

Git is the source of truth. One file per task in `tasks/` (on main, or on its own branch `board`, see
"The board on its own branch"), claimed atomically via `git push`.
Needs only Python 3 and git.

| File | Purpose |
|---|---|
| `tasks.py` | task CLI: `new show list next claim verify done release redo extend split hold unhold drop undrop freeze unfreeze assume assumptions confirm reject heartbeat check status graph watch repos board` |
| `board.py` | the dashboard behind `tasks.py watch` / `graph` |
| `repos.py` | `tasks.py repos`: work on several repos as folders of one repo, synced back to them |
| `templates/gitlab-ci-sync.yml` | GitLab CI job that runs the repo sync every 30 min |
| `agents.py` | launch/monitor N Claude agents, each in its own clone, looping over the board |
| `AGENTS.md` | protocol the agents read (copy into the project) |
| `templates/fullstack/tasks/` | 22-task starter set for a typical full-stack + AI app |
| `templates/claude-agents/` | test-writer, code-reviewer and fixer sub-agents (copy into `.claude/agents/`) |
| `templates/adr/` | ADR template and status rules: the decisions behind the living SPEC.md (copy to `docs/adr/`) |
| `templates/quality/QUALITY.md` | opt-in review-evidence gate for `done`: copy to `docs/QUALITY.md` to switch it on (SETUP.md A.8) |
| `tests/test_publish.sh` | scenario tests: status changes never push unfinished code to main (`bash tests/test_publish.sh`) |
| `tests/test_*.py` | tests for evidence, check limits, `touches`, assumptions, over-budget tasks, the review gate, push races, catching up with main after a merge, backups on `wip/<task>` (`python3 tests/test_done_gate.py`, ...) |

## Contest quick start
The setup below is for work that spans several existing repos (e.g. frontend + backend on GitLab, maybe
a new Android app later): agents work in **one working repo** that contains the others as folders, and
the sync publishes each folder back to its original repo every 30 min. For a single repo, skip steps
3 and 6.

**0. Every laptop:** Python 3, git, Claude Code logged in (`claude`), and `ANTHROPIC_API_KEY` *not* set
(otherwise the agents bill the API instead of your subscription). Whoever runs `repos` commands also
needs `git subtree`: included with git on macOS/Windows/Debian; Fedora: `sudo dnf install git-subtree`.

**1. Create the working repo** on GitLab (empty, e.g. `org/contest`). Protect `main` only: TFP
force-pushes `wip/*`, `status/*` and `sync-status`.

**2. Add TFP and push:**
```bash
git clone git@gitlab.com:org/contest.git && cd contest
cp ../tfp/{tasks.py,agents.py,board.py,repos.py,AGENTS.md,.gitignore} .
mkdir -p dashboard && cp ../tfp/dashboard/taskedit.py dashboard/   # edits tasks on a migrated board
mkdir -p templates && cp -r ../tfp/templates/kinds templates/   # starting criteria for `new --kind`
mkdir -p docs && cp -r ../tfp/templates/adr docs/adr          # decision records (ADRs)
git add -A && git commit -m "TFP" && git branch -M main && git push -u origin main
```

**3. Import the original repos as folders** (with their history; each command commits and pushes):
```bash
python tasks.py repos add backend  git@gitlab.com:org/backend.git
python tasks.py repos add frontend git@gitlab.com:org/frontend.git
# later, for a new app: let the agents build android/, create an empty GitLab repo, then
# python tasks.py repos add android git@gitlab.com:org/android.git
```

**4. Write the task board, the check and the brief:**
```bash
cp -r ../tfp/templates/fullstack/tasks .     # or: python tasks.py new <id> "<title>" --deps a,b
echo 'make -C backend check && make -C frontend check' > .taskcheck   # must pass before a task is done
# put the contest brief in BRIEF.md (the `spec` task reads it)
python tasks.py check && git add -A && git commit -m "task board" && git push
```
Edit the template first. The repos already exist, so drop or rewrite `repo-scaffold` and the tasks
that set up what is already there. Delete tasks you don't need (e.g. auth, AI), add domain-specific
ones, and remove deleted ids from other tasks' `deps`. Give each task `touches:` (the folders/files it
changes) and write acceptance criteria that say how they are verified ("passes against the real login",
"`docker build` succeeds"), see "Done means verified". Keep `.taskcheck` fast (< 2 min): it runs on
every `done` and every sync; `done` warns above 2 min and gives up after 15.

**5. Start agents** on each laptop (in a clone of the working repo):
```bash
python agents.py start 4                          # agents are named <host>/agent-N
python agents.py status
python tasks.py watch                             # live dashboard: open board.html, on any laptop
```
The agents' permission rules are `.claude/agent-settings.json` (SETUP.md A.5): `agents.py` passes it
with `--settings` and won't start without it. Claude Code never loads that file by itself, so your own
Claude session in the same checkout is not bound by the agents' rules (e.g. their `git push` deny). An
older project with only `.claude/settings.json` still works: `agents.py` uses it and hints to rename it.

**6. Keep the original repos updated**, either way:
- **GitLab CI (recommended):** copy `templates/gitlab-ci-sync.yml` to `.gitlab-ci.yml` and follow its
  header: a `SYNC_TOKEN` variable, a pipeline schedule every 30 min, and tools for `.taskcheck`.
- **A laptop:** in a separate clone that nobody works in:
  `python tasks.py repos sync --every 30m`

`python tasks.py repos sync` publishes immediately (e.g. at a milestone), and `repos list` or the
dashboard shows when each repo was last updated.

## Several repos: how the sync works
Each sync round:
1. merges commits someone pushed directly to an original repo;
2. runs `.taskcheck` and publishes nothing if it fails;
3. pushes each changed folder to its repo, fast-forward, with the agents' commits and messages
   (no claim/heartbeat noise);
4. tags the synced commit (`sync-<time>`) and shows the state on the dashboard.

Cross-repo tasks stay single commits, and one `.taskcheck` covers all folders. A conflict with an
outside change blocks only that repo: resolve it with `python tasks.py repos pull <folder>` in a clean
clone, commit, push. Each push adds one small `Split '<folder>/'` merge commit to main, so the next
merge from that repo uses the right base. The sync resets its clone to origin every round, which is
why it needs a clone nobody works in (CI gets a fresh one).

## Watching the team
`python tasks.py watch` (in any clone, on any machine) fetches origin every 20 s (`-n` to change) and
rewrites `board.html`, which reloads itself. It never touches your working tree. The page shows:
- **agents** on every laptop: current task, a live one-line "doing" (`$ make check`, `editing
  backend/auth.py`, `plan: write login tests`), heartbeat health, tasks finished; offline/stopped agents
- **dependency graph**: status colors, owner, heartbeat stripe on active tasks, critical tasks in red
- **tasks table**: status, owner, what each is waiting on, time taken, attempts/takeovers/releases
- **activity feed**: claims, takeovers, redos, releases, finishes and code commits
- progress and the longest chain of tasks still to go

The "doing" line comes from the runner: it reads Claude's `stream-json` output as it arrives and
force-pushes a one-commit `status/<host>/agent-N` branch every 10-60 s, so main's history is untouched.
`--once` writes the page once; `tasks.py graph` writes it from your local checkout, plus `BOARD.md`.

## Done means verified
A task is done when each acceptance criterion was seen to work, not when the code looks finished. The
agent records the evidence per criterion, in the task file next to it:
```bash
python tasks.py verify api 2 "npx playwright test login against docker compose up -> 8 passed"
python tasks.py verify api 3 --skip "no Docker on this laptop"     # not met/verifiable here: why
```
`done` refuses while a criterion is unverified (`- [ ]`; `--force` overrides), and adds a line with the
check it ran, the commit and how many criteria were verified or skipped. Skipped criteria (`- [~]`) stay
visible in the file for a human to follow up. AGENTS.md "Evidence" tells agents what counts: the thing
the criterion names actually ran (browser tests executed, the real build path used), with command and
result; tests that were only found, or "should work", don't count.

`done` gives the check `TASK_CHECK_TIMEOUT` seconds (default 900), then kills it and everything it
started and refuses: a check that never ends verifies nothing. Above `TASK_CHECK_SLOW` (default 120 s)
it warns. The check's output is read as UTF-8 and printed safely on any console, so a failure is never
hidden behind an encoding error (e.g. a Windows cp1252 console).

## Tasks that touch the same files
`touches: [frontend/src/app/state, docs/adr]` in a task file (or `new --touches a,b`) names what it
changes. Paths overlap when one is inside the other. While someone works on a task, `next` and `claim`
(without an id) offer tasks that overlap it last and say why; claiming one anyway prints a heads-up
naming the other task. `tasks.py check` warns about unfinished tasks that overlap but may run in
parallel (neither depends on the other): add a dep, or split the files. Tasks without `touches` are
never treated as overlapping.

## Merge conflicts and the check
Put the project's validation command in `.taskcheck` (one line, e.g. `make check`; the `checks` task
creates it) or set `TASK_CHECK`. `tasks.py done` merges the latest main, runs it on the merged result, and
refuses if it fails. This catches both merge conflicts and clean merges that break the build. Agents
resolve conflicts following the steps in AGENTS.md; when a conflict isn't obvious, `tasks.py redo <id>`
saves the attempt as `wip/<id>-attemptN` and restarts the task from main, with the old attempt as a
reference. Abandoned attempts are kept after the task is done (the dashboard lists them per task, linked
to GitLab/GitHub's compare view), and no commits are ever squashed, so the history shows what happened.

## The archive
Done and dropped items leave the active board after N days, so `tasks/` stays small over years:
`tasks.py archive` (and every `done`) moves them to `tasks/archive/<yyyy>/` (on branch `board` for a
migrated board), the year they closed. N is the first line of `.taskarchive` (default 30; `TASK_ARCHIVE_DAYS`
overrides it). An item with assumptions no human reviewed yet stays. Deps on archived items still resolve
as done, and an archived id can't be reused. `list` shows the active board, `list --all` the archive too,
`show <id>` prints an archived item. Archived items are history: commands that change a task refuse them.

## Crashes and leases
Agent claims carry a lease (`--lease`, default 20 min) that the runner renews every 5 min while it is alive,
and the runner backs up the agent's commits to `origin/wip/<task>`. If a laptop dies, its tasks turn
`stale` when the lease runs out and the next free agent takes them over, starting from `wip/<task>`.
If the dead laptop comes back, its runner notices the task was taken over, stops the session and parks
the local work on a `lost/<time>` branch in its clone instead of pushing it. `release` likewise moves the
releaser's unpushed commits to `wip/<task>` and pushes only the status change to main. `wip/<task>` is never
overwritten with work that lacks its commits: a clone replaces it only if it pushed it there itself or already
has every commit on it (rebased ones count), checked atomically with `--force-with-lease`. So a laptop that wakes
up after a takeover can't overwrite the new owner's saved work, and a new owner must merge `wip/<task>` before
saving over it; `done` keeps a `wip/<task>` that has commits the task didn't use. `done`/`release` refuse
tasks you don't own (`--force` overrides). Human claims (no `TASK_LEASE`) never expire; free a dead
human's task with `python tasks.py release --force <id>`. Allow force-pushes to `wip/*`, `status/*` and `sync-status` but not to `main`.

## Tasks that take too long
Each agent gets `--task-budget` sessions per task (default 2, up to 30 min each). Then its next session
is a review instead of more coding. The agent must choose one of:
- `tasks.py extend`: nearly done, one more session (once).
- `tasks.py split --from <file>`: create 2-6 subtasks; the original then only integrates and verifies.
- `tasks.py release --note`: hand off; the task is still resumable (e.g. only finalization is left) but
  splitting it would be artificial, so another agent continues it from `wip/<task>`.
- `tasks.py hold`: stuck; a person is really needed (unclear requirement, missing dependency, a decision).

Being over budget alone never needs a human: a review that decides nothing releases the task with a
handoff note. The agent that gave it up then leaves it to other agents for `--avoid` seconds (default
300; it takes it back after that if nobody did, so a single agent never deadlocks). A Claude usage limit
is different: it releases with `--handoff`, which is not counted. A task goes on hold automatically after
being released 3 times (counted releases, so a task nobody can finish stops bouncing), after 3 failed
`redo` attempts, or when a subtask would be split again. Held tasks show at the top of the dashboard under **Needs a human**, with the reason. Fix the cause (clarify
SPEC.md, edit the task, add a missing task), then run `python tasks.py unhold <id>`. Agents pick it up
again within a minute, with a fresh budget.

## Changing the plan while agents work
An agent reads its task file when it claims the task, and never again. So you change the plan by changing
the board:
- **Not started (todo):** edit the task file, commit, push (on a migrated board: `python tasks.py show
  <id> > /tmp/<id>.md`, edit that file, `python dashboard/taskedit.py <id> < /tmp/<id>.md`, or the
  dashboard's editor). Or `drop` / `hold` it.
- **In progress:** `hold <id> "<why>" --force` or `drop <id> --note "<why>" --force`. The agent's runner
  notices at its next heartbeat (within ~5 min, `--lease`/4), stops the session, and the work so far stays
  on `wip/<id>`. To change the spec of a running task: hold it, edit the task file, unhold: the next
  agent continues from `wip/<id>` with the new spec.
- **Done:** the code is on main. Add a task that changes or removes it.
- **Big replan:** `freeze "<reason>"` first. `claim` refuses while the board is frozen and runners
  wait (their dashboard card says "board frozen"); tasks already running carry on unless you hold/drop them.
  `unfreeze` when the new plan is pushed.

`drop` takes a task off the board (`dropped` status; `undrop` brings it back). Tasks that depend on a
dropped task wait under **Needs a human** until you edit their deps; `check` lists them.

Agents record every decision they took without a human with `tasks.py assume <id> "<text>"` (a line
in the task's Notes, pushed right away). `tasks.py assumptions` and the dashboard list the ones still to review,
newest first, numbered per task (`#n`). A human confirms a right one (`tasks.py confirm <id> <n>`, or `--all`) or
rejects a wrong one (`tasks.py reject <id> <n> --note "<why>"`, then edits or adds a task to change what was
built). Either way the line stays in the Notes, marked with who reviewed it, and leaves the list (`assumptions --all`
shows everything); the dashboard has Confirm / Reject buttons for the same.

## The board on its own branch
By default the board is `tasks/` on main, so every claim, heartbeat and `verify` is a commit on main
next to the code. `python tasks.py board init` moves `tasks/` to a new branch `board`: one commit on
each side, pushed together (`--atomic`), so nobody sees the board in both places or in neither. From
then on main holds code only (that is what the sync publishes to the original repos) and every board
change goes to `board`, with the same compare-and-swap and LOST RACE as before. Nobody checks `board`
out: `tasks.py`, the runner, `watch` and the dashboard read it from `origin/board` after a fetch.
`python tasks.py board where` says where the board is (`board on branch origin/board`, or `board on
main (tasks/): not migrated`). Projects that never run `board init` keep working as before.

**When to migrate:** when the board's commits get in the way on main (busy history, a sync that
publishes them), best before a long run. Migrate at a quiet moment:
1. `python tasks.py freeze "moving the board to its own branch"` and let running tasks finish (or
   hold them): an agent mid-task still has the old `tasks/` in its clone.
2. Make sure every clone (agents, dashboards, the sync) has the `tasks.py` that knows about `board`.
3. In a clean clone with nothing unpushed: `python tasks.py board init`; it prints `MIGRATED`.
4. `python tasks.py board where`, then `unfreeze`.

On a migrated board: read a task with `python tasks.py show <id>` (there is no `tasks/` in the
working tree). `new` pushes the new task to `board` itself (nothing to commit), as a skeleton that is
claimable at once, before anyone wrote its Goal and criteria. To add a complete task in one push, write
it (front matter with `title:`, `deps:`, `touches:`, optional `kind:`/`prio:`, then Goal and criteria)
to a file outside the working tree and run `python dashboard/taskedit.py <id> --create < /tmp/<id>.md`;
it refuses an existing id and a task that would break the board. Edit a task with `python tasks.py show
<id> > /tmp/<id>.md`, edit that file, `python dashboard/taskedit.py <id> < /tmp/<id>.md` (or the
dashboard's editor). Keep these files out of the working tree, so a `git add -A` can't commit them. A
branch that has a `tasks/` folder again (an old commit replayed by a rebase) is refused by `done`:
pushed to main, it would move the board back for everyone.

## Usage limits
When an agent's Claude subscription runs out (e.g. the 5-hour limit), its runner notices and hands the
task back: uncommitted work is committed, `release` moves it to `wip/<task>` with a note, and an agent
on another laptop continues from there. The runner then waits until the limit resets (the time Claude
reports, else `--limit-wait`, default 15 min) and rejoins by itself; the dashboard shows it as
"usage limit". Sessions that fail 3 times in a row for other reasons (e.g. an expired login) are
handled the same way and show as "paused". Check the log in that case.

When the remote keeps refusing an agent's pushes (e.g. a token without the `workflow` scope, so GitHub
rejects changes to `.github/workflows/*`), `release`, `hold` and `done` print `PUSH FAILED: <git error>`
and exit non-zero. When a release or hold can't be pushed, or `done` fails with the same push error in 3
sessions in a row, the runner stops working on that task: it shows as "blocked" with the error, starts no
more sessions for it, and retries every 30 min (`--blocked-retry`) until a push works again or a human
takes the task away. The retry is a release, or a hold for a `done` streak (so the task can't come back
to the same refused push). Fix the cause (token, permissions), and the next retry goes through.

Humans can use the same commands (`next`, `claim`, `done`) or claim tasks for themselves with
`TASK_OWNER=alice`.

A laptop that can't build part of the project (e.g. no Android SDK) sets `TASK_SKIP_TOUCHES=android`
(comma-separated paths) before starting its agents: `next`, `claim` and the runner then leave tasks whose
`touches` overlap those paths to other machines (`claim --force` overrides).
