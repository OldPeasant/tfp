# Test Report

Date: 2026-12-07

Task: chore-runner - runner token budget and exit logic for chores

Scope: task commit 12aad10ddc58a633a75f3463ba0ac37f8b2f3be5 on base 30aab8a7b31afda5d4ac651f9576a4465a076de3 (`git diff 30aab8a 12aad10`), as given by the parent worker. Production files changed: `agents.py` (rate_limits, chore_budget, time_left, limits_line, cmd_status tokens line, cmd_run limits recording/persistence, TASK_NO_CHORES, exit/blocked logic). Also `.taskcheck` (adds the test file) and the new `tests/test_chore_runner.py`. Plus this run's uncommitted edits to `tests/test_chore_runner.py`.

Requirements:
- tasks/chore-runner.md acceptance criteria and Notes (assumptions: an expired window does not restrict; limits are merged per window and persisted; capacity refusals are kept out of TASK_NO_CHORES; re-checks every 300 s / 60 s)
- tasks/chore-tier.md (parent context), AGENTS.md
- the parent worker's instructions (capacity cap path, frozen/finish interplay, a held chore resumed over budget, limits merged across events)

## Test files changed

- `tests/test_chore_runner.py` (242 lines added, no existing test changed)

## Tests added or updated

Count: 21 new test methods (the file now has 36, up from 14)

Unit (`PaceReserveEdges`, no subprocess):
- `test_reserve_boundary_while_required_open`: 0.75 allowed, 0.76 refused (25% reserve), 0.76 allowed once all required tasks are done
- `test_reserve_boundary_once_all_required_done`: 0.95 allowed, 0.951 refused (5% reserve), and the message does not mention open required tasks
- `test_pace_boundary`: 0.49 and 0.50 at 50% elapsed allowed, 0.51 over pace
- `test_reserve_reported_before_pace`
- `test_reset_further_away_than_window_length_counts_as_window_start`: the clamp to elapsed=0
- `test_reset_exactly_now_does_not_restrict`
- `test_single_window_and_recorded_at_key`: the extra `at` key is ignored
- `test_parse_skips_incomplete_and_unknown_windows`: null utilization, missing resetsAt, an unknown window name, a non-dict unifiedWindows, int/float coercion
- `test_time_left`: a time in the past, under one hour, days
- `test_limits_line_single_window`: one window, `{}`, `{"at": ...}` only

Runner integration (real `agents.py run` with a scripted fake agent against a local bare remote):
- `HeldChoreResumedOverBudget.test_resumes_the_chore_without_no_chores_verdict`
- `LimitsMergedAcrossEvents.test_latest_numbers_per_window`: seeded numbers plus 2 five_hour-only events with a non-limit line in between. The latest five_hour values win, seven_day is kept from the seed and `at` is set.
- `ChoreCapacityReached.test_waits_at_capacity`: the capacity-cap path in cmd_run
- `FrozenWithChoreReady.test_waits_while_frozen`
- `FinishFlagWithChoreReady.test_stops_without_taking_the_chore`
- `FinishWhileWaitingForBudget.test_finish_flag_ends_the_wait`
- `WaitsForChoreInProgressElsewhere.test_waits_then_exits_when_the_chore_is_done`: waits about 60 s, then exits
- `BlockedRequiredWhileChoreRuns.test_reports_blocked`: a required cycle plus another agent's running chore gives "blocked", not "waiting for others"

