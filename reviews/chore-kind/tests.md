# Test Report

Date: 2026-12-07

Task: chore-kind - Chore kind, tier ranking, capacity cap, board sections, AGENTS.md

Scope: `git diff 1432aba41c784a6389f26a1803700b92f88e9f3f..27093d48d754ff9950f89f555ecf87da8c7f5b9f -- tasks.py AGENTS.md tests/test_chores.py .taskcheck` (task commits 5cee76c, 27093d4 on branch main; heartbeat commit 7069d74 in the range touches only `tasks/p1-board-branch.md` and is out of scope). Working tree: `tests/test_chores.py` modified by this test-writer (uncommitted); `reviews/` untracked.

Requirements:
- tasks/chore-kind.md (acceptance criteria and interface contract: `is_chore`, `TASK_NO_CHORES`, `chore_cap`)
- tasks/chore-tier.md (parent design)
- AGENTS.md
- No SPEC.md, docs/ARCHITECTURE.md, docs/QUALITY.md or CLAUDE.md in this repository

## Execution blocker (read first)

None of the test commands could run in this session. The sandbox's permission system refused every
Python or bash execution I tried, each with "This command requires approval":
`python3 -I tests/test_chores.py`, `python3 tests/test_chores.py`,
`python3 -I -m unittest discover -s tests -p test_chores.py`, `bash .taskcheck`, and even
`python3 -I -c "print(1)"`. Only `python3 --version` was allowed. Every result below comes from
reading the code. None of it is execution evidence, so the parent worker must run the commands
itself before recording any `tasks.py verify` evidence.

## Test files changed

- `tests/test_chores.py`

## Tests added or updated

Count: 6. Three new tests, plus fixes to the `finish()` helper, the `agent_status()` helper and one existing test.

- Fixed helper `finish()`: it ran `claim <id> --force` before `done --force`. `cmd_claim`'s guard returns
  `LOST RACE` for an `in_progress` task that is not stale, whatever `--force` says (tasks.py:812-814).
  So the committed tests that call `finish()` on a task another agent holds would fail at that claim:
  `test_chores_offered_only_when_no_required_task_is_ready` (`finish("base")` after agent-9 claimed it) and
  `test_cap_is_half_of_active_agents_rounded_down` (`finish("c1")` after agent-1 claimed it). The helper
  now claims only when the task file says `status: todo`. `done --force` does not need ownership.
- Fixed `test_status_list_and_board_keep_chores_apart`: it finished only the chore `c2` but expected
  `required done: 1/2`. `progress()` counts done non-chore tasks, so the real output is `0/2` and the
  assertion would fail. The test now also finishes `base`. The `1/2` expectation then holds and also
  shows that the done chore is excluded from the numerator.
- Extended `agent_status()` with `raw=` so tests can publish malformed status data. Existing calls are unchanged.
- New `test_malformed_or_missing_status_data_does_not_count_as_an_agent`: covers invalid JSON, a JSON list,
  `null`, a non-numeric `updated`, a missing `updated`, and a status branch without `status.json`. The test
  expects exactly 2 active agents and `chore_cap` = (1, 0).
- New `test_stale_required_task_is_ready_so_chores_wait`: a required task whose lease expired counts as
  ready, so `ranked()` returns only it and `claim c2` is refused with "required tasks are ready (base)".
- New `test_splitting_a_chore_keeps_its_subtasks_chores`: expected to FAIL on the current code (TW-1 below).

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 chores marked by `kind: chore`; `new --chore` | `test_new_chore_writes_kind_and_is_chore_reads_it`, `test_splitting_a_chore_keeps_its_subtasks_chores` | `python3 -I tests/test_chores.py` | Not run: sandbox refused execution. Static reading: the first should pass and the split test should fail (TW-1) |
| AC2 tier ranking: chore offered only when no required task is ready; required above every chore; `TASK_NO_CHORES` | `test_ready_required_task_hides_every_chore`, `test_chores_offered_only_when_no_required_task_is_ready`, `test_claim_without_id_takes_a_chore_when_nothing_required_is_ready`, `test_required_task_ranks_above_chores_whatever_prio_and_dependents`, `test_no_chores_env_offers_no_chore`, `test_no_chores_env_keeps_required_tasks`, `test_stale_required_task_is_ready_so_chores_wait` | `python3 -I tests/test_chores.py` | Not run: sandbox refused execution |
| AC3 capacity cap (half of active agents, rounded down, at least 1); refusal by id unless `--force`; refusal while required work is ready | `test_claim_chore_by_id_refused_while_required_task_ready_unless_forced`, `test_no_known_agent_counts_as_one`, `test_cap_is_half_of_active_agents_rounded_down`, `test_three_agents_allow_one_chore`, `test_stale_chore_does_not_count_as_held`, `test_malformed_or_missing_status_data_does_not_count_as_an_agent` | `python3 -I tests/test_chores.py` | Not run: sandbox refused execution |
| AC4 required progress in status/list/BOARD.md excludes chores; chores in their own section | `test_status_list_and_board_keep_chores_apart`, `test_without_chores_there_is_no_chore_section` | `python3 -I tests/test_chores.py` | Not run: sandbox refused execution |
| AC5 AGENTS.md "Chores" section | none (documentation) | inspection of `git diff 1432aba..HEAD -- AGENTS.md` | Not testable automatically. On inspection the section covers every listed point: never before required work, behaviour-preserving, no API/signature changes, small diffs with concrete criteria, a bug found goes to `new`/`assume`, noticed improvements become `new --chore` |
| AC6 tests/test_chores.py exists and is in .taskcheck | the file itself | `cat .taskcheck` | `.taskcheck` lists `tests/test_chores.py` (seen). Whether the tests pass: Not run |

