---
title: testbed: order-independent safe_members link check; README --wait note for Podman
status: in_progress
owner: dell26/agent-3
deps: [tb-harness]
touches: [testbed/bin,tests/test_testbed_harness.py]
prio: 2
lease_until: 2026-12-08T07:30:43Z
---
## Goal

Close the two P3 findings left open by the final tb-harness review (reviews/tb-harness/review.md, 2026-12-08).

## Acceptance criteria
- [ ] `safe_members()` fallback (Python without `tarfile.data_filter`) rejects link targets that pass
      through a symlink appearing later in the archive (e.g. `a -> b/..` then `b -> .`), e.g. by a
      second pass over all symlinks or a `realpath` check after extraction; `SafeMembers` test covers it.
- [ ] `testbed/bin/README.md` says (b) is started without `--wait` under Podman (the harness checks readiness itself).

## Notes

- Found by code-reviewer in tb-harness (new CR-1, CR-2, both P3).
