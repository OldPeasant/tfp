# Test Report

Date: 2026-12-07

Task: chore-taskfiles - done on a chore: task-file changes in the chore's commits go to main, not only extras

Scope: `git diff 7956425c5c1466edf2779d64e1ef04ee6f2e5036..820ce47` (task commit 820ce47; HEAD 23f9e1d7e00fdd31cd086fb3f8d9f92299abe0a2 has identical `tasks.py` and `tests/` content, `git diff 820ce47 HEAD -- tasks.py tests/` is empty). Production change: `publish_chore_board()` and its call in `done_chore()` in `tasks.py`. Plus uncommitted test additions in `tests/test_extras.py`.

Requirements:
- tasks/chore-taskfiles.md acceptance criteria and recorded assumption (task files are published to main before extras is built)
- AGENTS.md (step 7, Chores, Evidence)
- Existing conventions in tests/test_extras.py (bare local remote in a temp dir, `tasks.py` run as a subprocess)

## Test files changed

- `tests/test_extras.py`

## Tests added or updated

Count: 6 added (plus one helper `chore_merge_changes`, one helper `install_main_hook`). The pre-existing task test `test_task_files_committed_by_a_chore_go_to_main_not_only_extras` was left unchanged.

- `test_a_hand_edited_task_file_goes_to_main_and_later_main_edits_merge_into_extras` - chore hand-edits an existing task file (`tasks/req.md`); it is published to main as a `board: task files from chore c1` commit, the chore merge on extras contains only code, and a later main edit of the same file merges cleanly into extras on the next chore (both edits present on extras).
- `test_a_task_file_deleted_by_a_chore_is_deleted_on_main` - a chore commits `git rm tasks/obsolete.md`; the file is removed on main and extras, other task files remain, the chore merge contains only code.
- `test_a_chore_without_task_file_changes_publishes_no_board_commit` - no `publishing` output and no extra board commit when the chore changes no task files.
- `test_a_chore_whose_only_commits_are_task_files_merges_no_code_into_extras` - the task file is published, the chore then has no code commits, so no `chore: c1:` merge is made; extras is built from the main that already holds the new task file.
- `test_remote_refusing_the_task_file_push_fails_without_touching_extras` - a pre-receive hook refuses the board push: `PUSH FAILED ... could not be published`, main unchanged, no extras, c1 still in_progress, the clone keeps the chore's commits and is clean.
- `test_lost_race_publishing_task_files_is_retried_on_top_of_the_winner` - a pre-receive hook lets another clone push to main during the first publish attempt and rejects ours: `done` prints the lost-race message, retries, and succeeds; the winner's commit is on main, the task file is published exactly once, main has no chore code, the chore merge contains only code.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: `done` on a chore publishes the chore's `tasks/` changes to main as board changes, so they merge cleanly into extras afterwards | `test_task_files_committed_by_a_chore_go_to_main_not_only_extras` (existing), `test_a_hand_edited_task_file_goes_to_main_and_later_main_edits_merge_into_extras`, `test_a_task_file_deleted_by_a_chore_is_deleted_on_main`, `test_a_chore_without_task_file_changes_publishes_no_board_commit`, `test_a_chore_whose_only_commits_are_task_files_merges_no_code_into_extras` | `sh .taskcheck` | Pass |
| AC1 error paths: refused push / lost race while publishing task files | `test_remote_refusing_the_task_file_push_fails_without_touching_extras`, `test_lost_race_publishing_task_files_is_retried_on_top_of_the_winner` | `sh .taskcheck` | Pass |
| AC2: chore commits `tasks.py new` output -> new task on main; one `chore: <id>:` merge on extras; main keeps none of the chore's code | `test_task_files_committed_by_a_chore_go_to_main_not_only_extras` (existing) | `sh .taskcheck` | Pass |
| Regression: other done/extras behaviour unchanged | all other tests in `tests/test_extras.py` and the other suites run by `.taskcheck` | `sh .taskcheck` | Pass |

