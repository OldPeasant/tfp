# Test Report

Date: 2026-12-08

Task: p1-triage-agent - Triage agent (final test pass after fixes)

Scope: base 7c812b43ee0cad6830ae44327e428f02a93f4682 .. 725718a (given by the parent: `git diff 7c812b4..725718a`).
While this pass ran, the parent rebased the branch onto its `verify` commits. The measured HEAD is
9fce9d73da1bd312bed694eb76fc4a9521f48d4f. `git diff --stat 725718a..9fce9d7` shows only `tasks/p1-triage-agent.md`,
so the production code and tests are the same as in 725718a. Task-owned commits (after the rebase): b6fa0a4, 4009cec,
8035650, 9fce9d7. Production files: `agents.py`, `tasks.py`, `templates/claude-agents/triage.md`.
Uncommitted input: only my change to `tests/test_triage.py`
(sha256 5dfed40e263f0c378c50bb41408241edd6b0670eb351de1fdaf021df73856a07). The parent's own uncommitted
`tasks/p1-triage-agent.md` edit is board state and was not touched.

Requirements:
- Acceptance criteria and recorded assumptions of p1-triage-agent (`python tasks.py show p1-triage-agent`)
- `reviews/p1-triage-agent/fixes.md` (CR-1 `triage_argv`, CR-2 SIGTERM/Ctrl-C shutdown, CR-3 unreadable inbox after a session)
- AGENTS.md Evidence rules; parent instructions (edit tests only, stdlib unittest, no real Claude)

## Test files changed

- `tests/test_triage.py`

## Tests added or updated

Count: 2 new tests in this pass. The 27 existing tests, including the fixer's, are unchanged. The file now has 29 tests.

The fixer's tests already cover the fixes:
- CR-1: `SessionArgv.test_claude_commands_deny_editing_tools_before_the_prompt`, `SessionArgv.test_other_commands_are_not_changed` (unit tests of `triage_argv`)
- CR-2: `Runner.test_sigterm_stops_the_runner_and_its_session`
- CR-3: `Runner.test_unreadable_inbox_after_a_session_is_logged_and_not_counted`

