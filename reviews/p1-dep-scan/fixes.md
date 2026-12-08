# Fix Report

Date: 2026-12-08

Task: p1-dep-scan - Security findings into the inbox (Trivy)

Scope: current task; findings CR-1, CR-2, CR-3 (reviews/p1-dep-scan/review.md) and TW-1..TW-4 (reviews/p1-dep-scan/tests.md), as supplied by the parent worker.

## Fixed findings

### CR-1 — The GitLab snippet starts an endless chain of pipelines when the board is on main

Files changed:
- `templates/ci/gitlab-scan.yml`

Problem:
Pushes made with SCAN_TOKEN start new pipelines. With the board on main, each `propose:`/`seen:` commit made by the job started the scan again, without end.

Fix:
Added a first rule `if: $CI_COMMIT_AUTHOR =~ /^dependency-scan </` with `when: never`, so pipelines for the job's own commits (git user `dependency-scan`, set in before_script) don't run the scan. Added a comment that explains why, and a note at the `user.name` line that the rule depends on that name. Human pushes, schedules and manual runs on the default branch still run the job.

Validation:
- `python3 -c "import yaml; yaml.safe_load(open('templates/ci/gitlab-scan.yml'))"` — Pass (valid YAML)
- Not run in a real GitLab pipeline (no GitLab instance available here).

### CR-2 / TW-1 / TW-2 — Item id collisions and re-proposal after the dedup window

Files changed:
- `scan.py`
- `tests/test_scan.py`

Problem:
`item_id()` gave the same id to different signatures (`@babel/traverse` and `babel-traverse`), and to a finding that comes back after its old item closed outside TASK_DEDUP_DAYS. `tasks.py propose` then refused with `exists:` and the run exited 1 on every later run.

Fix:
New `free_id(f, taken)`: the plain `item_id(f)` when it is free, else `item_id` + `-` + the 8-character SHA-1 of the signature, else that with `-2`, `-3`, ... (all kept within ID_MAX and valid task ids). `known_signatures()` became `board_state()`, which loads the board once and returns both the dedup matches and a free id for each new finding. The set of taken ids includes every id on the board and the ids given to earlier findings in the same run. `propose()` takes the chosen id. tasks.py was not changed.

Validation:
- `python3 -I tests/test_scan.py` — Pass. This includes test_similar_package_names_get_separate_items (TW-1) and test_finding_back_after_dedup_window_is_proposed_again (TW-2), for both Scan and ScanMigrated, plus the new tests test_id_taken_by_an_unrelated_item_gets_another_id and Unit.test_free_id_avoids_taken_ids.

Test change:
The old test_failed_propose_is_reported_and_exits_nonzero made propose fail by giving an unrelated item the derived id. That is exactly the collision this fix now avoids, so the test encoded the behavior CR-2 calls a bug. The scenario is now test_id_taken_by_an_unrelated_item_gets_another_id, which expects the hashed id. The failure-reporting test still checks a FAILED summary and exit 1. It now gets the failure from a different refusal by propose: a package name with `,`, which a signature can't contain.

### TW-3 — Malformed Vulnerabilities entries crash with a traceback

Files changed:
- `scan.py`

Problem:
`parse_trivy` called `.get` on each entry, so a string or `null` entry, or a `Vulnerabilities` object instead of a list, raised AttributeError.

Fix:
A `Vulnerabilities` value that isn't a list is treated as empty, and entries that aren't objects are skipped. Results that aren't objects were already handled this way.

Validation:
- `python3 -I tests/test_scan.py` — Pass (test_malformed_vulnerability_entries_do_not_crash, Scan and ScanMigrated)

### TW-4 — A report that is not UTF-8 crashes with a traceback

Files changed:
- `scan.py`

Problem:
`cmd_import` didn't catch UnicodeDecodeError, for example on a UTF-16 report written by PowerShell redirection.

Fix:
UnicodeDecodeError is now caught, and the run exits with the message `<report> is not UTF-8 JSON (save the report as UTF-8): ...`.

