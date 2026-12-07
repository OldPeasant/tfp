# Test Report

Date: 2026-12-07

Task: p1-board-branch (Board on its own branch)

Scope: task commits 8f11da74471a58a162eca7bcab2cdb0772b33f9e..2d2b81dbb265fa869dcf4ea768e0c4b38a4e2192 (base and range supplied by the parent worker): ee80f38 (implementation), 0d96bf8 (tests), 7e3b165 and cb6ac1e (fixes for review CR-1..CR-8), 2d2b81d (fix report). 98ec449 and 33f592a in the same range only add/edit `tasks/p1-board-docs.md` (board bookkeeping, not this task's code) and are excluded. Production files in scope: `tasks.py`, `agents.py`, `board.py`, `dashboard/server.py`, `dashboard/taskedit.py`; `.taskcheck` (one-line test-list change, configuration only). This report replaces the earlier one, which described the code before the review fixes. Uncommitted at test time: only `tests/test_board_branch.py` (this report's 4 new tests).

Requirements:
- Acceptance criteria and recorded assumptions of `p1-board-branch` (`python tasks.py show p1-board-branch`)
- `reviews/p1-board-branch/review.md` (CR-1..CR-8) and `reviews/p1-board-branch/fixes.md` (the changed behaviour to re-check)
- AGENTS.md (task protocol, quality gate); `templates/quality/QUALITY.md` (gate contract used by the quality-gate tests)
- Parent worker's instructions (atomic done push, stricter board detection, init rollback, no-upstream fetch, watch/dashboard refetch)

## Test files changed

- `tests/test_board_branch.py`

## Tests added or updated

Count: 4 new tests (the file now has 38; no existing test was changed, weakened or skipped).

New tests:
- `Migration.test_board_writes_leave_the_agents_branch_index_and_working_tree_alone` (AC1 "plumbing, no checkout"): after a claim, the agent stages one file and leaves another untracked, then runs `verify` and `assume`. Both changes land on `origin/board`. The agent's staged set, HEAD, branch (`main`) and untracked file are unchanged, no `tasks/` appears in the clone, main on the remote does not move, and no `tfp-board-index*` file is left in `.git`.
- `ConcurrentClaims.test_concurrent_claims_of_different_tasks_all_land` (AC1 CAS without lost writes): three clones claim three different tasks at once on the migrated board. Every claim reports CLAIMED, every owner is right on `board`, and the board log has exactly the three claim commits. The losers of the push race re-read the winner's state and retry, so none of the writes is lost.
- `DoneOnBoard.test_done_without_new_code_changes_only_the_board` (AC2, `publish_board(with_code=True)` with HEAD == upstream): `done` with no code commits lands the status on `board` alone. main is unchanged and gets no `tasks/`.
- `StaleClone.test_dashboard_in_a_clone_that_has_not_fetched_the_migration` (AC3, CR-7 for `dashboard/server.py`): in a clone made before `board init`, the first `server.Board.refresh()` fetches and then picks the ref. It shows `origin/board` with no error and both tasks with their board status (a in_progress, b todo), not main's emptied `tasks/`. The existing test only covered `watch` for this case.

