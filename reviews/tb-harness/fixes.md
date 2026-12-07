# Fix Report

Date: 2026-12-07

Task: tb-harness - Local test bed harness (up/down/deploy/reset/load)

Scope: current task. The findings are CR-1, CR-2, CR-3 and CR-5 to CR-8 from `reviews/tb-harness/review.md`, and TW-1 from `reviews/tb-harness/tests.md`, all as supplied by the parent worker. CR-4 (record (a) evidence as skipped) and TW-2 (a test bed still running on the machine) are evidence and triage items for the parent. They were not part of the supplied list and need no code change.

**Execution blocker:** Python could not be executed in this session (permission block), so none of the changes below were run. The parent asked me not to try workarounds, so I didn't. I checked every edit by reading it and desk-checking it against the tests. `chmod` was also refused (it needs approval this helper does not have), so TW-1 is not fixed. All changes are uncommitted and unstaged.

## Fixed findings

### CR-1 — `testbed up b` after `testbed up a` drops the k3d gateway ports

Files changed:
- `testbed/bin/testbed`
- `tests/test_testbed_harness.py`

Problem:
`up` added `compose.k3d.yaml` only when project a was in the current call. Running `up b` while the cluster existed recreated otel-collector and Loki without the gateway ports.

Fix:
`up()` now calls `obs_up(with_k3d="a" in projects or cluster_exists())`. New unit test `Ports.test_up_b_keeps_the_k3d_gateway_ports_while_the_cluster_exists` checks both cases: with the cluster, `with_k3d=True`; without it, `False`. It also checks that `cluster_up` is not called for `up b`.

Validation:
- `python3 tests/test_testbed_harness.py` — Not run (Python execution denied in this session)

### CR-2 — k3d API server published on 0.0.0.0

Files changed:
- `testbed/bin/testbed`
- `testbed/bin/README.md`
- `tests/test_testbed_harness.py`

Problem:
`k3d cluster create` had no `--api-port`, so k3d published the API server on 0.0.0.0.

Fix:
Added the constant `K3D_API_PORT = "127.0.0.1:6550"` and pass `--api-port 127.0.0.1:6550` to `k3d cluster create` (k3d 5.x `[HOST:]HOSTPORT` syntax). The README port list now names 6550 (Kubernetes API of the k3d cluster). The existing k3d create test now also asserts the `--api-port` value.

Validation:
- `python3 tests/test_testbed_harness.py` — Not run (Python execution denied). The k3d path itself has never run here: k3d is not installed on this machine.

### CR-3 — macOS / Docker Desktop documented as supported despite Linux host networking

Files changed:
- `testbed/bin/README.md`
- `testbed/environments.md`

Problem:
The docs named macOS and Docker Desktop as supported. Prometheus, Grafana and the log agent use `network_mode: host`, which behaves as needed only on Linux.

Fix:
- README "What you need" now has a paragraph: Linux is the tested platform; those three services use host networking; Docker Desktop (macOS) needs its host-networking feature enabled, and that setup is untested.
- environments.md section 8 now says "Linux (the tested platform), Docker Engine 27+", with the same note about host networking and Docker Desktop.
- The section 2 port table (which the unit tests parse) is unchanged.

Validation:
- Manual read of both files — Pass

### CR-5 — Unfiltered tar extraction on Python before 3.12

Files changed:
- `testbed/bin/testbed`
- `tests/test_testbed_harness.py`

Problem:
`filter="data"` was used only on Python 3.12 and later. On older interpreters `extractall` ran with no filter.

Fix:
- `checkout()` now uses `filter="data"` whenever `hasattr(tarfile, "data_filter")`, which also covers the 3.9.17, 3.10.12 and 3.11.4 backports.
- Otherwise it calls `extractall(dest, members=safe_members(tar, dest))`.
- The new `safe_members()` raises `Fail("unsafe entry in the demo repo archive: ...")` for:
  - absolute names;
  - `..` components;
  - names that normalize outside dest;
  - symlinks whose target is absolute or resolves outside dest;
  - hard links that are absolute or point outside dest;
  - any entry whose path goes through an earlier symlink of the archive (this closes the `d -> .` then `d/e -> ..` chain);
  - special files.
- New test class `SafeMembers` builds archives in memory. It checks that a normal archive passes (dir, file, symlinks inside, hard link) and that 8 kinds of escaping entries are rejected.

Validation:
- `python3 tests/test_testbed_harness.py` — Not run (Python execution denied)

### CR-6 — `git archive` failure ends in a traceback

Files changed:
- `testbed/bin/testbed`
- `tests/test_testbed_harness.py`

Problem:
`subprocess.run(..., check=True)` raised `CalledProcessError`, and `main()` does not catch it.

Fix:
`git archive` now runs with `check=False` and its stderr captured. On a non-zero exit, `checkout()` removes the partial `dest` and raises `Fail("git archive of <sha12> (<project>) failed: <git stderr>")`. New test `DemoRepo.test_failing_git_archive_is_a_clean_fail` uses an unknown 40-hex sha.

Validation:
- `python3 tests/test_testbed_harness.py` — Not run (Python execution denied)

### CR-7 — `status` docstring promises an exit code it never returns

Files changed:
- `testbed/bin/testbed`
- `testbed/bin/README.md`

Problem:
The docstring said status exits 0 only when every environment answers, but `status()` always returns 0.

Fix:
As the parent chose, the exit code stays 0 and the docs now match it. The docstring now reads "Print what runs (informational only); never changes anything; always exits 0." I added one line to the README `status` section with the same statement, because the README also says "Every command exits non-zero on failure". The existing `Status` test already asserts `tb.status() == 0`, so it needs no change.

Validation:
- Manual read — Pass

### CR-8 — e2e leftover check ignores `TESTBED_DOCKER`

Files changed:
- `tests/e2e_testbed.py`

Problem:
The final leftover checks called `docker` directly instead of the engine the harness used.

Fix:
The final `ps -a` and `volume ls` checks now use `os.environ.get("TESTBED_DOCKER", "docker")`. This is the same default as the harness's `docker()`. `os` was already imported.

Validation:
- `python3 tests/e2e_testbed.py` — Not run (Python execution denied)

## Not fixed

### TW-1 — Wrapper scripts are not executable

Status:
Blocked

Reason:
`chmod +x` on the six wrappers and on `testbed/bin/testbed` was refused by the permission system in this session (it needs approval). I did not run `git update-index --chmod=+x` either: it changes the index, and this helper must not stage files. The parent worker must run both:
- `chmod +x testbed/up testbed/down testbed/status testbed/deploy testbed/reset-dev testbed/load testbed/bin/testbed`
- `git update-index --chmod=+x` on the same seven paths

`core.fileMode` is `true` in this clone, so either command alone makes the mode change visible to git. Until this is done, `StaticFiles.test_wrappers_are_executable` keeps failing.

## Validation summary

Focused tests:
- `python3 tests/test_testbed_harness.py` — Not run: Python execution denied in this session. The new and changed tests were desk-checked against the code only.

Full test suite:
- `python3 tests/e2e_testbed.py` — Not run: Python execution denied

Lint/type-check/build:
- Not applicable (the project has no lint step for the harness). I checked by reading that `sys` is still used in `testbed/bin/testbed` (`main`) and that the new annotations work on Python 3.9 (`from __future__ import annotations`).

`.taskcheck`:
- Not run (Python execution denied). The harness tests are not part of `.taskcheck` per the task's recorded assumption.

Remaining unresolved findings:
1 (TW-1, blocked on a permission for `chmod` / an index change the parent must make)

## Final status

Some findings remain blocked.
