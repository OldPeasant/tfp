# Test Report

Date: 2026-12-08

Task: p1-priorities - Ranking across kinds (second pass, on the final code after the fixer's CR-1 and TW-1 fixes)

Scope: `git diff 19d8a0b..HEAD -- tasks.py agents.py tests .taskcheck AGENTS.md`. Base 19d8a0bfc4df80c84499bf8e0112805458b092b6. Measured HEAD 76a4bbd329b841ec5eaf7545981e4e345e916aeb on branch main. Task commits 7023f5e, 874d11f, 86534ef and 76a4bbd; the parent supplied the base and paths, and I confirmed the commits with `git log 19d8a0b..HEAD`. The other commits in the range are board heartbeat/assume/verify commits that touch only `tasks/`. Production files: `tasks.py` and `agents.py` (agents.py was changed by the CR-1 fix). Uncommitted at measurement: my edits to `tests/test_priorities.py` and `tests/test_chore_runner.py`. `reviews/p1-priorities/review.md` was also modified in the working tree. I did not make that change: it presumably comes from the concurrent code-reviewer.

Requirements:
- Task acceptance criteria and assumptions (`python tasks.py show p1-priorities`), including the 10:36 assumption that proposals are not required work in the runner
- D29 ranking from the task notes: incident > bug = feature > investigation = infra > chore; proposal never offered
- `reviews/p1-priorities/fixes.md` (CR-1, TW-1)
- Existing test conventions (`tests/test_priorities.py`, `tests/test_chore_runner.py` / `tests/test_overbudget.py` Runner harness)
- No `SPEC.md`, `docs/ARCHITECTURE.md` or `docs/QUALITY.md` in this repo

## Test files changed

- `tests/test_priorities.py`
- `tests/test_chore_runner.py`

## Tests added or updated

Count: 4 added in this pass. No existing test was changed. Totals: test_priorities.py 25 -> 28 tests, test_chore_runner.py 45 -> 46 tests.

- `Priorities.test_incident_does_not_rescue_tasks_below_the_fallback` (TW-1 follow-up). For opus (level 3, fallback to difficulty 2), the board [feature f diff 1, incident x diff 3] ranks ['x']. f is reported hidden as "left to weaker models", and only f is reported: the incident never is.
- `Priorities.test_only_an_easy_incident_is_still_offered_to_a_strong_agent` (TW-1 follow-up, empty non-incident set). An incident with difficulty 1 is offered alone to opus. Two incidents are ordered hardest first.
- `Priorities.test_plain_fit_decided_without_incidents` (TW-1 follow-up). For opus, [h diff 3, m diff 2] ranks ['h']. Adding an easy incident gives ['x', 'h']: the incident does not change which non-incident tasks fit.
- `OnlyForceClaimedProposalLeft.test_exits_as_all_done_not_waiting` (CR-1 follow-up; the 10:36 assumption covers "todo or force-claimed by a human"). All required work and the chore are done. Another agent holds the only open proposal through `claim --force`. The runner exits with "all tasks done, exiting" and state `finished`, does not wait or report blocked, and leaves the proposal in progress.

The fixer had already added `test_incident_does_not_stop_the_easier_fallback` (TW-1) and `OnlyProposalLeft` (CR-1, todo proposal).

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 `ranked()` orders by kind class first, then today's rules inside the class | `test_kind_classes`, `test_class_beats_unblocks_and_prio`, `test_bug_and_feature_share_a_class_ranked_by_todays_rules`, `test_investigation_and_infra_share_a_class`, `test_cli_next_follows_the_kind_classes`, `test_hardest_first_stays_inside_the_kind_class`, `test_unknown_or_missing_kind_ranks_with_bug_and_feature`, `test_several_incidents_ranked_by_todays_rules`, `test_several_incidents_hardest_first_for_a_strong_agent`, `test_plain_fit_decided_without_incidents` | `python3 -I tests/test_priorities.py` | Pass |
| AC1 chore rules from `chore-tier` still apply | `test_chore_only_when_no_required_task_is_ready`, `test_chore_offered_when_only_a_proposal_is_ready`, `test_ready_incident_keeps_chores_out`; the whole of `tests/test_chores.py` and `tests/test_chore_runner.py` | `python3 -I tests/test_priorities.py`; `python3 -I tests/test_chores.py`; `python3 -I tests/test_chore_runner.py` | Pass |
| AC2 incidents offered before anything else, also to a runner waiting on deps (read as in the assumption) | `test_incident_ranks_first_whatever_unblocks_and_prio`, `test_incident_offered_to_a_runner_waiting_on_deps`, `test_incident_not_left_to_weaker_models`, `test_incident_does_not_stop_the_easier_fallback`, `test_incident_does_not_rescue_tasks_below_the_fallback`, `test_only_an_easy_incident_is_still_offered_to_a_strong_agent`, `test_incident_never_reserved_for_fable_agents`, `test_incident_too_hard_for_the_models_is_still_hidden`, `test_incident_stays_first_when_crowded_or_given_up`, `test_crowded_and_avoided_order_still_applies_among_incidents`, `test_incident_with_unfinished_deps_is_not_offered` | `python3 -I tests/test_priorities.py` | Pass (the agents.py wait loop picking up an incident was not run end to end; the tests exercise `tasks.ranked()`, which that loop polls) |
| AC2 model-picking rules unchanged for non-incidents | the whole of `tests/test_model_picking.py` | `python3 -I tests/test_model_picking.py` | Pass (77 tests) |
| AC3 proposals never offered for implementation | `test_proposal_never_ranked`, `test_proposal_never_offered_or_claimed`, `test_proposal_is_not_required_ready_work`, `test_proposal_claim_refused_also_when_already_taken`, `test_chore_offered_when_only_a_proposal_is_ready` | `python3 -I tests/test_priorities.py` | Pass |
| AC3 / CR-1: a proposal is not required work for the runner (todo, or force-claimed) | `OnlyProposalLeft.test_exits_as_all_done_not_blocked`, `OnlyForceClaimedProposalLeft.test_exits_as_all_done_not_waiting` | `python3 -I tests/test_chore_runner.py` | Pass |
| AC4 tests cover each rule | every row above | the commands above | Pass |

## Focused test execution

Commands, run in /home/eric/work/tfp-agents/agent-1 on the final test files:

- `python3 -I tests/test_priorities.py`: Pass. `Ran 28 tests in 22.907s`, `OK`
- `python3 -I tests/test_chore_runner.py OnlyForceClaimedProposalLeft OnlyProposalLeft`: Pass. `Ran 2 tests`, `OK`
- `python3 -I tests/test_chore_runner.py`: Pass. `Ran 46 tests in 79.308s`, `OK` (09:39:14Z to 09:40:34Z)
- `python3 -I tests/test_model_picking.py`: Pass. `Ran 77 tests in 95.059s`, `OK`
- `python3 -I tests/test_chores.py`: Pass. `Ran 18 tests in 18.494s`, `OK`

Result:

Pass

## Full test execution

Command:

`sh .taskcheck`

Result:

Not run: the sandbox's permission system denied this command to this helper. The four focused files above are part of `.taskcheck` and pass. The parent worker must run `.taskcheck` (`done` runs it in any case). fixes.md reports a passing `.taskcheck` on the fixed code before my test additions.

I also tried to confirm that the new runner test fails on the pre-fix `agents.py`. The plan was to run it in a temporary copy of the repo with the 86534ef versions of `agents.py` and `tasks.py`. The permission system denied that command too. The new tests are therefore regression guards for the final behaviour. I did not demonstrate that they fail before the fix. The fixer did demonstrate it for its own `OnlyProposalLeft` and `test_incident_does_not_stop_the_easier_fallback`.

## .taskcheck

Result:

Not run (permission denied to this helper, see above).

## Bugs found

None. The new tests pass on the final code. Both first-pass findings are resolved:
- TW-1: `fit_models()` now computes the easy fallback over non-incident tasks only. The new tests confirm that an incident neither stops the fallback nor rescues tasks below it.
- CR-1: the runner treats proposals, todo or force-claimed, as not required work.

## Coverage

Status: unavailable. No coverage tool is installed or configured: `python3 -c "import coverage"` gives `ModuleNotFoundError: No module named 'coverage'`, and the repo has no coverage config. Installing a tool is outside my authority. The tests also run `tasks.py` and `agents.py` in subprocesses, so measuring them would need subprocess coverage as well. That is a test-infrastructure decision for the parent.

Metric: whole-file coverage of task-changed production files: not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-priorities; base 19d8a0bfc4df80c84499bf8e0112805458b092b6; HEAD 76a4bbd329b841ec5eaf7545981e4e345e916aeb; task commits 7023f5e, 874d11f, 86534ef, 76a4bbd (from the parent's prompt and `git log 19d8a0b..HEAD`)
- Source/test snapshot identifier (including uncommitted inputs): HEAD 76a4bbd. The production files are unmodified: `tasks.py` sha256 bca5413fa296d382f678e4c7bee8abd376fd59528a8a02852706359ada8efcdb, `agents.py` sha256 3717bbd85e71ea2f58596caec0ad0b77ac2b6f8eb5371112a32fd7db27e016d9. The test files are uncommitted: `tests/test_priorities.py` sha256 18e836d47e196634c03f958ca3f4037b862dcea26b833a772b871c1625a5bee0, `tests/test_chore_runner.py` sha256 c7372a233d333b7b86be538b6105c475860a46c30dbb84adcb9b81fb50fb020f
- Exact included files; renamed/deleted/excluded files and reasons: the scope would be `tasks.py` and `agents.py`. Excluded: `AGENTS.md` (docs), `.taskcheck` (check command list), `tests/*` (tests), `tasks/*` and `reviews/*` (board and reports). No file was measured.
- Provider/version, command, working directory, and test selection: none available
- Run start/completion time and exit status: N/A
- Generated report paths and report hashes/run identifier: N/A
- Evidence outputs are fresh and inputs stayed unchanged: N/A. No coverage output exists and none is reused.
- Final run after latest test additions and production fixes: yes for the focused tests (final production code at 76a4bbd, final test files); coverage N/A

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |
| `agents.py` | N/A (not measured) | N/A | N/A | N/A |

Without a tool, I went through the changed code by hand:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `kind_class` / `is_incident` / `offerable` | AC1-AC3 | Covered: `test_kind_classes`, `test_unknown_or_missing_kind_ranks_with_bug_and_feature`, the proposal tests |
| `tasks.py` `required_ready` `offerable` filter | AC3 / chore-tier | Covered: `test_proposal_is_not_required_ready_work`, `test_chore_offered_when_only_a_proposal_is_ready` |
| `tasks.py` `fit_models` reserved-set exemption for incidents | AC2 | Covered: `test_incident_never_reserved_for_fable_agents` |
| `tasks.py` `fit_models` `low > 1` block after the TW-1 fix (`plain` set, `>= low` and `>= low-1` fallback, incidents added back, class-first sort) | AC2 / TW-1 | Covered: `test_incident_does_not_stop_the_easier_fallback`, `test_incident_does_not_rescue_tasks_below_the_fallback`, `test_only_an_easy_incident_is_still_offered_to_a_strong_agent`, `test_plain_fit_decided_without_incidents`, `test_incident_not_left_to_weaker_models`, `test_several_incidents_hardest_first_for_a_strong_agent` |
| `tasks.py` `ranked` class-first sort and proposal filter | AC1 / AC3 | Covered: the class tests and `test_proposal_never_ranked` |
| `tasks.py` `offered` incident-first key | AC2 | Covered: `test_incident_stays_first_when_crowded_or_given_up`, `test_crowded_and_avoided_order_still_applies_among_incidents` |
| `tasks.py` `cmd_claim` proposal guard (with and without `--force`, and when already taken) | AC3 | Covered: `test_proposal_never_offered_or_claimed`, `test_proposal_claim_refused_also_when_already_taken` |
| `agents.py` `cmd_run` `required` excluding non-offerable kinds: exit path | CR-1 | Covered: `OnlyProposalLeft`, `OnlyForceClaimedProposalLeft` |
| `agents.py` `required_open` feeding the stricter `RESERVE_OPEN` chore reserve when only a proposal is open | CR-1 side effect | Not tested at runner level: setting up a chore-ready board with only a proposal open and seeded limits between 75% and 95% is possible, but the effect follows directly from the same `required` list that the two exit tests already exercise. Low risk; `chore_budget()` itself is covered by `PaceReserveEdges` |
| `agents.py` wait loop picking up a newly arrived incident | AC2 (runner) | Not run end to end. The loop calls `tasks.ranked()`, which `test_incident_offered_to_a_runner_waiting_on_deps` exercises |

## Unable to test

- `.taskcheck`: this helper was denied permission to run it. The parent must run it.
- Fail-before-fix confirmation of the new tests (on a temporary copy of the repo): permission denied. The fixer already demonstrated this for the TW-1 and CR-1 regression tests.
- Coverage: no coverage tool is configured (see Coverage).
- The runner wait loop picking up an incident end to end: not run. Follow-up is needed only if the parent wants runner-level evidence for AC2.

## Summary

Tests and the focused suites pass on the final code: test_priorities 28/28, test_chore_runner 46/46, test_model_picking 77/77, test_chores 18/18. No production defects were found, and the CR-1 and TW-1 fixes are covered, including their edge cases. `.taskcheck` was not run by this helper (permission denied), and coverage is unavailable because no tool is configured.
