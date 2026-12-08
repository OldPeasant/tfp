# Test Report

Date: 2026-12-07

Task: chore-dashboard - token windows in the dashboard

Scope: `git diff 94fcb8ee2cc03063c40f1afa8e8c383067e01272..HEAD`, measured at final revision HEAD
`0e206fa0742e22a5def49947b8315f88516ba721`. Task commits: `fb26692` (board.py, tests, .taskcheck),
`ed0cc54` (Angular source in dashboard/web/src), `89ced0d` (tests and reports), `0e206fa` (review fixes
CR-2/CR-3: board.py, dashboard/server.py, dashboard/web/src/app/app.ts, a new test). The base and commit
list came from the parent worker. Production files in scope: `board.py`, `dashboard/server.py`,
`dashboard/web/src/app/{agents,app,board,store}.ts`, `dashboard/web/src/styles.css`. This report replaces
the earlier one, which was written for pre-fix revision `c9ef9db` (rebased since).

Requirements:
- `tasks/chore-dashboard.md` acceptance criteria (1: board.html cards show both windows' utilization and
  time to reset; 2: Angular agents view shows the same, `npm run build` output committed in dashboard/app;
  3: required progress in the dashboards excludes chores), plus the task's recorded assumptions
- `reviews/chore-dashboard/fixes.md` (CR-2: longest chain over required tasks only; CR-3: headline wording)
- AGENTS.md (chores = `kind: chore`), parent worker instructions

## Test files changed

- `tests/test_board_limits.py` (extended in this run; already listed in `.taskcheck`)

## Tests added or updated

Count: 2 added in this run (on top of the 19 tests already in the file at HEAD, all unchanged).

- `BoardHtml.test_longest_chain_ignores_a_longer_chore_chain`: chores c1 -> c3 -> c4 form an open chain
  of 3, longer than the required chain base -> req (2). board.html must show
  "longest remaining chain: <b>2</b>" and "chores: 0/4 done". This covers the case where required work
  is still open, which the fixer's test (all required done -> 0) did not cover. The pre-fix code would
  have shown 3.
- `BoardHtml.test_dashboard_snapshot_chain_counts_required_only`: covers the CR-2 fix in
  `dashboard/server.py` `snapshot()`, which feeds the Angular "longest chain to go". With the same
  chore chain, the test runs `server.load_modules` + `server.snapshot('origin/main')` in a
  `python3 -I -c` subprocess against the temp clone and checks `critical_path == 2`. After both required
  tasks are done it checks `critical_path == 0` while the chores are still open. Before this run,
  server.py was covered only by dashboard/test_dashboard.py, which is not in `.taskcheck` and could not
  be run here. A subprocess keeps `load_modules`' global side effects (`TASKS_ROOT`, `sys.path`) out of
  the test process.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: board.html agent cards show both windows' utilization and time to reset when `limits` published | `LimitRows.*` (9 tests), `BoardHtml.test_agent_card_shows_both_windows`, `test_owner_without_status_has_no_limits` | `sh .taskcheck` (repo root) | Pass |
| AC2: Angular agents view shows the same; `npm run build` output committed in dashboard/app | none | - | Not run: no Angular test setup exists and npm/npx are not permitted here. At HEAD 0e206fa, dashboard/app is unchanged by the task (`git diff --stat 94fcb8e..HEAD` lists no dashboard/app files), so the build output is not committed (review finding CR-1, open) |
| AC3: required progress excludes chores (board.html) | `test_progress_counts_required_only_and_chores_listed_apart`, `test_todo_and_ready_counts_exclude_chores`, `test_chore_in_progress_not_counted_as_in_progress`, `test_dropped_tasks_left_out_of_both_counts`, `test_only_dropped_chores_hide_chore_count`, `test_without_chores_no_chore_section`, `test_longest_chain_counts_required_only`, `test_longest_chain_ignores_a_longer_chore_chain`, `LimitRows.test_is_chore` | `sh .taskcheck` | Pass |
| AC3 / CR-2: dashboard server snapshot `critical_path` (Angular "longest chain to go") excludes chores | `test_dashboard_snapshot_chain_counts_required_only` | `sh .taskcheck` | Pass |
| AC3: Angular `store.ts` counts/ranked, app.ts hero stat and the CR-3 headline/hero wording | none | - | Not run: no Angular test setup, cannot compile or run without npm |
| Chores listed apart, HTML escaping | `test_progress_counts_required_only_and_chores_listed_apart`, `test_chore_title_is_escaped` | `sh .taskcheck` | Pass |

## Focused test execution

Command:

