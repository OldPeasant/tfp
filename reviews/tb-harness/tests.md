# Test Report

Date: 2026-12-08

Task: tb-harness - Local test bed harness (up/down/deploy/reset/load)

Scope: `git diff origin/main...HEAD -- testbed tests/e2e_testbed.py tests/test_testbed_harness.py`.
Branch main, base (merge-base with origin/main) 56ef17b042f4116faa581a15d95aa3e665ad5128, measured
HEAD dbc9c19c8a817c7bef9120fab0bd66bcb1957eba. Task-owned commits supplied by the parent worker:
6cf92a4, 5a44b4f, f085942, 374e9d3, c3f84ef, e46ff96 (HEAD dbc9c19 only adds tasks/tb-harness-k3d.md).
Uncommitted at measurement time: only `tests/test_testbed_harness.py` (this session's test additions)
and `reviews/tb-harness/review.md` (not changed by this helper; presumably the code-reviewer).

Requirements:
- tasks/tb-harness.md acceptance criteria, notes and assumptions (incl. the 2026-12-08 assumption:
  verified with project (b) only, on Podman 5.8 + podman-compose 1.6; k3d path moved to tb-harness-k3d)
- testbed/environments.md, testbed/bin/README.md
- Parent instructions: unit tests for the three Podman fixes (is_podman shim detection,
  compose_supports_wait under Podman, remove_compose_project retry) with mocked subprocess, plus other
  important gaps against the criteria

## Test files changed

- `tests/test_testbed_harness.py` (46 -> 80 tests)

## Tests added or updated

Count: 34 added, 1 existing helper extended, no test weakened or removed.

- The fake `docker` used by the `Down` tests now refuses, like Podman, to remove a container another
  existing container depends on (`deps`), returning a nonzero exit; containers without `deps` behave
  as before. Its setUp moved to a shared base `FakeDockerCase` (`Down` keeps all its tests unchanged).
- `IsPodman` (8): plain Podman from `--version`; podman-docker shim (`docker --version` says
  "docker version", `docker version` says "Podman Engine"); podman named on stderr only; Docker Engine
  is not Podman; Docker with daemon down is not Podman; missing binary / timeout -> False without
  raising and without a second call; every call has a timeout; result cached (one subprocess call).
- `ComposeSupportsWait` (4): never under Podman and compose is not even asked; Docker Compose v2
  with/without `--wait` in `up --help`; a (b) deploy under Podman runs `up -d` without `--wait` and
  still calls `wait_serving`.
- `RemoveComposeProject` (5): a db <- migrate <- api chain is cleared in 3 `rm -f -v` passes; a project
  without dependencies takes one `rm`; an empty project issues no `rm`; a container that never goes
  stops after exactly 5 passes (no endless loop, no exception); `down` clears a 4-container chain and
  reports nothing left. Volumes/networks of the project removed, unrelated ones kept.
- `EnsureImages` (4): Podman push uses `--tls-verify=false`, Docker push does not; images already in
  the registry are not rebuilt; a missing Dockerfile is a clean `Fail`.
- `Network` (2), `DockerSock` (1): Docker and Podman `network inspect` gateway formats; missing network
  -> None; network created once; no gateway -> Fail; DOCKER_HOST / rootless Podman socket / Docker.
- `Down` (+1), `DownWithK3d` (2): without k3d the k3d node volumes are removed by name; with k3d
  (fake `k3d` on PATH) `down` deletes only cluster `tfp-testbed-a`, and a surviving cluster makes
  `down` fail with it listed.
- `Up` (3): project a without helm fails before docker is touched; `up b` deploys latest main to
  dev, qa, prod, still prints status, and fails naming `b/qa` when that deploy fails; a project without
  a main build is reported.
- `ResetDev` (4): (b) redeploys latest main with `faults={}` (inherited FAULT_* stripped), then
  `run --rm --no-deps api seed --reset` in compose project tfp-testbed-b-dev, then checks the
  baseline, in that order; (a) runs the seed-reset Job; the Job uses the running Deployment's image,
  env and service account and fails when it does not complete; unknown project rejected.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 up/down/status, compose (b) with DEV/QA/PROD and shared stack | `Up.*`, `Ports.*`, `Status.*`, `StaticFiles.*`, `Network.*`, `DockerSock.*`; e2e `up b --no-deploy`, deploy to envs, `status` | `python3 tests/test_testbed_harness.py`; `python3 tests/e2e_testbed.py` | Pass (80 OK; e2e OK) |
| AC1 k3d (a) | `Ports.test_k3d_cluster_maps_host_ports_to_nodeports_on_localhost`, `Ports.test_up_b_keeps_the_k3d_gateway_ports_while_the_cluster_exists`, `Faults.test_helm_deploy_sets_version_commit_and_faults`, `DownWithK3d.*` (mocked only) | `python3 tests/test_testbed_harness.py` | Pass for the mocked units only; real k3d Not run: no k3d/kubectl/helm/Docker Engine here (task tb-harness-k3d) |
| AC2 deploy `<project> <env> <version>` | `DemoRepo.*`, `SafeMembers.*`, `Faults.*`, `WaitServing.*`, `ComposeSupportsWait.test_compose_deploy_under_podman_has_no_wait_and_still_waits_for_the_version`, `EnsureImages.*`, `Cli.*`; e2e deploy (b) | both commands above | Pass |
| AC2 reset-dev (latest main + baseline) | `ResetDev.*`, `Baseline.*`; e2e reset-dev (b) | both commands above | Pass ((a) mocked only) |
| AC3 load: steady synthetic traffic | `LoadMix.*`, `Load.*`; e2e load (b) | both commands above | Pass |
| AC4 down leaves no containers, clusters, volumes | `Down.*`, `RemoveComposeProject.*`, `DownWithK3d.*`; e2e ends with `down` + leftover check | both commands above, then `podman ps -a` / `podman volume ls` / `podman network ls` filtered on tfp-testbed | Pass (0 containers, 0 volumes, 0 networks after e2e) |
| AC4 docs: what is needed and how much RAM | none (prose; reviewed by reading testbed/bin/README.md "What you need" / "Resources") | - | Not testable automatically |
| Podman fixes 374e9d3 / e46ff96 | `IsPodman.*`, `ComposeSupportsWait.*`, `RemoveComposeProject.*`, `EnsureImages.test_podman_pushes_to_the_plain_http_registry_with_tls_verify_off` | `python3 tests/test_testbed_harness.py` | Pass |

## Focused test execution

Command:

`python3 tests/test_testbed_harness.py` (Python 3.14.10)

Result:

Pass: before changes 46 tests OK (6.4 s); after changes 80 tests OK (10.3 s), run twice.

## Full test execution

Command:

`python3 tests/e2e_testbed.py` (Podman 5.8 via podman-docker shim, podman-compose 1.6), run once on
the final test file; afterwards `podman ps -a`, `podman volume ls`, `podman network ls` each filtered
with `grep -c tfp-testbed`.

Result:

Pass: `Ran 1 test in 116.691s OK`. Leftovers: 0 containers, 0 volumes, 0 networks. The stderr
"no container with name or ID ... found" lines during teardown are podman-compose/`rm` noise for
containers already removed; the test still passed and nothing was left.

## .taskcheck

Result:

Not run: this helper's permission to execute `sh .taskcheck` was denied. `.taskcheck` runs the
toolset tests only (tests/test_testbed_harness.py and tests/e2e_testbed.py are deliberately not in
it, per the task's assumption), and this helper changed only tests/test_testbed_harness.py, so the
parent worker should run `.taskcheck` itself.

## Bugs found

None. No production defect was found; all new tests pass on the current code.

## Coverage

Status: unavailable: `python3 -m coverage --version` -> `/usr/bin/python3: No module named coverage`.
No coverage tool is configured for this project and installing one is outside this helper's
authority. No partial output exists.

Metric: whole-file coverage of task-changed production files - not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: tb-harness;
  base 56ef17b042f4116faa581a15d95aa3e665ad5128; HEAD dbc9c19c8a817c7bef9120fab0bd66bcb1957eba;
  commits and path scope supplied by the parent worker (listed under Scope).
- Source/test snapshot identifier (including uncommitted inputs): sha256 testbed/bin/testbed
  8d0b0f88c229f0e5d5ac94fc1e47c3e3b9e15d57f88e8c51d2dba658cf6be377 (unchanged before and after the
  runs); tests/test_testbed_harness.py c13ddb7e5cdef5793a6c676773a4dbfb0e9298ce481c9147f11c0b5083eb3edb
  (final, uncommitted); tests/e2e_testbed.py dd3c05e900ba4fc33242631b8e3f4f2059a20cb8e0dce3d74b8c76e88a64aea9.
- Exact included files; renamed/deleted/excluded files and reasons: would be `testbed/bin/testbed`
  (the only executable Python in scope). Excluded: the six sh wrappers (one-line exec, checked by
  `StaticFiles`), observability YAML/Alloy config (no executable behavior for a coverage tool; port
  bindings checked by `StaticFiles`), docs.
- Provider/version, command, working directory, and test selection: none available.
- Run start/completion time and exit status: N/A.
- Generated report paths and report hashes/run identifier: N/A.
- Evidence outputs are fresh and inputs stayed unchanged: N/A for coverage; test runs were on the
  snapshot above.
- Final run after latest test additions and production fixes: yes for the tests (80 OK, e2e OK);
  coverage not measurable.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `testbed/bin/testbed` | N/A | N/A | N/A | N/A |

Uncovered behavior by inspection (no tool), main remaining unit-test gaps:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `testbed/bin/testbed` `cluster_up` namespace creation and log-agent apply, `obs_up`/`wait_obs` | AC1 (a) and shared-stack readiness | `wait_obs` exercised by the e2e run; k3d namespace path only with real k3d (tb-harness-k3d) |
| `testbed/bin/testbed` `image_in_registry` | AC2 registry check | Exercised by the e2e run against the real registry; unit gap accepted |
| `testbed/bin/testbed` `main` load returning 1 when no request was sent | CLI exit code | Minor; not added |

## Unable to test

- Project (a) on k3d (cluster create, helm deploy, seed-reset Job, cluster delete) against real
  tools: no k3d/kubectl/helm/Docker Engine on this machine. Only mocked units exist. Follow-up:
  task tb-harness-k3d.
- RAM figures and "what is needed" in testbed/bin/README.md: documentation, checked by reading only.
- `.taskcheck`: not run by this helper (permission denied); the parent worker must run it.
- Mutation check of the new tests (running them against deliberately broken copies of the harness
  outside the repo) was denied; the tests were instead written to assert the exact observable effect
  of each fix (number of `rm` passes, second `docker version` call, no `up --help` and no `--wait`
  under Podman, `--tls-verify=false` only under Podman).

## Summary

Tests added and all validation passed (80 unit tests OK, e2e OK with nothing left behind); no
production defects found. Task-scoped coverage could not be measured (coverage module not
installed), and `.taskcheck` was not run by this helper.
