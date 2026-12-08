# Code Review

Date: 2026-12-08

Task: agent-settings-file - Separate settings for agents, so a human's Claude session in the same checkout isn't bound by them

Scope: `git diff d651efd 6677dca -- . ':!tasks' ':!reviews'` (final code, revision 6677dca). Re-review after the earlier review on 7e2ab0f; the only code change since then is the test-writer's `StartCommand` test class in `tests/test_agent_settings.py` (commit 6677dca). Commit 008bdf2 touches only `tasks/`.

Requirements:
- tasks/agent-settings-file.md (acceptance criteria and recorded assumptions in Notes)
- tasks/testbed-agent-settings.md (follow-up filed for the earlier CR-1)
- AGENTS.md
- SETUP.md / README.md (existing documentation conventions)
- Parent instructions (re-review the final code; do not run `.taskcheck` or `claude`; criterion 6 will be skipped with a reason)

Git range:
- Branch: main
- HEAD: 6677dca
- Base/start: d651efd
- Commits reviewed: 2 code commits (e71cc81 implementation, 6677dca tests); the others in the range touch only `tasks/` or `reviews/`
- Uncommitted changes: only the untracked `.scratch/` directory, which is outside the scope

Summary: 0 P0, 0 P1, 0 P2, 0 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None open. The earlier finding's disposition is below.

- [x] **CR-1 (earlier review, 7e2ab0f) | Testbed setup docs still tell humans to create the agents' rules as `.claude/settings.json`**
    - File: `testbed/README.md:33`, `testbed/README.md:39`, `testbed/project/README.md:33`
    - Category: Integration
    - Disposition: Deferred to a tracked follow-up. Task `testbed-agent-settings` (commit 008bdf2) covers it. It touches `testbed/README.md` and `testbed/project/README.md`, depends on `agent-settings-file`, and its acceptance criterion is that both files name `.claude/agent-settings.json`. `testbed/` is outside this task's `touches`, and the legacy fallback with the rename hint keeps testbed repos set up from the old docs working in the meantime. I accept this disposition, so the finding no longer blocks this task.

## P3 Low

None.

## Notes (not findings)

- Implementation, unchanged since the earlier review: `default_cmd()` (agents.py:360-370) returns the `agent-settings.json` command when that file exists. If only `.claude/settings.json` exists, it uses that file and prints a one-line rename hint. If neither exists, it exits with a message that names `--cmd` and `--yolo`. `cmd_start` (agents.py:386) calls it only on the default path, so `--cmd`, `AGENT_CMD` and `--yolo` are unaffected. `cmd_start` already refuses uncommitted or unpushed state before it builds the command, so the file the check finds in the human's checkout is also in the agents' fresh clones.
- `.claude/agent-settings.json` lists `Bash(git push:*)` under `deny`. TFP's own `.claude/settings.json` has been removed. SETUP.md step 5 and README step 5 describe the new file, and the sentence "It also applies to Claude in your own clone..." has been replaced.
- New `StartCommand` tests (6677dca): they run `agents.main()` in-process against a scratch bare remote and clone in a temp dir. Only the `agents.py run` runner launch is intercepted, and the git calls go through, so they exercise the real `cmd_start` preconditions and command selection. They cover these cases:
    - the default command with `agent-settings.json`;
    - the legacy fallback, where every runner gets `settings.json` and the hint is printed once per start, not once per agent;
    - bypass via `--cmd`, `AGENT_CMD` and `--yolo`, and `--cmd` taking precedence over `AGENT_CMD`;
    - the missing-file exit, which creates no clone.

  The tests use `mock.patch.dict` and `addCleanup` to restore `os.environ` and cwd, and everything is written under the temp dir, which is removed afterwards. No `claude` is launched. Together with the earlier unit tests they cover criterion 5 at both the unit level and the `start` level.
- I ran `python3 -I tests/test_agent_settings.py`: 14 tests OK in 0.38 s. Afterwards the working tree was unchanged apart from the pre-existing untracked `.scratch/`. The test file is listed in `.taskcheck`. I did not run `.taskcheck` itself (parent instruction).
- Criterion 6 (a live `agents.py start 1` push denial plus an interactive session that is not blocked) cannot be run here because running `claude` needs approval. The parent plans to mark it skipped with a reason. Under AGENTS.md "Evidence" that is the correct handling, as long as an `assume` entry records what was relied on instead: the `deny` rule in the agents' file and Claude Code's not loading `agent-settings.json` by itself. It must not be ticked as verified. `tasks.py verify agent-settings-file` currently shows all six criteria unrecorded, so the parent still has to record criteria 1-5 before `done`.

## Review conclusion

No material issues found.
