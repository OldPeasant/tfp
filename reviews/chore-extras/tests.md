# Test Report

Date: 2026-12-07

Task: chore-extras - done on a chore targets the extras branch (third round, on revision 3993239 after the round-2 fixes)

Scope: `git diff $(git merge-base HEAD origin/main)..HEAD -- . ':(exclude)tasks'`, resolved as f73557cee27bfa146f4c677bb11bfb25f6c9eaf1..399323981c85cc69766c42ca3450a4ab87a97e42. Base = `git merge-base HEAD origin/main` = origin/main = f73557c. HEAD = 3993239. Task commits (`git log --oneline base..HEAD`): c162b81 (implementation), f568399 (tests), a4a0b78 (more tests, reports), e474fe7 (round-1 fixes), 434fbe6 (adds `tasks/chore-taskfiles.md` only), 3993239 (round-2 fixes). Changed files in scope: `.taskcheck`, `tasks.py`, `tests/test_extras.py`, and `reviews/chore-extras/*`. Uncommitted input: the 2 tests added to `tests/test_extras.py` in this round and this report. Apart from those, `git status --short` shows only the untracked `.scratch/`, which is not part of the task.

Requirements:
- tasks/chore-extras.md acceptance criteria (primary) and its recorded assumptions
- reviews/chore-extras/fixes.md (round 1 and round 2)
- AGENTS.md (Evidence, Chores)
- The parent's instructions for this round
- This repository has no SPEC.md, docs/ARCHITECTURE.md or docs/QUALITY.md

## Test files changed

- `tests/test_extras.py`: 2 tests added. No existing test was changed.

## Tests added or updated

Count: 2 added. The file now has 23 tests.

- `test_done_terminated_during_the_check_goes_back_to_its_branch` covers CR-2(a) from round 2. The check is `kill -TERM "$PPID"; sleep 3`, so tasks.py gets a SIGTERM while it waits in `communicate()` for a check that runs in the detached clone. Expected: a nonzero exit, "stopped by signal" on stderr, the clone back on `main`, no `tfp-extras-branch` marker, no extras pushed, main unchanged, c1 still in_progress, and the work still in the clone. The test is skipped on Windows (`os.name == "nt"`).
- `test_a_clone_that_cannot_go_back_stops_every_command_and_keeps_the_marker` covers the failure branch of `return_from_extras()` (CR-2(c)). The marker names a branch that does not exist, and the clone is detached. `status` must exit nonzero, with "ERROR" and `git checkout -f no-such-branch` on stderr. The command itself must not run, the marker must stay for the next try, and HEAD must stay detached.

### Static trace of the new and changed tests against 3993239

Python could not be run in this sandbox, so I traced each new or changed test by hand through `main()` -> `return_from_extras()`, and through `cmd_done` -> `done_chore` -> `build_extras` -> `checked_ok`/`run_check` -> `update()`/`publish()` -> `delete_wip()`. Results:

