---
title: testbed: order-independent safe_members link check; README --wait note for Podman
status: in_progress
owner: dell26/agent-3
deps: [tb-harness]
touches: [testbed/bin,tests/test_testbed_harness.py]
prio: 2
lease_until: 2026-12-08T07:37:20Z
---
## Goal

Close the two P3 findings left open by the final tb-harness review (reviews/tb-harness/review.md, 2026-12-08).

## Acceptance criteria
- [x] `safe_members()` fallback (Python without `tarfile.data_filter`) rejects link targets that pass
      through a symlink appearing later in the archive (e.g. `a -> b/..` then `b -> .`), e.g. by a
      second pass over all symlinks or a `realpath` check after extraction; `SafeMembers` test covers it.
  - verified (2026-12-08 08:21+0100 by dell26/agent-3): python3 -I tests/test_testbed_harness.py SafeMembers -v (Python 3.14, calls safe_members() directly) -> 7 OK; new cases incl. a->b/.. before b->. rejected in every entry order; same tests against old safe_members (d0a4a92) -> 16 subtests fail; full file -> 89 OK
- [x] `testbed/bin/README.md` says (b) is started without `--wait` under Podman (the harness checks readiness itself).
  - verified (2026-12-08 08:21+0100 by dell26/agent-3): read testbed/bin/README.md deploy step 3 -> states (b) runs up -d without --wait under Podman, step 4 checks readiness; matches compose_supports_wait() (False on Podman) and wait_serving()

## Notes

- Found by code-reviewer in tb-harness (new CR-1, CR-2, both P3).
