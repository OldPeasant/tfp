# Code Review

Date: 2026-12-07

Task: p1-board-branch: Board on its own branch

Scope: `git diff origin/main...HEAD` (902fe9d..741625e), covering tasks.py, agents.py, board.py, dashboard/server.py, dashboard/taskedit.py, .taskcheck and tests/test_board_branch.py. Round 3 reviewed the task code up to 7c1d620. This round looks mainly at what came after that:
- eb0a4f3 and 741625e: tests only;
- the merges of origin/main (3085a96, d7b01af, 88b26cb, 770180b);
- whether the commands main gained (extend, confirm/reject, chores and `done` to `extras`, the runner's chore loop, `return_from_extras`) work on a migrated board;
- whether the merge resolution in tasks.py and .taskcheck is sound.

Requirements:
- Acceptance criteria and recorded assumptions in tasks/p1-board-branch.md
- AGENTS.md task protocol (compare-and-swap pushes, LOST RACE, `done` pushes code only after the check, chores go to `extras`)
- README.md "Contest quick start" (which TFP files a project gets)
- tasks/p1-board-docs.md (the follow-up that owns template and AGENTS.md changes)
- Parent instructions: check the merge resolution and main's new commands on a migrated board

Git range:
- Branch: main
- HEAD: 741625efff19cb20509c5d4289487cc4b7b2ef4c
- Base/start: 902fe9d44405618023b50f3e427af8322fd0aa4d (`git merge-base HEAD origin/main`, which is equal to origin/main)
- Commits reviewed: 15 in `origin/main..HEAD`, 6 of them new since round 3 (eb0a4f3, 3085a96, d7b01af, 88b26cb, 770180b, 741625e)
- Uncommitted changes: only the untracked `.scratch/`, which is not reviewed

Method:
- Read the full three-dot diff and the affected functions in full: `update`, `publish`, `publish_board`, `board_loc`, `sync`, `cmd_done`, `done_chore`, `build_extras`, `cmd_extend`, `cmd_review_assumption`, `cmd_hold`, `cmd_split`, `cmd_redo`, `cmd_status`, `frozen`/`set_frozen`, and the agents.py run loop.
- Read the combined diffs (`git show --cc`) of the merge commits.
- Ran `sh .taskcheck` on HEAD. It passed (`TASKCHECK_PASS`), and the run includes tests/test_board_branch.py.

Summary: 0 P0, 0 P1, 0 P2, 1 P3

## Merge resolution

- 3085a96 (eb0a4f3 + main e5887f0) is the only merge with conflicts.
    - In tasks.py, the conflict was the import line. The resolution keeps both `atexit` (this task) and `signal` (main's chore checks).
    - The second conflict hunk in `cmd_done` is a clean combination: `stray_tasks() or open_criteria` runs first, then main's `is_chore` branch goes to `done_chore`. So the stray-`tasks/` refusal also covers chores, and it still runs before any check or push.
    - In .taskcheck, the resolution keeps the union of both test lists: tests/test_board_branch.py plus main's new test_extras.py and test_chore_runner.py.
- d7b01af, 88b26cb and 770180b are plain catch-up merges.
- `git diff 7c1d620 HEAD` on tasks.py and agents.py shows only main's changes (extras/chores, the runner's chore budget). No production change for this task was made after round 3, so the round-3 conclusions about the task's own code still hold.

## Main's new commands on a migrated board

- `extend`, `confirm` and `reject` (`cmd_review_assumption`, which passes a callable `msg` and an `extra` that returns `[]`), `hold` on a todo task, `unhold`, `undrop` and `assume` all go through `update()`.
    - On a migrated board, `update()` sends every write to `publish_board()`, which is a plumbing commit on `board` and a non-forced push. These writes therefore inherit the compare-and-swap and LOST RACE handling.
    - `m = msg(t) if callable(msg) else msg` comes before the `board_loc()` branch, so the callable message works on both paths.
- `done` for a chore:
    - `done_chore()` sends the code to `extras` via `build_extras` (a temporary worktree from `extras`/main, which has no `tasks/` after migration). The status goes to `board` through `update()` without `with_code`.
    - Main gets neither, and `git reset --hard @{u}` brings the clone back to main.
    - `claimed_version()` and `quality_gate()` read the board ref.
- The runner:
    - Its loop runs `git pull --rebase --autostash` (a fetch of origin, which includes `origin/board`) before `tasks.load()`, so chore selection (`ranked`, `chore_refusal`, `is_chore`) and `frozen()` read the fetched board.
    - The new runner code adds no `tasks/<id>.md` paths to prompts.
- Every remaining use of `DIR` or of a `tasks/` path in tasks.py comes after `load()`, is limited to unmigrated boards, or uses an explicit ref: `frozen()`, `set_frozen()`, the `split` `create()` called from `update()`, the `cmd_redo` `@{u}` read guarded by `not board_loc()`, and `claimed_version()`.
- Test evidence: `MainCommandsOnBoard.test_extend_confirm_and_reject_write_to_board_only` and `MainCommandsOnBoard.test_done_of_a_chore_puts_code_on_extras_and_status_on_board` (741625e). They check:
    - the writes land on `board`;
    - main does not move and gets no `tasks/` folder;
    - `extras` gets the chore code without `tasks/`;
    - `status` reports extras.

  Both tests pass as part of `sh .taskcheck`.

## Acceptance criteria

All five criteria are covered by code and tests. They were confirmed in earlier rounds and are unchanged by the merges:
1. Reads come from `origin/board` and writes use plumbing with compare-and-swap.
2. `done` pushes the code to main and the status to `board` in one atomic push.
3. `board init` moves `tasks/` in one commit on each side, and the runner, board.py and the dashboard read from `board`.
4. Unmigrated projects are detected automatically.
5. Tests: concurrent claims with one winner, the migration round trip, an unmigrated project.

This reviewer re-ran `.taskcheck` on the merged code, and it passed.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | The board edit hint names `dashboard/taskedit.py`, which a project set up per the README does not contain, and writes a scratch `t.md` into the working tree (carried over from round 3, still unfixed)**
    - File: `tasks.py:802-803` (`BOARD_EDIT`), used by `stray_tasks()` (tasks.py:812-815) and the `drop` orphan hint (tasks.py:1789-1790)
    - Category: Integration
    - Problem:
        - README.md:36 copies only `tasks.py, agents.py, board.py, repos.py, AGENTS.md, .gitignore` into a project. `dashboard/taskedit.py` lives only in the TFP checkout (it reads the project from `TASKS_ROOT` or the current directory, dashboard/taskedit.py:39).
        - The hint `python dashboard/taskedit.py <id> < t.md`, run from a migrated project's root, therefore fails with "No such file".
        - The hint also tells people to create `t.md` at the project root. `dirty()` ignores untracked files, so that file can later slip into a `git add -A` commit.
    - Why it matters: on a migrated board, this hint is the only guidance for editing a task, for example fixing orphaned deps after `drop`. The first command a human copies from it fails.
    - Suggested fix: name the script relative to the TFP checkout (for example `python <tfp>/dashboard/taskedit.py <id> < /tmp/t.md`), or point only at the dashboard's editor. Use a scratch path outside the repo. Alternatively, defer the wording to p1-board-docs and record it in quality.json.

## Review conclusion

No material issues found.

The merge resolution in tasks.py (the import union and the `stray_tasks`/`done_chore` ordering in `cmd_done`) and in .taskcheck (the union of test lists) is sound.

All the commands main added (extend, confirm/reject, the chore `done` to `extras`, the runner's chore loop) write to `board` through `update()`/`publish_board()` and read the fetched board on a migrated project. Tests cover this and pass under `sh .taskcheck`.

Only the round-3 P3 hint issue remains. It is optional and can be fixed here or in p1-board-docs.
