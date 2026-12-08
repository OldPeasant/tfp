# Code Review

Date: 2026-12-08

Task: tb-harness - Local test bed harness (up/down/deploy/reset/load)

Scope: `git diff origin/main...HEAD -- testbed tests/e2e_testbed.py tests/test_testbed_harness.py`. These are the committed task changes. During the review the branch was rebased onto the new main, so the task commits now have these hashes: de2f663, 2619ecc, cbf6c28, 28d8305, 71e32e3, b08056a (before the rebase: 6cf92a4, 5a44b4f, f085942, 374e9d3, c3f84ef, e46ff96). The working tree has an uncommitted change to `tests/test_testbed_harness.py`, probably from the test-writer running at the same time. That change is not reviewed.

Requirements:
- tasks/tb-harness.md: acceptance criteria, notes and recorded assumptions (including the 2026-12-08 assumption that only (b) is verified, on Podman, and that (a) is moved to tb-harness-k3d)
- testbed/environments.md (sections 2-8), testbed/SPEC.md, testbed/bin/README.md
- AGENTS.md (evidence rules; the task changes only testbed/ and its tests, never the toolset)
- previous reports: reviews/tb-harness/review.md (2026-12-07), reviews/tb-harness/fixes.md

Git range:
- Branch: main
- HEAD: 60ba145549315521d2e7caa6122eabb59e79fb58
- Base/start: 2bcde3156a1b6de7e2a89a17e502bbc6e4f58417 (merge-base with origin/main)
- Commits reviewed: 6 code commits (plus report/task-only commits eae04fb, 204c0aa, 60ba145)

Summary: 0 P0, 0 P1, 1 P2, 3 P3

## Status of the previous review's findings (2026-12-07)

I checked each one against the current code:
- CR-1 (`up b` drops the k3d gateway ports): fixed. `up()` now calls `obs_up(with_k3d="a" in projects or cluster_exists())` (`testbed/bin/testbed:784`). Covered by `Ports.test_up_b_keeps_the_k3d_gateway_ports_while_the_cluster_exists`.
- CR-2 (k3d API on 0.0.0.0): fixed. The code passes `--api-port 127.0.0.1:6550` (`:41`, `:356`), the test asserts it, and the README lists port 6550.
- CR-3 (macOS/Docker Desktop claim): fixed in the docs. README "What you need" and environments.md section 8 now say Linux is the tested platform and Docker Desktop is untested.
- CR-4 ((a) never executed): it remains an evidence matter. The 2026-12-08 assumption now records it, and the follow-up task `tasks/tb-harness-k3d.md` covers it. Note: the verify records in `tasks/tb-harness.md` are still agent-3's 2026-12-07 skips ("Harness never executed"). The parent has to re-record criteria 1-4 with the (b)/Podman runs, and keep (a) marked as skipped.
- CR-5 (unfiltered tar extraction): fixed. The code uses `filter="data"` whenever `tarfile.data_filter` exists, with the `safe_members()` fallback otherwise. A small residual gap in the fallback is CR-4 below.
- CR-6 (`git archive` traceback): fixed (`:416-421`). Covered by `DemoRepo.test_failing_git_archive_is_a_clean_fail`.
- CR-7 (`status` docstring): fixed. Docstring and README now say "always exits 0".
- CR-8 (e2e ignores `TESTBED_DOCKER`): fixed (`tests/e2e_testbed.py:297-300`).
- TW-1 (wrappers not executable): fixed. `git ls-files -s` shows mode 100755 for the six wrappers and for `testbed/bin/testbed`.

Also checked and found OK:
- toolset constraint: the task commits change nothing outside `testbed/`, the two test files, `reviews/tb-harness/` and `tasks/`. The non-testbed files in the range (agents.py, .taskcheck, ...) come from the other task agent-settings-file.
- `python3 tests/test_testbed_harness.py` on HEAD: 46 tests OK.
- the Podman fixes of the last three commits are correct as written:
    - `is_podman()` also checks `docker version`;
    - no `--wait` under Podman, which is safe because `wait_serving` checks readiness itself;
    - `remove_compose_project` removes containers in up to 5 passes, and `leftovers()` still catches anything that survives.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | The Podman-specific behaviour added in the last three commits has no unit test**
    - File: `testbed/bin/testbed:153-177` (`is_podman`, `compose_supports_wait`), `:499` (`--tls-verify=false`), `:256-262` (multi-pass `rm`); `tests/test_testbed_harness.py:574-587` (as committed at HEAD)
    - Category: Tests
    - Problem: the committed unit tests never exercise these paths:
        - `is_podman()`: Podman detected through `docker version` when `docker --version` does not name it;
        - `compose_supports_wait()` returning False under Podman (the only test mocks it to True, `:296`);
        - the `--tls-verify=false` push;
        - the retry loop in `remove_compose_project`.

      The fake docker emulates Podman's refusal to remove a container that another container depends on ("deps"). But no fixture container sets `deps` (`git show HEAD:tests/test_testbed_harness.py | grep deps` finds only the emulation), so that emulation is dead code. These were exactly the defects the e2e run found, and `tests/e2e_testbed.py` is not part of `.taskcheck`.
    - Why it matters: a later change can bring back the `up --wait` hang, the push TLS failure or a failing `down` on Podman, and no fast test catches it.
    - Suggested fix:
        - give two fixture containers a `deps` relation and assert that `down()` still clears them;
        - mock `subprocess.run` so `--version` prints "Docker version" and `version` prints "Podman Engine", then assert `is_podman()` is True;
        - assert that `compose_supports_wait()` is False under Podman, and that the push command contains `--tls-verify=false` only under Podman.

      The uncommitted edit to the test file may already do part of this; it was not reviewed.

