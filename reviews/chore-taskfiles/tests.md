# Test Report

Date: 2026-12-07

Task: chore-taskfiles - done on a chore: task-file changes in the chore's commits go to main, not only extras

Scope: `git diff b58cab1a1b8f4536ab9bc7f644d7e0f81fad4c3e..2196060560f6e9f78bb97770396358758ff1fa67 -- tasks.py tests/` (task commits 68fccd5, ad4a92f, ce442e7, b341365, 2196060, given by the parent worker and matching `git log b58cab1..HEAD`). Production change: `publish_chore_board()` and its call and retry handling in `done_chore()` in `tasks.py`. This run covers the final code after the TW-1 fix (2196060); it replaces the previous report, which described b341365 and found TW-1. Working tree clean (no uncommitted inputs).

Requirements:
- tasks/chore-taskfiles.md acceptance criteria and recorded assumption (task files published to main before extras is built)
- AGENTS.md (step 7, Chores, Evidence)
- Pre-existing behaviour protected by tests in the base commit, notably tests/test_board_branch.py (migrated board)

## Test files changed

None. No tests were added or edited in this run.

## Tests added or updated

Count: 0

Considered: a test in tests/test_board_branch.py asserting that on a migrated board a chore's `done` publishes nothing to main (no `board: task files from chore` commit). Not added because the pre-existing `test_done_of_a_chore_puts_code_on_extras_and_status_on_board` already asserts `remote rev-parse main` is unchanged after `done` (line 1061), and that main has neither `test_c.txt` nor `tasks/c.md`. A board commit on main would change main's revision and fail that assertion. A second test would only repeat it. That test's chore commits no task files, but on a migrated board it cannot: `new` writes to the board branch and `stray_tasks()` refuses code that adds `tasks/`.

Task tests reviewed (tests/test_extras.py, from the task commits): `test_task_files_committed_by_a_chore_go_to_main_not_only_extras`, `test_a_hand_edited_task_file_goes_to_main_and_later_main_edits_merge_into_extras`, `test_a_task_file_deleted_by_a_chore_is_deleted_on_main`, `test_a_chore_without_task_file_changes_publishes_no_board_commit`, `test_a_chore_whose_only_commits_are_task_files_merges_no_code_into_extras`, `test_remote_refusing_the_task_file_push_fails_without_touching_extras`, `test_lost_race_publishing_task_files_is_retried_on_top_of_the_winner`, `test_transient_failure_publishing_task_files_is_reported_by_its_cause_and_retried`, `test_persistent_non_race_failure_publishing_task_files_names_main_and_leaves_extras_alone`, `test_publishing_task_files_losing_every_race_is_busy_on_main`.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: `done` on a chore publishes the chore's `tasks/` changes to main as board changes, merging cleanly into extras afterwards | tests/test_extras.py tests listed above | `sh .taskcheck` | Not run: this agent was denied permission to run `sh .taskcheck` (and the earlier report found direct `python3` invocations blocked). The parent worker must run it. |
| AC1 error paths (refused, lost race, transient/persistent non-race failure; CR-1) | `test_remote_refusing_...`, `test_lost_race_...`, `test_transient_failure_...`, `test_persistent_non_race_failure_...`, `test_publishing_task_files_losing_every_race_...` | `sh .taskcheck` | Not run: same reason |
| AC2: chore commits `tasks.py new` output -> new task on main; one `chore: <id>:` merge on extras; no chore code on main | `test_task_files_committed_by_a_chore_go_to_main_not_only_extras` | `sh .taskcheck` | Not run: same reason |
| Regression TW-1: chore `done` on a migrated board (code to extras, status to board, main untouched, nothing published to main) | `test_done_of_a_chore_puts_code_on_extras_and_status_on_board` (tests/test_board_branch.py, pre-existing) | `sh .taskcheck` | Not run: same reason. It failed at b341365; the fix in 2196060 returns early from `publish_chore_board` when `board_loc()` is set, which by reading removes the crash. |

## Focused test execution

Command:

`cd /home/eric/work/tfp-agents/agent-2 && sh .taskcheck`

