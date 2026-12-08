# Fix Report

Date: 2026-12-08

Task: multi-repo-dashboard - Combined dashboard: one view of the boards and agents of several repos

Scope: current task; findings CR-2..CR-5 of `reviews/multi-repo-dashboard/review.md` and the minor oddity in `repo_agents()` noted by the parent from `reviews/multi-repo-dashboard/tests.md`. CR-1 was already resolved by the test-writer (commit dcd4405). Single-repo mode is unchanged (all changes are in `Repo`, `summarize`, `repo_agents`, `repo_names` and the overview page).

## Fixed findings

### CR-2 — Overview shows a dead child's last state as live data

Files changed:
- `dashboard/server.py`
- `dashboard/test_dashboard.py`

Problem:
When a repo's child dashboard exited, `Repo.poll` only set `error` and kept `self.state`, so the summary still reported `ok=True`, its agents (local ones with `alive=True`) and `agents_live`, and the combined agents table and headline counted them as running.

Fix:
When `poll` sees the child has exited, it now clears `state` together with setting the error (`self.state, self.error = None, "its dashboard stopped (exit N): ..."`). The repo is then shown like any repo that cannot be read: `ok=False`, `starting=False` (the card is marked broken and counted in `totals().broken`), no board numbers, no agents, `agents_live=0`, and it adds nothing to the combined agents list. The error text with the log tail is kept, `polled_at` keeps the time of the last good read. After the restart the repo shows `starting`/the old error until the new child answers, as before. A child that is still running but does not answer keeps its last board (unchanged; outside this finding).
The existing assertion in `RepoChild.test_poll_reads_the_child_state_with_its_own_token_and_reports_a_lost_child` that expected `ok=True` and `done=1` after the child was killed encoded the behaviour this finding rejects; it now asserts `ok=False`, `done=0`, `agents=[]`, `agents_live=0`, the same `polled_at`, and an empty combined agents list from `overview()`.

Validation:
- `python3 -I dashboard/test_dashboard.py RepoChild` — Pass

### CR-3 — Orphaned tasks appear in "Waiting for you" without a reason

Files changed:
- `dashboard/server.py`
- `dashboard/test_dashboard.py`

Problem:
Tasks held because a dependency was dropped have an empty `hold` field, so `summarize()` listed them with an empty reason.

Fix:
`reason = t.get("hold") or "depends on dropped " + ", ".join(t.get("orphaned") or [])`, the same wording as the single board card (`board.ts:27`). `Summary.state()` gained an orphaned task `o` (`orphaned=["x", "y"]`); `test_counts_holds_and_stale` checks the reason `"depends on dropped x, y"` (and the adjusted totals: 6 required, 2 on hold).

Validation:
- `python3 -I dashboard/test_dashboard.py Summary` — Pass

### CR-4 — Repo names can collide; the UI tracks rows by name

Files changed:
- `dashboard/server.py`
- `dashboard/web/src/app/overview.ts`
- `dashboard/app/` (rebuilt: `index.html`, `main-SB64KNIY.js` replaces `main-RXHA242O.js`)
- `dashboard/test_dashboard.py`

Problem:
`repo_names` gave identical names for the same path twice or for `/1/b/x` + `/2/b/x`; the overview's `@for` blocks tracked by name, giving duplicate keys.

Fix:
`repo_names` still qualifies shared folder names by their parent, then appends ` (2)`, ` (3)`, ... to any name that is still not unique. The overview tracks repo cards by `r.port`, waiting rows by `w.repo.port + ':' + w.id` and agent rows by `a.port + ':' + a.owner` (port is unique per repo). `test_repo_names_qualify_duplicates` covers `["/a/x", "/a/x", "/a/x"] -> ["a/x", "a/x (2)", "a/x (3)"]` and `["/1/b/x", "/2/b/x", "/c/y"] -> ["b/x", "b/x (2)", "y"]`. Rebuilt with `npm run build`.

Validation:
- `python3 -I dashboard/test_dashboard.py Summary` — Pass
- `cd dashboard/web && npm run build` — Pass (bundle `main-SB64KNIY.js`, referenced by `dashboard/app/index.html`; stale `main-RXHA242O.js` removed by the build)

### CR-5 — `GIT_TERMINAL_PROMPT=0` does not stop ssh prompts in child fetches

Files changed:
- `dashboard/server.py`
- `dashboard/test_dashboard.py`

Problem:
Children shared the parent's controlling terminal, so ssh could prompt for passphrases or host keys there and block a child's first fetch.

