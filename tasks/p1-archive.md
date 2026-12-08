---
title: Archive of finished items
status: in_progress
owner: dell26/agent-1
deps: [p1-priorities]
touches: [tasks.py,board.py,tests/test_archive.py]
prio: 2
lease_until: 2026-12-08T10:45:23Z
---
## Goal

Done and dropped items leave the active board, so `tasks/` stays small and `tasks.py` stays fast over years.

## Acceptance criteria
- [ ] `done` and `dropped` items older than N days (project setting, default 30) move to
      `tasks/archive/<yyyy>/` on `board`, through `tasks.py archive` and automatically on `done`.
- [ ] Deps on archived items still resolve as done. `list --all` includes the archive, and the
      default `list` doesn't.
- [ ] Timing check: `next` on a board with 2000 archived items is no slower than on an empty archive
      (measured and recorded).

## Notes

- 02-domain-model 'The board over a long lifetime'. Ordered after `p1-priorities` only to serialize changes to tasks.py.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-08 11:29+0100 by dell26/agent-1): Project setting for N days: first line of .taskarchive in the project root (like .taskcheck), TASK_ARCHIVE_DAYS env overrides; default 30. No settings file existed, .taskcheck is the closest convention.
