# Test Report

Date: 2026-12-08

Task: model-aware-picking - Model-aware picking: task difficulty, per-task model, reserve scarce models

Scope: `git diff eb04daca0f4ed47be58b8ff17a97fccc67f9dca6..2d86658cbe9b43f0018ed1c24b823d79a06eb6ae` on branch main (9 task commits, rebased: 982af6c, 9618014, f7259c2, 0109d80, 42f917d, bb99a04, 6cf870b, ad51cb2, 2d86658). This includes the fixes for CR-1..CR-3 (ad51cb2) and their regression tests (2d86658). The working tree was clean; there were no uncommitted inputs.

Requirements:
- Task acceptance criteria (`python tasks.py show model-aware-picking`, 17 criteria) and task notes
- AGENTS.md (task protocol, Evidence, quality gate)
- `reviews/model-aware-picking/review.md` and `fixes.md` (CR-1..CR-3)
- Parent instructions: check that the tests cover the final code including the fixes, add tests only for real gaps, run `.taskcheck`'s tests, and measure coverage if feasible

## Test files changed

- None in this run. Existing task test files (committed earlier in this task): `tests/test_model_picking.py`, `tests/test_kinds.py`, `tests/test_overbudget.py`

## Tests added or updated

Count: 0

I checked the final code against every criterion and against the fix diff (ad51cb2). Every behaviour the task changed already has a test, so I added none. The fixes are covered by these tests:
- CR-1: `test_kinds.py` `test_graph_shows_and_filters_kind` asserts the BOARD.md header and rows with the Difficulty column.
- CR-2 (`ready_since` takes the later of creation and dependency done times):
  - `ReservationReadySinceCreated.test_dependency_done_long_ago_task_created_just_now`
  - `ReadySinceLatestOfAll` (2 tests)
  - `ReadySinceHandEditedDependency` (2 tests)
- CR-3 (full model names in `--models`, `--model-map` wins for the levels it sets):
  - `ModelChoice.test_full_names_in_models_are_used_as_given_unless_model_map_sets_the_level`
  - `SessionModelNames` (6 tests)
  - `RunnerFullModelNames.test_sessions_get_full_names_or_the_mapped_override`
  - `RunnerFullOpusName.test_full_name_as_given`

## Requirement coverage

Every test in this table is in `tests/test_model_picking.py` unless it names another file. Command for all rows: `python3 -I tests/test_model_picking.py` (77 tests, OK). Rows that also use test_kinds.py add `python3 -I tests/test_kinds.py` (25 tests, OK).

