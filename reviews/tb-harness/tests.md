# Test Report

Date: 2026-12-07

Task: tb-harness - Local test bed harness (up/down/deploy/reset/load)

Scope: base df42293d91a315e2f2395078bc81687e2c8fe6e6 .. HEAD 2e9d8ab03ea1f21a07977b1ed1ae3be7cf44409e (task commits 6d637eb, 2e9d8ab, supplied by the parent worker). Branch main. Uncommitted at measurement time: only the new `tests/test_testbed_harness.py` (sha256 c7ef3b0f315ecffa9b4593f8ba5532e457a6d615762f7122d5a57b76f5e68ad6) and the untracked `.scratch/` folder (not part of the task).

Requirements:
- tasks/tb-harness.md acceptance criteria and notes (assumptions)
- testbed/environments.md (sections 2, 3, 5, 6), testbed/bin/README.md
- Parent instructions (test targets listed in the request)

## Execution blocker (read first)

In this helper session every `python3` invocation was denied by the permission system, including
`python3 -c "print(1)"`, `python3 tests/test_testbed_harness.py`, `python3 tests/e2e_testbed.py` and
an existing suite (`python3 tests/test_assumptions.py`). Shell commands without Python (git, docker
ps, grep) were allowed. I did not try to work around the denial. Consequently:

- the new unit tests were written and desk-checked against the source but NOT executed;
- the end-to-end test `tests/e2e_testbed.py` was NOT run;
- coverage could not be measured;
- `testbed down` could not be run to clean up the test bed that is currently running (see below).

None of the results below is a pass. A human (or a session where Python may run) must run them.

## Test files changed

- `tests/test_testbed_harness.py` (new)

## Tests added or updated

Count: 42 test methods (several with subTests), in classes Ports, DemoRepo, Faults, WaitServing,
Baseline, LoadMix, Load, Status, Down, Cli, StaticFiles.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| Port scheme matches environments.md section 2 | `Ports.test_port_functions_match_the_environments_table`, `test_scheme_literal_values`, `test_k3d_cluster_maps_host_ports_to_nodeports_on_localhost` | `python3 tests/test_testbed_harness.py` | Not run: Python execution denied in this session |
| Prometheus targets and project/env labels match the scheme | `Ports.test_prometheus_targets_and_labels_match_the_scheme_exactly` | same | Not run: Python execution denied |
| deploy: version is 12 lowercase hex, branch names rejected | `DemoRepo.test_branch_names_and_malformed_versions_are_rejected_before_any_git_call`, `test_valid_version_resolves_to_the_full_sha`, `test_unknown_but_well_formed_version_fails`, `Cli.test_branch_name_as_version_exits_1_with_a_message` | same | Not run: Python execution denied |
| Image built from a clean checkout, never a dirty tree | `DemoRepo.test_checkout_is_the_clean_commit_not_the_dirty_working_tree`, `test_checkout_is_cached_and_a_partial_one_is_redone` | same | Not run: Python execution denied |
| reset-dev uses latest main build + baseline | `DemoRepo.test_latest_main_is_the_12_char_head_of_main`, `Baseline.*` | same | Not run: Python execution denied |
| FAULT_* pass-through, switched off when absent | `Faults.*` (fault_overrides, deploy_env, compose and helm command composition) | same | Not run: Python execution denied |
| deploy done only when /version reports X and env E | `WaitServing.*` | same | Not run: Python execution denied |
| load: steady synthetic traffic | `LoadMix.*`, `Load.*` (local http.server stub: count, rate 20/s for 1.5 s within 15..45, 302 never followed, /healthz down or 503 fails cleanly, bad rps/workers) | same | Not run: Python execution denied |
| status: what runs where | `Status.*` (stubbed http_get) | same | Not run: Python execution denied |
| down leaves no containers, volumes, networks | `Down.*` (fake `docker` via TESTBED_DOCKER; label-based cleanup, k3d node removal without k3d, unrelated resources kept, Fail when something stays) | same | Not run: Python execution denied |
| CLI argument errors exit != 0 | `Cli.*` | same | Not run: Python execution denied |
| Everything binds to 127.0.0.1 | `StaticFiles.test_every_published_port_is_on_localhost_or_the_obs_gateway`, `test_host_network_services_listen_on_localhost_only` | same | Not run: Python execution denied. Manual inspection of observability/compose.yaml and compose.k3d.yaml: all 8 port bindings are 127.0.0.1 or ${TESTBED_OBS_GATEWAY}; host-network services listen on 127.0.0.1 |
| `testbed/up`, `down`, `status`, `deploy`, `reset-dev`, `load` commands | `StaticFiles.test_wrappers_call_the_harness_with_their_subcommand`, `test_wrappers_are_executable` | same | Not run. `git ls-files -s` shows mode 100644 for all six wrappers: the executable test will FAIL (TW-1) |
| End to end (b): up, deploy, faults, status, load, reset-dev, Prometheus/Loki, down leaves nothing | `tests/e2e_testbed.py` `HarnessE2E.test_full_cycle` | `python3 tests/e2e_testbed.py` | Not run: Python execution denied |
| (a) k3d side | none beyond command composition | - | Not testable here: no k3d/kubectl/helm on this machine |
| Documentation states Docker, k3d, Helm and RAM | read testbed/bin/README.md (lines 35-37: 300 MB idle, about 2.5 GB with all envs, plan 4 GB) | manual read | Documentation present; not an executable test |

## Focused test execution

Command:

`python3 tests/test_testbed_harness.py`

Result:

Not run (permission denied for python3 in this session).

## Full test execution

Command:

