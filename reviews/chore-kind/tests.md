# Test Report

Date: 2026-12-07

Task: chore-kind - Chore kind, tier ranking, capacity cap, board sections, AGENTS.md

Scope: `git diff 1432aba41c784a6389f26a1803700b92f88e9f3f..e762f3c3bcc74a14e552f173d81b686c9b4d0f27 -- tasks.py AGENTS.md tests/test_chores.py .taskcheck`. The task commits are 5cee76c, 27093d4 and e762f3c on branch main. Heartbeat commit 7069d74 in the range touches only `tasks/p1-board-branch.md` and is out of scope. This is a re-check after the fixer's change to `cmd_split`'s `create()` (`git diff 27093d4..HEAD -- tasks.py`, 2 lines, CR-1/TW-1). Working tree: `tests/test_chores.py` was modified by this test-writer (one new test, uncommitted).

Requirements:
- tasks/chore-kind.md (acceptance criteria and the interface contract: `is_chore`, `TASK_NO_CHORES`, `chore_cap`)
- tasks/chore-tier.md (parent design)
- AGENTS.md
- reviews/chore-kind/fixes.md (description of the fix)
- This repository has no SPEC.md, docs/ARCHITECTURE.md, docs/QUALITY.md or CLAUDE.md

## Execution blocker (read first)

None of the test commands could run in this session. The permission system refused
`python3 -I tests/test_chores.py` with "This command requires approval", the same as in the earlier
session for this task, where `bash .taskcheck` and even `python3 -I -c "print(1)"` were refused too.
Every result below comes from reading the code. None of it is execution evidence. The parent worker
must run `python3 -I tests/test_chores.py` and `bash .taskcheck` itself before recording any
`tasks.py verify` evidence.

## Re-check of the fix (revision e762f3c)

- `create(t)` now writes `kind: chore\n` between `deps:` and `prio:` when `is_chore(t)` holds. `t` is
  `ts[tid]` from `update()` (tasks.py:578-599), which comes from `parse_text`. `parse_text` reads
  front-matter keys in any order and sets `kind=meta.get("kind", "")` (tasks.py:59). So the subtasks
  of a split chore read back as chores, and required tasks get no `kind` line.
- `test_splitting_a_chore_keeps_its_subtasks_chores` (added in the earlier round as TW-1) matches the
  fixed code. `c2` is claimed with `--force`, which is needed because `base` is ready. `split` passes
  the `owned_by_me` guard in `give_back`. The test asserts `[True, True, True]` for `c2`, `c2-a` and
  `c2-b`. It also asserts `required done: 0/2`, because the required tasks `base` and `req` stay
  undone and the chore subtasks are excluded. The test is now expected to pass.
- The other changes in e762f3c to `tests/test_chores.py` are the ones from my earlier round (the `finish()`
  and `agent_status()` helpers, the `1/2` fix, and the 3 new tests). They are unchanged since then.
  The committed file's hash was 5646b62f..., which equals the hash recorded in the earlier report.
- Gap found: the fix has a second branch (a required task is split, so no `kind` line is written), and
  no test anywhere in `tests/` covers it. `test_chores.py` is the only test file that runs `split`.
  I added one test for it (see below).

## Test files changed

- `tests/test_chores.py`

## Tests added or updated

Count: 1 in this round. Earlier round: 6, now committed in e762f3c.

- New `test_splitting_a_required_task_keeps_its_subtasks_required`: claims `base` (required and
  ready), splits it into `base-a` and `base-b`, and asserts three things. `is_chore` is false for all
  three tasks. `tasks/base-a.md` has no `kind:` line. `ranked()` offers only `base-a` and `base-b`:
  required work still hides every chore, `base` now waits for its subtasks, and `req` waits for `base`.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 chores marked by `kind: chore`; `new --chore` (including subtasks of a split) | `test_new_chore_writes_kind_and_is_chore_reads_it`, `test_splitting_a_chore_keeps_its_subtasks_chores`, `test_splitting_a_required_task_keeps_its_subtasks_required` | `python3 -I tests/test_chores.py` | Not run: sandbox refused execution. By reading, all should pass on e762f3c |
| AC2 tier ranking: chore offered only when no required task is ready; required above every chore; `TASK_NO_CHORES` | `test_ready_required_task_hides_every_chore`, `test_chores_offered_only_when_no_required_task_is_ready`, `test_claim_without_id_takes_a_chore_when_nothing_required_is_ready`, `test_required_task_ranks_above_chores_whatever_prio_and_dependents`, `test_no_chores_env_offers_no_chore`, `test_no_chores_env_keeps_required_tasks`, `test_stale_required_task_is_ready_so_chores_wait`, `test_splitting_a_required_task_keeps_its_subtasks_required` | `python3 -I tests/test_chores.py` | Not run: sandbox refused execution |
| AC3 capacity cap (half of active agents, rounded down, at least 1); refusal by id unless `--force`; refusal while required work is ready | `test_claim_chore_by_id_refused_while_required_task_ready_unless_forced`, `test_no_known_agent_counts_as_one`, `test_cap_is_half_of_active_agents_rounded_down`, `test_three_agents_allow_one_chore`, `test_stale_chore_does_not_count_as_held`, `test_malformed_or_missing_status_data_does_not_count_as_an_agent` | `python3 -I tests/test_chores.py` | Not run: sandbox refused execution |
| AC4 required progress in status/list/BOARD.md excludes chores; chores in their own section | `test_status_list_and_board_keep_chores_apart`, `test_without_chores_there_is_no_chore_section`, `test_splitting_a_chore_keeps_its_subtasks_chores` (`required done: 0/2`) | `python3 -I tests/test_chores.py` | Not run: sandbox refused execution |
| AC5 AGENTS.md "Chores" section | none (documentation) | inspection of `git diff 1432aba..HEAD -- AGENTS.md` | Not testable automatically. On inspection the section covers every listed point. AGENTS.md is unchanged since the earlier round (same hash) |
| AC6 tests/test_chores.py exists and is in .taskcheck | the file itself | `cat .taskcheck` | `.taskcheck` lists `tests/test_chores.py` (seen). Whether the tests pass: Not run |

