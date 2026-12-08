---
title: BOARD_EDIT hint: use /tmp file and taskedit --create wording
status: todo
owner: 
deps: []
touches: [tasks.py]
kind: chore
prio: 2
lease_until: 
hold: done blocked: tests/test_chores.py fails on extras+main merge (tasks.py fit_models KeyError 'difficulty', a task without difficulty reaching ranked()); unrelated to this chore (only BOARD_EDIT text ch
releases: 0
extended: 
---
## Goal

`BOARD_EDIT` in tasks.py (~line 807, printed in refusals on a migrated board) still tells people to write
`python tasks.py show <id> > t.md` into the working tree, which a later `git add -A` can commit. Make it
match AGENTS.md/README (p1-board-docs): a scratch file outside the repo, e.g. `/tmp/<id>.md`.

## Acceptance criteria
- [x] `BOARD_EDIT` uses `/tmp/<id>.md` instead of `t.md`; tests asserting the hint text updated if any.
  - verified (2026-12-08 10:07+0100 by dell26/agent-2): tasks.py:934 BOARD_EDIT now 'show <id> > /tmp/<id>.md ... taskedit.py <id> < /tmp/<id>.md'; new asserts in test_drop_hint_points_at_the_board_not_at_a_tasks_folder + new test for stray_tasks refusal; python3 -I tests/test_board_branch.py -> 51 OK
- [x] Behaviour unchanged: the existing tests pass without changes to what they assert.
  - verified (2026-12-08 10:07+0100 by dell26/agent-2): git diff 657d05a..HEAD tests/: only added assertions/test, none changed; python3 -m unittest of all 16 .taskcheck modules -> 370 tests OK
- [x] A bug a new test reveals is filed as its own task (`tasks.py new`), not fixed here.
  - verified (2026-12-08 10:07+0100 by dell26/agent-2): test-writer and code-reviewer found no bugs (reviews/board-edit-hint-tmp/tests.md, review.md); nothing to file

## Notes
- hold by dell26/agent-2: main no longer merges cleanly into extras (conflict in AGENTS.md). Chore itself is complete: all 3 criteria verified, review evidence committed; just rerun done after extras is fixed
- unhold by Peter Gürtler: extras fixed: main merged into extras (7a68d45, AGENTS.md conflict resolved: heredoc kept, difficulty: from main added). Rerun done.
- hold by dell26/agent-2: done blocked: tests/test_chores.py fails on extras+main merge (tasks.py fit_models KeyError 'difficulty', a task without difficulty reaching ranked()); unrelated to this chore (only BOARD_EDIT text changed). Fix extras, then rerun done.
