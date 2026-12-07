# Code Review

Date: 2026-12-07

Task: chore-runner - runner token budget and exit logic for chores

Scope: `git diff 30aab8a 12aad10` (agents.py, tests/test_chore_runner.py, .taskcheck), read against the chore helpers in tasks.py from the finished task chore-kind (is_chore, no_chores, required_ready, chore_cap, chore_refusal, ranked, offered, skipped)

Requirements:
- tasks/chore-runner.md acceptance criteria 1-4 and recorded assumptions
- tasks/chore-tier.md "Token budget" criteria and Notes (rate_limit_event format)
- AGENTS.md (task protocol, chores, evidence)
- Parent worker instructions (focus: main-loop control flow, stream-json parsing robustness, test quality)

Git range:
- Branch: main
- HEAD: 12aad10
- Base/start: 30aab8a7b31afda5d4ac651f9576a4465a076de3
- Commits reviewed: 1 (12aad10)

Summary: 0 P0, 0 P1, 2 P2, 3 P3

Verification note: the reviewer could not run `.taskcheck` or the tests in this sandbox, because Bash permission was denied for the run. The findings below come from reading the code. `python tasks.py verify chore-runner` currently shows all four criteria unverified. The parent must record the evidence before `done`.

Criteria assessment (from the code):
- #1 Met. `rate_limits()` parses the event. `drain()` merges each window into `status["limits"]`. `publish()` writes the limits into the status, and `cmd_status` prints a `tokens:` line.
- #2 Met. `chore_budget()` implements the elapsed/pace/reserve rule and is applied only when `mine` is empty. TASK_NO_CHORES only removes chores from `ranked()`. When there are no numbers, the result is None.
- #3 Met for the normal cases. The exit check, hold check and blocked check now use required tasks only, and a ready chore keeps the runner from waiting for deps. See CR-1 for a case where the runner never exits.
- #4 Met. The three named data points are covered by PaceReserve and RequiredNeverGated, and the exit logic by ChoreAfterRequiredDone and OnlyChoresBlocked. See CR-2 for the gaps.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | Runner never exits when the only ready chores are skipped on this machine (TASK_SKIP_TOUCHES)**
    - File: `agents.py:738`, `agents.py:792`
    - Category: Correctness
    - Problem: `chores_left` uses `t["ready"]`, which ignores `tasks.skipped()`. `ranked()` (tasks.py:326) leaves out tasks that touch TASK_SKIP_TOUCHES paths. Take a machine where all required tasks are done and every remaining chore touches a skipped path. Then `chores_left` is True, `ready` is `[]` and `no_chore` is None. The runner logs "no chore ready, waiting for the ones in progress" and runs `idle(60)` forever, even though no chore is in progress and none can ever be taken here. Before this change, the same board ended in the "blocked" exit.
    - Why it matters: Criterion 3 says the runner "exits when no chore is ready or in progress". On a machine with TASK_SKIP_TOUCHES, the runner never finishes, and the status keeps showing a misleading message.
    - Suggested fix: Compute `chores_left` from chores this machine can take: `t["ready"] and not tasks.skipped(t)`, or `status == "in_progress"`. A chore that is in progress elsewhere can still keep the runner waiting. Add a runner test with TASK_SKIP_TOUCHES set and a skipped-only chore.

- [ ] **CR-2 | Missing tests for the new blocked-exit and not-interrupted paths**
    - File: `tests/test_chore_runner.py:263` (closest existing case); behavior at `agents.py:798-811`, `agents.py:745`
    - Category: Tests
    - Problem: These changed paths have no test:
        - (a) The "blocked" exit when required work is left, none of it is ready or running, nothing is on hold, and another agent's chore is in progress. The old code waited in this case; the new code must exit "blocked". Only the hold variant is tested (RequiredBlockedChoreRunning).
        - (b) All required tasks are done, budget allows, a chore is in progress elsewhere, and no chore is ready. The runner should wait ("waiting for the ones in progress") and exit once that chore is done.
        - (c) "A running chore is not interrupted". This would be a runner that already holds a chore and has over-pace numbers seeded. It should still resume the chore, with TASK_NO_CHORES empty in the session.
        - (d) A ready chore refused for capacity (`chore_refusal`) leads to a wait, not to a session.
    - Why it matters: Criterion 3 explicitly changes the blocked detection, and criterion 2 requires non-interruption. A regression in these branches would go unnoticed. (a) is a direct behavior change from the previous code.
    - Suggested fix: Add ChoreRunner subclasses for (a)-(c), and if practical (d). Reuse the existing `before_start` claim/hold helpers. For (c), assert on the `seen.txt` row of the resumed chore.

## P3 Low

- [ ] **CR-3 | rate_limits() can raise on an out-of-range resetsAt**
    - File: `agents.py:200`, `agents.py:202`
    - Category: Quality
    - Problem: `json.loads` accepts `1e400` and `Infinity`, and `int(float("inf"))` raises OverflowError. That exception is not in the caught tuple `(ValueError, TypeError, AttributeError)`. It would escape from `drain()` and end `cmd_run` while the session child is still running. A NaN utilization is accepted and then compares as "allowed".
    - Why it matters: The function is documented as tolerant of other output. In practice the line comes from the CLI, so the risk is low, but this is untrusted input.
    - Suggested fix: Add OverflowError to the caught exceptions. Optionally, accept only finite numbers (`math.isfinite`).

- [ ] **CR-4 | Persisted limits of the wrong shape crash the loop or status**
    - File: `agents.py:559`, `agents.py:216`, `agents.py:237`, `agents.py:852`, `agents.py:415-419`
    - Category: Quality
    - Problem: Startup accepts any truthy `limits` value from `logs/<agent>.status.json`. Some valid-JSON values would then crash the runner:
        - a list: `.get` in `chore_budget` raises AttributeError, and `{**list}` in drain raises TypeError;
        - a window dict without `resetsAt` or `utilization`: KeyError.
      This crash happens on every restart, because the file is read again. `cmd_status` has the same problem for `limits_line`, and for a top-level non-dict (`sj.get`).
    - Why it matters: Stored state read back must not break startup. The runner writes this file itself, so this only happens after manual edits or a future format change.
    - Suggested fix: When loading, keep only `LIMIT_WINDOWS` entries that are dicts with numeric `utilization` and `resetsAt`. Otherwise use None.

- [ ] **CR-5 | `status` shows expired windows as "reset in 0h00m" with the old utilization**
    - File: `agents.py:234-238`
    - Category: Quality
    - Problem: `limits_line` prints windows whose `resetsAt` has passed, for example a stopped agent's "5h 97% (reset in 0h00m)". `chore_budget` treats such a window as having no numbers.
    - Why it matters: The display contradicts the gating rule and suggests that the account is exhausted.
    - Suggested fix: Skip expired windows in `limits_line`, or mark them, for example "5h reset (no numbers yet)".

## Review conclusion

Material issues found; fix before completing the task. CR-1 is a case where criterion 3 is not met on machines with TASK_SKIP_TOUCHES, and CR-2 is a test gap in the changed control flow. The P3 items are optional hardening.
