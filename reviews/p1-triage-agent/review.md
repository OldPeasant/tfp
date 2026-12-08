# Code Review

Date: 2026-12-08

Task: p1-triage-agent - Triage agent

Scope: final re-review after fixes. Committed task changes `git diff 7c812b4..725718a`, excluding `tasks/` (agents.py, tasks.py, templates/claude-agents/triage.md, tests/test_triage.py, tests/test_board_docs.py, .taskcheck). This round checks that the earlier findings were resolved and reviews the whole change against the acceptance criteria.

Requirements:
- `python tasks.py show p1-triage-agent` (acceptance criteria, notes, assumptions)
- AGENTS.md (task protocol, evidence rules, quality gate)
- Previous review (round 1, scope 0643ed1..be29412) and `reviews/p1-triage-agent/fixes.md`
- `claude --help` output on this machine (for the `--disallowedTools` syntax)
- Parent instructions: confirm CR-1..CR-3 fixes, check the CLI flag validity and that the shutdown is safe on POSIX and Windows

Git range:
- Branch: main
- HEAD: 725718a
- Base/start: 7c812b43ee0cad6830ae44327e428f02a93f4682
- Commits reviewed: 4 (f6c8de8, a6a73da, b9f469a, 725718a)

Summary: 0 P0, 0 P1, 0 P2, 1 P3

## Earlier round (round 1) and how each finding was resolved

- **CR-1 (P2, Security) Triage sessions were not tool-restricted.** Resolved. `triage_argv` (`agents.py:1094-1101`) inserts `--disallowedTools=Edit,Write,NotebookEdit` right before the prompt when `Path(argv[0]).stem` is `claude`. That covers `claude`, absolute paths, and the Windows `claude.exe`/`claude.cmd` found by `shutil.which`. Checked against `claude --help`: the CLI has the signature `Usage: claude [options] [command] [prompt]` and the flag is `--disallowedTools, --disallowed-tools <tools...>`, a "Comma or space-separated list of tool names to deny". Because the flag is variadic, the separate-argument form could take the prompt as another value. The single-token `--flag=value` form avoids that, and a comma-separated value is documented. The resulting argv is `claude -p <stream flags> --permission-mode acceptEdits --settings ... --model sonnet --disallowedTools=Edit,Write,NotebookEdit <prompt>`, which is valid. Bash stays allowed, because the role needs `python tasks.py`. The docstring and the `--cmd` help both say this narrows the tools and is not a sandbox, so the residual risk is documented and does not break a criterion. The criterion itself says the guard is not security.
- **CR-2 (P3, Correctness) Stopping the runner orphaned the detached session.** Resolved. `cmd_triage` keeps the running Popen in `child[0]`. A `shutdown` handler (`agents.py:1145`) calls `kill_tree` only while the child is still running (`poll() is None`), logs `stopped`, and exits 0. It is registered for SIGTERM and is also called on `KeyboardInterrupt`. On POSIX, the session is in its own session (`start_new_session=True`), so Ctrl-C reaches only the runner. The runner raises `KeyboardInterrupt` and then `os.killpg(SIGTERM)` stops the whole session group. `SystemExit` raised by the SIGTERM handler during `communicate` is not swallowed by the `except KeyboardInterrupt`. On Windows, `signal.signal(SIGTERM, ...)` is allowed. The session runs in `CREATE_NEW_PROCESS_GROUP`, so the console Ctrl-C goes only to the runner, and the cleanup uses `taskkill /T /F`. This is the same mechanism and pattern as `cmd_run`'s existing `shutdown` (`agents.py:830-847`). Tests `test_sigterm_stops_the_runner_and_its_session` (committed) and `test_ctrl_c_stops_the_runner_and_its_session` (uncommitted, see notes) cover the POSIX path. They check exit 0, the `stopped` log line, no traceback, and that the session pid is gone.
- **CR-3 (P3, Correctness) An unreadable inbox after a session was counted as a proposal.** Resolved. `triage_loop` handles `None` separately (`agents.py:1189-1193`). It calls `tried.discard(tid)`, logs `<id>: could not read the inbox after its session (offline?); pass ended`, and breaks. The summary then reports `0 proposal(s) recorded` with no "without" count. `test_unreadable_inbox_after_a_session_is_logged_and_not_counted` covers it.
- **CR-4 (P3, Tests) Guard coverage for task sessions is a source-text assertion; the timeout path was untested.** Partly resolved. The timeout path is now covered (`test_session_timeout_is_stopped_and_other_items_continue`). The source-text assertion is still there; it is carried forward as CR-1 below.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | `cmd_run` session marking is still checked only through source text (carried over from round-1 CR-4)**
    - File: `tests/test_triage.py:125-129`
    - Category: Tests
    - Problem: `test_runner_marks_its_sessions` checks that the literal `os.environ[AGENT_SESSION] = a.name` appears in agents.py. It does not check that a task session started by `cmd_run` actually gets `TASK_AGENT_SESSION`. The triage runner's own marking is behaviour-tested through the fake-agent runs, because the guard refuses inside them. The task runner's marking is not.
    - Why it matters: Criterion 3 says `agents.py` marks its sessions. For the task runner, a refactor that moves or disables that line while keeping the text would still pass. The risk is low: the assignment is a single line at `agents.py:602` that runs before any session starts.
    - Suggested fix: Optional. Stub the session spawn in `cmd_run` (or the `Popen` it uses) and assert that `TASK_AGENT_SESSION` is in the environment the session receives. Accepting the current check with a recorded disposition is also reasonable.

