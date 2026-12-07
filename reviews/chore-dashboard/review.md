# Code Review

Date: 2026-12-07

Task: chore-dashboard - token windows in the dashboard

Scope: the task's two commits (board.html part and Angular source part) on top of the task base, as given by the parent worker (`git diff 9ce4f55..HEAD`). The commits were rebased since: in the current clone they are cf86e2c (board.py, tests/test_board_limits.py, .taskcheck) and c9ef9db (dashboard/web/src: agents.ts, store.ts, board.ts, app.ts, styles.css) on top of 0d7b2bb (per .git/logs/HEAD). Committed changes only.

Requirements:
- tasks/chore-dashboard.md acceptance criteria (3)
- AGENTS.md (task protocol, Evidence, quality gate)
- Parent instructions: agents.py `limits` contract (`rate_limits`, `clean_limits`, `limit_window`, `limits_line`), dashboard/server.py data flow, chores = `kind: chore`
- Existing code conventions in board.py and dashboard/web

Git range:
- Branch: main
- HEAD: c9ef9dbeecbb7633d373bf92aa9cdd3528068972
- Base/start: 0d7b2bbd04b26b97b77528bb1135c4b0a650c9c7 (rebased; originally 9ce4f55ef5d0956847a86847b8017af6f488eb27)
- Commits reviewed: 2

Review method note: the Bash tool was denied in this session, so `git diff`, `tasks.py verify` and `sh .taskcheck` could not be run. The review is based on reading the current files in full (board.py, tests/test_board_limits.py, .taskcheck, agents.ts, store.ts, board.ts, app.ts, util.ts, styles.css, dashboard/server.py, the agents.py limits functions, tsconfig*.json, package.json and the committed dashboard/app bundle) and the reflog for the commit range. The Angular code could not be compiled. I read it for type and template errors (TypeScript 6 defaults to strict; strictTemplates is not set) and found none: imports are all used and resolve, `LimitsView` is declared before `AgentsView` lists it in `imports`, `input<Limits | null | undefined>()` matches both bindings (`a.status?.limits`, `c.limits`), the `limits[key] as LimitWindow | null | undefined` cast is valid for `keyof Limits`, and the `r.used === null ? ... : Math.min(r.used, 1)` ternaries narrow correctly.

Summary: 0 P0, 1 P1, 0 P2, 2 P3

## P0 Critical

None.

## P1 High

- [ ] **CR-1 | Angular build not committed: dashboard/app still serves the old app (criterion 2 unmet)**
    - File: `dashboard/app/index.html:10`, `dashboard/app/styles-4PWO5ED6.css:1`
    - Category: Correctness
    - Problem: Criterion 2 says "`npm run build` output committed in dashboard/app". The commit message says "(source; build pending)", and dashboard/app has not changed: index.html still loads `main-PS52B5O7.js` and `styles-4PWO5ED6.css`, and that stylesheet has no `.limits`/`.lim*` or `.chores`/`.chore-grid` rules. dashboard/server.py serves only `APP = HERE / "app"`. So the dashboard users run shows no usage windows, still counts chores in the hero progress, and still mixes chores into the required columns. None of the Angular changes reach users, and none of them has been compiled.
    - Why it matters: An acceptance criterion is not met, and the Angular source has never been type-checked or built. It may not compile (I found no errors by reading, but that is not proof).
    - Suggested fix: Run `cd dashboard/web && npm ci && npm run build` with the project's Node/Angular toolchain, fix any compile errors, and commit the regenerated dashboard/app. If no environment allowed to build is available, don't claim the criterion: record it with `tasks.py verify chore-dashboard 2 --skip "<why>"` plus an `assume`, or `hold` the task so a human can build it. Do not run `done` with this criterion ticked.

## P2 Medium

None.

## P3 Low

- [ ] **CR-2 | "Longest chain" next to the required-only progress still counts chores**
    - File: `board.py:325` (also `dashboard/server.py:120` via `B.critical_path(ts)`, shown at `dashboard/web/src/app/app.ts:89`)
    - Category: Correctness
    - Problem: `critical_path(ts)` runs over all tasks, chores included. Both dashboards show it in the same stats line as the required-only counts. Example: all required tasks are done and one chore is still todo. The Angular headline then says "Everything is done." (counts exclude chores), but the stats show "longest chain to go: 1". board.html likewise shows "longest remaining chain: 1 task". A chore with `--deps` on open required work also lengthens the chain by one.
    - Why it matters: This is a small inconsistency in the progress readout that criterion 3 asks to make required-only.
    - Suggested fix: Compute the chain over required tasks only, for example `critical_path({i: t for i, t in ts.items() if not is_chore(t)})` in `render` and in `snapshot`. Alternatively, leave it as is and record an assumption that the chain deliberately includes chores.

- [ ] **CR-3 | Hero can show a chore as "Next up" while the headline says "Nothing ready"**
    - File: `dashboard/web/src/app/app.ts:56`, `dashboard/web/src/app/app.ts:224` (with `store.ts:192` and `store.ts:199-203`)
    - Category: Quality
    - Problem: `counts().ready` now excludes chores, but `next()` = `store.ranked()[0]` still includes them (ranked last). When only chores are ready, the headline reads "Nothing ready, ..." and directly below it the hero shows "Next up <chore>" with "Claim it myself".
    - Why it matters: The two lines contradict each other. The behavior matches `tasks.py next` (chores are offered when no required task is ready), so the wording is the only problem.
    - Suggested fix: Label the hero differently when `isChore(next())` (for example "Optional chore"), or mention ready chores in the headline.

## Review conclusion

Material issues found; fix before completing the task.

The board.html part (criteria 1 and 3 for board.html) looks correct. `limit_rows` and `limits_html` handle malformed, non-finite, expired and negative values, output is escaped, required/chore counts and tables are split, and tests/test_board_limits.py covers both windows, missing limits, malformed input, thresholds, required-only progress and the separate chores section. It is registered in .taskcheck. I could not run it here (no Bash). Criterion 2 is not met until the Angular build is produced and committed (CR-1). The Angular `limitRows`/`counts`/`chores` logic has no automated test, because the web project has no test runner configured. It mirrors the tested Python logic.
