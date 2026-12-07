# Code Review

Date: 2026-12-07

Task: chore-extras - done on a chore targets the extras branch

Scope: Third (final) review round, on revision 3993239. Diff `git diff f73557c..3993239 -- . ':(exclude)tasks'` (tasks.py, tests/test_extras.py, .taskcheck; reviews/ read as context). This round focuses on the round-2 fix commit 3993239: the content-based `git cherry` test in `build_extras`, the SIGTERM/SIGHUP handling, the `tfp-extras-branch` marker with `return_from_extras()` in `main()`, the exit on a failed restore, and the test changes. Earlier code was reviewed in rounds 1 and 2. I re-read it only where the new code interacts with it.

Requirements:
- tasks/chore-extras.md acceptance criteria and the assumptions recorded there
- reviews/chore-extras/review.md (round 2, CR-1..CR-3) and reviews/chore-extras/fixes.md ("Round 2", including its accepted residual risks)
- AGENTS.md (task protocol, Evidence, Chores)
- Existing conventions in tasks.py (`git`, `push_failed`, `run_check`, `checked_ok`, `sync`) and agents.py (`kill_tree`, `park`, `beat`, `give_up`)

Git range:
- Branch: main
- HEAD: 399323981c85cc69766c42ca3450a4ab87a97e42
- Base/start: f73557cee27bfa146f4c677bb11bfb25f6c9eaf1 (merge-base with origin/main)
- Commits reviewed: 5 code commits (c162b81, f568399, a4a0b78, e474fe7, 3993239). 434fbe6 only adds tasks/chore-taskfiles.md. There are no uncommitted changes apart from the untracked `.scratch/`.

Summary: 0 P0, 0 P1, 0 P2, 1 P3

The reviewer did not run the tests. This sandbox denied `python3 -I tests/test_extras.py` (Bash permission), so I traced every changed test by hand against the current code. No helper in any round has executed the suite or `.taskcheck`. Every acceptance criterion in the task file is still unticked, so nothing has been claimed without evidence yet.

## Status of the round-2 findings

- **CR-1 (subject-only skip drops new commits): fixed.** See `tasks.py:1141-1153`.
    - The skip now happens only when `git cherry <old> <chore> <main>` prints no `+` line. That means every non-merge commit in `main..chore` is either reachable from extras or has a patch-equal commit there. A commit added after a partial done shows as `+`, so the chore is merged again as a second `chore: <id>:` merge that carries the new change. Work is no longer dropped before `reset --hard @{u}`.
    - The "no code commits" case is now checked first, so an empty chore never reaches `git cherry`.
    - Commits that `sync()` rebased after the earlier push keep their patch-id, so they still count as present.
    - New test `test_done_again_with_a_new_commit_after_extras_was_pushed_merges_the_new_commit`. I traced it: the hand-built merge and the clone both add `test_c1.txt` with `x\n` from the same base, so the second merge is clean. `test_c1_more.txt` reaches extras but not main, and the newest first-parent subject is the new chore merge. The test is correct.
    - The existing double-merge test still holds. Its only commit is patch-equal, so nothing is listed. `new == old`, so nothing is pushed.
- **CR-2 (killed done leaves the clone detached): fixed.** See `tasks.py:1065-1082`, `1161-1190` and `1894`.
    - The marker is written before the detach and removed if the detach fails. It is also removed after a successful restore, and kept when the restore fails.
    - SIGTERM and SIGHUP raise `SystemExit` while the clone is detached, so the `finally` runs.
    - This matches how the runner stops a session. `agents.py:249-257` `kill_tree` sends SIGTERM to the process group, which includes tasks.py, so the normal stop path now restores the branch.
    - A failed restore now exits before any push or `update()`, and the marker is kept for the next command.
    - `main()` calls `return_from_extras()` before every command. Paths:
        - outside a repo, `check=False` makes it a no-op;
        - on an attached clone, it removes a stale marker silently;
        - on a detached clone, it checks out the recorded branch.
    - Runner paths that do not go through `main()` are still safe:
        - `beat()` runs `tasks.py heartbeat` in the separate `.hb` clone;
        - `give_up()` runs `tasks.py` as a subprocess in the clone, so it goes through `main()`.
    - The new test `test_a_clone_left_detached_by_a_killed_done_goes_back_to_its_branch` covers both the detached case and the stale-marker case.
    - The flaky-check test asserts that no marker is left after a REFUSED.
