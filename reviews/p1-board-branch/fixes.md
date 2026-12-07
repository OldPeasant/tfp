# Fix Report

Date: 2026-12-07

Task: p1-board-branch: Board on its own branch

Scope: current task. Findings CR-1..CR-8 from `reviews/p1-board-branch/review.md`. Allowed files: tasks.py, agents.py, board.py, dashboard/, tests/test_board_branch.py.

Commits: the earlier session's fixes are in 7e3b165 ("fixes for review CR-1..CR-8"). This session verified each one against the code and added cb6ac1e (runner detection matches CR-2, plus more CR-6 tests).

## Fixed findings

### CR-1: `board init` mktree through a text-mode pipe (Windows `tasks\r`)

Files changed:
- `tasks.py` (7e3b165)

Problem:
On Windows, `git mktree` read its stdin through a text-mode pipe, so `\n` became `\r\n` and the tree entry could be named `tasks\r`.

Fix:
`cmd_board` now passes the mktree entry as bytes (`subprocess.run(..., input=entry_bytes)`), the same way `agents.git_in` does. Before anything moves, it checks `git rev-parse --verify <board_c>:tasks`. If that fails, it exits with "nothing changed" before main's `tasks/` is removed. I checked this in the current code.

Validation:
- `sh .taskcheck`: Pass. The migration tests check `origin/board:tasks/a.md`. Windows itself was not available to test on.

### CR-2: Migration detection trusted any branch named `board`

Files changed:
- `tasks.py` (7e3b165)
- `agents.py` (cb6ac1e)
- `tests/test_board_branch.py` (7e3b165, cb6ac1e)

Problem:
A stray `board` branch made from an unmigrated main switched the project to board mode. A local `refs/heads/board` was also used when a remote existed, so writes were never pushed and had no compare-and-swap.

Fix:
`board_loc()` now treats the project as migrated only when the board branch has `tasks/` AND the code branch (the upstream, or HEAD if the remote has no such branch) does not. `refs/heads/board` is used only when the repo has no remote at all. I verified this in the code. This session found that the runner's `agents.on_board_branch()` still accepted any `origin/board:tasks`. It now uses the same rule (`origin/board:tasks` exists and `@{u}:tasks` does not).

Validation:
- `Unmigrated.test_stray_board_branch_made_from_main_does_not_migrate` (local and remote stray `board`: claim goes to main, `board` unchanged): Pass
- `RunnerDetection.test_stray_board_branch_is_not_a_migrated_board_for_the_runner` (new): Pass
- `sh .taskcheck`: Pass

### CR-3: `done` on a migrated board was not all-or-nothing

Files changed:
- `tasks.py` (7e3b165)

Problem:
The code was pushed to main first and the status to `board` second. If the second push failed, the code was on main while the task was not done, and the message said "Nothing changed".

Fix:
`push_code()` was removed. `update(..., with_code=True)` now calls `publish_board(paths, msg, with_code=True)`. That sends one `git push --atomic <r> <board-commit>:refs/heads/board HEAD:refs/heads/<main>`, and each ref is a non-forced fast-forward. `pushed()` accepts a list of bases, so if either ref moved the failure counts as a lost race and update() re-syncs and re-judges. A code-side race leads to RETEST in `done`. With an atomic push, "Nothing changed on the board" is now true. I verified this in the code.

Validation:
- `DoneOnBoard.test_board_push_losing_the_race_lands_neither_then_both_on_retry`: Pass
- `DoneOnBoard.test_code_push_losing_the_race_is_retested_not_pushed_unchecked`: Pass
- `DoneOnBoard.test_done_whose_push_is_refused_lands_no_code_and_works_once_allowed` (new): Pass
- `sh .taskcheck`: Pass

### CR-4: No upstream meant board retries never fetched

Files changed:
- `tasks.py` (7e3b165)

Problem:
Without an upstream, `sync()` returned without fetching. Board writes were still pushed to `origin/board`, so a stale copy lost every compare-and-swap and ended in BUSY.

Fix:
When there is no upstream and the board is on a remote, `sync()` now runs `git fetch <board remote>`. `update()` calls `sync()` on every retry, so a retry sees the winner's state. I verified this in the code.

Validation:
- `StaleClone.test_branch_without_upstream_still_fetches_the_board` (the second claim gets LOST RACE, not BUSY): Pass
- `sh .taskcheck`: Pass

### CR-5: Agent guidance pointed at `tasks/<id>.md`

Files changed:
- `agents.py` (7e3b165)

