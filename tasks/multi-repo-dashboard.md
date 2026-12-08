---
title: Combined dashboard: one view of the boards and agents of several repos
status: done
owner: dell26/agent-3
deps: [p1-inbox]
touches: [dashboard/server.py,dashboard/web,dashboard/app,dashboard/README.md,dashboard/test_dashboard.py]
prio: 2
lease_until: 
---
## Goal

One dashboard shows the boards and agents of several TFP repos at once (e.g. TFP itself and the two
test bed repos), instead of one `dashboard/server.py` per repo and port. Today every board only knows
the agents of its own repo, so with agents in three repos a human needs three browser tabs to see
who is doing what.

## Acceptance criteria
- [x] `dashboard/server.py` accepts `--repo` more than once (each a local clone). Without it, it
      shows the repo it lives in, as today. The single-repo view and its actions (start agents,
      verify, edit tasks) keep working unchanged.
  - verified (2026-12-08 11:02+0100 by dell26/agent-3): python3 dashboard/server.py --help shows repeatable --repo; python3 -I dashboard/test_dashboard.py (fc44569) -> 44 OK, incl. SingleRepoUnchanged.test_one_repo_flag_is_the_single_repo_dashboard, Combined.test_each_repo_has_its_own_full_board, and the unchanged Server suite (claim/release, verify+done gate, assumptions, act-as, split) in single-repo mode; live run with 3 repos linked each repo to its own full board on ports 18801-18803
- [x] An overview page lists every repo with its progress (required done / total), counts per
      status, items on hold and the number of live agents, each repo linking to its full board.
  - verified (2026-12-08 11:02+0100 by dell26/agent-3): python3 -I dashboard/test_dashboard.py Combined Summary -> OK (test_overview_lists_every_repo_and_isolates_the_broken_one, test_counts_holds_and_stale); live run over tfp + 2 testbeds showed per-repo 'required done/total', per-status counts, on-hold count and agents running, each card linking to its board (see criterion 7)
- [x] A combined agents view lists the agents of all repos, qualified by repo (the same
      `<host>/agent-N` name exists in each repo), with their task, last activity, token windows and
      alive/stopped state. Repos whose agents run on another machine show what their status
      branches report.
  - verified (2026-12-08 11:02+0100 by dell26/agent-3): python3 -I dashboard/test_dashboard.py OverviewHttp AgentRows CombinedAgents -> OK (test_agents_are_qualified_by_repo, test_status_branch_details, test_local_agent_overrides_its_status_branch, test_1_agents_of_all_repos_from_status_branches_and_this_machine); live run listed 7 agents qualified by repo with task, last activity, 7d window and running/waiting/not running state
- [x] Each repo is fetched on its own; a repo that fails to fetch (offline, auth) is shown with the
      error and doesn't block the others.
  - verified (2026-12-08 11:02+0100 by dell26/agent-3): python3 -I dashboard/test_dashboard.py Combined RepoChild -> OK (test_overview_lists_every_repo_and_isolates_the_broken_one: a repo with an unreachable origin shows its error while the other repo is ok; test_a_child_that_exits_keeps_showing_why..., test_poll_..._reports_a_lost_child, test_children_get_no_terminal_and_no_ssh_prompts); each repo runs in its own child server process
- [x] Holds and stale tasks of all repos are visible from the overview, so a human sees in one
      place what waits for them.
  - verified (2026-12-08 11:02+0100 by dell26/agent-3): python3 -I dashboard/test_dashboard.py Summary CombinedAgents -> OK (test_counts_holds_and_stale, test_a_hold_reason_wins_over_dropped_dependencies, test_2_stale_tasks_are_listed); live run's 'Waiting for you' listed the 4 holds of tfp and tfp-testbed-k8s with reasons
- [x] Tests in `dashboard/test_dashboard.py` cover several repos, one failing repo, and the
      unchanged single-repo mode. `npm run build` output committed in `dashboard/app`.
  - verified (2026-12-08 11:02+0100 by dell26/agent-3): python3 -I dashboard/test_dashboard.py at fc44569 -> Ran 44 tests OK (several repos: Combined/CombinedAgents; failing repo: Combined.test_overview_lists_every_repo_and_isolates_the_broken_one; single-repo: SingleRepoUnchanged + Server); npm --prefix dashboard/web run build -> bundle generated, git status dashboard/ clean, so committed dashboard/app matches the build
- [x] Evidence: run against TFP, `tfp-testbed-compose` and `tfp-testbed-k8s` on this machine
      (`python3 dashboard/server.py --repo ~/work/tfp --repo ~/work/tfp-testbed-compose --repo
      ~/work/tfp-testbed-k8s`), with agents running in at least two of them; describe what the
      overview showed.
  - verified (2026-12-08 10:23+0100 by dell26/agent-3): python3 dashboard/server.py --repo ~/work/tfp --repo ~/work/tfp-testbed-compose --repo ~/work/tfp-testbed-k8s --port 18800 --no-browser (8765-8767 were in use by the human's dashboards), page captured with firefox --headless --screenshot -> while loading, each repo card showed 'Starting: reading its board'; then the headline read '3 repos, 6 agents running. 4 need you.' with 31/40 required done. tfp 18/26 (3 in progress, 3 to do, 2 on hold, 1 ready, chores 1/2, 3 agents), tfp-testbed-compose 7/7 (1 agent), tfp-testbed-k8s 6/7 (1 on hold, 2 agents). Waiting for you listed board-edit-hint-tmp, tb-harness-k3d, tb-verify (tfp) and tba-ci (k8s) with their hold reasons. Agents in all repos listed 7 agents, qualified by repo (agent-1 and agent-2 appear in several repos): tfp agent-1/2/3 working on p1-priorities/p1-dep-scan/multi-repo-dashboard, compose agent-2 working and agent-1 'not running', k8s agent-1/2 waiting ('waiting for a human: tba-ci on hold'), each with last activity, doing line and 7d usage window. Each repo card links to its full board on ports 18801-18803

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
- ASSUMPTION (2026-12-08 10:42+0100 by dell26/agent-3): Left review finding (2nd pass) CR-2 P3 open: a child dashboard that still runs but stops answering keeps showing its last board and agents (with the 'does not answer' error); only an exited child drops its state. Showing the last known board matches the single dashboard's offline behaviour
- done by dell26/agent-3: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py tests/test_kinds.py tests/test_board_docs.py tests/test_model_picking.py tests/test_inbox.py tests/test_scan.py tests/test_priorities.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 540s on 33255adee; criteria verified 7/7
