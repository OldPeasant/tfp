# Test Report

Date: 2026-12-08

Task: model-aware-picking - Model-aware picking: task difficulty, per-task model, reserve scarce models

Scope: base 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329 .. HEAD b1dc6484122a2fdef3aa3a4ec1b3bcebad9d9a3f (branch main, 5 task commits fa6b549, 595af99, 3289117, a4a46f5, b1dc648, given by the parent worker). Production files changed: `tasks.py`, `agents.py`, `board.py`, `dashboard/web/src/app/{agents,board,store}.ts` (plus the built bundle `dashboard/app/*`), docs `AGENTS.md`, `TEAM.md`, config `.taskcheck`. Uncommitted at measurement: only `tests/test_model_picking.py` (this report's test additions, sha256 9b5a435e62f09b82af6851db573e5ae66abecda87863171843adbf661b8daace).

Requirements:
- `tasks/model-aware-picking.md` acceptance criteria (17), read with `python tasks.py show model-aware-picking`
- `AGENTS.md` (no `SPEC.md`, `docs/ARCHITECTURE.md` or `docs/QUALITY.md` in this repo)
- Parent worker's list of focus areas

## Test files changed

- `tests/test_model_picking.py` (30 existing tests kept unchanged; added 33 tests; added a no-op `before_runner()` hook and an `extra_args` attribute to the `Runner` helper class so subclasses can publish a status before the runner starts and pass `--model-map`)

## Tests added or updated

Count: 33 added (file total 63)

## Requirement coverage

All rows: command `python3 -I tests/test_model_picking.py` (63 tests, OK, 88 s). Pre-existing tests are marked (existing).

| Requirement | Tests | Command | Result |
|---|---|---|---|
| 1 `difficulty: 1-4`, default 2, not `level` | `Difficulty.test_default_and_new_flag` (existing), `Difficulty.test_check_reports_bad_difficulty` (existing), `Constants.test_difficulty_is_not_the_graph_level`, `Constants.test_model_levels` | as above | Pass |
| 2 `new --difficulty`; split inherits unless `difficulty:` line | `Difficulty.test_default_and_new_flag` (existing), `Split.test_subtasks_inherit_unless_the_file_says` (existing), `SplitInheritsDefault.test_parent_without_difficulty_line_gives_2` | as above | Pass |
| 3 Escalation on release (not `--handoff`) and redo, max 4, logged; unhold keeps it | `Escalation.*` (existing), `EscalationEdges.test_release_at_4_stays_and_logs_no_change`, `test_release_without_note_still_logs_the_raise`, `test_handoff_logs_no_raise`, `test_forced_release_by_a_human_escalates_too`, `test_escalated_task_leaves_the_weak_agent_and_runs_on_opus`, `test_redo_at_4_stays` | as above | Pass |
| 4 `list`, `next`, BOARD.md, board.html show difficulty | `Difficulty.test_list_next_and_board_show_difficulty` (existing), `BoardShowsDifficultyAndModels.test_board_html_difficulty_cell_and_agent_models` | as above | Pass (Angular dashboard: Not run, see Unable to test) |
| 5 `--models` default, MODEL_MAP in one place, `--model-map` | `ModelChoice.test_model_map_overrides` (existing), `AgentsStartValidatesModels.test_bad_models_or_map_start_nothing`, `RunnerModelMap.test_mapped_name` | as above | Pass |
| 6 Session `--model` per difficulty, stronger/strongest fallback, custom `--cmd` with `--model` | `ModelChoice.*` (existing), `RunnerModels`, `RunnerCustomModel` (existing), `RunnerFallbackToStronger.test_runs_on_sonnet`, `RunnerReservedWaitsThenTakesIt` (opus = strongest for difficulty 4), `HasModelFlag.test_only_the_model_option_counts` | as above | Pass |
| 7 `models` in status; `agents.py status` and dashboard show it | `RunnerModels` (existing, status branch), `AgentsStatusShowsModels.test_status_prints_models`, `BoardShowsDifficultyAndModels` (board.html agent card) | as above | Pass (Angular dashboard: Not run) |
| 8 Difficulty <= strongest + 1 | `Difficulty.test_weak_agents_only_see_what_they_can_do` (existing), `EscalationEdges.test_escalated_task_leaves_the_weak_agent_and_runs_on_opus` | as above | Pass |
| 9 Strong models avoid easy tasks; k, then k-1, never lower; hardest first then usual rank | `Difficulty.test_fable_only_takes_hard_tasks_hardest_first`, `test_opus_only_prefers_highest_difficulty` (existing), `FallbackToKMinus1.*`, `HardestFirstThenUsualRank.test_order` | as above | Pass |
| 10 Reservation: live level-4 agent (5 min, not stopped/finished), 30 min grace, >= 5 dependents, constants, ready-since from git | `Reservation*` (existing), `ReservationEdges.test_finished_agent_reserves_nothing`, `test_status_just_under_5_min_old_still_reserves`, `test_waiting_fable_agent_reserves`, `test_agent_with_fable_among_its_models_sees_them`, `test_malformed_status_branches_are_ignored`, `ReservationAlmostExpired.test_still_reserved`, `ReservationFourDependents.test_still_reserved`, `Constants.test_reservation_constants_at_the_top_of_tasks_py` | as above | Pass |
| 11 No reservation: ranking unchanged | `Difficulty.test_unset_models_is_the_old_ranking` (existing), `HardestFirstThenUsualRank.test_default_agent_keeps_the_old_ranking` | as above | Pass |
| 12 Chore tier on top | `ChoresStillLast` (existing), `ChoreTierOnTop.test_required_easy_before_hard_chore` | as above | Pass |
| 13 Explicit `claim <id>` bypasses; `next` explains hidden tasks in one line | `Difficulty.test_claim_without_id_follows_the_filter_explicit_id_bypasses_it`, `Reservation.test_explicit_claim_bypasses_the_reservation` (existing), `ReservationEdges.test_next_explains_in_one_line_with_count_and_owners`, `test_claim_without_id_skips_reserved_and_reports_when_nothing_left` | as above | Pass |
| 14 Runner waits (never "blocked") when every ready task is filtered | `RunnerFiltered.test_waits_instead_of_exiting` (existing), `RunnerReservedWaitsThenTakesIt.test_waits_while_reserved_then_takes_it_on_opus` | as above | Pass |
| 15 AGENTS.md guidance | `DocsGuidance.test_agents_md` | as above | Pass |
| 16 TEAM.md dedicated-agent guidance | `DocsGuidance.test_team_md` | as above | Pass (TEAM.md uses `--host <yourname>` instead of the literal `bob` example; the test accepts any host) |
| 17 Required test list | All items of the list are covered by the rows above (model choice incl. fallback; escalation release/redo; fable-only skips 1-2 and falls back to 3; opus skips difficulty 4 while fable alive and takes it after 30 min / >= 5 dependents / stale status; unset `AGENT_MODELS`; explicit claim) | as above | Pass |

## Focused test execution

Command:

`python3 -I tests/test_model_picking.py`

Result:

Pass (Ran 63 tests in 88.278s, OK)

## Full test execution

Command:

`python3 -I tests/test_chores.py` (18 tests, OK); `python3 -I tests/test_board_limits.py` (21 tests, OK)

Result:

Partial pass. The full `.taskcheck` and the remaining runner suites (`test_overbudget.py`, `test_chore_runner.py`, `test_kinds.py`, `test_extras.py`) were Not run: the permission system denied those commands in this session. The parent worker must run `.taskcheck` itself.

## .taskcheck

Result:

Not run (command denied by the permission system in this helper session; the parent must run it)

## Bugs found

None. No added test failed against the production code.

## Coverage

Status: unavailable. No coverage tooling is installed or configured: `python3 -m coverage` and `import coverage` fail with `ModuleNotFoundError: No module named 'coverage'`, there is no `coverage` executable on PATH, and the project has no coverage configuration or command. Installing it is outside this helper's authority. No partial output exists.

Metric: whole-file coverage of task-changed production files (not measured).
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: model-aware-picking; base 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329; HEAD b1dc6484122a2fdef3aa3a4ec1b3bcebad9d9a3f; commits fa6b549..b1dc648 from the parent worker, confirmed with `git log`/`git diff --stat 9472b6c..HEAD`.
- Source/test snapshot identifier (including uncommitted inputs): HEAD b1dc648 + `tests/test_model_picking.py` sha256 9b5a435e62f09b82af6851db573e5ae66abecda87863171843adbf661b8daace.
- Exact included files; renamed/deleted/excluded files and reasons: would-be scope `tasks.py`, `agents.py`, `board.py` (Python); `dashboard/web/src/app/{agents,board,store}.ts` have no tests in this repo; built bundle, docs and `.taskcheck` excluded (generated/documentation/config).
- Provider/version, command, working directory, and test selection: none available.
- Run start/completion time and exit status: not applicable.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: not applicable.
- Final run after latest test additions and production fixes: no (no coverage tool).

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |
| `agents.py` | N/A (not measured) | N/A | N/A | N/A |
| `board.py` | N/A (not measured) | N/A | N/A | N/A |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `ready_since()` fallback `at("--", f"tasks/{d}.md")` (dependency done without a matching `done:` commit message) | criterion 10, ready-since derivation | Not tested by a dedicated test (manual review only): needs a dependency closed by a hand-edited commit |
| `agents.py` `claim_next()` LOST RACE retry loop | runner claims before the session | Not tested: a race needs two concurrent claimers; covered indirectly by existing runner tests only on the success path |
| `dashboard/web/src/app/*.ts` | criteria 4 and 7 (dashboard shows difficulty and models) | No Angular test setup in the repo; not testable here |

## Unable to test

- Angular dashboard (`dashboard/web/src/app/agents.ts`, `board.ts`, `store.ts`) showing difficulty and models: the repo has no frontend test setup, and no browser run was done. Needs a manual check or a browser test (follow-up for the parent; `board.html` from `board.py` is tested).
- Full `.taskcheck` and the other runner suites: denied by the permission system here; the parent must run them.
- Task-scoped coverage: no coverage tool installed (see Coverage).

## Summary

Tests added; all tests that were run pass and no production defects were found. Validation is not complete: the full `.taskcheck` was not run and coverage could not be measured. The parent worker must run `.taskcheck`.
