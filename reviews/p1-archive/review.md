# Code Review

Date: 2026-12-08

Task: p1-archive - Archive of finished items

Scope: committed changes of the task, `git diff e00452e..HEAD` (tasks.py, board.py, dashboard/server.py, dashboard/taskedit.py, tests/test_archive.py, .taskcheck, README.md, AGENTS.md). Uncommitted edits to tests/test_archive.py, which appeared in the working tree during the review, are not in scope.

Requirements:
- Acceptance criteria and recorded assumptions of p1-archive (`python tasks.py show p1-archive`)
- Design: origin/next-level docs/next-level/boards/phase-1-continuous-board.md, section "p1-archive"
- AGENTS.md and README.md (the protocol, plus the archive docs added by this task)
- Existing conventions in tasks.py (board_loc/board_files/publish/publish_board, update() CAS), agents.py, scan.py, dashboard/web

Git range:
- Branch: main
- HEAD: 50f2ac6a9e12c4743facc57612d958c53c8f7ddb
- Base/start: e00452e8b0a774067b1cf693065bcedd8be4dd65
- Commits reviewed: 2 (8b79f77, 50f2ac6)

Summary: 0 P0, 1 P1, 2 P2, 1 P3

## P0 Critical

None.

## P1 High

- [ ] **CR-1 | `propose` (and therefore `scan.py import`) reuses archived ids, and a later archive overwrites the archived file**
    - File: `tasks.py:2443` (cmd_propose), together with `scan.py:171-172` (board_state) and `tasks.py:2333` (archive_board)
    - Category: Correctness
    - Problem: `cmd_propose` refuses an existing id only with `if a.id in ts:`, where `ts = analyze(load())`. After this change, `load()` holds only the active board plus the archived items that active deps name. So `propose <archived-id>` now creates a new active `tasks/<id>.md`. Before this change it exited with "exists". `scan.py` builds `taken = set(ts)` from the same `load()`, so it doesn't see archived ids either. That is exactly the case its `free_id` docstring handles ("when the finding comes back after its old item closed outside the dedup window"). The item closed outside the dedup window (default 30 days) is the archived one (default 30 days), so in the default setup a recurring finding gets its old id again. When the new item is archived later, `archive_board` runs `write(dest, ...)` on `tasks/archive/<yyyy>/<id>.md` without checking that the file exists. In the same year this silently replaces the archived history file, which drops the old item from `list --all`/`show`. In a different year, two archived files share one id, and `with_archived` picks the newest one, so a dep naming that id now resolves to a different item.
    - Why it matters: it breaks the guarantee the task records and documents ("their ids can't be reused (new/split/taskedit refuse)" in the assumption, "an archived id can't be reused" in the README). The normal automatic scanner path triggers it, and it overwrites archive content on the board without warning.
    - Suggested fix: in `cmd_propose`, refuse ids found by `with_archived(ts, [a.id])` the same way as active ids. In `scan.board_state`, add archived ids to `taken`. One way is `with_archived(ts, candidate ids)` per finding, or `archive_ids()` on the board ref, which costs one `ls-tree` per import. Also make `archive_board` refuse or skip an item whose destination already exists, instead of overwriting it. Add a test: propose with an archived id is refused, and scan import picks a free id.

## P2 Medium

- [ ] **CR-2 | With an allowed archive age of 0, `done` archives the task at once, and the runner's next heartbeat reports it LOST and kills the session**
    - File: `tasks.py:1900` (auto_archive in cmd_done), `tasks.py:139-156` (archive_days accepts 0), `tasks.py:2741-2758` (cmd_heartbeat), `agents.py:639` and `agents.py:1014-1018`
    - Category: Integration
    - Problem: `archive_days()` accepts `0` (and fractions), and the tests use `TASK_ARCHIVE_DAYS=0` for an agent's `done` (test_claim_and_done_with_archived_dep). The just-finished task then moves to the archive in the same `done`. The runner's `held` set still contains its id from the previous beat. `cmd_heartbeat` loads the board, the id is no longer in `ts` (it is archived and no active dep names it), and it prints `LOST <id> no such task` instead of `DONE <id>`. `agents.py` treats any LOST id as "task taken over" and kills the running session (`kill_tree`), possibly while the agent is already working on its next claimed task.
    - Why it matters: a configuration that the setting explicitly allows ("0 or more") makes the runner kill healthy sessions after each successful done.
    - Suggested fix: in `cmd_heartbeat`, look up ids that are missing from `ts` with `with_archived(ts, ids)` and report an archived done item as `DONE <id>`. Alternatively, never archive items closed within the last few minutes, or require `archive_days() > 0`. Add a test for heartbeat on an archived id.

