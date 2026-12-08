---
title: Work item kinds
status: in_progress
owner: dell26/agent-1
deps: [chore-tier,p1-board-branch]
touches: [tasks.py,board.py,dashboard,templates/kinds,tests/test_kinds.py]
prio: 2
lease_until: 2026-12-08T07:37:17Z
---
## Goal

Every item has a `kind` that drives ranking, display and later gates.

## Acceptance criteria
- [ ] `kind:` front matter with the phase 1 kinds. `new --kind <k>`; `--chore` stays as an alias.
      Unknown kinds are refused, and a missing kind means `feature`.
- [ ] `list`, `status`, `BOARD.md` and the dashboard show the kind and can filter by it.
- [ ] Templates per kind (e.g. `investigation` requires a written finding with evidence, `incident`
      requires follow-up items) as starting criteria for `new`.

## Notes

- D29 (kinds, no `release` before phase 3; missing kind = `feature`). Builds on `kind: chore` from `chore-tier`.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