Fix:
`Repo.start` starts each child with `start_new_session=True` (no controlling terminal, so ssh cannot open `/dev/tty`) and sets `GIT_SSH_COMMAND` with `-o BatchMode=yes`: based on the user's `GIT_SSH_COMMAND` if set, otherwise on the repo's `core.sshCommand` if set (read with `git -C <root> config core.sshCommand`, because an env `GIT_SSH_COMMAND` would otherwise override it), otherwise `ssh`. If the command already names `BatchMode` it is left as it is; if only `GIT_SSH` is set, `GIT_SSH_COMMAND` is not set (it would override `GIT_SSH`) and the new session alone prevents terminal prompts. The env is built before the temp log is created, so no fd leaks if git fails. `stop()` is unchanged: it terminates the child process directly (not by process group), which works for a session leader too. Note: action jobs run by a child dashboard inherit this env, so they also cannot prompt (they could not usefully prompt from a web page anyway).
New test `RepoChild.test_children_get_no_terminal_and_no_ssh_prompts` checks `start_new_session` and the resulting `GIT_SSH_COMMAND` for: nothing set, a user `GIT_SSH_COMMAND`, one with `BatchMode=no`, only `GIT_SSH`, and `core.sshCommand` (via `GIT_CONFIG_COUNT`, global/system config isolated), and that `stop()` ends the child. `CombinedAgents.test_9_stopping_the_overview_stops_every_repo_dashboard` (SIGTERM cleanup with real children) still passes.

Validation:
- `python3 -I dashboard/test_dashboard.py RepoChild` — Pass
- `python3 -I dashboard/test_dashboard.py` (includes `CombinedAgents.test_9_...`) — Pass

### TW-minor — Local agent alive without a status keeps a stale 'stopped'/'offline' state

Files changed:
- `dashboard/server.py`
- `dashboard/test_dashboard.py`

Problem:
In `repo_agents()`, an agent running on this machine without a local status yet kept its status branch's old `stopped`/`finished`/`offline` state while `alive=True`.

Fix:
For a live local agent, its local status (if any) is applied as before; then, if it has no local state and the row's state is `offline`, `stopped` or `finished`, the state becomes `starting` (alive stays true, so it counts as running). `AgentRows.test_local_agent_overrides_its_status_branch` adds `lap/agent-3` (alive here, no status, pushed state `stopped`, `updated=10`) and expects `starting`, alive, here; `agents_live` is now 3.

Validation:
- `python3 -I dashboard/test_dashboard.py AgentRows` — Pass

## Not fixed

None.

## Validation summary

Focused tests:
- `python3 -I dashboard/test_dashboard.py RepoChild.test_children_get_no_terminal_and_no_ssh_prompts AgentRows Summary` — Pass (9 tests)
- `python3 -I dashboard/test_dashboard.py RepoChild` — Pass (5 tests)

Full test suite:
- `python3 -I dashboard/test_dashboard.py` — Pass (38 tests, ~20 s). One `ResourceWarning: unclosed <socket>` is printed at interpreter exit; it does not come from the new or changed tests (the focused runs above print none) and does not fail the suite.

Lint/type-check/build:
- `cd dashboard/web && npm run build` — Pass (Angular compile and type check)

`.taskcheck`:
- Not run: the command to run it was denied in this session. `.taskcheck` runs only `tests/*.py` and `tests/test_publish.sh`, none of which cover `dashboard/`; the parent worker has to run it.

Remaining unresolved findings:
0

## Final status

All validated findings fixed and validation passed (`.taskcheck` still to be run by the parent worker).

---

# Fix Report (round 2: second review)

Date: 2026-12-08

Task: multi-repo-dashboard

Scope: second review, `reviews/multi-repo-dashboard/review.md` (reviewed revision cfc2da6), finding CR-1. CR-2 (P3, optional) was left out on the parent worker's decision.

## Fixed findings

### CR-1 — Closing the terminal leaves every per-repo dashboard running

Files changed:
- `dashboard/server.py`
- `dashboard/test_dashboard.py`

Problem:
Each child dashboard runs in its own session (`start_new_session=True`), but `main_combined` handled only Ctrl-C and SIGTERM. When the terminal or ssh session closes, SIGHUP killed the overview through the default action. `atexit` (`stop_all`) did not run, so the children kept running and their temp logs stayed.

Fix:
`main_combined` now installs the same `sys.exit(0)` handler for SIGHUP as for SIGTERM. It does this only when `signal.SIGHUP` exists, because Windows has no SIGHUP. `atexit` then stops every child and removes its log. New test `CombinedAgents.test_8_closing_the_terminal_stops_every_repo_dashboard` is skipped where there is no SIGHUP. It starts its own overview over the same two repos on fresh ports (from `free_ports`, so never 8765-8767) and waits until both repos are ok. It takes the new `tfp-dashboard-*` log by diffing against the logs that already existed, sends SIGHUP, and asserts three things: the overview exits, every child port refuses connections, and the new log is removed. The shared overview stays up for `test_9`.

Validation:
- `python3 -I dashboard/test_dashboard.py CombinedAgents`: Pass (5 tests)
- Not done: I could not show that the new test fails without the fix. The command to revert the handler temporarily was denied in this session.

## Not fixed

### CR-2 — A child that runs but no longer answers keeps its last board

Status:
Out of scope (requires decision)

Reason:
P3 and optional. The parent worker chose to leave it unchanged.

## Validation summary

