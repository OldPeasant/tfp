---
title: Archive of finished items
status: done
owner: dell26/agent-1
deps: [p1-priorities]
touches: [tasks.py,board.py,tests/test_archive.py]
prio: 2
lease_until: 
---
## Goal

Done and dropped items leave the active board, so `tasks/` stays small and `tasks.py` stays fast over years.

## Acceptance criteria
- [x] `done` and `dropped` items older than N days (project setting, default 30) move to
      `tasks/archive/<yyyy>/` on `board`, through `tasks.py archive` and automatically on `done`.
  - verified (2026-12-08 13:25+0100 by dell26/agent-1): python3 -I tests/test_archive.py -> 34 tests OK (archive moves done/dropped older than N days to tasks/archive/<yyyy>/, TASK_ARCHIVE_DAYS/.taskarchive, auto on done)
- [x] Deps on archived items still resolve as done. `list --all` includes the archive, and the
      default `list` doesn't.
  - verified (2026-12-08 13:25+0100 by dell26/agent-1): python3 -I tests/test_archive.py -> OK (archived deps resolve as done, list --all includes archive, default list doesn't)
- [x] Timing check: `next` on a board with 2000 archived items is no slower than on an empty archive
      (measured and recorded).
  - verified (2026-12-08 13:25+0100 by dell26/agent-1): python3 -I tests/test_archive.py timing test -> next migrated 89 ms empty vs 93 ms with 2000 archived; unmigrated 82 vs 82 ms

## Notes

- 02-domain-model 'The board over a long lifetime'. Ordered after `p1-priorities` only to serialize changes to tasks.py.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-08 11:29+0100 by dell26/agent-1): Project setting for N days: first line of .taskarchive in the project root (like .taskcheck), TASK_ARCHIVE_DAYS env overrides; default 30. No settings file existed, .taskcheck is the closest convention.
- ASSUMPTION (2026-12-08 11:29+0100 by dell26/agent-1): Age is counted from closed_at (drop/close/merge), else the newest 'done:/drop: <id>' commit (one git log pass), else the file's last commit; done does not write closed_at (writing it changed inbox dedup windows, test_inbox). Year folder = UTC year it closed.
- ASSUMPTION (2026-12-08 11:29+0100 by dell26/agent-1): An item with assumptions no human reviewed yet is not archived, so it stays in 'tasks.py assumptions'; archived items are read-only (update() refuses them, e.g. undrop) and their ids can't be reused (new/split/taskedit refuse).
- ASSUMPTION (2026-12-08 11:29+0100 by dell26/agent-1): load() never lists the archive: it looks up only archived ids that active deps name (one path per year folder), so next stays O(active). Archived items loaded for deps carry archived=True and are hidden from list/status/graph/board.html/dashboard; touched dashboard/server.py and dashboard/taskedit.py (outside touches) for that.
- ASSUMPTION (2026-12-08 13:32+0100 by dell26/agent-1): tests/test_chores.py fake tasks lacked 'difficulty' (needed by fit_models from another task); added difficulty=2 to the test dicts, test-only
- done by dell26/agent-1: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py tests/test_kinds.py tests/test_board_docs.py tests/test_model_picking.py tests/test_inbox.py tests/test_scan.py tests/test_priorities.py tests/test_triage.py tests/test_archive.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 608s on e41ac08dd; criteria verified 3/3
