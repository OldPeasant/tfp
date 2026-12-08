# Code Review

Date: 2026-12-08

Task: p1-inbox - Inbox status and human confirmation

Scope: `git diff 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329..HEAD`. The task commits were rebased while the review ran (5a36bdd/b08c6f9 became 89231dc/0344acc, and 88de64f was added). Apart from `.taskcheck`, which now runs `tests/test_inbox.py`, the code is identical to b08c6f9: `git diff b08c6f9 HEAD` shows only the `.taskcheck` change in the reviewed files. Built bundle files in `dashboard/app` were checked only for having been rebuilt. Uncommitted edits to `tests/test_inbox.py` that appeared in the working tree during the review (the test-writer runs in parallel) are not part of this review.

Requirements:
- `tasks/p1-inbox.md` acceptance criteria 1-5
- `origin/next-level`: `docs/next-level/decisions.md` (D13, D26), `docs/next-level/05-operations-loop.md` ("Finding floods", "closing reasons that stick"), `docs/next-level/boards/phase-1-continuous-board.md` (p1-inbox, p1-triage-agent, p1-dep-scan)
- `AGENTS.md`, existing `tasks.py` / `board.py` / dashboard conventions

Git range:
- Branch: main
- HEAD: 88de64f990aca31b61a6a997774bdc2c2708425f
- Base/start: 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329
- Commits reviewed: 7 (4 `assume:` board commits, 89231dc CLI/board.py/tests, 0344acc dashboard, 88de64f `.taskcheck`)

Summary: 0 P0, 0 P1, 3 P2, 4 P3

All five acceptance criteria are met:
- `propose` creates the inbox item and publishes it through `publish()` / `publish_board()`.
- `next` and `claim` (including `--force` and claim without an id) never offer an inbox item.
- Dedup runs on the freshly synced board inside the retry loop, so two concurrent proposes with the same signature end up as one item plus one occurrence: the losing push retries and finds the winner.
- `triage` stores a one-line proposal. `inbox`, `accept`, `merge` and `close` work on both the unmigrated board and the migrated `board` branch, through the `update()` compare-and-swap. `merge` commits both files in a single commit.
- `BOARD.md`, `board.html` and the dashboard show the inbox separately, with its size. The dashboard bundle was rebuilt: `index.html` points to the new `main-AF5HQMZJ.js` and `styles-3VARZ2HC.css`, and both contain the inbox markup.

Free-text inputs pass through `one_line()`, so no newline can inject into the front matter. Commas in signatures are refused. Ids are validated. Everything rendered to HTML is escaped.

I ran `python3 -I tests/test_inbox.py` twice. The first run had 2 failures and the second run passed (53 tests). The count shows the working-tree file was already being changed by the test-writer, so the first failures can't be attributed to the reviewed revision.

The findings below are gaps around the edges.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | Existing commands still move an inbox item onto the plan without `accept`**
    - File: `tasks.py:1744` (`give_back` guard), `tasks.py:1885` (`cmd_undrop`)
    - Category: Correctness
    - Problem: `claim` now refuses inbox items, but other commands still turn one into `todo` without `accept`:
        - `release --force <inbox-id>`: with force, `give_back`'s guard does no status check, and `update(..., status="todo")` makes the item claimable.
        - `hold --force <inbox-id>` sets it to `todo` + hold. A later `unhold` then makes it claimable.
        - `drop <inbox-id>` followed by `undrop`: `cmd_drop` accepts inbox items, and the new `undrop` extra sends an item back to the inbox only when `closed` is set. A plain dropped inbox item therefore comes back as `todo`.
      The new `undrop` comment says "only `accept` puts it on the plan", but this path contradicts it.
    - Why it matters: D13/D26 say findings "go to the inbox, never straight to todo" and need a human's confirmation. `release --force` is a command agents are told to use ("Use --force for someone else's task"), and the follow-up p1-triage-agent will rely on accept/merge/close being the only way out of the inbox.
    - Suggested fix: have `give_back` refuse items whose status is `inbox` (even with `--force`), the same way the `claim` guard does. In `cmd_drop`, either refuse inbox items (point to `close --reason`) or record them as closed, so that `undrop` returns them to the inbox. Add tests for `release --force` and for drop followed by undrop on an inbox item.

- [ ] **CR-2 | The dedup window for done and dropped items slides with every new occurrence**
    - File: `tasks.py:1934-1943` (`closed_time`), `tasks.py:2045-2051` (`seen_again`)
    - Category: Correctness
    - Problem: For an item without `closed_at` (a `done` task, a task dropped with `drop`, a merge target), `closed_time` uses the time of the last commit that touched `tasks/<id>.md`. `seen_again` commits a change to that same file every time it records an occurrence. A signature that comes back at least once every `TASK_DEDUP_DAYS` therefore matches the done item forever and never opens a new inbox item. Items closed with `close` (which have `closed_at`) do expire after 30 days, so the two kinds of closed item behave differently. The docstring of `dedup_match` promises "closed most recently within TASK_DEDUP_DAYS". Later edits such as `verify` or a confirmed assumption also reset the window.
    - Why it matters: Take a finding for a fix marked `done`. If the scanner keeps reporting it, for example because the fix was incomplete or the dependency regressed, every report is quietly recorded as an occurrence on the done task. Nothing reaches the inbox for a human to see. This is the opposite of what dedup should do for security findings (D26).
    - Suggested fix: Use the time the item actually closed. Options: set `closed_at` when `done` or `drop` runs, or find the commit whose subject is the `done:`/`drop:` event for the task (`git log --grep`) instead of the last commit touching the file. Add a test where the dedup window has passed for a done item that has later occurrences.

