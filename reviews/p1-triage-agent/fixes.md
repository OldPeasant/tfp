# Fix Report

Date: 2026-12-08

Task: p1-triage-agent - Triage agent

Scope: current task; findings CR-1 to CR-4 in `reviews/p1-triage-agent/review.md` (base 0643ed1, fixes on top of HEAD 8edf2ea, uncommitted)

## Fixed findings

### CR-1 — Triage sessions were not tool-restricted (P2)

Files changed:
- `agents.py`
- `tests/test_triage.py`

Problem:
The role file declares `tools: Bash, Read, Glob, Grep`, but the session argv carried no restriction. A triage session, which reads text from outside the project, ran with the same edit permissions as an implementation agent.

Fix:
New helper `triage_argv(cmd, prompt, model)` wraps `agent_argv`. When the program is `claude` (checked with `Path(argv[0]).stem`, so `claude`, `/path/claude` and Windows `claude.exe` all match), it inserts `--disallowedTools=Edit,Write,NotebookEdit` just before the prompt. The flag uses the `=` form on purpose: `claude --help` lists it as variadic (`--disallowedTools <tools...>`), and the separate-argument form could swallow the prompt. Any other command runs as given. The `cmd_triage` docstring and the `triage --cmd` help say so. `cmd_triage` now builds the session argv with `triage_argv`. No new dependency was added, and the Windows path still goes through `agent_argv`. Bash access stays (the role needs `python tasks.py`), so this narrows the tools but is not a sandbox.

Validation:
- `python3 -I tests/test_triage.py` (new `SessionArgv` tests: DEFAULT_CMD, YOLO_CMD, `claude -p` and `/opt/bin/claude` get the flag right before the prompt; a fake python command, `my-claude-wrapper` and `codex` are unchanged) — Pass

### CR-2 — Stopping the runner left the session running (P3)

Files changed:
- `agents.py`
- `tests/test_triage.py`

Problem:
The session runs `detached()`. With no SIGTERM or Ctrl-C handling, stopping the runner left an orphaned session that had no timeout.

Fix:
`cmd_triage` now keeps the running session in `child[0]` and installs a `shutdown` handler, like `cmd_run`'s: `kill_tree(child pid)`, log `stopped`, exit 0. The handler is registered for SIGTERM and is also called on `KeyboardInterrupt`. To do that, the pass loop moved unchanged into `triage_loop(...)`.

Validation:
- `python3 -I tests/test_triage.py` (new `test_sigterm_stops_the_runner_and_its_session`, POSIX only: SIGTERM to the runner while a session hangs, then the runner exits 0, logs `stopped`, and the session pid is gone) — Pass

### CR-3 — An unreadable inbox after a session was counted as a proposal (P3)

Files changed:
- `agents.py`
- `tests/test_triage.py`

Problem:
`triage_queue(...) or []` turned the "board can't be read" result into an empty queue, so the item was counted as a recorded proposal and the failure was not logged.

Fix:
`None` is now handled on its own path. The runner logs `<id>: could not read the inbox after its session (offline?); pass ended`, removes the item from `tried` (so it counts neither as recorded nor as "without"), and ends the pass. The next pass picks the item up again.

Validation:
- `python3 -I tests/test_triage.py` (new `test_unreadable_inbox_after_a_session_is_logged_and_not_counted`: the fake session moves the bare remote away, and the run logs the message and `pass done: 0 proposal(s) recorded`) — Pass

## Not fixed

### CR-4 — Guard coverage is a source-text assertion; timeout path untested (P3)

Status:
Partly addressed before this fixer ran; the remainder is deferred

Reason:
The test-writer already added `test_session_timeout_is_stopped_and_other_items_continue`. The parent asked for no further work unless it was trivial. Replacing the source-text check for `cmd_run` with a behavioural one would mean stubbing `cmd_run`'s session spawn, which is not trivial, so the parent can decide on it.

## Validation summary

Focused tests:
- `python3 -I tests/test_triage.py` -> Ran 27 tests, OK
- `python3 -I tests/test_inbox.py` -> Ran 81 tests, OK (skipped=1)
- `python3 -I tests/test_board_docs.py` -> Ran 14 tests, OK

Full test suite:
- Not run: running `.taskcheck` and the other test files was denied in this sub-agent session

Lint/type-check/build:
- Not applicable (stdlib Python, no linter configured)

`.taskcheck`:
- Not run (permission denied in the fixer session); the parent worker must run it

Remaining unresolved findings:
1 (CR-4, partly addressed, deferred to the parent)

## Final status

All validated findings fixed and validation passed. CR-4's remainder is deferred, and `.taskcheck` is still to be run by the parent.
