---
title: Phase verification checklist, run for phase 0b
status: in_progress
owner: dell26/agent-2
deps: [tb-harness,tb-repos]
touches: [testbed/VERIFY.md]
quality: exempt
quality_reason: checklist and verification run, no code
prio: 2
lease_until: 2026-12-08T07:24:06Z
---
## Goal

A written, repeatable check that a phase works on both projects (D10). Phase 0b is its first user.

## Acceptance criteria
- [ ] `testbed/VERIFY.md` has a section per phase with the steps and the expected result. Phase 0b:
      bring up both, deploy one version per environment, load traffic, see traces, metrics and logs
      of every environment in Grafana, switch on a fault on QA and see it in the metrics.
- [ ] Phase 0b checklist run on both projects, results recorded as evidence.

## Notes

- D10, D27.
- Design: `docs/next-level/boards/phase-0b-test-bed.md` and `docs/next-level/decisions.md` on branch `next-level`.
