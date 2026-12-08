# Code Review

Date: 2026-12-08

Task: p1-archive - Archive of finished items

Scope: `git diff b1280aa00d81abe676517d7083b258d8068f5d62 HEAD`, excluding reviews/. This is the re-review after the fixes for CR-1..CR-4 of the previous review. Files covered: tasks.py, board.py, scan.py, dashboard/server.py, dashboard/taskedit.py, dashboard/web/src/app/store.ts and agents.ts, tests/test_archive.py, .taskcheck, README.md, AGENTS.md. Other commits in the range (triage runner and its tests) belong to p1-triage-agent and were not reviewed.

Requirements:
- Acceptance criteria and recorded assumptions of p1-archive (`python tasks.py show p1-archive`)
- AGENTS.md, README.md (archive docs added by this task)
- Existing conventions in tasks.py (board_loc, publish_board, update() CAS), agents.py heartbeat handling, scan.py, dashboard/web

Git range:
- Branch: main
- HEAD: 9161ccdca8483ccefd9c155335eba46ea8d9fc1e
- Base/start: b1280aa00d81abe676517d7083b258d8068f5d62
- Commits reviewed: 5 task commits (d0ddd31, 64a2e01, 5462f62, 4ff0b6b, 9161ccd) plus the unrelated commits in the range, which were not reviewed
- Uncommitted changes: none

Summary: 0 P0, 0 P1, 0 P2, 1 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-5 | No acceptance criterion has recorded evidence yet**
    - File: `python tasks.py verify p1-archive` (task state, not a source file)
    - Category: Tests
    - Problem: all three criteria are still listed as open (`[ ]`). The implementation and the tests exist: `python3 -I tests/test_archive.py` ran 34 tests, all OK. The timing test printed `next` (migrated board) 89 ms with an empty archive and 93 ms with 2000 archived items, and 82 ms vs 82 ms on an unmigrated board.
    - Why it matters: `done` refuses a task with unverified criteria, and criterion 3 requires the measurement to be "measured and recorded".
    - Suggested fix: the parent records each criterion with `tasks.py verify`, and names the command and its numbers for criterion 3. This is a parent action, not a code change.

## Verification of the earlier findings

- CR-1 (reused archived ids): fixed. `cmd_propose` refuses an id that `with_archived` finds ("exists: ... (archived)"). `scan.board_state` adds `archive_ids(...)` to `taken`, so an import picks a free id. `archive_board` also checks every id it is about to move against the archive and leaves a clash on the board with a warning, so an archived file is never overwritten. `ts.get(a.id)` returns an active item, whose `archived` key is False (set in `load()`), so the `old['archived']` lookup is safe.
- CR-2 (heartbeat reports LOST after `done`): fixed in two ways. `auto_archive(done_id)` and `archive_board(exclude)` keep the task that was just finished on the board for this run. `cmd_heartbeat` also resolves ids through `with_archived` and prints `DONE <id>` for an archived done item owned by the caller (otherwise `LOST <id> archived`), so a later archive by another agent doesn't make the runner kill a healthy session.
- CR-3 (web dashboard): fixed. `snapshot()` now sends archived dep items flagged `archived`, and normalizes `level` by subtracting the lowest level of the non-archived, non-inbox items, so the graph has no empty first column. `store.tasks()` filters archived items out, and `byId()` keeps them, so deps resolve as done. `agents.ts` and `summarize()` in server.py use the filtered lists. All other consumers in the web app go through `store.tasks()`. A test for the snapshot covers both points.
- CR-4 (`merge`/`triage merge` into an archived item): fixed. Both paths refuse an archived target with a REFUSED message before `extra()` reads a file path that doesn't exist.
- `problems()` now gives a hint for a dropped archived dep that doesn't suggest `undrop`, which refuses archived items.

## Notes (verified, no finding)

- Criterion 1: `archive_board` moves done/dropped items older than N days (`.taskarchive` or `TASK_ARCHIVE_DAYS`, default 30) to `tasks/archive/<yyyy>/` in one commit. It uses the existing publish paths, retries on a lost race, and `done` calls it without failing the done.
- Criterion 2: deps resolve as done through `with_archived`. `list` hides archived items and `list --all` includes them.
- Criterion 3: `load()` never lists the archive. It only looks up the archived ids that active deps name, so the work stays proportional to the active board. The timing test shows no slowdown with 2000 archived items.

## Review conclusion

No material issues found. The only remaining step is a parent action: record the evidence for each acceptance criterion with `tasks.py verify` before `done`.