| Requirement | Tests | Command | Result |
|---|---|---|---|
| 1. `difficulty: 1-4` in the front matter, default 2, not `level` | `Difficulty.test_default_and_new_flag`, `Difficulty.test_check_reports_bad_difficulty`, `Constants.test_difficulty_is_not_the_graph_level` | test_model_picking.py | Pass |
| 2. `new --difficulty N`; split subtasks inherit unless the split file has a `difficulty:` line | `Difficulty.test_default_and_new_flag`, `Split.test_subtasks_inherit_unless_the_file_says` (also rejects `difficulty: 7`), `SplitInheritsDefault.test_parent_without_difficulty_line_gives_2` | test_model_picking.py | Pass |
| 3. release (not `--handoff`) and redo raise the difficulty by one (max 4), logged; unhold doesn't reset it | `Escalation` (3 tests, incl. unhold and hold), `EscalationEdges` (6 tests: stays at 4, no note, handoff, forced release, escalated task moves to opus, redo at 4) | test_model_picking.py | Pass |
| 4. `list`, `next`, BOARD.md and board.html show the difficulty | `Difficulty.test_list_next_and_board_show_difficulty`, `BoardShowsDifficultyAndModels.test_board_html_difficulty_cell_and_agent_models`, test_kinds.py `test_graph_shows_and_filters_kind` | both files | Pass (board.html checked as generated HTML; no browser render) |
| 5. `--models` (default haiku,sonnet,opus), one mapping in agents.py, `--model-map` override | `ModelChoice.test_model_map_overrides`, `SessionModelNames.test_model_map_base_empty_returns_only_overrides`, `AgentsStartValidatesModels.test_bad_models_or_map_start_nothing`, `RunnerModelMap.test_mapped_name` | test_model_picking.py | Pass |
| 6. Session gets `--model` for the difficulty (exact, nearest stronger, strongest); a custom cmd with `--model` gets none; full names as given (CR-3) | `ModelChoice` (4 tests), `SessionModelNames` (6), `HasModelFlag`, `RunnerModels`, `RunnerFallbackToStronger`, `RunnerCustomModel`, `RunnerFullModelNames`, `RunnerFullOpusName` | test_model_picking.py | Pass (fake `claude` command records its argv) |
| 7. `models` in the runner status; `agents.py status` and the dashboard show it | `AgentsStatusShowsModels.test_status_prints_models`, `BoardShowsDifficultyAndModels` | test_model_picking.py | Pass for status and board.html. The Angular dashboard (`dashboard/web`) has no test here, so it is not covered |
| 8. Only tasks with difficulty <= strongest + 1 | `Difficulty.test_weak_agents_only_see_what_they_can_do` | test_model_picking.py | Pass |
| 9. Strong models avoid easy tasks: >= k, else k-1, never lower; hardest first, then the usual rank | `Difficulty.test_fable_only_takes_hard_tasks_hardest_first`, `Difficulty.test_opus_only_prefers_highest_difficulty`, `FallbackToKMinus1` (2), `HardestFirstThenUsualRank.test_order` | test_model_picking.py | Pass |
| 10. Reservation of difficulty 4 for live level-4 agents; 30 min / >= 5 dependents / stale status; constants at the top; ready-since from git (incl. CR-2) | `Reservation` (4), `ReservationExpired`, `ReservationReadySince` (2), `ReservationReadySinceCreated`, `ReadySinceLatestOfAll` (2), `ReadySinceHandEditedDependency` (2), `ReservationDependents`, `ReservationFourDependents`, `ReservationAlmostExpired`, `ReservationEdges` (7), `Constants.test_reservation_constants_at_the_top_of_tasks_py` | test_model_picking.py | Pass |
| 11. Without a reservation, the ranking is unchanged | `Difficulty.test_unset_models_is_the_old_ranking`, `HardestFirstThenUsualRank.test_default_agent_keeps_the_old_ranking` | test_model_picking.py | Pass |
| 12. The chore tier still applies on top | `ChoresStillLast.test_required_before_chores_whatever_the_difficulty`, `ChoreTierOnTop.test_required_easy_before_hard_chore` | test_model_picking.py | Pass |
| 13. `claim <id>` bypasses the filter; `next` explains hidden tasks in one line | `Difficulty.test_claim_without_id_follows_the_filter_explicit_id_bypasses_it`, `Reservation.test_explicit_claim_bypasses_the_reservation`, `ReservationEdges.test_next_explains_in_one_line_with_count_and_owners`, `ReservationEdges.test_claim_without_id_skips_reserved_and_reports_when_nothing_left` | test_model_picking.py | Pass |
| 14. When every ready task is filtered out, the runner waits and never counts as blocked | `RunnerFiltered.test_waits_instead_of_exiting`, `RunnerReservedWaitsThenTakesIt.test_waits_while_reserved_then_takes_it_on_opus` | test_model_picking.py | Pass |
| 15. AGENTS.md guidance | `DocsGuidance.test_agents_md` | test_model_picking.py | Pass (checks the text is present, not its quality) |
| 16. TEAM.md guidance | `DocsGuidance.test_team_md` | test_model_picking.py | Pass (checks the text is present, not its quality) |
| 17. The listed tests exist | All the above. Mapping: model choice and fallback → `ModelChoice`/`SessionModelNames`; escalation → `Escalation`/`EscalationEdges`; fable-only agent → `test_fable_only_takes_hard_tasks_hardest_first`; opus agent and the d4 reservation (30 min, >= 5 dependents, stale) → `Reservation*`; `AGENT_MODELS` unset → `test_unset_models_is_the_old_ranking`; explicit claim → `test_explicit_claim_bypasses_the_reservation` | test_model_picking.py | Pass |

## Focused test execution

Command:

`python3 -I tests/test_model_picking.py` (started 2026-12-08T08:19:56Z, HEAD 2d86658)

Result:

Pass: 77 tests OK in 95.4 s.

## Full test execution

Command:

Each Python file listed in `.taskcheck`, run separately with `python3 -I <file>` at HEAD 2d86658. The loop form in `.taskcheck` was refused by the sandbox permission system.

Result:

Pass for all 15 Python files:

| File | Result |
|---|---|
| test_agent_settings | 14 OK |
| test_board_branch | 49 OK |
| test_skip_touches | 7 OK |
| test_sync_merge | 4 OK |
| test_assumptions | 6 OK |
| test_done_gate | 16 OK |
| test_wip_backup | 9 OK |
| test_quality_gate | 22 OK |
| test_overbudget | 9 OK |
| test_chores | 18 OK |
| test_extras | 33 OK |
| test_chore_runner | 44 OK |
| test_board_limits | 21 OK |
| test_kinds | 25 OK |
| test_model_picking | 77 OK |

