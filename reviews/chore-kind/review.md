# Code Review

Date: 2026-12-07

Task: chore-kind - Chore kind, tier ranking, capacity cap, board sections, AGENTS.md

Scope: `git diff 1432aba..HEAD -- tasks.py AGENTS.md tests/test_chores.py .taskcheck` (task commits 5cee76c, 27093d4; the heartbeat commit 7069d74 in the range touches only `tasks/p1-board-branch.md` and is out of scope)

Requirements:
- tasks/chore-kind.md (acceptance criteria, interface contract: `is_chore`, `TASK_NO_CHORES`, `chore_cap`)
- tasks/chore-tier.md (parent design and Notes)
- tasks/chore-runner.md (to separate the runner work that belongs to a later subtask)
- AGENTS.md (project protocol); agents.py (`publish()`, format of the `status/<owner>` branches)
- No SPEC.md, docs/ARCHITECTURE.md, docs/QUALITY.md or CLAUDE.md in this repository

Git range:
- Branch: main
- HEAD: 27093d48d754ff9950f89f555ecf87da8c7f5b9f
- Base/start: 1432aba41c784a6389f26a1803700b92f88e9f3f
- Commits reviewed: 2 (5cee76c, 27093d4); no uncommitted changes

Summary: 0 P0, 0 P1, 1 P2, 0 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | Splitting a chore turns its subtasks into required tasks**
    - File: `tasks.py:1313`
    - Category: Correctness
    - Problem: `cmd_split`'s `create()` writes each subtask's front matter from a fixed template (`title`, `status`, `owner`, `deps`, `prio`, `parent`) and does not copy `kind: chore` from the task being split. When an agent splits a chore (AGENTS.md "Too big or stuck" tells it to do this when a task is too big, and nothing stops it for chores), every subtask becomes a required task. `is_chore()` is then false for them, so they rank above all chores, block chores via `required_ready()`/`chore_refusal()`, are not limited by the capacity cap, and count in "required done" in `status`/`list`/BOARD.md. The parent chore also waits on them.
    - Why it matters: This breaks the task's main promise that optional work never competes with or counts as required work. Splitting an over-budget chore is a normal path, so this will happen in regular use.
    - Suggested fix: In `create()`, write `kind: chore` into each subtask when `is_chore(t)` holds for the task being split (or refuse to split chores). Add a test in tests/test_chores.py that splits a chore and checks that `is_chore` is true for the subtasks.

## P3 Low

None.

## Review conclusion

Material issues found; fix before completing the task.

The P2 finding (CR-1) should be fixed or explicitly deferred by the parent worker.

What I checked and found correct:
- `kind` is parsed in `parse_text`, `new --chore` writes it, and `set_fields` keeps it through claim, release and done.
- `ranked()` drops chores whenever a non-skipped required task is ready or `TASK_NO_CHORES` is set. The `is_chore` sort key keeps every required task above every chore.
- `offered()` returns nothing when only chores are ranked and `chore_refusal` applies, so `next` and `claim` without an id respect the cap.
- `claim <id>` on a chore runs `chore_refusal` inside the `update()` compare-and-swap guard, so concurrent claims are judged again after a lost push. `--force` bypasses the check.
- Stale chores do not count as held, so they can be taken over.
- `active_agents()` reads `refs/remotes/<remote>/status/**` in the format `agents.py publish()` writes (`updated`, `state`). It treats data that is missing or malformed as inactive, and `max(1, n // 2)` gives "at least 1" when no agents are known. `agents.py` republishes about every 60 s, including during sessions, so the 600 s freshness window is appropriate.
- `progress()` excludes chores and dropped tasks. `status`, `list` and BOARD.md show chores in their own section and omit it when there are no chores.
- The AGENTS.md "Chores" section covers every point the criterion lists.
- tests/test_chores.py covers marking, tier ranking (including a required task with prio 9 and 0 dependents ranked above a chore with prio 0 and 50 dependents), `TASK_NO_CHORES`, the cap with 0, 3 and 5 active agents plus stopped, finished and expired agents, refusal and `--force`, stale takeover, and the sections. It is listed in `.taskcheck`.

I could not run the test suite: the sandbox refused to execute it in this review session. The test conclusions above come from reading the code.

Out of scope, noted for the parent: `agents.py:703`/`718` decide whether to start a session from `tasks.ranked()`, which ignores the chore cap. Once chores exist, a runner can start a session in which `claim` finds nothing. That runner behaviour belongs to `chore-runner` ("chores may be taken while the agent would otherwise wait...", exit/blocked logic), so it is not reported as a finding here.