- **CR-3 (ignored-deps test did not ignore, did not prove the merged commit): fixed.** See `tests/test_extras.py:165-184`.
    - `.gitignore` is committed with `deps/\n`, and the check also runs `git check-ignore -q deps/installed`.
    - `test_c2.txt` exists only on extras, and the test asserts it is gone from the clone after c2's done. `test -e test_c2.txt` can therefore pass only on the merge of extras and c1. That is the merged commit, in ROOT, with the ignored file present.

Accepted residual risks in fixes.md were not re-opened. These are the check process tree surviving a SIGTERM, and a concurrent tasks.py command in the same clone during a chore's check. I found no concrete new failure for either. The heartbeat runs in the `.hb` clone, and `kill_tree` stops the agent session before the runner calls `give_up`.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | `return_from_extras()` restores with `checkout -f` whenever HEAD is detached, without checking that HEAD is still the commit done checked out**
    - File: `tasks.py:1075-1077` (marker written at `tasks.py:1163-1164`)
    - Category: Correctness (resilience)
    - Problem: The marker stores only the branch to return to. On the next command, any detached HEAD makes the function run `git checkout -q -f <branch>`. That silently discards tracked edits, and commits made on the detached HEAD are left reachable only through the reflog. SIGTERM is now handled, so this needs a hard kill (SIGKILL, OOM, power loss) followed by one of these before the next tasks.py command:
        - the agent or a human edits files on the detached extras commit, or commits there;
        - someone runs `git checkout -f <branch>` themselves after the "could not return" ERROR (the marker stays) and later detaches on purpose, for example to bisect.
    - Why it matters: Work can be lost silently, which is the failure class this fix exists to prevent. The likelihood is low, because the common stop path (SIGTERM) restores the branch itself.
    - Suggested fix: Write `<branch> <merged commit>` to the marker. Auto-restore only when HEAD equals that commit. Otherwise, refuse with a message naming the branch, or switch without `-f` (or check `dirty()` first) and delete the marker. Optionally keep SIGTERM/SIGHUP ignored until the `finally`'s checkout has finished. A signal during the restore would then not kill it half-way.

## Test file review (by reading; not executed)

I traced the changed and new tests against tasks.py and the fixtures (`commit(name, text)`, `tp` env stripping, `rgit`, `ref`):
- `test_check_runs_in_the_clone_with_its_ignored_dependencies`:
    - `deps/installed` survives `reset --hard @{u}` after c2's done, because it is ignored;
    - c2's own check (`.taskcheck` = `true`) is unaffected;
    - the c1 check command is valid `sh`.
- `test_untracked_file_in_the_way_of_the_check_is_refused_and_nothing_changes`:
    - `dirty()` ignores the untracked `test_c1.txt`;
    - `checkout --detach` fails and names the file, and the marker is removed;
    - the worktree is already gone, and nothing is pushed;
    - every assertion matches the code path.
- `push_c1_merge_to_extras_by_hand` and both "done again" tests: the expectations are correct. The new note text matches `tasks.py:1145`.
- `test_a_clone_left_detached_by_a_killed_done_goes_back_to_its_branch`: the note goes to stderr as asserted. `status` returns 0 after the restore.

I found no expectation that would make a test fail. None of them have been run, though.

## Review conclusion

No material issues found.

Third round, on revision 3993239: the round-2 findings CR-1, CR-2 and CR-3 are fixed correctly and covered by tests. The only new finding is a low-priority hardening of the detached-clone recovery (CR-1 above). It may be fixed or deferred as a chore. The acceptance criteria are implemented as specified.

Before `done`, the parent must still:
- run `python3 -I tests/test_extras.py`, the rest of the suite and `.taskcheck`, which no helper or reviewer has executed in any round;
- record that evidence with `tasks.py verify`, in particular for criterion 6.
