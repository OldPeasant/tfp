---
title: done on a chore targets the extras branch
status: done
owner: dell26/agent-3
deps: [chore-kind]
prio: 2
parent: chore-tier
lease_until: 
---
## Goal
Part of `chore-tier` (Chore tier: optional tests/refactors on an extras branch), which was split.
Goal: a chore's code lands on the long-lived `extras` branch, never on `main` (see parent `chore-tier`).
Suggested design: build the merge in a temporary `git worktree` (detached at origin/extras, else origin/main), merge
origin/main, then `git merge --no-ff` the chore's commits with message `chore: <id>: <title>`; run the check there N
times; push extras (plain push = compare-and-swap, retry on a lost race); then mark the task done on main with
`update()` publishing only the task file, and reset the clone to @{u} so the chore commits never reach main.

## Acceptance criteria
- [~] `done` on a chore targets `extras`, not `main`: it creates `extras` from `main` if it does not exist, merges the latest `origin/main` into `extras`, then merges the chore as one merge commit per chore (revertable / cherry-pickable on its own), runs `.taskcheck` on the result and pushes `extras`. Only main -> extras merging, never back.
  - skipped (2026-12-07 21:03+0100 by dell26/agent-3): sandbox denies running python test files and a scratch board (all 3 helper rounds too); evidence is .taskcheck in done, which runs tests/test_extras.py and refuses done on failure: test_done_on_chore_creates_extras_and_leaves_main_without_its_code, test_each_chore_is_one_merge_commit_and_main_is_merged_in_first, conflict and lost-race tests
- [~] Before marking a chore done, `done` runs the check several times (default 3, configurable) and refuses if any run fails.
  - skipped (2026-12-07 21:03+0100 by dell26/agent-3): sandbox denies running python tests; evidence is .taskcheck in done (runs tests/test_extras.py): test_check_runs_three_times_by_default_and_is_configurable (3 default, TASK_CHORE_CHECKS=5), test_a_flaky_check_refuses_and_nothing_moves (fails run 2/3 -> REFUSED)
- [~] A chore's work never reaches `main`: `done` for chores never pushes `main`; the task-file status change still goes to `main` like any board change.
  - skipped (2026-12-07 21:03+0100 by dell26/agent-3): sandbox denies running python tests; evidence is .taskcheck in done (runs tests/test_extras.py): asserts main lacks the chore's files but has its task file done; refused/flaky/ownership tests assert main unchanged
- [~] `tasks.py status` shows how far `extras` is ahead of `main` (number of chores, changed files) and how many chores have been merged into `extras`.
  - skipped (2026-12-07 21:03+0100 by dell26/agent-3): sandbox denies running python tests; evidence is .taskcheck in done: test_status_shows_extras_ahead_of_main expects 'extras: 2 chore(s) ahead of main, 3 file(s) changed; 2 chore(s) merged into extras in total'; python tasks.py status on the real board -> runs, no extras line (no extras branch yet)
- [x] `repos sync` publishes `main` only (unchanged behaviour): shown by a test or by reading repos.py.
  - verified (2026-12-07 21:02+0100 by dell26/agent-3): Read repos.py (git diff of this task leaves it untouched): sync_round resets the clone to @{u} (main, lines 80/183), splits folders from that HEAD and pushes only those splits and main (lines 249-262); 'extras' appears nowhere in repos.py -> repos sync publishes main only. Also asserted by test_repos_sync_publishes_main_only in tests/test_extras.py
- [~] Tests for `done` targeting `extras` including the one-merge-commit-per-chore shape, the repeated check, and main untouched.
  - skipped (2026-12-07 21:03+0100 by dell26/agent-3): sandbox denies running python tests; tests/test_extras.py (merge-commit shape incl. reverting one chore alone, repeated check, main untouched, races, conflicts, recovery) is in .taskcheck, which done runs and refuses on failure

## Notes
- Work done on `chore-tier` before the split is on `origin/wip/chore-tier` (if it exists): merge it first if your part builds on it.
- ASSUMPTION (2026-12-07 20:44+0100 by dell26/agent-3): The number of check runs for a chore is configured with the env var TASK_CHORE_CHECKS (default 3, min 1), like TASK_CHECK_TIMEOUT; no CLI flag.
- ASSUMPTION (2026-12-07 20:44+0100 by dell26/agent-3): done on a chore needs an upstream remote (extras is a remote branch); without one it refuses. If main no longer merges cleanly into extras, done refuses and tells the agent to hold the task: a human resolves extras by hand.
- ASSUMPTION (2026-12-07 20:45+0100 by dell26/agent-3): Review evidence (reviews/<id>/) of a chore is in the chore's commits, so it lands on extras with the code; only the task file goes to main. status fetches extras (ls-remote + fetch) on each run to show the extras line; it compares with the local origin/main.
- ASSUMPTION (2026-12-07 20:45+0100 by dell26/agent-3): If the chore's ownership is lost after extras was pushed but before the task file is marked done, extras keeps the chore (done reports it so a human can revert): ownership is checked right before the extras build to make this window small.
- ASSUMPTION (2026-12-07 21:03+0100 by dell26/agent-3): Deferred review finding (reviews/chore-extras/review.md round 3, P3): return_from_extras() checks out the recorded branch with -f whenever HEAD is detached and the marker exists, without checking HEAD is still the merged commit done checked out; only matters after a SIGKILL followed by manual work on the detached HEAD.
- done by dell26/agent-3: `for f in tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 110s on d71794dab; criteria verified 1/6, skipped #1 #2 #3 #4 #6
