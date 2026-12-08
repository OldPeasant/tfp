---
title: Living spec and ADRs
status: in_progress
owner: dell26/agent-1
deps: [p1-kinds]
touches: [templates/adr,templates/kinds/feature.md,templates/kinds/bug.md,templates/kinds/infra.md,AGENTS.md,SETUP.md]
quality: exempt
quality_reason: templates and documentation only
prio: 2
lease_until: 2026-12-08T08:05:59Z
---
## Goal

SPEC.md describes the product as it is now. Decisions are recorded as ADRs.

## Acceptance criteria
- [ ] Project templates get `docs/adr/` with an ADR template, and SPEC.md guidance ("describes the
      current product; change it in the task that changes the behaviour").
- [ ] `feature`, `bug` and `infra` templates get the standard criterion "SPEC.md / ADR updated, or
      not affected (say why)".
- [ ] `proposal` items produce an ADR draft. Accepting the proposal marks the ADR accepted.
- [ ] AGENTS.md: short section on the living spec and ADRs.

## Notes

- 02-domain-model 'Living spec'.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
