# Test Report

Date: 2026-12-08

Task: chore-dashboard - token windows in the dashboard

Scope: task changes relative to `origin/main` (`83b9f3b7e75b1579116a1fb8249d7a83cef88703`), measured at
HEAD `dd6c2c3e5600dbfad15ad50f42db15ef1cd5e3c1` (merge base `eff83699eff33c0eb0ce6865d050c7704a864a70`).
I took the scope from `git diff origin/main..HEAD -- . ':!tasks' ':!reviews'`, as the parent worker said.
Task commits: `1597e00` (board.py, tests, .taskcheck), `b710245` (Angular source), `1fe5666`, `c2c2770`
(review fixes CR-2/CR-3), `7220f81` (tests and reports), `2b104ea` (merge of `origin/wip/chore-dashboard`,
where `.taskcheck` was resolved as main's test list plus `tests/test_board_limits.py`) and `f7e2770`
(`dashboard/app` rebuilt with `npm ci && npm run build`).

Since the previous report, which covered `0e206fa` before the rebase, two things changed in code: the
`.taskcheck` merge resolution and the committed build output in `dashboard/app`. Between `f7e2770` and
HEAD, only `tasks/` files changed.

Production files in scope: `board.py`, `dashboard/server.py`,
`dashboard/web/src/app/{agents,app,board,store}.ts`, `dashboard/web/src/styles.css`, and the build output
`dashboard/app/{index.html,main-AGAXBZRZ.js,styles-O6A4EDET.css}`.

Requirements:
- `tasks/chore-dashboard.md` acceptance criteria:
  1. board.html agent cards show both windows' utilization and time to reset.
  2. The Angular agents view shows the same, and the `npm run build` output is committed in `dashboard/app`.
  3. Required progress in the dashboards excludes chores.
- The task's recorded assumptions (75%/90% bar thresholds, a separate chores section, a "chores: x/y done" stat).
- `reviews/chore-dashboard/fixes.md` (CR-2, CR-3).
- AGENTS.md and the parent worker's instructions.

## Test files changed

- None in this run. `tests/test_board_limits.py` is unchanged since the previous report (blob
  `ac38deff5e7d199e24300b9ba5a88dc730edeeef`, committed in `7220f81`).

## Tests added or updated

Count: 0 in this run (the file holds 21 tests, all from earlier runs).

I added no further tests, for these reasons:
- The Python production code (`board.py`, `dashboard/server.py`) has the same task changes as when the
  previous report was written. The 21 tests in `tests/test_board_limits.py` already cover every new branch.
- The only new code is the compiled Angular bundle and a one-line `.taskcheck` change. The Angular project
  has no test runner, and the parent said not to add a JS test framework. For the Angular side, the
  evidence is the TypeScript compile (`npm run build`) plus the parent's headless-browser screenshots,
  which I inspected (see below).
- The `.taskcheck` change is checked by running it. It runs `tests/test_board_limits.py` and every
  test file from main's list.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: board.html agent cards show both windows' utilization and time to reset | `LimitRows.*` (9 tests), `BoardHtml.test_agent_card_shows_both_windows`, `BoardHtml.test_owner_without_status_has_no_limits` | `python3 -I tests/test_board_limits.py -v`; `sh .taskcheck` | Pass |
| AC2: Angular agents view shows the same | No automated test (no JS test runner). TypeScript compile check: `npm run build`. Visual check: parent screenshot `.e2e/agents.png` | `cd dashboard/web && npm run build` | Pass (compiles). Screenshot inspected: the card for agent-9 shows a "5h" bar at 82% (amber) "resets in 2 h 09 min" and a "7d" bar at 31% (green) "resets in 71 h 59 min". Agents without `limits` show no bars. |
| AC2: `npm run build` output committed in `dashboard/app` | Rebuild and compare with HEAD | `cd dashboard/web && npm run build`, then `git status --short dashboard/app` | Pass: the build writes `main-AGAXBZRZ.js` and `styles-O6A4EDET.css`, the same file names as committed, and `git status` shows `dashboard/app` unchanged. The committed output matches the current source. |
| AC3: required progress excludes chores (board.html) | `test_progress_counts_required_only_and_chores_listed_apart`, `test_todo_and_ready_counts_exclude_chores`, `test_chore_in_progress_not_counted_as_in_progress`, `test_dropped_tasks_left_out_of_both_counts`, `test_only_dropped_chores_hide_chore_count`, `test_without_chores_no_chore_section`, `test_longest_chain_counts_required_only`, `test_longest_chain_ignores_a_longer_chore_chain`, `LimitRows.test_is_chore` | `python3 -I tests/test_board_limits.py -v`; `sh .taskcheck` | Pass |
| AC3 / CR-2: server snapshot `critical_path` excludes chores | `test_dashboard_snapshot_chain_counts_required_only` | same | Pass |
| AC3 / CR-3: Angular counts, chores section, headline wording | No automated test. Compile check plus parent screenshot `.e2e/board2.png` | `npm run build` | Pass (compiles). Screenshot inspected: "7/21 done", "0 ready" (the ready chore e2e-chore-a is not counted), "chores: 1/2 done", a separate "Chores 2" section below the columns, and the headline "Nothing required ready (a chore is), 1 in progress. 1 needs a human." |

## Focused test execution

Command:

`cd /home/eric/work/tfp-agents/agent-1 && python3 -I tests/test_board_limits.py -v`

Result:

Pass: `Ran 21 tests in 7.483s, OK`.

## Full test execution

Command:

`cd /home/eric/work/tfp-agents/agent-1 && sh .taskcheck` (12 Python test files from main's list plus
`tests/test_board_limits.py`, and `tests/test_publish.sh`)

Result:

Pass (no output; it prints `FAIL <file>` on any failure).

Angular compile: `cd dashboard/web && npm run build` -> "Application bundle generation complete"
(Angular 22, `main-AGAXBZRZ.js` 304.34 kB, `styles-O6A4EDET.css` 26.94 kB). No TypeScript errors.
The working tree afterwards matched HEAD for `dashboard/app` (nothing modified, no untracked files), so
no `git checkout` or cleanup was needed.

## .taskcheck

Result:

Pass

## Bugs found

None.

One observation for the parent, not a defect: agent cards in both dashboards also show an agent's last
published `limits` when the agent is offline, stopped or finished. The spec does not decide this either
way, and no test encodes it.

## Coverage

Status: unavailable. The project has no configured coverage command. `python3 -m coverage` is not
installed ("No module named coverage"), and installing it is outside my authority. The Angular app has
no test runner, so it has no coverage tool either.

Metric: whole-file coverage of task-changed production files (not measured).
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-dashboard;
  merge base `eff83699eff33c0eb0ce6865d050c7704a864a70`; `origin/main` `83b9f3b7e75b1579116a1fb8249d7a83cef88703`;
  HEAD `dd6c2c3e5600dbfad15ad50f42db15ef1cd5e3c1`. Task commits are listed under Scope. Scope source is
  the parent's diff command.
- Source/test snapshot identifier (including uncommitted inputs): HEAD `dd6c2c3`. `git diff --quiet HEAD
  -- tests board.py dashboard` reports no uncommitted changes. Blobs: `board.py` b7e549c8,
  `dashboard/server.py` 4940cac9, `tests/test_board_limits.py` ac38deff, `.taskcheck` a26e720d,
  `dashboard/app/main-AGAXBZRZ.js` 0a74e7cf. `reviews/chore-dashboard/review.md` is modified in the
  working tree, but not by this helper, and it is not a test input.
- Exact included files; renamed/deleted/excluded files and reasons: `board.py`, `dashboard/server.py`,
  `dashboard/web/src/app/{agents,app,board,store}.ts`. Excluded: `dashboard/web/src/styles.css` (styling
  only), `dashboard/app/*` (generated build output), `.taskcheck` (configuration). None were measured.
- Provider/version, command, working directory, and test selection: none available.
- Run start/completion time and exit status: no coverage run. The test runs on 2026-12-08 passed
  (`.taskcheck` with no output; unittest OK), and `npm run build` completed at 2026-12-08T06:24:50Z.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A for coverage. The test and build results
  are for the snapshot above.
- Final run after latest test additions and production fixes: yes for tests and the build (HEAD
  `dd6c2c3`); no for coverage (unavailable).

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `board.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/server.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/web/src/app/agents.ts` | N/A (no test setup) | N/A | N/A | N/A |
| `dashboard/web/src/app/store.ts` | N/A (no test setup) | N/A | N/A | N/A |
| `dashboard/web/src/app/board.ts` | N/A (no test setup) | N/A | N/A | N/A |
| `dashboard/web/src/app/app.ts` | N/A (no test setup) | N/A | N/A | N/A |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `board.py` `limit_rows`, `limits_html`, `is_chore`, `render` (including the required-only `critical_path`) | AC1, AC3, CR-2 | Reading the code, every new branch is exercised by the 21 tests. A coverage tool has not confirmed this. |
| `dashboard/server.py` `snapshot()` required-only `critical_path` | AC3, CR-2 | `test_dashboard_snapshot_chain_counts_required_only` |
| `dashboard/web/src/app/*.ts` (limitRows, LimitsView, counts, ranked, chores section, hero stat, CR-3 wording) | AC2, AC3, CR-3 | No unit tests: no JS test framework is configured, and adding one is out of scope. Type-checked by `npm run build`. Behavior was seen in the parent's headless Firefox screenshots. The overdue-reset text ("reset, new numbers unknown") and the 90% red level appear in neither screenshot, so they are unverified on the Angular side. |

## Unable to test

- Angular logic has no automated tests (no runner, and adding one is out of scope). Partial evidence: a
  clean compile and two screenshots. A window whose reset time has passed and a bar at 90% or more were
  not shown in the screenshots. Follow-up, if wanted: a chore to add Angular unit tests for `limitRows`
  and `counts`.
- Coverage: no configured or installed tool.

## Summary

Tests and task-scoped coverage are sufficient; no production defects were found. All 21 board/limits
tests and `.taskcheck` pass on HEAD `dd6c2c3`. The Angular source compiles, and the build reproduces the
committed `dashboard/app` byte for byte. Coverage could not be measured because no tool is configured or
installed, and the Angular side is checked only by the compile and the screenshots.
