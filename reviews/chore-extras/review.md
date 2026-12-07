# Code Review

Date: 2026-12-07

Task: chore-extras - done on a chore targets the extras branch

Scope: Second review round, on the final code after the fixes. Diff `git diff 91cddff..248287c -- . ':(exclude)tasks'` (tasks.py, tests/test_extras.py, .taskcheck; reviews/ read as context). Task commits: 02b20de (implementation), f31fe1c (tests), 56c1adc (more tests, reports), 248287c (fixes for CR-1, CR-3, CR-4 of round 1). Reviewed revision: 248287c. HEAD 6be5e70 only adds `tasks/chore-taskfiles.md`, the follow-up task for TW-1.

Requirements:
- tasks/chore-extras.md acceptance criteria and the assumptions recorded there
- reviews/chore-extras/review.md (round 1, CR-1..CR-4), fixes.md, tests.md
- AGENTS.md (task protocol, Evidence, Chores)
- Existing conventions in tasks.py (update/publish/pushed/refused/lost_race/push_failed, delete_wip) and agents.py (heartbeat clone, park)

Git range:
- Branch: main
- HEAD: 6be5e70 (reviewed code: 248287c)
- Base/start: 91cddff08ae64c2f278821454374ce0275036df9 (merge-base with origin/main)
- Commits reviewed: 4 code commits (02b20de, f31fe1c, 56c1adc, 248287c)

Summary: 0 P0, 0 P1, 2 P2, 1 P3

Tests were not run by the reviewer. This sandbox denied running `python3 -I tests/test_extras.py` (Bash permission). Every test was traced by hand against the current tasks.py instead (see "Test file review"). All acceptance criteria in the task file are still unticked, so nothing is claimed without evidence yet. Criterion 6 and the `.taskcheck` change still need a real run before `verify`.

## Status of the round-1 findings

- CR-1 (check in a fresh worktree without ignored deps): fixed. Merges still happen in the temporary worktree, and the worktree is removed in a `finally` before any check runs. The check now runs in ROOT, which is detached on the merged commit (`tasks.py:1144-1163`). Points checked:
    - Branch restore on `sys.exit`: `checked_ok` exits with `SystemExit`, which runs the `finally` with `git checkout -q -f <branch>`. KeyboardInterrupt also restores. Returning early with "no check configured" restores too. See CR-2 for a kill by signal, which does not.
    - Interaction with done's dirty check: `cmd_done` refuses tracked or staged changes (`dirty()`) before anything else, so `-f` on the way back can only discard what the check itself changed. `sync()` in the loop uses `--autostash` and runs while ROOT is on its branch.
    - Untracked files: if extras tracks a path that is untracked in ROOT, `checkout --detach` fails. The code then exits with REFUSED, git's message and "Nothing changed": the worktree is already gone and nothing was pushed. Untracked files that extras does not track stay and are visible to the check, as in a required-task `done`. Untracked files the check creates survive the return (`-f` only overrides them if they are in the way).
    - Concurrency with the runner: heartbeats run in a separate clone (agents.py:435, 465). The runner's wip backup in `beat()` computes `@{u}..HEAD`, which is empty on a detached HEAD, so it skips the backup and never pushes the extras merge to wip/<id>.
- CR-2 (race and main-conflict tests missing): resolved by the test-writer's additions. These tests exist: `test_lost_push_race_on_extras_is_retried_on_top_of_the_winner`, `test_main_conflicting_with_extras_is_refused_with_hold_hint` and `test_ownership_lost_during_check_is_refused_and_says_work_is_on_extras`.
- CR-3 (non-race push failure retried as BUSY): fixed (`tasks.py:1186-1201`). A lost race prints the merge-again message. Any other failure sleeps `RETRY_PAUSE`. A refusal calls `push_failed`. After 5 tries, a last failure that was not a race calls `push_failed`; otherwise it exits with BUSY containing `RACE_HINT`. This mirrors `update()`.
- CR-4 (second empty `chore: <id>` merge on re-run): the double merge is prevented, but the fix decides by commit subject only, which introduces a new problem (CR-1 below).

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | The CR-4 fix skips the chore merge based on its subject only, so commits added after a partial done are dropped silently**
    - File: `tasks.py:1123-1127` (with `tasks.py:1215`)
    - Category: Correctness
    - Problem: `build_extras` skips the chore merge whenever the first-parent history of extras has a subject starting with `chore: <id>: `. It never checks whether the chore's current commits are actually in extras. Two plausible paths reach this with new work:
        - an earlier `done` pushed extras and then failed on the board push (BUSY / PUSH FAILED in `update()`), and the agent committed more fixes before running `done` again;
        - "ownership lost during check" left the work on extras. The chore was then undropped or taken over (stale lease) and the new owner added commits.
      In both cases `done` prints "already has <id> merged", pushes nothing of the new commits, marks the task done, and then runs `git reset -q --hard @{u}`. That removes the new commits from the clone. They survive only if the runner happened to back them up to wip/<id>, in which case `delete_wip` keeps that branch with a stderr note.
    - Why it matters: A chore is reported DONE while part of its work is in neither extras nor main. The local copy is deleted, so this is silent work loss.
    - Suggested fix: Decide by content, not subject. For example, do the `--no-ff --no-commit` merge in the worktree. If `git diff --cached --quiet HEAD` shows no change, abort it and print the note. Otherwise either commit it (a second `chore: <id>:` merge is correct then, because it carries new changes) or refuse with a clear message. Add a test like `test_done_again_after_extras_was_pushed...`, but with one more chore commit after the hand-made merge. Assert that the commit's file reaches extras, or that done refuses.