- `test_done_again_after_extras_was_pushed_does_not_merge_the_chore_twice`: the hand-built E has the post-claim main as its first parent. `old` = E, and main is an ancestor of E, so there is no main merge. `git cherry E chore main` lists the clone's single `add test_c1.txt` commit. Its patch is the same as o's c1work commit (same file, same `x\n`), so it prints `-` and the note "extras already has all of c1's commits" is printed. Then `new == old`, so nothing is pushed. The check runs in ROOT, detached on E, which has the same `test_c1.txt` and `.taskcheck`. `update()` marks c1 done. Consistent.
- `test_done_again_with_a_new_commit_after_extras_was_pushed_merges_the_new_commit`: `cherry` prints `+` for `test_c1_more.txt`, so the chore is merged into E. Both sides added an identical `test_c1.txt` blob, so the merge is clean. The newest first-parent subject is `chore: c1: Chore one`, and `test_c1_more.txt` is on extras but not on main. Consistent.
- `test_a_clone_left_detached_by_a_killed_done_goes_back_to_its_branch`: `git -C ROOT rev-parse --git-path` gives `.git/tfp-extras-branch` relative to ROOT, the same path the test builds from `self.w`. While HEAD is detached, `symbolic-ref -q HEAD` is nonzero, so `return_from_extras` checks out `main`, prints the note to stderr, and unlinks the marker. When HEAD is attached, it only unlinks the marker. `return_from_extras()` also runs before every command, including `new` in `setUp` on an empty clone: there is no marker, so it returns without doing anything. Consistent.
- `test_check_runs_in_the_clone_with_its_ignored_dependencies`: neither `tasks.py` nor `board.py` writes `.gitignore` (grep found nothing), so committing `deps/\n` makes `deps/` ignored. `reset --hard @{u}` and `checkout -f` both keep ignored files. c1's merged commit contains `test_c2.txt` (from extras) and `test_c1.txt`. `check_cmd()` reads `TASK_CHECK`, and the check runs with cwd=ROOT (`run_check` default). Consistent.
- `test_a_flaky_check_refuses_and_nothing_moves` (marker assertion): `checked_ok`'s `sys.exit` passes through the `finally`, which restores the old signal handlers, runs `checkout -f main` and unlinks the marker. Consistent.
- `test_untracked_file_in_the_way_of_the_check_is_refused_and_nothing_changes`: `dirty()` ignores untracked files, so `done` proceeds. Main moved, so extras gets the main merge and then c2. `checkout --detach new` fails on the untracked `test_c1.txt` (different content from extras), and the marker is unlinked before the REFUSED. Consistent.
- `test_lost_push_race_on_extras_is_retried_on_top_of_the_winner` and `test_ownership_lost_during_check_is_refused_and_says_work_is_on_extras`: the check now runs in ROOT, but both scripts use absolute paths (`git -C "{o}"`, `cd "{o}"`). Consistent.
- New test (SIGTERM): `$PPID` of `/bin/sh -c` is the tasks.py process (it is started directly with `sys.executable`; the Windows re-exec does not apply). `start_new_session` does not stop a same-user kill. Because of `sleep 3`, tasks.py is still blocked in `communicate()`, so the signal interrupts it: under PEP 475 the handler runs and raises SystemExit. `Popen.communicate` handles only KeyboardInterrupt itself, so the SystemExit reaches the `finally` in `build_extras`. The orphaned `sleep` does not hold tasks.py's stdout/stderr (`close_fds`), so the test does not hang.
- New test (failed restore): argparse parses first, and `return_from_extras()` then exits before `cmd_status`. `git checkout -q -f no-such-branch` fails, so the marker is never unlinked.

I found no test bug in the tests I traced. Risks I could not rule out without running them: differences in git's wording between versions. Only file names are asserted from git's output.

## Requirement coverage

None of these tests were run (see "Focused test execution"), so every result is "Not run".

