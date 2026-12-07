# Fix Report

Date: 2026-12-07

Task: chore-dashboard - token windows in the dashboard

Scope: current task; approved findings CR-2 and CR-3 from reviews/chore-dashboard/review.md (CR-1 excluded by the parent worker)

## Fixed findings

### CR-2 — "Longest chain" next to the required-only progress still counts chores

Files changed:
- `board.py`
- `dashboard/server.py`
- `tests/test_board_limits.py`

Problem:
`critical_path(ts)` ran over all tasks, so open chores made board.html show "longest remaining chain: 1" (and the Angular stats "longest chain to go: 1") when all required tasks were done.

Fix:
`render()` in board.py and `snapshot()` in dashboard/server.py now compute the chain over required tasks only (`critical_path({i: t for i, t in ts.items() if not is_chore(t)})`). `critical_path` already ignores deps that are not in the dict, so a required task that depends on a chore is still handled. Added the regression test `BoardHtml.test_longest_chain_counts_required_only`: with all required tasks done and two chores open, board.html shows "longest remaining chain: <b>0</b>". The old code would have printed 1 there.

Validation:
- `sh .taskcheck` (runs tests/test_board_limits.py among others) — Pass

### CR-3 — Hero can show a chore as "Next up" while the headline says "Nothing ready"

Files changed:
- `dashboard/web/src/app/app.ts`

Problem:
When only chores were ready, the headline said "Nothing ready" while the hero showed a chore under "Next up". When all required tasks were done but chores were still open, the headline said "Everything is done." and the hero said "Nothing left".

Fix:
- The headline says "Nothing required ready (a chore is)" when no required task is ready and `next()` (that is, `store.ranked()[0]`) is a chore (`isChore`, now imported from store.ts).
- When all required tasks are done, the headline says "All required tasks done." if chores remain open (`choresDone < chores`). Otherwise it still says "Everything is done."
- The hero label in that branch is "Nothing required left" if chores remain open, otherwise "Nothing left". The template uses `>` instead of `<` so the Angular HTML parser has nothing to trip on.

Validation:
- TypeScript/Angular could not be compiled here (npm not permitted). I checked the types by reading: `next()` is `Task | null`, the `n && isChore(n)` guard narrows it to `Task`, `isChore` takes `Pick<Task, 'kind'>`, and `counts()` already has `chores`/`choresDone` as numbers.
- `sh .taskcheck` — Pass (it does not cover the Angular source)

## Not fixed

### CR-1 — Angular build not committed (dashboard/app)

Status:
Out of scope

Reason:
The parent worker excluded it. npm is not permitted in this environment, and dashboard/app was left untouched. The CR-3 change is in the Angular source only, so the served bundle still needs a build too.

## Validation summary

Focused tests:
- tests/test_board_limits.py, including the new test, run via `sh .taskcheck` — Pass

Full test suite:
- `sh .taskcheck` (all registered test files plus tests/test_publish.sh) — Pass, no output

Lint/type-check/build:
- Not run: the Angular build/type-check needs npm, which is not permitted here

`.taskcheck`:
- Pass

Remaining unresolved findings:
1 (CR-1, out of scope for this fixer)

## Final status

All validated findings fixed and validation passed.
