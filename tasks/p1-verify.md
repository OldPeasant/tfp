---
title: Phase 1 verified on the test bed
status: todo
owner:
deps: [p1-priorities,p1-triage-agent,p1-archive,p1-living-spec,p1-dep-scan,tb-verify]
touches: [testbed/VERIFY.md]
quality: exempt
quality_reason: verification run and checklist, no code
prio: 2
---
## Goal

D10: the phase works on both demo projects, not only on TFP's own board.

## Acceptance criteria
- [ ] `testbed/VERIFY.md` phase 1 section written: migrate the board, run agents, feed the inbox
      (scanner + manual), triage, accept, archive.
- [ ] Run on both demo repos, results recorded as evidence.

## Notes

- D10, D27: the features are used and verified only in the demo repos.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
