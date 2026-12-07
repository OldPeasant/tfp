# Test Report

Date: 2026-12-07

Task: chore-extras - done on a chore targets the extras branch (second round, on the final code after the fixes)

Scope: `git diff $(git merge-base HEAD origin/main)..HEAD -- . ':(exclude)tasks'`, resolved as 91cddff08ae64c2f278821454374ce0275036df9..6be5e706a6b8564902e70f6c8f46df9ef60ec3b9. The reviewed code revision is 248287c634beebb89d15dc55b5ad3ae0b8199a83 (the fix commit). HEAD 6be5e70 only adds `tasks/chore-taskfiles.md` on top of it (`git diff --stat 6be5e70 248287c` shows only that file), so the code is the same as at 248287c. Task commits: 02b20de (implementation), f31fe1c (tests), 56c1adc (more tests, reports), 248287c (fixes CR-1, CR-3, CR-4). Files in scope: `tasks.py`, `tests/test_extras.py`, `.taskcheck`, and the `reviews/chore-extras/` reports. Uncommitted input: this report and the one test added to `tests/test_extras.py` in this round. `git status` showed no other changes, apart from the untracked `.scratch/`, which is not part of the task.

Requirements:
- tasks/chore-extras.md acceptance criteria (primary) and its recorded assumptions
- reviews/chore-extras/fixes.md (what changed in 248287c)
- AGENTS.md (Evidence, Chores)
- The parent's instructions for this round
- No SPEC.md, docs/ARCHITECTURE.md or docs/QUALITY.md in this repository

## Test files changed

- `tests/test_extras.py`: 1 test added. No existing test was changed.

## Tests added or updated

Count: 1 added. The file now has 19 tests.

New test:
- `test_untracked_file_in_the_way_of_the_check_is_refused_and_nothing_changes` covers the new CR-1 path in `build_extras` where `git checkout -q --detach <merged>` fails in the clone. Setup: an untracked `test_c1.txt` in the clone, while extras tracks that file. The test expects `REFUSED: could not check out extras`, git naming the file, and that the check never ran. It also expects extras and main to be unchanged, c2 to stay in_progress, the clone to stay on `main` with the stray file untouched, the work to remain, and the temporary worktree to be gone.

### Static trace of every test against 248287c

Python could not be run, so I traced each test by hand through `cmd_done` -> `done_chore` -> `build_extras` -> `checked_ok`/`update()`. I also checked `sync`, `publish`, `pushed`/`refused`/`lost_race`, `fetch_extras`, `extras_summary`, `cmd_status`, `cmd_claim`, `cmd_drop`, `open_criteria`, `quality_gate`, `delete_wip`, and the argparse definitions (`drop --note` is required and `--force` exists, `claim --force` exists, and so do `new --chore` and `--quality-exempt`). Results:

- Old tests changed by the fix: `test_a_flaky_check_refuses_and_nothing_moves` covers the SystemExit raised by `checked_ok` inside the `try`. The `finally` runs `checkout -f main`, so the clone ends up on `main` with a clean tracked tree, and the worktree was already removed before the check. `test_main_conflicting_with_extras_is_refused_with_hold_hint` exits inside the worktree block, before the clone's HEAD is touched, so `main` holds.
- `test_check_runs_in_the_clone_with_its_ignored_dependencies`: `deps/` is ignored, and a detached checkout keeps ignored files. The check runs with cwd=ROOT (`run_check` default), and `test_c1.txt` exists on the merged commit. After `reset --hard @{u}` the clone is on `main` and `deps/installed` is still there. Consistent.
- `test_done_again_after_extras_was_pushed_does_not_merge_the_chore_twice`: the hand-built extras E has main (after the claim) as its first parent. So there is no main merge, the `--first-parent --merges` subject `chore: c1: Chore one` matches, the note is printed, `new == old`, nothing is pushed, and `update()` marks the task done. Consistent.
- `test_lost_push_race_on_extras_is_retried_on_top_of_the_winner`: the race script now runs in the clone instead of the worktree. It uses `git -C <o>` with an absolute path, so the cwd does not matter. The push of the first build fails, `pushed()` sees through `ls-remote` that extras moved, `lost_race()` is true, and the expected message is printed. The second round rebuilds on the winner, and `chore: c2: ` is not matched by the CR-4 check, so it merges. Consistent.
- `test_remote_refusing_extras_push_fails_without_marking_done`: base `old=''` gives `push_moved=False`. "pre-receive hook declined" matches `hook declined`, so `refused()` -> `push_failed` -> "PUSH FAILED ... refuses pushes to extras". The clone was already restored to `main` by the `finally`, so `test_c1.txt` still exists. Consistent.
- `test_ownership_lost_during_check_is_refused_and_says_work_is_on_extras`: the check `cd`s to clone `o`, and `ROOT` = cwd because the tests strip `TASKS_ROOT`, so the drop is published from `o`. `update()`'s guard then refuses with "no longer yours ... on extras". Consistent.
- All other tests (`creates_extras`, `one_merge_commit`, `three_times`, `required_task`, `chore_conflicting`, `status_shows`, `without_code_commits`, `no_longer_owned`, `status_and_done_without_a_remote`, `chore_checks_setting`, `repos_sync`): no assumptions they rely on changed in 248287c, and each still matches the code. `cmd_status` does not `sync()`, so an unreachable remote only drops the extras line. `git remote remove` also removes `branch.main.remote`, so `done` refuses with "no upstream". `repos.py` contains `T.git("reset", "-q", "--hard", "@{u}")` (lines 80 and 183) and no `extras` (checked with grep).

