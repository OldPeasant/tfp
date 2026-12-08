# Code Review

Date: 2026-12-08

Task: p1-inbox - Inbox status and human confirmation

Scope: re-review of the task commits in `git diff 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329..0a23b7c`, at revision 0a23b7c35deb03a63c732cc794e767d7480f03b4. Excluded: heartbeat, `assume:` and claim commits, and other tasks' commits that landed in the range (p1-living-spec: AGENTS.md, README.md, SETUP.md, templates/). I looked closely at the fix commits f9bf5da and f43b22c (`git diff 10d4969 0a23b7c`) and checked each against the findings CR-1..CR-7 of the previous review. I also re-read the inbox code in `tasks.py` in full (`give_back`, `cmd_drop`, `cmd_undrop`, `closed_time`, `dedup_match`, `accept_fields`, `cmd_propose`, `seen_again`, `cmd_triage`, `cmd_inbox`, `cmd_accept`, `cmd_merge`, `cmd_close`) and the `update()` / `publish()` / `publish_board()` paths they use. The working tree was clean at 0a23b7c during the review (only the untracked `.scratch/`).

Requirements:
- `tasks/p1-inbox.md` acceptance criteria 1-5 and its recorded assumptions
- `origin/next-level`: `docs/next-level/decisions.md` (D13, D26), `docs/next-level/05-operations-loop.md` ("Finding floods"), `docs/next-level/boards/phase-1-continuous-board.md`
- `AGENTS.md`, existing `tasks.py` / `board.py` / dashboard conventions
- previous review `reviews/p1-inbox/review.md` (CR-1..CR-7) and `reviews/p1-inbox/fixes.md`

Git range:
- Branch: main
- HEAD: 0a23b7c35deb03a63c732cc794e767d7480f03b4
- Base/start: 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329
- Commits reviewed: 7 task commits (387b4d9, 68963ad, 55aebe1, 10d4969, f9bf5da, f43b22c, 0a23b7c) plus 4 `assume:` board commits

Summary: 0 P0, 0 P1, 0 P2, 1 P3

## Earlier findings

Each earlier finding is resolved correctly:

- **CR-1 (commands that took an item out of the inbox without `accept`): resolved.**
    - `give_back` refuses inbox items twice: once before `save_work`, and again in the compare-and-swap guard, even with `--force`. That covers `release`, `hold` (a non-todo item falls through to `give_back`) and `split`.
    - `claim` refuses inbox items too, and `extend` refuses them through `owned_by_me`.
    - `drop` of an inbox item records `closed: dropped: <note>`, a `closed_at` and an empty proposal. `undrop` then sends the item back to the inbox: `update()` sets the field `status=todo` first, and the `extra` hook then overrides it with `INBOX`.
    - The only other places in `tasks.py` that set `status="todo"` are `give_back`, `undrop` and `accept`.
    - Tests: `test_release_and_hold_refuse_inbox_items`, `test_drop_then_undrop_inbox_item_returns_to_inbox`, `test_inbox_item_cannot_be_split_or_extended`.
- **CR-2 (the dedup window slid with every occurrence): resolved.**
    - `drop` stores `closed_at`.
    - For `done` items, `closed_time` uses the latest commit whose message has a line starting with `done: <id> ` or `drop: <id> `. The trailing space stops `a1` from matching `a10`. The `done` messages in `tasks.py` (lines 1559 and 1607) match this format.
    - The last resort skips `seen:` commits.
    - Tests: `test_occurrence_on_done_item_does_not_extend_its_window`, `test_done_window_uses_this_items_done_commit_not_a_longer_id`, `test_done_item_without_done_commit_ignores_occurrence_commits`, `test_dropped_plan_task_dedups_from_its_drop_time`. They run on both board layouts, except the hand-made-file test, which skips the migrated layout for a stated reason.
- **CR-3 (unquoted triage reason in the printed command): resolved.**
    - The `confirm:` line quotes ids, the merge target and the reason with `shlex.quote`.
    - The `none yet` line prints ids without quoting. That is safe: `propose` validates ids against `[a-z0-9-]`.