| Requirement | Tests | Command | Result |
|---|---|---|---|
| 1. `done` on a chore targets extras: creates it from main, merges origin/main first, one merge commit per chore, checks, pushes; only main -> extras | `test_done_on_chore_creates_extras_and_leaves_main_without_its_code`, `test_each_chore_is_one_merge_commit_and_main_is_merged_in_first`, `test_lost_push_race_on_extras_is_retried_on_top_of_the_winner`, `test_remote_refusing_extras_push_fails_without_marking_done`, `test_chore_without_code_commits_marks_done_and_merges_nothing`, `test_main_conflicting_with_extras_is_refused_with_hold_hint`, `test_chore_conflicting_with_extras_is_refused`, `test_done_again_after_extras_was_pushed_does_not_merge_the_chore_twice`, `test_done_again_with_a_new_commit_after_extras_was_pushed_merges_the_new_commit` | `python3 -I tests/test_extras.py` | Not run: Python execution was denied by the sandbox permission system |
| 2. The check runs several times (default 3, configurable); any failure refuses | `test_check_runs_three_times_by_default_and_is_configurable`, `test_a_flaky_check_refuses_and_nothing_moves`, `test_chore_checks_setting`, `test_check_runs_in_the_clone_with_its_ignored_dependencies`, `test_untracked_file_in_the_way_of_the_check_is_refused_and_nothing_changes`, `test_done_terminated_during_the_check_goes_back_to_its_branch`, `test_a_clone_left_detached_by_a_killed_done_goes_back_to_its_branch`, `test_a_clone_that_cannot_go_back_stops_every_command_and_keeps_the_marker` | `python3 -I tests/test_extras.py` | Not run: Python execution denied |
| 3. A chore's work never reaches main; only the task file goes to main | `test_done_on_chore_creates_extras_and_leaves_main_without_its_code`, `test_each_chore_is_one_merge_commit_and_main_is_merged_in_first`, `test_ownership_lost_during_check_is_refused_and_says_work_is_on_extras`, `test_chore_no_longer_owned_is_refused_before_touching_extras`, `test_required_task_still_goes_to_main`, `test_done_again_with_a_new_commit_after_extras_was_pushed_merges_the_new_commit` | `python3 -I tests/test_extras.py` | Not run: Python execution denied |
| 4. `status` shows extras ahead of main (chores, files) and the total of chores merged | `test_status_shows_extras_ahead_of_main`, `test_status_and_done_without_a_remote` | `python3 -I tests/test_extras.py` | Not run: Python execution denied |
| 5. `repos sync` publishes main only | `test_repos_sync_publishes_main_only` | `python3 -I tests/test_extras.py` | Not run: Python execution denied. The round-2 grep of repos.py (no `extras`; `reset --hard @{u}` before the split) still applies because repos.py is not in this diff |
| 6. Tests for done -> extras, the one-merge-commit shape, the repeated check, main untouched | All of the above | `python3 -I tests/test_extras.py` | Not run: Python execution denied |

## Focused test execution

Command:

`python3 -I tests/test_extras.py` (cwd /home/eric/work/tfp-agents/agent-3)

Result:

Not run. The permission system denied the command ("Permission to use Bash has been denied"). Only single read-only `git`/`grep` commands were allowed. No round has ever executed these tests. The parent or a human must run them before any criterion is verified.

## Full test execution

Command:

`.taskcheck` (runs `tests/test_*.py`, including `tests/test_extras.py`, plus `bash tests/test_publish.sh`)

Result:

Not run: it needs Python, which was denied.

## .taskcheck

Result:

Not run: the file is present, but running it needs Python, which was denied.

## Bugs found

None in this round. No defect was confirmed, because nothing could be run.

