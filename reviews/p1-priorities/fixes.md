# Fix Report

Date: 2026-12-08

Task: p1-priorities (ranking across kinds, D29)

Scope: current task; findings CR-1 (reviews/p1-priorities/review.md) and TW-1 (reviews/p1-priorities/tests.md). The parent worker approved fixing both, including the change to `agents.py`.

## Fixed findings

### CR-1: Runner reports "blocked" and exits when only proposals are left open

Files changed:
- `agents.py`
- `tests/test_chore_runner.py`

Problem:
The runner loop counted every non-chore task as required work. Since this task, `ranked()` never offers a proposal. So a todo proposal as the only open work made the runner publish `state="blocked"` ("nothing ready: blocked or cyclic deps?") and exit. While the proposal was open, the runner also applied the stricter `RESERVE_OPEN` chore token reserve.

Fix:
`required` now leaves out kinds that are never offered: `not tasks.is_chore(t) and tasks.offerable(t)`. A proposal no longer keeps a runner alive, no longer makes it report blocked, and no longer triggers the open-required reserve. Added the runner test `OnlyProposalLeft`: the required task and the chore are done and only a todo proposal is open. The runner exits with "all tasks done, exiting" and state `finished`, it does not report blocked, and the proposal stays todo. The test fails on the code before this fix with the "blocked/cyclic" exit, and passes after it.

Validation:
- `python3 -I tests/test_chore_runner.py OnlyProposalLeft` with the agents.py fix stashed: Fail (reproduces CR-1)
- `python3 -I tests/test_chore_runner.py`: Pass (45 tests)

### TW-1: A ready incident stops the low-1 fallback in fit_models()

Files changed:
- `tasks.py`
- `tests/test_priorities.py`

Problem:
In `fit_models()` (`if low > 1:`), the "difficulty >= low" set was computed over all tasks, incidents included. Example: for an opus agent, the board [feature f diff 2] ranked as ['f']. Adding [incident x diff 3] ranked it as ['x'], and f was hidden as "left to weaker models".

Fix:
`fit` and the "easy" hiding are now computed over non-incident tasks only. Incidents are then added back (as before, they are never hidden as easy), and the sort stays `(kind_class, -difficulty)`. Added `test_incident_does_not_stop_the_easier_fallback`: [f] gives ['f'], [f, incident x diff 3] gives ['x', 'f'], and nothing is reported hidden. The test fails on the code before this fix and passes after it.

Validation:
- `python3 -I tests/test_priorities.py Priorities.test_incident_does_not_stop_the_easier_fallback` with the tasks.py fix stashed: Fail (reproduces TW-1)
- `python3 -I tests/test_priorities.py`: Pass (25 tests)

## Not fixed

None.

## Validation summary

Focused tests:
- `python3 -I tests/test_priorities.py`: Pass (25 tests)
- `python3 -I tests/test_model_picking.py`: Pass (77 tests)
- `python3 -I tests/test_chores.py`: Pass (18 tests)
- `python3 -I tests/test_chore_runner.py`: Pass (45 tests)

Full test suite:
- `sh .taskcheck` (runs every test file of the project plus tests/test_publish.sh): Pass (no FAIL output)

Lint/type-check/build:
- Not applicable (the project has no lint or type-check step)

`.taskcheck`:
- Pass

Remaining unresolved findings:
0

## Final status

All validated findings fixed and validation passed.
