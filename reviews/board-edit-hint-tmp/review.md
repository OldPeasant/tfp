# Code Review

Date: 2026-12-08

Task: board-edit-hint-tmp - BOARD_EDIT hint: use /tmp file and taskedit --create wording

Scope: final task revision, `git diff 657d05a..69f53de` (tasks.py `BOARD_EDIT`, tests/test_board_branch.py), with focus on the test added by the test-writer in 69f53de

Requirements:
- Task acceptance criteria (`python tasks.py show board-edit-hint-tmp`)
- AGENTS.md step 7 and "Chores" (scratch file outside the repo, `/tmp/<id>.md`; behaviour-preserving only)
- Parent agent instructions (re-review on final code, focus on the new test)

Git range:
- Branch: main
- HEAD: 69f53ded197126983ab4e28ce806b75735651cf3
- Base/start: 657d05a0632fc60624138ac3d5330a1c03895b1d
- Commits reviewed: 2 (c31fcc4 production change plus drop-hint assertions, 69f53de new test)
- Uncommitted changes: none in tracked files (only untracked `reviews/board-edit-hint-tmp/` and `tests/__pycache__/`)

Summary: 0 P0, 0 P1, 0 P2, 0 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

None.

## Notes on the reviewed change

- `tasks.py:934` `BOARD_EDIT` now reads `python tasks.py show <id> > /tmp/<id>.md, edit /tmp/<id>.md, python dashboard/taskedit.py <id> < /tmp/<id>.md (or the dashboard's editor)`. It is only used in two message strings (`stray_tasks()` at tasks.py:949 and the drop hint at tasks.py:2027); no control flow changed, so the chore stays behaviour-preserving apart from the hint text, as the task asks.
- New test `test_tasks_folder_refusal_gives_the_board_edit_recipe_with_a_scratch_file_outside_the_repo` (tests/test_board_branch.py:611) reuses the same setup as the existing `--force --skip-check` refusal test: a committed `tasks/x.md` on a migrated board, then `done a --force --skip-check`. The refusal comes from `stray_tasks()` via `sys.exit(err)` at tasks.py:1693-1695, so the message lands on stderr, which is what the test asserts. It checks both halves of the recipe and rejects the old `> t.md` / `< t.md` form with a regex. It uses only local temp repositories with no timing or network dependence, so it is deterministic; it asserts user-visible output, not internals.
- The drop-hint test additions (tests/test_board_branch.py:840-843) add assertions only; no existing assertion was weakened or removed.
- Validation run by the reviewer: `python -m unittest discover -s tests -p test_board_branch.py` -> 51 tests OK (77 s); a focused run of the drop-hint, tasks-folder and board-edit-recipe tests -> 8 OK.
- The task title mentions "taskedit --create wording", but neither the Goal nor the acceptance criteria require a change to it. `BOARD_EDIT` describes editing an existing task, for which `taskedit.py <id>` without `--create` is correct, so nothing is missing.

## Review conclusion

No material issues found.