Problem:
On a migrated board, main has no `tasks/`, but the runner's resume prompt and the templates still told agents to read `tasks/<id>.md`.

Fix:
`JOB_RESUME` in agents.py now tells the agent to read the task with `python tasks.py show {id}`. The REVIEW prompt already did this. The other parts (templates/claude-agents/*.md, AGENTS.md) are outside this task's `touches` and are handled by the separate task `p1-board-docs`, as the parent asked. See "Not fixed".

Validation:
- `sh .taskcheck`: Pass

### CR-6: Tests missed the failure paths

Files changed:
- `tests/test_board_branch.py` (7e3b165, cb6ac1e)

Problem:
There were no tests for: the init rollback, a `done` push that fails or loses a race, a stray `board` branch, the no-upstream fetch, and split/redo/drop or the quality-gate claimed_version on the board.

Fix:
Tests already in HEAD (7e3b165 and earlier), which I reviewed:
- init refused because a `board` branch already exists on the remote: neither ref changes and the local move is undone (`InitRefusals.test_existing_remote_board_branch_without_tasks_is_not_overwritten`).
- local `board` branch without a remote (`NoRemote.test_init_with_an_existing_board_branch_without_tasks_undoes_the_move`).
- `done` losing the race on the board side and on the main side.
- stray `board` branch.
- no upstream.
- redo, split, hold/drop.
- quality-gate exemption read from the board history.

Added in cb6ac1e:
- `InitRefusals.test_main_moving_during_the_push_lands_neither_ref_then_retry_migrates`: a pre-receive hook moves main during the atomic init push. Only the other agent's main lands, `board` is not created, the local main goes back to its old commit with `tasks/`, and running `board init` again migrates on top of the new main.
- `DoneOnBoard.test_done_whose_push_is_refused_lands_no_code_and_works_once_allowed`: a hook declines the push. The result is PUSH FAILED with "Nothing changed on the board", main and `board` are unchanged and the task stays in_progress. After the hook is removed, `done` lands code and status, with exactly one done commit.
- `RunnerDetection.test_stray_board_branch_is_not_a_migrated_board_for_the_runner`.

Validation:
- `sh .taskcheck`: Pass

### CR-7: `watch`/dashboard picked the ref before fetching

Files changed:
- `tasks.py`, `dashboard/server.py` (7e3b165)

Problem:
The ref was chosen once, before the first fetch, so after a migration the dashboard kept showing main's now-empty board.

Fix:
`cmd_watch` now fetches and then chooses the ref again on every loop. `Board.refresh()` also fetches before it calls `self.ref()`. I verified this in the code.

Validation:
- `StaleClone.test_watch_in_a_clone_that_has_not_fetched_the_migration`: Pass
- `sh .taskcheck`: Pass

### CR-8: `board init` without a remote did not roll back

Files changed:
- `tasks.py` (7e3b165)

Problem:
If `git branch board` failed in a repo without a remote, main was left without `tasks/` and there was no board branch.

Fix:
The branch is now created with `update-ref refs/heads/board <c> ""` (create only). If that fails, `reset --hard` puts main back and the command exits with REFUSED. `board init` also refuses up front when remotes exist but the branch has no upstream. I verified this in the code.

Validation:
- `NoRemote.test_init_with_an_existing_board_branch_without_tasks_undoes_the_move`: Pass
- `sh .taskcheck`: Pass

## Not fixed

### CR-5 (part): templates/claude-agents/*.md and AGENTS.md still point at `tasks/<id>.md`

Status:
Out of scope

Reason:
These files are not in this task's `touches`. The board task `p1-board-docs` was created to update the docs and templates for the board branch, and the parent said not to edit them here.

### CR-6 (part): `claimed_version` beyond the exemption tests

Status:
Not fixed. Coverage is judged sufficient.

Reason:
`QualityGateOnBoard` already reads the planned exemption from the claim on the board, also for a claim made before the migration. I did not add anything further.

## Validation summary

Focused tests:
- This sandbox only allows `sh .taskcheck` as a test command. It runs tests/test_board_branch.py first.

Full test suite:
- `sh .taskcheck` (tests/test_board_branch.py, test_skip_touches, test_sync_merge, test_assumptions, test_done_gate, test_wip_backup, test_quality_gate, test_overbudget, test_chores, tests/test_publish.sh): Pass

Lint/type-check/build:
- Not applicable (stdlib Python, no linter configured)

`.taskcheck`:
- Pass

Remaining unresolved findings:
0 in scope. The template/AGENTS.md part of CR-5 is deferred to p1-board-docs.

## Final status

All validated findings fixed and validation passed.
