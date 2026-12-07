# Test Report

Date: 2026-12-07

Task: chore-extras - done on a chore targets the extras branch

Scope: `git diff d6cb1bf..36024d4` (base d6cb1bf9a78c7d7aa4a9ef50f1c8a34b595b7870 = the claim commit; HEAD 36024d454f439c83d1d8ad42cfbab27f59e391df). Task code commits after the rebase: 58c28d1 (implementation, was 4a72f85) and 36024d4 (tests, was 6c13cee). Between 6c13cee and 36024d4 only `tasks/chore-extras.md` changed (assume/heartbeat commits), so the code under test is the same as in the parent's scope. Uncommitted input: this report and the added tests in `tests/test_extras.py`.

Requirements:
- tasks/chore-extras.md acceptance criteria (primary)
- tasks/chore-tier.md (parent design, "The extras branch" section)
- AGENTS.md (Evidence, Chores)
- The parent's instructions for this run
- No SPEC.md, docs/ARCHITECTURE.md or docs/QUALITY.md in this repository

## Test files changed

- `tests/test_extras.py` (8 tests added to the existing `Extras` class, plus one helper `other_clone`; no existing test changed)

## Tests added or updated

Count: 8 added (the file now has 16 tests: 8 from 36024d4 and 8 new).

New tests:
- `test_lost_push_race_on_extras_is_retried_on_top_of_the_winner`: during c2's check, another clone pushes a commit to extras. c2's push must lose, rebuild on top of the winning commit and succeed. Asserts the "extras changed while checking; merging again" message, that the winner is an ancestor of extras, that the chore merge is the tip, that all chores' files are on extras and that c2's file is not on main.
- `test_remote_refusing_extras_push_fails_without_marking_done`: a pre-receive hook refuses `refs/heads/extras`. Expects PUSH FAILED / "refuses pushes to extras", no extras, main unchanged, the task still in_progress, and the work still in the clone.
- `test_chore_without_code_commits_marks_done_and_merges_nothing`: expects the "has no code commits" note, extras created at main with no empty chore merge, and the task done on main.
- `test_chore_no_longer_owned_is_refused_before_touching_extras`: the chore is dropped by a human before `done`. Expects REFUSED and that extras is never created.
- `test_ownership_lost_during_check_is_refused_and_says_work_is_on_extras`: the task is dropped from another clone while the check runs. Expects REFUSED "no longer yours ... on extras", the work on extras, main without the chore's code and the task status dropped.
- `test_main_conflicting_with_extras_is_refused_with_hold_hint`: main and extras both add `shared.txt`. Expects REFUSED "merging main into extras conflicts in: shared.txt" with a hold hint, extras unchanged, the task in_progress and the temporary worktree removed.
- `test_status_and_done_without_a_remote`: status with an unreachable remote and with no remote at all prints no extras line and does not crash. `done` on a chore without an upstream is refused.
- `test_chore_checks_setting`: `TASK_CHORE_CHECKS` unset or empty gives 3, "5" gives 5, "1" gives 1, "0" and "-2" give 1, "abc" gives 3.

## Requirement coverage

No test in this table was run by me (see "Focused test execution"). Every result is therefore "Not run".

| Requirement | Tests | Command | Result |
|---|---|---|---|
| 1. `done` on a chore targets extras: creates it from main, merges origin/main first, one merge commit per chore, checks, pushes; only main -> extras | `test_done_on_chore_creates_extras_and_leaves_main_without_its_code`, `test_each_chore_is_one_merge_commit_and_main_is_merged_in_first`, `test_lost_push_race_on_extras_is_retried_on_top_of_the_winner`, `test_remote_refusing_extras_push_fails_without_marking_done`, `test_chore_without_code_commits_marks_done_and_merges_nothing`, `test_main_conflicting_with_extras_is_refused_with_hold_hint`, `test_chore_conflicting_with_extras_is_refused` | `python3 -I tests/test_extras.py` | Not run: Python execution was denied by the sandbox permission system |
| 2. The check runs several times (default 3, configurable); any failure refuses | `test_check_runs_three_times_by_default_and_is_configurable`, `test_a_flaky_check_refuses_and_nothing_moves`, `test_chore_checks_setting` | `python3 -I tests/test_extras.py` | Not run: Python execution denied |
| 3. A chore's work never reaches main; only the task file goes to main | `test_done_on_chore_creates_extras_and_leaves_main_without_its_code`, `test_each_chore_is_one_merge_commit_and_main_is_merged_in_first`, `test_ownership_lost_during_check_is_refused_and_says_work_is_on_extras`, `test_chore_no_longer_owned_is_refused_before_touching_extras`, `test_required_task_still_goes_to_main` | `python3 -I tests/test_extras.py` | Not run: Python execution denied |
| 4. `status` shows extras ahead of main (chores, files) and the total of chores merged | `test_status_shows_extras_ahead_of_main`, `test_status_and_done_without_a_remote` | `python3 -I tests/test_extras.py` | Not run: Python execution denied |
| 5. `repos sync` publishes main only | `test_repos_sync_publishes_main_only` (reads repos.py). Statically confirmed: repos.py contains no `extras` and resets to `@{u}` before splitting (repos.py:80, :183) | `python3 -I tests/test_extras.py`; `grep -n 'reset\|extras\|push' repos.py` | Test Not run: Python execution denied. The grep ran and supports the claim |
| 6. Tests for done -> extras, the one-merge-commit shape, the repeated check, main untouched | All of the above | `python3 -I tests/test_extras.py` | Not run: Python execution denied |

