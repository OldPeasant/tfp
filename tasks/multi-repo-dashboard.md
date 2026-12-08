---
title: Combined dashboard: one view of the boards and agents of several repos
status: in_progress
owner: dell26/agent-3
deps: [p1-inbox]
touches: [dashboard/server.py,dashboard/web,dashboard/app,dashboard/README.md,dashboard/test_dashboard.py]
prio: 2
lease_until: 2026-12-08T09:40:09Z
---
## Goal

One dashboard shows the boards and agents of several TFP repos at once (e.g. TFP itself and the two
test bed repos), instead of one `dashboard/server.py` per repo and port. Today every board only knows
the agents of its own repo, so with agents in three repos a human needs three browser tabs to see
who is doing what.

## Acceptance criteria
- [ ] `dashboard/server.py` accepts `--repo` more than once (each a local clone). Without it, it
      shows the repo it lives in, as today. The single-repo view and its actions (start agents,
      verify, edit tasks) keep working unchanged.
- [ ] An overview page lists every repo with its progress (required done / total), counts per
      status, items on hold and the number of live agents, each repo linking to its full board.
- [ ] A combined agents view lists the agents of all repos, qualified by repo (the same
      `<host>/agent-N` name exists in each repo), with their task, last activity, token windows and
      alive/stopped state. Repos whose agents run on another machine show what their status
      branches report.
- [ ] Each repo is fetched on its own; a repo that fails to fetch (offline, auth) is shown with the
      error and doesn't block the others.
- [ ] Holds and stale tasks of all repos are visible from the overview, so a human sees in one
      place what waits for them.
- [ ] Tests in `dashboard/test_dashboard.py` cover several repos, one failing repo, and the
      unchanged single-repo mode. `npm run build` output committed in `dashboard/app`.
- [ ] Evidence: run against TFP, `tfp-testbed-compose` and `tfp-testbed-k8s` on this machine
      (`python3 dashboard/server.py --repo ~/work/tfp --repo ~/work/tfp-testbed-compose --repo
      ~/work/tfp-testbed-k8s`), with agents running in at least two of them; describe what the
      overview showed.

## Notes

- Requested by a human on 2026-12-08 after starting agents in TFP and both demo repos: TFP's board
  showed only its own 3 of 7 agents.
- The demo repos don't carry `dashboard/`; the combined dashboard runs from TFP and reads the other
  repos' clones (the server already has `--repo`).
- In the next-level roadmap a cross-repo view belongs to agent pools (phase 2) and the dashboard
  lane (phase 3); this task is the small, read-mostly first step and should not anticipate them.
- Depends on `p1-inbox` only because both change the dashboard.
- ASSUMPTION (2026-12-08 10:22+0100 by dell26/agent-3): Combined mode runs one ordinary single-repo server.py per repo as a child process on --port+1, +2, ... and the overview polls their /api/state: isolates module imports (tasks.py reads TASKS_ROOT at import) and failures per repo, and reuses the full single-repo board for links/actions; the overview itself is read-only
- ASSUMPTION (2026-12-08 10:22+0100 by dell26/agent-3): Overview 'agents running' counts alive agents not offline/stopped/finished (including waiting/limited), and remote agents' alive state comes from their status branch (offline after board.OFFLINE_AFTER)
- ASSUMPTION (2026-12-08 10:22+0100 by dell26/agent-3): Holds in 'Waiting for you' include chores on hold; per-status counts and progress are required tasks only (like the single board's header)
