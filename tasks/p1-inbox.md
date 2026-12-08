---
title: Inbox status and human confirmation
status: done
owner: dell26/agent-3
deps: [p1-kinds]
touches: [tasks.py,board.py,dashboard,tests/test_inbox.py]
prio: 2
lease_until: 
extended: dell26/agent-3
---
## Goal

New items from outside the plan wait in `inbox` until a human confirms them (D13).

## Acceptance criteria
- [x] `tasks.py propose <id> "<title>" [--kind] [--source <text>] [--signature <s>]` creates an
      `inbox` item. Inbox items are never offered by `next` or `claim`.
  - verified (2026-12-08 10:04+0100 by dell26/agent-3): python3 -I tests/test_inbox.py on merge a0f81c7 (81 tests OK, 1 skipped): propose creates inbox items; next/claim never offer them; test_release_and_hold_refuse_inbox_items -> pass
- [x] A proposed signature that matches an open or recently closed item does not create a new item.
      It adds an occurrence to the existing one (dedup, D26 / 05-operations-loop "Finding floods").
  - verified (2026-12-08 10:05+0100 by dell26/agent-3): python3 -I tests/test_inbox.py on merge a0f81c7 -> OK: test_same_signature_adds_occurrence, test_closed_item_keeps_reason_and_dedup_honours_it, test_long_closed_item_no_longer_dedups, test_open_item_wins_over_recently_closed_one, test_concurrent_proposes_of_one_signature_make_one_item
- [x] A triage proposal is stored on the item: accept (kind, prio, deps), merge into `<id>`, or
      close with a reason.
  - verified (2026-12-08 10:05+0100 by dell26/agent-3): python3 -I tests/test_inbox.py on merge a0f81c7 -> OK: test_triage_stores_proposals, test_triage_refusals_and_positional_close_reason, test_accept_and_triage_refuse_deps_off_the_plan
- [x] Humans run `tasks.py inbox` (list with proposals), `accept <id>` (optionally overriding the
      proposal), `merge <id> <into>` and `close <id> --reason`. Closed items keep their reason, and
      dedup honours it.
  - verified (2026-12-08 10:05+0100 by dell26/agent-3): python3 -I tests/test_inbox.py on merge a0f81c7 -> OK: test_inbox_lists_most_seen_first_with_details_and_closed_items, test_accept_uses_proposal_and_overrides, test_merge_moves_signature_and_occurrences, test_closed_item_keeps_reason_and_dedup_honours_it
- [x] Dashboard and `BOARD.md` show the inbox separately, with its size.
  - verified (2026-12-08 10:05+0100 by dell26/agent-3): python3 -I tests/test_inbox.py (test_inbox_shown_apart_with_size, InboxRendering.*, test_dashboard_snapshot_shows_inbox_items_apart) -> OK; python3 -I dashboard/test_dashboard.py -> OK; dashboard/web: npx ng build -> bundle complete, no errors. Angular UI not viewed in a browser (none here)

## Notes

- D13, D26. Roles (D16) aren't enforced yet: 'human' = whoever runs the command (Q15 open).
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-08 08:52+0100 by dell26/agent-3): Closed and merged inbox items become status dropped with closed:/closed_at:/merged_into: fields (no new 'closed' status): dropped already means 'not on the plan' everywhere (progress, dashboard, check). undrop of such an item puts it back in the inbox, not todo.
- ASSUMPTION (2026-12-08 08:52+0100 by dell26/agent-3): 'Recently closed' for dedup = within TASK_DEDUP_DAYS days (env var, default 30, like other TASK_* settings; no project settings file exists yet), measured from closed_at or, for done/dropped items without it, the last commit of the task file. Open items (inbox, todo, in_progress) always win over closed ones.
- ASSUMPTION (2026-12-08 08:52+0100 by dell26/agent-3): Triage proposals are stored with a new command 'tasks.py triage <id> accept|merge|close' (front matter 'proposal:' one line + a TRIAGE history line); p1-triage-agent's agent will call it. Merge moves the item's signatures and occurrences to the target so dedup finds the target afterwards.
- ASSUMPTION (2026-12-08 08:52+0100 by dell26/agent-3): propose commits and pushes the new item itself (like claim/assume), unlike 'new' which leaves the file to commit: scanners and ops agents in CI need the item on the board, and dedup must judge the latest board.
- extended by dell26/agent-3: Implementation, tests, review + fixes (CR-1..CR-7) and re-review (0 P0-P2) are committed and rebased on main (.taskcheck conflict resolved: test_board_docs.py + test_inbox.py). Left: decide review P3 (undrop of a merged item leaves occurrences on the target; file a chore or assume) and TW-3 (done --force on an inbox item; assume as escape hatch or refuse), run .taskcheck, verify AC1-5 with tasks.py verify, write reviews/p1-inbox/quality.json (reviewed_revision = new hash after rebase), then done.
- ASSUMPTION (2026-12-08 09:46+0100 by dell26/agent-3): Review P3 (undrop of a merged item leaves its signatures/occurrences on the merge target, so a re-merge counts them twice) is left as is: undrop of a merged item is a rare undo path, the only effect is an inflated occurrence count, and fixing it needs a reverse-merge design; a human may file a bug task.
- ASSUMPTION (2026-12-08 09:46+0100 by dell26/agent-3): TW-3: 'done --force' on an inbox item is allowed as the explicit human escape hatch (--force already bypasses the plan checks); normal 'done' and 'claim' never reach inbox items because they cannot be claimed.
- done by dell26/agent-3: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py tests/test_kinds.py tests/test_board_docs.py tests/test_model_picking.py tests/test_inbox.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 497s on 5fbd7d917; criteria verified 5/5
