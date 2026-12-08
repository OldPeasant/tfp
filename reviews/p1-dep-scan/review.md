# Code Review

Date: 2026-12-08

Task: p1-dep-scan - Security findings into the inbox (Trivy)

Scope: the whole task diff `git diff a78039ba..4fc7731` (scan.py, templates/ci/github-scan.yml, templates/ci/gitlab-scan.yml, tests/test_scan.py, .taskcheck). This is the final review. It focuses on what changed since the previous review at 57e6e4f: templates/ci/gitlab-scan.yml (the fix for the previous CR-1) and tests/test_scan.py (new CiSnippets tests, plus a stricter assertion in the non-UTF-8 test). The rest of the task diff is unchanged since the previous review and was checked again for regressions. Committed changes only. The untracked `.scan-demo/` and an uncommitted change to tests/test_scan.py in the working tree are not part of the reviewed revision (see Notes).

Requirements:
- Task acceptance criteria and notes (`python tasks.py show p1-dep-scan`)
- Recorded assumptions for p1-dep-scan (cap = SCAN_MAX_NEW, urgent = `URGENT:` title prefix, known findings don't count toward the cap, test beds replaced by a local Trivy report)
- AGENTS.md (task protocol, evidence rules)
- reviews/p1-dep-scan/fixes.md (second fix cycle) and reviews/p1-dep-scan/tests.md
- The repository has no SPEC.md, docs/ARCHITECTURE.md or docs/QUALITY.md

Git range:
- Branch: main
- HEAD: 4fc77319e6438c099f44f2a9b39bfe78d127861d
- Base/start: a78039ba72ed3107badb1d557e7666a59ee901fe
- Commits reviewed: 5 (9e8e290, 9fd91ea, 764de4e, 57e6e4f, 4fc7731)

Summary: 0 P0, 0 P1, 0 P2, 1 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | The committed GitLab rule test doesn't check the pipeline-source condition that the fix added**
    - File: `tests/test_scan.py:334-347` (revision 4fc7731)
    - Category: Tests
    - Problem: `test_gitlab_rule_skips_own_commits_only` finds the rule with the regex `\$CI_COMMIT_AUTHOR =~ /(.+)/\s*\n\s*when: never`, and then checks only the author pattern and the rule order. If someone removed `$CI_PIPELINE_SOURCE == "push" &&`, which is the previous CR-1 regression, this test would still pass.
    - Why it matters: Without the condition, the scheduled scan silently stops running after the scan's first push to main. The test's name and docstring say it guards this rule, but it doesn't guard the part that was just fixed.
    - Suggested fix: Assert that the never-rule line also has `$CI_PIPELINE_SOURCE == "push" &&`. The uncommitted working-tree change to tests/test_scan.py does exactly this, with an assertion on the `if:` line, a check that no other sources are named, and a check that there is exactly one never-rule. Commit it with the evidence.

## Status of earlier findings

- **First review CR-1 (GitLab pipeline loop)**: fixed in 57e6e4f and still fixed. The never-rule matches the `dependency-scan` identity that before_script sets.
- **First review CR-2 / TW-1 / TW-2 (id collisions, re-proposal after the dedup window)**: fixed in 57e6e4f. No change since then, and no regression.
- **First review CR-3 (`--dry-run` pulls)**: fixed in 57e6e4f. No change since then, and no regression.
- **TW-3 / TW-4 (malformed Vulnerabilities, non-UTF-8 report)**: fixed in 57e6e4f. In 4fc7731, the non-UTF-8 test also checks the "not UTF-8" message now, so it is stronger.
- **Second review CR-1 (P2, the self-trigger rule also stopped scheduled and manual scans)**: fixed. `templates/ci/gitlab-scan.yml:22` is now `- if: $CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_AUTHOR =~ /^dependency-scan </` with `when: never`. Pushes made with SCAN_TOKEN start pipelines with source `push`, so the loop is still prevented. `schedule`, `web`, `api` and `trigger` pipelines no longer match, so they fall through to `$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH` and scan. GitLab `rules:if` supports combining `==` and `=~` with `&&`. The comment above the rule describes the behavior correctly. As in the earlier cycles, this was checked against the YAML and GitLab's documented variable semantics, not run on a GitLab instance. fixes.md says the same.

## Notes (not findings)

- Regression check: the only production change since 57e6e4f is the YAML rule. scan.py and github-scan.yml are unchanged. Criteria #1-#4 behave as in the previous review.
- New CiSnippets tests: `test_snippets_run_scan_and_import_only` statically checks that both snippets call `python3 scan.py import trivy.json`, set `SCAN_MAX_NEW: "10"` in the job env, don't call `tasks.py propose` directly, and contain no tabs. `test_gitlab_rule_skips_own_commits_only` checks that the author pattern matches the configured git user name in the `Name <email>` form and doesn't match similar names, and that the never-rule comes first. These are reasonable static checks for criterion #4, given that no CI runner is available here.
- `python3 -I tests/test_scan.py`: 63 tests, OK. The working tree was used, which includes the uncommitted extra assertions from CR-1. Those only add checks inside an existing test, so the committed revision runs the same 63 tests.
- Working tree: `tests/test_scan.py` has an uncommitted 7-line addition (see CR-1), and `.scan-demo/` is untracked. Neither is part of revision 4fc7731.
- Security: I found no secrets in the diff. SCAN_TOKEN is still documented as masked and protected.
