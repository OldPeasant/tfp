# Test Report

Date: 2026-12-08

Task: multi-repo-dashboard - Combined dashboard: one view of the boards and agents of several repos

Scope: task commits 9e11f72, e94e9e0, f2720f7 (originally f150006, f97587b, 0c229a7 on base 5ca59c9; the
parent rebased them onto a2f2ac8 during this run; `git diff 0c229a7 f2720f7 -- dashboard/` is empty, so the
code under test is unchanged). Measured HEAD f2720f70829014664a4753e88f3e2f1af046c78f plus the uncommitted
test additions in `dashboard/test_dashboard.py`. Production code in scope: `dashboard/server.py` (Repo,
summarize, repo_agents, refresh_repo, overview, repo_names, the overview branches of Handler, main/main_combined).
The Angular app (`dashboard/web/src/app/overview.ts`, `store.ts`, `app.ts`) and the build output in
`dashboard/app` are in the task but have no test framework (see "Unable to test").

Requirements:
- `python tasks.py show multi-repo-dashboard` (acceptance criteria and the 3 recorded assumptions)
- AGENTS.md; parent instructions (no ports 8765-8767, keep the suite fast, test files only)

## Test files changed

- `dashboard/test_dashboard.py`

## Tests added or updated

Count: 14 new tests (no existing test changed). New helpers: `FakeChild` (an in-thread HTTP server standing
in for a repo's child dashboard), `board_state()`, `push_status()`.

- `RepoChild` (Repo lifecycle with fake child processes, no git):
  `test_a_child_that_exits_keeps_showing_why_until_restart_after`, `test_a_starting_child_is_not_an_error`,
  `test_poll_reads_the_child_state_with_its_own_token_and_reports_a_lost_child`,
  `test_refresh_repo_forwards_to_the_child_and_wakes_its_poll`
- `OverviewHttp` (overview server in-process, fake children):
  `test_refresh_is_forwarded_to_every_repo_with_its_own_token`, `test_auth_host_and_no_actions`,
  `test_agents_are_qualified_by_repo`
- `AgentRows` (pure): `test_status_branch_details`, `test_local_agent_overrides_its_status_branch`,
  `test_overview_without_repos_state`
- `CombinedAgents` (end to end: real `server.py --repo A --repo B`, two sandbox clones):
  `test_1_agents_of_all_repos_from_status_branches_and_this_machine`, `test_2_stale_tasks_are_listed`,
  `test_3_refresh_on_the_overview_refreshes_each_repo_board`, `test_9_stopping_the_overview_stops_every_repo_dashboard`

RESTART_AFTER is set per Repo instance (0 / 3600), no long sleeps; all servers use random free ports
in 20000-40000 or port 0 (never 8765-8767).

## Requirement coverage

Command for all rows: `python3 -I dashboard/test_dashboard.py` (37 tests, OK).

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 `--repo` more than once; without it / with one, the single-repo view unchanged | `Combined.*` (existing), `CombinedAgents.*`, `SingleRepoUnchanged.test_one_repo_flag_is_the_single_repo_dashboard` (existing), existing `Server.*` (single-repo actions), `Combined.test_each_repo_has_its_own_full_board` | see above | Pass. No `--repo` at all (the repo the dashboard lives in) is not exercised: it would fetch this real repo's origin |
| AC2 overview: progress, counts per status, holds, live agents, link per repo | `Summary.test_counts_holds_and_stale` (existing), `Combined.test_overview_lists_every_repo_and_isolates_the_broken_one` (existing), `RepoChild.test_poll_reads_the_child_state_...`, `OverviewHttp.test_agents_are_qualified_by_repo`, `CombinedAgents.test_1_...` (agents_live per repo) | see above | Pass (server side; the page rendering is not testable here) |
| AC3 combined agents view qualified by repo, task, last activity, token windows, alive/stopped; remote agents from status branches | `CombinedAgents.test_1_agents_of_all_repos_from_status_branches_and_this_machine` (real status branches pushed to origin + real `<clone>-agents/agents.json` with a live and a dead pid, same `lap/agent-1` in both repos), `AgentRows.test_status_branch_details`, `AgentRows.test_local_agent_overrides_its_status_branch`, `OverviewHttp.test_agents_are_qualified_by_repo`, `Summary.test_agents_merge_local_and_status_branches` (existing) | see above | Pass |
| AC4 each repo fetched on its own; a failing repo shows its error and doesn't block the others | `Combined.test_overview_lists_every_repo_and_isolates_the_broken_one` (existing), `RepoChild.test_a_child_that_exits_keeps_showing_why_until_restart_after` (error kept, restart only after RESTART_AFTER, kept while the new child starts), `RepoChild.test_poll_reads_the_child_state_...` (child stops answering / dies: error shown, last board kept), `RepoChild.test_a_starting_child_is_not_an_error` | see above | Pass |
| AC5 holds and stale tasks of all repos visible from the overview | `CombinedAgents.test_2_stale_tasks_are_listed` (real expired lease), `CombinedAgents.test_3_refresh_...` (hold), `Combined.*` hold (existing), `Summary.test_counts_holds_and_stale` (existing) | see above | Pass |
| Overview read-only, token + Host check, refresh forwarded to each child with the child's own token | `OverviewHttp.test_auth_host_and_no_actions`, `OverviewHttp.test_refresh_is_forwarded_to_every_repo_with_its_own_token`, `RepoChild.test_refresh_repo_forwards_...`, `CombinedAgents.test_3_refresh_on_the_overview_refreshes_each_repo_board`, `Combined.test_overview_is_read_only_and_needs_the_token` (existing) | see above | Pass |
| Children and their temp logs go away when the overview is stopped (SIGTERM) | `CombinedAgents.test_9_stopping_the_overview_stops_every_repo_dashboard` | see above | Pass |
| AC6 tests cover several repos, one failing repo, single-repo mode; `npm run build` output committed | the tests above; build output | see above | Tests: Pass. Build: Not run (no build run by me; `dashboard/app/index.html` references `main-RXHA242O.js` / `styles-47Y7PGKS.css`, both present, and the bundle contains `api/overview` and `tfp-mode` - an inspection, not a build) |
| AC7 evidence against the three real repos with live agents | none | - | Not testable here: needs the human's real clones and running agents (parent's manual evidence) |

