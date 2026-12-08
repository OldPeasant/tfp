---
title: Testbed docs: commit the agents' rules as .claude/agent-settings.json, not settings.json
status: done
owner: dell26/agent-3
deps: [agent-settings-file]
touches: [testbed/README.md,testbed/project/README.md]
prio: 2
lease_until: 
---
## Goal

Since agent-settings-file, agents' permission rules live in `.claude/agent-settings.json` (SETUP.md A.5).
`testbed/README.md` (steps around line 33/39) and `testbed/project/README.md` (step 5) still tell a human to
commit them as `.claude/settings.json`, which would bind the human's own Claude session (the push deny) and
print agents.py's rename hint on every start.

## Acceptance criteria
- [x] Both files name `.claude/agent-settings.json` for the agents' rules (grep finds no `.claude/settings.json` left as the agents' file).
  - verified (2026-12-08 07:52+0100 by dell26/agent-3): grep -n 'settings.json' testbed/README.md testbed/project/README.md -> only hits name .claude/agent-settings.json as the agents' file; .claude/settings.json appears only in 'not .claude/settings.json' warnings

## Notes
- ASSUMPTION (2026-12-08 07:52+0100 by dell26/agent-3): Docs-only change (two README lines); treated as non-implementation task, so test-writer/code-reviewer helpers not run (no docs/QUALITY.md gate in this repo)
- done by dell26/agent-3: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 266s on 551f5aff0; criteria verified 1/1
