# Test Report

Date: 2026-12-07

Task: chore-taskfiles - done on a chore: task-file changes in the chore's commits go to main, not only extras

Scope: `git diff b58cab1a1b8f4536ab9bc7f644d7e0f81fad4c3e..b3413657dfb841e682bba3a7116d03f2b78e953a -- tasks.py tests/` (task commits 68fccd5, ad4a92f, ce442e7, b341365, given by the parent worker). Production change: `publish_chore_board()` and its call and retry handling in `done_chore()` in `tasks.py`. Re-run on the final code after the CR-1 fix (ce442e7) and the new tests (b341365); the previous report described an earlier revision on an older base (7956425) and is replaced by this one. Working tree clean at measurement (no uncommitted inputs).

Requirements:
- tasks/chore-taskfiles.md acceptance criteria and recorded assumption (task files published to main before extras is built)
- AGENTS.md (step 7, Chores, Evidence)
- Pre-existing behaviour protected by tests already in the base commit, notably tests/test_board_branch.py (migrated board, D12)

## Test files changed

None in this run. No tests were added or edited: the important gap found is already covered by a pre-existing test in the base commit (see Bugs found), and the focused suite could not be run directly in this sandbox (see below).

## Tests added or updated

Count: 0

Tests from the task commits that were reviewed: in tests/test_extras.py, `test_task_files_committed_by_a_chore_go_to_main_not_only_extras`, `test_a_hand_edited_task_file_goes_to_main_and_later_main_edits_merge_into_extras`, `test_a_task_file_deleted_by_a_chore_is_deleted_on_main`, `test_a_chore_without_task_file_changes_publishes_no_board_commit`, `test_a_chore_whose_only_commits_are_task_files_merges_no_code_into_extras`, `test_remote_refusing_the_task_file_push_fails_without_touching_extras`, `test_lost_race_publishing_task_files_is_retried_on_top_of_the_winner`, `test_transient_failure_publishing_task_files_is_reported_by_its_cause_and_retried`, `test_persistent_non_race_failure_publishing_task_files_names_main_and_leaves_extras_alone`, `test_publishing_task_files_losing_every_race_is_busy_on_main`. By reading, they cover every branch of the changed code (no change / add / modify / delete; refused; lost race once and 5 times; non-race failure once and 5 times) on an unmigrated board. None covers a chore on a migrated board; that case is covered by the pre-existing tests/test_board_branch.py test, which fails.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: `done` on a chore publishes the chore's `tasks/` changes to main as board changes, merging cleanly into extras afterwards | the tests/test_extras.py tests listed above | `python3 -I tests/test_extras.py` | Not run: this sandbox requires approval for direct `python3` invocations; `.taskcheck` stopped at the earlier failing suite before reaching test_extras.py |
| AC1 error paths (refused, lost race, transient/persistent non-race failure; CR-1) | `test_remote_refusing_...`, `test_lost_race_...`, `test_transient_failure_...`, `test_persistent_non_race_failure_...`, `test_publishing_task_files_losing_every_race_...` | `python3 -I tests/test_extras.py` | Not run: same reason |
| AC2: chore commits `tasks.py new` output -> new task on main; one `chore: <id>:` merge on extras; no chore code on main | `test_task_files_committed_by_a_chore_go_to_main_not_only_extras` | `python3 -I tests/test_extras.py` | Not run: same reason |
| Regression: `done` on a chore on a migrated board (code to extras, status to board, main untouched) | `test_done_of_a_chore_puts_code_on_extras_and_status_on_board` (tests/test_board_branch.py, pre-existing in base b58cab1) | `sh .taskcheck` | Fail (TW-1) |

## Focused test execution

Command:

`cd /home/eric/work/tfp-agents/agent-2 && python3 -I tests/test_extras.py`

Result:

Not run: the sandbox refused the direct invocation ("This command requires approval"), also with an absolute path. The parent worker should run it.

## Full test execution

Command:

`cd /home/eric/work/tfp-agents/agent-2 && sh .taskcheck` (started 2026-12-07T21:05Z)

Result:

Fail. The first suite, tests/test_board_branch.py, failed: `Ran 49 tests in 44.557s, FAILED (failures=1)`, the failure being `test_done_of_a_chore_puts_code_on_extras_and_status_on_board` (TW-1). `.taskcheck` exits at the first failing suite, so the remaining suites (test_skip_touches, test_sync_merge, test_assumptions, test_done_gate, test_wip_backup, test_quality_gate, test_overbudget, test_chores, test_extras, test_chore_runner, test_publish.sh) were not run.

## .taskcheck

Result:

Fail (TW-1)

## Bugs found

### `done` on a chore crashes on a migrated board (ValueError in publish_chore_board)

Finding ID:

`TW-1`

Test:

`tests/test_board_branch.py` `test_done_of_a_chore_puts_code_on_extras_and_status_on_board` (pre-existing in base b58cab1, passes there; fails at HEAD b341365)

Production source:

`tasks.py:1432` (`publish_chore_board`), called from `tasks.py:1455` (`done_chore`)

