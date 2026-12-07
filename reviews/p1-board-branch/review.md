# Code Review

Date: 2026-12-07

Task: p1-board-branch: Board on its own branch

Scope: `git diff 8f11da7..2d2b81d`. That is all task commits: ee80f38, 0d96bf8, 7e3b165, cb6ac1e, 2d2b81d, plus two board-only commits (98ec449, 33f592a) that touch tasks/p1-board-docs.md. The review covers the production code: tasks.py, agents.py, board.py, dashboard/server.py, dashboard/taskedit.py and .taskcheck. It also covers the committed tests/test_board_branch.py. This round re-checks the earlier findings CR-1..CR-8 (previous review.md, fixes.md) and looks for new issues the fixes introduced.

Requirements:
- Acceptance criteria and recorded assumptions of p1-board-branch (tasks/p1-board-branch.md)
- AGENTS.md task protocol (compare-and-swap pushes, LOST RACE, `done` pushes code only after the check, wip/ backups)
- tasks/p1-board-docs.md (the follow-up that owns the CR-5 template and AGENTS.md changes)
- Parent instructions (focus areas: the single --atomic push in publish_board(with_code=True) and its retry handling through pushed(base=list), board_loc detection, sync() without an upstream, cmd_board init rollback, watch/dashboard refresh)

Git range:
- Branch: main
- HEAD: 2d2b81dbb265fa869dcf4ea768e0c4b38a4e2192
- Base/start: 8f11da74471a58a162eca7bcab2cdb0772b33f9e
- Commits reviewed: 7 (5 task commits, 2 board-only commits)
- Uncommitted changes: tests/test_board_branch.py is modified in the working tree by the test-writer, which is running at the same time. This review covers only the committed version.

Method: static review only. The sandbox denied running `sh .taskcheck` and any Python for this reviewer. Test results quoted below come from fixes.md and were not reproduced here.

Summary: 0 P0, 0 P1, 1 P2, 1 P3

## Earlier findings: status

- CR-1 (Windows mktree `tasks\r`): resolved. `cmd_board` passes the mktree entry as bytes (tasks.py:899-901). Before main is touched, it checks that `<board_c>:tasks` resolves (tasks.py:905-909).
- CR-2 (stray `board` branch, local branch used despite a remote): resolved.
    - `board_loc()` (tasks.py:770-792) requires that the board branch has `tasks/` and the code branch does not. It uses `refs/heads/board` only when the repo has no remote.
    - `agents.on_board_branch()` (agents.py:405-411) applies the same rule.
    - Both are covered by tests (Unmigrated.test_stray_board_branch..., RunnerDetection.test_stray_board_branch...).
- CR-3 (`done` not all-or-nothing): resolved. `publish_board(..., with_code=True)` (tasks.py:831-876) sends the board commit and `HEAD:refs/heads/<main>` in one non-forced `git push --atomic`.
    - `pushed()` (tasks.py:368-381) now accepts a list of bases. If either branch moved, the failure counts as a lost race.
    - In `update()`, the retry re-syncs. A code-side race makes `HEAD` move, so the `done` guard returns RETEST and the check runs again before any push. A board-side race retries on the winner's board.
    - A refusal ends in PUSH FAILED. With the atomic push, "Nothing changed on the board" is now true.
    - Tests: board-side race, main-side race, refused push. I also traced the case where the code is already on main (`HEAD == @{u}`): only the board ref is pushed. And when nothing changed on the board, only the code ref is pushed. Both are correct.