## P3 Low

- [ ] **CR-2 | `testbed up` passes `FAULT_*` from the shell to all six environments, PROD included**
    - File: `testbed/bin/testbed:799` (`deploy(project, env, version)` with `faults=None`, which leads to `fault_overrides()` at `:535`)
    - Category: Correctness
    - Problem: environments.md section 6 scopes the pass-through to `testbed/deploy`, for one experiment on one environment ("`FAULT_ERROR_RATE=0.2 testbed/deploy a qa ...`"). `up` calls `deploy()` without `faults`, so a `FAULT_*` variable left exported in the shell after an experiment switches the fault on in DEV, QA and PROD of every project that `up` deploys.
    - Why it matters: later phases verify against PROD signals. A silently faulty PROD after a routine `up` produces misleading results.
    - Suggested fix: have `up` deploy with `faults={}` (the committed settings files), or warn when `FAULT_*` is set. Add a unit test.

- [ ] **CR-3 | `down` reports "nothing left" when the container engine cannot be queried**
    - File: `testbed/bin/testbed:231-248` (`leftovers()`), `:833-836`
    - Category: Correctness
    - Problem: `leftovers()` runs `ps -a`, `volume ls` and `network ls` with `check=False`, and it treats empty output as "nothing found". If the engine is installed but does not answer (Docker daemon stopped, Podman socket or service failing), every listing fails. `remove_compose_project` also ignores its failures. `down` then prints "down: no test bed containers, clusters, volumes or networks left" and exits 0, although nothing was checked or removed.
    - Why it matters: acceptance criterion 4 ("`down` leaves no containers, clusters or volumes behind") depends on this check. A false success hides leftover volumes, which then break the next `up` or `reset-dev` baseline.
    - Suggested fix: in `leftovers()`, run the listing commands with `check=True`, or raise `Fail` on a non-zero exit, so an unreachable engine fails `down` with a message.

- [ ] **CR-4 | The `safe_members()` fallback accepts a symlink whose target goes outside dest through an earlier symlink**
    - File: `testbed/bin/testbed:452-455`
    - Category: Security
    - Problem: a symlink target is checked only lexically (`normpath(root/dir/linkname)`), and `through_link()` is applied to member names but not to symlink targets. Take an archive with `d -> .` and then `e -> d/..`:
        - `d` passes, because its target is root;
        - `e` passes, because `normpath(root/d/..)` is root;
        - on disk, `e` resolves to `root/..`, which is outside dest.

      This was desk-checked; it could not be executed here. Writes through `e` are still rejected, so the archive cannot write outside dest. But the extracted tree can then contain links pointing outside it, for example a `deploy` link that compose or the build then reads. The docstring says links pointing outside dest are rejected.
    - Why it matters: this is the fallback only, used on Python versions older than 3.9.17, 3.10.12 or 3.11.4. It is defence in depth against a malicious demo repo, so the severity is low.
    - Suggested fix: also reject a symlink or hard-link target that passes through an already-seen link (`through_link(normpath(join(dirname(norm), linkname)))`). Alternatively, resolve the target with `os.path.realpath` after extraction and fail if it lies outside dest. Add the `d -> .`, `e -> d/..` case to `SafeMembers`.

## Review conclusion

Material issues found; fix before completing the task.

There is no P0 or P1. All findings of the previous review are fixed in the code. The remaining items are a P2 test gap for the Podman fixes and three low-priority correctness and hardening issues. Before running `done`, the parent must also replace the stale 2026-12-07 verify skips in `tasks/tb-harness.md` with the evidence of the (b)/Podman runs, and keep (a) skipped with a pointer to tb-harness-k3d.
