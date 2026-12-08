# Code Review

Date: 2026-12-08

Task: chore-dashboard - token windows in the dashboard

Scope: final code of the task at HEAD, `git diff origin/main..HEAD -- . ':!tasks' ':!reviews'` (board.py, dashboard/server.py, dashboard/web/src/app/{agents,app,board,store}.ts, dashboard/web/src/styles.css, dashboard/app build output, tests/test_board_limits.py, .taskcheck). This is a re-review after the merge of origin/wip/chore-dashboard into main (2b104ea) and the Angular rebuild commit (f7e2770). Committed changes only.

Requirements:
- tasks/chore-dashboard.md acceptance criteria (3) and its recorded assumptions and notes (the unhold note says npm is now allowed, so the agent builds dashboard/app itself)
- AGENTS.md (task protocol, Evidence, quality gate)
- Parent instructions: re-check CR-1, the built bundle against the sources, and the .taskcheck merge resolution
- Existing code: agents.py `limits` contract, tasks.py `kind`, board.py and dashboard/web conventions

Git range:
- Branch: main
- HEAD: f7e27702812a91a0edd81804859beddba9df381b
- Base/start: origin/main e20e46f835220aaf763b264047f5c9c95ad7e93b
- Commits reviewed: 7 (1597e00, b710245, 1fe5666, c2c2770, 7220f81, merge 2b104ea, f7e2770). The code before 7220f81 was reviewed earlier at 0e206fa.
- Uncommitted changes: only untracked `.e2e/` (screenshots) and `__pycache__/`. These are not part of the scope.

## Review method

1. **Delta since the last review (0e206fa).**
   - `git diff 0e206fa 7220f81` outside tasks/reviews changes only tests/test_board_limits.py. It adds `test_longest_chain_ignores_a_longer_chore_chain` and `test_dashboard_snapshot_chain_counts_required_only`.
   - `git diff 0e206fa HEAD -- dashboard/web/src` is empty, so the Angular sources are exactly the ones I reviewed before.
2. **Merge (2b104ea).**
   - `git diff origin/main..HEAD` for board.py and dashboard/server.py contains only this task's changes, applied cleanly on top of main's newer code. The server.py `critical_path` change is identical to the wip version.
   - .taskcheck: compared with origin/main, the only change is that `tests/test_board_limits.py` is added at the end of the loop list. Main's whole list is kept, including `tests/test_board_branch.py`, and the `test_publish.sh` tail is unchanged. The resolution is correct.
3. **Build (f7e2770).**
   - dashboard/app/index.html now references `styles-O6A4EDET.css` and `main-AGAXBZRZ.js`. Both files are committed, and the old `main-PS52B5O7.js` and `styles-4PWO5ED6.css` are removed. No dangling references remain.
   - I could not rebuild: the sandbox denied `npm run build` in this session. Instead, I checked that the committed bundle contains strings that exist only in the new sources. Each of these appears exactly once in main-AGAXBZRZ.js:
     - agents.ts: `reset, new numbers unknown`, `seven-day`
     - app.ts: `Nothing required ready (a chore is)`, `All required tasks done.`, `Nothing required left`, `not counted in the progress above`
   - The old bundle at origin/main has no `Nothing required` string.
   - The last source commit is c2c2770 (the review-fix headline), and its strings are in the bundle. This shows the bundle was built from the final sources, not from an earlier revision.
   - angular.json changed on main only to add `"analytics": false`, which does not affect the output path.
4. **E2E screenshots (parent's evidence).**
   - .e2e/agents.png: the HEAD @ f7e2770 app shows agent-9's card with "5h ... 82% resets in 2 h 09 min" (amber bar) and "7d ... 31% resets in 71 h 59 min". Cards of agents without limits show no rows.
   - .e2e/board2.png: headline "Nothing required ready (a chore is)", progress 7/21 done, 0 ready, a "chores: 1/2 done" stat, and a separate Chores section listing e2e-chore-a and e2e-chore-b, with the chores excluded from the columns and the counts.
   - These show criteria 2 and 3 working in the built Angular app.
5. **Tests.** `python3 -I tests/test_board_limits.py` -> Ran 21 tests, OK (I ran this myself). Running the rest of .taskcheck was denied in this session, so I have not checked the full check myself.

Summary: 0 P0, 0 P1, 0 P2, 0 P3

## P0 Critical

None.

## P1 High

- [x] **CR-1 | Angular build not committed: dashboard/app still serves the old app (criterion 2 unmet)** - RESOLVED
    - File: `dashboard/app/index.html:10`, `dashboard/app/main-AGAXBZRZ.js`
    - Category: Correctness
    - Resolution: f7e2770 commits a fresh `npm run build` output. The bundle contains the new agents.ts and app.ts strings, including the c2c2770 review-fix headline, and index.html references the new hashed files. The parent reports a build without errors or warnings, which means the TS compiled. The E2E screenshots show the usage windows, the chores-excluded progress and the Chores section in the served app. Caveat: my own byte-for-byte rebuild comparison was blocked by sandbox permissions, so the match is established by content markers, not by identical hashes.

## P2 Medium

None.

## P3 Low

None. CR-2 and CR-3 from the earlier review are still resolved, and the code they touch is unchanged since 0e206fa.

## Review conclusion

No material issues found.

CR-1 is resolved. The merge kept main's .taskcheck test list and added tests/test_board_limits.py. The committed dashboard/app bundle matches the final sources. The parent still has to record criterion 2 as verified (it is currently marked skipped) with the build and E2E evidence, and run the full `.taskcheck` before `done`.
