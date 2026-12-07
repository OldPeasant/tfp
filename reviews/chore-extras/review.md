# Code Review

Date: 2026-12-07

Task: chore-extras - done on a chore targets the extras branch

Scope: `git diff d6cb1bf..HEAD -- . ':(exclude)tasks'` (tasks.py, tests/test_extras.py, .taskcheck). The branch was rebased since the scope was given (code commits are now 58c28d1 and 36024d4). `git diff 6c13cee..HEAD` changes only `tasks/chore-extras.md` (assumptions, lease), so the reviewed code is identical.

Requirements:
- tasks/chore-extras.md acceptance criteria and the assumptions recorded there
- tasks/chore-tier.md (parent design, "The extras branch" section)
- AGENTS.md (task protocol, Evidence, Chores)
- Existing conventions in tasks.py (update/publish/pushed/refused/lost_race/push_failed, wip handling), agents.py (lost/<time> parking), repos.py

Git range:
- Branch: main
- HEAD: 36024d454f439c83d1d8ad42cfbab27f59e391df
- Base/start: d6cb1bf (given); current merge-base with origin/main 2f3d9f4
- Commits reviewed: 2 code commits (done on a chore -> extras; tests for it)

Summary: 0 P0, 0 P1, 2 P2, 2 P3

Tests not executed by the reviewer: running `python3 -I tests/test_extras.py` was denied in this sandbox (Bash permission). Like the parent, I could not run the suite, so neither the new tests nor the updated `.taskcheck` have been seen to pass. All criteria in the task file are still unticked, so nothing is claimed without evidence yet. Criterion 6 (and the `.taskcheck` change) still needs a real run before `verify`.

Verified by reading:
- Criterion 1: `build_extras` starts from origin/extras, or from main if extras does not exist yet. It merges main in only when main is not already an ancestor of extras (`Merge main into extras`). Then it makes one `--no-ff` merge `chore: <id>: <title>`, runs the check, and pushes extras with a plain (fast-forward-only) push. Nothing ever merges extras into main.
- Criterion 2: `chore_checks()` defaults to 3 (env `TASK_CHORE_CHECKS`, min 1). `checked_ok` exits with REFUSED on the first failing or timed-out run, before any push.
- Criterion 3: the task file goes through `update()` without `with_code`, so `publish()` pushes a one-file commit on top of the upstream. `git reset --hard @{u}` then drops the chore commits from the clone. If done exits early, agents.py parks any leftover commits on `lost/<time>` before the next task (agents.py:416-429).
- Criterion 4: `extras_summary()` counts `chore: ` merges in `main..extras` and in all of extras, plus the files in `main...extras`.
- Criterion 5: repos.py never references extras. `sync` resets to `@{u}` and pushes what it split from that.
- Non-chore `done` regression: `checked_ok` reproduces the old timeout, failure and slow-check messages exactly when its defaults are used (`what` = the old text, `run` = ""). `cmd_done` no longer uses the removed `timeout, slow` locals. The dispatch happens after `open_criteria`, so criteria are still enforced for chores.
- Push race: the plain push is a real compare-and-swap. If extras moved, `new` is not a descendant, so the push is rejected. `pushed(base=(r, EXTRAS, old))` also catches a concurrent first creation (old = '').
- Worktree cleanup: `finally` runs on `SystemExit` too, so a refused build removes the temporary worktree (the flaky-check test asserts this).
- wip/<id> deletion: `delete_wip(a.id, src=new)` compares the wip commits against the pushed extras commit, which is local because the worktree shares the object store.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | The repeated check runs in a fresh worktree with none of the clone's ignored dependencies installed**
    - File: `tasks.py:1109-1111`, `tasks.py:1130-1137`
    - Category: Integration
    - Problem: The chore's check runs with `cwd` set to a new `git worktree` in the system temp dir. That directory has only tracked files: no `node_modules/`, `.venv/`, build caches or local `.env` files. Required tasks run the same check in ROOT, where those files exist. The boards this repo ships show the effect. testbed/project/b is an npm-workspaces project whose `.taskcheck` (scripts/check.sh, via the scaffold task) runs lint, `tsc` and tests through `npm run`. In a fresh worktree those fail without `npm ci`. testbed/project/a uses `uv run`, which rebuilds a venv in the worktree (slow, and it needs network). So on typical JS projects every chore `done` would be REFUSED with "fails on extras with your chore merged", even though the chore is correct.
    - Why it matters: Chores could never land on extras on such projects, and the error message blames the chore. The task's suggested design prescribes the worktree, so this is a consequence of that design, but the failure mode is neither detected nor documented.
    - Suggested fix: Choose one and record it with `assume`. (a) Check out the built extras commit in ROOT instead: a detached checkout, run the check, then return to the branch; the clone is clean because `done` refuses dirty trees. (b) Keep the worktree but link the clone's ignored dependency directories into it. (c) At minimum, document in AGENTS.md "Chores" that `.taskcheck` must bootstrap its own dependencies, and say so in the REFUSED message for the extras path.