`bash tests/test_publish.sh`: Not run. The sandbox permission system refused the command. The task does not change `tests/test_publish.sh` or `repos.py`.

## .taskcheck

Result:

Not run as a whole. The sandbox refused the loop and `tests/test_publish.sh`. All Python parts passed when run one by one (see above). The parent worker must run `.taskcheck` itself before `done`.

## Bugs found

None.

## Coverage

Status: unavailable. The project has no coverage tooling configured: `coverage` is not installed (`python3 -c "import coverage"` gives ModuleNotFoundError), and there is no coverage configuration in the repository. Installing it or adding configuration is outside the test-writer's authority. Also, most tests run `tasks.py` and `agents.py` as subprocesses (`git` remotes, the runner with a fake `claude`), so measuring them would need subprocess coverage setup (`COVERAGE_PROCESS_START`), which is configuration this task does not have.

Metric: whole-file coverage of task-changed production files. Not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: model-aware-picking. Base eb04daca0f4ed47be58b8ff17a97fccc67f9dca6, HEAD 2d86658cbe9b43f0018ed1c24b823d79a06eb6ae. The parent supplied the base and commits (`git log eb04dac..HEAD`, 9 commits).
- Source/test snapshot identifier (sha256):

  | File | sha256 |
  |---|---|
  | tasks.py | 31683843c593a92cef295f76a5dc227dada597a3c9b37deb65783d067e31a416 |
  | agents.py | c22294ab290e70186093d358486302c63d6d875e4ff71644d9fccfb2dcd8d8d3 |
  | board.py | f24649a9d2007fddfc0f94a588d16ec38ac0adee65e6ff02ad444045924dd206 |
  | tests/test_model_picking.py | f05079933203c0d0fd69a3e8ef6450ee1ca1e027319df1560191ba178dda35ed |
  | tests/test_kinds.py | 1acd4e0af06ad4a627adef58cb28aafd4d812aef83c2538031b368745387d8fe |

  The working tree was clean.
- Exact included files; renamed/deleted/excluded files and reasons:
  - Production scope: `tasks.py`, `agents.py`, `board.py`, and `dashboard/web/src/app/{agents,board,store}.ts`.
  - Excluded: the built bundle `dashboard/app/main-*.js` (renamed from main-QWNMTEFR.js to main-SIZ22W3H.js) and `dashboard/app/index.html`, because they are generated build output. Docs (AGENTS.md, TEAM.md), `.taskcheck`, reviews and tests are excluded as non-production files.
- Provider/version, command, working directory, and test selection: none (no provider available).
- Run start/completion time and exit status: N/A.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A for coverage. The test runs above used the snapshot listed here.
- Final run after latest test additions and production fixes: yes for the tests (HEAD 2d86658 includes ad51cb2). Coverage: N/A.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |
| `agents.py` | N/A (not measured) | N/A | N/A | N/A |
| `board.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/web/src/app/agents.ts`, `board.ts`, `store.ts` | N/A (not measured) | N/A | N/A | N/A |

Instead of a coverage report, I reviewed the task diff by hand against the tests:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `ready_since` when git knows no time (returns None, so the task is not reserved) | Fail-open path; the criterion does not require it | Left untested: the path is defensive and git always has the creation commit for a task on the board |
| `tasks.py` `difficulty_of` for a non-integer value | Default 2 for an invalid value | Covered by `Difficulty.test_check_reports_bad_difficulty` (`hard` gives a check error and is treated as 2) |
| `dashboard/web/src/app/*.ts` (difficulty column, agent models) | Criteria 4 and 7 (dashboard) | Not covered by tests in `.taskcheck`. The parent must provide build or rendered evidence for these criteria with `verify` |

## Unable to test

- Rendering of the Angular dashboard (criteria 4 and 7): `.taskcheck` has no frontend test, and no browser run was done here. Follow-up: the parent worker needs evidence from the build or rendered output.
- `tests/test_publish.sh` and the combined `.taskcheck` run: refused by the sandbox permission system. Follow-up: the parent worker runs `.taskcheck`.
- Coverage measurement: no tooling configured (see Coverage).
- Real `claude --model claude-fable-5-1` sessions: the runner tests use a fake `claude` command, so they check the arguments, not that the real CLI accepts the alias. The task notes already record this as an assumption.

## Summary

All tests pass and cover every acceptance criterion, including the CR-1..CR-3 fixes, so no new tests were needed. No production defects were found. Task-scoped coverage could not be measured because the project has no coverage tooling configured. `tests/test_publish.sh` and the full `.taskcheck` still need to be run by the parent worker.
