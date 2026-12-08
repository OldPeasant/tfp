# Code Review

Date: 2026-12-08

Task: p1-board-docs - Docs and agent templates for the board on its own branch (review round 2, final code)

Scope: the whole task diff `git diff 6302bac HEAD -- . ':!tasks' ':!reviews'`, committed changes only. Round 1 (commit 163fcec) found CR-1..CR-4. This round checks the fixes (fixes.md) and looks for new issues, including tests/test_board_docs.py, which is now part of `.taskcheck`.

Requirements:
- Task acceptance criteria (`python tasks.py show p1-board-docs`)
- AGENTS.md, README.md, SETUP.md (as changed)
- What tasks.py and dashboard/taskedit.py actually do (`parse_text`, `problems`, `load`, `board_loc`, `publish`, `publish_board`, `cmd_new`, `write_new`, `kind_template`, `stray_tasks`/`BOARD_EDIT`; taskedit `main`), plus agents.py (`DEFAULT_CMD`)
- reviews/p1-board-docs/review.md (round 1) and reviews/p1-board-docs/fixes.md
- Parent agent instructions

Git range:
- Branch: main
- HEAD: 3cb81f6834107b9c7b3f244acff32aefed36e78d. The parent named 00bb6e0, but the task commits have since been rebased (now 2265577, e1bff35, 64376d2). `git diff 00bb6e0 HEAD` changes only `tasks/` (new chore `board-edit-hint-tmp`, a p1-board-docs assumption), so the reviewed code is identical.
- Base/start: 6302bac
- Commits reviewed: 3 task commits (2265577, e1bff35, 64376d2). The remaining commits in the range are heartbeat, assume and board commits that only touch `tasks/`.
- Uncommitted changes: `tests/test_board_branch.py` (+38 lines, a new test `Migration.test_taskedit_create_puts_a_complete_task_on_board_in_one_push`). It is not in the committed scope. See Notes.

Summary: 0 P0, 0 P1, 0 P2, 2 P3

## Verification of round-1 fixes

- **CR-1 (skeleton task claimable before its Goal exists): fixed.** On a migrated board, AGENTS.md step 7 (lines 29-35) and README "The board on its own branch" now send agents to `python dashboard/taskedit.py <id> --create < /tmp/<id>.md`. I checked this against dashboard/taskedit.py:
  - Required fields: `title` is required (taskedit.py:47-48). `deps:` gets the default `[]` when it is missing (71-72). `touches`, `kind` and `prio` are optional and are passed through. This matches the AGENTS.md list of fields.
  - Deps format: `deps: [a, b]` (as documented) is parsed by `parse_text` (tasks.py:55: strip `[]`, split on `,`, strip). Unknown deps, cycles and dropped deps are refused through `problems()` (taskedit.py:74-78, tasks.py:226-262).
  - Kind: taskedit does not apply a kind template. The docs therefore tell the author to write `kind:` and to fill in the body of `templates/kinds/<kind>.md` themselves. Omitting `kind:` gives `feature` (tasks.py:65), the same result as `new` without `--kind`. An unknown kind is refused by `problems()` (tasks.py:233-234).
  - Protocol fields from stdin (`status`, `owner`, ...) are dropped, and the new task gets `status: todo`, `owner:` (taskedit.py:64-70).
  - An existing id is refused before anything is written (taskedit.py:55-56). On a migrated board this check runs after `T.sync()` and `T.load()`, so it is checked against `origin/board`.
  - Migrated board: `T.DIR` is this process's copy of `board` after `load()` (tasks.py:83-89). `T.publish` goes to `publish_board` (tasks.py:558-559), which makes one commit on `board` and pushes it without force (compare-and-swap). taskedit retries up to 5 times. Main is untouched.
  - Unmigrated board: `--create` also works. `T.publish` commits only `tasks/<id>.md` on top of the upstream branch and pushes it. AGENTS.md still documents `new` there, which has no claim window because the file is edited locally before it is pushed.
  - Run: the new (uncommitted) test `python3 -I tests/test_board_branch.py Migration.test_taskedit_create_puts_a_complete_task_on_board_in_one_push` passed (1 test, OK). It covers exactly one commit on `board`, the fields kept, `status`/`owner` overridden, main unchanged, no `tasks/` in the agent clone, and refusal of an existing id (both a new one and one that came with the migration) with nothing pushed. I could not run a separate scratch-repo run of the unmigrated `--create` path in this sandbox, so that path was checked by reading the code only.
