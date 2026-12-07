---
title: Create and seed the two demo repos
status: todo
owner:
deps: [tb-spec]
touches: [testbed/README.md]
quality: exempt
quality_reason: seeds other repos; TFP side is a README
prio: 2
---
## Goal

Both demo repos exist, are set up as TFP projects and have their first boards.

## Acceptance criteria
- [ ] Human prerequisite done (repos, agent tokens); otherwise hold with that note.
- [ ] Each repo is seeded with the setup files from `tb-spec`, its board (`tba-*` or `tbb-*`) and a
      passing `.taskcheck` on the empty skeleton.
- [ ] `testbed/README.md` in TFP links both repos and says how to run agents on them.

## Notes

- Repos: (a) https://gitlab.com/sonensei-group/tfp-testbed-k8s, (b) https://github.com/OldPeasant/tfp-testbed-compose (created empty 2026-12-07). Needs an agent token per repo from a human; until then hold this task.
- Design: `docs/next-level/boards/phase-0b-test-bed.md` and `docs/next-level/decisions.md` on branch `next-level`.
