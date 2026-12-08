# Test Report

Date: 2026-12-08

Task: agent-settings-file - Separate settings for agents, so a human's Claude session in the same checkout isn't bound by them

Scope: task commit 7e2ab0f on base d651efd (`git diff d651efd 7e2ab0f`), as supplied by the parent worker. On main it is commit e71cc81 (rebased). Measured HEAD is 008bdf2, which adds only a board task file. `git diff --stat 7e2ab0f HEAD -- agents.py .claude tests` is empty. Production/behavior files in scope: `agents.py` (new `default_cmd(root)`, `AGENT_SETTINGS`/`LEGACY_SETTINGS`, `cmd_start` uses `default_cmd`) and `.claude/settings.json` renamed to `.claude/agent-settings.json` (`git push` moved from `ask` to `deny`). `.taskcheck` change: the new test file was added to the check list. The README.md/SETUP.md changes are documentation only and were not tested.

Requirements:
- tasks/agent-settings-file.md acceptance criteria
- AGENTS.md (Evidence and quality gate)
- Parent instructions (extend tests/test_agent_settings.py, do not run .taskcheck or claude)

## Test files changed

- `tests/test_agent_settings.py`

## Tests added or updated

Count: 7 added (new class `StartCommand`). The 7 existing tests are unchanged. The file now has 14 tests.

`StartCommand` runs `agents.main()` in-process with `start ...` inside a scratch repo that has a local bare remote and has been pushed. It intercepts only the `Popen` of the `agents.py run` runner and records the `--cmd` that each runner would get. Git subprocesses still run for real. No `claude` process is started.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: default command passes `.claude/agent-settings.json` via `--settings` | `DefaultCmd.test_agent_settings`, `StartCommand.test_default_uses_agent_settings` (2 agents, each runner gets `DEFAULT_CMD`, no hint) | `python3 -I tests/test_agent_settings.py -v` | Pass |
| AC1: refuses to start with a clear message if missing | `DefaultCmd.test_missing_fails_clearly`, `DefaultCmd.test_directory_is_not_a_settings_file`, `StartRefuses.test_start_without_settings`, `StartCommand.test_missing_settings_message_names_the_way_out` (message names the file, `--cmd` and `--yolo`, no clone created) | same | Pass |
| AC2: `git push` is a hard deny in agent-settings.json; settings.json carries no agent rules | `TfpOwnSettings.test_push_denied_for_agents`, `TfpOwnSettings.test_no_agent_rules_in_settings_json` | same | Pass |
| AC3: legacy fallback to settings.json with one-line hint | `DefaultCmd.test_legacy_fallback_with_hint`, `StartCommand.test_legacy_hint_once_and_runners_get_settings_json` (runners get `--settings .claude/settings.json` with `--permission-mode acceptEdits` kept, hint printed once per `start`, not once per agent) | same | Pass |
| Only the default command checks the file (task assumption): `--cmd`, `AGENT_CMD`, `--yolo` bypass it | `StartCommand.test_cmd_flag_bypasses_settings_check`, `test_agent_cmd_env_bypasses_settings_check`, `test_cmd_flag_wins_over_agent_cmd_env`, `test_yolo_bypasses_settings_check` (repo with no settings file) | same | Pass |
| AC4: SETUP.md/README text | none | - | Not testable (documentation review, for the code-reviewer) |
| AC5: test for the command builder | the whole file | same | Pass |
| AC6: live agent refused `git push`, interactive session not blocked | none | - | Not run: requires running `claude` (live agent and interactive session), which the parent excluded. The parent must collect this evidence. |

## Focused test execution

Command:

`python3 -I tests/test_agent_settings.py -v`

Result:

Pass (14 tests, 0.39s). The output contains `ResourceWarning: unclosed file .../logs/agent-N.log`. This comes from existing `cmd_start` code, which opens the log file and hands it to `Popen` without closing it in the parent. It is not related to this task and is harmless here because `.taskcheck` discards the output.

## Full test execution

Command:

`python3 -I tests/test_chore_runner.py`; `python3 -I tests/test_overbudget.py`; `python3 -I tests/test_wip_backup.py` (suites that drive `agents.py`)

Result:

Pass (44 tests, 9 tests, 9 tests). The remaining `.taskcheck` suites were not run by the test-writer. Per the parent's instructions, the parent runs `.taskcheck`.

## .taskcheck

Result:

Not run (by instruction: the parent runs it). The new test file is already in the `.taskcheck` list.

## Bugs found

None.

## Coverage

Status: unavailable. The project has no coverage tooling configured: `python3 -c "import coverage"` gives `ModuleNotFoundError`, and the test-writer may not install tooling. An informal run with the stdlib `trace` module was attempted but was blocked by the sandbox permissions. No numbers were produced.

Metric: whole-file coverage of task-changed production files (not measured).
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: agent-settings-file, base d651efde07b2481b9a51bdfd384bf5f75bb34601, task commit 7e2ab0fc3bd375c4ef34712b65a9ad2aa2618830 (from the parent), working tree at HEAD 008bdf2af3a25dd12cd41563ef461548edfdcc16. In-scope files have no diff against 7e2ab0f.
- Source/test snapshot identifier (including uncommitted inputs): sha256 agents.py f22d34c8da976881eb01b6ba147ac5ac357eaf96b452c88417bf7b03b20a3635; tests/test_agent_settings.py (uncommitted) eb9c0611272b0d9e033003bd292e40c1705f0cba64636df46d6f8cbbcf027d36; .claude/agent-settings.json 21136811c45894cc8b1ea6ad09f4ed6675a6ce009f9dd683629f181e88f6f538
- Exact included files; renamed/deleted/excluded files and reasons: `agents.py` would be in scope. `.claude/agent-settings.json` is data and is checked by `TfpOwnSettings`. Docs are excluded.
- Provider/version, command, working directory, and test selection: none available (Python 3.14.10, no `coverage` module).
- Run start/completion time and exit status: N/A
- Generated report paths and report hashes/run identifier: N/A
- Evidence outputs are fresh and inputs stayed unchanged: N/A
- Final run after latest test additions and production fixes: N/A (no coverage run). The tests themselves were run on the final snapshot.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `agents.py` | N/A | N/A | N/A | N/A |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `agents.py` `default_cmd` (3 branches) and the `cmd_start` command selection line | AC1/AC3 and the bypass | Not measured by a tool. Each of the 3 `default_cmd` branches and each operand of the `cmd = a.cmd or AGENT_CMD or (YOLO or default_cmd)` expression is exercised by a named test above (identified by reading the code, not by a tool). |

Follow-up: install or configure `coverage` (a project setup decision) if numeric coverage is wanted.

## Unable to test

- AC6 (a live agent's `git push` is denied, and an interactive Claude session is not bound by the rules): this needs real `claude` runs, which the parent excluded. Follow-up: the parent records the evidence or skips it with a reason.
- AC4 documentation wording: not a testable behavior. Left to the review.

## Summary

Tests added and all validation passed. No production defects were found. Coverage could not be measured (no coverage tooling in the project). AC6 still needs live evidence from the parent.