## Focused test execution

Command:

`python3 -I tests/test_extras.py` (also tried with the absolute path, and a syntax-only `python3 -I -c "import ast; ..."` parse)

Result:

Not run. Every attempt to run Python in this sandbox was denied ("Permission to use Bash has been denied"). I could not run either the 8 existing tests or the 8 new ones. The new tests were checked only by reading them closely against the production code paths. They have never been executed, so they may contain mistakes. The parent (or a human) must run them before any criterion is verified.

## Full test execution

Command:

`.taskcheck` (runs `tests/test_*.py` including `tests/test_extras.py`, plus `bash tests/test_publish.sh`)

Result:

Not run: it runs Python, which is denied in this sandbox.

## .taskcheck

Result:

Not run: present, but it needs Python execution, which was denied. `.taskcheck` already lists `tests/test_extras.py`, so the new tests run as part of it.

## Bugs found

No production defect was confirmed: nothing could be run. One suspected issue, found by reading the code, needs a decision by the parent:

### Suspected: task-file changes in a chore's commits go to extras only and can block later chores

Finding ID:

`TW-1` (suspected, unverified; no test added because it was not reproduced and the requirement does not clearly cover it)

Test:

None. Reproduction recipe: claim chore c1, commit a change that appends a line to `tasks/c1.md` plus any code file, then `done c1`. Claim c2, commit a file, `done c2`.

Production source:

`tasks.py` `build_extras` (the chore merge of `main..chore`) and `done_chore` (`git reset -q --hard @{u}`)

Requirement:

Criterion 1 ("merges the latest origin/main into extras") together with criterion 3 ("the task-file status change still goes to main like any board change").

Expected behavior:

Board files (`tasks/`) changed in a chore's local commits either reach main or are kept out of extras, so later main -> extras merges stay clean.

Actual behavior (by reading the code, not observed):

`build_extras` merges the whole `main..HEAD` range, including any `tasks/` files, into extras only, and then the clone is reset to `@{u}`. Two consequences:
1. A local edit to the chore's own task file appends at the end of the file, and so does the done note that `update()` publishes to main. The next "Merge main into extras" then probably conflicts, and every later chore's `done` is refused until a human merges by hand.
2. A task created during a chore with `tasks.py new` and committed locally (the AGENTS.md workflow is "new, commit") would land on extras only and never reach main's board.

Normal tasks.py commands (`verify`, `assume`, `claim`) publish task files to main directly, so this only happens with hand edits or locally committed `new`.

Severity:

Low (needs a non-standard workflow), but each occurrence blocks all chores until a human acts.

Fix required:

Undecided: the parent must decide whether this is in scope. If it is, the production code must be changed by the parent worker / fixer (for example, exclude `tasks/` from the chore merge or refuse chores whose commits touch `tasks/`).

Other observation (not a defect): `status` now runs `git ls-remote` and `git fetch` of extras against the remote on every call (`extras_summary` -> `fetch_extras`). This is a network round trip for a read-only command. It fails quietly (no line) when the remote cannot be reached; `test_status_and_done_without_a_remote` covers that.

## Coverage

Status: unavailable. The project has no coverage tooling configured (no coverage config, no coverage command in `.taskcheck`; the tests run tasks.py as subprocesses against temporary git repos, which would also need subprocess coverage setup). Even without that limit, no Python could be run in this sandbox: every `python3` invocation was denied by the permission system.