- **CR-2 (allow list): fixed.** SETUP.md A.5 now allows `Bash(python dashboard/taskedit.py:*)` and `Bash(python3 dashboard/taskedit.py:*)` (SETUP.md:22-24), and the new SETUP paragraph points at them (SETUP.md:166-171). The README quick start now also copies `dashboard/taskedit.py` into the project (README.md:39). Without that, the documented command would not exist in a fresh project. taskedit only imports `tasks` from `TASKS_ROOT`/cwd, so the single file is enough.
- **CR-3 (scratch file in repo root): fixed in the docs.** AGENTS.md, README.md and SETUP.md use `/tmp/<id>.md`, and a test guards against `> t.md`/`< t.md` coming back. `tasks.py` `BOARD_EDIT` (tasks.py:807-808) still prints the `t.md` recipe in refusal and drop hints. That is a code change outside this task's `touches`, and the parent has filed it as chore `board-edit-hint-tmp`, so it is not a finding here.
- **CR-4 (rewrap): fixed.** AGENTS.md step 7 (lines 27-37) is wrapped like the rest of the file.

## Other checks (no finding)

- Criterion 1: AGENTS.md intro (lines 3-6) and the three sub-agent templates say to read tasks with `python tasks.py show <id>`. `diff -r templates/claude-agents .claude/agents` shows no differences. Step 7 explains that `new` pushes to `board` itself on a migrated board.
- Criterion 2: README "The board on its own branch" documents `board init`/`board where`, the printed strings (match tasks.py:906-908, 947) and the steps freeze, update clones, init, where, unfreeze. SETUP adds the optional migration with "freeze first".
- Criterion 3: the only `tasks/<id>` left in agent-facing text is AGENTS.md:28, and it covers only the unmigrated path, with the migrated alternative in the same step.
- tests/test_board_docs.py (14 tests, `python3 -I tests/test_board_docs.py` -> OK): static text checks. The checker has its own negative tests (`Checker`), so the doc assertions are not vacuous. It is listed in `.taskcheck` with the same pattern as the other test files. The exact-phrase assertions (for example line 87) are brittle against rewording, but they are deliberate regression guards, not a defect.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | The Chores section still says to create chores with `new --chore`, which leaves the same claimable-skeleton window on a migrated board**
    - File: `AGENTS.md:44`, `AGENTS.md:52-53`
    - Category: Correctness
    - Problem: Round-1 CR-1 was fixed only in step 7. The Chores section tells agents to file chores with `python tasks.py new <id> "<title>" --chore` and, while working on a required task, to "write them down as chores (`new --chore`)". On a migrated board this pushes a `status: todo` chore with only the template body straight to `board` (tasks.py:959-966), so another agent can claim it before its criteria are written. The same text says chores need "concrete acceptance criteria".
    - Why it matters: The impact is lower than for required tasks, because `next`/`claim` offer chores only when no required task is ready. But it is the same flow the step-7 fix removed, and agents follow the Chores section literally.
    - Suggested fix: In the Chores section, add one sentence pointing to step 7 for migrated boards (`kind: chore` in the front matter, then `taskedit.py <id> --create`).

- [ ] **CR-2 | Headless agents may not be able to write the documented `/tmp/<id>.md` scratch file**
    - File: `AGENTS.md:31-34`
    - Category: Integration
    - Problem: Agents run with `--permission-mode acceptEdits --settings .claude/agent-settings.json` (agents.py:77), and SETUP A.5 says anything not allowed is denied without asking. In Claude Code, acceptEdits auto-accepts file writes only inside the working directory, so the Write tool on `/tmp/<id>.md` needs a permission that a `-p` agent cannot get. Writing it through Bash (`python tasks.py show ... > /tmp/...` or a `cat` heredoc) may still work through the `tasks.py`/`cat` allow rules. I did not run a headless agent to confirm either way.
    - Why it matters: If the write is denied, an agent on a migrated board falls back to `new`, which brings back the skeleton window that CR-1 removed.
    - Suggested fix: Document a form that needs no scratch file at all, which both the allow list and the working-directory rule accept. Pass the task on stdin with a heredoc: `python dashboard/taskedit.py <id> --create <<'EOF' ... EOF`. Alternatively, confirm the `/tmp` route in the SETUP E dry run.

## Notes

- `tests/test_board_branch.py` has an uncommitted test (the behavioural test of the documented `--create` flow). It passes, but it is not part of the reviewed commits. If it is meant to be part of the evidence, the parent should commit it (the test-writer report should then cover it).
- `tasks.py` `BOARD_EDIT` still prints the `t.md` recipe. It is tracked as chore `board-edit-hint-tmp`, outside this task's `touches`.
- Not caused by this task: AGENTS.md step 7 tells agents on an unmigrated board to "commit and push" the new task, while the SETUP A.5 template denies `git push`. The wording ("commit, push") predates this task.

## Review conclusion

No material issues found. Round-1 findings CR-1..CR-4 are resolved, and the documented `taskedit.py <id> --create` flow behaves as described on a migrated board (required title, `[a, b]` deps, kind defaulting and validation, refusal of existing ids, one push to `board`). The two P3 findings are optional doc improvements.
