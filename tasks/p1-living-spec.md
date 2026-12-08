---
title: Living spec and ADRs
status: done
owner: dell26/agent-1
deps: [p1-kinds]
touches: [templates/adr,templates/kinds/feature.md,templates/kinds/bug.md,templates/kinds/infra.md,AGENTS.md,SETUP.md]
quality: exempt
quality_reason: templates and documentation only
prio: 2
lease_until: 
---
## Goal

SPEC.md describes the product as it is now. Decisions are recorded as ADRs.

## Acceptance criteria
- [x] Project templates get `docs/adr/` with an ADR template, and SPEC.md guidance ("describes the
      current product; change it in the task that changes the behaviour").
  - verified (2026-12-08 08:47+0100 by dell26/agent-1): templates/adr/{0000-template.md,README.md} added (copied to docs/adr by README step 2 and SETUP.md C); SETUP.md C gives SPEC.md the header 'Describes the current product. Change it in the task that changes the behaviour'; python3 -I tests/test_kinds.py test_living_spec_criteria_and_adr_template checks template sections and statuses -> 25 tests OK
- [x] `feature`, `bug` and `infra` templates get the standard criterion "SPEC.md / ADR updated, or
      not affected (say why)".
  - verified (2026-12-08 08:48+0100 by dell26/agent-1): python3 -I tests/test_kinds.py (new test runs tasks.py new --kind feature/bug/infra in a temp repo and asserts the criterion 'SPEC.md / ADR updated (docs/adr/), or not affected (say why in Notes)' is in Acceptance criteria; chore/incident/investigation don't have it) -> 25 tests OK
- [x] `proposal` items produce an ADR draft. Accepting the proposal marks the ADR accepted.
  - verified (2026-12-08 08:48+0100 by dell26/agent-1): templates/kinds/proposal.md: criterion 1 = ADR draft docs/adr/NNNN-<title>.md with Status: proposed; criterion 3 = human accepts -> ADR Status: accepted/rejected + date/deciders; flow in templates/adr/README.md; tasks.py new --kind proposal in test asserts both -> 25 tests OK (manual accept step, see assumption)
- [x] AGENTS.md: short section on the living spec and ADRs.
  - verified (2026-12-08 08:48+0100 by dell26/agent-1): AGENTS.md '## Living spec and ADRs' section (7 lines) after Assumptions; asserted by tests/test_kinds.py -> OK

## Notes

- 02-domain-model 'Living spec'.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-08 08:47+0100 by dell26/agent-1): Accepting a proposal marks its ADR accepted by a documented manual step (the human sets Status: accepted in the commit recording the decision; proposal template criterion 3), not by tasks.py code: touches excludes tasks.py, phase 1 has no accept command for proposals yet (D16: a person runs it), and p1-inbox is changing tasks.py now.
- ASSUMPTION (2026-12-08 08:47+0100 by dell26/agent-1): SPEC.md guidance lives in SETUP.md phase C (header line for SPEC.md + copy templates/adr to docs/adr), templates/adr/README.md and AGENTS.md; no SPEC.md skeleton template. Also touched README (install step + table row, like p1-kinds did) and tests/test_kinds.py (one test), outside declared touches but small.
- done by dell26/agent-1: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py tests/test_kinds.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 311s on 79f001d42; criteria verified 4/4
