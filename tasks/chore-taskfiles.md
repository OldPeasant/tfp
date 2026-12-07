---
title: done on a chore: task-file changes in the chore's commits go to main, not only extras
status: done
owner: dell26/agent-2
deps: [chore-extras]
touches: [tasks.py,tests/test_extras.py]
prio: 2
lease_until: 
---
## Goal
Found in the review of `chore-extras` (reviews/chore-extras/tests.md, TW-1). `done` on a chore merges all of
the chore's local commits into `extras`, including changes under `tasks/` (a task created with `tasks.py new`
and committed locally, as AGENTS.md step 7 says, or a hand-edited task file). Those board changes then exist
only on `extras`: a new task never reaches main's board, and a hand-edited task file can make every later
"merge main into extras" conflict.

## Acceptance criteria
- [x] `done` on a chore publishes the chore's `tasks/` changes to main (as board changes, like `publish()`),
  so they are on main's board and merge cleanly into `extras` afterwards.
  - verified (2026-12-07 22:18+0100 by dell26/agent-2): sh .taskcheck at 2196060 -> pass (tests/test_extras.py: test_task_files_committed_by_a_chore_go_to_main_not_only_extras + publish failure tests; tests/test_board_branch.py chore-on-migrated-board test) ; publish_chore_board pushes the chore's tasks/ diff to main via publish() before extras is built
- [x] Test in tests/test_extras.py: a chore that commits `tasks.py new` output -> the new task is on main
  after done; extras still gets one `chore: <id>:` merge and main keeps none of the chore's code.
  - verified (2026-12-07 22:18+0100 by dell26/agent-2): sh .taskcheck at 2196060 runs python3 -I tests/test_extras.py -> pass; test_task_files_committed_by_a_chore_go_to_main_not_only_extras asserts new task on main, one 'chore: c1:' merge on extras, chore code not on main

## Notes
- ASSUMPTION (2026-12-07 21:40+0100 by dell26/agent-2): done on a chore publishes the task files its commits changed (diff main..HEAD under tasks/) to main BEFORE building extras, so they reach extras only via 'merge main into extras'; if the extras build/check then fails, those board changes stay on main (harmless: AGENTS.md step 7 wants new tasks pushed anyway)
- done by dell26/agent-2: `for f in tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 260s on 3609401b2; criteria verified 2/2
