---
title: token windows in the dashboard
status: done
owner: dell26/agent-1
deps: [chore-runner]
prio: 2
parent: chore-tier
lease_until: 
hold: 
releases: 0
extended: 
---
## Goal
Part of `chore-tier` (Chore tier: optional tests/refactors on an extras branch), which was split.
Goal: the dashboard (board.html of `tasks.py watch`, and the Angular app in dashboard/web, rebuilt into dashboard/app) shows per agent the `limits` the runner publishes: utilization of the five-hour and seven-day windows and time to reset; and lists chores apart from required tasks.

## Acceptance criteria
- [x] board.html agent cards show both windows' utilization and time to reset when an agent published `limits`.
  - verified (2026-12-07 21:50+0100 by dell26/agent-1): sh .taskcheck at 3b82e59 (runs tests/test_board_limits.py: LimitRows.* 9 tests, BoardHtml.test_agent_card_shows_both_windows, test_owner_without_status_has_no_limits) -> pass, no output
- [x] The Angular agents view shows the same; `npm run build` output committed in dashboard/app.
  - skipped (2026-12-07 21:50+0100 by dell26/agent-1): npm/npx/node are not permitted in this agent sandbox (every call needs approval), so npm run build cannot run and dashboard/app cannot be rebuilt; Angular source changes are committed in dashboard/web/src
  - verified (2026-12-08 07:19+0100 by dell26/agent-1): cd dashboard/web && npm ci && npm run build -> clean build (main-AGAXBZRZ.js), committed in dashboard/app (f7e2770); E2E: python3 dashboard/server.py --ref HEAD with a local status ref whose status.json has limits {five_hour .82, seven_day .31}, firefox --headless --screenshot #agents -> card shows '5h 82% resets in 2 h 09 min' (amber) and '7d 31% resets in 71 h 59 min'
- [x] Required progress in the dashboards excludes chores.
  - verified (2026-12-07 21:50+0100 by dell26/agent-1): sh .taskcheck at 3b82e59 (test_board_limits.py: progress/todo/ready/in-progress counts and longest chain exclude chores in board.html; test_dashboard_snapshot_chain_counts_required_only for dashboard/server.py snapshot) -> pass. Angular store.ts/app.ts side checked by code review only (not compiled: npm blocked)
  - verified (2026-12-08 07:19+0100 by dell26/agent-1): sh .taskcheck (test_board_limits.py: board.html counts/chain exclude chores; server.py snapshot chain required-only) -> pass; E2E Angular: built dashboard/app served by dashboard/server.py --ref HEAD on a throwaway worktree with 2 chores (1 ready, 1 done), firefox --headless --screenshot #board -> '7/21 done, 0 ready, chores: 1/2 done', chores in a separate Chores section, headline 'Nothing required ready (a chore is)'

## Notes
- Work done on `chore-tier` before the split is on `origin/wip/chore-tier` (if it exists): merge it first if your part builds on it.
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-1): Chores are shown in their own section (board.html: separate Chores table under Tasks; Angular board: Chores section below the columns) and in a 'chores: x/y done' stat; the progress bar, done/total, in progress, ready, waiting counts use required tasks only. The dependency graph still shows chores as before.
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-1): Usage windows are shown as 5h/7d bars with % used and 'resets in ...'; a window whose resetsAt has passed shows 'reset, new numbers unknown' (as agents.py status). Bars turn amber at 75%, red at 90% (thresholds chosen, not in the spec). The Angular 'Next up' ranks required tasks before chores, like tasks.py next.
- hold by dell26/agent-1: Criterion 2 needs a human: npm is not permitted in the agent sandbox. Run: cd dashboard/web && npm ci && npm run build, fix any TS compile errors in src/app/{agents,app,board,store}.ts (never compiled), commit dashboard/app, verify #2, then tasks.py done. Criteria 1 and 3 verified; sh .taskcheck passes; test/review reports in reviews/chore-dashboard/.
- unhold by Peter Gürtler: npm is now allowed for agents (861e8b1): build dashboard/app from the sources on wip/chore-dashboard yourself
- release by dell26/agent-1: handed off by dell26/agent-1: 3 failed sessions in a row: Error: Settings file not found: /home/eric/work/tfp-agents/agent-1/.claude/settings.json
- done by dell26/agent-1: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 292s on 68c9ec8f3; criteria verified 3/3
