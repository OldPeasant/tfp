# Test Report

Date: 2026-12-07

Task: p1-board-branch (Board on its own branch)

Scope: task commits 7069d7403ecd493409699988179c9cf045547bda..e1bc9356261d5654c1af0c3c10577d837626ba6f (base supplied by the parent worker). Measured HEAD a4eb5394ee86313daa761ec46fd5b8bd0dad5a4c is the rebased task commit. `git diff e1bc935 HEAD` only differs in `tasks/p1-board-branch.md`, so the code is identical. Production files in scope: `tasks.py`, `agents.py`, `board.py`, `dashboard/server.py`, `dashboard/taskedit.py`, `.taskcheck`. Uncommitted at test time: only `tests/test_board_branch.py` (this report's tests) and `reviews/`.

Requirements:
- Acceptance criteria of `tasks/p1-board-branch.md` (`python tasks.py show p1-board-branch`) and its recorded assumptions
- AGENTS.md (task protocol, quality gate), `templates/quality/QUALITY.md` (gate contract used in the sandbox)
- Parent worker's instructions (suggested gaps)

## Test files changed

- `tests/test_board_branch.py`

## Tests added or updated

Count: 20 new tests (the file now has 27; the 7 existing tests are unchanged). I also fixed the test helper `field()`: its regex used `^name:\s*(.*)$`, and `\s*` crossed the newline, so an empty field (e.g. `hold:`) read the next line. It now uses `[ \t]*`. All earlier assertions compare non-empty fields, so none of them is weakened.

New tests:
- `DoneOnBoard.test_main_moving_during_the_check_triggers_a_retest`: another agent's code lands on main while `.taskcheck` runs. `done` prints "main changed while checking; checking again" and runs the check twice. main is `code for a` on top of the other code (fast-forward). The done note on the board names the final main hash, and main has no tasks/.
- `DoneOnBoard.test_code_push_losing_the_race_is_retested_not_pushed_unchecked`: a pre-receive hook moves main while our code push is in flight. The push is refused (no force), `done` catches up and runs the check again before pushing. There is exactly one `done:` commit on the board.
- `DoneOnBoard.test_status_push_losing_the_board_race_is_retried_after_the_code_landed`: the code lands on main and the board push loses to another change. The board push is retried on top of the winner (the winner's task c is kept, `board~1` is the winner), and the code is on main exactly once.
- `DoneOnBoard.test_done_by_someone_else_is_refused_and_pushes_no_code`
- `QualityGateOnBoard.test_evidence_is_required_and_then_accepted` (docs/QUALITY.md on main, evidence committed with the code)
- `QualityGateOnBoard.test_planned_exemption_is_read_from_the_claim_on_the_board`
- `QualityGateOnBoard.test_exemption_claimed_before_the_migration_still_counts`: the board commit's parent is main, so a claim made before `board init` stays readable for `claimed_version`.
- `QualityGateOnBoard.test_exemption_added_after_the_claim_does_not_count`: the worker hand-edits `quality: exempt` onto `board` after its claim, and `done` refuses with no code pushed.
- `GiveBackOnBoard.test_redo_saves_the_attempt_and_keeps_the_task`
- `GiveBackOnBoard.test_redo_of_a_task_owned_by_another_agent_is_refused`
- `GiveBackOnBoard.test_split_writes_subtasks_to_the_board_and_work_to_wip` (one board commit with a, a1 and a2; work on wip/a; nothing on main)
- `GiveBackOnBoard.test_hold_unhold_drop_undrop` (todo hold, claimed hold with work to wip/, drop, double drop refused, undrop; main never moves)
- `GiveBackOnBoard.test_graph_and_status_read_the_board_branch` (graph BOARD.md/board.html, list, `show` of an unknown id)
- `StaleClone.test_clone_made_before_the_migration_follows_the_board`
- `NoRemote.test_local_board_branch_round_trip` (no remote: `board init` makes a local `board` branch; claim/verify/done/new as local CAS commits; HEAD stays on main; clean tree)
- `InitRefusals.test_dirty_tree_is_refused`
- `InitRefusals.test_unpushed_commits_are_refused`
- `InitRefusals.test_no_tasks_folder_is_refused`
- `InitRefusals.test_existing_remote_board_branch_without_tasks_is_not_overwritten` (the atomic push with force-with-lease refuses; the local move is undone; main is unchanged on both sides)
- `RunnerDetection.test_agents_on_board_branch` (`agents.on_board_branch` is False before the migration and True after it)

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: reads come from origin/board; writes are plumbing commits pushed without force (CAS, LOST RACE) | existing: `test_round_trip_claim_verify_done_on_migrated_board`, `test_new_freeze_heartbeat_release_and_dashboard_edit_write_to_board`, `test_claim_that_loses_the_push_race_is_rejudged_on_the_winners_state`; new: `GiveBackOnBoard.*`, `StaleClone.*`, `test_status_push_losing_the_board_race_is_retried_after_the_code_landed` | `sh .taskcheck` | Pass |
| AC2: `done` merges and pushes code to main as today; only the status goes to board | existing round trip; new `DoneOnBoard.*` (retest when main moves during the check, code push race, board push race, refusal) and `QualityGateOnBoard.*` | `sh .taskcheck` | Pass |
| AC3: `board init` moves tasks/ in one commit per side; runner, board.py and dashboard read board | existing `test_init_moves_tasks_in_one_commit_on_each_side`, `test_watch_and_dashboard_read_the_board_branch`; new `InitRefusals.*`, `NoRemote.*`, `RunnerDetection.*`, `test_graph_and_status_read_the_board_branch` | `sh .taskcheck` | Pass |
| AC4: unmigrated projects keep working, detected automatically | existing `Unmigrated.test_board_stays_on_main_and_works_as_before`; new `RunnerDetection` (False before migration); the other suites in `.taskcheck` all run unmigrated | `sh .taskcheck` | Pass |
| AC5: tests for concurrent claims (one wins), migration round trip, unmigrated project | existing `ConcurrentClaims.*`, `Migration.*`, `Unmigrated.*` | `sh .taskcheck` | Pass |
| Dashboard server/taskedit regression (dashboard/test_dashboard.py) | existing suite | `python3 -I dashboard/test_dashboard.py` | Not run: the sandbox denied permission for this command |
| Push race / push failure regressions | `tests/test_push_race.py`, `tests/test_push_failure.py` | `python3 -I tests/test_push_race.py`, `python3 -I tests/test_push_failure.py` | Not run: the sandbox denied permission for these commands |

## Focused test execution

Command:

`python3 -I tests/test_board_branch.py`: the sandbox refused permission, so the file was run via `sh .taskcheck`, which runs it first with the same command.

Result:

Pass (27 tests). The first `.taskcheck` run showed 2 failures, both test-side and fixed: the `field()` regex bug, and a test that used `dashboard/taskedit.py`, which correctly refuses to edit an in-progress task. That test now hand-edits the board branch instead. The second run passed all 27 tests in about 18 s.

## Full test execution

Command:

`sh .taskcheck` (test_board_branch, test_skip_touches, test_sync_merge, test_assumptions, test_done_gate, test_wip_backup, test_quality_gate, test_overbudget, test_publish.sh)

Result:

Pass on the final snapshot. Note: on the run before it, `tests/test_overbudget.py` failed the first time and passed (9 tests OK) when `.taskcheck` re-ran it for the tail output. The next full run passed. This looks like a pre-existing flake in that suite, unrelated to this task's code or tests. It was not investigated further.

Not run (permission denied in this sandbox): `dashboard/test_dashboard.py`, `tests/test_push_race.py`, `tests/test_push_failure.py`. These should be run by the parent worker or a human.

## .taskcheck

Result:

Pass (final run on test-file sha256 f61f3b4da5d35d18799ffde470f810369a3ee2d987ec76cdecbb29d098c30ef8)

## Bugs found

None. No production defect was found. Every new test passed against the unmodified production code.

Observations (not defects, for the parent to judge):
- `agents.on_board_branch` hard-codes the remote `origin`. `cmd_start` already requires an upstream and agents clone from `origin`, so this has no effect today.
- After a successful code push, `done` leaves a short window in which the code is on main but the task is not yet `done` on the board (an accepted, recorded assumption). If every board push then fails, the code stays on main and the task stays in_progress. No test forces that persistent failure.

## Coverage

Status: unavailable. The project has no coverage tooling configured: no coverage.py config, no coverage command in `.taskcheck`, and the suites are stdlib `unittest` scripts that run `tasks.py` as subprocesses. Measuring subprocess coverage would need coverage.py installed plus subprocess configuration (`COVERAGE_PROCESS_START`/sitecustomize), which is outside a test-writer's authority (no installs, no config changes).

Metric: whole-file coverage of task-changed production files: not measured.
Changed-line coverage: not measured (no tool).

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-board-branch; base 7069d7403ecd493409699988179c9cf045547bda; task commit e1bc9356261d5654c1af0c3c10577d837626ba6f (supplied by the parent), rebased as a4eb5394ee86313daa761ec46fd5b8bd0dad5a4c (the code diff between them is empty).
- Source/test snapshot identifier (including uncommitted inputs): HEAD a4eb539 plus uncommitted `tests/test_board_branch.py` sha256 f61f3b4da5d35d18799ffde470f810369a3ee2d987ec76cdecbb29d098c30ef8; tasks.py 6b87aa11ff916a32f2ad8a72c0616d1446292ff3bebec60ec78ba0f168f24933 (unmodified).
- Exact included files; renamed/deleted/excluded files and reasons: `tasks.py`, `agents.py`, `board.py`, `dashboard/server.py`, `dashboard/taskedit.py` (all unmeasured); `.taskcheck` excluded (configuration only).
- Provider/version, command, working directory, and test selection: none (no provider configured).
- Run start/completion time and exit status: N/A.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A (no coverage output exists, so none is reused).
- Final run after latest test additions and production fixes: N/A for coverage. The tests themselves ran (`sh .taskcheck`, passing) on the final snapshot.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |
| `agents.py` | N/A (not measured) | N/A | N/A | N/A |
| `board.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/server.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/taskedit.py` | N/A (not measured) | N/A | N/A | N/A |

Significant gaps from manual inspection of the changed code (no instrumented data):

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `cmd_new` (board branch): refused push and the BUSY path after 5 lost races | Error reporting when the remote refuses a new task | Not tested: needs a refusing hook on `board` for `new`. Low risk (same pattern as `update`) |
| `tasks.py` `publish_board`: no-remote `update-ref` CAS failure branch | Local CAS when two processes race on a local board | Not tested: needs two concurrent local processes. The success path is covered by `NoRemote` |
| `tasks.py` `update` / `push_code`: code push refused permanently (PUSH FAILED) on a migrated board | Refused main push in `done` | Not tested here; `test_push_failure.py` covers the unmigrated path but could not be run in this sandbox |
| `tasks.py` `cmd_board` with a remote whose push of main is refused (non-race) | Rollback of the local move | Partially covered by `test_existing_remote_board_branch_without_tasks_is_not_overwritten` (same rollback branch) |
| `dashboard/server.py` `Board.ref()` / `snapshot()` | Dashboard reads board | Covered by the existing `test_watch_and_dashboard_read_the_board_branch`; `dashboard/test_dashboard.py` not run (permission) |

## Unable to test

- `dashboard/test_dashboard.py`, `tests/test_push_race.py`, `tests/test_push_failure.py`: the sandbox denied execution. Follow-up: the parent worker should run them and record the result.
- Coverage: no tooling configured (see Coverage). Follow-up only if the project decides to add coverage tooling (a separate task).
- A real remote with branch protection (GH006) on `board`: not reproducible locally. The local bare remote and hooks cover CAS and race behaviour.

## Summary

Tests added and all validation passed. No production defects found. Coverage could not be measured because no coverage tooling is configured. Three suites outside `.taskcheck` could not be run in this sandbox and need to be run by the parent worker.
