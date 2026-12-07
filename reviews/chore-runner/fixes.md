# Fix Report

Date: 2026-12-07

Task: chore-runner - runner token budget and exit logic for chores

Scope: current task; findings CR-1 to CR-5 from reviews/chore-runner/review.md and TW-1, TW-2 from reviews/chore-runner/tests.md, at HEAD 7f19406

## Fixed findings

### CR-1 — Runner never exits when the only ready chores are skipped on this machine (TASK_SKIP_TOUCHES)

Files changed:
- `agents.py`
- `tests/test_overbudget.py`
- `tests/test_chore_runner.py`

Problem:
`chores_left` in cmd_run counted a ready chore as left even when it touches a TASK_SKIP_TOUCHES path. `ranked()` never offers such a chore, so once all required tasks were done the runner waited with `idle(60)` forever.

Fix:
`chores_left` now counts only chores that are `ready and not tasks.skipped(t)`, or `in_progress`. A chore in progress elsewhere still keeps the runner waiting. Test hook: `Runner.env_extra` (tests/test_overbudget.py) adds variables to the runner's environment after the TASK* variables are stripped. New runner test `OnlySkippedChoreLeft`: chore c touches `android`, and the runner has `TASK_SKIP_TOUCHES=android`. The runner exits with "all tasks done, exiting", does not log "waiting for the ones in progress", starts no session, and c stays todo.

Validation:
- `sh .taskcheck` — Pass

### CR-3 / TW-2 — rate_limits() can raise on an out-of-range resetsAt; one bad window drops the whole event

Files changed:
- `agents.py`
- `tests/test_chore_runner.py`

Problem:
`int(float("inf"))` raised OverflowError, which was not caught. NaN utilization was accepted. One unparseable window made the whole event return None.

Fix:
New `limit_window(w)` parses one window: float utilization and resetsAt, catching KeyError, ValueError, TypeError and OverflowError, and rejecting non-finite values. New `clean_limits(limits)` keeps only the well-formed LIMIT_WINDOWS of a dict, or returns None. `rate_limits` now returns `clean_limits(unifiedWindows)`, so a bad window is dropped and a valid other window is kept. New unit test `test_parse_ignores_non_finite_numbers_per_window` covers 1e400, Infinity, NaN, "n/a", a list resetsAt, and non-dict windows next to a valid seven_day window, plus an inf-only event.

Validation:
- `sh .taskcheck` — Pass

### CR-4 / TW-1 — Persisted limits of the wrong shape crash the loop or status

Files changed:
- `agents.py`
- `tests/test_chore_runner.py`

Problem:
Limits loaded from logs/<agent>.status.json were not validated. A window without `resetsAt`, or a non-dict value, raised KeyError, AttributeError or TypeError in `chore_budget`, in drain, or in `limits_line`. A top-level non-dict status file crashed `agents.py status` (`sj.get`).

Fix:
At runner startup, loaded limits go through `clean_limits`, so anything malformed counts as "no numbers". `limits_line` formats only `clean_limits(limits)`. `cmd_status` replaces a non-dict status JSON with `{}`. New tests:
- `test_clean_limits_keeps_only_well_formed_windows` (unit: clean_limits, limits_line, chore_budget on bad shapes);
- runner test `CorruptSeededLimits`: seeded `{"five_hour": {"utilization": 0.99}, "seven_day": "x"}`. The chore is taken with an empty TASK_NO_CHORES and finished, and the runner exits.
- `test_status_survives_missing_or_unreadable_numbers` is extended with a top-level list, `limits: [1]`, and a window without resetsAt.

Validation:
- `sh .taskcheck` — Pass

### CR-5 — `status` shows expired windows with their old utilization

Files changed:
- `agents.py`
- `tests/test_chore_runner.py`

Problem:
`limits_line` printed a window whose resetsAt had passed as e.g. "5h 97% (reset in 0h00m)". `chore_budget` treats such a window as having no numbers.

Fix:
An expired window is shown as "5h reset" (or "7d reset"), with no utilization, which matches the gating rule. New unit test `test_limits_line_expired_window_shows_reset`.

Validation:
- `sh .taskcheck` — Pass

## Not fixed

### CR-2 — Missing tests for the new blocked-exit and not-interrupted paths

Status:
Invalid (already covered; no code change needed)

Reason:
The test-writer's additions at HEAD 7f19406 already cover all four cases in tests/test_chore_runner.py:
- (a) blocked exit with required work left and another agent's chore running: `BlockedRequiredWhileChoreRuns` (cyclic required deps, chore c claimed by x/agent-9, asserts "blocked/cyclic" and the state `blocked`);
- (b) waiting for a chore in progress elsewhere, then exiting: `WaitsForChoreInProgressElsewhere`;
- (c) a held chore resumed although over pace, with TASK_NO_CHORES empty: `HeldChoreResumedOverBudget`;
- (d) capacity refusal leads to waiting, not a session: `ChoreCapacityReached`.

## Validation summary

Focused tests:
- Running `python3 -I tests/test_chore_runner.py` directly is not permitted in this sandbox. The focused file ran as part of `.taskcheck`.

Full test suite:
- `sh .taskcheck` (all files in tests/ listed there, including test_chore_runner.py, test_overbudget.py and test_publish.sh) — Pass (exit 0, no output). It ran once, after all the changes.

Lint/type-check/build:
- Not applicable (stdlib-only project, no lint configured)

`.taskcheck`:
- Pass

Remaining unresolved findings:
0

## Final status

All validated findings fixed and validation passed.
