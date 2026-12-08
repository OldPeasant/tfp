# Fix Report

Date: 2026-12-08

Task: p1-kinds - Work item kinds

Scope: current task (findings from reviews/p1-kinds/review.md)

## Fixed findings

### CR-2 — The README install step does not copy `templates/kinds`

Files changed:
- `README.md`

Problem:
The "Add TFP and push" install step copied `tasks.py`, `agents.py`, `board.py`, `repos.py`, `AGENTS.md`
and `.gitignore`, but not `templates/kinds/`. `tasks.py new --kind` looks up
`<project>/templates/kinds/<kind>.md` (`kind_template`, tasks.py:1010-1018) and silently falls back to
the generic skeleton when it is missing, so standard installs got no per-kind starting criteria.

Fix:
Added one line to the install block, right after the existing `cp`:
`mkdir -p templates && cp -r ../tfp/templates/kinds templates/   # starting criteria for new --kind`.
This creates `templates/kinds/` in the project, the path `kind_template` reads.

Validation:
- `grep -n "kinds" tasks.py`: `kind_template` reads `d / "templates" / "kinds" / f"{kind}.md"` (line 1013), which matches the copied path — Pass
- `ls templates/kinds` in the TFP repo: bug, chore, feature, incident, infra, investigation, proposal templates exist to be copied — Pass
- `python3 -I tests/test_kinds.py` — Pass (24 tests OK)

## Not fixed

### CR-1 — Dashboard kind display and filter have no test; criterion 2 needs browser evidence

Status:
Out of scope

Reason:
The parent worker said not to fix this. The Angular web app has no test setup, and adding one would go
beyond this task. The parent worker handles criterion 2's dashboard part as a `verify --skip` with a
reason, or records browser evidence itself.

## Validation summary

Focused tests:
- `python3 -I tests/test_kinds.py` — 24 tests, OK

Full test suite:
- Not run by the fixer. Running `.taskcheck` needed permission approval in this sandbox. The change is a single README documentation line and does not affect code or tests.

Lint/type-check/build:
- Not applicable (documentation-only change)

`.taskcheck`:
- Not run (permission approval needed in the fixer sandbox; the parent worker runs it before `done`)

Remaining unresolved findings:
1 (CR-1, out of scope for the fixer by parent instruction)

## Final status

All validated findings fixed and validation passed. CR-1 stays with the parent worker on purpose.