Validation:
- `python3 -I tests/test_scan.py` — Pass (test_report_not_utf8_is_a_clean_error, Scan and ScanMigrated)

### CR-3 — `--dry-run` still syncs the local checkout

Files changed:
- `scan.py`
- `tests/test_scan.py`

Problem:
`--dry-run` called `tasks.sync()`, which can run `git pull --rebase --autostash` on the checkout.

Fix:
`board_state(findings, sync=not a.dry_run)`: a dry run reads the board as it is in the checkout and doesn't pull. The `--dry-run` help now says "reads the board as it is in this checkout: no pull, no push".

Validation:
- New test test_dry_run_does_not_pull (Scan and ScanMigrated): another clone pushes a commit to main, then `scan.py import --dry-run` runs, and HEAD must be unchanged. With the fix temporarily reverted (`sync=True`), the test fails (2 failures). With the fix in place it passes.

## Not fixed

None.

## Validation summary

Focused tests:
- `python3 -I tests/test_scan.py` — Pass. Ran 61 tests, OK (before the fixes: 8 failures, TW-1..TW-4 x 2 board layouts).
- `python3 -I scan.py import --help` — the help shows the new --dry-run text.
- `python3 -I tests/test_inbox.py` (tasks.py propose/dedup, which scan.py depends on) — Pass. Ran 81 tests, OK (skipped=1).

Full test suite:
- Not run. The permission system denied `bash .taskcheck` in this sub-agent. The only files changed are scan.py, tests/test_scan.py and templates/ci/gitlab-scan.yml, and no other test file refers to them. The parent worker must run `.taskcheck`.

Lint/type-check/build:
- `python3 -c "import ast; ast.parse(...)"` on scan.py — Pass. YAML parse of both CI snippets — Pass. The project has no linter.

`.taskcheck`:
- Not run (the sub-agent was denied permission). The parent must run it.

Remaining unresolved findings:
0

## Final status

All validated findings are fixed and the focused validation passed. The full `.taskcheck` is still to be run by the parent worker.

# Fix Report (second review cycle)

Date: 2026-12-08

Task: p1-dep-scan - Security findings into the inbox (Trivy)

Scope: current task; only finding CR-1 (P2) from the second reviews/p1-dep-scan/review.md, as supplied by the parent worker.

## Fixed findings

### CR-1 (second review) — The GitLab self-trigger rule also stops scheduled and manual scans

Files changed:
- `templates/ci/gitlab-scan.yml`

Problem:
The rule `if: $CI_COMMIT_AUTHOR =~ /^dependency-scan </` with `when: never` did not check the pipeline source. With the board on main, the scan's own `propose:`/`seen:` commit becomes the head of main, so scheduled and manual ("Run pipeline") pipelines also matched the rule and skipped the scan until a human pushed. The earlier fix report claimed schedules and manual runs still ran; that was wrong for this case.

Fix:
The rule is now `if: $CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_AUTHOR =~ /^dependency-scan </` with `when: never`, so only push pipelines started by the scan's own commits are skipped. The comment above it now says that schedules and manual runs still scan even when main's newest commit is the scan's own.

Validation:
- `python3 -I -c "import yaml; d=yaml.safe_load(open('templates/ci/gitlab-scan.yml')); print(d['dependency-scan']['rules'])"` — Pass (valid YAML; the first rule's `if` is the full expression with `when: never`, the second rule is unchanged)
- Not run in a real GitLab pipeline (no GitLab instance available here); the rule semantics follow GitLab's documented `CI_PIPELINE_SOURCE` values (`push`, `schedule`, `web`).

## Not fixed

None.

## Validation summary

Focused tests:
- YAML parse of `templates/ci/gitlab-scan.yml` — Pass.

Full test suite:
- Not run. Only the YAML snippet changed; no test reads its rules, and tests/test_scan.py was being edited by another helper at the same time and was left untouched as instructed.

Lint/type-check/build:
- Not applicable (the project has no linter; YAML parse above).

`.taskcheck`:
- Not run by this fixer; the parent worker must run it.

Remaining unresolved findings:
0

## Final status

All validated findings fixed and validation passed.