Metric: whole-file coverage of task-changed production files (not measured).
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-extras; base d6cb1bf9a78c7d7aa4a9ef50f1c8a34b595b7870 (claim commit, given by the parent); HEAD 36024d454f439c83d1d8ad42cfbab27f59e391df; task commits 58c28d1, 36024d4 (rebased from 4a72f85, 6c13cee per the parent; `git diff 6c13cee..36024d4` touches only `tasks/chore-extras.md`).
- Source/test snapshot identifier (including uncommitted inputs): sha256 tasks.py 7c3d45cdcbf3b8ec2f6a0e321199174b6ed84489e67ce292abf242b3241ee6c8; tests/test_extras.py (final, with the 8 new tests) 9b44b8f9a56d5e20bb4b41e2edadbcc914b6cdd5756b79f50f39b58eb8e0e9bb; .taskcheck ca1c170a181c332f60aeaf549e94975ee147ef677783fe51116a540cb81d8b56.
- Exact included files; renamed/deleted/excluded files and reasons: production scope is `tasks.py` (the functions `checked_ok`, `chore_checks`, `fetch_extras`, `extras_summary`, `build_extras`, `done_chore`, the `cmd_done` dispatch, the `cmd_status` line, and `check_cmd`/`run_check` parameters). Excluded: `.taskcheck` (configuration, lists the test file) and `tests/test_extras.py` (test). No renames or deletions.
- Provider/version, command, working directory, and test selection: none. No coverage provider is configured, and Python execution was denied.
- Run start/completion time and exit status: no run.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: not applicable, no output.
- Final run after latest test additions and production fixes: no. Nothing could be run.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A (not measured) | N/A (not measured) | N/A (not measured) |

There is no aggregate: `tasks.py`, the only production file in scope, was not measured.

Without measurement, I mapped the new branches in `tasks.py` to tests by reading the code:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `done_chore`: lost push race -> "merging again" | Criterion 1 (plain push = compare-and-swap, retry) | Added `test_lost_push_race_on_extras_is_retried_on_top_of_the_winner` (not run) |
| `tasks.py` `done_chore`: `refused()` -> PUSH FAILED | Criterion 1/3, nothing reaches main on failure | Added `test_remote_refusing_extras_push_fails_without_marking_done` (not run) |
| `tasks.py` `done_chore`: ownership guard before build / `update()` guard after the push | Ownership loss | Added `test_chore_no_longer_owned_is_refused_before_touching_extras` and `test_ownership_lost_during_check_is_refused_and_says_work_is_on_extras` (not run) |
| `tasks.py` `done_chore`: no upstream -> REFUSED | Error path | Added `test_status_and_done_without_a_remote` (not run) |
| `tasks.py` `build_extras`: the main -> extras merge conflict branch | Criterion 1 | Added `test_main_conflicting_with_extras_is_refused_with_hold_hint` (not run) |
| `tasks.py` `build_extras`: the "no code commits" branch | Criterion 1 | Added `test_chore_without_code_commits_marks_done_and_merges_nothing` (not run) |
| `tasks.py` `fetch_extras`: `ls-remote` failure -> None (in status) | Criterion 4 robustness | Covered by `test_status_and_done_without_a_remote` (unreachable remote) (not run) |
| `tasks.py` `fetch_extras` None inside `done_chore` -> PUSH FAILED "Could not read the extras branch" | Error path | Left uncovered: the remote would have to fail between `sync()` (which fetches) and `ls-remote`, which can't be set up deterministically without mocking; low risk |
| `tasks.py` `done_chore`: the `for` / `else` BUSY after 5 lost races | Error path | Left uncovered: needs 5 forced races in a row (15+ check runs); low value |
| `tasks.py` `done_chore`: `new == old` (extras already contains main, no code) | Edge case | Left uncovered: hard to reach, because main always moves with the previous done commit; no requirement depends on it |
| `tasks.py` `checked_ok`: timeout and slow-warning branches | Moved from `cmd_done` unchanged; existing tests (tests/test_done_gate.py) cover them for required tasks | No new test; behavior is unchanged by the refactor |
| `tasks.py` `done_chore`: `--skip-check` / no check configured warnings | Minor | Left uncovered; low risk |

Follow-up needed: run `python3 -I tests/test_extras.py` and `.taskcheck` in an environment that allows Python. If the project later wants coverage numbers, it would need coverage tooling that also captures tasks.py subprocesses, which is a decision outside this task.

## Unable to test

- I could not run any test: Python execution (`python3 ...`) was denied in this sandbox, so neither the existing nor the new tests were executed. Follow-up: the parent or a human must run `python3 -I tests/test_extras.py` and `.taskcheck`, and fix any of the 8 new tests that turn out wrong (they have never run).
- Coverage could not be measured (no tooling configured, and Python denied).
- TW-1 (task-file changes in chore commits) was not reproduced. Follow-up: a parent decision on scope.
- The BUSY branch after 5 lost races and `fetch_extras` failing inside `done_chore` are not covered (see the table above); no follow-up needed unless the parent wants them.

## Summary

Meaningful task behavior remains untested and requires follow-up. I added 8 tests to `tests/test_extras.py` (a lost push race on extras, a remote refusing extras, a chore with no code, ownership lost before and during the check, main conflicting with extras, status and done without a remote, the `TASK_CHORE_CHECKS` parsing), but none of the 16 tests in the file could be run because Python execution was denied here. No production defect was confirmed. One suspected issue (TW-1) is left for the parent to decide.