`python3 tests/e2e_testbed.py` (and the other tests/*.py suites)

Result:

Not run (permission denied for python3 in this session).

## .taskcheck

Result:

Not run. Per the task's recorded assumption the harness tests are not part of .taskcheck.

## Bugs found

### Wrapper scripts are not executable

Finding ID:

`TW-1`

Test:

`StaticFiles.test_wrappers_are_executable` (not executed; outcome derived from `git ls-files -s`)

Production source:

`testbed/up`, `testbed/down`, `testbed/status`, `testbed/deploy`, `testbed/reset-dev`, `testbed/load` (git mode 100644; `testbed/bin/testbed` is 100644 too, harmless because the wrappers call it via `python3`)

Requirement:

Acceptance criteria 1-3 name the commands `testbed/up`, `down`, `status`, `deploy`, `reset-dev`, `load`; testbed/bin/README.md lines 8-16 document running them directly (`testbed/up b`).

Expected behavior:

`testbed/up b` runs the harness.

Actual behavior:

The files are committed without the executable bit, so `testbed/up` fails with "Permission denied" in a fresh clone; only `sh testbed/up` works.

Severity:

Medium

Fix required:

`Yes — production code must be fixed by the parent worker / fixer.` (`git update-index --chmod=+x` on the six wrappers, optionally bin/testbed.)

### Test bed left running on this machine

Finding ID:

`TW-2`

Test:

Manual check requested by the parent: `docker ps -a --format '{{.Names}}' | grep tfp-testbed`, `docker volume ls --format '{{.Name}}' | grep tfp-testbed`

Production source:

Unknown; state existed before this helper started (no harness or e2e run happened in this session).

Requirement:

AC 4: `down` leaves no containers, clusters or volumes behind; the e2e test ends with `testbed down`.

Expected behavior:

No tfp-testbed containers or volumes after a finished e2e run / `testbed down`.

Actual behavior:

Running now: containers tfp-testbed-obs_{tempo,loki,grafana,otel-collector,prometheus,log-agent}_1 and k3d-tfp-testbed-registry; volumes tfp-testbed-obs_{tempo,loki,registry,prometheus,grafana,alloy}; network tfp-testbed-obs. Ports 3000, 3100, 3200, 4317, 4318, 5001, 9090 listening on 127.0.0.1. No tfp-testbed-b-* project containers. This is the state of `up b --no-deploy` or of an earlier e2e run that did not reach/finish `down`. It cannot be told which without the earlier run's log; it is a bug only if a finished `testbed down` left it.

Severity:

Medium (unconfirmed as a harness bug)

Fix required:

Needs triage by the parent: run `python3 testbed/bin/testbed down`, then the e2e test, then the two checks above.

## Coverage

Status: unavailable - the unit tests could not be executed (python3 denied in this session); `coverage` is not installed (`which coverage` empty); the fallback `python3 -m trace --count` also needs python3.

Metric: whole-file coverage of task-changed production files.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: tb-harness, base df42293d91a315e2f2395078bc81687e2c8fe6e6, HEAD 2e9d8ab03ea1f21a07977b1ed1ae3be7cf44409e, commits 6d637eb and 2e9d8ab given by the parent and matching `git diff --stat df42293..HEAD`.
- Source/test snapshot identifier (including uncommitted inputs): testbed/bin/testbed sha256 ba32d946d4d42ff8961c295031e6a32cf9cafce24644408b2b96d7d97d1025e1; tests/test_testbed_harness.py sha256 c7ef3b0f315ecffa9b4593f8ba5532e457a6d615762f7122d5a57b76f5e68ad6.
- Exact included files; renamed/deleted/excluded files and reasons: in scope testbed/bin/testbed (the only executable Python). Excluded: sh wrappers (one exec line each), YAML/Alloy configs (not instrumentable; checked statically by StaticFiles), docs.
- Provider/version, command, working directory, and test selection: none ran.
- Run start/completion time and exit status: none.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A, no run.
- Final run after latest test additions and production fixes: no - no run was possible.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `testbed/bin/testbed` | N/A (not measured) | N/A | N/A | N/A |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `testbed/bin/testbed` obs_up, wait_obs, ensure_network, image_in_registry, ensure_images, compose_supports_wait, default_docker_sock | real container runtime and registry | not unit tested (needs Docker); covered only by the e2e test, which was not run |
| `testbed/bin/testbed` seed_reset_job, cluster_exists, helm path of deploy beyond command composition, reset_dev for (a) | k3d/helm side of AC 1-2 | not testable here: no k3d/kubectl/helm installed |
| `testbed/bin/testbed` up() orchestration | AC 1 | only the unknown-project error path is unit tested; the rest is in the e2e test |

## Unable to test

- Everything executable: Python is denied in this session. Follow-up: run `python3 tests/test_testbed_harness.py` and `python3 tests/e2e_testbed.py` in a session that allows it; fix any test that is wrong (they are desk-checked only), and keep `test_wrappers_are_executable` failing until TW-1 is fixed.
- Project (a) (k3d, helm, kubectl): not installed on this machine; follow-up needed on a machine with them.
- Coverage: no coverage provider installed and Python not executable; follow-up after the run above (e.g. `python3 -m trace --count --coverdir=... tests/test_testbed_harness.py`).

## Summary

Testing is blocked by missing infrastructure or unresolved requirements: Python could not be executed in this helper session, so the 42 new unit tests, the end-to-end test and coverage were not run. Statically, one production defect was found (TW-1: the `testbed/*` wrappers are not executable), and a running test bed was found on the machine (TW-2), which the parent must triage.