## Focused test execution

Command:

`cd /home/eric/work/tfp-agents/agent-2 && sh .taskcheck` (running `python3 -I tests/test_extras.py` directly needed approval in this sandbox, so the suite was run through `.taskcheck`, which runs `tests/test_extras.py` among the others and fails on any test failure.)

To confirm the new tests are collected and run to the end (`.taskcheck` hides passing output), a temporary `self.fail("PROBE...")` was appended to the last new test and `.taskcheck` re-run: it reported `Ran 30 tests`, exactly that probe failing at its last line and all other tests passing. The probe was then removed (`grep -c PROBE tests/test_extras.py` -> 0).

Result:

Pass

## Full test execution

Command:

`cd /home/eric/work/tfp-agents/agent-2 && sh .taskcheck` (all suites: test_skip_touches, test_sync_merge, test_assumptions, test_done_gate, test_wip_backup, test_quality_gate, test_overbudget, test_chores, test_extras, test_chore_runner, test_publish.sh)

Result:

Pass (exit 0; final run 2026-12-07T20:47:28Z - 20:50:40Z, after the probe was removed)

## .taskcheck

Result:

Pass

## Bugs found

None. All new tests passed against the production code at 820ce47 / HEAD 23f9e1d.

## Coverage

Status: unavailable - the project has no coverage tooling configured (no coverage command in `.taskcheck`, no coverage configuration); installing one is outside the test-writer's authority.

Metric: whole-file coverage of task-changed production files - not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-taskfiles; base 7956425c5c1466edf2779d64e1ef04ee6f2e5036; task commit 820ce47 (given by the parent worker); HEAD 23f9e1d7e00fdd31cd086fb3f8d9f92299abe0a2 with identical `tasks.py`/`tests/`.
- Source/test snapshot identifier (including uncommitted inputs): sha256 `tasks.py` 843bded762e75c808db6bfc3972092c7340bba93eca8f2043648ab413321b362; sha256 `tests/test_extras.py` (uncommitted, with the new tests) 979155ecb86dec2a9bf57a669e5e6902f047d7a39e8f074165acc5a8af2a6f7c.
- Exact included files; renamed/deleted/excluded files and reasons: in scope `tasks.py` (production); `tests/test_extras.py` is a test file. No renames or deletions.
- Provider/version, command, working directory, and test selection: none (no coverage provider).
- Run start/completion time and exit status: N/A for coverage; test run 20:47:28Z-20:50:40Z, exit 0.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A (no coverage output).
- Final run after latest test additions and production fixes: yes for tests; no production fixes were made.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |

Manual branch review of the changed code (not a measured metric):

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `publish_chore_board`: no task files changed (early `return True`) | no needless board commit | `test_a_chore_without_task_file_changes_publishes_no_board_commit` |
| `tasks.py` `publish_chore_board`: added / modified / deleted task files | AC1 | existing test, `test_a_hand_edited_...`, `test_a_task_file_deleted_...` |
| `tasks.py` `done_chore`: publish returns False and `refused()` | refused push stops without touching extras | `test_remote_refusing_the_task_file_push_fails_without_touching_extras` |
| `tasks.py` `done_chore`: publish returns False, lost race, `continue` | retry on top of the winner | `test_lost_race_publishing_task_files_is_retried_on_top_of_the_winner` |
| `tasks.py` `done_chore`: five lost publish races in a row (loop exhausted -> `BUSY`) | ends with BUSY, not done | Not tested: shared with the existing extras-race exit path; injecting five consecutive races adds little. Low risk. |

## Unable to test

- Line/branch coverage numbers: no coverage tooling in the project (see Coverage). No follow-up needed unless the project adds tooling.
- Five consecutive lost races on the task-file publish (the `BUSY` exit): not tested, see table above; low priority.

## Summary

Tests added and all validation passed. No production defects found. Coverage could not be measured because the project has no coverage tooling.
