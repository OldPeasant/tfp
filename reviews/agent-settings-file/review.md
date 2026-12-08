# Code Review

Date: 2026-12-08

Task: agent-settings-file - Separate settings for agents, so a human's Claude session in the same checkout isn't bound by them

Scope: `git diff d651efd 7e2ab0f` (single task commit 7e2ab0f; the claim commit 1da361d only touches task state)

Requirements:
- tasks/agent-settings-file.md (acceptance criteria and recorded assumptions in Notes)
- AGENTS.md
- SETUP.md / README.md (existing documentation conventions)
- Parent instructions (do not run `.taskcheck` or `claude`)

Git range:
- Branch: main
- HEAD: e71cc81133d19c4b817f60e5bb4a8a198cd3e7a8 (later commits after 7e2ab0f touch only `tasks/`)
- Base/start: d651efd
- Commits reviewed: 1 (7e2ab0f)

Summary: 0 P0, 0 P1, 1 P2, 0 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | Testbed setup docs still tell humans to create the agents' rules as `.claude/settings.json`**
    - File: `testbed/README.md:33`, `testbed/README.md:39`, `testbed/project/README.md:33`
    - Category: Integration
    - Problem: After this change, SETUP.md step 5 says the agents' rules belong in `.claude/agent-settings.json` and explicitly warns "Don't put the agents' rules into `.claude/settings.json`: a `deny` there would bind every human's Claude too". The testbed instructions, which per `testbed/README.md` step 1 are still an open, to-be-done human step for the demo repos, still instruct committing `.claude/settings.json` with "TFP's base list (SETUP.md A.5)" (which now contains the hard `git push` deny) and say `agents.py` passes that file with `--settings`. The recorded assumption leaves this to the testbed owners because `testbed/` is outside `touches`, but no follow-up task exists for it.
    - Why it matters: A human following the testbed docs will set up fresh demo repos the legacy way, recreating exactly the problem this task fixes (the push deny binds the human's interactive Claude in that checkout), and will get the rename hint on every `agents.py start`. The documentation no longer matches the configuration it describes.
    - Suggested fix: File a follow-up task (or chore) touching `testbed/README.md` and `testbed/project/README.md` to name `.claude/agent-settings.json`, or update both files within this task if the parent decides it is in scope.

## P3 Low

None.

## Notes (not findings)

- Verified: `default_cmd()` (agents.py:360-370) returns the `agent-settings.json` command when that file exists, falls back to `.claude/settings.json` with a single-line rename hint, and exits with a clear message otherwise; it is only used for the default path, so `--cmd`, `AGENT_CMD` and `--yolo` are unaffected (consistent with the recorded assumption). Because `cmd_start` already refuses uncommitted or unpushed state before this check, a file present in the human's checkout is also present in the agents' fresh clones.
- Verified: `.claude/agent-settings.json` has `Bash(git push:*)` under `deny`; TFP's own `.claude/settings.json` is removed (it held only agent rules).
- Verified: SETUP.md step 5 and phase E, and README step 5, describe the new file; the sentence "It also applies to Claude in your own clone..." is gone and replaced with the current behavior.
- `python3 -I tests/test_agent_settings.py` -> 7 tests OK (run by the reviewer). The test is added to `.taskcheck`.
- Criterion 6 (live `agents.py start 1` push denial plus an unblocked interactive session) has no recorded evidence yet (`tasks.py verify` shows all criteria unchecked). It must be executed as named or marked skipped with a reason before `done`; it is not claimed, so it is not a finding here.

## Review conclusion

Material issues found; fix before completing the task. (One P2 documentation-integration gap; it may be resolved either in this task or by filing a tracked follow-up task.)