- [ ] **CR-3 | The `confirm:` command printed by `inbox` puts an unquoted triage reason into a shell line**
    - File: `tasks.py:2113-2114`
    - Category: Security
    - Problem: For a close proposal, `cmd_inbox` prints `python tasks.py close <id> --reason "<reason>"` and inserts the stored reason verbatim inside double quotes. The reason is written by the triage agent (p1-triage-agent), which reads untrusted finding text such as scanner advisories or ops findings. A reason containing `"`, `` ` `` or `$(...)` produces a line that, when a human pastes it as the output intends, breaks the quoting or runs a command substitution in the shell.
    - Why it matters: The output is a ready-to-run command for the human confirming the proposal, built from data that came from outside, through an agent.
    - Suggested fix: build the suggested command with `shlex.quote()` for the reason (and the ids), or print only `python tasks.py close <id> --reason ...` and show the reason on its own line.

## P3 Low

- [ ] **CR-4 | The dashboard treats inbox items as normal todo tasks outside the inbox section**
    - File: `dashboard/web/src/app/actions.ts:357-364`, `dashboard/web/src/app/graph.ts:55-66,88-96`
    - Category: Integration
    - Problem:
        - `offersFor` has no `inbox` branch, so the drawer of an inbox item falls through to the todo branch. It offers "Claim anyway" (refused by `claim`), "hold" (refused by `give_back`: not owned), "drop" (which leads to the CR-1 drop and undrop path), and none of accept/merge/close.
        - The dependency graph still draws every inbox item as a node, captioned "waits for " with an empty list (`sub()`), and the graph legend has no inbox entry. `board.html` and `BOARD.md` already leave inbox items out of the graph.
    - Why it matters: These actions fail or mislead, and the graph is inconsistent with the separate inbox section that the criterion asks for.
    - Suggested fix: add an `inbox` branch to `offersFor` (at least no claim/hold; a hint to run `tasks.py inbox`), and filter `isInbox` out of the graph layout.

- [ ] **CR-5 | `propose` reports a persistent push failure as a lost race (BUSY)**
    - File: `tasks.py:2033-2037`
    - Category: Quality
    - Problem: After 5 failures that are neither refusals nor lost races (network errors, a persistent GH006), `cmd_propose` exits with `BUSY ... lost the push race`. `cmd_new` (`tasks.py:982-985`) and `update()` report such failures through `push_failed()` instead. `RACE_HINT` is what `agents.py` treats as "retry".
    - Why it matters: A scanner import (p1-dep-scan) or the runner would keep retrying a remote that does not work, and the failure is never recorded as a push failure.
    - Suggested fix: do what `cmd_new` does: `if not lost_race(): push_failed(...)` before the BUSY exit.

- [ ] **CR-6 | `accept` and `triage accept` take deps on inbox or dropped items; `triage merge` accepts a dropped target that `merge` then refuses**
    - File: `tasks.py:1985-1986` (`accept_fields`), `tasks.py:2079`
    - Category: Correctness
    - Problem: `accept_fields` only checks that each dep exists. An accepted task can depend on an item that is still in the inbox, which can never become `done` without its own `accept`, so the task waits with no visible reason. It can also depend on a dropped item, which makes the task an orphan as soon as it is accepted. `cmd_triage` allows a merge proposal into a dropped item, but `cmd_merge` refuses exactly that, so the human confirmation fails.
    - Suggested fix: refuse deps whose status is `inbox` or `dropped` in `accept_fields`, and apply the "not dropped" rule from `merge`'s guard in `triage merge`.

- [ ] **CR-7 | Small leftovers: `last_seen` is never read; the TRIAGE note regex misparses reasons containing ` -- `; the tests miss the race and the dashboard**
    - File: `tasks.py:2047`, `tasks.py:2104`, `tests/test_inbox.py:1-7`
    - Category: Tests
    - Problem:
        - `seen_again` writes a `last_seen:` field that `parse_text`, the CLI and the dashboard never read.
        - In `cmd_inbox`, the TRIAGE regex treats the first ` -- ` in a close reason as the start of the note.
        - The committed tests do not cover concurrent `propose` calls with the same signature (the compare-and-swap dedup), dedup onto a done item (the `closed_time` git-log path), or the dashboard. The module docstring nevertheless says the "dashboard snapshot" is covered.
    - Suggested fix:
        - Drop `last_seen` or show it (e.g. in `inbox`).
        - Store the note in a field or use a separator that `one_line` text can't contain.
        - Add a race test (two proposes from different clones) and a done-item dedup test, and correct the docstring.

## Review conclusion

Material issues found; fix before completing the task. No acceptance criterion is broken. CR-1 (commands outside `claim` still take an item out of the inbox without `accept`) and CR-2 (the dedup window slides for done items) weaken the D13/D26 guarantees the task introduces, and CR-3 is a small injection risk. All three should be fixed or explicitly dispositioned before `done`.
