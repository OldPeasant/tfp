# Test Report

Date: 2026-12-07

Task: chore-runner - runner token budget and exit logic for chores

Scope: the final task code at HEAD ddaee38a9f8d3b6a82fda0ee030b33494c2ad66e on base 30aab8a7b31afda5d4ac651f9576a4465a076de3 (`git diff 30aab8a ddaee38`). The task-owned commits are 12aad10 (implementation), 7f19406 (the earlier test-writer tests and reports) and ddaee38 (fixer). The parent worker supplied them and `git log` confirmed them. This pass focuses on the fixer delta `git diff 7f19406 ddaee38`: `agents.py` gains limit_window/clean_limits, rate_limits keeps valid windows per window, startup cleans persisted limits, cmd_status tolerates a non-dict status JSON, limits_line shows expired windows as "reset", and chores_left ignores skipped chores. The delta also adds tests in `tests/test_chore_runner.py` and the `env_extra` hook in `tests/test_overbudget.py`. This run's uncommitted additions to `tests/test_chore_runner.py` are included too.

Requirements:
- tasks/chore-runner.md acceptance criteria and Notes (assumptions: an expired window doesn't restrict; limits are merged per window and persisted; capacity refusals stay out of TASK_NO_CHORES; re-checks every 300 s / 60 s)
- reviews/chore-runner/fixes.md (findings CR-1, CR-3, CR-4, CR-5, TW-1, TW-2 and the intended fixed behaviour)
- AGENTS.md, and the parent worker's instructions for this re-run

## Test files changed

- `tests/test_chore_runner.py` (uncommitted, additions only; no existing test changed)

## Tests added or updated

Count: 3 new test methods. They fill the gaps left by the fixer's tests:

- `PaceReserveEdges.test_limits_line_reset_exactly_now_and_both_expired` (unit, CR-5): a window with `resetsAt == now` and another already past both show as "reset" ("5h reset, 7d reset"). `chore_budget` agrees that they don't restrict, so the status line and the gating rule match at the boundary.
- `PartlyCorruptSeededLimits.test_valid_window_still_gates` (runner, CR-4): the seeded status.json holds a valid over-pace five_hour window and `"seven_day": "x"`. The malformed window is dropped, but the valid window still gates the chore: "no chore for now ... over pace" is logged, the runner keeps waiting, no session starts, c stays todo, and there is no traceback. Without this test, the fix could drop all persisted numbers whenever one window is bad, and it would still pass.
- `NonDictSeededStatus.test_takes_the_chore_and_exits` (runner, CR-4): a logs/agent-1.status.json that is valid JSON but not an object (`[1, 2]`) counts as "no numbers" at runner startup (the `AttributeError` path in the cmd_run load). The chore is taken with an empty TASK_NO_CHORES and finished, the runner exits with "all tasks done, exiting", and there is no traceback.

The fixer's tests were checked against the fixed code and kept unchanged:
- CR-1: `OnlySkippedChoreLeft`. It doesn't pass vacuously: if the `touches: [android]` edit failed, the fake agent would claim c and `seen()` would not be empty.
- CR-3/TW-2: `test_parse_ignores_non_finite_numbers_per_window`
- CR-4/TW-1: `test_clean_limits_keeps_only_well_formed_windows`, `CorruptSeededLimits`, and the extended `test_status_survives_missing_or_unreadable_numbers`
- CR-5: `test_limits_line_expired_window_shows_reset`

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: record the latest rate_limit_event, publish it as `limits`, `status` shows utilization and time to reset | `test_parse`, `test_limits_line`, `test_parse_skips_incomplete_and_unknown_windows`, `test_parse_ignores_non_finite_numbers_per_window`, `test_limits_line_single_window`, `test_limits_line_expired_window_shows_reset`, `test_limits_line_reset_exactly_now_and_both_expired`, `test_time_left`, `ChoreAfterRequiredDone`, `ChoreWithMoreLeft`, `LimitsMergedAcrossEvents`, `test_status_prints_windows_and_time_to_reset`, `test_status_survives_missing_or_unreadable_numbers` | `sh .taskcheck` | Pass |
| AC2: pace/reserve rule in both windows, 25%/5% reserve, required tasks never gated, no numbers -> allowed, a running chore is not interrupted | `PaceReserve.*`, `PaceReserveEdges.*` (including `test_clean_limits_keeps_only_well_formed_windows`), `SeededOverPace`, `RequiredNeverGated`, `HeldChoreResumedOverBudget`, `CorruptSeededLimits`, `PartlyCorruptSeededLimits`, `NonDictSeededStatus` | `sh .taskcheck` | Pass |
| AC3: chores ignored by the exit and blocked checks, chores taken while waiting for deps, waits and re-checks once all required are done, exits when no chore is ready or in progress | `ChoreWhileWaitingForDeps`, `OnlyChoresBlocked`, `RequiredBlockedChoreRunning`, `ChoreWithMoreLeft`, `WaitsForChoreInProgressElsewhere`, `BlockedRequiredWhileChoreRuns`, `ChoreCapacityReached`, `FrozenWithChoreReady`, `FinishFlagWithChoreReady`, `FinishWhileWaitingForBudget`, `OnlySkippedChoreLeft` | `sh .taskcheck` | Pass |
| AC4: tests on recorded lines (0.02@10% allowed, 0.60@40% not, 0.80 with required open not) and on the exit logic | `test_under_pace_is_allowed`, `test_over_pace_is_not`, `test_reserve_while_required_open`, plus the AC3 exit tests | `sh .taskcheck` | Pass |

## Focused test execution

Command:

`python3 -I tests/test_chore_runner.py` was not permitted in this sandbox. Only `sh .taskcheck` is pre-approved, so the focused file ran only as part of it. `.taskcheck` discards a passing file's output, so per-test counts were not captured. A failing file prints `FAIL tests/test_chore_runner.py` and its traceback tail, then exits 1.

Result:

Pass (from the `.taskcheck` run below)

## Full test execution

Command:

`sh .taskcheck` in /home/eric/work/tfp-agents/agent-1. It runs `tests/test_skip_touches.py`, `test_sync_merge.py`, `test_assumptions.py`, `test_done_gate.py`, `test_wip_backup.py`, `test_quality_gate.py`, `test_overbudget.py`, `test_chores.py`, `test_chore_runner.py` and `tests/test_publish.sh`.

Result:

Pass: no output and no `FAIL` line. It ran once, on the final test file (blob d51b3a448a67f9d8496c93cbdbe66d16755ca35b) and production agents.py at ddaee38 (blob 548ac84965bff8982700a764e06f14c1cff9d950).

## .taskcheck

Result:

Pass (same run as above)

## Bugs found

None. The fixed behaviour (CR-1, CR-3, CR-4, CR-5, TW-1, TW-2) works as fixes.md describes, and the new tests pass against it. No production defect violates the acceptance criteria.

## Coverage

Status: unavailable. The project is stdlib-only and has no coverage tool configured (no coverage.py or equivalent in the repo or in `.taskcheck`). Installing or configuring one is outside this helper's authority.

Metric: whole-file coverage of task-changed production files was not measured.
Changed-line coverage: not measured (no tooling).

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-runner; base 30aab8a7b31afda5d4ac651f9576a4465a076de3; HEAD ddaee38a9f8d3b6a82fda0ee030b33494c2ad66e. The task commits are 12aad10, 7f19406 and ddaee38. The parent worker supplied them and `git log` / `git diff 7f19406 ddaee38 --stat` confirmed them.
- Source/test snapshot identifier (including uncommitted inputs): agents.py blob 548ac84965bff8982700a764e06f14c1cff9d950 (matches HEAD); tests/test_chore_runner.py blob d51b3a448a67f9d8496c93cbdbe66d16755ca35b (uncommitted additions from this run); tests/test_overbudget.py blob eee526712cb8c62a3c0f95e69a1db82c502c1249. `reviews/chore-runner/review.md` was also uncommitted-modified in the working tree. This helper didn't make that change (presumably the code-reviewer's concurrent re-run), and it doesn't affect tests.
- Exact included files; renamed/deleted/excluded files and reasons: in scope: `agents.py`. Excluded: `.taskcheck` (configuration: a test list), `tests/*` (test files), `reviews/*` (reports). No renames or deletions.
- Provider/version, command, working directory, and test selection: none (no provider configured).
- Run start/completion time and exit status: N/A for coverage. `sh .taskcheck` passed (no FAIL output). Run times were not captured because extra shell commands are not permitted.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A for coverage. The test run used the snapshot above.
- Final run after latest test additions and production fixes: yes for tests (`.taskcheck` passed on ddaee38 plus the final test blob). No coverage run.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `agents.py` | N/A (not measured) | N/A | N/A | N/A |

