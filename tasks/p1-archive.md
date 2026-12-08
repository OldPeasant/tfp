---
title: Archive of finished items
status: in_progress
owner: dell26/agent-1
deps: [p1-priorities]
touches: [tasks.py,board.py,tests/test_archive.py]
prio: 2
lease_until: 2026-12-08T12:58:09Z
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