Changed behaviour after the review, and where it is tested (existing tests in the task commits, re-checked against the final code):
- `done` pushes code and board status in one `--atomic` push (CR-3): `DoneOnBoard.test_board_push_losing_the_race_lands_neither_then_both_on_retry` (a hook records that the losing attempt landed no code on main), `test_code_push_losing_the_race_is_retested_not_pushed_unchecked`, `test_done_whose_push_is_refused_lands_no_code_and_works_once_allowed`, `test_main_moving_during_the_check_triggers_a_retest`; new `test_done_without_new_code_changes_only_the_board`.
- `board_loc` needs `tasks/` on board and none on the code branch (CR-2): `Unmigrated.test_stray_board_branch_made_from_main_does_not_migrate` (local and remote stray branch), `RunnerDetection.test_stray_board_branch_is_not_a_migrated_board_for_the_runner`, `StaleClone.test_branch_without_upstream_still_fetches_the_board` (code ref falls back to HEAD).
- init rollback (CR-1, CR-8): `InitRefusals.test_existing_remote_board_branch_without_tasks_is_not_overwritten`, `InitRefusals.test_main_moving_during_the_push_lands_neither_ref_then_retry_migrates`, `NoRemote.test_init_with_an_existing_board_branch_without_tasks_undoes_the_move`. The mktree-failure branch (Windows `tasks\r`) is not reachable on Linux.
- no-upstream fetch (CR-4): `StaleClone.test_branch_without_upstream_still_fetches_the_board`.
- watch/dashboard refetch (CR-7): `StaleClone.test_watch_in_a_clone_that_has_not_fetched_the_migration`; new `StaleClone.test_dashboard_in_a_clone_that_has_not_fetched_the_migration`.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: all reads from origin/board; all writes are plumbing commits pushed to `board` without force, CAS and LOST RACE kept | `Migration.test_round_trip_claim_verify_done_on_migrated_board`, `Migration.test_new_freeze_heartbeat_release_and_dashboard_edit_write_to_board`, new `Migration.test_board_writes_leave_the_agents_branch_index_and_working_tree_alone`, `ConcurrentClaims.*` (incl. new `test_concurrent_claims_of_different_tasks_all_land`), `GiveBackOnBoard.*`, `StaleClone.*`, `NoRemote.test_local_board_branch_round_trip` | `sh .taskcheck` | Pass |
| AC2: `done` merges and pushes code to main as today; only the status change goes to `board` (now in one atomic push) | `DoneOnBoard.*` (6 tests incl. new `test_done_without_new_code_changes_only_the_board`), `QualityGateOnBoard.*`, round trip | `sh .taskcheck` | Pass |
| AC3: `board init` moves tasks/ in one commit on each side; runner, board.py and dashboard read `board` | `Migration.test_init_moves_tasks_in_one_commit_on_each_side`, `Migration.test_watch_and_dashboard_read_the_board_branch`, `InitRefusals.*` (5), `NoRemote.*` (2), `RunnerDetection.*` (2), `GiveBackOnBoard.test_graph_and_status_read_the_board_branch`, `StaleClone.test_watch_in_a_clone_that_has_not_fetched_the_migration`, new `StaleClone.test_dashboard_in_a_clone_that_has_not_fetched_the_migration` | `sh .taskcheck` | Pass |
| AC4: unmigrated projects keep working unchanged, detected automatically | `Unmigrated.*` (2), `RunnerDetection.*` (False before the migration and for a stray branch); every other suite in `.taskcheck` runs on an unmigrated board | `sh .taskcheck` | Pass |
| AC5: tests for concurrent claims (one wins), a migration round trip, an unmigrated project | `ConcurrentClaims.test_concurrent_claims_on_board_one_wins`, `Migration.test_round_trip_claim_verify_done_on_migrated_board`, `Unmigrated.test_board_stays_on_main_and_works_as_before` | `sh .taskcheck` | Pass |
| Dashboard regression suite | `dashboard/test_dashboard.py` | `python3 -I dashboard/test_dashboard.py` | Not run: direct `python3` is denied in this sandbox |
| Push race / push failure regressions (unmigrated paths in `pushed()`/`update()`, which this task changed) | `tests/test_push_race.py`, `tests/test_push_failure.py` | `python3 -I tests/test_push_race.py`, `python3 -I tests/test_push_failure.py` | Not run: direct `python3` is denied in this sandbox, and neither file is in `.taskcheck` |

## Focused test execution

Command:

`sh .taskcheck`. Direct `python3 -I tests/test_board_branch.py` is denied in this sandbox. `.taskcheck` runs that file first with the same command and prints its tail on failure.

Result:

Pass (38 tests in tests/test_board_branch.py, including the 4 new ones, on the first run).

## Full test execution

Command:

`sh .taskcheck` (tests/test_board_branch.py, test_skip_touches, test_sync_merge, test_assumptions, test_done_gate, test_wip_backup, test_quality_gate, test_overbudget, test_chores, tests/test_publish.sh)

Result:

Pass (exit 0, no output). It ran on the snapshot listed under Coverage, after the last test edit.

Not run (direct `python3` denied): `dashboard/test_dashboard.py`, `tests/test_push_race.py`, `tests/test_push_failure.py`. The parent worker or a human should run them. They cover code this task changed (`dashboard/server.py`, `pushed()` with a list of bases, `update()`).

## .taskcheck

Result:

Pass (same run as above).

## Bugs found

None. No production defect was found, and all 4 new tests passed against the unmodified production code.

Observation (not a defect, for the parent to judge): `agents.on_board_branch` still hard-codes the remote `origin`, while `tasks.board_loc` uses the upstream's remote. Agents always clone from `origin` (`cmd_start`), so this has no effect today.

## Coverage

Status: unavailable. No coverage tooling is configured in this project: there is no coverage config, `.taskcheck` has no coverage command, and the suites are stdlib `unittest` scripts that run `tasks.py` in subprocesses. Measuring it would need coverage.py with subprocess configuration (`COVERAGE_PROCESS_START`/sitecustomize). Adding that is outside a test-writer's authority (no installs, no config changes). Direct `python3` is also denied in this sandbox, so I could not check whether coverage.py is installed.

