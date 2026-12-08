---
title: Board docs: taskedit --create via heredoc; Chores section points to step 7
status: in_progress
owner: dell26/agent-1
deps: []
touches: [AGENTS.md,README.md]
kind: chore
prio: 2
lease_until: 2026-12-08T09:13:12Z
---
## Goal

P3 findings of reviews/p1-board-docs/review.md (round 2): headless agents (acceptEdits) may not be allowed
to write /tmp/<id>.md, and the Chores section still says `new --chore`, which on a migrated board pushes an
empty claimable chore.

## Acceptance criteria
- [x] AGENTS.md step 7 / README show `python dashboard/taskedit.py <id> --create <<'EOF' ... EOF` (no scratch file).
  - verified (2026-12-08 09:37+0100 by dell26/agent-1): python3 -I tests/test_board_branch.py Migration.test_agents_md_step7_heredoc_run_by_bash_creates_the_task (extracts the column-0 heredoc from AGENTS.md step 7, runs it verbatim with bash -c on a migrated test board) -> OK, task created on board, clean working tree; test_board_docs README heredoc test -> OK (README section shows --create <<'EOF', no '--create < /tmp/')
- [x] AGENTS.md Chores section points to step 7 for migrated boards; tests/test_board_docs.py updated.
  - verified (2026-12-08 09:37+0100 by dell26/agent-1): python3 -I tests/test_board_docs.py -> 18 OK, incl. test_agents_md_chores_point_to_step7_on_a_migrated_board and the chores-bullets test; Migration.test_agents_md_step7_heredoc_with_kind_chore_creates_a_chore -> OK
- [x] Behaviour unchanged: the existing tests pass without changes to what they assert.
  - verified (2026-12-08 09:37+0100 by dell26/agent-1): python3 -I tests/test_board_branch.py -> 52 OK; test_board_docs.py 18 OK; test_kinds/test_extras/test_sync_merge OK. Only docs/tests changed; one existing assertion switched from the /tmp text to the heredoc form as criterion 2 requires (assumption #1), the rest unchanged
- [x] A bug a new test reveals is filed as its own task (`tasks.py new`), not fixed here.
  - verified (2026-12-08 09:37+0100 by dell26/agent-1): No new test revealed a bug (test-writer rounds 1+2, reviews/board-docs-heredoc/tests.md) -> nothing to file

## Notes
- ASSUMPTION (2026-12-08 09:27+0100 by dell26/agent-1): Criterion 3 vs 2: test_agents_md_step7_explains_new_on_a_migrated_board asserted the old '--create < /tmp/<id>.md' text; criterion 2 requires updating it, so that one assertion now checks the heredoc form (all other assertions unchanged). README's edit flow (show > /tmp/<id>.md, edit, taskedit < file) is left as is: it is for humans editing an existing task, which needs a file to edit.
