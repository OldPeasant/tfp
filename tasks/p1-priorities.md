---
title: Ranking across kinds
status: done
owner: dell26/agent-1
deps: [p1-inbox]
touches: [tasks.py,tests/test_priorities.py]
prio: 2
lease_until: 
---
## Goal

What is offered next follows the kind first (D29), then today's ranking within a kind.

## Acceptance criteria
- [x] `ranked()` orders by kind class first (decision 2 above), then by today's rules inside the
      class. Chore rules from `chore-tier` still apply.
  - verified (2026-12-08 10:59+0100 by dell26/agent-1): python3 -I tests/test_priorities.py (test_kind_classes, test_class_beats_unblocks_and_prio, test_bug_and_feature_share_a_class_ranked_by_todays_rules, test_investigation_and_infra_share_a_class, test_cli_next_follows_the_kind_classes, test_hardest_first_stays_inside_the_kind_class, chore tests) + tests/test_chores.py, test_model_picking.py -> Ran 28 OK, 18 OK, 77 OK
- [x] `incident` items are offered before anything else, also to a runner that is waiting on deps.
  - verified (2026-12-08 10:59+0100 by dell26/agent-1): python3 -I tests/test_priorities.py (test_incident_ranks_first_*, test_incident_offered_to_a_runner_waiting_on_deps, test_incident_not_left_to_weaker_models, test_incident_never_reserved_for_fable_agents, test_incident_stays_first_when_crowded_or_given_up, test_incident_does_not_stop_the_easier_fallback) -> 28 tests OK
- [x] `proposal` items are never offered for implementation.
  - verified (2026-12-08 10:59+0100 by dell26/agent-1): python3 -I tests/test_priorities.py (test_proposal_never_ranked, test_proposal_never_offered_or_claimed, test_proposal_is_not_required_ready_work) + tests/test_chore_runner.py (OnlyProposalLeft, OnlyForceClaimedProposalLeft) -> 28 OK, 46 OK
- [x] Tests cover each rule.
  - verified (2026-12-08 10:59+0100 by dell26/agent-1): tests/test_priorities.py covers every rule (28 tests), added to .taskcheck; sh .taskcheck after rebase on latest main -> pass

## Notes

- D29 ranking: `incident` > `bug` = `feature` > `investigation` = `infra` > `chore`; `proposal` never offered. Ordered after `p1-inbox` only to serialize changes to tasks.py.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-08 10:17+0100 by dell26/agent-1): 'Offered to a runner that is waiting on deps' read as: the runner's wait loop re-polls ranked() every 30s, so a ready incident is offered there at once, and an incident is exempt from the model filters that would make a runner wait (easy-task hiding, difficulty-4 reservation); only 'too hard for the models' still hides it. Incidents with unfinished deps are NOT made ready (deps still gate).
- ASSUMPTION (2026-12-08 10:17+0100 by dell26/agent-1): Proposals: never in next/ranked/claim-without-id, plain 'claim <id>' refused; 'claim <id> --force' is allowed so a human can hand a proposal to an agent to draft its ADR (templates/kinds/proposal.md expects an agent-drafted ADR). Proposals also don't count as required ready work, so they don't block chores.
- ASSUMPTION (2026-12-08 10:17+0100 by dell26/agent-1): offered(): an incident stays first even when it is crowded (same files as in-progress work) or in TASK_AVOID; for other kinds the existing crowded/avoid reordering still moves tasks to the end across classes, as before.
- ASSUMPTION (2026-12-08 10:17+0100 by dell26/agent-1): agents.py still counts an open proposal as required work (required_open), so a runner may wait/exit 'blocked' when only proposals remain; left unchanged (agents.py outside touches).
- ASSUMPTION (2026-12-08 10:36+0100 by dell26/agent-1): agents.py (outside touches) changed: proposals no longer count as required work in the runner (CR-1, a regression of not offering them); a runner whose only open work is a proposal (todo or force-claimed by a human) exits as all done instead of reporting blocked.
- done by dell26/agent-1: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py tests/test_kinds.py tests/test_board_docs.py tests/test_model_picking.py tests/test_inbox.py tests/test_scan.py tests/test_priorities.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 542s on 1751b72f2; criteria verified 4/4
