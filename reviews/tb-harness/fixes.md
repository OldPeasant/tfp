# Fix Report

Date: 2026-12-08

Task: tb-harness - Local test bed harness (up/down/deploy/reset/load)

Scope: current task. The findings are CR-2, CR-3 and CR-4 from `reviews/tb-harness/review.md` (2026-12-08), as supplied by the parent worker. CR-1 (P2, no unit tests for the Podman paths) is already covered by the committed tests (`IsPodman`, `ComposeSupportsWait`, `RemoveComposeProject`, `EnsureImages`). The parent asked me not to redo it, so I made no change for it.

An earlier fix round (2026-12-07) dealt with the findings of the 2026-12-07 review. This report replaces that one. The 2026-12-08 review confirmed those fixes.

## Fixed findings

### CR-2 — `testbed up` passes `FAULT_*` from the shell to all six environments

Files changed:
- `testbed/bin/testbed`
- `tests/test_testbed_harness.py`

Problem:
`up()` called `deploy(project, env, version)` with `faults=None`, so `deploy()` fell back to `fault_overrides()`. Any `FAULT_*` variable still exported in the shell then switched faults on in DEV, QA and PROD. environments.md section 6 and the README limit the pass-through to `testbed/deploy`.

Fix:
`up()` now calls `deploy(project, env, version, faults={})`, so it deploys only the committed settings. `testbed/deploy` still passes `FAULT_*` through (`faults=None` there). The docs already describe this behaviour and needed no change.

New test: `Up.test_up_deploys_the_committed_settings_and_ignores_fault_variables_of_the_shell`. It sets `FAULT_ERROR_RATE`/`FAULT_LATENCY_MS` in the environment and asserts that all three deploys get `faults={}`. Earlier tests already check that `deploy_env` strips inherited `FAULT_*` when `faults` is empty.

Validation:
- `python3 tests/test_testbed_harness.py` — Pass (83 tests OK)

### CR-3 — `down` reports "nothing left" when the container engine cannot be queried

Files changed:
- `testbed/bin/testbed`
- `tests/test_testbed_harness.py`

Problem:
`leftovers()` ran `ps -a`, `ps -aq --filter`, `volume ls` and `network ls` with `check=False`. It read empty output from a failing engine as "nothing found", so `down` printed success and exited 0.

Fix:
`leftovers()` now runs these listings through a local `listing()` helper. On a non-zero exit it raises `Fail` with this message: "cannot check for leftovers: <cmd> failed (<rc>); is the container engine running?", followed by the engine's stderr. The removal steps in `down()` stay best-effort (`check=False`), and the final `leftovers()` check is the gate. I left the `k3d cluster list` call unchanged because the finding covers only the engine listings.

New tests:
- `Down.test_unreachable_engine_fails_leftovers_and_down_instead_of_reporting_nothing_left`. The fake docker gained an `engine_down` state flag: every engine command fails with "Cannot connect to the Docker daemon", and only `--version`/`compose version` still answer. The test asserts that both `leftovers()` and `down()` raise the clean `Fail`, and that `down` does not print the success line.
- `Down.test_leftovers_fails_when_only_a_later_listing_fails`. Only `volume ls` fails, and the test asserts the `Fail` names it with its stderr.

Validation:
- `python3 tests/test_testbed_harness.py` — Pass

### CR-4 — `safe_members()` fallback accepts a link target that goes outside dest through an earlier symlink

Files changed:
- `testbed/bin/testbed`
- `tests/test_testbed_harness.py`

Problem:
Symlink targets were checked only lexically (after `normpath`). With `d -> .`, the target `e -> d/..` normalizes to the root, but on disk it resolves through `d` to the parent of dest.

Fix:
A new local helper `via_link(base, target)` walks the link target component by component, normalizing after each step. It rejects the entry when any intermediate component is a symlink already seen in the archive. The check now applies to symlink targets (relative to the link's directory) and to hard-link targets (relative to the archive root), on top of the existing checks. A final component that is itself a link is still allowed: each link's own target is checked when that link is added. The normal-archive test (`src/up -> ../link`, `link -> src/app.py`, a hard link) still passes.

New `SafeMembers.test_entries_escaping_dest_are_rejected` cases:
- "symlink target through a symlink": `d -> .`, `e -> d/..` (the case from the review);
- "symlink target through a nested symlink": `s/d -> .`, `s/e -> d/../..`;
- "hardlink target through a symlink": `d -> .`, file `x`, hard link `h -> d/../x`.

Validation:
- `python3 tests/test_testbed_harness.py` — Pass

## Not fixed

### CR-1 — Podman-specific behaviour has no unit test

Status:
Invalid (already addressed)

Reason:
The parent confirmed that the committed tests `IsPodman`, `ComposeSupportsWait`, `RemoveComposeProject` (including a `deps` chain) and `EnsureImages` (`--tls-verify=false` only under Podman) cover it. I made no change, as instructed.

## Validation summary

Focused tests:
- `python3 tests/test_testbed_harness.py` — Pass (83 tests, OK)
- I wanted to confirm that the new tests fail against the unfixed code (loading the HEAD version of `testbed/bin/testbed` into the test module). This was not run, because writing the helper script and swapping the file were denied by the session's permissions. By desk-check against the HEAD code:
    - CR-2 test: the old code calls `deploy` without `faults`, so the test fails;
    - CR-3 tests: the old code returns no leftovers instead of raising, so the tests fail;
    - CR-4 cases: all three new cases pass the old lexical check, so the test fails.

Full test suite:
- `python3 tests/test_testbed_harness.py` is the suite for this task — Pass. `tests/e2e_testbed.py` needs a running container engine and was not run (no code path it exercises changed except the stricter `leftovers()`).

Lint/type-check/build:
- Not applicable (the project defines no lint or type-check step for `testbed/`).

`.taskcheck`:
- Not run. `bash .taskcheck` was denied by the session's permissions. It does not include `tests/test_testbed_harness.py`, and the files it tests were not changed. The parent must run it before `done`.

Remaining unresolved findings:
0

## Final status

All validated findings fixed and validation passed. (`.taskcheck` was not run here; the parent must run it.)
