# Code Review

Date: 2026-12-08

Task: tb-harness-hardening - testbed: order-independent safe_members link check; README --wait note for Podman

Scope: `git diff d0a4a92 03fc6b0` (committed changes only; untracked `.scratch/` not reviewed)

Requirements:
- tasks/tb-harness-hardening.md (acceptance criteria 1 and 2)
- reviews/tb-harness/review.md, final round CR-1 and CR-2 (background)
- AGENTS.md (evidence rules, quality workflow); docs/QUALITY.md is absent; SPEC.md and docs/ARCHITECTURE.md do not cover the testbed harness

Git range:
- Branch: main
- HEAD: 03fc6b056acd4a88ecc768c2b6946d91770cd6ae
- Base/start: d0a4a9292569d35c14c7ec45fe9ddfda8bee2887
- Commits reviewed: 2 (f5fc860 implementation, 03fc6b0 tests and test report)

Summary: 0 P0, 0 P1, 0 P2, 0 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

None.

## Verification performed

- Criterion 1 (`testbed/bin/testbed`, `safe_members()`): the set of symlinks is now built from all
  of `tar.getmembers()` before any member is checked. This makes `via_link()` and `through_link()`
  independent of archive order. With `a -> b/..` followed by `b -> .`, `a` is rejected because
  `b` is already a known link. Two new rules close related paths:
    - `below_link()` rejects an entry beneath a symlink that appears later in the archive;
    - the `repeated` rule rejects an entry at a symlink's own path, which covers duplicates and
      spellings such as `./d`, because the names are normalized.

  Hard links still use `through_link()` with equality, so a hard link to a symlink path stays
  rejected. I traced these cases by hand and found no accepted archive that leaves dest:
    - link chains, where each link's intermediate components are not links and its final
      component resolves inside by induction;
    - a leading `..` from a subdirectory;
    - a trailing `..`.

  The return value is still the full member list, in the same order as before.
- Tests (`tests/test_testbed_harness.py`, `SafeMembers`):
    - new reject cases for later symlinks;
    - an all-permutations rejection test with 10 cases;
    - an all-permutations acceptance test, which guards against over-rejecting normal repos;
    - a real extraction check using realpath.

  The existing `test_fallback_rejects_everything_the_data_filter_rejects` is unchanged, and no
  existing test was weakened. The only change to an existing helper is a directory mode of 0o755,
  which the extraction test needs.
- Criterion 2 (`testbed/bin/README.md:77-79`): the note matches the code. `compose_supports_wait()`
  (`testbed/bin/testbed:171-178`) returns False under Podman or without `--wait` support, and
  deploy then calls `wait_serving` (`:590-594`).
- Ran `python3 -I tests/test_testbed_harness.py SafeMembers -v`: 7 tests OK. Ran the full file
  `python3 -I tests/test_testbed_harness.py`: 89 tests OK, on Python 3.14.10.
- Note: Python 3.14 has `tarfile.data_filter`, so `checkout()` does not use the fallback path on
  this machine. The tests call `safe_members()` directly and extract with
  `filter="fully_trusted"`, so the fallback logic itself is exercised.

## Review conclusion

No material issues found.
