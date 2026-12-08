# Test Report

Date: 2026-12-08

Task: p1-dep-scan - Security findings into the inbox (Trivy)

Scope: re-run on the final revision. Base a78039ba72ed3107badb1d557e7666a59ee901fe .. HEAD
4fc77319e6438c099f44f2a9b39bfe78d127861d (4fc7731, branch main); task commits 9e8e290, 9fd91ea, 764de4e,
57e6e4f, 4fc7731 (from the parent and `git log --oneline a78039b..HEAD`). 4fc7731 changes production code
only in `templates/ci/gitlab-scan.yml` (CR-1: the never-rule is now
`$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_AUTHOR =~ /^dependency-scan </`) and adds the CiSnippets
tests; `scan.py` and `templates/ci/github-scan.yml` are unchanged since 57e6e4f. Production files in scope:
`scan.py`, `templates/ci/github-scan.yml`, `templates/ci/gitlab-scan.yml`.

Inputs at test time (sha256):
- `scan.py` c3526ba794d62f1c17a9dee3c32ab68b58836817f141517f44bd70654635f6d3 (same as 4fc7731)
- `templates/ci/github-scan.yml` 821239dc71f65c9c773cc4d91898c406b3ffeec5f85ab0b819e9258f31ecbe50 (same as 4fc7731)
- `templates/ci/gitlab-scan.yml` ff5bf5ed460b122e64d53f2b8b90023d369ab708118b11a7de193ad862398a5b (same as 4fc7731)
- `tests/test_scan.py` 55a1501419a080d93d94bc65ce370c389d71ad8c3c1672c5ee55a04f4ca076f2 (4fc7731 plus this
  run's uncommitted push-only assertions, 7 added lines)
- Also uncommitted in the working tree, not changed by the test-writer: `reviews/p1-dep-scan/review.md`;
  `.scan-demo/` (untracked parent demo). Neither is a test input.

Requirements:
- `python tasks.py show p1-dep-scan` (acceptance criteria and recorded assumptions: cap = env SCAN_MAX_NEW,
  `--max` overrides, default 10; urgent = `URGENT:` title prefix; known findings don't count to the cap)
- `reviews/p1-dep-scan/fixes.md` (CR-1..3, TW-1..4 fixes: free_id, board_state, dry-run without sync,
  GitLab self-trigger rule, malformed entries, non-UTF-8 report)
- tasks.py `propose` / `dedup_match` behaviour (the inbox contract scan.py relies on)
- No SPEC.md / docs/ARCHITECTURE.md in this repository; AGENTS.md read.

## Test files changed

- `tests/test_scan.py`

## Tests added or updated

Count: 1 updated (final run on 4fc7731)
- `CiSnippets.test_gitlab_rule_skips_own_commits_only` now also asserts that the never-rule line is
  `- if: $CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_AUTHOR =~ ...` (only push pipelines are skipped, so
  schedules and manual runs still scan when main's newest commit is the scan's own), names no other
  pipeline source (`schedule`, `web`, `api`, `trigger`), and that there is exactly one `when: never` rule.
  At 57e6e4f the rule line was `- if: $CI_COMMIT_AUTHOR =~ /^dependency-scan </` without the push
  condition, so this assertion would fail there (established by reading the diff; a scripted run against
  the 57e6e4f file was denied by the permission system).

Previous run (on 57e6e4f, 3 tests):
- Added class `CiSnippets` with `test_snippets_run_scan_and_import_only` (both snippets call
  `python3 scan.py import trivy.json`, set `SCAN_MAX_NEW: "10"` in the job env, run Trivy, don't call
  `tasks.py propose` themselves, no tabs) and `test_gitlab_rule_skips_own_commits_only` (the `when: never`
  rule's regex matches `<user.name of the job> <email>` in GitLab's `CI_COMMIT_AUTHOR` format, does not match
  human authors or look-alike names such as `dependency-scanner`, and comes before the rule that runs the job).
- Strengthened `test_report_not_utf8_is_a_clean_error` to assert the `not UTF-8` message (TW-4 fix), in
  addition to "no traceback".

The tests from the previous run already cover the other fixes and were re-checked against the final code:
`test_similar_package_names_get_separate_items` (TW-1/CR-2), `test_finding_back_after_dedup_window_is_proposed_again`
(TW-2/CR-2), `test_id_taken_by_an_unrelated_item_gets_another_id`, `Unit.test_free_id_avoids_taken_ids`
(free_id incl. -2/-3 suffixes and ID_MAX), `test_malformed_vulnerability_entries_do_not_crash` (TW-3),
`test_dry_run_does_not_pull` (CR-3), `test_failed_propose_is_reported_and_exits_nonzero`. No existing
test was weakened. Suite total: 63 test runs (integration tests run for both `Scan` and `ScanMigrated`).

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: one item per advisory and package, signature `<advisory>:<package>` | test_one_item_per_advisory_and_package, test_similar_package_names_get_separate_items, test_id_taken_by_an_unrelated_item_gets_another_id, test_old_trivy_format, Unit.test_merge_*, Unit.test_free_id_avoids_taken_ids, Unit.test_item_id_*, Unit.test_long_* (Scan + ScanMigrated) | `python3 -I tests/test_scan.py` | Pass |
| AC1: kind bug for high/critical else chore; urgent mark for critical | test_kind_and_urgent_by_severity, Unit.test_severity_is_case_and_space_insensitive, Unit.test_unknown_severity, Unit.test_title_urgent_and_truncated | `python3 -I tests/test_scan.py` | Pass |
| AC1: Trivy JSON behind an adapter; bad input is a clean error | test_empty_and_bad_reports, test_report_not_an_object_or_list, test_malformed_vulnerability_entries_do_not_crash, test_report_not_utf8_is_a_clean_error, test_missing_report_file, Unit.test_parse_trivy_* | `python3 -I tests/test_scan.py` | Pass |
| AC2: at most N new per run (project setting, default 10), rest in the summary | test_cap_reports_the_rest, test_cap_project_setting, test_default_cap_is_10, test_max_overrides_project_setting, test_blank_project_setting_means_default, test_cap_zero_proposes_nothing_and_lists_all, test_bad_cap_values, Unit.test_max_new | `python3 -I tests/test_scan.py` | Pass |
| AC3: re-run creates nothing new (dedup through p1-inbox) | test_rerun_creates_nothing_new, test_closed_item_stays_closed, test_finding_back_after_dedup_window_is_proposed_again; tasks.py dedup itself in tests/test_inbox.py | `python3 -I tests/test_scan.py`; `python3 -I tests/test_inbox.py` | Pass (63 OK); Pass (81 OK, 1 skipped) |
| `--dry-run` changes nothing, no pull (CR-3) | test_dry_run_changes_nothing, test_dry_run_with_known_items_records_nothing, test_dry_run_does_not_pull | `python3 -I tests/test_scan.py` | Pass |
| AC4: CI snippets for GitHub Actions and GitLab CI, thin; GitLab skips only push pipelines of its own commits (CR-1) | CiSnippets.test_snippets_run_scan_and_import_only, CiSnippets.test_gitlab_rule_skips_own_commits_only | `python3 -I tests/test_scan.py` | Pass (static checks only). Running the snippets in real GitHub Actions / GitLab pipelines: Not run, no CI runner or GitLab instance reachable from this sub-agent |
| AC5: verified on test beds tba-ci, tbb-ci with an outdated dependency | none | - | Not run: the test bed projects are not reachable from this clone (parent's recorded assumption; parent used `.scan-demo/` instead, not re-run here) |

## Focused test execution

Command:

`python3 -I tests/test_scan.py`

Result:

Pass: Ran 63 tests, OK (final run on 4fc7731 plus this run's test addition, inputs as listed under
Scope). `python3 -I tests/test_scan.py CiSnippets -v` -> 2 tests OK.

## Full test execution

Command:

`python3 -I tests/test_inbox.py` (the tasks.py propose/dedup suite scan.py depends on)

Result:

Pass: Ran 81 tests, OK (skipped=1), re-run on 4fc7731. The full `.taskcheck` suite was not run (see below).

## .taskcheck

Result:

Not run: `bash .taskcheck` was denied by the permission system for this sub-agent. The parent worker
must run it. `tests/test_scan.py` is listed in `.taskcheck`.

## Bugs found

None in this run. TW-1..TW-4 from the first run are fixed (since 57e6e4f); their tests pass at 4fc7731.

## Coverage

Status: unavailable. `coverage` is not installed (`import coverage` -> ModuleNotFoundError, Python 3.14.10),
and installing it is outside the test-writer's authority. A stdlib substitute was attempted:
- `python3 -m trace --count --summary --coverdir /tmp/tw-trace tests/test_scan.py Unit` traces only the
  test process. Most of scan.py runs in subprocesses (`sys.executable scan.py import ...` in the temp
  clones), and the in-process Unit tests load scan.py with `importlib` under a different module name; the
  run also failed to select the `Unit` class (`AttributeError: module '__main__' has no attribute 'Unit'`).
  No scan.py counters were produced. This output is diagnostic only and not reported as coverage.
- A subprocess-aware measurement (a temporary `sitecustomize.py` hook in /tmp via PYTHONPATH that
  records line hits for scan.py in the child processes) was denied by the permission system.

Metric: whole-file coverage of task-changed production files: not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-dep-scan; base
  a78039ba72ed3107badb1d557e7666a59ee901fe; HEAD 4fc77319e6438c099f44f2a9b39bfe78d127861d; commits
  9e8e290, 9fd91ea, 764de4e, 57e6e4f, 4fc7731 from the parent and `git log a78039b..HEAD`.
- Source/test snapshot identifier (including uncommitted inputs): sha256 values listed under Scope.
- Exact included files; renamed/deleted/excluded files and reasons: scan.py (Python, measurable in
  principle); templates/ci/github-scan.yml and templates/ci/gitlab-scan.yml (YAML configuration, not
  executable by Python coverage; checked statically by CiSnippets). Excluded: tests/test_scan.py (test),
  .taskcheck (test list), reviews/* (reports). No renames or deletions.
- Provider/version, command, working directory, and test selection: no coverage provider available;
  attempts listed above, working directory /home/eric/work/tfp-agents/agent-2.
- Run start/completion time and exit status: no new coverage attempt on 4fc7731 (the only production
  change is YAML, not measurable by Python coverage; scan.py is unchanged and the tool is still missing).
  Earlier attempt on 57e6e4f: trace attempt exited with a test-selection error; the
  subprocess hook attempt was denied before running.
- Generated report paths and report hashes/run identifier: none (no coverage report produced).
- Evidence outputs are fresh and inputs stayed unchanged: N/A, no coverage output. Production inputs
  match 4fc7731 (hashes under Scope).
- Final run after latest test additions and production fixes: tests yes (63 OK on 4fc7731 plus this run's
  test addition); coverage no (unavailable).

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `scan.py` | N/A (not measured) | N/A (not measured) | N/A (not measured) | N/A (not measured) |
| `templates/ci/github-scan.yml` | N/A (YAML) | N/A | N/A | N/A |
| `templates/ci/gitlab-scan.yml` | N/A (YAML) | N/A | N/A | N/A |

No aggregate: nothing was measured.

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `scan.py` (no line data) | Manual review of every function against the tests: parse_trivy, merge_findings, item_id, free_id (incl. the `-2`, `-3` loop and the ID_MAX cut), item_title, item_source, board_state (sync and no-sync), propose, max_new, cmd_import (OSError, UnicodeDecodeError, JSONDecodeError, ValueError, no findings, cap, dry-run, DUPLICATE, FAILED and exit 1), main | Each branch is exercised by at least one named test above (by reading, not measured). Not exercised: `propose` failing with empty output (`exit N` fallback text) - a defensive message path, low risk |
| `templates/ci/*.yml` | Real pipeline behavior (Trivy action, push with token, the GitLab never-rule incl. `$CI_PIPELINE_SOURCE == "push"` in GitLab's rule engine) | Static checks only (CiSnippets); needs a real CI run, see Unable to test |

## Unable to test

- AC5 (test beds tba-ci, tbb-ci with an outdated dependency): not reachable from this clone. Follow-up:
  the parent records it with `verify --skip` and an assumption, or a human runs it.
- The CI snippets in real GitHub Actions and GitLab pipelines (including that GitLab's `=~` rule and
  `CI_COMMIT_AUTHOR` behave as the static test assumes): no CI runner here. Follow-up on a test bed.
- Task-scoped coverage: no coverage tool installed, the subprocess-aware stdlib measurement was denied.
- `.taskcheck`: denied for this sub-agent; the parent must run it.

## Summary

Tests added and all validation passed on revision 4fc7731 (test_scan 63 OK, test_inbox 81 OK). The
CiSnippets tests cover the final CR-1 rule, including the new push-only restriction. No production defects
found in this run. Coverage could not be measured, `.taskcheck` was not run here, and AC5 plus the real CI pipeline
runs remain untested and need follow-up by the parent worker.
