# Code Review

Date: 2026-12-07

Task: chore-dashboard - token windows in the dashboard

Scope: final code of the task, `git diff 94fcb8e..HEAD` with tasks/ left out (board.py, dashboard/server.py, dashboard/web/src/app/{agents,app,board,store}.ts, dashboard/web/src/styles.css, tests/test_board_limits.py, .taskcheck). Re-review after the fixes in reviews/chore-dashboard/fixes.md (CR-2, CR-3 of the earlier review). Committed changes only.

Requirements:
- tasks/chore-dashboard.md acceptance criteria (3) and its recorded assumptions
- AGENTS.md (task protocol, Evidence, quality gate)
- Parent instructions: CR-1 stays open by design. The parent skips criterion 2 and holds the task for a human build.
- Existing code: agents.py `limits` contract (`clean_limits`, status.json `limits`), tasks.py `kind`/`is_chore`, board.py and dashboard/web conventions

Git range:
- Branch: main
- HEAD: 0e206fa0742e22a5def49947b8315f88516ba721 (reviewed revision)
- Base/start: 94fcb8ee2cc03063c40f1afa8e8c383067e01272
- Commits reviewed: 4 (fb26692, ed0cc54, 89ced0d, 0e206fa)
- Uncommitted changes: none at the start of the review

Review method: I read the full diff and the surrounding code: board.py `agents`/`render`, dashboard/server.py `snapshot`, store.ts `Task`/`LocalAgent`/`counts`/`ranked`, board.ts `TaskCard` inputs, app.ts hero/headline, util.ts `dur`, and agents.py where it writes `limits`. The data flow is consistent end to end. tasks.py emits `kind` (default ""), so the TS `kind: string` field is present. Agents publish `limits` via `clean_limits`, and dashboard/server.py passes the status.json objects through unchanged as `agents`, so `LiveAgent.limits` and `LocalAgent.status?.limits` both resolve. The TypeScript cannot be compiled here. I checked it by reading:
- All new imports are used and resolve: `input`, `Limits`, `LimitWindow`, `dur` in agents.ts; `isChore` in app.ts and board.ts.
- `limits[key] as LimitWindow | null | undefined` is a valid cast, because `keyof Limits` includes `at: number` and the types overlap.
- `LimitsView` is declared before `AgentsView` imports it, and its `[limits]` bindings match `Limits | null | undefined`.
- `TaskCard` is used without `[next]`, which is fine because `next = input(false)`.
- `rank[a.state]` covers every non-dropped state.
- `n && isChore(n)` narrows `Task | null`.
- The template ternaries use only `>`, `===` and `Math`, which is exposed on the component.

I found no type or template errors, but reading the code does not replace a compile (see CR-1). I could not run `sh .taskcheck` in this session because the Bash permission was denied for that command, so I have not checked the test results myself. fixes.md reports `.taskcheck` as passing.

Summary: 0 P0, 1 P1, 0 P2, 0 P3

## P0 Critical

None.

## P1 High

- [ ] **CR-1 | Angular build not committed: dashboard/app still serves the old app (criterion 2 unmet; open by design)**
    - File: `dashboard/app/index.html:10` (dashboard/app has not changed in 94fcb8e..HEAD)
    - Category: Correctness
    - Problem: Criterion 2 requires "`npm run build` output committed in dashboard/app". None of the four commits touches dashboard/app. dashboard/server.py serves that folder, so the dashboard users actually run has none of the Angular changes: no usage windows, chores still counted in the progress, no Chores section, and the CR-3 headline/hero wording is missing. The changed TS (agents.ts, app.ts, board.ts, store.ts) has never been compiled.
    - Why it matters: An acceptance criterion is not met, and compile errors in the Angular source would only show up at build time.
    - Suggested fix: As the parent plans: skip criterion 2 with `tasks.py verify chore-dashboard 2 --skip "<npm not permitted in the agent sandbox>"`, record the assumption, and hold the task so a human runs `cd dashboard/web && npm ci && npm run build`, fixes any compile errors and commits dashboard/app. Do not tick criterion 2 without that build.

## P2 Medium

None.

## P3 Low

None. Earlier CR-2 and CR-3 are resolved:
- CR-2: `render()` (board.py:325) and `snapshot()` (dashboard/server.py:120) now compute `critical_path` over required tasks only. `critical_path` skips deps that are not in the dict, so dropping chores from it is safe. The regression test `BoardHtml.test_longest_chain_counts_required_only` covers it.
- CR-3: the app.ts headline now says "Nothing required ready (a chore is)" when `next()` is a chore and no required task is ready. When every required task is done but chores remain open, the headline says "All required tasks done." and the hero label says "Nothing required left". This matches `ranked()`, which orders chores after required tasks as `tasks.py next` does. There is no Angular test (the web project has no test runner), so this is checked only by reading.

## Review conclusion

Material issues found; fix before completing the task.

The only open finding is CR-1, which the parent has already planned for (skip criterion 2 and hold the task for a human build). Criteria 1 and 3 look correct for board.html:
- `limit_rows`/`limits_html` handle missing, malformed, non-finite, expired and negative values and escape their output.
- Cards show limits only for agents that publish live status.
- Counts, the progress bar, ready/in-progress numbers and the longest chain use required tasks only.
- Chores have their own table and a "chores: x/y done" stat.
- tests/test_board_limits.py covers these cases and is registered in .taskcheck.

The Angular counterpart mirrors the same logic and reads as type-correct, but it only reaches users once it is built (CR-1).