I found no test bug that I could show would fail. Risks I could not rule out without running: git version differences in message wording ("hook declined", "fetch first", "untracked working tree files would be overwritten"). The assertions avoid depending on git's wording except for file names.

## Requirement coverage

None of these tests were run (see "Focused test execution"), so every result is "Not run".

| Requirement | Tests | Command | Result |
|---|---|---|---|
| 1. `done` on a chore targets extras: creates it from main, merges origin/main first, one merge commit per chore, checks, pushes; only main -> extras | `test_done_on_chore_creates_extras_and_leaves_main_without_its_code`, `test_each_chore_is_one_merge_commit_and_main_is_merged_in_first`, `test_lost_push_race_on_extras_is_retried_on_top_of_the_winner`, `test_remote_refusing_extras_push_fails_without_marking_done`, `test_chore_without_code_commits_marks_done_and_merges_nothing`, `test_main_conflicting_with_extras_is_refused_with_hold_hint`, `test_chore_conflicting_with_extras_is_refused`, `test_done_again_after_extras_was_pushed_does_not_merge_the_chore_twice` | `python3 -I tests/test_extras.py` | Not run: Python execution was denied by the sandbox permission system |
| 2. The check runs several times (default 3, configurable); any failure refuses | `test_check_runs_three_times_by_default_and_is_configurable`, `test_a_flaky_check_refuses_and_nothing_moves`, `test_chore_checks_setting`, `test_check_runs_in_the_clone_with_its_ignored_dependencies`, `test_untracked_file_in_the_way_of_the_check_is_refused_and_nothing_changes` | `python3 -I tests/test_extras.py` | Not run: Python execution denied |
| 3. A chore's work never reaches main; only the task file goes to main | `test_done_on_chore_creates_extras_and_leaves_main_without_its_code`, `test_each_chore_is_one_merge_commit_and_main_is_merged_in_first`, `test_ownership_lost_during_check_is_refused_and_says_work_is_on_extras`, `test_chore_no_longer_owned_is_refused_before_touching_extras`, `test_required_task_still_goes_to_main` | `python3 -I tests/test_extras.py` | Not run: Python execution denied |
| 4. `status` shows extras ahead of main (chores, files) and the total of chores merged | `test_status_shows_extras_ahead_of_main`, `test_status_and_done_without_a_remote` | `python3 -I tests/test_extras.py` | Not run: Python execution denied |
| 5. `repos sync` publishes main only | `test_repos_sync_publishes_main_only`; also confirmed statically: `grep -n 'extras\|"reset", "-q", "--hard", "@{u}"' repos.py` -> only lines 80 and 183 (the reset), no `extras` | `python3 -I tests/test_extras.py`; the grep | Test: Not run (Python denied). The grep ran and supports the criterion |
| 6. Tests for done -> extras, the one-merge-commit shape, the repeated check, main untouched | All of the above | `python3 -I tests/test_extras.py` | Not run: Python execution denied |

## Focused test execution

Command:

`python3 -I /home/eric/work/tfp-agents/agent-3/tests/test_extras.py`

Result:

Not run. The command was denied by the sandbox permission system ("Permission to use Bash has been denied"). Most other Bash commands were denied too; only a few single `git`/`grep` commands were allowed. The tests have never been executed in any round. The parent or a human must run them before any criterion is verified.

## Full test execution

Command:

`.taskcheck` (runs `tests/test_*.py`, which includes `tests/test_extras.py`, plus `bash tests/test_publish.sh`)

Result:

Not run: it needs Python, which is denied in this sandbox.

## .taskcheck

Result:

Not run: the file is present, but running it needs Python, which was denied.

## Bugs found

None found in this round. No defect was confirmed, because nothing could be run.