Status:
- `StatusShowsLimits.test_status_survives_missing_or_unreadable_numbers`: a corrupt status.json and `limits: null` still give exit 0 and no tokens line

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: record the latest rate_limit_event, publish it as `limits`, `status` shows utilization and time to reset | existing: `test_parse`, `test_limits_line`, `ChoreAfterRequiredDone`, `ChoreWithMoreLeft`, `test_status_prints_windows_and_time_to_reset`; new: `test_parse_skips_incomplete_and_unknown_windows`, `test_time_left`, `test_limits_line_single_window`, `LimitsMergedAcrossEvents.test_latest_numbers_per_window`, `test_status_survives_missing_or_unreadable_numbers` | `sh .taskcheck` | Pass |
| AC2: pace/reserve rule in both windows, 25%/5% reserve, required tasks never gated, no numbers -> allowed, a running chore is not interrupted | existing: `PaceReserve.*`, `SeededOverPace`, `RequiredNeverGated`; new: `PaceReserveEdges.test_reserve_boundary_*`, `test_pace_boundary`, `test_reserve_reported_before_pace`, `test_reset_*`, `test_single_window_and_recorded_at_key`, `HeldChoreResumedOverBudget` | `sh .taskcheck` | Pass |
| AC3: chores ignored by the exit and blocked checks, chores taken while waiting for deps, waits and re-checks once all required are done, exits when no chore is ready or in progress | existing: `ChoreWhileWaitingForDeps`, `OnlyChoresBlocked`, `RequiredBlockedChoreRunning`, `ChoreWithMoreLeft`; new: `WaitsForChoreInProgressElsewhere`, `BlockedRequiredWhileChoreRuns`, `ChoreCapacityReached`, `FrozenWithChoreReady`, `FinishFlagWithChoreReady`, `FinishWhileWaitingForBudget` | `sh .taskcheck` | Pass |
| AC4: tests on recorded lines (0.02@10% allowed, 0.60@40% not, 0.80 with required open not) and on the exit logic | existing: `test_under_pace_is_allowed`, `test_over_pace_is_not`, `test_reserve_while_required_open`, plus the exit tests above | `sh .taskcheck` | Pass |

## Focused test execution

Command:

`python3 -I tests/test_chore_runner.py` was not permitted in this sandbox. Only `sh .taskcheck` is pre-approved, so the focused file ran only as part of it (see below). `.taskcheck` discards a passing file's output, so per-test counts were not captured. A failing file would have printed `FAIL tests/test_chore_runner.py` and its tail.

Result:

Pass (covered by the `.taskcheck` run below)

## Full test execution

Command:

`sh .taskcheck` in /home/eric/work/tfp-agents/agent-1. It runs `tests/test_skip_touches.py`, `test_sync_merge.py`, `test_assumptions.py`, `test_done_gate.py`, `test_wip_backup.py`, `test_quality_gate.py`, `test_overbudget.py`, `test_chores.py`, `test_chore_runner.py` and `tests/test_publish.sh`.

Result:

Pass: exit 0, no output. Run twice: once after the unit and runner tests were added, and once more after the last status test was added, on the final test file (blob e4a2a880639cd908bc5674edb8db4b69adad6165).

## .taskcheck

Result:

Pass (same run as above)

## Bugs found

No production defect violates the acceptance criteria. These are robustness observations only, not requirement failures, and no failing test was added for them. Severity: Low. Fix: optional, the parent decides.

### Observation TW-1: a malformed persisted `limits` can crash the runner loop

Finding ID:

`TW-1`

Test:

None. The requirements don't specify the expected behaviour.

Production source:

`agents.py` cmd_run startup load (`status["limits"] = json.loads(...).get("limits") or None`) and `chore_budget` (`w["resetsAt"]`, `w["utilization"]`)

Requirement:

None directly. The startup load already catches OSError/ValueError/AttributeError, which suggests it is meant to tolerate a bad file.

Expected behavior:

A logs/<agent>.status.json whose `limits` window lacks `resetsAt`/`utilization`, or whose `limits` is a non-dict truthy value (e.g. a string), is treated as "no numbers".

Actual behavior:

Found by code reading, not run. The value is loaded unvalidated, and `chore_budget` would raise KeyError (or AttributeError for a non-dict) inside the main loop. `limits_line` in `status` would raise KeyError for a window missing `resetsAt`. The file is written only by the runner itself, so this needs manual corruption.

Severity:

Low

Fix required:

`No — robustness note for the parent worker; not a requirement violation.`

### Observation TW-2: one malformed window drops the whole event

Finding ID:

`TW-2`

Test:

None

Production source:

`agents.py` `rate_limits`

Requirement:

None directly (AC1 asks for the latest numbers per window).

