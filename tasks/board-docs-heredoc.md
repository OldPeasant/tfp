---
title: Board docs: taskedit --create via heredoc; Chores section points to step 7
status: in_progress
owner: dell26/agent-1
deps: []
touches: [AGENTS.md,README.md]
kind: chore
prio: 2
lease_until: 2026-12-08T08:45:00Z
---
## Goal

P3 findings of reviews/p1-board-docs/review.md (round 2): headless agents (acceptEdits) may not be allowed
to write /tmp/<id>.md, and the Chores section still says `new --chore`, which on a migrated board pushes an
empty claimable chore.

## Acceptance criteria
- [ ] AGENTS.md step 7 / README show `python dashboard/taskedit.py <id> --create <<'EOF' ... EOF` (no scratch file).
- [ ] AGENTS.md Chores section points to step 7 for migrated boards; tests/test_board_docs.py updated.
- [ ] Behaviour unchanged: the existing tests pass without changes to what they assert.
- [ ] A bug a new test reveals is filed as its own task (`tasks.py new`), not fixed here.

## Notes
