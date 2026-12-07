# Code Review

Date: 2026-12-07

Task: chore-runner - runner token budget and exit logic for chores

Scope: `git diff 30aab8a ddaee38 -- agents.py tests .taskcheck` (agents.py, tests/test_chore_runner.py, tests/test_overbudget.py, .taskcheck). The chore helpers in tasks.py from the finished task chore-kind were read for context: is_chore, skipped, ranked, chore_refusal, offered and analyze. Reviewed revision: ddaee38. This is a re-review after the test-writer commit (7f19406) and the fixer commit (ddaee38), which addressed CR-1..CR-5 of the earlier review at 12aad10.

Requirements:
- tasks/chore-runner.md acceptance criteria 1-4 and the recorded assumptions
- tasks/chore-tier.md (parent): "Token budget" criteria and Notes (rate_limit_event format)
- AGENTS.md (task protocol, chores, evidence, quality gate)
- Parent worker instructions: verify the fixes and look for new issues
- reviews/chore-runner/fixes.md (the fixer's claims, checked against the code)

Git range:
- Branch: main
- HEAD: ddaee38
- Base/start: 30aab8a7b31afda5d4ac651f9576a4465a076de3
- Commits reviewed: 3 (12aad10, 7f19406, ddaee38)

Summary: 0 P0, 0 P1, 0 P2, 0 P3

Verification note: the sandbox denied this reviewer permission to run `sh .taskcheck`, so the findings below come from reading the code and tests. `python tasks.py verify chore-runner` still shows all four criteria unverified. The parent worker must run `.taskcheck` and record the evidence before `done`.

## Earlier findings: verification of the fixes

- **CR-1 (skipped-only chores kept the runner waiting): fixed.**
  - At `agents.py:754-755`, `chores_left` now counts a chore only if it is `ready and not tasks.skipped(t)`, or if it is `in_progress`. This matches what `tasks.ranked()` (tasks.py:326) can offer.
  - A chore in progress elsewhere still keeps the runner waiting. Criterion 3 requires this ("exits when no chore is ready or in progress").
  - The `OnlySkippedChoreLeft` test (tests/test_chore_runner.py:538) sets `TASK_SKIP_TOUCHES` through the new `Runner.env_extra` hook (tests/test_overbudget.py:141,153). The hook is applied after the TASK* variables are stripped. The test asserts the exit, the absence of the wait message, no session, and that c stays todo.
  - The frontmatter edit in the test, which inserts `touches: [android]` after `deps: []`, matches the format `tasks.py new` writes (tasks.py:751).
- **CR-2 (missing control-flow tests): resolved by the test-writer's tests.** All four cases are covered by runner-level tests that assert real behavior:
  - (a) `BlockedRequiredWhileChoreRuns` (line 513): blocked exit while another agent's chore runs. It asserts the state `blocked` and the absence of "waiting for others".
  - (b) `WaitsForChoreInProgressElsewhere` (line 495): the runner waits, then exits after the chore is completed and pushed.
  - (c) `HeldChoreResumedOverBudget` (line 385): with over-pace numbers seeded, the session resumes and `TASK_NO_CHORES` is empty.
  - (d) `ChoreCapacityReached` (line 433): the runner waits without starting a session, and the reason is "chore capacity reached".
- **CR-3 (OverflowError / NaN in rate_limits): fixed.**
  - `limit_window()` (`agents.py:201-207`) catches KeyError, ValueError, TypeError and OverflowError, and rejects non-finite values with `math.isfinite`.
  - Windows are parsed one by one, so a bad window no longer discards a valid other window.
  - `test_parse_ignores_non_finite_numbers_per_window` covers 1e400, Infinity, NaN, non-numeric values, list values and non-dict windows.
- **CR-4 (malformed persisted limits): fixed.**
  - At startup, the loaded value goes through `clean_limits` (`agents.py:575`). The AttributeError from a top-level non-dict is still caught.
  - `limits_line` formats only `clean_limits(limits)` (`agents.py:253`).
  - `cmd_status` replaces a status JSON that is not a dict with `{}` (`agents.py:434`).
  - Because `status["limits"]` is always clean or None, the merge in drain (`agents.py:869`) and `chore_budget` only ever see well-formed windows.
  - Tests: the unit test `test_clean_limits_keeps_only_well_formed_windows`, the runner test `CorruptSeededLimits`, and the extended `test_status_survives_missing_or_unreadable_numbers`.
- **CR-5 (expired windows shown with old usage): fixed.**
  - A window whose `resetsAt <= now` is shown as "5h reset" / "7d reset" (`agents.py:251`), which matches how `chore_budget` treats it.
  - Covered by `test_limits_line_expired_window_shows_reset`.

## Criteria assessment (from the code at ddaee38)

- #1 Met. `rate_limits()` parses the event, and `drain()` merges each window into `status["limits"]` and adds a timestamp `at`. `publish()` persists the limits, and `cmd_status` prints `tokens:` with the utilization and the time to reset. Tests: `ChoreAfterRequiredDone`, `LimitsMergedAcrossEvents` and `StatusShowsLimits`.
- #2 Met. `chore_budget()` implements the elapsed, pace and reserve rule, with a 25%/5% reserve. It is applied only when this agent holds no task (`mine` is empty), so a running chore is not interrupted. Required tasks are never gated: `TASK_NO_CHORES` only removes chores in `ranked()`. With no numbers, the chore is allowed.
- #3 Met. The exit, hold and blocked checks consider only required tasks. A ready chore is taken instead of waiting for dependencies (`ChoreWhileWaitingForDeps`). After all required tasks are done, the runner waits and re-checks (300 s or 60 s). It exits when no chore it could take is ready and none is in progress.
- #4 Met. `PaceReserve` covers the three named data points (0.02 at 10% allowed, 0.60 at 40% not allowed, 0.80 with required tasks open not allowed). The exit logic is covered by `ChoreAfterRequiredDone`, `OnlyChoresBlocked`, `OnlySkippedChoreLeft`, `WaitsForChoreInProgressElsewhere` and `BlockedRequiredWhileChoreRuns`. `.taskcheck` now includes tests/test_chore_runner.py.

No new issues were found in the fix commit. In particular:
- the new helpers are pure;
- the `math` import is used;
- `limits_line`'s `now` default works for `cmd_status`;
- the dropped `at` key on reload is not read anywhere;
- `env_extra` defaults to an empty dict, so the other Runner tests are unchanged.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

None.

## Review conclusion

No material issues found. Before running `done`, the parent worker must still run `.taskcheck` (this reviewer was not allowed to run it) and record the evidence for each criterion with `tasks.py verify`.
