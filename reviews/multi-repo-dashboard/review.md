# Code Review

Date: 2026-12-08

Task: multi-repo-dashboard - Combined dashboard: one view of the boards and agents of several repos

Scope: `git diff 5ca59c9..HEAD -- dashboard/ ':!dashboard/app'` (dashboard/app is the built Angular output; checked only that it contains the new overview code)

Requirements:
- Task acceptance criteria and notes/assumptions (`python tasks.py show multi-repo-dashboard`)
- AGENTS.md (no SPEC.md, docs/ARCHITECTURE.md or docs/QUALITY.md in this repository)
- dashboard/README.md and the existing conventions in dashboard/server.py and dashboard/web
- Parent instructions (design: one child server.py per repo, overview at /api/overview, `tfp-mode=overview` meta)

Git range:
- Branch: main
- HEAD: f2720f70829014664a4753e88f3e2f1af046c78f
- Base/start: 5ca59c9b3726b50b1f3d9a6d25465e30f0f9c986
- Commits reviewed: 3 code commits (9e11f72, e94e9e0, f2720f7; rebased versions of f150006, f97587b, 0c229a7 with identical dashboard/ content) plus a2f2ac8 (tasks/ only, verify record)
- Uncommitted changes: none in dashboard/ (only untracked `.scratch/`)

Summary: 0 P0, 0 P1, 1 P2, 4 P3

Verified as correct (no finding):
- Single-repo mode: `--repo` given once or not at all follows the old path; the only change is `a.repo[0]` and the optional `tfp-mode` meta, which is only emitted when `srv.repos` is set.
- Security: the overview server keeps the Host check and token check (`authed`) for every /api call and POST; it has no `/api/action`, no `/api/state` and only a token-checked `/api/refresh` that forwards to children. Child tokens are random per repo, passed only via the child environment, and never returned by /api/overview. Temp logs come from `mkstemp` (0600) and are unlinked on restart and stop.
- Isolation: each repo polls on its own thread with a 15 s timeout; a child that dies is reported with the tail of its log and restarted after 30 s; a broken repo does not affect the others (covered by the `Combined` test).
- Shutdown on Ctrl-C and SIGTERM: `serve_forever` ends (KeyboardInterrupt, or SystemExit from the SIGTERM handler), and `atexit` runs `stop_all`, which terminates the children and removes their logs.
- The summary numbers match the single board's header rules (required work only, no inbox, no dropped; `ready` counts `todo` only).

Not reviewed as evidence: criteria #1-#6 have no `verify` record yet (only #7 is recorded). The parent worker still has to record them. I could not run the test suite in this session because the Bash command to run it was denied, so this review is based on reading the code only.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | No test covers child process and temp log cleanup on exit**
    - File: `dashboard/test_dashboard.py:362` (`Combined.tearDownClass`), behaviour in `dashboard/server.py:470` and `dashboard/server.py:784-787`
    - Category: Tests
    - Problem: The `Combined` tests terminate the parent process but never check that the per-repo child servers have exited, that their ports are free again, or that the `tfp-dashboard-*.log` temp files were removed. The restart after a child exits (`RESTART_AFTER`) is also untested.
    - Why it matters: Cleaning up child processes and log files is the main new resource-handling behaviour. It depends on a SIGTERM handler that calls `sys.exit` and on `atexit`, and a later change could easily break it. A regression would leave full action-capable dashboards running on ports +1, +2, ... and make the next combined start fail with "port taken" in every repo. The test suite would not notice.
    - Suggested fix: In `tearDownClass` (or a dedicated test), read the child ports from the overview and the log paths, for example by listing `tempfile.gettempdir()` for `tfp-dashboard-*` before and after. After terminating the parent, assert that the child ports refuse connections and that no new log files remain, as the existing split test does with `split-spec-*`. Optionally, add a unit test for `Repo.poll` that uses a child which exits right away, to check the error text and the restart.