Focused tests:
- `python3 -I dashboard/test_dashboard.py CombinedAgents`: Pass (5 tests)

Full test suite:
- `python3 -I dashboard/test_dashboard.py`: Pass (43 tests, ~26 s). The `ResourceWarning: unclosed <socket>` at interpreter exit is the same one reported in round 1.

Lint/type-check/build:
- Not applicable. No frontend change.

`.taskcheck`:
- Not run: the command to run it was denied in this session. It covers only `tests/`, not `dashboard/`. The parent worker has to run it.

Remaining unresolved findings:
1 (CR-2, P3, left out by decision)

## Final status

All validated findings fixed and validation passed. CR-2 was left unchanged by the parent's decision, and `.taskcheck` still has to be run by the parent worker.

---

# Fix Report (round 3: final review)

Date: 2026-12-08

Task: multi-repo-dashboard

Scope: round 3 of `reviews/multi-repo-dashboard/review.md` (reviewed revision bf89e4f), findings CR-3 and CR-4, both P3.

## Fixed findings

### CR-3 — Under `nohup`, the SIGHUP handler stops the overview when the terminal closes

Files changed:
- `dashboard/server.py`
- `dashboard/test_dashboard.py`

Problem:
`main_combined` installed its `sys.exit(0)` handler for SIGHUP without checking the inherited disposition. That replaced the SIG_IGN that `nohup` sets, so a combined dashboard started with `nohup` stopped, children included, when the terminal closed.

Fix:
SIGTERM is still always handled, and the Windows guard (`getattr(signal, "SIGHUP", None)`) is kept. The SIGHUP handler is now installed only when `signal.getsignal(signal.SIGHUP) != signal.SIG_IGN`. The comment in `main_combined` says why. New test `CombinedAgents.test_8_nohup_keeps_every_repo_dashboard_running_when_the_terminal_closes` is skipped where there is no SIGHUP. It starts its own overview with SIGHUP ignored (`preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN)`, which is what `nohup` does) and sends SIGHUP. Then it asserts that the overview is still running and `/api/overview` still answers with both repos. Finally it sends SIGTERM and asserts that every child port refuses connections and the new log is removed.

Validation:
- `python3 -I dashboard/test_dashboard.py CombinedAgents`: Pass (6 tests, ~17 s)
- Negative check: I temporarily changed the condition back to `if sig is not None:` and ran `python3 -I dashboard/test_dashboard.py CombinedAgents.test_8_nohup_keeps_every_repo_dashboard_running_when_the_terminal_closes`. The test failed as expected with `AssertionError: 0 is not None : the overview exited on an ignored SIGHUP`. The fix was then restored exactly (`git diff dashboard/server.py` shows only the intended change).

### CR-4 — `test_8` leaks its child dashboards when it fails

Files changed:
- `dashboard/test_dashboard.py`

Problem:
The `finally` block in `test_8` used only `proc.kill()` (SIGKILL). That skips `atexit`, so on a failure the children stayed alive in their own sessions, and their temp logs stayed too.

Fix:
I moved the start and the readiness wait of test_8 into a helper, `CombinedAgents.own_overview(**popen)`, which both SIGHUP tests use. It registers `stop_own(proc)` with `addCleanup` right after `Popen`, so the cleanup also runs when the readiness wait or an assertion fails. `stop_own` sends SIGTERM first and waits up to 10 s, so `atexit` stops the children. It uses SIGKILL only as a fallback, then collects the output. The shared port/log assertions are now in `assert_children_gone`. The assertions of test_8 are unchanged.

Validation:
- `python3 -I dashboard/test_dashboard.py CombinedAgents`: Pass (6 tests)
- During the failing negative-check run of the new test, no new dashboard process was left behind: `pgrep -af "agent-3/dashboard/server.py --repo"` showed the same set before and after my runs.

## Not fixed

### CR-2 (round 2) — A child that runs but no longer answers keeps its last board

Status:
Out of scope (requires decision)

Reason:
Still left unchanged by the parent's recorded decision. It was not part of this round's scope.

## Validation summary

Focused tests:
- `python3 -I dashboard/test_dashboard.py CombinedAgents`: Pass (6 tests)
- Negative check of the new test without the SIG_IGN check: Fail as expected, and the fix was restored

Full test suite:
- `python3 -I dashboard/test_dashboard.py`: Pass (44 tests, ~32 s). The `ResourceWarning: unclosed <socket>` at interpreter exit is the same one reported in earlier rounds.

Lint/type-check/build:
- Not applicable. No frontend change.

`.taskcheck`:
- `bash .taskcheck`: Pass

Note: two dashboard processes from an earlier session are still running, serving `/tmp/tf-dash-*/proj` on ports 21377 and 21378 (PIDs 3240104 and 3240111). Neither my runs nor the full suite created or changed them, and I did not stop them. Their low PIDs suggest they come from an earlier test run that leaked, before this fix.

Remaining unresolved findings:
1 (CR-2, P3, left out by decision)

## Final status

All validated findings fixed and validation passed.