## Focused test execution

Command:

`python3 -I dashboard/test_dashboard.py RepoChild OverviewHttp AgentRows CombinedAgents`

Result:

Pass (14 tests). The first run had one failure in my own test (`test_2_stale_tasks_are_listed`: the
child read the board before the 1 s lease had ended); fixed in the test by waiting until the lease has
ended before starting the server. Not a production defect.

## Full test execution

Command:

`python3 -I dashboard/test_dashboard.py`

Result:

Pass: 37 tests in ~20 s (was 23 tests in ~12.5 s). Passed on all three full runs; the last two ran on
the final test file. A
`ResourceWarning: unclosed <socket ...>` at exit was already printed before my changes.

## .taskcheck

Result:

Not run: the command was denied by the permission system in this session. Note that `.taskcheck`
does not run `dashboard/test_dashboard.py` at all (it runs `tests/test_*.py` and `tests/test_publish.sh`),
so it would not exercise this task's tests; the parent must run it.

## Bugs found

None confirmed. Observations (Low, no failing test, behaviour the spec doesn't define; for the parent to
decide):

- `dashboard/server.py` `repo_agents()`: a local agent that is alive but has no local status file yet
  (`status=None`) keeps the state of its old status-branch entry. If that entry is `stopped`/`finished`
  or older than `offline_after`, the row shows `stopped`/`offline` with `alive=True`, and it is not counted
  in `agents_live`. This lasts only until the agent publishes its first status (seconds), so it is
  cosmetic.
- `repo_names()`: two repos with the same folder name and the same parent folder name (`/a/x/proj`,
  `/b/x/proj`, or the same path given twice) still get identical names (`x/proj`). The ports still tell
  them apart.

## Coverage

Status: unavailable. Python `coverage` is not installed (`python3 -c "import coverage"` ->
`ModuleNotFoundError: No module named 'coverage'`), and the project has no coverage configuration. I
did not install it (not allowed). The Angular app has no test runner, so it has no coverage either.

Metric: whole-file coverage of task-changed production files - not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: multi-repo-dashboard;
  base given by the parent 5ca59c9b3726b50b1f3d9a6d25465e30f0f9c986 (after the parent's rebase:
  a2f2ac86a3729ff1afa2608d0bf718bed69faba6); HEAD f2720f70829014664a4753e88f3e2f1af046c78f; commits from the parent
- Source/test snapshot identifier (including uncommitted inputs): sha256 `dashboard/server.py`
  9c0575dbcd1248c540c4fd1fd718678d34c2e7f63b50b86bc33315c268f6e727 (committed, unchanged);
  `dashboard/test_dashboard.py` 1f19d6234aac7b5df2ec2a3413421afeda5e49c3783a9f2d9259a4d9513442c2 (uncommitted)
- Exact included files; renamed/deleted/excluded files and reasons: would be `dashboard/server.py`; the
  Angular sources have no runner; `dashboard/app/*` is build output (excluded)
- Provider/version, command, working directory, and test selection: none available
- Run start/completion time and exit status: N/A
- Generated report paths and report hashes/run identifier: N/A
- Evidence outputs are fresh and inputs stayed unchanged: N/A
- Final run after latest test additions and production fixes: N/A (no coverage run); the final test
  run is after the last test edit

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `dashboard/server.py` | N/A (not measured) | N/A | N/A | N/A |

Manual inspection of the new server.py code (not a measurement): every new function and branch is now
exercised except the ones listed below.

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `dashboard/server.py` `Repo.stop()` kill after a 5 s `wait` timeout | a child that ignores SIGTERM | Not tested: would need a 5 s wait; low risk |
| `dashboard/server.py` `Repo.loop()` exception branch | a poll that raises keeps the loop alive | Not tested: thin `try/except`, low risk |
| `dashboard/server.py` `main_combined` browser opening and KeyboardInterrupt | convenience | Not tested (all tests use `--no-browser` and SIGTERM) |
| `dashboard/server.py` `main()` with no `--repo` | AC1 "without it, it shows the repo it lives in" | Not tested: it would serve and fetch this real repo; the code path only changed from `a.repo` to `a.repo[0]` |

## Unable to test

- The overview page in the Angular app (`overview.ts`, `store.ts`, `app.ts`): there is no frontend test
  framework in `dashboard/web` (no test script, no spec files), and adding one is out of scope. The
  rendered page needs a browser check by the parent.
- `npm run build` reproducing the committed `dashboard/app`: not run here.
- AC7 (the real TFP and test bed repos with running agents): manual evidence for the parent.
- `.taskcheck`: denied in this session (see above).

## Summary

Tests added and all validation passed: 14 new tests cover child restart after RESTART_AFTER, a dead child
keeping its error, refresh forwarding through `POST /api/refresh` in overview mode, stale tasks, agents from
status branches and from the local agents state file, repo-qualified agents and child shutdown. No production
defects found (two Low observations above). Coverage could not be measured because `coverage` is not
installed. `.taskcheck` was not run (permission denied).