Earlier finding TW-1 (task-file changes in a chore's commits go to extras only) was deferred by the parent to the separate task `chore-taskfiles` (commit 6be5e70). It is not repeated here.

Observations on the fixes, from reading the code. They are not defects:
- CR-1: `git checkout -q -f <branch>` in the `finally` discards changes the check made to tracked files. The clone was clean before (`cmd_done` refuses a dirty tree), so no user work is lost. Untracked files the check creates stay in the clone, as they would for a required task's check.
- CR-1: if ROOT was detached before `done`, `branch` is the commit hash, and it is restored to that. Not tested; low risk.
- CR-4: the "already merged" check reads only first-parent merge subjects of extras. A chore id is followed by `: ` in the subject, so `c1` does not match `c10`.

## Coverage

Status: unavailable. The project has no coverage tooling configured: no coverage config, and no coverage command in `.taskcheck`. The tests also run `tasks.py` as subprocesses against temporary git repos, which would need subprocess coverage set up. Separately from that, no Python could be run in this sandbox: every `python3` invocation was denied by the permission system.

Metric: whole-file coverage of task-changed production files (not measured).
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-extras. Base 91cddff08ae64c2f278821454374ce0275036df9 (`git merge-base HEAD origin/main`, as the parent specified). HEAD 6be5e706a6b8564902e70f6c8f46df9ef60ec3b9. Final code revision 248287c634beebb89d15dc55b5ad3ae0b8199a83. Task code commits 02b20de, f31fe1c, 56c1adc, 248287c, taken from `git log` and the scope diff.
- Source/test snapshot identifier (including uncommitted inputs): `tasks.py` as committed at 248287c (unchanged at HEAD). `tests/test_extras.py` is 248287c plus the one uncommitted test added in this round. Content hashes could not be computed because `sha256sum` and `git hash-object` were not run (Bash is mostly denied).
- Exact included files; renamed/deleted/excluded files and reasons: production scope is `tasks.py`, specifically `chore_checks`, `fetch_extras`, `extras_summary`, `build_extras`, `done_chore`, `checked_ok`, the `cmd_done` dispatch, the `cmd_status` line, and `check_cmd`/`run_check` parameters. Excluded: `.taskcheck` (configuration), `tests/test_extras.py` (test), and `reviews/` (reports). No renames or deletions.
- Provider/version, command, working directory, and test selection: none. No provider is configured, and Python execution was denied.
- Run start/completion time and exit status: no run.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: not applicable; there is no output.
- Final run after latest test additions and production fixes: no. Nothing could be run.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A (not measured) | N/A (not measured) | N/A (not measured) |

There is no aggregate: `tasks.py`, the only production file in scope, was not measured.

Without measurement, I mapped the paths changed in 248287c to tests by reading the code:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `build_extras`: check in ROOT detached on the merged commit, return to the branch in `finally` | Criterion 2 (CR-1) | `test_check_runs_in_the_clone_with_its_ignored_dependencies`, `test_a_flaky_check_refuses_and_nothing_moves` (both not run) |
| `tasks.py` `build_extras`: `checkout --detach` fails -> REFUSED, nothing changed | Error path (CR-1) | Added `test_untracked_file_in_the_way_of_the_check_is_refused_and_nothing_changes` (not run) |
| `tasks.py` `build_extras`: `checkout -f <branch>` failure warning | Defensive | Left uncovered: it cannot be triggered deterministically after a successful detach; low risk |
| `tasks.py` `build_extras`: chore already on extras -> no second merge | CR-4 | `test_done_again_after_extras_was_pushed_does_not_merge_the_chore_twice` (not run) |
| `tasks.py` `done_chore`: lost race -> "merging again" | Criterion 1 (CR-3) | `test_lost_push_race_on_extras_is_retried_on_top_of_the_winner` (not run) |
| `tasks.py` `done_chore`: refused push -> PUSH FAILED | Criterion 1/3 | `test_remote_refusing_extras_push_fails_without_marking_done` (not run) |
| `tasks.py` `done_chore`: other push failure -> sleep and retry; after 5 tries `push_failed` or BUSY | CR-3 | Left uncovered: needs a remote that fails transiently or 5 forced races in a row; would need mocking that the subprocess-based tests do not support |
| `tasks.py` `done_chore`: `fetch_extras` returns None -> PUSH FAILED | Error path | Left uncovered: the remote would have to fail between `sync()` and `ls-remote` |
| `tasks.py` `build_extras` / `done_chore`: `--skip-check` and "no check configured" | Minor | Left uncovered; low risk |

Follow-up needed: run `python3 -I tests/test_extras.py` and `.taskcheck` in an environment that allows Python. Coverage numbers would need subprocess-aware coverage tooling, which is a project decision outside this task.

## Unable to test

- No test could be run, because Python execution was denied in this sandbox. Follow-up is required: the parent or a human must run `python3 -I tests/test_extras.py` and `.taskcheck`, and fix any of the 19 tests that fail on their first run.
- Coverage could not be measured: no tooling is configured, and Python was denied.
- The non-race push retry and the 5-failure `push_failed`/BUSY exits (CR-3) are not covered; see the table above.

## Summary

Meaningful task behavior remains untested and requires follow-up. I traced all 18 existing tests in `tests/test_extras.py` against the final code (248287c) and found no test bug. I added 1 test for the new CR-1 path where the clone can't check out the merged commit. None of the 19 tests could be run, because Python execution was denied in this sandbox, so no criterion is verified by this report. No production defect was found.
