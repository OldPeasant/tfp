# Fix Report

Date: 2026-12-07

Task: chore-kind (chore kind, tier ranking, capacity cap, board sections)

Scope: current task, findings CR-1 (reviews/chore-kind/review.md) and TW-1 (reviews/chore-kind/tests.md), which are the same defect

## Fixed findings

### CR-1 / TW-1 — Splitting a chore turns its subtasks into required tasks

Files changed:
- `tasks.py`

Problem:
`cmd_split`'s `create()` built each subtask's front matter from a fixed template (title, status, owner, deps, prio, parent) and dropped `kind: chore`. A split chore's subtasks became required tasks: they ranked above chores, blocked chores, ignored the capacity cap and counted in "required done".

Fix:
`create()` now writes a `kind: chore` line into each subtask's front matter when `is_chore(t)` holds for the task being split. It uses the same line format as `cmd_new --chore`. `t` is the task dict that `update()` passes to the `extra` callback (`ts[tid]` from `parse_text`, which includes `kind`). Splitting a chore is still allowed, and its subtasks stay chores. Required tasks are unchanged because `kind` is empty for them, so no line is written. The diff is two lines in `tasks.py`. I left the existing regression test `test_splitting_a_chore_keeps_its_subtasks_chores` in `tests/test_chores.py` as it was. It is correct: it splits chore `c2`, asserts that `is_chore` is true for `c2`, `c2-a` and `c2-b`, and asserts that `status` still reports `required done: 0/2`.

Validation:
- `python3 -I tests/test_chores.py`: Not run. The sandbox refused to run Python ("This command requires approval").
- Manual trace: `cmd_split` calls `give_back(..., extra=create)`, which calls `update(..., extra=create)`, which calls `extra(t)` with `t = ts[tid]`. `parse_text` sets `kind=meta.get("kind", "")`, so `is_chore(t)` is true for a chore. The subtask file then contains `kind: chore`, `parse_text` reads it back, and `is_chore` is true for the subtasks. The test's expectations follow from this.

## Not fixed

None.

## Validation summary

Focused tests:
- `python3 -I tests/test_chores.py`: Not run (sandbox refused to execute Python). Verified by reading the code, as described above.

Full test suite:
- Not run (sandbox refused to execute Python).

Lint/type-check/build:
- Not applicable.

`.taskcheck`:
- Not run (sandbox refused to execute Python). The parent worker must run it.

Remaining unresolved findings:
0

## Final status

All validated findings are fixed. Validation could not run in this sandbox: the parent worker must run `python3 -I tests/test_chores.py` and `.taskcheck`.
