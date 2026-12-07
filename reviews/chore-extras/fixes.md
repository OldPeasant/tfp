# Fix Report

Date: 2026-12-07

Task: chore-extras - done on a chore targets the extras branch

Scope: The current task. The parent approved findings CR-1, CR-3 and CR-4 from `reviews/chore-extras/review.md`. CR-2 is not in this list. TW-1 from `reviews/chore-extras/tests.md` was deferred to a separate task.

IMPORTANT: Nothing was executed. Running `python3 -I tests/test_extras.py` was denied in this sandbox (permission prompt). The tests and `.taskcheck` were also not run. I checked every change only by reading it against `tasks.py` (`git`, `pushed`, `refused`, `lost_race`, `push_failed`, `checked_ok`, `check_cmd`, `dirty`, `update`). The parent must run the suite before verifying anything.

## Fixed findings

### CR-1 - The repeated check runs in a fresh worktree without the clone's ignored dependencies

Files changed:
- `tasks.py` (`build_extras`)
- `tests/test_extras.py`

Problem:
The chore's check ran with cwd set to a temporary `git worktree`. That worktree has no ignored dependency dirs (`node_modules`, `.venv`, caches), so the check failed on typical projects.

Fix:
- The merges still happen in the temporary worktree. The worktree is now removed in a `finally` as soon as the merged commit is known, before any check runs.
- Unless `--skip-check` is given, `build_extras` then:
  - records ROOT's branch (`git symbolic-ref -q --short HEAD`, or the commit if HEAD is detached);
  - runs `git checkout -q --detach <merged>` in ROOT. The clone is clean because `cmd_done` refuses a dirty tree. If the checkout fails (for example, an untracked file is in the way), it exits with REFUSED, git's message, and "Nothing changed";
  - runs the check `runs` times in ROOT, with `cmd = check_cmd()`, which now reads the merged commit's `.taskcheck`;
  - in a `finally`, always runs `git checkout -q -f <branch>`, so a `sys.exit` from `checked_ok` also restores the branch. `-f` is safe here because the tree was clean before, so only the check can have changed tracked files.
- Tests:
  - the flaky-check test now also asserts that the clone is back on `main` with a clean tracked tree (the "temp worktree gone" assertion is kept);
  - the main-conflict test asserts that the clone is on `main`;
  - new test `test_check_runs_in_the_clone_with_its_ignored_dependencies`: an ignored `deps/installed` file exists only in the clone, and the check `test -e deps/installed && test -e test_c1.txt` must pass, which proves it ran in ROOT on the merged commit.

Validation:
- `python3 -I tests/test_extras.py` - Not run (Python execution denied)

### CR-3 - A non-race extras push failure was retried with no pause and reported as BUSY

Files changed:
- `tasks.py` (`done_chore`)

Problem:
A push failure that was neither a lost race nor a refusal was retried immediately. After 5 failures it was reported as "BUSY: extras kept changing", without `RACE_HINT` and without `push_failed`.

Fix:
This now mirrors `update()`:
- a lost race prints the existing "extras changed while checking; merging again" message;
- any other failure prints "pushing extras failed (...); trying again" and sleeps `RETRY_PAUSE`;
- after the loop, a last failure that was not a lost race calls `push_failed(...)`, which writes the runner's push-failure file;
- otherwise it exits with a BUSY message that now contains `RACE_HINT` ("lost the push race 5 times").

No new test was added: it would need a remote that fails transiently.

Validation:
- `python3 -I tests/test_extras.py` - Not run (Python execution denied). The existing race test still expects the unchanged lost-race message.

### CR-4 - Re-running done after extras was pushed could add a second `chore: <id>` merge

Files changed:
- `tasks.py` (`build_extras`)
- `tests/test_extras.py`

Problem:
If an earlier `done` pushed extras but failed to mark the task done, a later `done` could merge the chore into extras a second time.

Fix:
Before the chore merge, `build_extras` looks for a subject starting with `chore: <id>: ` in `git log --first-parent --merges --format=%s <old>`. If one exists, it prints "note: extras already has <id> merged (an earlier done got that far): not merging it again" and skips the merge. Merging main into extras still happens if main moved. Otherwise nothing changes, `new == old`, nothing is pushed, and the task file is marked done.

New test `test_done_again_after_extras_was_pushed_does_not_merge_the_chore_twice`:
- after the claim, another clone pushes a hand-built `chore: c1: Chore one` merge to extras;
- `done c1` must print the note;
- extras must still contain exactly one `chore: c1: ` subject and be unchanged;
- `tasks/c1.md` on main must be `status: done`.

Validation:
- `python3 -I tests/test_extras.py` - Not run (Python execution denied)

## Not fixed

### TW-1 - Task-file changes in a chore's commits go to extras only

Status:
Out of scope

Reason:
The parent deferred it to a separate task.

### CR-2 - Race and main-conflict tests missing

Status:
Out of scope

Reason:
The parent did not include it in the approved list. The test-writer's report already lists tests for both paths (`test_lost_push_race_on_extras_is_retried_on_top_of_the_winner`, `test_main_conflicting_with_extras_is_refused_with_hold_hint`).

## Validation summary

Focused tests:
- `python3 -I tests/test_extras.py` - Not run: the sandbox denied Python execution (tried with the absolute path as well)

Full test suite:
- Not run (same reason)

Lint/type-check/build:
- Not applicable (stdlib Python, no linter configured)

`.taskcheck`:
- Not run (needs Python execution, which was denied)

Remaining unresolved findings:
0 of the approved findings. TW-1 and CR-2 are out of this fixer's scope.

## Final status

Fixes completed, but validation has not run: the approved findings CR-1, CR-3 and CR-4 are fixed in the code, but nothing (tests or `.taskcheck`) could be executed in this sandbox. The parent must run `python3 -I tests/test_extras.py` and `.taskcheck` before verifying any criterion.