- [ ] **CR-2 | The extras push-race retry and the main-into-extras conflict path are untested**
    - File: `tests/test_extras.py` (whole file); code at `tasks.py:1156-1173` and `tasks.py:1115-1120`
    - Category: Tests
    - Problem: The tests cover the merge shape, the repeated check, a flaky check, a chore-vs-extras conflict, status and main untouched. No test covers the main compare-and-swap loop: extras moving between `fetch_extras` and the push, which should rebuild and push a merge on top of the new tip without losing the other chore. No test covers a main that no longer merges cleanly into extras (REFUSED, extras unchanged, worktree removed) either. The ownership-lost path after the extras push (the message at 1185) is also untested.
    - Why it matters: The race loop is the part most likely to lose another agent's chore if it regresses, for example by switching to a forced push. Every other push path in tasks.py has race tests.
    - Suggested fix: Add a test where `TASK_CHECK` is a script that, on its first run, pushes another commit to `refs/heads/extras` from a second clone. Assert that the final extras contains both that commit and `chore: <id>` and that "merging again" was printed. Add one where main and extras changed the same line of a file: assert REFUSED with "merging main into extras conflicts" and that extras is unchanged.

## P3 Low

- [ ] **CR-3 | A non-race, non-refusal extras push failure is retried with full check runs and then reported as BUSY "extras kept changing"**
    - File: `tasks.py:1166-1173`
    - Category: Quality
    - Problem: When the push fails without being a lost race or a refusal (a network blip, HTTP 500, transient GH006), the loop reruns the whole build and `runs` checks up to 5 times with no pause. It then exits with `BUSY: extras kept changing (other chores were merged)`, which is wrong in that case. `update()` handles the same situation with `lost_race()`, `RETRY_PAUSE` and finally `push_failed()`, which also writes the runner's push-failure file. The BUSY text also lacks `RACE_HINT`, unlike the board-level BUSY messages.
    - Why it matters: The error is misleading, and in the worst case it costs 15 check runs, each up to TASK_CHECK_TIMEOUT. A persistent push failure to extras is never recorded for agents.py.
    - Suggested fix: Mirror `update()`: if `not lost_race()`, sleep `RETRY_PAUSE` before retrying. After the loop, call `push_failed(...)` when the last failure was not a lost race, and keep BUSY (with `RACE_HINT`) for real races.

- [ ] **CR-4 | Re-running done after extras was pushed but the task file was not can add a second, empty `chore: <id>` merge**
    - File: `tasks.py:1121-1122` (with `tasks.py:1157`, `tasks.py:1182-1186`)
    - Category: Correctness
    - Problem: `update()` can exit after extras was already pushed (BUSY or PUSH FAILED on the board push). The clone keeps the chore commits and the agent runs `done` again. If main moved in the meantime, `sync()` rebases the chore commits to new hashes. `rev-list main..chore` is then non-zero and `git merge --no-ff` merges identical changes cleanly into extras, which already has them. The result is a second `chore: <id>: <title>` merge commit with an empty diff. `status` then counts that chore twice, and reverting either merge alone no longer removes the chore.
    - Why it matters: This breaks "one merge commit per chore" and the chore counts in `status`, but only on a retry after a partial failure.
    - Suggested fix: Before the chore merge, skip it (as in the "no code commits" note) if extras already has a `chore: <id>:` merge and `git diff HEAD <chore-merge-result>` is empty. A simpler option: skip the merge when the tree would not change (`git merge --no-commit`, then check `git diff --cached --quiet`).

## Review conclusion

Material issues found; fix before completing the task.

None of the findings is P0 or P1. The acceptance criteria are implemented as specified, and the non-chore `done` path behaves the same as before. Before completing the task:
- address or consciously accept CR-1 (record the decision with `assume`);
- add the missing race and conflict tests (CR-2);
- actually run `python3 -I tests/test_extras.py` and `.taskcheck`. Neither the parent nor this review could run them, so criterion 6 currently has no evidence.