Expected behavior:

An unparseable window (e.g. `"utilization": "n/a"`) is skipped and the valid window is still recorded.

Actual behavior:

Found by code reading. `float()` raises ValueError and the whole event returns None, discarding the valid other window.

Severity:

Low

Fix required:

`No — robustness note; the parent decides.`

## Coverage

Status: unavailable. The project is stdlib-only and has no coverage tool configured (no coverage.py or equivalent in the repo or in `.taskcheck`). Installing one is outside this helper's authority.

Metric: whole-file coverage of task-changed production files was not measured.
Changed-line coverage: not measured (no tooling).

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-runner; base 30aab8a7b31afda5d4ac651f9576a4465a076de3; HEAD 12aad10ddc58a633a75f3463ba0ac37f8b2f3be5 (the single task commit, given by the parent worker and confirmed with `git diff 30aab8a 12aad10 --stat`).
- Source/test snapshot identifier (including uncommitted inputs): agents.py blob 28e21bf9ea357397d2e05667c600f5760b0b33db (unchanged); tests/test_chore_runner.py blob e4a2a880639cd908bc5674edb8db4b69adad6165 (uncommitted additions).
- Exact included files; renamed/deleted/excluded files and reasons: in scope: `agents.py`. Excluded: `.taskcheck` (configuration: a test list) and `tests/test_chore_runner.py` (test file). No renames or deletions.
- Provider/version, command, working directory, and test selection: none (no provider configured).
- Run start/completion time and exit status: N/A for coverage. `sh .taskcheck` exited 0 (run times were not captured; `date` was not permitted).
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A
- Final run after latest test additions and production fixes: yes for tests (`.taskcheck` passed on the final test blob). No coverage run.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `agents.py` | N/A (not measured) | N/A | N/A | N/A |

Manual behaviour coverage of the changed code, by reading each changed branch against the tests:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `agents.py` cmd_run capacity refusal (`tasks.chore_refusal` -> `ready = []`) | chores only with spare capacity | `ChoreCapacityReached` added |
| `agents.py` cmd_run `no_chore = None if mine` | a running chore is not interrupted | `HeldChoreResumedOverBudget` added |
| `agents.py` drain() merge `{**old, **rl, "at": ...}` | the latest numbers per window, persisted | `LimitsMergedAcrossEvents` added |
| `agents.py` cmd_run "no chore ready, waiting for the ones in progress" (idle 60) and the later exit | exit when no chore is ready or in progress | `WaitsForChoreInProgressElsewhere` added |
| `agents.py` cmd_run `required_running` (blocked ignores chores) | blocked detection ignores chores | `BlockedRequiredWhileChoreRuns` added |
| `agents.py` cmd_status `except ValueError` | `status` with an unreadable status file | `test_status_survives_missing_or_unreadable_numbers` added |
| `agents.py` cmd_run startup `except (OSError, ValueError, AttributeError)` on a corrupt status file | robustness | Not tested. A missing file is exercised by every runner test, a corrupt file is not. See TW-1. |
| `agents.py` TASK_NO_CHORES set while a required task is open and over budget, then a required task finishes in the same loop | edge timing | Gap left: covered indirectly by `RequiredNeverGated`. Exercising the 300 s re-check transition to "allowed" would need a test longer than 5 min, so it was left out. |

## Unable to test

- The 300 s re-check reaching "allowed" once the pace improves (from over pace to taking a chore): it needs a wait of more than 300 s or a clock the runner doesn't expose. The 60 s re-check path is tested instead (`WaitsForChoreInProgressElsewhere`). Follow-up optional.
- Real Claude Code `rate_limit_event` output: the tests use synthetic lines in the format from tasks/chore-tier.md Notes. No real account was used.
- Per-test pass counts: they couldn't be captured because direct `python3` runs are not permitted here, and `.taskcheck` hides output on success.

## Summary

Tests added and all validation passed. No production defect violates the acceptance criteria. Two low-severity robustness observations (TW-1, TW-2) are left to the parent worker to decide on. Coverage could not be measured: the project has no coverage tooling.
