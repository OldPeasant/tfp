# Code Review

Date: 2026-12-08

Task: multi-repo-dashboard - Combined dashboard: one view of the boards and agents of several repos

Scope: second pass over the final code. `git diff 7c33850..HEAD -- dashboard/ ':!dashboard/app'`. For `dashboard/app` (the built Angular output) I only checked that `index.html` references the new bundle and that the bundle contains the port-based track keys. I also checked whether CR-1..CR-5 from the first review are resolved (fix commit `cfc2da6`, see `reviews/multi-repo-dashboard/fixes.md`).

Reviewed revision: cfc2da6d42700952aeb10a4014ba0efed044d609

Requirements:
- Task acceptance criteria, notes and assumptions (`python tasks.py show multi-repo-dashboard`)
- AGENTS.md (this repository has no SPEC.md, docs/ARCHITECTURE.md or docs/QUALITY.md)
- dashboard/README.md, and the existing conventions in dashboard/server.py, agents.py (`detached()`) and dashboard/web
- Parent instructions: check the CR-1..CR-5 fixes, especially the GIT_SSH_COMMAND / core.sshCommand handling, `start_new_session` and child termination, and the dead-child state

Git range:
- Branch: main
- HEAD: cfc2da6d42700952aeb10a4014ba0efed044d609
- Base/start: 7c338500b0b07c867b97c8a9160e680765fadd6c (`git merge-base HEAD origin/main`)
- Commits reviewed: 5 (9aa4c5b, 791dd73, d976c4a, 2c57ab3, cfc2da6)
- Uncommitted changes: `dashboard/test_dashboard.py` has 70 added lines that are not committed (probably the test-writer working at the same time). They are not part of this review. Untracked `.scratch/`.

Summary: 0 P0, 0 P1, 1 P2, 1 P3

Status of the first review's findings:
- CR-1 (no test for child and log cleanup): resolved. `CombinedAgents.test_9_stopping_the_overview_stops_every_repo_dashboard` sends SIGTERM to a real overview, then asserts that every child port refuses connections and that the `tfp-dashboard-*` logs are removed. `RepoChild` covers the exit, the error tail, `RESTART_AFTER`, and the restart.
- CR-2 (dead child shown as live): resolved for a child that exited. `Repo.poll` (server.py:500-507) clears `state` and sets `error`, so `summarize(None)` produces `ok=False`, no agents, `agents_live=0`, and a card marked broken. After the restart, the old exit reason stays visible until the new child answers (the `refused` branch at server.py:512-513 only skips overwriting the error while `state is None`), and then state and error are replaced together. This is correct. A child that keeps running but stops answering is still shown with its last board; see CR-2 below.
- CR-3 (orphaned holds without a reason): resolved. The reason now falls back to "depends on dropped x, y", matching the single board, and a test covers it.
- CR-4 (name collisions and track keys): resolved. `repo_names` adds " (2)", " (3)", ... until names are unique; I checked this against the duplicate-path and same-parent cases. `overview.ts` tracks rows by `port`, and the rebuilt bundle `main-SB64KNIY.js` is referenced by `dashboard/app/index.html` and contains the new keys.
- CR-5 (ssh prompts): resolved. The precedence matches git's own order (GIT_SSH_COMMAND, then core.sshCommand, then GIT_SSH, then ssh). The env value is kept. Otherwise `core.sshCommand` read from that repo is kept, because the env variable would override it. Only `GIT_SSH` leaves `GIT_SSH_COMMAND` unset, which is correct, since `core.sshCommand` would win over `GIT_SSH` anyway and is handled above. `BatchMode` is not added twice. `start_new_session=True` removes the controlling terminal, so ssh cannot open `/dev/tty`. `stop()` still terminates and kills the child directly, which works for a session leader. Agents started from a child dashboard inherit `GIT_SSH_COMMAND` with `BatchMode=yes`. That is harmless: `agents.py` starts them detached in their own session already (`detached()`), and their clones only set `user.name`/`user.email`.
- Fixer's extra change (a local live agent whose pushed status is from an old run): correct, and `AgentRows` covers it.

