---
title: Chore tier: optional tests/refactors on an extras branch
status: done
owner: dell26/agent-1
deps: [chore-kind, chore-extras, chore-runner, chore-dashboard]
prio: 2
lease_until: 
subtasks: chore-kind, chore-extras, chore-runner, chore-dashboard
releases: 0
extended: 
---
## Goal

Let agents use leftover time and tokens for useful, low-risk work (extra test coverage, small
behaviour-preserving refactors) without ever competing with necessary tasks or putting `main` at risk.
Such "chores" land on a separate long-lived `extras` branch, never on `main`. `main` alone means
"our stuff works"; `extras` is an optional extra that humans can review and take all, some or none of.

## Acceptance criteria

Tier and priority
- [x] Tasks can be marked as chores (`kind: chore` in the front matter; `tasks.py new <id> "<title>" --chore`).
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_chores.py (test_new_chore_writes_kind_and_is_chore_reads_it) on main 03b5de9 -> 18 tests OK
- [x] `ranked()` / `next` / `claim` without id offer a chore only when no required (non-chore) task is ready.
      A required task always ranks above every chore, whatever their `dependents`/`prio`.
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_chores.py (ready_required_task_hides_every_chore, required_task_ranks_above_chores_whatever_prio_and_dependents, claim_without_id_takes_a_chore_when_nothing_required_is_ready) -> OK
- [x] Chores are ignored by the runner's "all tasks done, exiting" check and by the "blocked" detection
      (`agents.py` main loop). Required progress in `status`, `list` and `BOARD.md` excludes them; chores are
      listed in their own section.
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_chore_runner.py (exits_as_all_done, reports_blocked, takes_chore_instead_of_waiting) + tests/test_chores.py test_status_list_and_board_keep_chores_apart + tests/test_board_limits.py -> all OK; python tasks.py status prints 'required done: 9/23'
- [x] Capacity: at most half of the active agents (rounded down, at least 1) hold a chore at the same time,
      so there is always spare capacity when required tasks become ready. Chores may be taken while an agent
      would otherwise sit in "waiting for dependencies to finish". No human setting is needed for any of this.
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_chores.py (cap_is_half_of_active_agents_rounded_down, three_agents_allow_one_chore, no_known_agent_counts_as_one) + tests/test_chore_runner.py (waits_at_capacity, takes_chore_instead_of_waiting) -> OK

Token budget (automatic, no configuration)
- [x] The runner records the latest `rate_limit_event` from each session's stream-json output
      (`rate_limit_info.unifiedWindows.{five_hour,seven_day}.{utilization,resetsAt}`) and publishes it with its
      status, so `agents.py status` and the dashboard show per agent: utilization of each window, time to reset.
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_chore_runner.py (test_parse, latest_numbers_per_window, status_prints_windows_and_time_to_reset) -> OK; dashboard: tests/test_board_limits.py OK here, Angular view per chore-dashboard #2 evidence (firefox headless screenshot)
- [x] Before taking a new chore, the runner checks its own account's numbers. For each window:
      `elapsed = 1 - time_to_reset / window_length`. A chore is allowed only if, in both windows,
      utilization <= elapsed (we are on or under pace, so the tokens would otherwise expire unused) and
      utilization <= 1 - reserve, where reserve = 25% while required tasks are still open, 5% once they are all
      done. Required tasks are never gated by this.
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_chore_runner.py (under_pace_is_allowed 0.02@10%, over_pace_is_not 0.60@40%, reserve_while_required_open 0.80, seven_day_window_counts_too, reserve boundaries, required_task_taken_and_session_told_no_chores) -> OK
- [x] No numbers yet (no session run so far on this account): chores are allowed, still under the capacity cap.
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_chore_runner.py test_no_numbers_is_allowed -> OK
- [x] A running chore is not interrupted when the numbers change; the check applies only to taking the next one.
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_chore_runner.py (resumes_the_chore_without_no_chores_verdict, over_pace_after_a_chore_waits_instead_of_taking_the_next) -> OK
- [x] Once all required tasks are done, a runner that may not take a chore (cap, pace or reserve) waits and
      re-checks (pace improves as the window runs out); it exits when no chore is ready or open.
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_chore_runner.py (waits_then_exits_when_the_chore_is_done, takes_the_chore_and_exits, exits_as_all_done, stops_without_taking_the_chore) -> OK

The extras branch
- [x] `done` on a chore targets `extras`, not `main`: it creates `extras` from `main` if it does not exist,
      merges the latest `origin/main` into `extras`, then merges the chore as **one merge commit per chore**
      (so it can be reverted or cherry-picked on its own), runs `.taskcheck` on the result and pushes `extras`.
      Only `main` → `extras` merging, never automatically back.
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_extras.py (done_on_chore_creates_extras_and_leaves_main_without_its_code, each_chore_is_one_merge_commit_and_main_is_merged_in_first) -> 33 tests OK
- [x] Before marking a chore done, `done` runs the check several times (default 3, configurable) and refuses if
      any run fails, so flaky tests don't reach `extras`.
  - verified (2026-12-08 08:00+0100 by dell26/agent-1): python3 -I tests/test_extras.py (check_runs_three_times_by_default_and_is_configurable, a_flaky_check_refuses_and_nothing_moves, chore_checks_setting) -> OK
