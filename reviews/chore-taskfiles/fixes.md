# Fix Report

Date: 2026-12-07

Task: chore-taskfiles - done on a chore: task-file changes in the chore's commits go to main, not only extras

Scope: current task; finding TW-1 from `reviews/chore-taskfiles/tests.md`. Earlier fix cycle: CR-1 from `reviews/chore-taskfiles/review.md` was fixed in commit ce442e7.

## Fixed findings

### TW-1 — `done` on a chore crashes on a migrated board (ValueError in publish_chore_board)

Files changed:
- `tasks.py`

Problem:
`publish_chore_board()` computed the diff path with `DIR.relative_to(ROOT)`. On a migrated board (board on its own branch), `load()` points `DIR` at a temp checkout outside `ROOT`, so the call raised `ValueError` and `done` of a chore exited 1 without doing anything. The pre-existing test `tests/test_board_branch.py::test_done_of_a_chore_puts_code_on_extras_and_status_on_board` failed.

Fix:
- `publish_chore_board()` returns True immediately when `board_loc()` is set. On a migrated board main has no `tasks/`: `tasks.py new` writes to the board branch directly, and `stray_tasks()` already refuses code that adds `tasks/`, so there are no task files to publish to main.
- Otherwise the diff uses the literal path `"tasks"` (`git()` runs with `-C ROOT`, so it is relative to the repository root) instead of `DIR`.
- Docstring extended by one sentence explaining the migrated-board case. No other code changed (5 lines added, 2 changed).

Validation:
- `cd /home/eric/work/tfp-agents/agent-2 && sh .taskcheck` — Pass (exit 0, no FAIL output; runs tests/test_board_branch.py, tests/test_extras.py and all other suites plus tests/test_publish.sh)

## Not fixed

None.

## Validation summary

Focused tests:
- `python3 -I tests/test_board_branch.py` and `python3 -I tests/test_extras.py` — not run individually: the sandbox refused direct `python3` invocation ("This command requires approval"). Both suites are run by `.taskcheck`, which stops and prints `FAIL <file>` on the first failing suite; it printed nothing, so both passed there.

Full test suite:
- `sh .taskcheck` — Pass

Lint/type-check/build:
- Not applicable (the project has no separate lint or type-check step)

`.taskcheck`:
- Pass

Remaining unresolved findings:
0

## Final status

All validated findings fixed and validation passed.
