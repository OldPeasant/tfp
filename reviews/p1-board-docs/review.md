# Code Review

Date: 2026-12-08

Task: p1-board-docs - Docs and agent templates for the board on its own branch

Scope: commit 163fcec (the task's only change commit after claim 6302bac); committed changes only

Requirements:
- Task acceptance criteria (`python tasks.py show p1-board-docs`)
- AGENTS.md, README.md, SETUP.md (as changed)
- Actual behaviour in tasks.py (`cmd_board`, `cmd_show`, `cmd_new`, `board_loc`, `board_name`, `stray_tasks`, `publish_board`, `publish`, `cmd_freeze`/`set_frozen`/`frozen`, `cmd_done`, `dirty`), dashboard/taskedit.py, dashboard/server.py, agents.py, board.py
- Parent agent instructions (docs-only change; check every claim against the code)

Git range:
- Branch: main
- HEAD: 163fcecabfe54ff2bb00bd4a6b4edcd0f3fe077e
- Base/start: c008b85
- Commits reviewed: 1 (163fcec)

Summary: 0 P0, 0 P1, 2 P2, 2 P3

## Verified claims (no finding)

- `python tasks.py board where` prints `board on branch origin/board` (or `board` without a remote) / `board on main (tasks/): not migrated` (tasks.py:906-908; `main` is `code_branch()`). Matches README.
- `board init` refuses a dirty clone and unpushed commits, moves `tasks/` with one commit on each side pushed with `--atomic`, and prints `MIGRATED: ...` (tasks.py:909-948). Matches README step 3 and the "one commit on each side" text.
- `show` prints the task file from the board on both layouts (tasks.py:951-954, via `load()`).
- On a migrated board `new` publishes the task to `board` itself and prints `created <id> on branch origin/board` (tasks.py:959-975). Matches AGENTS.md step 7 and README.
- `done` refuses a branch with a `tasks/` folder on a migrated board (`stray_tasks()` at tasks.py:1559, also in `publish_board` at 884-885), chores included (the check runs before `done_chore`).
- `taskedit.py` routes through `T.publish`, which goes to `publish_board` on a migrated board (tasks.py:558-559). It keeps protocol fields from the current file, so the `show > t.md` / edit / `taskedit < t.md` round trip works for todo/hold/dropped tasks.
- Freeze-first advice is sound: `set_frozen` writes `tasks/FROZEN`, which `board init` moves with `tasks/`. After migration, `frozen()`/`set_frozen` read and write it on the board (tasks.py:649-681), so `unfreeze` after `board where` (README step 4) removes it from `board`.
- The three templates in templates/claude-agents/ match .claude/agents/ exactly (`diff -r`: identical).
- Criterion 3 grep: the only remaining `tasks/<id>` in agent-facing text is AGENTS.md:28, and it describes the unmigrated path only. The runner prompt (agents.py:100) already uses `tasks.py show`. board.py:408 ("notes in `tasks/<id>.md`" in the Needs-a-human panel) is human-facing dashboard text outside this task's `touches`, so it is not a finding here.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | The documented migrated-board `new` flow publishes a claimable skeleton task before its Goal and criteria are written**
    - File: `AGENTS.md:29-31` (also `README.md:225-228`)
    - Category: Correctness
    - Problem: On a migrated board, `cmd_new` pushes the task as `status: todo` straight to `board`, with only the kind template or the empty `GENERIC_TEMPLATE` body (tasks.py:959-966, 991-992). AGENTS.md then tells the agent to fill in Goal and criteria afterwards with `show > t.md` and `taskedit.py`. Until that second push lands, any other agent's `next`/`claim` can take the task if it has no unfinished deps: nothing in `claim` refuses a task with an empty Goal or placeholder criteria. If that happens, `taskedit.py` refuses the edit because the task is `in_progress` (taskedit.py:59-61). On an unmigrated board the documented flow has no such window, because the file is edited locally before it is committed and pushed.
    - Why it matters: A dependency-free follow-up task can be claimed and worked from an empty spec. That is exactly the multi-agent situation this protocol is meant for.
    - Suggested fix: For a migrated board, document a single-push creation: write the complete task (front matter plus Goal/criteria) to a file and run `python dashboard/taskedit.py <id> --create < t.md`, which creates it complete in one push and validates it with `problems()`. Alternatively, tell agents to run `hold` on the new task right after `new` and `unhold` it after the edit. Either way, say why.

- [ ] **CR-2 | Agents are told to run `python dashboard/taskedit.py`, but SETUP's agent permission template does not allow it**
    - File: `AGENTS.md:31`; `SETUP.md:22` (permission template)
    - Category: Integration
    - Problem: SETUP A.5 gives headless agents `"Bash(python tasks.py:*)", "Bash(python3 tasks.py:*)"` and says "anything not allowed is denied without asking". The new step 7 tells agents on a migrated board to run `python dashboard/taskedit.py <id> < t.md`, and that command matches no allow rule in the template. This repo's own `.claude/agent-settings.json` allows `Bash(python:*)`, so the problem does not show up here, but projects set up with SETUP.md hit it. The new SETUP paragraph (SETUP.md:164-168) recommends migrating "before any agent runs" and does not mention the permission.
    - Why it matters: On a migrated board, an agent that follows AGENTS.md cannot write the Goal and criteria of a task it creates. The task stays a skeleton on the board (see CR-1).
    - Suggested fix: Add `Bash(python dashboard/taskedit.py:*)` and `Bash(python3 dashboard/taskedit.py:*)` to the SETUP A.5 allow list, or say in the new SETUP paragraph that migrated projects must allow it.

## P3 Low

- [ ] **CR-3 | Scratch file `t.md` is written in the repository root**
    - File: `AGENTS.md:31`; `README.md:186`, `README.md:227`
    - Category: Quality
    - Problem: The suggested `python tasks.py show <id> > t.md` creates an untracked file in the agent's working tree. `dirty()` ignores untracked files (tasks.py:533-534), so nothing warns about it, and a later `git add -A` in a code commit carries `t.md` to main through `done`.
    - Why it matters: Agents commonly commit with `git add -A`, so stray task copies can end up in the published code.
    - Suggested fix: Use a path outside the repository (for example `/tmp/<id>.md`), or tell agents to delete `t.md` after the edit.

- [ ] **CR-4 | Step 7's last sentence was not rewrapped**
    - File: `AGENTS.md:32`
    - Category: Quality
    - Problem: The `--touches ...` sentence is one line of about 170 characters, while the surrounding text wraps at about 110.
    - Why it matters: It makes AGENTS.md, which every agent reads first, harder to read, and it is inconsistent with the rest of the file.
    - Suggested fix: Rewrap the line to match the rest of step 7.

## Notes

- `tests/test_board_docs.py` is untracked in the working tree (it is not part of 163fcec and not listed in `.taskcheck`). It was not reviewed as part of this scope. If it is meant to stay, the parent worker should commit it and add it to `.taskcheck`.
- No acceptance-criterion evidence has been recorded yet (`show` lists all three criteria unticked). That is expected at this stage, not a finding.

## Review conclusion

Material issues found; fix before completing the task. CR-1 and CR-2 mean the documented migrated-board `new` workflow can fail for agents in practice, even though every command name, output string and `done` refusal in the new text matches tasks.py.
