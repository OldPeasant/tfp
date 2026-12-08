# Test Report

Date: 2026-12-08

Task: board-edit-hint-tmp - BOARD_EDIT hint: use /tmp file and taskedit --create wording (chore)

Scope: task commit c31fcc4 on base 657d05a0632fc60624138ac3d5330a1c03895b1d (`git diff 657d05a..c31fcc4`),
supplied by the parent worker. Changed files: `tasks.py` (BOARD_EDIT constant), `tests/test_board_branch.py`.
Test added by this report is uncommitted in the working tree.

Requirements:
- Task acceptance criteria (`python tasks.py show board-edit-hint-tmp`)
- Parent instructions (keep scope tiny; check the stray_tasks() refusal path)
- AGENTS.md (chores are behaviour-preserving)

## Test files changed

- `tests/test_board_branch.py`

## Tests added or updated

Count: 1

BOARD_EDIT is printed in two places in `tasks.py`: the drop/give-back hint (around line 2027, already asserted by
the task commit in `GiveBackOnBoard.test_drop_hint_points_at_the_board_not_at_a_tasks_folder`) and the
`stray_tasks()` refusal (line 949). The existing stray_tasks() tests only check `REFUSED`, `tasks/ folder`,
`git rm -r -q tasks` and `origin/board`, not the edit recipe. So I added a new test instead of changing what the
existing tests assert:
`DoneOnBoard.test_tasks_folder_refusal_gives_the_board_edit_recipe_with_a_scratch_file_outside_the_repo`.
It commits a tasks/ folder on a migrated board, runs `done a --force --skip-check`, and checks that stderr has
the `/tmp/<id>.md` show and taskedit commands and no `> t.md` / `< t.md`. The old text contained `> t.md`, so
the `assertNotRegex` check would have failed before the change (I reasoned this from the diff and did not run it
against the base revision).

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: BOARD_EDIT uses `/tmp/<id>.md` instead of `t.md` (drop hint) | `GiveBackOnBoard.test_drop_hint_points_at_the_board_not_at_a_tasks_folder` | `python3 -I tests/test_board_branch.py` | Pass |
| AC1: same, stray_tasks() refusal path | `DoneOnBoard.test_tasks_folder_refusal_gives_the_board_edit_recipe_with_a_scratch_file_outside_the_repo` | `python3 -I tests/test_board_branch.py` | Pass |
| AC2: behaviour unchanged, existing tests pass without changed assertions | all of tests/test_board_branch.py (51), tests/test_board_docs.py (14) | `python3 -I tests/test_board_branch.py`; `python3 -I tests/test_board_docs.py` | Pass |
| AC3: a bug revealed by a new test is filed as its own task | n/a: no bug found | - | Not testable (process criterion; nothing to file) |

## Focused test execution

Command:

`python3 -I tests/test_board_branch.py DoneOnBoard.test_tasks_folder_refusal_gives_the_board_edit_recipe_with_a_scratch_file_outside_the_repo GiveBackOnBoard.test_drop_hint_points_at_the_board_not_at_a_tasks_folder`

Result:

Pass (2 tests OK)

## Full test execution

Command:

`python3 -I tests/test_board_branch.py` and `python3 -I tests/test_board_docs.py`

Result:

Pass (51 tests OK in 89.4s; 14 tests OK)

## .taskcheck

Result:

Not run by the test-writer (the parent runs it before `done`; it covers 16 test files plus tests/test_publish.sh).

## Bugs found

None.

## Coverage

Status: not applicable - this project has no coverage tooling configured (no coverage command in `.taskcheck`
or the docs), and installing or configuring one is outside the test-writer's authority.

Metric: whole-file coverage of task-changed production files - not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: board-edit-hint-tmp, base 657d05a0632fc60624138ac3d5330a1c03895b1d, HEAD c31fcc4, scope from the parent worker.
- Source/test snapshot identifier (including uncommitted inputs): HEAD c31fcc4 plus the uncommitted test added to tests/test_board_branch.py.
- Exact included files; renamed/deleted/excluded files and reasons: tasks.py (only production file changed); no renames or deletions.
- Provider/version, command, working directory, and test selection: none (no coverage provider configured).
- Run start/completion time and exit status: N/A.
- Generated report paths and report hashes/run identifier: N/A.
- Evidence outputs are fresh and inputs stayed unchanged: N/A.
- Final run after latest test additions and production fixes: N/A (no coverage run); tests were run after the test addition.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A | N/A | N/A | N/A |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py:934-935, 949, 2027` | both places that print BOARD_EDIT | both exercised by the tests listed above (behavioral check, not a measured number) |

## Unable to test

Nothing in scope.

## Summary

Tests added and all validation passed.