Requirement:

AC1 must not break existing chore `done` behaviour; on a migrated board (D12) a chore's code goes to `extras` and its status to `board`, main unchanged (pre-existing tested behaviour).

Expected behavior:

`tasks.py done c --skip-check` on a migrated board exits 0, prints `DONE c (on extras, not main)`, extras gets `chore: c: Chore C`, board gets `done: c by agent-1`, main unchanged.

Actual behavior:

Traceback, exit 1, nothing done:

```
File "tasks.py", line 1432, in publish_chore_board
    files = git("diff", "--name-only", "--no-renames", up, "HEAD", "--", DIR.relative_to(ROOT).as_posix())
ValueError: '/tmp/tfp-board-30scokmy/tasks' is not in the subpath of '/tmp/tfp-board-test-1xtftgdv/ag'
```

Cause: `load()` (called via `owned_by_me(load()[a.id])` just before) rebinds the global `DIR` to this process's temporary board copy (`board_files()`) on a migrated board, so `DIR` is no longer under `ROOT`. The code-tree path is `ROOT / "tasks"` (i.e. the literal `tasks`), not `DIR`. On a migrated board the code branch has no `tasks/` at all (and `stray_tasks()` refuses code that adds one), so publishing chore task files to main does not apply there; publishing through `publish()` would also route to `publish_board()`, which expects paths in the board copy. The fixer should decide between skipping `publish_chore_board` when `board_loc()` is set and diffing the literal `tasks` path; either way the migrated-board test must pass again. Note the previous test report's `.taskcheck` run predates the rebase onto a base containing tests/test_board_branch.py, which is why this was not seen before.

Severity:

High (every chore `done` on a migrated board fails; `.taskcheck` fails, so `tasks.py done` for this task cannot pass)

Fix required:

`Yes — production code must be fixed by the parent worker / fixer.`

## Coverage

Status: unavailable - the project has no coverage tooling configured (no coverage command in `.taskcheck`, no coverage configuration); installing one is outside the test-writer's authority. In addition, the test run failed (TW-1), which blocks a passing validation result regardless.

Metric: whole-file coverage of task-changed production files - not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-taskfiles; base b58cab1a1b8f4536ab9bc7f644d7e0f81fad4c3e; HEAD b3413657dfb841e682bba3a7116d03f2b78e953a; task commits 68fccd5, ad4a92f, ce442e7, b341365 (given by the parent worker, matches `git log b58cab1..HEAD`).
- Source/test snapshot identifier (including uncommitted inputs): working tree clean; sha256 `tasks.py` 9886c15505d2aa06cc446de12d90977fada8f26b5a1ca112213b59bfa95537ed; sha256 `tests/test_extras.py` 2ee701c6e5af1900ba200a95c9e10e742dfc99e4404c322b8175f49dcf571fd5.
- Exact included files; renamed/deleted/excluded files and reasons: in scope `tasks.py` (production). Excluded: `tests/test_extras.py` (test), `reviews/chore-taskfiles/*` (reports). No renames or deletions.
- Provider/version, command, working directory, and test selection: none (no coverage provider).
- Run start/completion time and exit status: N/A for coverage; `.taskcheck` started 2026-12-07T21:05Z, exit 1.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A (no coverage output); no files changed during the run.
- Final run after latest test additions and production fixes: yes for the code at b341365; a fresh run is needed after TW-1 is fixed.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |

Manual branch review of the changed code (not a measured metric):

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py:1432` `publish_chore_board` on a migrated board (`DIR` outside `ROOT`) | chore done on a migrated board | covered by pre-existing `test_done_of_a_chore_puts_code_on_extras_and_status_on_board`, fails: TW-1 |
| `tasks.py` `publish_chore_board`: no / added / modified / deleted task files | AC1 | tests in tests/test_extras.py (listed above); not run here |
| `tasks.py` `done_chore`: refused / lost race / non-race failure (with `RETRY_PAUSE`) / 5 failures -> PUSH FAILED or BUSY naming `main` | CR-1 error reporting | tests in tests/test_extras.py (listed above); not run here |
| `tasks.py` `done_chore`: `failed` variable when the 5th attempt fails on extras after earlier main failures | final message names the right branch | not tested; by reading, `failed = EXTRAS` is set before every extras attempt, so it is correct. Low risk. |

## Unable to test

- `python3 -I tests/test_extras.py` and the suites after test_board_branch.py in `.taskcheck`: direct `python3` invocation needs approval in this sandbox and `.taskcheck` stops at the first failing suite. Follow-up: the parent worker runs them after TW-1 is fixed.
- Line/branch coverage numbers: no coverage tooling in the project.

## Summary

Production defects were discovered and must be passed to the `fixer` before task completion: TW-1, `done` on a chore crashes on a migrated board (pre-existing test tests/test_board_branch.py `test_done_of_a_chore_puts_code_on_extras_and_status_on_board` fails), so `.taskcheck` fails. No tests were added or changed in this run.