- [ ] **CR-3 | The Angular dashboard treats deps on archived items as open and can lay out an empty first column**
    - File: `dashboard/server.py:106-108` (archived items removed from the snapshot); consumers `dashboard/web/src/app/board.ts:52-54`, `dashboard/web/src/app/graph.ts:63` and `:96`, `dashboard/web/src/app/drawer.ts:64-65` and `:237`
    - Category: Integration
    - Problem: `snapshot()` drops archived items from `tasks`, but the web app still checks dep status with `store.byId().get(d)?.status !== 'done'`. For a not-ready todo item that depends on an archived item and on an open item, the card, graph node and drawer say "waits for <archived-id>, <open-id>" and "It waits until <archived-id>, ... are done". The drawer shows the archived dep as a chip that opens nothing. The server still sends `level` values computed with the archived items present, so an item that depends on an archived item has level 1 or more. When no active item is at level 0, `graph.ts` (which positions nodes at `lv * (W + GX)`) draws an empty first column. board.py's `svg()` was fixed for this (`low = min(cols)`), but the web graph was not.
    - Why it matters: the main dashboard misstates why a task waits once its deps are archived, which happens on every long-lived board. board.html and the CLI are correct, so the two dashboards disagree.
    - Suggested fix: have the snapshot send the archived dep items as well, flagged `archived` (filtered out of lists and graph nodes but present in `byId`), or send a per-task list of done/archived deps. Normalize `level` (subtract the minimum active level) on the server or in `graph.ts`.

## P3 Low

- [ ] **CR-4 | `merge <inbox-id> <into>` crashes with a traceback when `<into>` is an archived item loaded as a dep**
    - File: `tasks.py:2587-2599` (cmd_merge guard and extra), `tasks.py:2497-2503` (cmd_triage merge)
    - Category: Correctness
    - Problem: the guard reads `load().get(a.into)`, and that includes archived items that active deps name, so the guard accepts an archived done target. `triage ... merge <archived-id>` is also accepted. `extra()` then runs `parse(DIR / f"{a.into}.md")`, but the archived file is at `tasks/archive/<yyyy>/<id>.md`, so the command fails with `FileNotFoundError` instead of a clear refusal. If an archived target is not named by any dep, the command says "no such task" instead, so the two cases behave differently.
    - Why it matters: a human gets a Python traceback for a reasonable request ("this finding is the old, done item"), and the rule that archived items are read-only is not stated consistently.
    - Suggested fix: in the merge guard and in `cmd_triage` merge, refuse an `archived` target with a REFUSED message, as `update()` does.

## Notes (verified, no finding)

- Acceptance criterion 1: `archive_board` moves done/dropped items to `tasks/archive/<yyyy>/` in one commit through `publish_board` (migrated) or `publish` (unmigrated, removed plus added paths through a private index, `--force-remove` for the source). The retry loop re-syncs and re-reads on a lost race, and `board_files` / the checkout-and-unlink in `publish` restore the copy. `done` and `done_chore` call it, and failures are only reported, so the done stands.
- Acceptance criterion 2: deps resolve through `with_archived` in `load()`, `board.tasks_at`, `accept_fields`, `cmd_split` and `taskedit`. `update()` refuses archived items. `list`/`status`/`graph`/board.html hide them, and `list --all` includes them.
- Acceptance criterion 3: `load()` never lists the archive. It looks up only dep-named ids, with one `ls-tree` and one `cat-file --batch` on a ref, and there is no extra subprocess when every dep is active. `python3 -I tests/test_archive.py` (working tree, 25 tests) passed here: `next` migrated 90 ms empty archive vs 93 ms with 2000 archived items, unmigrated 81 ms vs 83 ms. No criterion has recorded evidence yet (`tasks.py verify p1-archive` shows all three open). The parent must record it before `done`.
- Ids from deps and `show` arguments are filtered with `ID_RE` before they are used in paths or git specs, so there is no path traversal. Git specs and `relative_to(...).as_posix()` use forward slashes, so no Windows path problem was found.

## Review conclusion

Material issues found; fix before completing the task.
