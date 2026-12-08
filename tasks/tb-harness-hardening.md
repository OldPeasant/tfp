---
title: testbed: order-independent safe_members link check; README --wait note for Podman
status: done
owner: dell26/agent-3
deps: [tb-harness]
touches: [testbed/bin,tests/test_testbed_harness.py]
prio: 2
lease_until: 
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
- done by dell26/agent-3: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 266s on c2381dca9; criteria verified 2/2