## P3 Low

- [ ] **CR-2 | Overview shows a dead child's last state as live data**
    - File: `dashboard/server.py:488-499`, `dashboard/server.py:520-524`
    - Category: Correctness
    - Problem: When a child exits, `poll` sets `error` but keeps `self.state`. `summary` then still reports `ok=True`, `agents_live`, and local agents with `alive=True` (from the old pid check). The card gets an error banner but is not marked `broken`, `totals().broken` does not count it, and the "Agents in all repos" table and the "N agents running" headline still count those agents as running.
    - Why it matters: After a child crash, the headline and the agents table can claim that agents are running based on data that is no longer updated. The only hint is the error banner on that repo's card.
    - Suggested fix: When the child is not running (or `error` is set), either mark the repo's agents as unknown/stale and leave them out of `agents_live`, or include `polled_at` in the agents rows and the UI so that stale rows can be told apart.

- [ ] **CR-3 | Orphaned tasks appear in "Waiting for you" without a reason**
    - File: `dashboard/server.py:541-542`
    - Category: Correctness
    - Problem: `board.state_of` returns `hold` both for tasks with `hold` set and for tasks with dropped dependencies (`orphaned`). `summarize` only uses `t.get("hold", "")` as the reason, so orphaned tasks are listed with an empty "why". The single board (`board.ts:27`, `drawer.ts:54`) shows "depends on dropped ..." in this case.
    - Why it matters: A human sees an item waiting for them with no explanation of what to do.
    - Suggested fix: Use `t.get("hold") or "depends on dropped " + ", ".join(t.get("orphaned") or [])` as the reason, and add a summarize test case with an orphaned task.

- [ ] **CR-4 | Repo names can collide; the UI tracks rows by name**
    - File: `dashboard/server.py:611-614`, `dashboard/web/src/app/overview.ts:57`, `:74`, `:122`
    - Category: Correctness
    - Problem: `repo_names` only adds the parent folder name. `--repo /a/b/x --repo /c/b/x`, or the same clone given twice, still produce identical names. The overview's `@for` blocks use `track r.name`, `w.repo.name + w.id` and `a.repo + a.owner`, so the keys are duplicated (Angular reports NG0955 and may reuse the wrong DOM rows). The agents of both repos also show the same repo label.
    - Why it matters: This is an edge case, but the duplicate names make the "qualified by repo" requirement ambiguous for such setups.
    - Suggested fix: Track by `port`, which is unique per repo, and either reject duplicate resolved roots in `main_combined` or keep adding parent folders until the names are unique.

- [ ] **CR-5 | `GIT_TERMINAL_PROMPT=0` does not stop ssh prompts in child fetches**
    - File: `dashboard/server.py:463-466`
    - Category: Integration
    - Problem: The children inherit the parent's controlling terminal (no `start_new_session`). `GIT_TERMINAL_PROMPT=0` only affects git's own credential prompts. ssh still opens `/dev/tty` for passphrase or host-key prompts. A repo with an ssh remote that needs input then blocks its child in the first `board.refresh()`, which runs before `serve_forever`. That prompt appears, unlabelled, in the shared terminal, and the overview only shows "its dashboard does not answer: timed out" instead of the auth error.
    - Why it matters: Criterion #4 expects a repo that fails to fetch because of auth to be shown with that error. With ssh, the cause is hidden and the shared terminal gets a prompt without saying which repo it belongs to.
    - Suggested fix: Add `GIT_SSH_COMMAND` with `-o BatchMode=yes` when the user has not set it, or start the children with `start_new_session=True`, so that ssh fails fast and the child reports `could not fetch ...` through `fetch_error`.

## Review conclusion

Material issues found; fix before completing the task. There are no P0 or P1 findings, and the design, security boundaries and single-repo compatibility look sound. CR-1 (test gap for child and log cleanup) should be fixed. The P3 findings are optional improvements.
