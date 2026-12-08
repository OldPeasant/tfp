# Test Report

Date: 2026-12-08

Task: tb-harness - Local test bed harness (up/down/deploy/reset/load)

Scope: `git diff 6bc6138cb661b10f3f8585219042a642df33ccb8...HEAD -- testbed tests/e2e_testbed.py tests/test_testbed_harness.py`
on branch main. Base 6bc6138cb661b10f3f8585219042a642df33ccb8 and HEAD
853e2734acca3904e16ac226061628078ed9f79c supplied by the parent worker. This run reviews the final
code after commit 0ed8ee3 (fixes for CR-2, CR-3, CR-4; 853e273 only changes the fixes report).
Earlier revisions were covered by the previous tests.md, review.md and fixes.md. Uncommitted at
measurement time: `tests/test_testbed_harness.py` (this helper's additions) and
`reviews/tb-harness/review.md` (not touched by this helper).

Requirements:
- tasks/tb-harness.md acceptance criteria, notes and assumptions (incl. the 2026-12-08 assumption:
  verified with project (b) only, on Podman 5.8 + podman-compose 1.6; project (a)/k3d moved to task
  tb-harness-k3d)
- testbed/environments.md (section 6: FAULT_* pass-through for `testbed/deploy`), testbed/bin/README.md
- Parent instructions: check that the CR-2/CR-3/CR-4 fixes are adequately tested, add tests for
  important gaps, do not run tests/e2e_testbed.py (the parent runs and records it)

## Test files changed

- `tests/test_testbed_harness.py` (83 -> 86 tests)

## Tests added or updated

Count: 3 added, none changed, weakened or removed.

Adequacy of the tests committed with 0ed8ee3:
- CR-2 `Up.test_up_deploys_the_committed_settings_and_ignores_fault_variables_of_the_shell`: checks
  that `up` passes `faults={}` with FAULT_* exported, but mocks `deploy` entirely. Added an end-to-end
  test through the real `deploy()` (below).
- CR-3 `Down.test_unreachable_engine_fails_leftovers_and_down_instead_of_reporting_nothing_left` and
  `Down.test_leftovers_fails_when_only_a_later_listing_fails`: adequate (first and a later listing
  failing, `down` does not print the "nothing left" line).
- CR-4 three new `SafeMembers` rejection cases (symlink target through a symlink, through a nested
  symlink, hardlink target through a symlink): adequate for rejection, but nothing guarded against
  the new `via_link` check rejecting ordinary repositories. Added below.

New tests:
- `SafeMembers.test_safe_link_targets_next_to_symlinks_are_still_accepted`: link to a link, `..`
  through a real directory while a `d -> .` link exists, `./` prefix, `..` from a subdirectory to a
  sibling, hardlink next to a symlink are all still accepted (no false positives from CR-4).
- `SafeMembers.test_fallback_rejects_everything_the_data_filter_rejects`: for the CR-4 cases, a link
  defined before the link it passes through (`a -> b/..`, then `b -> .`), and a plain symlink out,
  the fallback rejects every archive that `tarfile` `extractall(filter="data")` (Python 3.14) rejects.
  The fallback may be stricter, never laxer.
- `Up.test_up_compose_deploys_run_without_the_shells_fault_variables`: `up b` with
  FAULT_ERROR_RATE/FAULT_LATENCY_MS exported, through the real `deploy()` with only `run` and external
  steps faked: the three compose runs target tfp-testbed-b-dev/qa/prod, their environment has no
  FAULT_* variable but has APP_VERSION, and no FAULT_ appears in the progress output.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 up/down/status, compose (b) with DEV/QA/PROD and shared stack | `Up.*`, `Ports.*`, `Status.*`, `StaticFiles.*`, `Network.*`, `DockerSock.*` | `python3 tests/test_testbed_harness.py` | Pass (86 OK). Real Podman run: e2e recorded by the parent (not run by this helper, per instruction) |
| AC1 k3d (a) | `Ports.test_k3d_cluster_maps_host_ports_to_nodeports_on_localhost`, `Ports.test_up_b_keeps_the_k3d_gateway_ports_while_the_cluster_exists`, `Faults.test_helm_deploy_sets_version_commit_and_faults`, `DownWithK3d.*` (mocked only) | `python3 tests/test_testbed_harness.py` | Pass for the mocked units only; real k3d Not run: no k3d/kubectl/helm/Docker Engine here (task tb-harness-k3d) |
| AC2 deploy `<project> <env> <version>` incl. FAULT_* pass-through for `testbed/deploy` | `DemoRepo.*`, `SafeMembers.*`, `Faults.*`, `WaitServing.*`, `ComposeSupportsWait.*`, `EnsureImages.*`, `Cli.*` | `python3 tests/test_testbed_harness.py` | Pass |
| AC2 reset-dev (latest main + baseline) | `ResetDev.*`, `Baseline.*` | `python3 tests/test_testbed_harness.py` | Pass ((a) mocked only) |
| AC3 load: steady synthetic traffic | `LoadMix.*`, `Load.*` | `python3 tests/test_testbed_harness.py` | Pass |
| AC4 down leaves no containers, clusters, volumes | `Down.*`, `RemoveComposeProject.*`, `DownWithK3d.*` | `python3 tests/test_testbed_harness.py` | Pass |
| AC4 docs: what is needed and how much RAM | none (prose) | - | Not testable automatically |
| CR-2 `up` deploys committed settings, FAULT_* only for `testbed/deploy` | `Up.test_up_deploys_the_committed_settings_and_ignores_fault_variables_of_the_shell`, `Up.test_up_compose_deploys_run_without_the_shells_fault_variables` (new), `Faults.test_compose_deploy_passes_fault_variables_through_the_environment` (deploy still passes them) | `python3 tests/test_testbed_harness.py` | Pass |
| CR-3 leftovers/down fail when the engine cannot be listed | `Down.test_unreachable_engine_fails_leftovers_and_down_instead_of_reporting_nothing_left`, `Down.test_leftovers_fails_when_only_a_later_listing_fails` | `python3 tests/test_testbed_harness.py` | Pass |
| CR-4 safe_members rejects link targets through an earlier symlink | `SafeMembers.test_entries_escaping_dest_are_rejected`, `SafeMembers.test_safe_link_targets_next_to_symlinks_are_still_accepted` (new), `SafeMembers.test_fallback_rejects_everything_the_data_filter_rejects` (new) | `python3 tests/test_testbed_harness.py` | Pass |

## Focused test execution

Command:

`python3 tests/test_testbed_harness.py -v SafeMembers Up` (Python 3.14.10)

Result:

Pass: 9 tests OK.

## Full test execution

Command:

`python3 tests/test_testbed_harness.py` (Python 3.14.10), before and after the additions.

Result:

Pass: before 83 tests OK (11.0 s); after 86 tests OK (11.1 s).

`python3 tests/e2e_testbed.py` (real Podman run of project (b)): Not run by this helper on purpose;
the parent worker is running it against Podman and records that result itself.

## .taskcheck

Result:

Not run: this helper's permission to execute `sh .taskcheck` was denied. `.taskcheck` runs only the
toolset tests (tests/test_agent_settings.py ... tests/test_publish.sh); the harness tests are
deliberately not in it (task assumption). The parent worker must run it.

## Bugs found

None that fail a test. One observation for the parent worker to decide on (no failing test added,
because it lies in the k3d path that moved to tb-harness-k3d):

### k3d cluster listing errors still count as "no cluster left" (observation)

Finding ID:

`TW-1`

Test:

`none added (observation only)`

Production source:

`testbed/bin/testbed:255-257` (`leftovers()`)

Requirement:

AC4 "`down` leaves no ... clusters ... behind"; same class as CR-3.

Expected behavior:

If `k3d cluster list -o json` exits non-zero, `leftovers()` should fail like the engine listings do
since CR-3, rather than report no cluster.

Actual behavior (by inspection):

It is called with `check=False` and `... or "[]"`, so a failing k3d listing yields no cluster entry,
and `down` could report success with the cluster still present. Non-JSON output would raise an
uncaught `json.JSONDecodeError`. Only reachable when k3d is installed (not on this machine).

Severity:

Low

Fix required:

`No for project (b); for the parent worker to decide whether it belongs here or in tb-harness-k3d.`

Additional note on CR-4 (not a defect): a link defined before the link it passes through
(`a -> b/..`, then `b -> .`) is accepted by the fallback. The new test shows `filter="data"` on
Python 3.14 does not reject it either, so the fallback is not laxer than the stdlib filter it stands
in for, and no later member can be written through `a` (it is in the link set). The fallback runs
only on interpreters without `tarfile.data_filter`.

## Coverage

Status: unavailable: `python3 -m coverage --version` -> `/usr/bin/python3: No module named coverage`.
No coverage tool is configured for this project and installing one is outside this helper's
authority. No partial output exists.

Metric: whole-file coverage of task-changed production files - not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: tb-harness; base
  6bc6138cb661b10f3f8585219042a642df33ccb8; HEAD 853e2734acca3904e16ac226061628078ed9f79c; path scope
  and base supplied by the parent worker (see Scope).
- Source/test snapshot identifier (including uncommitted inputs): sha256 testbed/bin/testbed
  1fca32d586d127b9f5e8a8adb30bdff567a9d169261e8bc5fc693f3d50754375 (committed, unchanged);
  tests/test_testbed_harness.py bb7173e4f45e3448687e352b2cc069e5feed8a8ad551fe92f92c54c75ca33ec8
  (final, uncommitted); tests/e2e_testbed.py
  dd3c05e900ba4fc33242631b8e3f4f2059a20cb8e0dce3d74b8c76e88a64aea9.
- Exact included files; renamed/deleted/excluded files and reasons: would be `testbed/bin/testbed`
  (the only executable Python in scope). Excluded: the six sh wrappers (one-line exec, checked by
  `StaticFiles`), observability YAML/Alloy config (no executable behavior for a coverage tool; port
  bindings checked by `StaticFiles`), docs.
- Provider/version, command, working directory, and test selection: none available.
- Run start/completion time and exit status: N/A.
- Generated report paths and report hashes/run identifier: N/A.
- Evidence outputs are fresh and inputs stayed unchanged: N/A for coverage; the unit test runs were on
  the snapshot above.
- Final run after latest test additions and production fixes: yes for the unit tests (86 OK on the
  post-0ed8ee3 code); coverage not measurable.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `testbed/bin/testbed` | N/A | N/A | N/A | N/A |

Uncovered behavior by inspection (no tool), main remaining unit-test gaps:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `testbed/bin/testbed:255-257` k3d listing failure in `leftovers` | AC4 clusters | TW-1 observation; k3d path in tb-harness-k3d |
| `testbed/bin/testbed` `cluster_up` namespace creation and log-agent apply, `obs_up`/`wait_obs` | AC1 (a) and shared-stack readiness | `wait_obs` exercised by the parent's e2e run; k3d path only with real k3d (tb-harness-k3d) |
| `testbed/bin/testbed` `image_in_registry` | AC2 registry check | Exercised by the e2e run against the real registry; unit gap accepted |
| `testbed/bin/testbed` `main` load returning 1 when no request was sent | CLI exit code | Minor; not added |

## Unable to test

- Project (a) on k3d against real tools: no k3d/kubectl/helm/Docker Engine here. Mocked units only.
  Follow-up: task tb-harness-k3d.
- tests/e2e_testbed.py: not run by this helper on instruction; the parent records its result.
- RAM figures and "what is needed" in testbed/bin/README.md: documentation, checked by reading only.
- `.taskcheck`: not run by this helper (permission denied); the parent must run it.
- Coverage: no coverage module installed.

## Summary

Tests added and all validation available to this helper passed (86 unit tests OK); the CR-2, CR-3
and CR-4 fixes are covered, now including end-to-end FAULT_* stripping in `up` and guards against
false positives and laxer-than-stdlib behavior in `safe_members`. No production defect fails a test;
TW-1 (k3d listing errors in `leftovers`, Low) is an observation for the parent. Coverage could not be
measured, `.taskcheck` and the e2e run are left to the parent.
