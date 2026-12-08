---
title: Board docs: taskedit --create via heredoc; Chores section points to step 7
status: in_progress
owner: dell26/agent-1
deps: []
touches: [AGENTS.md,README.md]
kind: chore
prio: 2
lease_until: 2026-12-08T08:48:03Z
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
- ASSUMPTION (2026-12-08 09:27+0100 by dell26/agent-1): Criterion 3 vs 2: test_agents_md_step7_explains_new_on_a_migrated_board asserted the old '--create < /tmp/<id>.md' text; criterion 2 requires updating it, so that one assertion now checks the heredoc form (all other assertions unchanged). README's edit flow (show > /tmp/<id>.md, edit, taskedit < file) is left as is: it is for humans editing an existing task, which needs a file to edit.
