# Code Review

Date: 2026-12-08

Task: tb-harness - Local test bed harness (up/down/deploy/reset/load)

Scope: the final task code in `testbed/`, `tests/e2e_testbed.py` and `tests/test_testbed_harness.py` as it stands on HEAD of `main`. The parent asked for `git diff $(git merge-base HEAD origin/main)...HEAD -- testbed tests/e2e_testbed.py tests/test_testbed_harness.py`. In this session the Bash tool was denied, so no git command could run. I could not list the diff or run the unit tests. Instead, I read the files at HEAD in full with the file reader:
- `testbed/bin/testbed`
- `tests/test_testbed_harness.py`
- `testbed/bin/README.md`
- `tasks/tb-harness.md`
- the previous `reviews/tb-harness/review.md` and `reviews/tb-harness/fixes.md`

The focus is the fix commit d02e7c7 (CR-2, CR-3, CR-4 of the previous review) and the status of CR-1.

Requirements:
- tasks/tb-harness.md: acceptance criteria, notes and assumptions. The 2026-12-08 assumption limits verification to project (b) on Podman, and (a)/k3d moves to tb-harness-k3d.
- testbed/bin/README.md; testbed/environments.md section 6 (FAULT_* pass-through), as cited by the previous review
- AGENTS.md (evidence rules, quality gate)
- previous reports: reviews/tb-harness/review.md (2026-12-08, first round), reviews/tb-harness/fixes.md

Git range:
- Branch: main
- HEAD: 853e2734acca3904e16ac226061628078ed9f79c (read from .git/refs/heads/main; it is newer than the d02e7c7/47685cd the parent named, probably a test-writer commit)
- Base/start: merge-base with origin/main (could not be resolved without git)
- Commits reviewed: the task code at HEAD; I could not list the commits individually without git

Summary: 0 P0, 0 P1, 0 P2, 2 P3

## Status of the previous review's findings (2026-12-08, first round)

- CR-1 (P2, no unit tests for the Podman paths): resolved. `tests/test_testbed_harness.py` at HEAD has these tests:
    - `IsPodman`, which covers the shim detected through `docker version`, stderr, Docker Engine, daemon down, a missing binary or timeout, the timeout bound and caching;
    - `ComposeSupportsWait`, which checks there is no `--wait` under Podman and that deploy under Podman still runs `wait_serving`;
    - `RemoveComposeProject`, which covers a `deps` chain removed over several passes, the bounded retries and `down` clearing a chain, so the fake docker's `deps` emulation is now exercised;
    - `EnsureImages`, which checks `--tls-verify=false` only under Podman.
- CR-2 (P3, `up` passes shell `FAULT_*` to all envs): fixed. `up()` calls `deploy(project, env, version, faults={})` (`testbed/bin/testbed:821`). `testbed/deploy` still passes `faults=None` to `fault_overrides()` (`:921`, `:556`). Test: `Up.test_up_deploys_the_committed_settings_and_ignores_fault_variables_of_the_shell` (`tests/test_testbed_harness.py:1066`).
- CR-3 (P3, `down` reports success when the engine cannot be queried): fixed. `leftovers()` raises `Fail` on any failing listing (`testbed/bin/testbed:237-243`). The best-effort removal steps of `down()` still use `check=False`, and the final `leftovers()` is the gate. The tests use the fake docker with `engine_down` and a failing `volume ls` alone (`tests/test_testbed_harness.py:694-716`).
- CR-4 (P3, `safe_members()` fallback: a link target through an earlier symlink): fixed for the reported case. `via_link()` (`testbed/bin/testbed:456-464`) rejects targets whose intermediate components pass a link seen earlier in the archive, for both symlinks and hard links. Three cases were added (`tests/test_testbed_harness.py:247-251`). The order-dependent variant is still open; see CR-1 below.

Also checked and found OK:
- `up()` still deploys each env independently and reports failures. `reset_dev()` deploys with `faults={}` and strips inherited `FAULT_*` from the seed run.
- `leftovers()` still gives an accurate result through the k3d listing (`check=False`). The finding covered only the engine listings, and a missing `k3d` binary is handled by `have("k3d")`.
- The tests for the fixes assert behaviour (the Fail message, the absent success line, the `faults` kwarg), and none of the existing tests was weakened. I compared them with the test list in the previous review and the fix report.

Not verified by me (Bash denied):
- I did not run `python3 tests/test_testbed_harness.py`. The fix report claims 83 tests OK, and I could not confirm that.
- `tasks/tb-harness.md` still holds only agent-3's 2026-12-07 `--skip` records ("Harness never executed", "python blocked"). This is not a code finding, because the parent is running `tests/e2e_testbed.py` now. Before `done`, criteria 1-4 must be re-recorded with the (b)/Podman run commands and results. The (a)/k3d part must stay skipped with a pointer to tb-harness-k3d.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | The `safe_members()` fallback still accepts a link target that passes through a symlink defined later in the archive**
    - File: `testbed/bin/testbed:456-476`
    - Category: Security
    - Problem: `via_link()` checks the intermediate components of a link target only against `links`, the symlinks seen *so far*. The check is therefore order-dependent. Take an archive with `a -> b/..` followed by `b -> .`:
        - `a` passes: `b` is not yet in `links`, and lexically `normpath(root/b/..)` is root;
        - `b` passes: its target is root.

      `tarfile` creates the dangling symlink `a` first, and `b` after it. On disk, `a` then resolves through `b` (= root) to `root/..`, which is outside dest. `git archive` emits entries in tree order, which is sorted by name, so a demo repo author can choose this order through the names alone. The fix covers only the reported order (`d -> .` before `e -> d/..`). Writes through `a` are still rejected, but the extracted tree can contain a link pointing outside dest. The docstring says such links are rejected.
    - Why it matters: this is defence in depth against a malicious demo repo, and it applies only on Python versions without `tarfile.data_filter` (older than 3.9.17, 3.10.12 and 3.11.4). That is why it is low priority. The same class of bypass as the previous CR-4 remains open.
    - Suggested fix: make the check order-independent. One way is to collect all symlink names first, then check every link target against the complete set in a second pass. Another is to resolve each extracted link with `os.path.realpath` after `extractall` and fail if it lies outside dest. Add the case `[("a", "sym", "b/.."), ("b", "sym", ".")]` to `SafeMembers.test_entries_escaping_dest_are_rejected`.

- [ ] **CR-2 | The README shows `up -d --wait` for (b), but the harness drops `--wait` under Podman, the tested setup**
    - File: `testbed/bin/README.md:76`, compared with `testbed/bin/testbed:583-584` and `:170-177`
    - Category: Quality
    - Problem: deploy step 3 (b) documents `... up -d --wait` without a condition. The harness adds `--wait` only when `compose_supports_wait()` is True, which is never the case under Podman. The README says Podman is how the harness was tested (`:31-32`). Readiness then comes only from step 4 (`wait_serving`).
    - Why it matters: someone reproducing a deploy by hand from the README on Podman would run the command that hangs on the one-shot `migrate`/`seed` services. That hang is the reason the harness avoids `--wait`.
    - Suggested fix: write `up -d [--wait]` and add a note: "`--wait` only with Docker Compose v2; podman-compose hangs on exited one-shot services, so step 4 does the waiting".

## Review conclusion

No material issues found.

All findings of the previous round are resolved in the code and covered by tests. The two remaining items are low-priority hardening and documentation. Two things are still the parent's job before `done`:
- confirm the unit suite passes (I could not run it in this session);
- replace the stale 2026-12-07 verify skips in `tasks/tb-harness.md` with the (b)/Podman evidence.