Manual behaviour coverage of the fixer's changes, by reading each changed branch against the tests:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `agents.py` limit_window: KeyError/ValueError/TypeError/OverflowError and non-finite values | a bad window must not crash parsing or poison the others | covered by `test_parse_ignores_non_finite_numbers_per_window` and `test_clean_limits_keeps_only_well_formed_windows` |
| `agents.py` clean_limits: a non-dict input, and partial output | malformed persisted limits count as no numbers, and valid windows are kept | unit tests above, plus `PartlyCorruptSeededLimits` (added: a valid window still gates at runner level) |
| `agents.py` cmd_run startup `clean_limits(json.loads(...).get("limits"))` and `except AttributeError` | the runner survives a corrupt status.json | `CorruptSeededLimits` (bad windows), `NonDictSeededStatus` (added: top-level list) |
| `agents.py` cmd_status `sj if isinstance(sj, dict) else {}` | `status` survives a non-dict status.json | `test_status_survives_missing_or_unreadable_numbers` (`[1, 2]`) |
| `agents.py` limits_line `resetsAt <= now` -> "reset" | `status` agrees with the gating rule for expired windows | `test_limits_line_expired_window_shows_reset`, `test_limits_line_reset_exactly_now_and_both_expired` (added: the boundary and both windows expired) |
| `agents.py` cmd_run chores_left `ready and not tasks.skipped(t)` | the runner exits when the only ready chores are skipped here | `OnlySkippedChoreLeft` |
| `agents.py` chores_left: a skipped chore that is `in_progress` elsewhere still keeps the runner waiting | intended by fixes.md (in-progress chores count regardless of skip) | Gap left. The general in-progress wait is covered by `WaitsForChoreInProgressElsewhere`. The skipped-and-in-progress combination isn't specified in the acceptance criteria, and testing it costs another runner of 60 s or more. |
| `agents.py` 300 s re-check reaching "allowed" once the pace improves | edge timing | Gap left (unchanged from the earlier report): it needs a wait of more than 300 s or an injectable clock. |

## Unable to test

- The 300 s re-check reaching "allowed" once the pace improves: it needs a wait of more than 300 s or a clock the runner doesn't expose. The 60 s re-check path is tested (`WaitsForChoreInProgressElsewhere`). Follow-up optional.
- Real Claude Code `rate_limit_event` output: the tests use synthetic lines in the format from tasks/chore-tier.md Notes. No real account was used.
- Per-test pass counts: direct `python3` runs are not permitted here, and `.taskcheck` hides output on success.

## Summary

Tests added and all validation passed. The fixer's changes (CR-1, CR-3, CR-4, CR-5, TW-1, TW-2) are covered by tests. Three tests were added for the remaining gaps: a valid window kept beside a bad one still gates, a non-dict status.json at runner startup, and the "reset" boundary. No production defects were found. Coverage could not be measured: the project has no coverage tooling.
