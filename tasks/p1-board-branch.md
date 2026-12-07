---
title: Board on its own branch
status: done
owner: dell26/agent-3
deps: []
touches: [tasks.py,agents.py,board.py,dashboard,tests/test_board_branch.py]
prio: 2
lease_until: 
extended: 
releases: 1
---
## Goal

The board lives on branch `board` (D12). `tasks.py` reads and writes it without checking it out, so main holds code only.

## Acceptance criteria
- [x] All board reads (`list`, `next`, `status`, `graph`, ...) read `tasks/` from `origin/board`.
      All writes (`claim`, `verify`, `assume`, `done`, ...) commit to `board` with git plumbing
      (no checkout) and push without force, keeping today's compare-and-swap and LOST RACE behaviour.
  - verified (2026-12-07 21:51+0100 by dell26/agent-3): sh .taskcheck at 741625e (runs python3 -I tests/test_board_branch.py) -> exit 0; covers Migration.test_round_trip_claim_verify_done_on_migrated_board, GiveBackOnBoard.test_graph_and_status_read_the_board_branch, Migration.test_board_writes_leave_the_agents_branch_index_and_working_tree_alone (plumbing, no checkout), ConcurrentClaims.* (CAS/LOST RACE), MainCommandsOnBoard.*
- [x] `done` still merges and pushes the code to main as today. Only the status change goes to
      `board`.
  - verified (2026-12-07 21:51+0100 by dell26/agent-3): sh .taskcheck at 741625e -> exit 0; DoneOnBoard.* (code to main via fast-forward CAS, only status to board, retest on main moving, atomic retry), MainCommandsOnBoard.test_done_of_a_chore_puts_code_on_extras_and_status_on_board
- [x] `tasks.py board init` moves an existing project's `tasks/` from main to a new `board` branch
      in one commit on each side. The runner, `board.py` and the dashboard read from `board`.
  - verified (2026-12-07 21:52+0100 by dell26/agent-3): sh .taskcheck at 741625e -> exit 0; Migration.test_init_moves_tasks_in_one_commit_on_each_side, InitRefusals.* (dirty tree, unpushed, race rollback), Migration.test_watch_and_dashboard_read_the_board_branch, RunnerDetection.test_agents_on_board_branch, StaleClone.*
- [x] Projects that haven't migrated keep working unchanged (board on main), detected
      automatically.
  - verified (2026-12-07 21:52+0100 by dell26/agent-3): sh .taskcheck at 741625e -> exit 0; Unmigrated.test_board_stays_on_main_and_works_as_before, Unmigrated.test_stray_board_branch_made_from_main_does_not_migrate, RunnerDetection.test_stray_board_branch_is_not_a_migrated_board_for_the_runner; plus all other pre-existing suites in .taskcheck (TFP's own unmigrated board) pass
- [x] Tests: concurrent claims on `board` (one wins), a migration round-trip, an unmigrated project.
  - verified (2026-12-07 21:52+0100 by dell26/agent-3): sh .taskcheck at 741625e -> exit 0 (49 tests in tests/test_board_branch.py): ConcurrentClaims.test_concurrent_claims_on_board_one_wins, Migration.test_round_trip_claim_verify_done_on_migrated_board, NoRemote.test_local_board_branch_round_trip, Unmigrated.test_board_stays_on_main_and_works_as_before
  - verified (2026-12-07 21:52+0100 by dell26/agent-3): sh .taskcheck at 741625e -> exit 0 (49 tests in tests/test_board_branch.py): ConcurrentClaims.test_concurrent_claims_on_board_one_wins, Migration.test_round_trip_claim_verify_done_on_migrated_board, NoRemote.test_local_board_branch_round_trip, Unmigrated.test_board_stays_on_main_and_works_as_before

## Notes

- D12. Goes first: every other p1 task builds on how the board is read and written. TFP's own board stays on main (unmigrated, D27).
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-07 20:32+0100 by dell26/agent-2): Design doc branch next-level does not exist on origin; implemented from the acceptance criteria alone. Board mode is detected when refs/remotes/<remote>/board (or local branch board without a remote) has a tasks/ folder; otherwise the board stays on main.
- ASSUMPTION (2026-12-07 20:32+0100 by dell26/agent-2): Reads on a migrated board go through a per-process temp copy of origin/board:tasks/ (DIR points there), so all existing file-based code is unchanged and concurrent tasks.py processes in one clone never share files.
- ASSUMPTION (2026-12-07 20:32+0100 by dell26/agent-2): board init: the board commit's parent is main's HEAD (so pre-migration claim/done history stays readable for board.py and the quality gate's claimed_version); main and board are pushed in one --atomic push so nobody sees the board in both or neither place.
- ASSUMPTION (2026-12-07 20:32+0100 by dell26/agent-2): done on a migrated board pushes the code to main first (fast-forward CAS as today), then the status change to board; a brief window where code is on main but the task is not yet done is accepted.
- ASSUMPTION (2026-12-07 20:32+0100 by dell26/agent-2): Added 'tasks.py show <id>' (a migrated clone has no tasks/ to read; the runner's review prompt uses it) and 'tasks.py board where'. On a migrated board 'new' publishes straight to board; editing a task body is done via dashboard/taskedit.py (stdin), which also writes to board.
- extended by dell26/agent-2: Implementation and 3 review rounds done (round-3 review of 7c1d620: 0 P0-P2, 1 P3). origin/main merged in 3085a96 (only conflicts: tasks.py import line, .taskcheck test list - both unioned; not yet tested after merge). Left: (1) run tests/test_board_branch.py and .taskcheck on the merged code, fix anything main's 53 commits broke; (2) re-run test-writer (tests.md is stale; its latest test additions are in eb0a4f3) and code-reviewer if code changes; (3) verify criteria 1-5; (4) write reviews/p1-board-branch/quality.json; (5) done.
- release by dell26/agent-2: over budget after 2 sessions (~60 min) and a review that decided nothing; still resumable: continue from wip/p1-board-branch (see git log)
- ASSUMPTION (2026-12-07 21:52+0100 by dell26/agent-3): Review CR-1 (P3: BOARD_EDIT hint references dashboard/taskedit.py, absent in projects set up per README) deferred to task p1-board-docs, which owns board-branch docs/hints; no fixer run since review had 0 P0-P2.
- done by dell26/agent-3: `for f in tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 239s on f76203cf0; criteria verified 5/5