- **CR-4 (dashboard treated inbox items as todo tasks): resolved.**
    - `offersFor` has an `isInbox` branch that offers only edit and assume.
    - `graph.ts` filters inbox items out of the dependency graph.
    - The bundle was rebuilt: `index.html` loads `main-JRQGLZV5.js`, and the bundle diff shows only renamed minified symbols around the inbox code.
- **CR-5 (a failing push reported as a lost race): resolved.** `cmd_propose` calls `push_failed` after 5 failures that were not lost races. Tests cover both a push to a missing remote and a refused push.
- **CR-6 (deps off the plan, merge proposal into a dropped item): resolved.**
    - `accept_fields`, used by both `accept` and `triage accept`, refuses deps that are in the inbox or dropped.
    - `triage merge` refuses a dropped target, the same rule `merge` applies.
- **CR-7 (small leftovers): resolved.**
    - `last_seen` is parsed and shown by `inbox`.
    - The TRIAGE note is now split off by removing the stored proposal text from the start of the line, so a reason that contains ` -- ` stays whole.
    - Occurrences start at 1.
    - The race test `test_concurrent_proposes_of_one_signature_make_one_item` uses a pre-push hook to make the push really lose the race.
    - The module docstring now describes the dashboard coverage accurately.

## Acceptance criteria

1. `propose` creates an `inbox` item. `next` and `claim` never offer one (also with `--force`), and no other command now moves an item to `todo` except `accept`: met.
2. A signature on an open or recently closed item records an occurrence instead of a new item. The check runs on the freshly synced board inside the retry loop, and the race test covers concurrent proposes: met.
3. `triage accept|merge|close` stores the one-line proposal and a TRIAGE history line: met.
4. `inbox`, `accept` (with overrides), `merge` and `close --reason` work. Closed items keep their reason, and dedup honours it: met.
5. `BOARD.md`, `board.html` and the dashboard show the inbox separately, with its size: met.

Validation run for this review, at 0a23b7c:
- `python3 -I tests/test_inbox.py`: `Ran 69 tests ... OK`
- `python3 -I dashboard/test_dashboard.py`: `OK`

`python tasks.py verify p1-inbox` still shows all five criteria unverified. The parent worker records that evidence after the review, so it is not a finding here.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | `undrop` of a merged item leaves the merge on the target, so merging it again counts its occurrences twice**
    - File: `tasks.py:1898-1904` (`cmd_undrop` extra), `tasks.py:2197-2206` (`cmd_merge` extra)
    - Category: Correctness
    - Problem:
        - `merge a2 a1` copies a2's signatures to a1 and raises a1's `occurrences` by a2's count. It also appends a `MERGED` line to a1.
        - `undrop a2` (supported and tested in `test_undrop_merged_item_returns_to_inbox`) puts a2 back in the inbox, but it only clears fields on a2. a1 keeps the copied signatures and the added occurrences.
        - If a human then merges a2 into a1 again, `occurrences = max(a1, 1) + max(a2, 1)` adds a2's count a second time.
        - Until then, the signature sits on both items. `dedup_match` prefers the inbox item, so new occurrences go to a2 and not to a1.
    - Why it matters: occurrence counts sort the inbox ("most seen first") and are the flood signal in 05-operations-loop. An undo followed by a re-merge inflates them, and nothing on a1 shows that the merge was undone.
    - Suggested fix: when undropping an item with `merged_into`, either subtract its occurrences from the target and append an "unmerged" note there, or document that `undrop` does not undo the target side, and have `merge` skip occurrences already counted on the target (for example, by recording the merged ids). Add a test for merge, undrop, then merge again.

## Review conclusion

No material issues found. Every earlier finding (CR-1..CR-7) is fixed correctly and covered by tests, and all five acceptance criteria are met at 0a23b7c. The one new finding (P3) is a minor bookkeeping gap on an undo path and does not block completion.
