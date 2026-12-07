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

## Round 2

Date: 2026-12-07

Scope: The second-round findings CR-1, CR-2 and CR-3 under "New findings" in `reviews/chore-extras/review.md` (reviewed revision 248287c). The parent approved all three.

IMPORTANT: Nothing was executed in this round either. `python3 -I tests/test_extras.py` was denied in this sandbox (permission prompt). The tests and `.taskcheck` were not run. I checked every change by reading it against `tasks.py` and the test fixtures.

### Fixed findings (round 2)

#### CR-1 (round 2) - The "already merged" skip was based on the commit subject only, so new commits could be dropped

Files changed:
- `tasks.py` (`build_extras`)
- `tests/test_extras.py`

Problem:
`build_extras` skipped the chore merge whenever extras' first-parent history already had a `chore: <id>: ` subject. Commits added after a partial `done` never reached extras. They were then lost by the `reset --hard @{u}` that runs after the task is marked done.

Fix:
The decision is now based on content, in this order:
1. If `main..chore` is empty, print the unchanged "has no code commits" note.
2. If `old` is set and `git cherry <old> <chore> <main>` prints no line starting with `+` (every chore commit has an equivalent patch on extras), print "note: extras already has all of <id>'s commits (an earlier done got that far): not merging it again".
3. Otherwise, merge as usual. A second `chore: <id>:` merge is correct then, because it carries new changes.

Tests:
- The fixture that hand-builds the earlier merge is now a helper, `push_c1_merge_to_extras_by_hand`. The existing double-merge test uses it and expects the new note text.
- New test `test_done_again_with_a_new_commit_after_extras_was_pushed_merges_the_new_commit`:
  - one more commit (`test_c1_more.txt`) after the hand-made merge;
  - done must not print "already has";
  - `test_c1_more.txt` must reach extras but not main;
  - the newest first-parent subject on extras must be `chore: c1: Chore one`;
  - c1 must be marked done.

Validation:
- `python3 -I tests/test_extras.py` - Not run (Python execution denied)

#### CR-2 (round 2) - A done killed during the check left the clone detached, and later commands stopped publishing

Files changed:
- `tasks.py` (`import signal`, `EXTRAS_RETURN`, new `return_from_extras()`, `build_extras`, `main()`)
- `tests/test_extras.py`

Problem:
The return to the branch was in a `finally`, which does not run on SIGTERM, SIGHUP or SIGKILL. A detached clone makes `sync()` a no-op and `update()` commit without pushing. A failed restore only printed a warning.

Fix:
- (a) While ROOT is detached for the checks, SIGTERM and SIGHUP raise `SystemExit`, so the `finally` runs. SIGHUP is only handled where the `signal` module has it, which excludes Windows. The previous handlers are restored at the start of the `finally`.
- (b) Before detaching, the branch to return to (or the commit, if HEAD was already detached) is written to `git rev-parse --git-path tfp-extras-branch`. The file is deleted when the detach fails, and after a successful restore.
- (c) `main()` calls `return_from_extras()` before every command:
  - if the marker exists and HEAD is detached, it runs `git checkout -q -f <branch>`, prints "note: a done that was stopped while checking left this clone on extras: back on <branch>" to stderr, and deletes the marker;
  - if HEAD is on a branch, it only deletes the stale marker;
  - outside a git repository, it does nothing;
  - if the checkout fails, it exits with an ERROR that names `git checkout -f <branch>`.
- (d) If the restore in the `finally` fails, done now exits with "ERROR: could not return this clone to <branch> ...: run `git checkout -f <branch>` before anything else. Nothing was pushed." This happens before any push or `update()`. The marker stays, so the next tasks.py command retries the restore.

Tests:
- New test `test_a_clone_left_detached_by_a_killed_done_goes_back_to_its_branch`:
  - write the marker and detach the clone by hand, then run `tasks.py status`. Expected: "back on main" on stderr, the clone on `main`, the marker gone;
  - write a stale marker on an attached clone and run `status`. Expected: no note, the marker gone.
- The flaky-check test also asserts that no marker is left after a REFUSED from the check.

Residual risks, not changed (outside the finding, noted for the parent):
- `run_check` starts the check in its own session. On a SIGTERM, `communicate()` is interrupted and the `finally` checks out the branch, but the check process tree is not killed. It may keep running in the clone. A required-task `done` has the same behaviour.
- `return_from_extras()` cannot tell a live `done` from a dead one. A second tasks.py command started in the same clone while a chore's check is running would move the clone back to its branch under the running check. Heartbeats run in a separate clone (agents.py), so the runner does not do this.

Validation:
- `python3 -I tests/test_extras.py` - Not run (Python execution denied)

#### CR-3 (round 2) - The ignored-dependencies test did not ignore anything and did not prove the merged commit

Files changed:
- `tests/test_extras.py` (`test_check_runs_in_the_clone_with_its_ignored_dependencies`)

Problem:
`commit()` overwrote `.gitignore` with `x\n`, so `deps/` was only untracked, not ignored. `test -e test_c1.txt` also holds on the chore's own HEAD.

Fix:
- `self.commit(".gitignore", "deps/\n")` now commits the real content.
- Chore c2 is done first. This puts `test_c2.txt` on extras only, and the test asserts that the clone no longer has the file afterwards.
- c1's check is `git check-ignore -q deps/installed && test -e deps/installed && test -e test_c1.txt && test -e test_c2.txt`. `test_c2.txt` exists only on the merge of extras and c1, so a passing check proves it ran in ROOT on the merged commit, with an ignored dependency present.

Validation:
- `python3 -I tests/test_extras.py` - Not run (Python execution denied)

### Validation summary (round 2)

Focused tests:
- `python3 -I /home/eric/work/tfp-agents/agent-3/tests/test_extras.py` - Not run: the sandbox requires approval for Python execution

Full test suite:
- Not run (same reason)

Lint/type-check/build:
- Not applicable (stdlib Python, no linter configured)

`.taskcheck`:
- Not run (needs Python execution)

Remaining unresolved findings:
0 of the round-2 findings. TW-1 is still deferred to `chore-taskfiles`.

## Final status

Fixes completed, but validation has not run:
- round 1: CR-1, CR-3 and CR-4 are fixed in the code;
- round 2: CR-1, CR-2 and CR-3 are fixed in the code.

No tests and no `.taskcheck` could be executed in this sandbox in either round. Before verifying any criterion, the parent must:
- run `python3 -I tests/test_extras.py` and `.taskcheck`;
- re-run test-writer and code-reviewer on the changed code, because the code changed after the review.
