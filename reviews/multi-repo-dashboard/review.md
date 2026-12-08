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
