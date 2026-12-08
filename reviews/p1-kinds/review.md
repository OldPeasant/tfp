# Code Review

Date: 2026-12-08

Task: p1-kinds - Work item kinds

Scope: `git diff 888536d..HEAD`, excluding `tasks/` and the minified build output in `dashboard/app/` (I only checked that the bundle contains the new kind filter, the kind tag and their styles). Committed changes only. The uncommitted edit to `tests/test_kinds.py` that the test-writer is making at the same time is not part of this review.

Requirements:
- tasks/p1-kinds.md acceptance criteria and its recorded assumptions (no `kind:` line for features, Kind column last, `graph --kind` filters only BOARD.md, template lookup order)
- `origin/next-level:docs/next-level/boards/phase-1-continuous-board.md` (p1-kinds section, D29 decisions) and `docs/next-level/decisions.md` D29
- AGENTS.md, README.md install section, existing code conventions

Git range:
- Branch: main
- HEAD: 692ebaeb1310066ea1122fb777af71b066e0bd49
- Base/start: 888536d11bb4dfb23ea372e35b8644012bad4c0e
- Commits reviewed: 6 (3 implementation commits, 3 `assume:` commits)

Summary: 0 P0, 0 P1, 1 P2, 1 P3

## What was checked

- Criterion 1: `KINDS` matches the seven phase 1 kinds in D29, and `release` is not among them. `parse_text` treats a missing or empty `kind:` as `feature`. `new --kind` refuses unknown kinds before writing anything, including on the migrated-board path, because `new_kind()` runs before `write()`. `--chore` still works as an alias and is refused together with a different `--kind`. `check` reports an unknown kind in a task file, and dashboard edits are refused through `taskedit.py`, which compares `problems()` before and after the edit.
- Criterion 2: `list`, `status` and `graph` accept `--kind`, refuse unknown values, and show the kind (in a column added last in `list` and BOARD.md, and as a label in `status` and the Mermaid nodes). `board.html` labels kinds other than feature and chore. The dashboard has a kind tag on cards, a Kind row in the drawer and a kind selector that applies to the columns, the chores section and the dropped section.
- Criterion 3: all seven templates exist in `templates/kinds/` and start with acceptance criteria. The `investigation` template requires a written finding with evidence, and the `incident` template requires follow-up items. `kind_template` checks the project's own `templates/kinds` first, then the folder next to `tasks.py`, then falls back to the old skeleton.
- Backward compatibility: callers that check the kind (`is_chore` in tasks.py and board.py, the chore ranking in `agents.py`, the progress and critical path in `dashboard/server.py`) only compare against `"chore"`, so the new default of `"feature"` instead of `""` changes nothing for them. `taskedit.py` composes edits from the text, not from the parsed dict, and the editor keeps `kind:` among its extra fields. `split` now keeps any kind other than feature, which matches the old behaviour for chores. Other test suites that replace `- [ ] \n` (for example `tests/test_board_branch.py`) copy only `tasks.py`, so they still get the skeleton. Nothing else calls `cmd_list`, `cmd_status` or `cmd_graph` with a namespace that might lack `kind`.
- I could not run the tests in this session (permission to run commands was denied). The findings below come from reading the code.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | Dashboard kind display and filter have no test; criterion 2 needs browser evidence**
    - File: `dashboard/web/src/app/board.ts:71`, `dashboard/web/src/app/board.ts:141`
    - Category: Tests
    - Problem: `tests/test_kinds.py::test_board_reader_has_kind` checks only that `board.tasks_at` (the server snapshot) carries `kind`. Nothing tests the Angular kind selector, the counts in the selector, the filtering of the columns, chores and dropped sections, the card tag or the drawer row, and the web app has no test setup. `python tasks.py verify p1-kinds` currently shows no evidence recorded for any criterion.
    - Why it matters: Criterion 2 explicitly says the dashboard "can filter by it". A passing Python suite does not show that the built bundle filters correctly (AGENTS.md "Evidence": a unit suite is not evidence for a browser criterion).
    - Suggested fix: Before ticking criterion 2, run the dashboard (`dashboard/server.py` serving the committed `dashboard/app` bundle) against a board with several kinds. Check in a browser that the selector filters the columns and the chores section and that the tags and drawer row appear, and record that with `verify`. If no browser is available, mark the dashboard part as skipped with a reason instead of claiming it.

## P3 Low

- [ ] **CR-2 | The README install step does not copy `templates/kinds`, so standard installs silently get no kind templates**
    - File: `README.md:36` (with `tasks.py:1010-1018`)
    - Category: Integration
    - Problem: The install step copies `tasks.py`, `agents.py`, `board.py` and other files, but not `templates/kinds/`. `kind_template` then silently uses the generic skeleton, so `new --kind investigation` in such a project has none of the criteria that criterion 3 describes. The task records this as a deliberate deferral to p1-board-docs or p1-living-spec, but neither task currently lists it.
    - Why it matters: The per-kind starting criteria, which criterion 3 is about, only exist in projects that happen to copy the folder, and nothing tells the user it is missing.
    - Suggested fix: Add `templates/kinds` to the README copy step (one line). Or make sure the follow-up task (p1-board-docs or p1-living-spec) names it explicitly, for example by adding it to that task's notes.

## Review conclusion

No material issues found. Before ticking criterion 2, record evidence for the dashboard part from a real browser run (CR-1).