- [x] A chore's work never reaches `main`: `done` for chores never pushes `main`. The task-file status change
      (the chore's `status: done`) still goes to `main` like any other board change.
  - verified (2026-12-08 08:01+0100 by dell26/agent-1): python3 -I tests/test_extras.py (done_on_chore_creates_extras_and_leaves_main_without_its_code, task_files_committed_by_a_chore_go_to_main_not_only_extras) -> OK
- [x] `tasks.py status` shows how far `extras` is ahead of `main` (number of chores, changed files) and how
      many chores have been merged into `extras`.
  - verified (2026-12-08 08:01+0100 by dell26/agent-1): python3 -I tests/test_extras.py test_status_shows_extras_ahead_of_main -> OK
- [x] `repos sync` publishes `main` only (unchanged behaviour); publishing `extras` is left to humans.
  - verified (2026-12-08 08:01+0100 by dell26/agent-1): python3 -I tests/test_extras.py test_repos_sync_publishes_main_only -> OK

Agent guidance
- [x] `AGENTS.md` gets a short "Chores" section: chores never before required work; behaviour-preserving only;
      no public API/signature changes; small diffs with concrete acceptance criteria (no "improve module X");
      if a new test reveals a bug, don't fix it in the chore: file a task (or record it with `assume`);
      while on a real task, write noticed improvements down as chores (`new --chore`) instead of doing them.
  - verified (2026-12-08 08:01+0100 by dell26/agent-1): read AGENTS.md '## Chores' (line 33): never before required work, behaviour-preserving, no API/signature changes, small concrete diffs, bug -> new task/assume, new --chore while on a task -> present
- [x] Tests for the tier ranking, the exit logic ignoring chores, `done` targeting `extras`
      (including the one-merge-commit-per-chore shape), the capacity cap, and the pace/reserve rule
      (fed with recorded `rate_limit_event` lines, e.g. utilization 0.02 at 10% elapsed -> allowed,
      0.60 at 40% elapsed -> not allowed, 0.80 with required tasks open -> not allowed).
  - verified (2026-12-08 08:01+0100 by dell26/agent-1): python3 -I tests/test_chores.py (18) + tests/test_extras.py (33) + tests/test_chore_runner.py (44) + tests/test_board_limits.py -> all OK on main 03b5de9

## Notes

- Why a branch and not main: flaky tests or a bad refactor can't break `.taskcheck` for required tasks, and
  refactor conflicts are only ever resolved on the extras side. Tests will usually merge back easily;
  refactors are where a final merge into main can hurt, so keep them small.
- Chosen over per-chore `extra/<id>` branches: one branch kept current with main avoids dozens of branches going
  stale independently, and one merge commit per chore keeps the pick-and-choose flexibility.
- Budget is deliberately automatic: humans shouldn't have to size it. Pace rule idea: tokens left in a window
  expire at reset, so spending them on chores when we are under pace costs nothing; the reserve keeps room for
  required work that may still become ready. Verified with Claude Code 2.1.284: stream-json emits
  `{"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "rateLimitType": "five_hour",
  "unifiedWindows": {"five_hour": {"utilization": 0.02, "resetsAt": 1790719800}, "seven_day": {...}}}}`.
  Other agent CLIs (`--cmd`) may not emit it: treat that as "no numbers".
- Open for humans: whether `extras` should also be published to the original repos, and whether refactors
  should be allowed at all or only tests to begin with.
- split by dell26/agent-1: into chore-kind, chore-extras, chore-runner, chore-dashboard. No code yet: surveyed tasks.py/agents.py/board.py/dashboard; the task (tier ranking, capacity cap, runner token budget, done->extras, status/board/dashboard, AGENTS.md, tests) is several hours of work, so it is split along the tasks.py / done / runner / dashboard seams with an interface contract (is_chore, TASK_NO_CHORES, chore_cap) in the subtask goals. Once they are done, this task is only integration: merge what is left on wip/chore-tier (if anything), verify the acceptance criteria end to end, done.
- ASSUMPTION (2026-12-08 08:01+0100 by dell26/agent-1): Integration-only: all code landed via subtasks chore-kind/extras/runner/dashboard, each with test-writer/code-reviewer reports in reviews/; no wip/chore-tier existed and wip/chore-extras is behind main, so no code was written and the helpers were not re-run on an empty diff (no docs/QUALITY.md gate)
- done by dell26/agent-1: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 294s on d0a4a9292; criteria verified 16/16
