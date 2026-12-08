# Test Report

Date: 2026-12-08

Task: p1-dep-scan - Security findings into the inbox (Trivy)

Scope: base a78039ba72ed3107badb1d557e7666a59ee901fe .. HEAD 9fd91ea (branch main); task commits 9e8e290
(scan.py, templates/ci/github-scan.yml, templates/ci/gitlab-scan.yml) and 9fd91ea (tests/test_scan.py,
.taskcheck), as given by the parent worker and confirmed with `git log` / `git diff --stat` over that range.
Uncommitted input: tests/test_scan.py (this report's additions). `.scan-demo/` (untracked) is the parent's
demo and was not part of the measurement.

Requirements:
- `python tasks.py show p1-dep-scan` (acceptance criteria and recorded assumptions: cap = env SCAN_MAX_NEW,
  `--max` overrides, default 10; urgent = `URGENT:` title prefix; known findings don't count to the cap)
- tasks.py `propose` / `dedup_match` behaviour (the inbox contract scan.py relies on)
- No SPEC.md / docs/ARCHITECTURE.md in this repository; AGENTS.md read.

## Test files changed

- `tests/test_scan.py`

## Tests added or updated

Count: 22 test methods added (12 integration methods in `Scan`, each also run by `ScanMigrated` on a board
branch, and 10 in `Unit`); no existing test changed. Suite total 56 test runs.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 one item per advisory and package, signature `<advisory>:<package>` | test_one_item_per_advisory_and_package, test_old_trivy_format (existing); test_similar_package_names_get_separate_items (new) | `python3 -I tests/test_scan.py` | Existing: Pass. New: Fail (TW-1) |
| AC1 kind bug for HIGH/CRITICAL else chore, urgent for CRITICAL | test_kind_and_urgent_by_severity, test_unknown_severity (existing); test_severity_is_case_and_space_insensitive, test_title_urgent_and_truncated (new) | same | Pass |
| AC1 severity merging across lock files | test_one_item_per_advisory_and_package (existing); test_merge_keeps_most_severe_in_any_order, test_merge_sorts_most_severe_first_then_by_id (new) | same | Pass |
| AC1 adapter robustness (malformed reports) | test_empty_and_bad_reports (existing); test_missing_report_file, test_report_not_an_object_or_list, test_parse_trivy_rejects_non_report, test_parse_trivy_skips_non_dict_results_and_missing_fields (new): Pass. test_malformed_vulnerability_entries_do_not_crash, test_report_not_utf8_is_a_clean_error (new): Fail | same | Pass / Fail (TW-3, TW-4) |
| AC1 valid ids for long signatures | test_long_ids_stay_valid_and_unique (existing); test_item_id_short_and_exactly_at_limit, test_long_id_cut_at_a_dash_stays_valid (new) | same | Pass |
| AC2 cap N per run, default 10, rest in summary | test_cap_reports_the_rest, test_cap_project_setting, test_default_cap_is_10 (existing); test_bad_cap_values, test_max_overrides_project_setting, test_blank_project_setting_means_default, test_cap_zero_proposes_nothing_and_lists_all, test_max_new (new) | same | Pass |
| AC3 re-run creates nothing new | test_rerun_creates_nothing_new, test_closed_item_stays_closed (existing) | same | Pass |
| AC3 dedup window expiry (finding comes back after TASK_DEDUP_DAYS) | test_finding_back_after_dedup_window_is_proposed_again (new) | same | Fail (TW-2) |
| Failed propose reported, exit 1 | test_failed_propose_is_reported_and_exits_nonzero (new) | same | Pass |
| Dry run changes nothing | test_dry_run_changes_nothing (existing); test_dry_run_with_known_items_records_nothing (new) | same | Pass |
| Migrated board (board branch) | ScanMigrated (all Scan tests on branch `board`) | same | Same results as Scan |
| AC4 CI snippets (GitHub Actions, GitLab CI) | none | - | Not run: needs GitHub/GitLab runners; read only (they call `trivy` and `python3 scan.py import trivy.json`, set SCAN_MAX_NEW) |
| AC5 verified on tba-ci / tbb-ci | none | - | Not run: test beds not reachable from this clone (parent's recorded assumption) |

## Focused test execution

Command:

`python3 -I tests/test_scan.py` (2026-12-08 09:22:51Z - 09:23:14Z)

Result:

Fail: Ran 56 tests, failures=8 (4 new tests x {Scan, ScanMigrated}; all are production defects TW-1..TW-4).
All pre-existing tests and the other 18 new test methods pass.

## Full test execution

Command:

`bash .taskcheck`

Result:

Not run: the sandbox denied further shell commands after the focused run (also denied: a coverage run).
Expected to fail at tests/test_scan.py until TW-1..TW-4 are fixed. The parent must run it.

## .taskcheck

Result:

Not run (see above). It includes tests/test_scan.py, so it will fail on the 8 failing tests until fixed.

## Bugs found

### Different packages with the same id slug collide (one item, then a failure)

Finding ID:

`TW-1`

Test:

`test_similar_package_names_get_separate_items` (Scan and ScanMigrated)

Production source:

`scan.py:108` (`item_id`)

Requirement:

AC1: one inbox item per advisory and package.

Expected behavior:

`CVE-2023-45133:@babel/traverse` and `CVE-2023-45133:babel-traverse` (both real npm packages, one advisory)
become two inbox items; exit 0.

Actual behavior:

Both map to id `sec-cve-2023-45133-babel-traverse`. The first is proposed, the second fails with
`exists: ...` and the run exits 1. Same for any pair that differs only in punctuation (`lodash.merge` /
`lodash-merge`, scoped vs unscoped). The hash suffix is only added for ids over ID_MAX.

Severity:

Medium

Fix required:

`Yes — production code must be fixed by the parent worker / fixer.`

### Finding that returns after the dedup window fails on every run

Finding ID:

`TW-2`

Test:

`test_finding_back_after_dedup_window_is_proposed_again` (Scan and ScanMigrated)

Production source:

`scan.py:108` (`item_id`, deterministic id) with `scan.py:166` (`propose`)

Requirement:

AC3 dedup through p1-inbox: tasks.py `dedup_match` treats an item closed longer ago than TASK_DEDUP_DAYS
(default 30) as no match ("it is new").

Expected behavior:

The returning finding gives a new inbox item.

Actual behavior:

scan.py proposes it with the same deterministic id as the closed item; tasks.py refuses
(`exists: sec-cve-2024-1111-golang-org-x-text is dropped (a new item needs another id)`), the summary lists
it as FAILED and the run exits 1 on every later run (scheduled CI job permanently red). The test uses
`TASK_DEDUP_DAYS=-1` to put the close outside the window without waiting.

Severity:

Medium

Fix required:

`Yes — production code must be fixed by the parent worker / fixer.`

### Malformed Vulnerabilities entries crash with a traceback

Finding ID:

`TW-3`

Test:

`test_malformed_vulnerability_entries_do_not_crash` (Scan and ScanMigrated)

Production source:

`scan.py:77-78` (`parse_trivy`: `for v in r.get("Vulnerabilities") or []` then `v.get(...)`)

Requirement:

Adapter reads scanner output; parent asked for malformed-report handling. The adapter already rejects other
malformed shapes with a clean message (`not a Trivy JSON report`) and skips non-dict results.

Expected behavior:

A clean error message (or the bad entries skipped), no traceback.

Actual behavior:

`{"Results": [{"Vulnerabilities": ["CVE-1"]}]}` (also a dict or `null` entries) raises
`AttributeError: 'str' object has no attribute 'get'` with a traceback.

Severity:

Low

Fix required:

`Yes — production code must be fixed by the parent worker / fixer.`

### A report that is not UTF-8 crashes with a traceback

Finding ID:

`TW-4`

Test:

`test_report_not_utf8_is_a_clean_error` (Scan and ScanMigrated)

Production source:

`scan.py:175-180` (`cmd_import`: catches OSError and JSONDecodeError, not UnicodeDecodeError)

Requirement:

Clean errors for unreadable reports (the code already does this for missing files and invalid JSON).

Expected behavior:

An error message and a nonzero exit, no traceback (e.g. a UTF-16 report written by PowerShell redirection).

Actual behavior:

`UnicodeDecodeError: 'utf-8' codec can't decode byte 0xff` with a traceback.

Severity:

Low

Fix required:

`Yes — production code must be fixed by the parent worker / fixer.`

## Coverage

Status: unavailable. No coverage tooling is configured for this project: `python3 -m coverage --version`
-> `No module named coverage`, and the repository has no coverage command. Installing it is outside my
authority. A stdlib `trace`-based measurement (in-process for the Unit tests plus a sitecustomize hook for the
scan.py subprocesses) was attempted, but the sandbox denied writing the helper files and running the command,
so no coverage output exists (no partial output either).

Metric: whole-file coverage of task-changed production files.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-dep-scan; base
  a78039ba72ed3107badb1d557e7666a59ee901fe; HEAD 9fd91ea; commits 9e8e290 and 9fd91ea from the parent,
  confirmed by `git diff --stat` over the range.
- Source/test snapshot identifier (including uncommitted inputs): sha256 scan.py
  07ebe896563f8012e3f58135a47e62d6138ef34b2347dc81e4aa219e296bf4f2, tests/test_scan.py
  b91f097e3e05a7082fa06fd7262e8e6275f1838645aa4cdbd0793776bbf9bc2f (after the additions; the focused run used
  this content).
- Exact included files; renamed/deleted/excluded files and reasons: scope would be `scan.py`; the CI YAML
  snippets are configuration (not executable by Python tests); tests/test_scan.py and .taskcheck are test/check files.
- Provider/version, command, working directory, and test selection: none (no provider available).
- Run start/completion time and exit status: no coverage run.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: N/A.
- Final run after latest test additions and production fixes: no; coverage could not be measured, and the
  TW-1..TW-4 fixes are still pending.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `scan.py` | N/A (not measured) | N/A (not measured) | N/A (not measured) | N/A (not measured) |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `scan.py` (not measured) | By inspection, every function and every error branch in `cmd_import`/`max_new` is exercised by a test now: missing file, invalid JSON, non-report, empty report, bad caps, failed propose, dry run, known/over-cap/new paths | Follow-up: measure once a coverage provider is configured (project setup decision) |
| `templates/ci/*.yml` | AC4 CI snippets | Not testable here (needs GitHub/GitLab runners) |

## Unable to test

- AC4 CI snippets: need real GitHub Actions / GitLab CI runners; follow-up on a test bed.
- AC5 verification on tba-ci / tbb-ci: test beds not reachable from this clone (recorded assumption).
- Coverage: no coverage provider configured; the stdlib-trace attempt was blocked by the sandbox.
- `.taskcheck` and test_publish.sh: shell commands were denied after the focused run; the parent must run them.

## Summary

Tests added; production defects were discovered and must be passed to the `fixer` before task completion.
