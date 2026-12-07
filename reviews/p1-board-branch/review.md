# Code Review

Date: 2026-12-07

Task: p1-board-branch: Board on its own branch

Scope: all task commits, `git diff 8f11da7..7c1d620`. This round focuses on the round-2 fix commit 7c1d620. That commit changes tasks.py, dashboard/server.py and tests/test_board_branch.py, and adds "Round 2" to reviews/p1-board-branch/fixes.md. It fixes CR-1 and CR-2 of the previous review (at 2d2b81d). Commits up to 2d2b81d were reviewed in the earlier rounds. Their conclusions were re-checked against HEAD where the round-2 code touches them (publish_board, cmd_done, cmd_new, cmd_drop, dashboard build()).

Requirements:
- Acceptance criteria and recorded assumptions of p1-board-branch (`python tasks.py show p1-board-branch`)
- AGENTS.md task protocol (compare-and-swap pushes, LOST RACE, `done` pushes code only after the check)
- README.md "Contest quick start" (which TFP files a project gets)
- tasks/p1-board-docs.md (the follow-up that owns template and AGENTS.md changes)
- Parent instructions: confirm that CR-1 and CR-2 are resolved, look for new issues in the round-2 changes, keep earlier conclusions that still hold

Git range:
- Branch: main
- HEAD: 7c1d620352fa4bb537e6f764f13ec388b549d02d
- Base/start: 8f11da74471a58a162eca7bcab2cdb0772b33f9e
- Commits reviewed: 9 (7 task commits, 2 board-only commits 98ec449 and 33f592a)
- Uncommitted changes: the test-writer is running at the same time and may modify tests/test_board_branch.py and tests.md. This review covers only the committed version.

Method: static review of the committed code with read-only git. This reviewer did not run the tests or `.taskcheck`. Test results quoted here come from fixes.md.

Summary: 0 P0, 0 P1, 0 P2, 1 P3

## Earlier findings: status

Round 1 (CR-1..CR-8 of the first review): all are still resolved at HEAD. Round 2 did not change the code they depend on:
- the atomic `done` push and its list-of-bases race detection;
- `board_loc()` and `agents.on_board_branch()` detection;
- the `sync()` fetch without an upstream;
- the `board init` rollback;
- the refetch in watch and the dashboard.

Round 2 findings:

- CR-1 (a stray `tasks/` on main silently un-migrates the project): resolved for every path tasks.py controls.
    - `stray_tasks()` (tasks.py:805-814) returns a REFUSED message when the board is migrated and `HEAD:tasks` exists.
    - `cmd_done` checks it right after the first `sync()` (tasks.py:1272), before the criteria check, the quality gate and the project check. `--force` does not bypass it.
    - `publish_board(with_code=True)` checks again before it adds the main ref to the atomic push (tasks.py:878-879). The exit happens before any push, so nothing lands.
    - I checked every other push in tasks.py:
        - publish() and the unmigrated `update()` path only run when the board is not migrated.
        - wip and attempt backups go to `wip/*`.
        - `board init` deliberately removes `tasks/`.
      So `done` is the only tasks.py path that pushes HEAD to a migrated main, and it is now guarded.
    - `HEAD:tasks` existing on a migrated board implies `HEAD != @{u}`, because board_loc() requires that `@{u}` has no `tasks/`. So the check in publish_board cannot be skipped by its `head != @{u}` condition.
    - The `drop` hint (tasks.py:1588-1591) and the dashboard's save-task display text (dashboard/server.py:365-366) no longer tell people to commit `tasks/` on a migrated board.
    - Detection is still not sticky: a direct `git push` of `tasks/` to main outside tasks.py would still un-migrate the project. AGENTS.md forbids pushing to main directly, and the parent chose this scope, so this is accepted and not a finding.
    - Tests: `DoneOnBoard.test_done_with_a_tasks_folder_on_the_branch_is_refused_and_keeps_the_board_migrated`. It checks the refusal, that the check is not run, that main and board are unchanged and stay migrated, and that `done` lands after `git rm`. `GiveBackOnBoard.test_drop_hint_points_at_the_board_not_at_a_tasks_folder` covers the hint.
- CR-2 (`new` on a board reports every push failure as a lost race): resolved.
    - In `cmd_new` (tasks.py:961-969), a refusal still ends in PUSH FAILED at once. A failure that was not a race now sleeps `RETRY_PAUSE` before the next try. After 5 tries, the command ends in `push_failed` unless the last failure was a lost race, which includes `push_moved`. This matches `update()`.
    - `push_failed` records `task=<new id>`. agents.py only blocks a task it owns (agents.py:821), so this marker cannot block an unrelated task.
    - Test: `Migration.test_new_whose_push_keeps_failing_is_a_push_failure_not_a_lost_race`. It uses an unreachable pushurl, then checks PUSH FAILED, no RACE_HINT, the elapsed pauses, an unchanged board, and a successful `new` afterwards.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | The board edit hint names `dashboard/taskedit.py`, which a project set up per the README does not contain, and writes a scratch `t.md` into the working tree**
    - File: `tasks.py:801-802` (`BOARD_EDIT`), used in `tasks.py:814` (the `done` refusal) and `tasks.py:1589` (the `drop` hint)
    - Category: Integration
    - Problem:
        - README.md "Contest quick start" step 2 copies only `tasks.py, agents.py, board.py, repos.py, AGENTS.md, .gitignore` into a project. The dashboard runs from the TFP checkout: `HERE / "taskedit.py"` in dashboard/server.py:364, with `TASKS_ROOT` pointing at the project.
        - On a migrated board, the hint `python dashboard/taskedit.py <id> < t.md`, run from the project root, therefore fails with "No such file". It only works in TFP's own repo, and TFP's own board stays unmigrated (D27).
        - The hint also says to write `t.md` at the project root. `dirty()` ignores untracked files, so the file stays unnoticed and can end up in a later `git add -A` commit.
    - Why it matters: the hint is the only guidance a human gets for fixing orphaned deps, or for recreating a stray task, on a migrated board. As written, the first command they copy fails.
    - Suggested fix: name the script relative to the TFP checkout, for example `python <tfp>/dashboard/taskedit.py <id> < t.md` (taskedit reads the project from the current directory when `TASKS_ROOT` is unset), or point only at the dashboard's editor. Use a scratch path outside the repo, for example a temp file. p1-board-docs can then document the same command.

## Review conclusion

No material issues found.

Both round-2 findings are resolved, and all earlier findings (CR-1..CR-8 of round 1) are still resolved at HEAD. The round-2 changes add no correctness, race or security problems:
- the stray-`tasks/` refusal runs before any push and before the check;
- the `new` retry and failure handling now matches `update()`.

The committed tests cover the acceptance criteria and both fixes: concurrent claims on `board` with one winner, the migration round trip, an unmigrated project, and the runner, board.py and dashboard reading from `board`. This reviewer did not execute them.

CR-1 (P3) is optional cleanup and can be fixed here or in p1-board-docs.
