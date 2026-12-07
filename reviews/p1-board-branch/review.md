# Code Review

Date: 2026-12-07

Task: p1-board-branch: Board on its own branch

Scope: `git diff 7069d74 e1bc935`: tasks.py, board.py, agents.py, dashboard/server.py, dashboard/taskedit.py, tests/test_board_branch.py, .taskcheck. The task commit was rebased to a4eb539. `git diff e1bc935 a4eb539` only touches tasks/p1-board-branch.md, so the reviewed code is the same as HEAD.

Requirements:
- Acceptance criteria of tasks/p1-board-branch.md (`python tasks.py show p1-board-branch`) and its recorded assumptions
- AGENTS.md (task protocol: compare-and-swap pushes, LOST RACE, `done` pushes code to main only after the check, wip/ branches)
- Existing conventions in tasks.py and agents.py (e.g. `agents.git_in`, which passes stdin as bytes on Windows)
- Parent instructions (focus areas listed in the request)

Git range:
- Branch: main
- HEAD: a4eb5394ee86313daa761ec46fd5b8bd0dad5a4c (task commit rebased; same code as e1bc9356261d5654c1af0c3c10577d837626ba6f)
- Base/start: 7069d7403ecd493409699988179c9cf045547bda
- Commits reviewed: 1 (e1bc935 / a4eb539)
- Uncommitted changes: tests/test_board_branch.py is modified in the working tree, probably by the test-writer running at the same time. This review covers only the committed version.

Method: static review only. The sandbox denied running the test suite and scratch experiments in /tmp, so every finding below comes from reading the code. None was reproduced.

Summary: 0 P0, 2 P1, 4 P2, 2 P3

## P0 Critical

None.

## P1 High

- [ ] **CR-1 | `board init` on Windows builds the board tree through a text-mode pipe, which can turn the `tasks` entry into `tasks\r`**
    - File: `tasks.py:809` (with `git()` at `tasks.py:289-291`)
    - Category: Correctness
    - Problem: `git("mktree", input=f"040000 tree <sha>\ttasks\n")` passes stdin through `subprocess.run(..., text=True, input=...)`. In text mode Python turns `\n` into `os.linesep` (`\r\n`) on Windows. agents.py says so itself (`git_in`: "as bytes: text-mode pipes would turn \n into \r\n on Windows") and uses bytes for exactly this `mktree` call. `git mktree` ends lines at LF, so the entry name becomes `tasks\r`. Then `board_c:tasks` does not exist, but the `--atomic` push still lands: main loses `tasks/`, and origin/board has no `tasks/` folder. After that, `board_loc()` returns None (not migrated), main has no tasks, the board looks empty everywhere, and `board init` cannot be run again ("no tasks/ folder").
    - Why it matters: AC3 (migration) on a supported platform (the code handles Windows explicitly elsewhere). The failure hides the whole board until someone repairs the refs by hand.
    - Suggested fix: Pass bytes to mktree (as `agents.git_in` does), or use `mktree -z` with a NUL terminator. Before pushing, check that `git rev-parse --verify <board_c>:tasks` resolves.

- [ ] **CR-2 | Migration detection trusts any branch named `board`; a local one makes writes stay in the clone even when a remote exists**
    - File: `tasks.py:702-709`, `tasks.py:772-779`
    - Category: Correctness
    - Problem: `board_loc()` treats the project as migrated if `refs/remotes/<r>/board:tasks` or `refs/heads/board:tasks` exists. Two problems:
        - Any branch named `board` created from main contains `tasks/`, because main has it in an unmigrated project. Example: a feature branch for board work in a repo that has board.py. That alone switches every tasks.py process to board mode, so reads and writes leave main's `tasks/`.
        - The local-branch fallback is used even when a remote exists. It returns `rem=None`, so `publish_board` only does a local `update-ref`. `claim`/`verify`/`done` then "succeed" but are never pushed, and there is no compare-and-swap against other agents. Two agents can both claim the same task.
    - Why it matters: AC4 requires unmigrated projects to keep working unchanged, detected automatically. The current detection can silently fork the board or drop the cross-agent CAS.
    - Suggested fix: Use `refs/heads/board` only when there is no remote. Treat the board as migrated only when the board branch has `tasks/` and the code branch (upstream, or HEAD without one) does not, or use an explicit marker written by `board init`. Add a test where an unmigrated project has a `board` branch created from main.

## P2 Medium

- [ ] **CR-3 | `done` on a migrated board is no longer all-or-nothing, and its failure message says nothing changed after the code has already landed**
    - File: `tasks.py:543-545`, `tasks.py:557-566`, `tasks.py:784-789`
    - Category: Correctness
    - Problem: `push_code()` pushes HEAD to main first, then `publish_board()` pushes the status separately. Failure cases:
        - The board push is refused.
        - The board push loses 5 races. This is likely because heartbeats from `.hb` clones write to the same branch.
        - The guard refuses on retry because the lease was taken over in the meantime.

      In each case the code is on main but the task is not `done`. The exit messages still say "Nothing changed on the board ... Nothing changed" / "the task is no longer yours". Before this change, code and status went to main in one compare-and-swap push. The assumption accepts "a brief window", but these failure paths leave the state lasting, not brief. `board init` already shows that one atomic two-ref push is possible (`--atomic`, `tasks.py:817`).
    - Why it matters: A task's code can end up merged while the board says in_progress or on hold. Another agent can then take it over, or the runner can block it after repeated `done` push failures, and its work gets duplicated. The misleading message hides that main changed.
    - Suggested fix: Push both in one `git push --atomic <r> HEAD:refs/heads/<main> <boardcommit>:refs/heads/board`. Each ref stays a non-forced fast-forward, so both keep their compare-and-swap. On failure, re-sync and retry as today. If the two-step push is kept, change the messages to say the code is already on main, and add a test for it.

