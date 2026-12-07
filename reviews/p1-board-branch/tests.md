# Test Report

Date: 2026-12-07

Task: p1-board-branch (Board on its own branch)

Scope: the task's code vs main, `git diff origin/main...HEAD -- tasks.py agents.py board.py dashboard tests/test_board_branch.py` (plus the one-line `.taskcheck` test-list change). The parent supplied the base: `git merge-base HEAD origin/main` = 902fe9d44405618023b50f3e427af8322fd0aa4d. HEAD is 770180b25e3d2e3618b8d819ae8d9ba6d8c62f95, branch `main`. Task commits: ee80f38, 0d96bf8, 7e3b165, cb6ac1e, e87844b, 7c1d620, eb0a4f3. Merges of origin/main are 3085a96, 88b26cb and 770180b. Production files in scope: `tasks.py`, `agents.py`, `board.py`, `dashboard/server.py`, `dashboard/taskedit.py`. Excluded: `tasks/p1-board-docs.md` (board data from another task), `reviews/` (reports) and `.taskcheck` (configuration only). This report replaces the stale one, which described 2d2b81d, before the round-3 fixes and before main was merged in.

Requirements:
- Acceptance criteria and recorded assumptions in `tasks/p1-board-branch.md`
- AGENTS.md (task protocol, quality gate, Evidence)
- The parent worker's instructions: re-run the focused tests and `.taskcheck` on the merged HEAD, and fill test gaps for the criteria
- No `SPEC.md`, `docs/ARCHITECTURE.md` or `docs/QUALITY.md` in this repo

## Test files changed

- `tests/test_board_branch.py` (uncommitted, +60 lines)

## Tests added or updated

Count: 2 new tests in a new class `MainCommandsOnBoard`. The file now has 49 tests. No existing test was changed, weakened or skipped.

Why: merging origin/main brought new board-writing commands that the suite never ran on a migrated board. They are `extend`, `confirm`/`reject` (assumption review), and `done` of a chore, which sends code to `extras` and only the status to the board. AC1 says *all* writes go to `board`, and AC2 says code and status are split.

- `MainCommandsOnBoard.test_extend_confirm_and_reject_write_to_board_only` covers AC1 for main's new write commands:
  - `extend` lands `extended: agent-1` and its note on `origin/board`.
  - A second `extend` is refused, judged on the board's state.
  - A human's `confirm a 1` and `reject a 2 --note ...` mark the assumption lines on `board`, and `assumptions --pull` then lists 0 to review.
  - The board log has the three commits in order.
  - main does not move, and no `tasks/` appears on main or in the clone.
- `MainCommandsOnBoard.test_done_of_a_chore_puts_code_on_extras_and_status_on_board` covers AC1, AC2 and AC4-style unchanged behaviour on a migrated board:
  - `new --chore` goes to `board`.
  - After `claim --force` and `done --skip-check`, the chore's code is on `extras` as `chore: c: Chore C`, with no `tasks/` there.
  - The status `done` with "merged into extras as" is on `board`, and main is unchanged.
  - The clone is reset to main, and `status` reports "extras: 1 chore(s) ahead of main".

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: all reads from origin/board; all writes are plumbing commits pushed to `board` without force, CAS and LOST RACE kept | `Migration.test_round_trip_claim_verify_done_on_migrated_board`, `Migration.test_new_freeze_heartbeat_release_and_dashboard_edit_write_to_board`, `Migration.test_board_writes_leave_the_agents_branch_index_and_working_tree_alone`, `Migration.test_new_whose_push_keeps_failing_is_a_push_failure_not_a_lost_race`, `Migration.test_new_that_loses_every_race_is_busy_not_a_push_failure`, `ConcurrentClaims.*` (3), `GiveBackOnBoard.*` (7), `StaleClone.*` (4), `NoRemote.test_local_board_branch_round_trip`, new `MainCommandsOnBoard.test_extend_confirm_and_reject_write_to_board_only` | `sh .taskcheck` | Pass |
| AC2: `done` merges and pushes code to main as today; only the status change goes to `board` | `DoneOnBoard.*` (9), `QualityGateOnBoard.*` (4), round trip, new `MainCommandsOnBoard.test_done_of_a_chore_puts_code_on_extras_and_status_on_board` | `sh .taskcheck` | Pass |
| AC3: `board init` moves tasks/ in one commit on each side; runner, board.py and dashboard read `board` | `Migration.test_init_moves_tasks_in_one_commit_on_each_side`, `Migration.test_watch_and_dashboard_read_the_board_branch`, `Migration.test_dashboard_save_task_says_where_the_edit_goes`, `InitRefusals.*` (5), `NoRemote.*` (2), `RunnerDetection.*` (2), `GiveBackOnBoard.test_graph_and_status_read_the_board_branch`, `StaleClone.test_watch_in_a_clone_that_has_not_fetched_the_migration`, `StaleClone.test_dashboard_in_a_clone_that_has_not_fetched_the_migration` | `sh .taskcheck` | Pass |
| AC4: unmigrated projects keep working unchanged, detected automatically | `Unmigrated.*` (3), `RunnerDetection.*` (False before migration and for a stray branch). Every other suite in `.taskcheck` (skip_touches, sync_merge, assumptions, done_gate, wip_backup, quality_gate, overbudget, chores, extras, chore_runner, publish.sh) runs on an unmigrated board against the merged code | `sh .taskcheck` | Pass |
| AC5: tests for concurrent claims on `board` (one wins), a migration round trip, an unmigrated project | `ConcurrentClaims.test_concurrent_claims_on_board_one_wins`, `ConcurrentClaims.test_claim_that_loses_the_push_race_is_rejudged_on_the_winners_state`, `Migration.test_round_trip_claim_verify_done_on_migrated_board`, `Unmigrated.test_board_stays_on_main_and_works_as_before` | `sh .taskcheck` | Pass |
| Regression suites outside `.taskcheck` that touch changed code (`pushed()` with a list of bases, `update()`, `dashboard/server.py`) | `tests/test_push_race.py`, `tests/test_push_failure.py`, `dashboard/test_dashboard.py` | `python3 -I` on each file | Not run: the sandbox denies direct `python3`/`sh -c` invocations (only `sh .taskcheck` is permitted) |

