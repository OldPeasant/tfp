# Code Review

Date: 2026-12-07

Task: chore-taskfiles - done on a chore: task-file changes in the chore's commits go to main, not only extras

Scope: `git diff b58cab1..HEAD -- tasks.py tests/` (final code at HEAD 2196060: `publish_chore_board`, its call and failure handling in `done_chore`, the `failed` branch name in the give-up messages, and the new tests in tests/test_extras.py)

Requirements:
- tasks/chore-taskfiles.md (acceptance criteria 1-2 and the recorded assumption: publish before the extras build)
- AGENTS.md (task protocol step 7, chores, evidence, quality gate)
- Existing conventions in tasks.py (`publish()`, `update()`, `sync()`, `board_loc()`, `stray_tasks()`, `pushed`/`refused`/`lost_race`/`push_failed`, `build_extras`)
- Previous review (reviews/chore-taskfiles/review.md, revision 820ce47) and reviews/chore-taskfiles/fixes.md

Git range:
- Branch: main
- HEAD: 2196060
- Base/start: b58cab1a1b8f4536ab9bc7f644d7e0f81fad4c3e
- Commits reviewed: 5 (68fccd5, ad4a92f, ce442e7, b341365, 2196060)

Summary: 0 P0, 0 P1, 0 P2, 1 P3

Verification performed:
- Read `publish_chore_board`, `done_chore`, `cmd_done` dispatch, `publish`, `update`, `sync`, `load`, `board_loc`, `stray_tasks`, `pushed`/`refused`/`lost_race`/`push_failed` in full.
- Unmigrated board: after `sync()` the upstream is an ancestor of HEAD, so `git diff --name-only --no-renames up HEAD -- tasks` lists exactly the task files the local commits changed (`git()` runs with `-C ROOT`, so the literal `tasks` path is correct; `DIR` is only `ROOT/tasks` on an unmigrated board, see `load()`). `publish()` commits HEAD's content of those files on top of main (deletions via `--force-remove`), pushes with compare-and-swap, updates the tracking ref and rebases the local commits onto it, so task-file-only commits drop out and `chore`/`main` read afterwards give `build_extras` a chore diff without task files. On a later loop iteration the diff is empty, so nothing is republished.
- Migrated board: `cmd_done` runs `stray_tasks()` before dispatching to `done_chore`, so code carrying `tasks/` is refused earlier; `publish_chore_board` returns True when `board_loc()` is set, which fixes the ValueError (TW-1) from `DIR.relative_to(ROOT)`. The existing `tests/test_board_branch.py::test_done_of_a_chore_puts_code_on_extras_and_status_on_board` covers that path.
- Retry/refusal: a refusal exits with PUSH FAILED naming main and leaving extras and the task untouched; a lost race prints and retries immediately; any other error prints git's error and sleeps `RETRY_PAUSE`, matching the extras path and `update()`. `failed` is set before every `continue`/push, so the `for/else` messages name the branch whose push failed last (main or extras).
- Previous findings: CR-1 (wording / missing pause / wrong branch in the give-up message) is resolved by ce442e7. CR-2 (no tests for refusal / lost race of the new publish) is resolved by b341365: tests for refusal, one lost race, persistent lost races (BUSY on main), one transient GH006, and persistent GH006 (PUSH FAILED naming main).
- Criterion 1: met by the code above; tests confirm new, hand-edited and deleted task files reach main, the chore merge on extras changes only the code file, and later main edits of the same task file merge cleanly into extras on the next chore.
- Criterion 2: `test_task_files_committed_by_a_chore_go_to_main_not_only_extras` (new task on main after done, exactly one `chore: c1:` merge on extras, main without `test_c1.txt`).
- `sh .taskcheck` could not be run by this reviewer: the sandbox denied the command. The fixes report records a passing `.taskcheck` for this code; the parent worker must re-run it as final validation.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | Docstring says a refused publish is retried**
    - File: `tasks.py:1431`
    - Category: Quality
    - Problem: The `publish_chore_board` docstring says it returns False "if the push failed (lost race or refused: the caller re-syncs and retries)". Since ce442e7 the caller retries only lost races and other errors; a refusal ends with PUSH FAILED (`tasks.py:1459`).
    - Why it matters: A reader of the helper is told the opposite of what the caller does on a refusal.
    - Suggested fix: Reword to e.g. "Returns False if the push failed: the caller exits on a refusal, re-syncs and retries otherwise."

## Review conclusion

No material issues found. Previous CR-1 and CR-2 are resolved; the remaining P3 is an optional docstring correction. The parent worker still needs to confirm `.taskcheck` passes on HEAD, because this reviewer could not run it.
