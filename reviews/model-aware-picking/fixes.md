# Fix Report

Date: 2026-12-08

Task: model-aware-picking - Model-aware picking: task difficulty, per-task model, reserve scarce models

Scope: current task; findings CR-1, CR-2, CR-3 from `reviews/model-aware-picking/review.md` (reviewed revision c014b8f). Changes are uncommitted in the working tree for the parent worker to verify and commit.

## Fixed findings

### CR-1 — `.taskcheck` fails: test_kinds.py still expects the BOARD.md table without the Difficulty column

Files changed:
- `tests/test_kinds.py`

Problem:
`test_graph_shows_and_filters_kind` asserted the old BOARD.md header `| Task | Status | Owner | Unblocks | Ready | Kind |` and rows without a difficulty cell. The task requires the Difficulty column, so the test failed and `.taskcheck` stopped there.

Fix:
Updated the three assertions to the new format: header `| Task | Status | Owner | Unblocks | Difficulty | Ready | Kind |`, rows `| b1 | todo |  | 0 | 2 | yes | bug |` (twice) and `| f1 | todo |  | 1 | 2 | yes | feature |` (default difficulty 2). The test is just as strict as before; it now matches the format the acceptance criterion requires.

Validation:
- `python3 -I tests/test_kinds.py` — Pass (24 tests)

### CR-2 — `ready_since()` ignores the task's creation when its dependencies were done earlier

Files changed:
- `tasks.py`
- `tests/test_model_picking.py`

Problem:
For a task with dependencies, `ready_since` returned only the latest dependency done time. A difficulty-4 task created now on top of a dependency finished hours ago looked as if it had been ready for hours, so the reservation was skipped.

Fix:
`ready_since` now returns the maximum of the task's creation commit time (the `--diff-filter=A` lookup) and every dependency's done time. If any time is unknown it still returns None, and `reserved()` then treats the task as not reserved, as before. Added the regression test `ReservationReadySinceCreated.test_dependency_done_long_ago_task_created_just_now`: `base` is done 2 h ago with a backdated commit, then `d4` (difficulty 4, `--deps base`) is created and pushed. While a fable agent is live, an opus agent sees nothing, the fable agent sees `d4`, and `ready_since(d4)` is within 120 s of now. The new test fails with the old `tasks.py` (checked by temporarily restoring it) and passes with the fix.

Validation:
- `python3 -I tests/test_model_picking.py ReservationReadySinceCreated ReservationReadySince ReservationExpired Reservation` — Pass (11 tests)
- the same new test against the unfixed `tasks.py` — Fail, as expected

### CR-3 — `--models` accepts full model names, but the session always gets the `MODEL_MAP` alias

Files changed:
- `agents.py`
- `tests/test_model_picking.py`
- `TEAM.md`

Problem:
`model_list` accepts full model names (for example `claude-opus-4-1`), but `session_model` always returned `MODEL_MAP[level]`, so the operator's exact model was silently replaced with the alias.

Fix:
- `session_model` takes an optional `overridden` set (levels that `--model-map` sets). For the chosen level, it returns the first name from the agent's `--models` that has that level and is not a bare alias (`MODEL_ALIASES`: haiku, sonnet, opus, fable, or a bare level digit), unless `--model-map` overrides that level. Otherwise it returns `mapping[level]`, as before.
- `model_map` takes an optional `base` (default `MODEL_MAP`), so `model_map(spec, {})` returns only the explicit overrides. `cmd_run` passes that set to `session_model`.
- The defaults (`haiku,sonnet,opus`) and any bare-alias lists behave exactly as before.
- Updated the `--models`/`--model-map` help text and added two lines to TEAM.md's Models paragraph.
- Added the test `ModelChoice.test_full_names_in_models_are_used_as_given_unless_model_map_sets_the_level`.

Validation:
- `python3 -I tests/test_model_picking.py` — Pass (65 tests, including the runner tests)

## Not fixed

None.

## Validation summary

Focused tests:
- `python3 -I tests/test_kinds.py` — Pass (24 tests)
- `python3 -I tests/test_model_picking.py` — Pass (65 tests)

Full test suite (every Python test file listed in `.taskcheck`, run one by one with `python3 -I`):
- test_agent_settings, test_board_branch, test_skip_touches, test_sync_merge, test_assumptions, test_done_gate, test_wip_backup, test_quality_gate, test_overbudget, test_chores, test_extras, test_chore_runner, test_board_limits, test_kinds, test_model_picking — all OK
- `bash tests/test_publish.sh` — Not run: the sandbox permission system refused the command (it needs approval). It does not mention BOARD.md, models, difficulty or `ready_since`.

Lint/type-check/build:
- Not applicable (the project has no lint or type-check step in `.taskcheck`; no frontend files changed).

`.taskcheck`:
- Not run as a whole: `bash .taskcheck` needs approval in this sandbox. All of its Python parts were run individually and pass (see above). The parent worker must run `.taskcheck` itself.

Remaining unresolved findings:
0

## Final status

All validated findings fixed and validation passed. Exception: `tests/test_publish.sh` and the combined `.taskcheck` run could not be executed here because of sandbox permissions, so the parent worker must run them.
