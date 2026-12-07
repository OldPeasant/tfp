---
title: token windows in the dashboard
status: in_progress
owner: dell26/agent-1
deps: [chore-runner]
prio: 2
parent: chore-tier
lease_until: 2026-12-07T20:40:19Z
---
## Goal
Part of `chore-tier` (Chore tier: optional tests/refactors on an extras branch), which was split.
Goal: the dashboard (board.html of `tasks.py watch`, and the Angular app in dashboard/web, rebuilt into dashboard/app) shows per agent the `limits` the runner publishes: utilization of the five-hour and seven-day windows and time to reset; and lists chores apart from required tasks.

## Acceptance criteria
- [ ] board.html agent cards show both windows' utilization and time to reset when an agent published `limits`.
- [ ] The Angular agents view shows the same; `npm run build` output committed in dashboard/app.
- [ ] Required progress in the dashboards excludes chores.

## Notes
- Work done on `chore-tier` before the split is on `origin/wip/chore-tier` (if it exists): merge it first if your part builds on it.
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-1): Chores are shown in their own section (board.html: separate Chores table under Tasks; Angular board: Chores section below the columns) and in a 'chores: x/y done' stat; the progress bar, done/total, in progress, ready, waiting counts use required tasks only. The dependency graph still shows chores as before.
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-1): Usage windows are shown as 5h/7d bars with % used and 'resets in ...'; a window whose resetsAt has passed shows 'reset, new numbers unknown' (as agents.py status). Bars turn amber at 75%, red at 90% (thresholds chosen, not in the spec). The Angular 'Next up' ranks required tasks before chores, like tasks.py next.