Verification limits: the Bash commands I needed to run the test suite and a small SIGHUP experiment were denied in this session. CR-1 below therefore rests on reading the code and on standard POSIX session and signal behaviour, not on an executed reproduction.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | Closing the terminal now leaves every per-repo dashboard running (regression from `start_new_session`)**
    - File: `dashboard/server.py:472-473` (`start_new_session=True`), `dashboard/server.py:807-808` (only SIGTERM is handled in `main_combined`)
    - Category: Correctness
    - Problem: The CR-5 fix puts each child in its own session. `main_combined` handles Ctrl-C (KeyboardInterrupt, then `atexit` runs `stop_all`) and SIGTERM (`sys.exit`, then `atexit`). It does not handle SIGHUP. When the terminal or SSH session that runs `server.py --repo A --repo B ...` is closed, the shell sends SIGHUP to its jobs' process groups. The overview process dies from the default SIGHUP action, so neither Python cleanup nor `atexit` runs. Before this fix the children were in the same foreground process group and got the same SIGHUP. Now they are in other sessions, so they get nothing and keep running.
    - Why it matters: Each orphaned child is a full dashboard that can run actions (start agents, verify, edit tasks) on 127.0.0.1:port+N, and its token is no longer known to anyone. Its temp log in `/tmp` also stays. The next combined start then fails in every repo with "port taken" (the new child exits, and the overview shows "its dashboard stopped"). This is exactly the leak that the cleanup test from the first review's CR-1 is meant to prevent, but it now happens through a path that the test does not cover.
    - Suggested fix: Handle SIGHUP the same way as SIGTERM in `main_combined`, for example `for s in (signal.SIGTERM, getattr(signal, "SIGHUP", None)): ... signal.signal(s, lambda *_: sys.exit(0))`, guarding for Windows, which has no SIGHUP. Optionally, let a child exit once its parent is gone (for example, a check on `os.getppid()` in the child's loop when it was started by an overview). Add a case to `test_9` (or a sibling test) that sends SIGHUP instead of SIGTERM and asserts that the child ports are free and the logs are removed.

## P3 Low

- [ ] **CR-2 | A child that runs but no longer answers keeps its last board and agents counted as live**
    - File: `dashboard/server.py:510-514`
    - Category: Correctness
    - Problem: If `/api/state` fails while the child process is still alive (hung, or timing out under load), `poll` sets `error` but keeps `state`. `summary` then reports `ok=True`, the card is not marked broken, and local agents keep `alive=True` from the last answer. Both the headline "N agents running" and the combined agents table keep counting them. Remote agents do become `offline` over time, because `repo_agents` compares their `updated` with the overview's `now`. Local agents do not. The fixer intentionally left this case out of the CR-2 fix.
    - Why it matters: This case is rarer than an exited child, but it gives the same symptom: live-looking agent counts based on data that is no longer updated, with only the error banner on that repo's card as a hint.
    - Suggested fix: When `error` is set and `polled_at` is older than a threshold (for example, `OFFLINE_AFTER` or a few poll intervals), leave that repo's agents out of `agents_live` and mark them as not current in the agents rows. Alternatively, include `polled_at` in the rows so the UI can grey them out.

## Review conclusion

Material issues found; fix before completing the task. CR-1 (P2) is a cleanup regression introduced by the CR-5 fix. It should be fixed and covered by a test. CR-2 (P3) is optional. CR-1..CR-5 of the first review are otherwise resolved correctly, and the GIT_SSH_COMMAND / core.sshCommand handling, the dead-child state and the single-repo mode show no new problems.

---

# Code Review (round 3: final code)

Date: 2026-12-08

Task: multi-repo-dashboard - Combined dashboard: one view of the boards and agents of several repos

Scope: the whole task diff `git diff 6566527 bf89e4f -- dashboard/` (server.py, test_dashboard.py, README.md, web/src). For `dashboard/app` I only checked that the built bundle is present and that `index.html` references it (`main-SB64KNIY.js`, `styles-47Y7PGKS.css`). The focus is the round-2 CR-1 fix in bf89e4f (SIGHUP in `main_combined`) and its test.

Reviewed revision: bf89e4fab0bfe5852f5d4c198de0ae77d6434598

Requirements:
- Task acceptance criteria, notes and assumptions (`python tasks.py show multi-repo-dashboard`)
- AGENTS.md (this repository has no SPEC.md, docs/ARCHITECTURE.md or docs/QUALITY.md)
- dashboard/README.md and the conventions in dashboard/server.py and dashboard/web
- Parent instructions: review the whole task diff, with CR-2 of round 2 left open by decision (recorded as an assumption)

Git range:
- Branch: main
- HEAD: 44e5891436fdfcbb5342494d9c134573c5b6a417. This is bf89e4f rebased. `git diff --stat bf89e4f HEAD` shows only `tasks/multi-repo-dashboard.md` and `tasks/p1-priorities.md`, so the code is identical to bf89e4f.
- Base/start: 6566527663926f413d8d48ee5f376005953edd5c
- Commits reviewed: 7 (563dc06, 00d6e28, cfcbf29, 4ac23b5, c0ecae1, 373c694, bf89e4f, as listed by the parent)
- Uncommitted changes: none in tracked files. Untracked `.scratch/`, which is not reviewed.

Summary: 0 P0, 0 P1, 0 P2, 2 P3

Validation I ran:
- `python3 -I dashboard/test_dashboard.py CombinedAgents`: 5 tests OK, including `test_8_closing_the_terminal_stops_every_repo_dashboard`.
- `python3 -I dashboard/test_dashboard.py`: 43 tests OK in about 26 s. It also printed one `ResourceWarning: unclosed <socket>` at exit, the same one reported earlier.
- I could not run a small check of SIGHUP under `nohup`; that command was denied. CR-3 below is therefore based on documented POSIX `nohup` behaviour and Python `signal.signal` semantics, not on an executed reproduction.

Status of round 2's findings:
- CR-1 (SIGHUP leaves the children running): resolved. `main_combined` (server.py:808-811) now installs the `sys.exit(0)` handler for SIGHUP as well as SIGTERM, and is guarded for platforms without SIGHUP. `SystemExit` is raised in the main thread inside `serve_forever`. It is not caught by the `except KeyboardInterrupt`, so `atexit` runs `stop_all`, which terminates each child and removes its log. The new test starts its own overview on fresh ports, sends SIGHUP, and asserts three things: the overview exits, the child ports refuse connections, and the new log is gone. Without the handler, the default SIGHUP action would kill the overview before `atexit` runs and leave the children listening, so the test would catch a regression. It passes here.
- CR-2 (a hung but running child keeps its last board): still open by the parent's decision, recorded as an assumption. I did not report it again in this round.

Acceptance criteria (checked against the code; the parent records the evidence):
- Several `--repo` values switch to `main_combined`. With one or none, the code path is the same as before, and the single-repo tests still pass.
- The overview shows each repo's progress, counts per status, holds, stale tasks, live agents, and a link to its board.
- The combined agents table is qualified by repo and keyed by port and owner, and shows remote status-branch agents.
- Each repo is a separate child process with its own fetch loop. Failures are shown per repo.
- "Waiting for you" lists holds and stale tasks from all repos.
- `test_dashboard.py` covers several repos, one failing repo and the single-repo mode. The built app is committed.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-3 | Under `nohup`, the new SIGHUP handler now stops the overview when the terminal closes**
    - File: `dashboard/server.py:809-811`
    - Category: Correctness
    - Problem: `nohup` starts the program with SIGHUP set to SIG_IGN. `signal.signal(signal.SIGHUP, ...)` replaces that disposition without checking it. So `nohup python dashboard/server.py --repo A --repo B &` now exits cleanly, children included, when the terminal or ssh session closes. Before bf89e4f it kept running. The single-repo mode does not install the handler, so it still survives `nohup` as before.
    - Why it matters: Someone who starts a long-lived combined dashboard with `nohup` on a shared machine loses it when they log out, and the reason is not obvious. `setsid`, tmux and screen are not affected.
    - Suggested fix: Install the SIGHUP handler only if `signal.getsignal(signal.SIGHUP)` is not `signal.SIG_IGN`. SIGTERM can stay as it is.

- [ ] **CR-4 | `test_8` leaks its child dashboards when it fails**
    - File: `dashboard/test_dashboard.py:958-993`
    - Category: Tests
    - Problem: The test's `finally` block only kills the overview process (`proc.kill()`, SIGKILL). If an assertion fails, or the overview does not exit on SIGHUP (the regression this test guards against), SIGKILL skips `atexit`. The two children run in their own sessions, so they stay alive on their ports, and their temp logs stay too. That is the leak under test, now caused by the test itself.
    - Why it matters: This only happens when the test fails. A failing run then leaves dashboard processes behind on the developer's machine, and they can confuse the next run.
    - Suggested fix: In `finally`, after killing the overview, terminate anything still listening on `ov["repos"][i]["port"]`. Alternatively, send SIGTERM first and use SIGKILL only as a fallback. Another option is to find the children through `pgrep -f "server.py --repo ... --port <child port>"` and kill them.

## Review conclusion

No material issues found. Round 2's CR-1 is fixed correctly and covered by a passing test. The full dashboard suite passes (43 tests). CR-3 and CR-4 are optional P3 improvements. CR-2 of round 2 remains open by the parent's recorded decision.

---

# Code Review (round 4: final code)

Date: 2026-12-08

Task: multi-repo-dashboard - Combined dashboard: one view of the boards and agents of several repos

Scope: commit fc44569, which fixes round 3's CR-3 and CR-4, reviewed closely. I also re-checked the whole task diff `git diff 6566527 fc44569 -- dashboard/` for regressions, except the built bundle in `dashboard/app`. Since the round 3 revision (9051b39 / bf89e4f), the only code changes are in fc44569: `dashboard/server.py` (+3/-2) and `dashboard/test_dashboard.py`. Commit 6d7fb03 changes only `reviews/`.

Reviewed revision: fc44569f1e171ca0327b5cf564d58eb5428ffcea

Requirements:
- Task acceptance criteria, notes and assumptions (`python tasks.py show multi-repo-dashboard`)
- AGENTS.md (this repository has no SPEC.md, docs/ARCHITECTURE.md or docs/QUALITY.md)
- Parent instructions: CR-2 of round 2 stays open by decision (recorded assumption), so I did not report it again

Git range:
- Branch: main
- HEAD: fc44569f1e171ca0327b5cf564d58eb5428ffcea
- Base/start: 6566527663926f413d8d48ee5f376005953edd5c
- Commits reviewed: 1 closely (fc44569). The rest of the task diff was re-checked for regressions.
- Uncommitted changes: none in tracked files. Untracked `.scratch/` was not reviewed.

Summary: 0 P0, 0 P1, 0 P2, 0 P3

Validation I ran:
- `python3 -I -W always dashboard/test_dashboard.py`: 44 tests OK in about 31 s. The count was 43 in round 3; the extra test is the new nohup test.
- `python3 -I -W always dashboard/test_dashboard.py CombinedAgents`: 6 tests OK. These include `test_8_closing_the_terminal_stops_every_repo_dashboard` and `test_8_nohup_keeps_every_repo_dashboard_running_when_the_terminal_closes`. I saw no warning about `preexec_fn`. The warnings that did appear existed before this task: the `ResourceWarning` from `JobRunner.run` (server.py:216, not in the task diff) and the unclosed-socket warning at exit that earlier rounds already reported.

Status of round 3's findings:
- CR-3 (nohup's ignored SIGHUP was overridden): resolved. In `main_combined` (server.py:808-812), SIGTERM always gets the handler. SIGHUP gets it only when `signal.getsignal(SIGHUP) != SIG_IGN`. Python does not reset SIGHUP at startup, so a disposition set by `nohup` reaches this check unchanged. The new test sets SIG_IGN in the child through `preexec_fn`, which is what `nohup` does. It then sends SIGHUP, checks that the overview is still running and still serves `/api/overview` with both repos, and checks that SIGTERM still stops the children and removes their logs. With the old unconditional handler, the overview exits quickly: the children have no handler of their own and die on SIGTERM. So the 0.5 s wait followed by `poll()` and the follow-up GET would catch a regression. The single-repo mode installs no handler and is unchanged.
- CR-4 (a failing test leaked its child dashboards): resolved. `own_overview` calls `addCleanup(stop_own, proc)` immediately after `Popen` and before the readiness loop. So a readiness `self.fail`, an assertion failure or a `wait` timeout still triggers cleanup. `stop_own` sends SIGTERM first, which lets `atexit` run `stop_all` and stop the children. It falls back to SIGKILL only after 10 s, and it always drains the output with `communicate`. Both SIGHUP tests use this helper, and the shared assertions are in `assert_children_gone`.
- CR-2 (round 2): still open by decision. Not reported again.

Regression check of the rest of the task diff: `Repo`, `summarize`, `repo_agents`, `repo_names`, the read-only combined handler, the `--repo` append and the single-repo path are byte-identical to the code reviewed in round 3. The single-repo tests (`SingleRepoUnchanged`) still pass.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

None.

## Review conclusion

No material issues found. Round 3's CR-3 and CR-4 are fixed correctly and covered by passing tests. The full dashboard suite passes (44 tests). CR-2 of round 2 remains open by the parent's recorded decision.
