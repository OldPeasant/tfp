---
title: BOARD_EDIT hint: use /tmp file and taskedit --create wording
status: in_progress
owner: dell26/agent-2
deps: []
touches: [tasks.py]
kind: chore
prio: 2
lease_until: 2026-12-08T09:18:39Z
---
## Goal

`BOARD_EDIT` in tasks.py (~line 807, printed in refusals on a migrated board) still tells people to write
`python tasks.py show <id> > t.md` into the working tree, which a later `git add -A` can commit. Make it
match AGENTS.md/README (p1-board-docs): a scratch file outside the repo, e.g. `/tmp/<id>.md`.

## Acceptance criteria
- [ ] `BOARD_EDIT` uses `/tmp/<id>.md` instead of `t.md`; tests asserting the hint text updated if any.
- [ ] Behaviour unchanged: the existing tests pass without changes to what they assert.
- [ ] A bug a new test reveals is filed as its own task (`tasks.py new`), not fixed here.

## Notes