- [ ] **CR-2 | If done is killed during the check, the clone stays detached on extras, and later tasks.py commands then silently stop publishing**
    - File: `tasks.py:1144-1163`
    - Category: Correctness (resilience)
    - Problem: ROOT is detached on the merged extras commit for `runs` check runs (default 3, each up to TASK_CHECK_TIMEOUT). The return to the branch is in a `finally`. That does not run when the process is killed by SIGTERM or SIGKILL. tasks.py installs no signal handler. Kills can come from the agent's shell-tool timeout on a long `done`, the runner's `kill_tree` on LOST or session end, or Ctrl-C of a parent shell group. The clone is then left on a detached HEAD, so `upstream()` is None:
        - `sync()` becomes a no-op;
        - `update()` commits board changes locally and returns success without pushing (`tasks.py:603-610`). For example, a later `claim` prints CLAIMED while main never sees it;
        - agents.py `park()` does not repair it: `rev-list @{u}..HEAD` fails, so `ahead` is "" and it returns early (agents.py:421-423).
      The round-1 worktree design left ROOT untouched on a kill, so this failure mode is new. A related smaller case: if the `-f` restore itself fails, the code only warns and goes on to push extras and call `update()` on the detached HEAD. That "succeeds" locally, and then `git reset --hard @{u}` dies.
    - Why it matters: Git is the board's source of truth. A clone that silently stops publishing board changes misleads the agent and the runner, and nothing detects it.
    - Suggested fix: Before detaching, record the branch in a git-dir file (for example `tfp-extras-return`). Restore and delete it at the start of `sync()` (or `main()`) and in agents.py `park()`. Also install a SIGTERM/SIGHUP handler that raises `SystemExit` while the check runs, so the `finally` runs on an ordinary termination. Exit (do not just warn) when the restore fails.

## P3 Low

- [ ] **CR-3 | `test_check_runs_in_the_clone_with_its_ignored_dependencies` does not set up an ignored file, and does not prove it checked the merged commit**
    - File: `tests/test_extras.py:165-166`, `tests/test_extras.py:172`
    - Category: Tests
    - Problem: `(self.w / ".gitignore").write_text("deps/\n")` is followed by `self.commit(".gitignore")`. `commit()` overwrites the file with its default text `"x\n"` (`tests/test_extras.py:59-60`), so `deps/` is untracked, not ignored. The test still passes: it distinguishes ROOT from a fresh worktree, but not for the ignored-file case its name and comment describe. Also, `test -e test_c1.txt` holds on the chore's own HEAD too, so it does not show that the check ran on the merged commit, as fixes.md claims.
    - Why it matters: The test may pass for reasons other than the behaviour it claims to cover, so a later regression in that area could go unnoticed.
    - Suggested fix: Use `self.commit(".gitignore", "deps/\n")`. To prove the merged commit, check something only it has, for example `test "$(git rev-list --parents -n1 HEAD | wc -w)" -eq 3` (HEAD is a merge), or a file another chore put on extras.

## Test file review (by reading; not executed)

I traced all 18 tests in `tests/test_extras.py` against the current code: fixtures, `--force` on every chore claim, `TASK_*`/`TASKS_*` stripped and then set per call, `TASK_CHECK` and the extra env vars passed through to `run_check`, which tasks.py's messages go to stdout or stderr, and remote refs. I found no wrong expectation that would make a test fail. Points I checked specifically:
- Chores are always claimed with `--force` (the required task `req` is ready). `req` is claimed without it, which is correct.
- Every check command that uses a script (`count.sh`, `flaky.sh`) commits and pushes the script first, so it exists in the merged commit that ROOT checks out.
- `test_done_again...`: the hand-made merge is based on main after the claim, so `main` is an ancestor of extras. `new == old`, so nothing is pushed and extras stays unchanged as asserted. The check still runs in ROOT on that commit (`.taskcheck` = `true`).
- `test_lost_push_race...`: the push from the second clone during run 1 fast-forwards extras. `pushed(base=...)` sees that extras moved, so `lost_race()` is true and the expected message is printed. The rebuild merges main again on top of the winner.
- `test_remote_refusing...`: the hook rejects only `refs/heads/extras`. `ls-remote` returns empty, so `push_moved` is False and the "hook declined" refusal leads to PUSH FAILED with "refuses pushes to extras".
- `test_ownership_lost_during_check...`: the drop runs from the second clone's committed tasks.py with `TASKS_ROOT` unset (so ROOT is the cwd) and `TASK_OWNER=human --force`. `update()` then refuses with "no longer yours" and "on extras".
- `test_status_shows_extras_ahead_of_main`: the merge-base of main and extras is main as merged by c2's build, so 3 files and 2 chores, as expected.
- `test_chore_checks_setting`: `import tasks` with cwd on `sys.path` (no `-I` on the subprocess) works.

## Review conclusion

Material issues found; fix before completing the task.

This is the second review round, on revision 248287c. Round-1 CR-1 and CR-3 are fixed correctly, and CR-2 is covered by the added tests. The CR-4 fix prevents the double merge but can silently drop chore commits (CR-1 above). Running the check in ROOT adds a detached-clone failure mode when done is killed (CR-2 above). Neither is P0/P1, and the acceptance criteria are implemented as specified. Before `done`:
- fix CR-1, and fix CR-2 or record a conscious decision with `assume`;
- run `python3 -I tests/test_extras.py` and `.taskcheck`. Neither has ever been executed by any helper, so criterion 6 still has no evidence.
