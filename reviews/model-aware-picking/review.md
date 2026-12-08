# Code Review

Date: 2026-12-08

Task: model-aware-picking - Model-aware picking: task difficulty, per-task model, reserve scarce models

Scope: re-review of the final code, `git diff 9472b6c..395b6e3` on branch main, with a focused look at the fix commit (`git diff 76a61c6..395b6e3`, commit 395b6e3, which fixes CR-1..CR-3 from the previous review of c014b8f). Committed changes only.

Requirements:
- Task acceptance criteria (`python tasks.py show model-aware-picking` / `verify model-aware-picking`, 17 criteria) and task notes
- AGENTS.md (task protocol, Evidence, quality gate)
- Parent instructions: verify the fixes for CR-1..CR-3, check the fix diff for new problems, re-check the acceptance criteria
- Previous review (`reviews/model-aware-picking/review.md` at 76a61c6) and fix report (`reviews/model-aware-picking/fixes.md`)
- Existing code conventions in tasks.py / agents.py and the test suites listed in `.taskcheck`

Git range:
- Branch: main
- HEAD: 395b6e3
- Base/start: 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329
- Commits reviewed: 8 (fa6b549, 595af99, 3289117, a4a46f5, b1dc648, c014b8f, 76a61c6 (review only), 395b6e3)

Summary: 0 P0, 0 P1, 0 P2, 0 P3

## Disposition of previous findings

- [x] **CR-1 | `.taskcheck` failed: test_kinds.py expected BOARD.md without the Difficulty column**: **Resolved.**
    - `tests/test_kinds.py:158-167` now asserts the new header `| Task | Status | Owner | Unblocks | Difficulty | Ready | Kind |` and rows with the default difficulty 2 (`| b1 | todo |  | 0 | 2 | yes | bug |`, `| f1 | todo |  | 1 | 2 | yes | feature |`).
    - The test is as strict as before.
    - Re-run in this review: `python3 -I tests/test_kinds.py` -> 24 tests OK.

- [x] **CR-2 | `ready_since()` ignored the task's creation when its dependencies were done earlier**: **Resolved.**
    - `tasks.py:390-401` now always includes the task's creation time (`--diff-filter=A`) and returns `max(creation, *dependency done times)`. This matches the criterion ("the commit that marked its last dependency done, or its creation"), read as "a task cannot be ready before it exists".
    - If any time is unknown, the function still returns None, and `reserved()` then treats the task as not reserved (fail-open, unchanged).
    - The extra `git log` call only runs for difficulty-4 candidates while a level-4 agent is alive, so the cost is negligible.
    - The regression test `ReservationReadySinceCreated` (`tests/test_model_picking.py:286-302`) covers exactly the missed case: the dependency is done 2 h ago and the d4 task is created now. It checks that an opus agent sees nothing, a fable agent sees d4, and `ready_since` is close to now.

- [x] **CR-3 | `--models` accepted full model names but the session always got the `MODEL_MAP` alias**: **Resolved.**
    - `session_model` (`agents.py:155-163`) now returns the agent's first full model name for the chosen level. Bare aliases in `MODEL_ALIASES`, or a bare level digit, still go through the mapping. `--model-map` wins for the levels it sets (`overridden`, computed in `cmd_run` at `agents.py:610` via `model_map(a.model_map, {})`).
    - The defaults (`haiku,sonnet,opus`) behave as before.
    - The `--models` / `--model-map` help text and TEAM.md describe the precedence.
    - The mapping still lives in one place (`MODEL_MAP`, overridable with `--model-map`), so criterion 5 still holds. Using a full name the operator typed is their explicit choice, not a second mapping.
    - A test covers it: `ModelChoice.test_full_names_in_models_are_used_as_given_unless_model_map_sets_the_level`.

## New findings in the fix diff

None. Checked specifically:
- `model_map(spec, base=MODEL_MAP)`:
  - `dict(base)` copies the default, so the module-level `MODEL_MAP` is not mutated.
  - A malformed `--model-map` still exits, on the first call.
- `session_model`:
  - `models` come from `model_list`, which already strips whitespace. The alias comparison is case-insensitive.
  - The fallback to the nearest stronger level or the strongest level is unchanged.
  - `overridden` defaults to `()`, so existing callers and tests keep working.
- `ready_since` behaves the same for tasks without dependencies. For tasks with dependencies, it can only move "ready since" later, so the task stays reserved longer and is never released earlier.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

None.

## Review conclusion

No material issues found.

Notes:
- **Tests run in this review (at 395b6e3):**
  - `python3 -I tests/test_kinds.py` -> 24 tests OK
  - `python3 -I tests/test_model_picking.py` -> 65 tests OK
  - `tests/test_board_branch.py`, `tests/test_chores.py`, `tests/test_extras.py` and `tests/test_chore_runner.py` -> OK
  - The full `.taskcheck` was not run here. Its loop form was refused by the sandbox permission system, and the fixer could not run it either. `test_sync_merge.py`, `test_assumptions.py`, `test_done_gate.py`, `test_quality_gate.py`, `test_wip_backup.py`, `test_overbudget.py`, `test_board_limits.py`, `test_agent_settings.py`, `test_skip_touches.py` and `tests/test_publish.sh` were not re-run in this review. The parent worker must run `.taskcheck` itself before `done`.
- **Acceptance-criteria evidence:** `python tasks.py verify model-aware-picking` shows all 17 criteria still unverified (`[ ]`). The parent worker must record evidence for each one, or skip it with a reason. In particular:
  - criterion 7 (dashboard shows models) and criterion 4 (board.html) need evidence from the actual rendered output or the build, not only unit tests;
  - criterion 6 (`--model` on the session) needs evidence from a runner run or the runner tests in `test_model_picking.py`.
- The findings from the previous review's notes still hold for the unchanged code: the merge of `kind` and `difficulty`, escalation, ranking without AGENT_MODELS, explicit claims, the runner's waiting branch, and status/dashboard publication.