- CR-4 (no upstream, no fetch): resolved. Without an upstream, `sync()` fetches the board's remote (tasks.py:470-474). `update()` calls `sync()` on every retry. Test: StaleClone.test_branch_without_upstream_still_fetches_the_board.
- CR-5 (guidance points at tasks/<id>.md): resolved inside this task's touches. JOB_RESUME and REVIEW in agents.py now use `tasks.py show`. The template and AGENTS.md parts are deferred to p1-board-docs, which exists and has matching criteria. One tasks.py message is still stale; it is folded into CR-1 below.
- CR-6 (failure-path tests): resolved. New tests cover the init race rollback, an existing remote `board`, the no-remote rollback, refused and raced `done`, the stray branch, no upstream, redo/split/hold/drop, and the quality-gate exemption from the board history.
- CR-7 (watch/dashboard pick the ref before fetching): resolved. `cmd_watch` fetches, then resolves the ref on every round (tasks.py:1779-1799). `Board.refresh()` fetches before calling `self.ref()` (dashboard/server.py:70-76).
- CR-8 (no-remote init without rollback): resolved. The branch is created with `update-ref refs/heads/board <c> ""` (create only), and `reset --hard` runs on failure (tasks.py:918-922). Init refuses when remotes exist but there is no upstream (tasks.py:895-897).

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | One `tasks/` path committed to main silently un-migrates the whole project, and nothing on the migrated path prevents it**
    - File: `tasks.py:790` (detection), `tasks.py:859-864` (the `done` code push), `tasks.py:1566` (hint)
    - Category: Correctness
    - Problem: `board_loc()` counts the project as migrated only while the code branch has no `tasks/`. In board mode, `done` pushes `HEAD` to main without checking whether `HEAD:tasks` exists. Two realistic paths put `tasks/` back on main:
        - Old commits replayed onto the migrated main. Today's AGENTS.md step 7 says "`tasks.py new` ..., commit". An agent that did that before the migration has a local commit adding `tasks/<new>.md`. `git pull --rebase` (or merging an older `wip/<id>`) replays it cleanly onto the migrated main, because it is an add, not a conflict.
        - The `drop` hint. tasks.py:1566 still tells the user to "Edit their deps (or drop them too), commit and push". On a migrated board that means creating `tasks/<id>.md` on main.

      Once `origin/main:tasks` exists, `board_loc()` returns None in every clone, and so does `agents.on_board_branch()`. All reads and writes switch back to main's `tasks/`, which holds only the stray file(s). No error appears. Claims then land on main while the real board sits unused on `board`.
    - Why it matters: AC4 requires automatic detection. Here the detection flips back silently after one stray commit, and the board effectively disappears for every agent and the dashboard until someone notices and removes the file by hand.
    - Suggested fix:
        - In `publish_board(with_code=True)` (or `cmd_done`), refuse to push code when the board is migrated and `HEAD:tasks` exists. Say how to move the file: `tasks.py new`, or `git rm -r tasks` and commit.
        - Make the drop hint board-aware (point at the dashboard/taskedit editing path on a migrated board).
        - Optionally, make detection sticky. For example, keep the board when the `board` branch carries the `board init` commit, instead of relying only on the absence of `tasks/` on main.
        - Add a test: a migrated project, plus a pushed commit that re-adds `tasks/x.md` to main.

## P3 Low

- [ ] **CR-2 | `new` on a migrated board reports every non-refused push failure as a lost race and retries without a pause**
    - File: `tasks.py:935-946`
    - Category: Quality
    - Problem: The board branch of `cmd_new` exits with PUSH FAILED only when `refused()` is true. Any other failure, such as a network error or HTTP 500, loops straight back with no `RETRY_PAUSE`. After 5 tries it exits with `BUSY ... lost the push race 5 times`. `update()` handles the same case differently: it pauses between tries and, when the push did not lose a race, ends in PUSH FAILED. agents.py treats `RACE_HINT` as "retry later", so an outage is misreported as contention.
    - Why it matters: Push errors get a misleading message, and the 5 tries are spent in a few seconds against a remote that is struggling.
    - Suggested fix: Follow `update()`: sleep `RETRY_PAUSE` when `not lost_race()`, and after the loop call `push_failed` unless `lost_race()`.

## Review conclusion

Material issues found; fix before completing the task.

All earlier findings CR-1..CR-8 are resolved in the committed code. CR-5 is resolved within this task's touches; the template and AGENTS.md parts are correctly deferred to p1-board-docs. The new atomic `done` push holds both compare-and-swaps, and its race and RETEST handling is correct. The acceptance criteria are covered by committed tests: concurrent claims with one winner, the migration round trip, an unmigrated project, and the runner, board.py and dashboard reading from `board`. None of these were executed by this reviewer.

The one material issue is CR-1 (P2): a migrated project can silently fall back to a board on main. Fix it or record it as a deliberate deferral. CR-2 is optional cleanup.
