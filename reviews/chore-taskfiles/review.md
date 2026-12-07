# Code Review

Date: 2026-12-07

Task: chore-taskfiles - done on a chore: task-file changes in the chore's commits go to main, not only extras

Scope: `git diff 7956425..820ce47` (tasks.py `publish_chore_board` and its call in `done_chore`; new test in tests/test_extras.py). The same change is on the current HEAD as 23f9e1d (no code difference to 820ce47 in tasks.py / tests/).

Requirements:
- tasks/chore-taskfiles.md (acceptance criteria and the recorded assumption about publishing before the extras build)
- AGENTS.md (task protocol, step 7, chores, evidence)
- Existing conventions in tasks.py (`publish()`, `update()`, `sync()`, `build_extras`, push retry/refusal handling)

Git range:
- Branch: main
- HEAD: 23f9e1d
- Base/start: 7956425c5c1466edf2779d64e1ef04ee6f2e5036
- Commits reviewed: 1 (820ce47)

Summary: 0 P0, 0 P1, 0 P2, 2 P3

Verification performed:
- Read `publish_chore_board`, `done_chore`, `publish`, `sync`, `pushed`/`refused`/`lost_race`, `fetch_extras`, `build_extras` in full.
- Checked the flow: after `sync()` the upstream is an ancestor of HEAD (rebase, merge, or early return), so `git diff up HEAD -- tasks` lists exactly the task files the local commits changed. `publish()` pushes HEAD's content of those files on top of main, updates the remote-tracking ref and rebases the local commits onto it; commits that only touched task files become empty and are dropped, so `chore = HEAD` and `main = up` read afterwards give `build_extras` a chore whose own diff no longer contains the task files. On a later loop iteration (extras push lost a race) the diff is empty and nothing is republished, so the step is idempotent. Deleted task files are handled by `publish()` (`--force-remove`).
- Criterion 1: satisfied by the code above; the new test confirms main gets `tasks/found.md`, the chore merge on extras changes only `test_c1.txt`, and a later board edit on main merges cleanly into extras on the next chore.
- Criterion 2: covered by `test_task_files_committed_by_a_chore_go_to_main_not_only_extras` (new task on main, exactly one `chore: c1:` merge on extras, main has no `test_c1.txt`).
- Ran `sh .taskcheck` (all test files including tests/test_extras.py and tests/test_publish.sh): passed, no failures printed.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | Retry path of the new board publish reuses extras wording and skips the retry pause**
    - File: `tasks.py:1223`
    - Category: Quality
    - Problem: When `publish_chore_board` returns False for a failure that is neither a refusal nor a lost race (e.g. a transient GH006 or a network error, which `refused()` deliberately does not treat as a refusal), the loop prints "publishing ...'s task files lost a race; trying again" and retries immediately, without the `time.sleep(RETRY_PAUSE)` that the extras push path (`tasks.py:1243`) and `update()` (`tasks.py:615`) apply for such errors. If all 5 attempts fail this way, the `for/else` exits with "Could not push extras 5 times (not a lost race)" (`tasks.py:1246`) although extras was never pushed; the failing push was to main.
    - Why it matters: The operator/agent gets a misleading diagnosis (looks at the extras branch instead of main), and transient errors are retried back-to-back, which is the case the pause exists for.
    - Suggested fix: In the publish failure branch, distinguish `lost_race()` from other errors as the extras branch does (print accordingly and sleep `RETRY_PAUSE` when not a race), and make the final `else` message name the branch whose push failed (e.g. remember which step failed last).

- [ ] **CR-2 | No test for the refusal / lost-race handling of the new publish step**
    - File: `tests/test_extras.py:293`
    - Category: Tests
    - Problem: Only the success path of `publish_chore_board` is tested. The new branch in `done_chore` that exits with "The remote refuses pushes to main ... could not be published" and the retry on a lost race are not exercised, while the analogous extras paths have tests (`test_remote_refusing_extras_push_fails_without_marking_done`, `test_lost_push_race_on_extras_is_retried_on_top_of_the_winner`).
    - Why it matters: A regression in this error handling (e.g. a refusal looping 5 times or the chore being marked done with its board change unpublished) would go unnoticed.
    - Suggested fix: Add a test with a pre-receive hook rejecting pushes to main that touch the new task file (expect PUSH FAILED, task not done, extras unchanged), and optionally one where main moves before the publish push (expect a retry and success).

## Review conclusion

No material issues found. The two P3 findings are optional cleanups; the acceptance criteria are met and covered by the new test.
