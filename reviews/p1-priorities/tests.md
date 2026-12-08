# Test Report

Date: 2026-12-08

Task: p1-priorities - Ranking across kinds

Scope: `git diff 19d8a0b..HEAD` (base 19d8a0bfc4df80c84499bf8e0112805458b092b6, HEAD c7f78ea8ecb07860cae519a11abb6cfada7bff61, branch main). Task commits 7b39131 and c7f78ea, as the parent worker supplied them and confirmed with `git log`. Changed files: `tasks.py` (production), `tests/test_priorities.py` (tests), `.taskcheck` (adds the new test file), `AGENTS.md` (docs). Uncommitted at measurement: only my edit to `tests/test_priorities.py`.

Requirements:
- Task acceptance criteria and assumptions (`python tasks.py show p1-priorities`)
- D29 ranking from the task notes: incident > bug = feature > investigation = infra > chore; proposal never offered
- Existing test conventions (`tests/test_kinds.py`, `tests/test_model_picking.py`, the existing `tests/test_priorities.py`)
- No `SPEC.md`, `docs/ARCHITECTURE.md` or `docs/QUALITY.md` in this repo

## Test files changed

- `tests/test_priorities.py`

## Tests added or updated

Count: 8 added (the file had 16 tests, now 24). No existing test was changed.

- `test_unknown_or_missing_kind_ranks_with_bug_and_feature`: an unknown kind, `None` or `""` falls into class 1 (the default kind)
- `test_several_incidents_ranked_by_todays_rules`: within the incident class, ordering is by unblocks, then prio, then id
- `test_several_incidents_hardest_first_for_a_strong_agent`: with `['opus']`, incidents come first and are sorted hardest first among themselves
- `test_incident_with_unfinished_deps_is_not_offered`: deps still gate an incident (from the assumption). `next` leaves it out, `claim` refuses it, and it ranks first once the dep is done
- `test_ready_incident_keeps_chores_out`: chore-tier still applies, because an incident is required work. `claim chore1` is refused with `required tasks are ready (inc1)`
- `test_crowded_and_avoided_order_still_applies_among_incidents`: `offered()` with `TASK_AVOID` moves a given-up incident behind the other incident but keeps it ahead of every non-incident
- `test_proposal_is_not_required_ready_work`: `required_ready()` leaves out a proposal
- `test_proposal_claim_refused_also_when_already_taken`: once a human has claimed a proposal with `--force`, an agent's plain claim is still refused as a proposal

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 `ranked()` orders by kind class first, then today's rules inside the class | `test_kind_classes`, `test_class_beats_unblocks_and_prio`, `test_bug_and_feature_share_a_class_ranked_by_todays_rules`, `test_investigation_and_infra_share_a_class`, `test_cli_next_follows_the_kind_classes`, `test_hardest_first_stays_inside_the_kind_class`, `test_unknown_or_missing_kind_ranks_with_bug_and_feature`, `test_several_incidents_ranked_by_todays_rules`, `test_several_incidents_hardest_first_for_a_strong_agent` | `python3 -I tests/test_priorities.py` | Pass |
| AC1 chore rules from `chore-tier` still apply | `test_chore_only_when_no_required_task_is_ready`, `test_chore_offered_when_only_a_proposal_is_ready`, `test_ready_incident_keeps_chores_out` | `python3 -I tests/test_priorities.py` | Pass |
| AC2 incidents offered before anything else, also to a runner waiting on deps (as read in the assumption) | `test_incident_ranks_first_whatever_unblocks_and_prio`, `test_incident_offered_to_a_runner_waiting_on_deps`, `test_incident_not_left_to_weaker_models`, `test_incident_never_reserved_for_fable_agents`, `test_incident_too_hard_for_the_models_is_still_hidden`, `test_incident_stays_first_when_crowded_or_given_up`, `test_crowded_and_avoided_order_still_applies_among_incidents`, `test_incident_with_unfinished_deps_is_not_offered` | `python3 -I tests/test_priorities.py` | Pass (runner level: the `agents.py` wait loop itself was not run; the tests call `tasks.ranked()`, which that loop polls) |
| AC3 proposals never offered for implementation | `test_proposal_never_ranked`, `test_proposal_never_offered_or_claimed`, `test_proposal_is_not_required_ready_work`, `test_proposal_claim_refused_also_when_already_taken`, `test_chore_offered_when_only_a_proposal_is_ready` | `python3 -I tests/test_priorities.py` | Pass |
| AC4 tests cover each rule | every row above | `python3 -I tests/test_priorities.py` | Pass (24 tests) |

## Focused test execution

Command:

`python3 -I tests/test_priorities.py` (in /home/eric/work/tfp-agents/agent-1)

Result:

Pass: `Ran 24 tests in 20.384s`, `OK`. Before my additions the 16 original tests also passed (`Ran 16 tests in 13.845s`, `OK`).

## Full test execution

Command:

`bash .taskcheck`, and then a smaller set: `tests/test_kinds.py`, `tests/test_chores.py`, `tests/test_model_picking.py`, `tests/test_chore_runner.py`, `tests/test_inbox.py`

Result:

Not run: the sandbox's permission system denied both commands to this helper. The parent worker must run `.taskcheck` (`done` runs it in any case).

## .taskcheck

Result:

