# Test Report

Date: 2026-12-07

Task: chore-dashboard - token windows in the dashboard

Scope: `git diff 9ce4f55ef5d0956847a86847b8017af6f488eb27..HEAD`, measured at HEAD
`c9ef9dbeecbb7633d373bf92aa9cdd3528068972`. Task commits (after the parent's rebase): `cf86e2c`
(board.py, tests/test_board_limits.py, .taskcheck) and `c9ef9db` (Angular source in dashboard/web/src,
styles.css). These are the rebased copies of `889a4c4` / `77d8478` named by the parent;
`git diff --stat 77d8478 HEAD -- board.py dashboard tests .taskcheck` is empty, so the code is identical.
Commits touching only `tasks/*.md` (assume entries) are excluded.

Requirements:
- `tasks/chore-dashboard.md` acceptance criteria (1: board.html cards show both windows' utilization and
  time to reset; 2: Angular agents view shows the same, `npm run build` output committed in dashboard/app;
  3: required progress excludes chores)
- AGENTS.md (chores = `kind: chore`), parent worker instructions

## Test files changed

- `tests/test_board_limits.py` (extended; already listed in `.taskcheck`)

## Tests added or updated

Count: 11 added (7 pre-existing tests in the file kept unchanged)

Unit (`LimitRows`):
- `test_bar_level_thresholds` - bar level at 0, 0.74 (ok), 0.75 / 0.89 (warn), 0.9 (bad)
- `test_negative_utilization_clamped_and_unknown_keys_ignored` - negative utilization shown as 0, unknown windows (e.g. `opus_weekly`) and `at` ignored
- `test_numeric_strings_are_accepted` - numeric strings parsed
- `test_reset_exactly_now_is_unknown_and_renders_dash` - `resetsAt == now` -> unknown numbers, "-" and 0-width bar
- `test_is_chore` - only exact `kind: chore` is a chore

Integration (`BoardHtml`, real tasks.py + board.py against a local bare remote):
- `test_todo_and_ready_counts_exclude_chores` - "2 todo (1 ready)", "0/2 done", "chores: 0/2 done"
- `test_chore_in_progress_not_counted_as_in_progress` - claimed chore -> "0 in progress"; claimed required task -> "1 in progress"
- `test_owner_without_status_has_no_limits` - active owner without status branch ("no live status") has no limits block
- `test_dropped_tasks_left_out_of_both_counts` - dropped chore leaves the chore count; dropped required task leaves the required total and shows "1 dropped"
- `test_only_dropped_chores_hide_chore_count` - all chores dropped -> no "chores:" stat and no "dropped" stat
- `test_chore_title_is_escaped` - chore title with `<img ... onerror>` and `&` escaped in the Chores table

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: board.html agent cards show both windows' utilization and time to reset when `limits` published | `LimitRows.*` (pre-existing 4 + 4 new), `BoardHtml.test_agent_card_shows_both_windows`, `test_owner_without_status_has_no_limits` | `sh .taskcheck` (repo root) | Pass |
| AC2: Angular agents view shows the same; `npm run build` output committed in dashboard/app | none | - | Not run: no Angular test setup exists, npm/npx not permitted in this sandbox; commit c9ef9db says "build pending", so the dashboard/app build output is not yet committed |
| AC3: required progress excludes chores (board.html) | `test_progress_counts_required_only_and_chores_listed_apart`, `test_todo_and_ready_counts_exclude_chores`, `test_chore_in_progress_not_counted_as_in_progress`, `test_dropped_tasks_left_out_of_both_counts`, `test_only_dropped_chores_hide_chore_count`, `test_without_chores_no_chore_section`, `LimitRows.test_is_chore` | `sh .taskcheck` | Pass |
| AC3: required progress excludes chores (Angular `store.ts` counts/ranked, app.ts hero stat) | none | - | Not run: no Angular test setup, cannot build (no npm) |
| Chores listed apart, HTML escaping | `test_progress_counts_required_only_and_chores_listed_apart`, `test_chore_title_is_escaped` | `sh .taskcheck` | Pass |

## Focused test execution

Command:

`cd /home/eric/work/tfp-agents/agent-1 && sh .taskcheck` (the only permitted runner; it runs
tests/test_board_limits.py with `python3 -I` and prints `FAIL <file>` + traceback on failure). Running the
file alone was not permitted in this sandbox.

Result:

Pass (no output, exit 0)

## Full test execution

Command:

`cd /home/eric/work/tfp-agents/agent-1 && sh .taskcheck` (all 11 Python test files + tests/test_publish.sh)

Result:

Pass (run twice; the second run on the final snapshot below)

## .taskcheck

Result:

Pass

## Bugs found

None.

Observation (not a defect, for the parent to decide): board.py (`render`, `limits_html(...) if a["live"]`)
and agents.ts (`limits: a.live ? a.limits ?? null : null`) show an agent's last published `limits` also
when the agent is `offline`, `stopped` or `finished`. The task does not say whether stale numbers should
be hidden; time-to-reset is computed from now and a passed reset shows "reset, new numbers unknown", so
the values stay honest. No test encodes either behavior.

## Coverage

Status: unavailable - no coverage tool may be run in this sandbox (only `sh .taskcheck` is permitted;
`python -m coverage`, `python3 tests/...`, npm/npx are not), and the project has no configured coverage
command for Python or the Angular app.

Metric: whole-file coverage of task-changed production files - not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: chore-dashboard; base 9ce4f55ef5d0956847a86847b8017af6f488eb27; HEAD c9ef9dbeecbb7633d373bf92aa9cdd3528068972; task commits cf86e2c, c9ef9db (rebased 889a4c4, 77d8478) as supplied by the parent.
- Source/test snapshot identifier (including uncommitted inputs): HEAD c9ef9db + uncommitted `tests/test_board_limits.py` blob 8f876337f42147b1be63122bc222e8fd0f2554ff; `board.py` blob 5fd7afcf4ae9dfe677a5af179b7ccbbff82515ef.
- Exact included files; renamed/deleted/excluded files and reasons: scope would be `board.py`, `dashboard/web/src/app/{agents,app,board,store}.ts`; `dashboard/web/src/styles.css` and `.taskcheck` excluded (no executable behavior under test / config). None measured.
- Provider/version, command, working directory, and test selection: none available.
- Run start/completion time and exit status: N/A (no coverage run). `.taskcheck` final run around 2026-12-07T20:30Z, exit 0.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A.
- Final run after latest test additions and production fixes: tests yes (`.taskcheck` after the last test edit); coverage no (unavailable).

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `board.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/web/src/app/agents.ts` | N/A (no test setup) | N/A | N/A | N/A |
| `dashboard/web/src/app/store.ts` | N/A (no test setup) | N/A | N/A | N/A |
| `dashboard/web/src/app/board.ts` | N/A (no test setup) | N/A | N/A | N/A |
| `dashboard/web/src/app/app.ts` | N/A (no test setup) | N/A | N/A | N/A |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `board.py` `limit_rows`, `limits_html`, `is_chore`, `render` changes | AC1, AC3 | By inspection every new branch is exercised (valid/malformed/non-finite/passed-reset windows, threshold levels, chore/required/dropped counts, chore table present/absent, nostatus row); not confirmed by a coverage tool |
| `dashboard/web/src/app/*.ts` (limitRows, LimitsView, counts, ranked, chores section, hero stat) | AC2, AC3 | Untested: no Angular test framework is configured and npm is not available here |

## Unable to test

- Angular changes (agents.ts `limitRows`/`LimitsView`, store.ts `counts`/`ranked`/`isChore`, board.ts chores section, app.ts hero stat): no test framework configured, cannot build or run without npm. Needs follow-up: at least `npm run build` and a manual/browser check by the parent; adding Angular test infrastructure would be a separate task.
- AC2's "`npm run build` output committed in dashboard/app": not done at HEAD (commit message says "build pending"); must be completed by the parent before the criterion can be verified.
- Coverage: no permitted tool (see Coverage).

## Summary

Tests added and all validation passed for board.html (AC1, AC3). The Angular side (AC2 and the Angular
part of AC3) is untested and its build output is not committed yet, so it needs follow-up before
completion. Coverage could not be measured.