TW-1 (task-file changes in a chore's commits go to extras only) is still deferred to the task `chore-taskfiles` (434fbe6). It is not repeated here.

Observations from reading the code. They are not defects:
- After a SIGTERM, the check's process tree (its own session) is not killed and may keep running in the clone after `done` returned it to its branch. A required task's `done` behaves the same way. The fixer already noted this as a residual risk.
- `return_from_extras()` cannot tell a dead `done` from a live one. The fixer also noted this.

## Coverage

Status: unavailable. The project has no coverage tooling configured: no coverage config, and no coverage command in `.taskcheck`. The tests also run `tasks.py` as subprocesses against temporary git repos, which would need subprocess-aware coverage. Separately, no Python could be run in this sandbox.

Metric: whole-file coverage of task-changed production files (not measured).
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-extras. Base f73557cee27bfa146f4c677bb11bfb25f6c9eaf1 (`git merge-base HEAD origin/main`, as the parent specified). HEAD 399323981c85cc69766c42ca3450a4ab87a97e42. Task commits c162b81, f568399, a4a0b78, e474fe7, 434fbe6 and 3993239, from `git log base..HEAD`.
- Source/test snapshot identifier (including uncommitted inputs): `git hash-object` gives `tasks.py` = 5b250c70a4600d0949da0b01b1eb3a5e026cf057 (unchanged from HEAD) and `tests/test_extras.py` = 0ab4aba2cbb39904471da2d2cf603a1a0e3a44da (HEAD plus the 2 uncommitted tests).
- Exact included files; renamed/deleted/excluded files and reasons: the production scope is `tasks.py`. Excluded: `.taskcheck` (configuration), `tests/test_extras.py` (test), and `reviews/` (reports). There are no renames or deletions.
- Provider/version, command, working directory, and test selection: none. No provider is configured, and Python execution was denied.
- Run start/completion time and exit status: no run.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: not applicable; there is no output.
- Final run after latest test additions and production fixes: no. Nothing could be run.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A (not measured) | N/A (not measured) | N/A (not measured) |

There is no aggregate: `tasks.py`, the only production file in scope, was not measured.

Without measurement, I mapped the changed paths to tests by reading the code:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `build_extras` `git cherry` skip vs. merge (1143-1153) | Round-2 CR-1 | `test_done_again_after_extras_was_pushed_does_not_merge_the_chore_twice`, `test_done_again_with_a_new_commit_after_extras_was_pushed_merges_the_new_commit` (not run) |
| `tasks.py` `build_extras` SIGTERM/SIGHUP handler -> SystemExit -> `finally` restore (1172-1190) | Round-2 CR-2(a) | Added `test_done_terminated_during_the_check_goes_back_to_its_branch` (not run). SIGHUP is not tested separately: it uses the same handler |
| `tasks.py` `build_extras` marker write and unlink on detach failure (1163-1170) | Round-2 CR-2(b) | `test_untracked_file_in_the_way_of_the_check_is_refused_and_nothing_changes`, `test_a_flaky_check_refuses_and_nothing_moves` (not run) |
| `tasks.py` `return_from_extras` restore, stale marker, restore failure (1068-1082) | Round-2 CR-2(c) | `test_a_clone_left_detached_by_a_killed_done_goes_back_to_its_branch`, plus the added `test_a_clone_that_cannot_go_back_stops_every_command_and_keeps_the_marker` (not run) |
| `tasks.py` `build_extras` restore failure in the `finally` -> ERROR, marker kept (1187-1189) | Round-2 CR-2(d) | Left uncovered: it cannot be triggered deterministically after a successful detach; low risk |
| `tasks.py` `done_chore` non-race push failure -> sleep and retry; 5 failures -> `push_failed`/BUSY (1218-1228) | Round-1 CR-3 | Left uncovered: it needs a remote that fails transiently. The subprocess-based tests cannot mock that |
| `tasks.py` `done_chore` `fetch_extras` returns None -> PUSH FAILED (1210-1211) | Error path | Left uncovered: the remote would have to fail between `sync()` and `ls-remote` |
| `tasks.py` `--skip-check` and "no check configured" in `build_extras`/`done_chore` | Minor | Left uncovered; low risk |

Follow-up needed: run `python3 -I tests/test_extras.py` and `.taskcheck` where Python is allowed. Coverage numbers would need subprocess-aware coverage tooling, which is a project decision outside this task.

## Unable to test

- No test could be run, because Python execution was denied in this sandbox. Follow-up is required: the parent or a human must run `python3 -I tests/test_extras.py` and `.taskcheck`, and fix any of the 23 tests that fail on their first run.
- Coverage could not be measured: no tooling is configured, and Python was denied.
- These paths are not covered (see the table above): the non-race push retry with the 5-failure exits, the restore failure in `build_extras`'s `finally`, and `fetch_extras` failing during `done`.

## Summary

Meaningful task behavior remains untested and requires follow-up: none of the tests have ever been executed. I traced the new and changed tests in `tests/test_extras.py` against revision 3993239 and found no test bug. I added 2 tests for changed paths that had no test: SIGTERM during the check, and a failed restore in `return_from_extras`. No production defect was found. No criterion is verified by this report, because Python execution was denied.