## Focused test execution

Command:

`python3 -I tests/test_chores.py` (cwd /home/eric/work/tfp-agents/agent-1)

Result:

Not run. The permission system refused the command ("This command requires approval"). The file now
has 17 tests (14 committed plus 3 new). Expected outcome from reading the code, unverified:
16 pass and `test_splitting_a_chore_keeps_its_subtasks_chores` fails (TW-1). On the committed
version (before my edits), static reading predicts 3 failures: the two `finish()` callers named
above and the `1/2` assertion.

## Full test execution

Command:

`bash .taskcheck`

Result:

Not run. The permission system refused the command. While TW-1 is unfixed, it is expected to fail at
`tests/test_chores.py`.

## .taskcheck

Result:

Not run (present; execution refused by the sandbox).

## Bugs found

### Splitting a chore turns its subtasks into required tasks

Finding ID:

`TW-1` (same defect as code-review finding CR-1)

Test:

`test_splitting_a_chore_keeps_its_subtasks_chores`

Production source:

`tasks.py:1313` (`cmd_split` -> `create()` writes front matter without `kind`)

Requirement:

AC1/AC2/AC4: chores are optional work that never ranks above required work, never blocks chores via
`required_ready()`, and never counts in required progress. Splitting a chore is a normal path
(AGENTS.md "Too big or stuck").

Expected behavior:

The subtasks of a split chore carry `kind: chore`, so `is_chore()` is true for `c2-a` and `c2-b`, and
`status` still reports `required done: 0/2`.

Actual behavior (from reading the code; not executed):

`create()` writes `title/status/owner/deps/prio/parent` only. The subtasks are required tasks: they
rank above chores, cause `chore_refusal()` to refuse every chore, and count in "required done" (0/4).

Severity:

Medium

Fix required:

`Yes — production code must be fixed by the parent worker / fixer.`

## Coverage

Status: unavailable. The project has no coverage tooling configured: no coverage config, no
pyproject/setup.cfg/tox, and nothing in .taskcheck measures coverage. The tests also exercise
`tasks.py` through subprocesses, which would need subprocess coverage instrumentation that is not set
up. On top of that, the sandbox refused all test execution in this session.

Metric: whole-file coverage of task-changed production files. Not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-kind; base
  1432aba41c784a6389f26a1803700b92f88e9f3f; HEAD 27093d48d754ff9950f89f555ecf87da8c7f5b9f; commits
  5cee76c and 27093d4, supplied by the parent and checked with `git log`/`git diff --stat`.
- Source/test snapshot identifier (including uncommitted inputs): sha256 tasks.py
  52d5c61a6e82e8fd7362776e4504d51d3e5be5806e132b4f7bfa9abe313fa9f2; tests/test_chores.py (with my edits)
  5646b62f3cdb259d0c9276a45a40d1d5eae96d096a3d1d31ce66857c5403997b; AGENTS.md
  1114efe804a18a1d5c9c40c334b566e26337be4b6a81ca8f02eb5aff3dfc7813; .taskcheck
  3e5aff1539be733e18f3e04afac88764b858a60c8eb1de1def2b6e84dd0f9d1c.
- Exact included files; renamed/deleted/excluded files and reasons: production scope is `tasks.py`.
  Excluded: AGENTS.md (documentation), .taskcheck (configuration), tests/test_chores.py (test), and
  tasks/p1-board-branch.md (an unrelated heartbeat commit).
- Provider/version, command, working directory, and test selection: none (no provider configured).
- Run start/completion time and exit status: no run.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: not applicable (no measurement).
- Final run after latest test additions and production fixes: no. Nothing could be executed, and TW-1 is unfixed.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A (not measured) | N/A (not measured) | N/A (not measured) |

Behaviour-level gaps found by reading the new and changed code against the tests:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py:290-293` (`active_agents` error branch) | malformed status data must not crash the cap or count as an agent | added `test_malformed_or_missing_status_data_does_not_count_as_an_agent` |
| `tasks.py:276-278`, `127` (a stale required task is ready) | AC2/AC3: chores wait while required work can be taken over | added `test_stale_required_task_is_ready_so_chores_wait` |
| `tasks.py:1313` (split without kind) | AC1/AC2/AC4 | added `test_splitting_a_chore_keeps_its_subtasks_chores` (TW-1) |
| `tasks.py:276-278` with `TASK_SKIP_TOUCHES` (a required task skipped on this machine lets chores through here) | not named in the criteria; a design choice in the code | not tested; left for the parent to decide whether it is intended |
| `tasks.py:271-273` (`TASK_NO_CHORES` that is empty or only whitespace counts as unset) | the contract says `TASK_NO_CHORES=<reason>`; an empty value is undefined | not tested; possible ambiguity, see below |

## Unable to test

- Every test execution: the sandbox permission system refused all Python and bash runs. Follow-up: the
  parent must run `python3 -I tests/test_chores.py` and `bash .taskcheck` and record the real results.
- AC5 (AGENTS.md wording): documentation only, checked by inspection.
- Coverage: no tooling configured (see Coverage).
- Ambiguity, not a defect: `no_chores()` strips the value, so `TASK_NO_CHORES=""` or `"  "` does not
  disable chores. The contract only defines `TASK_NO_CHORES=<reason>`. The parent may want an `assume` line.

## Summary

Tests added; production defects were discovered and must be passed to the `fixer` before task completion.
None of the tests could be executed in this session. Static reading also shows 3 failures in the
committed test file, which I fixed in the test code. The parent must run the suite and `.taskcheck`
to confirm.