## Focused test execution

Command:

`sh .taskcheck` (run from the repo root). Its first step is `python3 -I tests/test_board_branch.py`, and it prints `FAIL` with the file name plus the output tail on any failure. A direct `python3 -I tests/test_board_branch.py` was denied by this sandbox's permission system, so no per-test count output could be captured. The count of 49 is from the source.

Result:

Pass. I ran `.taskcheck` twice on HEAD 770180b:
1. Before my edits, on the committed test file from eb0a4f3 (47 tests). Exit 0, no output.
2. After adding the 2 new tests, from 2026-12-07T20:40:55Z to 20:44:54Z (about 4 min). Exit 0, `TASKCHECK_PASS`.

## Full test execution

Command:

`sh .taskcheck`. It runs tests/test_board_branch.py, test_skip_touches, test_sync_merge, test_assumptions, test_done_gate, test_wip_backup, test_quality_gate, test_overbudget, test_chores, test_extras, test_chore_runner and tests/test_publish.sh.

Result:

Pass, the same two runs as above. Merging origin/main (3085a96, 770180b) broke nothing that `.taskcheck` covers.

Not run: `tests/test_push_race.py`, `tests/test_push_failure.py` and `dashboard/test_dashboard.py`. They are not in `.taskcheck`, and direct invocation is denied here. The parent worker should run them and record the results.

## .taskcheck

Result:

Pass (exit 0, about 4 min). That is above the 2 min warning threshold in AGENTS.md but well under the 15 min timeout.

## Bugs found

None. Both new tests passed against the unmodified production code at 770180b.

## Coverage

Status: unavailable. The project has no coverage tooling configured: no coverage config, and no coverage command in `.taskcheck`. The suites are stdlib `unittest` scripts that run `tasks.py` in subprocesses, so measuring them would also need coverage.py's subprocess support (`COVERAGE_PROCESS_START`/sitecustomize), which is a configuration change outside a test-writer's authority. The sandbox also denied `python3 -m coverage --version` and `python3 -I -c "import coverage"`, so I could not check whether coverage.py is installed.

Metric: whole-file coverage of task-changed production files: not measured.
Changed-line coverage: not measured (no tool).

