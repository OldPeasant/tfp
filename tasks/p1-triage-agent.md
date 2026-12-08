---
title: Triage agent
status: done
owner: dell26/agent-2
deps: [p1-inbox]
touches: [agents.py,templates/claude-agents/triage.md,tests/test_triage.py]
prio: 2
lease_until: 
releases: 1
difficulty: 3
extended: 
---
## Goal

An agent that reads the inbox and writes proposals. It never accepts anything itself.

## Acceptance criteria
- [x] `agents.py` can start a triage runner (one role, one prompt) that processes inbox items without
      a proposal, using the board, SPEC and recent history, and records a proposal per item.
  - verified (2026-12-08 11:03+0100 by dell26/agent-2): python3 -I tests/test_triage.py (Runner: agents.py triage --once --cmd <fake agent> against a local bare remote; 5 seeded items -> one session each, proposal stored per item, status stays inbox; clone reuse, leftovers discarded, timeout, SIGTERM) -> 27 tests OK. Runner: python agents.py triage [--once] [--interval] [--model], role prompt templates/claude-agents/triage.md (reads board, SPEC.md/ADRs, git log)
- [x] Items marked urgent (e.g. critical advisories) are triaged first.
  - verified (2026-12-08 11:03+0100 by dell26/agent-2): python3 -I tests/test_triage.py: Queue.test_urgent_first_then_most_seen_and_only_untriaged (tasks.py inbox --queue -> URGENT: item first, then most seen) and Runner.test_seeded_inbox_gets_one_proposal_per_item_urgent_first (first session = the URGENT critical advisory) -> OK
- [x] `accept`, `merge` and `close` refuse to run inside an agent session (`agents.py` marks its
      sessions with an environment variable). This is a guard against mistakes, not security:
      real enforcement comes with the sandbox (phase 2) and roles (phase 3).
  - verified (2026-12-08 11:03+0100 by dell26/agent-2): python3 -I tests/test_triage.py: HumanOnly/GuardEdges: accept, merge, close with TASK_AGENT_SESSION set -> REFUSED, item stays inbox; triage/inbox still allowed; agents.py run and triage set TASK_AGENT_SESSION -> OK
- [~] Evidence: a run over a seeded inbox of at least 5 items (a duplicate, a no-action item, a
      real bug) gives sensible proposals, recorded.
  - skipped (2026-12-08 10:54+0100 by dell26/agent-2): Needs a real Claude triage session over a seeded inbox; in this unattended session the permission system refused (no human to approve) running tasks.py/agents.py against a scratch board outside the test suite, and a nested claude run. Covered by tests/test_triage.py Runner (fake agent, 5 seeded items: duplicate->merge, no-action->close, real bug->accept, urgent->first) but that is not a real-model run. Human: seed 5 items with 'tasks.py propose', run 'python agents.py triage --once', check 'tasks.py inbox'.

## Notes

- D13.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
- release by dell26/agent-2: claimed by mistake (double claim), no work done (difficulty 2 -> 3)
- ASSUMPTION (2026-12-08 10:52+0100 by dell26/agent-2): Urgent = title starts with URGENT (scan.py's mark for critical advisories); triage order: urgent, then most occurrences, then id. No separate urgent field exists.
- ASSUMPTION (2026-12-08 10:52+0100 by dell26/agent-2): Triage runner is a foreground loop 'agents.py triage [--once] [--interval 600]' in its own clone <repo>-agents/triage, one session per item (default model sonnet), not part of 'start/status/stop'; run it under nohup/systemd for background use.
- ASSUMPTION (2026-12-08 10:52+0100 by dell26/agent-2): Agent-session marker is TASK_AGENT_SESSION (set by agents.py run and triage); also needed tasks.py changes (guard, inbox --queue) though touches only listed agents.py.
- ASSUMPTION (2026-12-08 10:54+0100 by dell26/agent-2): Criterion 4 (real-model triage run) not done here: permission prompts could not be approved unattended; the fake-agent run in tests/test_triage.py stands in until a human runs agents.py triage --once on a seeded inbox.
- ASSUMPTION (2026-12-08 10:56+0100 by dell26/agent-2): templates/claude-agents/triage.md is a runner role, not a task-session sub-agent: not installed into .claude/agents/ (test_board_docs excludes it via RUNNER_ROLES); a project may still copy it there to customise the runner's prompt.
- done by dell26/agent-2: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py tests/test_kinds.py tests/test_board_docs.py tests/test_model_picking.py tests/test_inbox.py tests/test_scan.py tests/test_priorities.py tests/test_triage.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 558s on 99068f34f; criteria verified 3/4, skipped #4