`cd /home/eric/work/tfp-agents/agent-1 && sh .taskcheck`. This is the only permitted runner. It runs
tests/test_board_limits.py with `python3 -I` and prints `FAIL <file>` plus a traceback on failure.
Running the file on its own was not permitted.

Result:

Pass (no output). The two new tests ran inside this run.

## Full test execution

Command:

`cd /home/eric/work/tfp-agents/agent-1 && sh .taskcheck` (all 11 Python test files + tests/test_publish.sh)

Result:

Pass (no output, after the last test edit)

## .taskcheck

Result:

Pass

## Bugs found

None. The CR-2 fix behaves as intended in both board.html and the server snapshot, including when an
open chore chain is longer than the open required chain.

Not a defect, open for the parent: the earlier observation still applies. Agent cards in board.py and
agents.ts also show an agent's last `limits` when the agent is offline, stopped or finished. The spec
does not decide this either way, and no test encodes it.

## Coverage

Status: unavailable. No coverage tool may be run in this sandbox: only `sh .taskcheck` is permitted
(`python -m coverage`, direct `python3 tests/...` runs and npm/npx are not), and the project has no
configured coverage command for Python or the Angular app.

Metric: whole-file coverage of task-changed production files (not measured).
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-dashboard; base 94fcb8ee2cc03063c40f1afa8e8c383067e01272; HEAD 0e206fa0742e22a5def49947b8315f88516ba721; task commits fb26692, ed0cc54, 89ced0d, 0e206fa, as supplied by the parent and matching `git log 94fcb8e..HEAD`.
- Source/test snapshot identifier (including uncommitted inputs): HEAD 0e206fa plus uncommitted `tests/test_board_limits.py` (blob ac38deff5e7d199e24300b9ba5a88dc730edeeef, +30 lines). Production blobs at HEAD (unmodified): `board.py` 6c6b534171bb2bde5394ce8e1725a8228fcc0329, `dashboard/server.py` 5531655aafca9f868e14aa0950bf11e781932967, `dashboard/web/src/app/app.ts` 9f24cbe09f8e10e28fce926f3d55f54c59902bab. `reviews/chore-dashboard/review.md` was also modified in the working tree, not by this helper. It is not a test input.
- Exact included files; renamed/deleted/excluded files and reasons: scope would be `board.py`, `dashboard/server.py`, `dashboard/web/src/app/{agents,app,board,store}.ts`. Excluded: `dashboard/web/src/styles.css` (no executable behavior under test) and `.taskcheck` (config). None were measured.
- Provider/version, command, working directory, and test selection: none available.
- Run start/completion time and exit status: N/A (no coverage run). The final `.taskcheck` run on 2026-12-07 after the last test edit had exit 0 and no output.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A for coverage. Test results are for the snapshot above.
- Final run after latest test additions and production fixes: yes for tests (`.taskcheck` on HEAD 0e206fa with the new tests); no for coverage (unavailable).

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
| `board.py` `limit_rows`, `limits_html`, `is_chore`, `render` (incl. required-only `critical_path`) | AC1, AC3, CR-2 | Reading the code, every new branch is exercised by the LimitRows/BoardHtml tests. A coverage tool has not confirmed this. |
| `dashboard/server.py:120` `snapshot()` required-only `critical_path` | AC3, CR-2 | Covered by the new `test_dashboard_snapshot_chain_counts_required_only` |
| `dashboard/web/src/app/*.ts` (limitRows, LimitsView, counts, ranked, chores section, hero stat, CR-3 headline/hero wording) | AC2, AC3, CR-3 | Untested: no Angular test framework is configured and npm is not available here |

## Unable to test

- Angular changes (agents.ts `limitRows`/`LimitsView`, store.ts `counts`/`ranked`/`isChore`, board.ts chores section, app.ts hero stat and the CR-3 headline and hero label): no test framework is configured, and nothing can be compiled or run without npm. The CR-3 change has not been type-checked. Follow-up needed: `npm run build` (which also type-checks) and a browser check by the parent. Adding Angular test infrastructure would be a separate task.
- AC2's "`npm run build` output committed in dashboard/app": not done at HEAD 0e206fa (CR-1 is open). The parent must complete it before the criterion can be verified.
- Coverage: no permitted tool (see Coverage).

## Summary

Tests added and all validation passed for board.html and the dashboard server snapshot (AC1, AC3,
CR-2). No production defects were found. Meaningful task behavior remains untested and needs follow-up:
the Angular side (AC2, the Angular part of AC3, and the CR-3 wording) is untested and not type-checked,
and its build output is not committed. Coverage could not be measured.
