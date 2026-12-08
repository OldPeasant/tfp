---
title: Ranking across kinds
status: in_progress
owner: dell26/agent-1
deps: [p1-inbox]
touches: [tasks.py,tests/test_priorities.py]
prio: 2
lease_until: 2026-12-08T09:34:54Z
---
## Goal

What is offered next follows the kind first (D29), then today's ranking within a kind.

## Acceptance criteria
- [ ] `ranked()` orders by kind class first (decision 2 above), then by today's rules inside the
      class. Chore rules from `chore-tier` still apply.
- [ ] `incident` items are offered before anything else, also to a runner that is waiting on deps.
- [ ] `proposal` items are never offered for implementation.
- [ ] Tests cover each rule.

## Notes

- D29 ranking: `incident` > `bug` = `feature` > `investigation` = `infra` > `chore`; `proposal` never offered. Ordered after `p1-inbox` only to serialize changes to tasks.py.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