Evidence:
- Task, base, HEAD and file-scope source: task p1-board-branch, immutable base 902fe9d44405618023b50f3e427af8322fd0aa4d, measured HEAD 770180b25e3d2e3618b8d819ae8d9ba6d8c62f95. The task-owned commits and diff command came from the parent and were checked against the task's `touches` and `git log --no-merges 902fe9d..HEAD`.
- Source/test snapshot (sha256): HEAD 770180b plus uncommitted `tests/test_board_branch.py` 776f8b8570ffa0627d81cbc7382ce6151a57de7c9963ec030471c76ca6ae7878. Production files are unmodified at HEAD:
  - tasks.py 11d29161eac218c681fc32b80dbae1022069cb6ba184abcaf7194ad5334e11d2
  - agents.py e38306e662328e9273cf803cfbe3e31e789f816e84aa1610aad8c453e9dfb5fa
  - board.py d96e299ee33bd8d3d4d96c9dc1d5ff9dc9d2013ad988decf52b8f4122f0f3279
  - dashboard/server.py 88acd760136f920dd37d44d6729abaa6e2947ce2c58f6932563ba500f8e277a0
  - dashboard/taskedit.py 19615bfdc673f7d1ba61297c5c9c797cc7bd1846275dd88acf6071719ab067a3
  - .taskcheck b6f3376412f30c4e45df82b978ca06d554fc125fca9693656305aa5757e650c5
- Included files: `tasks.py`, `agents.py`, `board.py`, `dashboard/server.py` and `dashboard/taskedit.py`, all unmeasured. Excluded: `.taskcheck` (configuration), `tasks/p1-board-docs.md` (another task's board data) and `reviews/` (reports). No renamed or deleted files.
- Provider/version, command, working directory, test selection: none (no provider configured or reachable).
- Run times and exit status: N/A for coverage.
- Generated report paths and hashes: none.
- Freshness: N/A. No coverage output exists, so none was reused. The final test run used the snapshot above, and nothing was edited after it except this report.
- Final run after the latest test additions: yes for the tests (`sh .taskcheck` after the 2 new tests). Coverage: N/A.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |
| `agents.py` | N/A (not measured) | N/A | N/A | N/A |
| `board.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/server.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/taskedit.py` | N/A (not measured) | N/A | N/A | N/A |

There is no instrumented data. These are the significant gaps found by reading the changed code:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `cmd_board`: mktree or `board_c:tasks` verification failure ("nothing changed") | Windows text-mode pipe (`tasks\r`) | Not testable on Linux; no Windows here |
| `tasks.py` `cmd_board`: "REFUSED: this branch has no upstream" (remotes exist, no upstream) | Init refuses instead of making a local-only board | Not tested. This guard runs before anything changes, so the risk is low |
| `tasks.py` `publish_board`: no-remote `update-ref` CAS failure | Two local processes racing on a local `board` | Not tested: it needs two processes racing inside one clone. The success path is covered by `NoRemote` |
| `tasks.py` `extras_summary` / `done_chore` on a migrated board | Main's chore flow after the merge | Now covered by the new `test_done_of_a_chore_puts_code_on_extras_and_status_on_board` |
| `tasks.py` `cmd_extend`, `cmd_review_assumption` on a migrated board | AC1 for main's new write commands | Now covered by the new `test_extend_confirm_and_reject_write_to_board_only` |
| `tasks.py` `pushed()` with a list of bases, used by unmigrated callers | Regression in the unmigrated push-race paths | Covered indirectly by the `.taskcheck` suites. `test_push_race.py` and `test_push_failure.py` were not run (sandbox) |
| `agents.py` `on_board_branch` hard-codes `origin` while `tasks.board_loc` uses the upstream's remote | Runner detection with a non-`origin` remote | Not a defect today: agents always clone from `origin` (`cmd_start`). Left as an observation |

## Unable to test

- `tests/test_push_race.py`, `tests/test_push_failure.py` and `dashboard/test_dashboard.py` were not run: direct `python3` is denied in this sandbox, and they are not in `.taskcheck`. Follow-up: the parent worker runs them and records the results.
- Per-test output (`-v` counts) for `tests/test_board_branch.py`: only `sh .taskcheck` is permitted, and it is silent on success.
- Windows behaviour of `board init`: no Windows here.
- A real remote with branch protection (GH006) on `board`/main cannot be reproduced locally. Bare-remote hooks cover the CAS, race, refusal and atomicity behaviour.
- Coverage: no tooling configured (see Coverage). Follow-up only if the project decides to add coverage tooling, as a separate task.

## Summary

Tests added and all validation passed. `.taskcheck` passes on the merged HEAD 770180b, both before and after the 2 new tests. They cover main's newer board writes (extend, confirm/reject, chore done to extras) on a migrated board. No production defects were found. Coverage could not be measured because no coverage tooling is configured or reachable. Three suites outside `.taskcheck` still need to be run by the parent worker.