New tests, each covering a real gap:
- `Runner.test_runner_starts_a_claude_command_without_editing_tools`: closes the CR-1 integration gap. Every runner test used a python fake command, which by design gets no flag, so nothing checked that `cmd_triage` builds its session argv with `triage_argv`. This test runs `agents.py triage --once` with an executable stand-in script named `claude` (not Claude). The script records its argv, and the test checks that it is exactly `-p --model sonnet --disallowedTools=Edit,Write,NotebookEdit <prompt>`. The test would fail if `cmd_triage` went back to `agent_argv`.
- `Runner.test_ctrl_c_stops_the_runner_and_its_session`: closes the CR-2 gap. The fixer's test covers SIGTERM only, so nothing exercised the `KeyboardInterrupt` path. This test sends SIGINT to the runner while the session hangs. It then checks that the runner exits 0, logs `stopped`, prints no traceback, and that the detached session's pid is gone.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| 1. `agents.py` starts a triage runner (one role, one prompt) that processes inbox items without a proposal and records a proposal per item | `Runner.*` (seeded 5-item inbox, tried once per pass, already triaged skipped, second run reuses the clone, timeout, leftovers discarded, no origin, unreadable inbox after a session, SIGTERM, Ctrl-C, claude argv), `RunnerQueueHelper.*`, `Prompt.*`, `SessionArgv.*` | `python3 -I tests/test_triage.py` | Pass. Uses a scripted fake agent, not Claude, so these tests do not show that a real model uses the board, SPEC and history. |
| CR-1: Claude triage sessions get Edit/Write/NotebookEdit denied; other commands unchanged | `SessionArgv.*`, `Runner.test_runner_starts_a_claude_command_without_editing_tools` | `python3 -I tests/test_triage.py` | Pass |
| CR-2: SIGTERM / Ctrl-C stops the runner and its running session | `Runner.test_sigterm_stops_the_runner_and_its_session`, `Runner.test_ctrl_c_stops_the_runner_and_its_session` | `python3 -I tests/test_triage.py` | Pass (POSIX; skipped on Windows) |
| CR-3: an unreadable inbox after a session is logged, is not counted as a proposal and ends the pass | `Runner.test_unreadable_inbox_after_a_session_is_logged_and_not_counted` | `python3 -I tests/test_triage.py` | Pass |
| 2. Urgent items are triaged first | `Queue.test_urgent_first_then_most_seen_and_only_untriaged`, `UrgentAndQueueUnits.*`, `Runner.test_seeded_inbox_gets_one_proposal_per_item_urgent_first` | `python3 -I tests/test_triage.py` | Pass |
| 3. `accept`, `merge`, `close` refuse inside an agent session | `HumanOnly.*`, `GuardEdges.*`, `Runner.test_seeded_inbox_gets_one_proposal_per_item_urgent_first` (the fake agent's `accept` gets REFUSED) | `python3 -I tests/test_triage.py` | Pass. The check that `cmd_run` sets the variable is still only a source-text assertion (CR-4 remainder, deferred by the parent). |
| 4. Evidence: a real run over a seeded inbox of at least 5 items gives sensible proposals | none (the fake-agent run over 5 items only exercises the mechanics) | - | Not run: needs a real Claude session |
| Existing behaviour not broken | `tests/test_inbox.py`, `tests/test_board_docs.py`, `tests/test_overbudget.py`, `tests/test_chore_runner.py` | see below | Pass |

## Focused test execution

Command:

`python3 -I tests/test_triage.py`

Result:

Pass: Ran 29 tests in 17.7 s, OK. The two new tests also ran on their own (`-k claude_command -k ctrl_c`): OK.

## Full test execution

Command:

`python3 -I tests/test_inbox.py`; `python3 -I tests/test_board_docs.py`; `python3 -I tests/test_overbudget.py`; `python3 -I tests/test_chore_runner.py`

Result:

Pass: 81 tests OK (skipped=1, pre-existing); 14 tests OK; 9 tests OK; 44 tests OK. I did not run the rest of the
repository suite (see .taskcheck).

## .taskcheck

Result:

Not run by this helper: the parent asked for the five suites above. The parent runs `.taskcheck` before `done`.

## Bugs found

None.

## Coverage

Status: unavailable. No coverage tool is configured for this repository, and the `coverage` module is not installed
(`python3 -I -c "import coverage"` -> `ModuleNotFoundError: No module named 'coverage'`). Installing it is outside
this helper's authority.

Metric: whole-file coverage of task-changed production files (not measured).
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-triage-agent; base 7c812b43ee0cad6830ae44327e428f02a93f4682; scope given by the parent as 725718a; measured HEAD 9fce9d73da1bd312bed694eb76fc4a9521f48d4f (a rebase onto `verify` commits: only `tasks/p1-triage-agent.md` differs from 725718a)
- Source/test snapshot identifier (including uncommitted inputs): HEAD 9fce9d7 plus `tests/test_triage.py` sha256 5dfed40e263f0c378c50bb41408241edd6b0670eb351de1fdaf021df73856a07
- Exact included files; renamed/deleted/excluded files and reasons: in scope `agents.py`, `tasks.py`, `templates/claude-agents/triage.md` (prompt text, not executable); excluded `.taskcheck` (check config), `tests/*`, `reviews/*`, `tasks/*.md` (board state)
- Provider/version, command, working directory, and test selection: none available
- Run start/completion time and exit status: N/A, no coverage run
- Generated report paths and report hashes/run identifier: none
- Evidence outputs are fresh and inputs stayed unchanged: N/A for coverage. The tests ran on the snapshot above.
- Final run after latest test additions and production fixes: no coverage run. All tests were run after the fixes and after my additions.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `agents.py` | N/A (not measured) | N/A | N/A | N/A |
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |

Manual review of the changed code instead of measured coverage:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `agents.py` `cmd_triage`: argv built with `triage_argv` | CR-1 in the running runner | Added `Runner.test_runner_starts_a_claude_command_without_editing_tools` |
| `agents.py` `cmd_triage`: `except KeyboardInterrupt: shutdown()` | CR-2 Ctrl-C | Added `Runner.test_ctrl_c_stops_the_runner_and_its_session` |
| `agents.py` `triage_argv` on Windows (`claude.exe` via PATHEXT) | portability | Not tested: needs Windows. `Path(...).stem` handles the `.exe` suffix. |
| `agents.py` `triage_loop`: queue unreadable at the start of a pass (`could not read the inbox (offline?)`) | error path | Not tested: that line is from before the fixes, the outcome is an empty pass, and the fixer's test covers the more important "after a session" case |
| `agents.py` `cmd_triage`: default clone path, `python` shim, loop without `--once`, `default_cmd`/`--yolo` choice | runner setup | Not tested, for the same reasons as in the earlier pass (would write next to the real repo, depends on the host PATH, endless loop, shared with `cmd_run`) |
| `agents.py` `cmd_run` sets `TASK_AGENT_SESSION` | criterion 3 for task runners | Only a source-text assertion (CR-4 remainder, deferred by the parent) |

## Unable to test

- Criterion 4: a real Claude triage run over a seeded inbox (proposal quality). Needs a real agent session. The parent has recorded `verify --skip` with the reason.
- Whether a real `claude` binary honours `--disallowedTools=Edit,Write,NotebookEdit` in this form. The tests check the argv the runner passes, not Claude's behaviour.
- Coverage measurement: no tool is installed or configured.

## Summary

Tests added and all validation passed. Two tests close real gaps in the fixed behaviour: the runner passes the
edit-tool denial to a claude command, and Ctrl-C stops the runner and its session. The fixed behaviour CR-1 to
CR-3 is covered, and no production defects were found. All five requested suites pass. Coverage could not be
measured (no tool). Criterion 4 (a real Claude run) is still not verified and needs a human run.
