# Test Report

Date: 2026-12-08

Task: tb-harness-hardening - testbed: order-independent safe_members link check; README --wait note for Podman

Scope: base d0a4a9292569d35c14c7ec45fe9ddfda8bee2887 (claim commit) .. f5fc86095ad85f37d753bf1007f687d865a09f72 (task commit, HEAD), branch main. Task-owned commit: f5fc860 (supplied by the parent worker, matches the claim commit d0a4a92 and the task's `touches`). Production files changed: `testbed/bin/testbed` (`safe_members()`), `testbed/bin/README.md` (documentation). Test files changed: `tests/test_testbed_harness.py`. Uncommitted at measurement time: only the test-writer's additions to `tests/test_testbed_harness.py` (plus this report).

Requirements:
- tasks/tb-harness-hardening.md acceptance criteria 1 and 2
- reviews/tb-harness/review.md findings CR-1, CR-2 (referenced by the task)
- No SPEC.md / docs/ARCHITECTURE.md / docs/QUALITY.md requirements specific to this change

## Test files changed

- `tests/test_testbed_harness.py`

## Tests added or updated

Count: 3 added, 1 test helper updated

- `SafeMembers.test_rejection_does_not_depend_on_entry_order` - every permutation of 10 unsafe archives is rejected (later symlink in a link target, nested, hardlink, file through a link, write through a link, file/directory at a symlink's path, symlink listed twice, symlink listed twice as `d` and `./d`, `./d/x` through link `d`).
- `SafeMembers.test_ordinary_archives_pass_in_any_order` - every permutation of 6 ordinary archives (link before its target directory, link to a link, `..` through a real directory, sibling via `..`, hardlink next to a symlink, a directory listed twice) is accepted, and the returned members are the archive's members in archive order.
- `SafeMembers.test_accepted_members_extract_inside_dest` - an archive whose symlink precedes its target directory is extracted the way `checkout()` does in the fallback (`extractall(members=safe_members(...))`); every path resolves inside dest and link/hardlink content is readable.
- Helper `SafeMembers.tar`: directory entries now get mode 0o755 (default TarInfo mode 0o644 made extracted directories untraversable; `safe_members` ignores modes, so existing tests are unaffected).

The existing cases added by the implementation (`test_entries_escaping_dest_are_rejected` later-link cases) were kept unchanged. The data_filter comparison test was not extended with later-link cases: probing Python 3.14's `extractall(filter="data")` showed it *accepts* `a -> b/..` before `b -> .`, the nested/hardlink later-link cases, a file through a later link and duplicate symlink entries (it checks against the disk state at extraction time), so the one-directional "fallback rejects whatever data_filter rejects" assertion would be vacuous for them.

Regression check: the new and the implementation's later-link tests were run against the pre-task `safe_members` (`git show d0a4a92:testbed/bin/testbed`, loaded by a scratch runner): 16 subtests fail there (later-symlink cases and reordered cases), all pass on f5fc860.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: fallback rejects link targets through a symlink appearing later in the archive; SafeMembers covers it | `test_entries_escaping_dest_are_rejected` (later-link cases), `test_rejection_does_not_depend_on_entry_order` | `python3 -I tests/test_testbed_harness.py SafeMembers -v` | Pass (7 tests) |
| AC1 (no over-rejection): ordinary repos still accepted regardless of order | `test_ordinary_archives_pass_in_any_order`, `test_safe_link_targets_next_to_symlinks_are_still_accepted`, `test_a_normal_archive_passes`, `test_accepted_members_extract_inside_dest` | `python3 -I tests/test_testbed_harness.py SafeMembers -v` | Pass |
| AC1 (new rule): an entry repeated at a symlink's path is rejected | `test_rejection_does_not_depend_on_entry_order` (entry/directory at a symlink's path, symlink listed twice, `./d` spelling) | `python3 -I tests/test_testbed_harness.py SafeMembers -v` | Pass |
| AC1: fallback never laxer than `filter="data"` | `test_fallback_rejects_everything_the_data_filter_rejects` (unchanged) | `python3 -I tests/test_testbed_harness.py SafeMembers -v` | Pass |
| AC2: README says (b) is started without `--wait` under Podman | Documentation; read `testbed/bin/README.md` step 3 and checked it against `compose_supports_wait()` (returns False under Podman), already covered by existing tests (`compose_supports_wait` with `is_podman` True -> False) | `python3 -I tests/test_testbed_harness.py` | Pass (behavior); README text: not testable beyond review |

## Focused test execution

Command:

`python3 -I tests/test_testbed_harness.py SafeMembers -v`

Result:

Pass (Ran 7 tests, OK)

## Full test execution

Command:

`python3 -I tests/test_testbed_harness.py`

Result:

Pass (Ran 89 tests in 10.8s, OK)

## .taskcheck

Result:

Not run: executing `.taskcheck` required an approval the test-writer sandbox did not grant. Note that `.taskcheck` does not run `tests/test_testbed_harness.py` at all, so it would not exercise this task's tests; the parent worker runs it before `done`.

## Bugs found

None in the task scope.

Observation (pre-existing CR-4 behavior, not introduced by this task, fallback path only, no fix required for the acceptance criteria): `safe_members` rejects any symlink whose target passes through *any* symlink component, even a safe one, e.g. `d -> src` plus `e -> d/x` raises `unsafe entry ... 'e'` although `e` resolves inside dest. This is stricter than `filter="data"` (allowed by the "may be stricter, never laxer" contract), but a demo repo with such a link would fail to check out on Pythons without `tarfile.data_filter`. Parent may file a chore if relevant.

## Coverage

Status: partial - function-level line coverage of `safe_members` measured with the stdlib `trace` module; the project's coverage tooling (`coverage`) is not installed, so whole-file statement/branch/function coverage is unavailable.

Metric: line hits of `safe_members()` (`testbed/bin/testbed` lines 443-492), the only executable code changed by the task. Whole-file coverage of task-changed production files: not measured (no coverage provider installed; nothing installed per role rules).
Changed-line coverage: every executable changed line (454-457, 462-463, 475, 477-480, 492) has a nonzero hit count in the trace run; derived from `trace` per-line counts, not a provider-native changed-line report.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: tb-harness-hardening; base d0a4a9292569d35c14c7ec45fe9ddfda8bee2887; HEAD f5fc86095ad85f37d753bf1007f687d865a09f72; task commit f5fc860 supplied by the parent and matching the task's `touches`.
- Source/test snapshot identifier (including uncommitted inputs): sha256 `testbed/bin/testbed` 2a2ca68d98d99ee79c559da5e977695ece6d01cae0e99041b198df8ddeb3778a (committed, = f5fc860); sha256 `tests/test_testbed_harness.py` 5bf2f29ee4be4141e85ab6325535dc9adb778342b71887d1004e96bcbd50c06d (uncommitted, includes the new tests).
- Exact included files; renamed/deleted/excluded files and reasons: included `testbed/bin/testbed` (function `safe_members` only); excluded `testbed/bin/README.md` (documentation), `tests/test_testbed_harness.py` (test). No renames or deletions.
- Provider/version, command, working directory, and test selection: Python 3.14.10 stdlib `trace`; `python3 -I -m trace --count --missing --coverdir .scratch/tw-probe/trace --ignore-dir=/usr/lib64 .scratch/tw-probe/regress.py tests/test_testbed_harness.py testbed/bin/testbed` from the repo root; the scratch runner loads the test module and runs only `SafeMembers` against `testbed/bin/testbed`.
- Run start/completion time and exit status: 2026-12-08 08:13 local; exit 0, Ran 7 tests OK.
- Generated report paths and report hashes/run identifier: `.scratch/tw-probe/trace/testbed.bin.cover` (untracked scratch), sha256 e6a084d7cc5258d29e983d7ab16d483b9806f4e9deb044259b5a4e0ca659fa00; fresh, empty coverdir created for this run.
- Evidence outputs are fresh and inputs stayed unchanged: yes; source hashes taken right after the run, no edits since.
- Final run after latest test additions and production fixes: yes (no production fixes were made).

Values below use covered/total (percentage); unsupported metrics are N/A.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `testbed/bin/testbed` (`safe_members` only) | N/A (no provider) | N/A (no provider) | 5/5 (100%): `safe_members`, `inside`, `through_link`, `below_link`, `via_link` | 36/36 (100%) by `trace` line counts |

Whole-file numbers for `testbed/bin/testbed` are not reported: the rest of the file is outside the task and was not measured in this run.

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `testbed/bin/testbed:438` (`extractall(members=safe_members(...))` in `checkout`) | The fallback is only taken on Pythons without `tarfile.data_filter`; 3.14 here has it | Pre-existing line, not changed by the task; the same call shape is exercised directly by `test_accepted_members_extract_inside_dest` |
| Branch coverage of `safe_members` | Short-circuit conditions | Not measurable without `coverage`; each rejection clause is reached by a dedicated case (absolute, `..`, outside, below link, repeated link path, symlink/hardlink target checks, special file) |

## Unable to test

- AC2 is documentation; it was checked by reading and its claim is consistent with `compose_supports_wait()` and its existing tests. No follow-up needed.
- Branch/statement coverage: `coverage` is not installed. Follow-up only if the project wants provider-native numbers.
- `.taskcheck`: not run here (sandbox approval); parent should run it.

## Summary

Tests added and all validation passed. No production defects found in the task scope; one pre-existing strictness observation (safe link through a symlink rejected by the fallback) is noted for the parent.