## Notes (not findings)

- Acceptance criteria review:
  1. Criterion 1 is implemented: `agents.py triage [--once] [--interval] [--cmd] [--model] [--timeout] [--clone]`, one role file, one session per item without a proposal. The prompt points the agent at the board, SPEC.md/ADRs and `git log`, and the agent records a proposal with `tasks.py triage`. The clone is reset to origin after each session, and the leftovers test confirms nothing local is pushed.
  2. Criterion 2 is implemented: `tasks.py inbox --queue` sorts by (not urgent, -occurrences, id), where urgent means the title starts with `URGENT` (scan.py's marker; recorded as an assumption). The queue is read again after each session.
  3. Criterion 3 is implemented: `human_only` in `cmd_accept`/`cmd_merge`/`cmd_close` runs before argument checks. `TASK_AGENT_SESSION` is set by both `cmd_run` and `cmd_triage`. An empty or whitespace-only value means no session.
  4. Criterion 4 is skipped with a reason; a real-model run is still owed to a human, as the task notes say.
- `python tasks.py show` still lists criteria 1-3 as unverified (`[ ]`). The parent must record evidence with `tasks.py verify` before `done`.
- There are uncommitted changes in the working tree: `tests/test_triage.py`, +42 lines that add `test_runner_starts_a_claude_command_without_editing_tools` and `test_ctrl_c_stops_the_runner_and_its_session`. They were not part of the committed scope, but I read them and they are sound. One is an end-to-end check that the runner passes the flag through to a `claude` executable. The other covers the Ctrl-C path. The parent should commit them with the review artifacts.
- Ran: `python3 -I tests/test_triage.py` (working tree, including the two uncommitted tests) -> Ran 27 tests, OK.
- `tasks.py` changes are outside the task's `touches` list. This is recorded as an assumption in the task notes.
- Checked and found no problem in: `agent_argv` ordering (`--model` before the inserted flag, prompt last); front-matter stripping in `triage_prompt` (`read_text` uses universal newlines, so CRLF files work); the `tried` bookkeeping, which allows at most one session per item per pass; `test_board_docs` excluding `triage.md` as a runner role; `.taskcheck` including `tests/test_triage.py`. No secrets or credentials appear in the diff.

## Review conclusion

No material issues found. CR-1 to CR-3 from round 1 are correctly resolved. The only open item is a low-priority test-strength improvement (CR-1 here, carried over from round 1's CR-4), which the parent may accept with a recorded disposition.