- [ ] **CR-4 | Migrated project with no upstream: writes are pushed to origin/board, but retries never fetch, so every lost race ends in BUSY**
    - File: `tasks.py:400-406` (`sync()` returns before fetching when there is no upstream), `tasks.py:705` (`r = remote() or "origin"`), `tasks.py:528-560`
    - Category: Correctness
    - Problem: Without an upstream (a new local branch, detached HEAD), `board_loc()` still finds `refs/remotes/origin/board` and `publish_board` pushes to it. But `update()` refreshes only through `sync()`, which skips the fetch when there is no upstream. A stale `origin/board` loses the CAS 5 times in a row and exits BUSY. Reads such as `next`, `list` and the guards judge stale data. Only `cmd_new` fetches explicitly.
    - Why it matters: Running tasks.py from a branch without an upstream used to work (it committed locally). In a migrated project it now fails as soon as anyone else has written to the board.
    - Suggested fix: In board mode, fetch the board's remote (`git fetch <r> board`) in `sync()`/`update()` whether or not there is an upstream.

- [ ] **CR-5 | Agent guidance still tells agents and sub-agents to read `tasks/<task-id>.md`, which a migrated main does not have**
    - File: `templates/claude-agents/code-reviewer.md:55`, `templates/claude-agents/test-writer.md:67`, `templates/claude-agents/fixer.md:63`, `AGENTS.md:3`; agents.py `JOB_RESUME` (`agents.py:89`)
    - Category: Integration
    - Problem: Only the runner's REVIEW prompt was changed to `python tasks.py show {id}`. The quality-gate sub-agent templates and AGENTS.md (copied into projects) still point at `tasks/<id>.md`. A resumed session or a quality helper in a migrated project will look for a file that does not exist on main.
    - Why it matters: The quality workflow (test-writer, code-reviewer, fixer) reads acceptance criteria from that path. On a migrated board it fails, or works from stale criteria.
    - Suggested fix: Mention `python tasks.py show <id>` (or `git show origin/board:tasks/<id>.md`) next to the file path. These files are outside the task's `touches`, so the parent should decide whether to fix them here or add a follow-up task.

- [ ] **CR-6 | Tests miss the failure paths of the new design**
    - File: `tests/test_board_branch.py` (committed version)
    - Category: Tests
    - Problem: The tests cover the happy-path migration, the round trip, concurrent claims (including a forced lost race) and an unmigrated project. They do not cover:
        - `board init` when the atomic push is refused (for example, someone pushed to main or created `board` in between): local rollback, and neither ref changed on the remote.
        - `done` when the code push succeeds but the board push fails or loses a race (CR-3).
        - A `board` branch in an unmigrated project (CR-2).
        - The no-upstream path (CR-4).
        - `split`/`redo`/`drop` on a migrated board, and `claimed_version`/the quality-gate exemption read from the board history.
    - Why it matters: These are the paths where compare-and-swap correctness and the "nothing changed" guarantees can break.
    - Suggested fix: Add tests for the init rollback and the partial `done`. A pre-receive hook, as the existing race test uses, can force both failures. Also add the stray-`board`-branch detection test.

## P3 Low

- [ ] **CR-7 | `watch` picks its ref once, before its first fetch**
    - File: `tasks.py:1657`, `dashboard/server.py:70-73`
    - Category: Correctness
    - Problem: `cmd_watch` computes `board_name() or upstream()` once, before the loop that fetches. If it starts in a clone that has not fetched `origin/board` yet, or before a migration, it keeps rendering main (an empty board) until restarted. `Board.refresh()` likewise computes `ref()` before fetching, so the first refresh after a migration shows main for one interval.
    - Why it matters: The board looks empty for a while after migrating.
    - Suggested fix: Fetch before resolving the ref, and resolve it again in every loop iteration in `cmd_watch`.

- [ ] **CR-8 | `board init` without a remote does not roll back if `git branch board` fails**
    - File: `tasks.py:813-823`
    - Category: Correctness
    - Problem: When there is no remote, main's "tasks/ moved" commit is made before `git branch board <commit>`. If a local `board` branch already exists without `tasks/`, `board_loc()` does not detect it, `git branch` fails through `sys.exit`, and the local main is left without `tasks/` and no board branch. The remote path rolls back with `reset --hard`; this path does not.
    - Why it matters: A rare case, but it leaves a confusing half-migrated clone.
    - Suggested fix: Check for an existing `refs/heads/board` before committing, or create the branch with `update-ref refs/heads/board <c> ""` before the main commit and reset on failure.

## Review conclusion

Material issues found; fix before completing the task.

CR-1 (Windows `board init` can lose the board) and CR-2 (fragile detection that can silently stop pushing writes in unmigrated projects) block AC3 and AC4. Fix them, then address CR-3 to CR-6. The core design holds up: each process gets its own copy of the board, writes are plumbing commits with a private per-pid index, pushes are non-forced compare-and-swap with LOST RACE re-judging, `board init` pushes both refs atomically, and the dashboard, board.py and runner read from the board. The non-board code paths of `update()`/`publish()` are logically unchanged.
