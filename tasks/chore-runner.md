---
title: runner token budget and exit logic for chores
status: done
owner: dell26/agent-1
deps: [chore-kind]
prio: 2
parent: chore-tier
lease_until: 
---
## Goal
Part of `chore-tier` (Chore tier: optional tests/refactors on an extras branch), which was split.
Goal: agents.py takes chores only with spare capacity and spare tokens (see parent `chore-tier`, Notes for the
`rate_limit_event` format). The runner passes its verdict to sessions as `TASK_NO_CHORES=<reason>`.

## Acceptance criteria
- [x] The runner records the latest `rate_limit_event` of each session's stream-json output (`rate_limit_info.unifiedWindows.{five_hour,seven_day}.{utilization,resetsAt}`) and publishes it with its status (key `limits`), so `agents.py status` shows per agent the utilization of each window and the time to reset.
  - verified (2026-12-07 21:13+0100 by dell26/agent-1): sh .taskcheck at fba2841 (rebased on main 91d53b8; runs tests/test_chore_runner.py: test_parse, test_limits_line*, LimitsMergedAcrossEvents, test_status_prints_windows_and_time_to_reset, ...) -> exit 0, no FAIL
- [x] Pace/reserve rule before taking a new chore: per window `elapsed = 1 - time_to_reset / window_length`; allowed only if in both windows utilization <= elapsed and utilization <= 1 - reserve (25% while required tasks are open, 5% once all are done). Required tasks are never gated. No numbers yet -> allowed (still under the cap). A running chore is not interrupted.
  - verified (2026-12-07 21:13+0100 by dell26/agent-1): sh .taskcheck at fba2841 (tests/test_chore_runner.py PaceReserve.*, PaceReserveEdges.*, SeededOverPace, RequiredNeverGated, HeldChoreResumedOverBudget, CorruptSeededLimits) -> exit 0, no FAIL
- [x] Chores are ignored by the "all tasks done, exiting" check and the "blocked" detection; chores may be taken while the agent would otherwise wait for dependencies. Once all required tasks are done, a runner that may not take a chore waits and re-checks; it exits when no chore is ready or in progress.
  - verified (2026-12-07 21:13+0100 by dell26/agent-1): sh .taskcheck at fba2841 (real agents.py runner tests: ChoreWhileWaitingForDeps, OnlyChoresBlocked, WaitsForChoreInProgressElsewhere, ChoreWithMoreLeft, OnlySkippedChoreLeft, FinishWhileWaitingForBudget) -> exit 0, no FAIL
- [x] Tests fed with recorded `rate_limit_event` lines (0.02 at 10% elapsed -> allowed, 0.60 at 40% -> not, 0.80 with required tasks open -> not) and for the exit logic ignoring chores.
  - verified (2026-12-07 21:13+0100 by dell26/agent-1): sh .taskcheck at fba2841 (test_under_pace_is_allowed 0.02@10%, test_over_pace_is_not 0.60@40%, test_reserve_while_required_open 0.80, plus exit-logic runner tests) -> exit 0, no FAIL

## Notes
- Work done on `chore-tier` before the split is on `origin/wip/chore-tier` (if it exists): merge it first if your part builds on it.
- ASSUMPTION (2026-12-07 20:47+0100 by dell26/agent-1): A window whose resetsAt has passed is treated as 'no numbers' (doesn't restrict chores): the new window's utilization is unknown until the next rate_limit_event, and it starts near 0.
- ASSUMPTION (2026-12-07 20:47+0100 by dell26/agent-1): Recorded limits are merged per window (an event may name only one window) and persisted in logs/<agent>.status.json, so a restarted runner keeps gating by its last numbers until they reset. Capacity refusals are not put into TASK_NO_CHORES (tasks.py checks capacity itself); TASK_NO_CHORES carries only the token-budget verdict.
- ASSUMPTION (2026-12-07 20:47+0100 by dell26/agent-1): After all required tasks are done, a runner that may not take a chore re-checks every 300 s (token budget/capacity) or 60 s (chores only in progress elsewhere).
- done by dell26/agent-1: `for f in tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 188s on f03ed7835; criteria verified 4/4
