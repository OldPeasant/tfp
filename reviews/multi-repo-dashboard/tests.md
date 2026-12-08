# Test Report

Date: 2026-12-08

Task: multi-repo-dashboard - Combined dashboard: one view of the boards and agents of several repos

Scope: the second test pass, on the final code. Base 7c338500b0b07c867b97c8a9160e680765fadd6c
(`git merge-base HEAD origin/main`, given by the parent). HEAD cfc2da6d42700952aeb10a4014ba0efed044d609. Task
commits `7c33850..cfc2da6`: 9aa4c5b, 791dd73, d976c4a, 2c57ab3, cfc2da6. This pass focuses on the fixer's
commit cfc2da6 (`reviews/multi-repo-dashboard/fixes.md`: CR-2 dead child clears its state, CR-3 dropped-dep
hold reason, CR-4 unique repo names, CR-5 `GIT_SSH_COMMAND` BatchMode + `start_new_session`, TW-minor local
alive agent without a status shows `starting`), and re-runs the whole dashboard suite. Production code in scope:
`dashboard/server.py` (Repo, summarize, repo_agents, refresh_repo, overview, repo_names, the overview branches
of Handler, main/main_combined) and `dashboard/web/src/app/overview.ts` (no test framework, see "Unable to test").

Requirements:
- `python tasks.py show multi-repo-dashboard` (acceptance criteria and the 3 recorded assumptions)
- `reviews/multi-repo-dashboard/review.md` and `fixes.md` (the fixed findings' intended behaviour)
- AGENTS.md; parent instructions (test files only, no ports 8765-8767)

## Test files changed

- `dashboard/test_dashboard.py` (uncommitted; +70 lines, no existing test changed)

## Tests added or updated

Count: 4 new tests, 1 existing test extended with 2 more cases.

- `Summary.test_repo_names_suffix_never_takes_another_repos_name` (CR-4): the suffix skips a name another
  repo really has (`["/p/x", "/p/x", "/p/x (2)", "/z/x (2)"] -> ["p/x", "p/x (3)", "p/x (2)", "z/x (2)"]`,
  all unique); a single repo keeps its bare folder name.
- `Summary.test_a_hold_reason_wins_over_dropped_dependencies` (CR-3): a held task with its own hold text and
  dropped deps shows its hold text, not "depends on dropped ..."; a held chore keeps `kind=chore`.
- `RepoChild.test_a_dead_child_no_longer_counts_its_agents_as_running_until_it_answers_again` (CR-2): a child
  whose board has a status-branch agent and a live local agent (`agents_live=2`, both in the overview's agents
  list) is killed: the repo is `ok=False`, not `starting`, with the exit error, no holds/total, `agents_live=0`,
  and the overview's agents list is empty; it stays so before RESTART_AFTER; after the restart, once the child
  answers, the board and both agents are back with no error.
- `AgentRows.test_a_restarted_local_agent_is_starting_whatever_its_old_run_pushed` (TW-minor): a live local
  agent with no status whose pushed entry is `offline` (silent) or `finished` shows `starting` and counts as
  running; one whose local status has activity but no state is `starting` with that activity (`doing`, `at`) and
  its in-progress task; one whose own status says `working` keeps it over a pushed `stopped`; a dead local agent
  with a pushed `working` shows `stopped`, not alive, no `doing`; `agents_live=3`.
- `RepoChild.test_children_get_no_terminal_and_no_ssh_prompts` (CR-5, extended): `GIT_SSH` together with
  `core.sshCommand` gives `core.sshCommand -o BatchMode=yes` (git itself prefers `core.sshCommand` over
  `GIT_SSH`, so overriding is correct); `ssh -obatchmode=yes` (other spelling) is left unchanged.

Already covered by the fixer's own test changes (checked, not duplicated): CR-2 basic case in
`RepoChild.test_poll_reads_the_child_state_...`; CR-3 `orphaned` reason in `Summary.test_counts_holds_and_stale`;
CR-4 same path three times and same parent in two places in `Summary.test_repo_names_qualify_duplicates`;
CR-5 `start_new_session`, default `ssh -o BatchMode=yes`, user `GIT_SSH_COMMAND`, `BatchMode=no` kept, only
`GIT_SSH` (no `GIT_SSH_COMMAND`), `core.sshCommand`, `stop()` of a session leader; TW-minor pushed `stopped`
in `AgentRows.test_local_agent_overrides_its_status_branch`.

## Requirement coverage

All rows ran with `python3 -I dashboard/test_dashboard.py` (42 tests, OK).

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 `--repo` more than once; without it / with one, the single-repo view unchanged | `Combined.*`, `CombinedAgents.*`, `SingleRepoUnchanged.test_one_repo_flag_is_the_single_repo_dashboard`, `Server.*` (single-repo actions) | `python3 -I dashboard/test_dashboard.py` | Pass. No `--repo` at all is not run (it would fetch this real repo's origin) |
| AC2 overview: progress, counts per status, holds, live agents, link per repo | `Summary.test_counts_holds_and_stale`, `Summary.test_a_hold_reason_wins_over_dropped_dependencies`, `Combined.test_overview_lists_every_repo_and_isolates_the_broken_one`, `OverviewHttp.test_agents_are_qualified_by_repo`, `CombinedAgents.test_1_...` | same | Pass (server side; page rendering not testable here) |
| AC3 combined agents view qualified by repo, alive/stopped, remote agents from status branches | `CombinedAgents.test_1_...`, `AgentRows.*` (incl. new `test_a_restarted_local_agent_...`), `Summary.test_agents_merge_local_and_status_branches`, `OverviewHttp.test_agents_are_qualified_by_repo` | same | Pass |
| AC3/AC4 a dead repo dashboard doesn't show its old agents as running (CR-2) | `RepoChild.test_a_dead_child_no_longer_counts_its_agents_...` (new), `RepoChild.test_poll_reads_the_child_state_...` | same | Pass |
| AC4 each repo fetched on its own; a failing repo shows its error and doesn't block the others; no prompts block a fetch (CR-5) | `Combined.test_overview_lists_every_repo_and_isolates_the_broken_one`, `RepoChild.test_a_child_that_exits_...`, `RepoChild.test_a_starting_child_is_not_an_error`, `RepoChild.test_children_get_no_terminal_and_no_ssh_prompts` (extended) | same | Pass. A real ssh remote asking for a passphrase is not exercised (env/session asserted instead) |
| AC5 holds (incl. dropped-dep holds, CR-3) and stale tasks of all repos visible | `Summary.test_counts_holds_and_stale`, `Summary.test_a_hold_reason_wins_...`, `CombinedAgents.test_2_stale_tasks_are_listed`, `CombinedAgents.test_3_...` | same | Pass |
| Unique repo names (CR-4) | `Summary.test_repo_names_qualify_duplicates`, `Summary.test_repo_names_suffix_never_takes_another_repos_name` | same | Pass (server side). The `track` keys in `overview.ts` are not testable here |
| Overview read-only, token + Host check, refresh forwarded; children stopped with the overview | `OverviewHttp.*`, `RepoChild.test_refresh_repo_forwards_...`, `CombinedAgents.test_3_...`, `CombinedAgents.test_9_...` | same | Pass |
| AC6 tests cover several repos, one failing repo, single-repo mode; `npm run build` output committed | the tests above | same | Tests: Pass. Build: Not run by me (fixer reports `npm run build` Pass, bundle `main-SB64KNIY.js`) |
| AC7 evidence against the three real repos | none | - | Not testable here (parent's manual evidence, already recorded) |

## Focused test execution

Command:

`python3 -I dashboard/test_dashboard.py Summary RepoChild AgentRows`

Result:

Pass (17 tests, 1.6 s). All new tests passed on their first run.

## Full test execution

Command:

`python3 -I dashboard/test_dashboard.py`

Result:

Pass: 42 tests in 20.8 s (was 38 after the fixer). A `ResourceWarning: unclosed <socket ...>` is printed
at interpreter exit, as before these changes; it does not fail the suite.

## .taskcheck

Result:

Not run: the command was denied by the permission system in this session. `.taskcheck` runs only
`tests/test_*.py` and `tests/test_publish.sh`, not `dashboard/test_dashboard.py`; the parent must run it.

## Bugs found

None. The two Low observations of the previous pass (live local agent shown `stopped`/`offline`; colliding
repo names) are fixed by cfc2da6 and now covered by tests.

## Coverage

Status: unavailable. Python `coverage` is not installed (`python3 -I -c "import coverage"` ->
`ModuleNotFoundError: No module named 'coverage'`) and the project has no coverage configuration; installing it
is not allowed. The Angular app has no test runner, so no coverage either.

Metric: whole-file coverage of task-changed production files - not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: multi-repo-dashboard; base
  7c338500b0b07c867b97c8a9160e680765fadd6c; HEAD cfc2da6d42700952aeb10a4014ba0efed044d609; commits
  `git log 7c33850..HEAD` (from the parent)
- Source/test snapshot identifier (including uncommitted inputs): sha256 `dashboard/server.py`
  8ed7f3d255aea7f5e62be3b65b28d2cab82af093df57acf67ce5db621e75321b (committed, unchanged before and after);
  `dashboard/test_dashboard.py` c3d6b86ef99e21810964141d9f232e07826d91b7426d3959927e6acd423beae2 (uncommitted,
  final; committed version was fd11a82b97bfab1cfd47a718e479975e5248bce5b66f3533a676a1234abd6792)
- Exact included files; renamed/deleted/excluded files and reasons: would be `dashboard/server.py`;
  `dashboard/web/src/app/*.ts` have no runner; `dashboard/app/*` is build output (excluded)
- Provider/version, command, working directory, and test selection: none available
- Run start/completion time and exit status: N/A
- Generated report paths and report hashes/run identifier: N/A
- Evidence outputs are fresh and inputs stayed unchanged: N/A (no coverage output)
- Final run after latest test additions and production fixes: N/A for coverage; the final test run is on the
  final test file and the fixed production code (cfc2da6)

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `dashboard/server.py` | N/A (not measured) | N/A | N/A | N/A |

Manual inspection of the changed code (not a measurement): every branch added by cfc2da6 is now exercised.
Remaining known gaps in the task's code:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `dashboard/server.py` `Repo.stop()` kill after the 5 s `wait` timeout | a child that ignores SIGTERM | Not tested: needs a 5 s wait; low risk |
| `dashboard/server.py` `Repo.loop()` exception branch | a poll that raises keeps the loop alive | Not tested: thin `try/except`, low risk |
| `dashboard/server.py` `main_combined` browser opening and KeyboardInterrupt | convenience | Not tested (tests use `--no-browser` and SIGTERM) |
| `dashboard/server.py` `main()` without `--repo` | AC1 "without it, it shows the repo it lives in" | Not tested: would fetch this real repo; the path only changed from `a.repo` to `a.repo[0]` |
| `dashboard/web/src/app/overview.ts` `track` by port (CR-4) | no duplicate keys in the page | No frontend test framework |

## Unable to test

- The overview page in the Angular app (`overview.ts`, `store.ts`, `app.ts`), including CR-4's `track`
  expressions: no frontend test framework in `dashboard/web`; needs a browser check by the parent.
- `npm run build` reproducing the committed `dashboard/app`: not run in this pass.
- A real ssh prompt (passphrase/host key) failing instead of blocking: asserted through the child's env and
  `start_new_session`, not with a real ssh server.
- AC7 (real repos with running agents): manual evidence for the parent.
- `.taskcheck`: denied in this session.

## Summary

Tests added and all validation passed: 4 new tests and 2 more cases cover the fixer's changes (dead child drops
its agents and recovers after restart, hold text over dropped deps, name suffix never taking another repo's name,
restarted local agent `starting`, `GIT_SSH` + `core.sshCommand` and case-insensitive BatchMode). No production
defects found. Coverage could not be measured (`coverage` not installed). `.taskcheck` not run (permission
denied); the parent must run it.