## Focused test execution

Command:

`python3 -I tests/test_chores.py` (cwd /home/eric/work/tfp-agents/agent-1)

Result:

Not run. The permission system refused the command ("This command requires approval"). The file
has 18 tests. Expected outcome from reading the code, unverified: all 18 pass on e762f3c plus the new test.

## Full test execution

Command:

`bash .taskcheck`

Result:

Not run. The permission system refused execution. The parent worker must run it.

## .taskcheck

Result:

Not run. The file is present, but the sandbox refused execution.

## Bugs found

None open. The fix in e762f3c resolves TW-1 (splitting a chore turned its subtasks into required
tasks, `tasks.py:1313`, same defect as CR-1). This is confirmed by reading the code and is not yet
confirmed by running the tests.

## Coverage

Status: unavailable. The project has no coverage tooling configured: no coverage config, no
pyproject/setup.cfg/tox, and nothing in .taskcheck measures coverage. The tests also exercise
`tasks.py` through subprocesses, which would need subprocess coverage instrumentation that is not set
up. On top of that, the sandbox refused all test execution in this session.

Metric: whole-file coverage of task-changed production files. Not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-kind; base
  1432aba41c784a6389f26a1803700b92f88e9f3f; HEAD e762f3c3bcc74a14e552f173d81b686c9b4d0f27; commits
  5cee76c, 27093d4 and e762f3c, supplied by the parent and checked with `git log`/`git diff --stat`.
- Source/test snapshot identifier (including uncommitted inputs): sha256 tasks.py
  9f90e3ab3bd2b3a7400ac1a3b6190f3ce40146ab141aaa1cdeb2af0deaca638f; tests/test_chores.py (with this
  round's new test) f145c8165a55aa78b634604b8a1ef12dd413c427d6babdf193610b0713f5da64; AGENTS.md
  1114efe804a18a1d5c9c40c334b566e26337be4b6a81ca8f02eb5aff3dfc7813; .taskcheck
  3e5aff1539be733e18f3e04afac88764b858a60c8eb1de1def2b6e84dd0f9d1c.
- Exact included files; renamed/deleted/excluded files and reasons: production scope is `tasks.py`.
  Excluded: AGENTS.md (documentation), .taskcheck (configuration), tests/test_chores.py (test),
  reviews/ (reports), and tasks/p1-board-branch.md (an unrelated heartbeat commit).
- Provider/version, command, working directory, and test selection: none (no provider configured).
- Run start/completion time and exit status: no run.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: not applicable (no measurement).
- Final run after latest test additions and production fixes: no, because nothing could be executed.
  The code reading covers the fixed revision e762f3c.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A (not measured) | N/A (not measured) | N/A (not measured) |

Behaviour-level gaps found by reading the new and changed code against the tests:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py:290-293` (`active_agents` error branch) | malformed status data must not crash the cap or count as an agent | `test_malformed_or_missing_status_data_does_not_count_as_an_agent` (earlier round) |
| `tasks.py:276-278`, `127` (a stale required task is ready) | AC2/AC3: chores wait while required work can be taken over | `test_stale_required_task_is_ready_so_chores_wait` (earlier round) |
| `tasks.py:1313` (split, chore branch) | AC1/AC2/AC4 | `test_splitting_a_chore_keeps_its_subtasks_chores` (TW-1, now fixed) |
| `tasks.py:1313` (split, required branch: no `kind` line) | a required task's subtasks must stay required | added `test_splitting_a_required_task_keeps_its_subtasks_required` (this round) |
| `tasks.py:276-278` with `TASK_SKIP_TOUCHES` (a required task skipped on this machine lets chores through here) | not named in the criteria; a design choice in the code | not tested; left for the parent to decide whether it is intended |
| `tasks.py:271-273` (`TASK_NO_CHORES` that is empty or only whitespace counts as unset) | the contract says `TASK_NO_CHORES` set to a reason; an empty value is undefined | not tested; possible ambiguity, see below |

## Unable to test

- Every test execution: the sandbox permission system refused it. Follow-up: the parent must run
  `python3 -I tests/test_chores.py` and `bash .taskcheck` and record the real results.
- AC5 (AGENTS.md wording): documentation only, checked by inspection.
- Coverage: no tooling configured (see Coverage).
- Ambiguity, not a defect: `no_chores()` strips the value, so `TASK_NO_CHORES=""` or `"  "` does not
  disable chores. The contract only defines `TASK_NO_CHORES` set to a reason. The parent may want an `assume` line.

## Summary

Tests and task-scoped coverage are sufficient; no production defects found. The TW-1 fix is correct
by reading, and I added one regression test for the required-task side of the split. Coverage could
not be measured (no tooling), and the sandbox refused all execution. The parent worker must run the
suite and `.taskcheck` to confirm before recording evidence.