Result:

Not run: the Bash tool denied permission for the command (twice, also as a single plain invocation). Read-only `git` commands were allowed. No result is claimed.

## Full test execution

Command:

`cd /home/eric/work/tfp-agents/agent-2 && sh .taskcheck`

Result:

Not run (same denial).

## .taskcheck

Result:

Not run: permission denied in this agent's environment. The parent worker must run it on HEAD 2196060 before recording evidence.

## Bugs found

None new. TW-1 (from the previous run: `done` on a chore crashed on a migrated board with `ValueError` in `publish_chore_board`, because `DIR` is rebound to the temporary board copy outside `ROOT`) was fixed in 2196060. `publish_chore_board` now returns True when `board_loc()` is set, and it diffs the literal `tasks` path instead of `DIR.relative_to(ROOT)`. Reviewed by reading `tasks.py:1426-1440`: the early return happens before any `DIR`-relative computation, and on an unmigrated board `"tasks"` equals the former `DIR.relative_to(ROOT)`. The fix still has to be confirmed by running the test (see above).

## Coverage

Status: unavailable. The project has no coverage tooling configured (no coverage command in `.taskcheck`, no coverage configuration), and installing one is outside the test-writer's authority. The tests were also not run in this session (permission denied).

Metric: whole-file coverage of task-changed production files - not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-taskfiles; base b58cab1a1b8f4536ab9bc7f644d7e0f81fad4c3e; HEAD 2196060560f6e9f78bb97770396358758ff1fa67; task commits 68fccd5, ad4a92f, ce442e7, b341365, 2196060 (given by the parent, matches `git log b58cab1..HEAD`).
- Source/test snapshot identifier (including uncommitted inputs): working tree clean; git blobs at HEAD: `tasks.py` d3414a3a0ca6211b3c56eed98363aee7513d092b, `tests/test_extras.py` e4cd33e04343fc268dfde2060abd33939de83a68, `tests/test_board_branch.py` 692ae85c345afedb43751f5a983495fadfb4ceea.
- Exact included files; renamed/deleted/excluded files and reasons: in scope `tasks.py` (production). Excluded: `tests/test_extras.py` (test), `reviews/chore-taskfiles/*` (reports). No renames or deletions.
- Provider/version, command, working directory, and test selection: none (no coverage provider).
- Run start/completion time and exit status: N/A. No test command could be executed.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A (no output).
- Final run after latest test additions and production fixes: no. Running tests was denied; the parent must run `.taskcheck` on 2196060.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |

Manual branch review of the changed code (not a measured metric):

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py:1433-1434` `board_loc()` early return (migrated board) | chore done on a migrated board must not crash or publish to main (TW-1) | covered by pre-existing `test_done_of_a_chore_puts_code_on_extras_and_status_on_board` (asserts main unchanged); not run here |
| `tasks.py:1435-1440` no / added / modified / deleted task files | AC1 | tests in tests/test_extras.py (listed above); not run here |
| `tasks.py:1458-1468` refused / lost race / non-race failure / 5 failures naming `main` | CR-1 error reporting | tests in tests/test_extras.py (listed above); not run here |
| `tasks.py` `done_chore`: `failed` when the 5th attempt fails on extras after earlier main failures | final message names the right branch | not tested; by reading, `failed = EXTRAS` is set before every extras attempt. Low risk. |

## Unable to test

- All test execution (`sh .taskcheck`): permission was denied to this agent. Follow-up: the parent worker runs `sh .taskcheck` on HEAD 2196060 and records the result. This confirms both the TW-1 fix and the AC tests.
- Line/branch coverage numbers: the project has no coverage tooling.

## Summary

Testing is blocked by missing infrastructure: no tests could be run here because permission to run `sh .taskcheck` was denied. No new tests were needed. The existing migrated-board test already asserts that main is unchanged, which covers "nothing published to main". By reading, TW-1 is fixed in 2196060. No new production defects were found. The task cannot be signed off on this report until the parent runs `sh .taskcheck` on 2196060 and sees it pass.