Not run (permission denied to this helper, see above). `.taskcheck` already includes `tests/test_priorities.py`.

## Bugs found

No production defect makes a test fail. There is one low-severity observation. The requirement is ambiguous here, so I did not write a failing test for it:

### A low-difficulty task is hidden next to an incident that it would otherwise not be hidden beside

Finding ID:

`TW-1`

Test:

None (an in-process probe, shown below). It is not encoded as a test because the requirement does not settle it.

Production source:

`tasks.py` `fit_models()`, the `if low > 1:` block (`fit = [...] or [...]` is computed over `out`, and `out` includes incidents)

Requirement:

AC1 "then by today's rules inside the class" and AC2 incidents first. Today's rule: an agent whose weakest model is level k takes difficulty >= k, or falls back to difficulty >= k-1 when no such task exists.

Expected behavior:

Probably that an incident has no effect on which non-incident tasks the fallback hides.

Actual behavior:

With `AGENT_MODELS=opus` (low = 3), the board `[feature f diff 2]` ranks as `['f']`. The board `[feature f diff 2, incident x diff 3]` ranks as `['x']` with `hidden: 1 task left to weaker models ... f`. The difficulty-3 incident fills the `>= low` set, so the fallback is never used and the feature is hidden. In practice the effect is small: the incident is offered first anyway, and `f` comes back once the incident is claimed. Mostly `next` lists fewer tasks while the incident is ready.

Probe: `python3 -I -c "import sys; sys.path.insert(0,'.'); import tasks; ... tasks.ranked(board, ['opus'], why)"`

Severity:

Low

Fix required:

`Optional`. The parent worker decides whether this is in scope. One fix would be to compute `fit` over the non-incident tasks only.

## Coverage

Status: unavailable. No coverage tool is installed or configured: `python3 -c "import coverage"` gives `ModuleNotFoundError: No module named 'coverage'`, and the repo has no coverage config. Installing a tool is outside my authority. Most tests also run `tasks.py` in subprocesses, so measuring it would need subprocess coverage set up as well. That is a test-infrastructure decision for the parent.

Metric: whole-file coverage of task-changed production files: not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-priorities; base 19d8a0bfc4df80c84499bf8e0112805458b092b6; HEAD c7f78ea8ecb07860cae519a11abb6cfada7bff61; commits 7b39131, c7f78ea (from the parent's prompt and `git log 19d8a0b..HEAD`)
- Source/test snapshot identifier (including uncommitted inputs): HEAD c7f78ea plus uncommitted `tests/test_priorities.py` sha256 33070e2ebc25f35be2394f2d1f2a52ccf6e52578d8a7c56affad53121e21dc0d; `tasks.py` is unmodified, sha256 415f96dc06a92c054fac7edc0dd3ef3b26a568624fc9e5026563e71589d991d9
- Exact included files; renamed/deleted/excluded files and reasons: the scope would be `tasks.py`. Excluded: `AGENTS.md` (docs), `.taskcheck` (check command list), `tests/test_priorities.py` (tests). No file was measured.
- Provider/version, command, working directory, and test selection: none available
- Run start/completion time and exit status: N/A
- Generated report paths and report hashes/run identifier: N/A
- Evidence outputs are fresh and inputs stayed unchanged: N/A (no coverage output exists and none is reused)
- Final run after latest test additions and production fixes: yes for the focused tests (on the final test file, with no production change); coverage N/A

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |

Without a tool, I went through the changed code by hand:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `kind_class` fallback for unknown or missing kinds | AC1 | Covered now: `test_unknown_or_missing_kind_ranks_with_bug_and_feature` |
| `tasks.py` `required_ready` `offerable` filter | AC3 / chore-tier | Covered directly now: `test_proposal_is_not_required_ready_work`. It is also covered through the CLI |
| `tasks.py` `fit_models` incident exemptions (reserved, easy) and the class-first sort | AC2 | Covered by the existing tests plus `test_several_incidents_hardest_first_for_a_strong_agent` |
| `tasks.py` `offered` incident-first key, with the avoid/crowded keys among incidents | AC2 | Covered by `test_incident_stays_first_when_crowded_or_given_up` and `test_crowded_and_avoided_order_still_applies_among_incidents` |
| `tasks.py` `cmd_claim` proposal guard, with and without `--force`, and when already taken | AC3 | Covered by `test_proposal_never_offered_or_claimed` and `test_proposal_claim_refused_also_when_already_taken` |
| `tasks.py` `fit_models` `why` text when an incident is hidden as too hard | display only | Not asserted. Low risk; the existing format is unchanged |
| `agents.py` wait loop picking up an incident | AC2 (runner) | Not run end to end: `agents.py` is outside the task's touches. The tests exercise `tasks.ranked()`, which the loop polls |

## Unable to test

- The full suite and `.taskcheck`: this helper was denied permission to run them. The parent worker must run them.
- Coverage: no coverage tool is configured (see Coverage).
- The `agents.py` runner loop picking up an incident: not run end to end. This needs follow-up only if the parent wants runner-level evidence for AC2.

## Summary

Tests added and the focused suite passes (24/24). No production defect makes a test fail. There is one low-severity, ambiguous observation (TW-1) for the parent to decide on. The full suite, `.taskcheck` and coverage were not run or measured here (permission denied; no coverage tool).