Metric: whole-file coverage of task-changed production files: not measured.
Changed-line coverage: not measured (no tool).

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-board-branch; base 8f11da74471a58a162eca7bcab2cdb0772b33f9e; HEAD 2d2b81dbb265fa869dcf4ea768e0c4b38a4e2192; task commits ee80f38, 0d96bf8, 7e3b165, cb6ac1e, 2d2b81d (parent-supplied range `git log 8f11da7..HEAD`, checked against the task's `touches`).
- Source/test snapshot identifier (including uncommitted inputs): HEAD 2d2b81d plus uncommitted `tests/test_board_branch.py` sha256 6943d9796ccd1b7650a291158b257201f9174ecaab4105aa116145aff478e73a. Production files are unmodified at HEAD: tasks.py ce196979166967f75ebf667d8d6a21362271050e611774d672d1366970727cc2, agents.py dfdcd9fc09bc077a966f561187f2d99f666887a2bb612c4882d529d6e4648da0, board.py d96e299ee33bd8d3d4d96c9dc1d5ff9dc9d2013ad988decf52b8f4122f0f3279, dashboard/server.py f17def6e9928b718d271fdfbceccc4754cb46d0b7c78d9f1bb9b9473f328c91a, dashboard/taskedit.py 19615bfdc673f7d1ba61297c5c9c797cc7bd1846275dd88acf6071719ab067a3.
- Exact included files; renamed/deleted/excluded files and reasons: `tasks.py`, `agents.py`, `board.py`, `dashboard/server.py`, `dashboard/taskedit.py`, all unmeasured. Excluded: `.taskcheck` (configuration only), `tasks/p1-board-docs.md` (board data from another task), `reviews/` (reports).
- Provider/version, command, working directory, and test selection: none (no provider configured).
- Run start/completion time and exit status: N/A for coverage.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A. There is no coverage output, so none is reused. The test run used the snapshot above, and nothing was edited after it.
- Final run after latest test additions and production fixes: yes for the tests (`sh .taskcheck` on the final code at 2d2b81d with the new tests). Coverage: N/A.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |
| `agents.py` | N/A (not measured) | N/A | N/A | N/A |
| `board.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/server.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/taskedit.py` | N/A (not measured) | N/A | N/A | N/A |

Significant gaps found by reading the changed code (there is no instrumented data):

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `cmd_board`: mktree / `board_c:tasks` verification failure ("nothing changed") | CR-1: Windows text-mode pipe | Not testable on Linux. The bytes input is in the code. Windows not available |
| `tasks.py` `cmd_board`: "REFUSED: this branch has no upstream" (remotes exist, no upstream) | Init refuses instead of making a local-only board | Not tested. Simple guard before anything changes, low risk |
| `tasks.py` `cmd_new` (migrated): refused push and BUSY after 5 lost races | Error reporting for `new` on the board | Not tested. Same pattern as `update()`, whose refusal path is covered by `test_done_whose_push_is_refused_lands_no_code_and_works_once_allowed` |
| `tasks.py` `publish_board`: no-remote `update-ref` CAS failure | Two local processes racing on a local `board` | Not tested: needs two processes racing inside one clone. The success path is covered by `NoRemote` |
| `tasks.py` `cmd_redo`: migrated branch (`ts = load()` after fetch) with a stale local copy | Ownership judged on the fetched board | Covered for the normal and refused case (`GiveBackOnBoard`). The stale-copy variant is not forced |
| `tasks.py` `pushed()` with a list of bases, unmigrated callers | Regression of the unmigrated push-race paths | Covered indirectly by `.taskcheck` suites. `test_push_race.py`/`test_push_failure.py` not run (sandbox) |
| `board.py` `write()`: `base = code_branch()` on a board ref | Dashboard compares wip/ against main | Covered by `test_watch_and_dashboard_read_the_board_branch` (renders) and `test_graph_and_status_read_the_board_branch`. The base value is not asserted in the HTML |

## Unable to test

- `dashboard/test_dashboard.py`, `tests/test_push_race.py`, `tests/test_push_failure.py`: direct `python3` is denied in this sandbox, and they are not part of `.taskcheck`. Follow-up: the parent worker should run them and record the result.
- Windows behaviour of `board init` (CR-1): no Windows here.
- A real remote with branch protection (GH006) on `board`/main: cannot be reproduced locally. Bare-remote hooks cover the CAS, race, refusal and atomicity behaviour.
- Coverage: no tooling configured (see Coverage). A follow-up is needed only if the project decides to add coverage tooling, as a separate task.

## Summary

Tests added and all validation passed. No production defects were found. Coverage could not be measured because no coverage tooling is configured. Three suites outside `.taskcheck` could not be run in this sandbox and need to be run by the parent worker.
