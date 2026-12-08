# Code Review

Date: 2026-12-08

Task: p1-dep-scan - Security findings into the inbox (Trivy)

Scope: the whole task diff `git diff a78039ba..57e6e4f` (scan.py, templates/ci/github-scan.yml, templates/ci/gitlab-scan.yml, tests/test_scan.py, .taskcheck). The review focuses on the fixes for the earlier findings CR-1..CR-3 (previous review.md) and TW-1..TW-4 (tests.md), as described in fixes.md, and checks for regressions. Committed changes only. The untracked `.scan-demo/` was not reviewed.

Requirements:
- Task acceptance criteria and notes (`python tasks.py show p1-dep-scan`)
- Recorded assumptions for p1-dep-scan (cap = SCAN_MAX_NEW, urgent = `URGENT:` title prefix, known findings don't count toward the cap, test beds replaced by a local Trivy report)
- AGENTS.md (task protocol, evidence rules)
- Integration contract in tasks.py: `cmd_propose`, `ID_RE`, `dedup_match`, `seen_again`, `load`, `sync`, `me`
- The repository has no SPEC.md, docs/ARCHITECTURE.md or docs/QUALITY.md

Git range:
- Branch: main
- HEAD: 57e6e4fcd72a2731689554bf4329fa2e9c421b59
- Base/start: a78039ba72ed3107badb1d557e7666a59ee901fe
- Commits reviewed: 4 (9e8e290, 9fd91ea, 764de4e, 57e6e4f)

Summary: 0 P0, 0 P1, 1 P2, 0 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | The GitLab self-trigger rule also stops scheduled and manual scans when main's last commit was made by the scan**
    - File: `templates/ci/gitlab-scan.yml:20-22`
    - Category: Integration
    - Problem: The fix for the earlier CR-1 adds `- if: $CI_COMMIT_AUTHOR =~ /^dependency-scan </` with `when: never` as the first rule. The rule doesn't check the pipeline source. In GitLab, `CI_COMMIT_AUTHOR` is the author of the commit the pipeline runs for, and that is the branch head in every pipeline type, including `schedule` and `web`. With the board on main, every scan that finds anything pushes at least one commit to main: a `propose:` commit for each new item, or a `seen:` commit for each known one. Those commits are made as `dependency-scan` (tasks.py `publish` commits with the git identity that before_script sets). From then on, the daily pipeline schedule (setup step 2 in the snippet header) and the manual "Run pipeline" both see a `dependency-scan` head commit, and the job is skipped. Scanning only starts again after a human pushes to main. With a migrated board, the scan's commits go to `board` and this does not happen.
    - Why it matters: The snippet says the schedule exists to catch "new advisories between builds". With the board on main, which the header names as a supported setup, the scheduled scan stops running after its first successful run, and nothing reports it. This partly breaks criterion #4 for the setup the snippet documents.
    - Suggested fix: Only skip pipelines that the scan's own pushes started: `- if: $CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_AUTHOR =~ /^dependency-scan </` with `when: never`. Keep the comment, and say there that schedules and manual runs still run.

## P3 Low

None.

## Verification of the earlier findings

- **CR-1 (GitLab pipeline loop)**: fixed for push pipelines. The rule matches `Name <email>` against the name that before_script sets, and tasks.py commits with that git identity, so the job's own pushes no longer start the scan again. The side effect on schedule and web pipelines is reported above as the new CR-1. This was read from the YAML and GitLab's variable semantics. It was not run in a real GitLab instance, and fixes.md says so too.
- **CR-2 / TW-1 / TW-2 (id collisions, re-proposal after the dedup window)**: fixed. `board_state()` loads the board once and builds `taken` from every id on it (the same `analyze(load())` map that `cmd_propose` uses for its `exists:` check). `free_id()` then gives each new finding a free id and adds it to `taken`, so findings in the same run can't collide either. Candidates are `base`, then `stem-<sha1[:8]>`, then `...-<hash>-N`. They stay within ID_MAX, match `ID_RE`, and the loop always ends. A long base id that already ends in the same hash falls through to `-2` correctly. Covered by test_similar_package_names_get_separate_items, test_finding_back_after_dedup_window_is_proposed_again, test_id_taken_by_an_unrelated_item_gets_another_id (Scan and ScanMigrated) and Unit.test_free_id_avoids_taken_ids. A different process could still take an id between `board_state` and the `propose` subprocess. In that case the finding is reported as FAILED for that run and gets a free id on the next run. That is acceptable.
- **CR-3 (`--dry-run` pulls)**: fixed. `board_state(..., sync=not a.dry_run)` skips `t.sync()`, and the help text now says "no pull, no push". test_dry_run_does_not_pull checks that HEAD is unchanged after a remote commit.
- **TW-3 (malformed Vulnerabilities)**: fixed. A non-list `Vulnerabilities` value is treated as empty, and entries that aren't objects are skipped (scan.py `parse_trivy`). Covered by test_malformed_vulnerability_entries_do_not_crash.
- **TW-4 (non-UTF-8 report)**: fixed. `UnicodeDecodeError` is caught before `JSONDecodeError`. That order matters, because UnicodeDecodeError is a ValueError but not a JSONDecodeError. The run exits with a clear message. Covered by test_report_not_utf8_is_a_clean_error.
- **Test change**: test_failed_propose_is_reported_and_exits_nonzero now makes propose fail through a `,` in the package name, which tasks.py still refuses. The test still checks the FAILED summary and exit code 1, so the failure path keeps its coverage. The test was changed for a valid reason and was not weakened.

## Notes (not findings)

- No regressions found in criteria #1-#3. Each signature gets one item after `merge_findings`. The kind and the `URGENT:` mark follow the severity. The cap is applied most severe first, and findings over the cap are listed in the SUMMARY. A rerun only records occurrences, because `dedup_match` runs before the id is used.
- I ran `python3 -I tests/test_scan.py`: 61 tests, OK. tests/test_scan.py is in `.taskcheck`.
- Security: `tasks.py propose` runs with an argument list and no shell. `SCAN_TOKEN` is documented as masked and protected. I found no secrets in the diff.
- Evidence: `python tasks.py verify p1-dep-scan` still shows nothing recorded for criteria #1-#5. Criterion #5 (test beds `tba-ci`/`tbb-ci`) was not run there, according to the assumption. It must be recorded with `--skip` and a reason, not as verified.

## Review conclusion

Material issues found; fix before completing the task. CR-1 is a one-line change to the GitLab rule. Everything else from the earlier review and test report is correctly fixed.
