# Code Review

Date: 2026-12-08

Task: p1-dep-scan - Security findings into the inbox (Trivy)

Scope: task commits 9e8e290 (scan.py, templates/ci/github-scan.yml, templates/ci/gitlab-scan.yml) and 9fd91ea (tests/test_scan.py, .taskcheck), reviewed as `git diff a78039ba..9fd91ea`. Committed changes only; the untracked `.scan-demo/` was not reviewed.

Requirements:
- Task acceptance criteria and notes (`python tasks.py show p1-dep-scan`)
- Recorded assumptions #1-#4 for p1-dep-scan (`python tasks.py assumptions`)
- AGENTS.md (task protocol, evidence rules)
- Integration contract: `tasks.py` `cmd_propose`, `seen_again`, `dedup_match`, `sync`, `update`
- The repository has no SPEC.md, docs/ARCHITECTURE.md or docs/QUALITY.md

Git range:
- Branch: main
- HEAD: 9fd91ea52d61e96e1cbf31148de2d177f4bd6d03
- Base/start: a78039ba72ed3107badb1d557e7666a59ee901fe
- Commits reviewed: 2

Summary: 0 P0, 1 P1, 1 P2, 1 P3

## P0 Critical

None.

## P1 High

- [ ] **CR-1 | The GitLab snippet starts an endless chain of pipelines when the board is on main**
    - File: `templates/ci/gitlab-scan.yml:17-32`
    - Category: Integration
    - Problem: The job runs on every pipeline for the default branch (`rules: - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH`) and pushes with a project access token (`SCAN_TOKEN`). Pushes made with a project access token start new pipelines in GitLab, unlike pushes made with `CI_JOB_TOKEN` or GitHub's `GITHUB_TOKEN`. When the board is on main, every `scan.py import` pushes at least one commit to main. Each new item is a `propose:` commit. Each finding already on the board goes through `seen_again`, which calls `update()` and pushes a `seen:` commit (tasks.py:2225-2241). Neither commit message contains `[skip ci]`, and the push has no `-o ci.skip`. So each push starts a new main pipeline. That pipeline runs the scan again and records another occurrence for every known finding, which pushes again. The chain never stops, even when there are no new findings. It also defeats the per-run cap, because the next pipeline proposes the next batch straight away. The snippet's own header says the board on main is a supported setup ("main, or branch `board` after `tasks.py board init`"). The GitHub snippet doesn't have this problem, because pushes made with `GITHUB_TOKEN` don't start workflows.
    - Why it matters: In GitLab with a non-migrated board, this uses up CI minutes without limit, floods main with commits (each one also starts the project's other jobs), and keeps raising occurrence counts. This breaks criterion #4 (the snippet must run the scan and the import safely) and works against criterion #2 (the per-run cap).
    - Suggested fix: Don't run the job on pipelines started by its own pushes. For example, add `if: $CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_AUTHOR =~ /dependency-scan/` with `when: never` before the existing rule, or limit the job to `schedule`/`web` sources plus pushes not made by the scan user. Another option is to require a migrated board in GitLab. Add a short comment that explains why.

## P2 Medium

- [ ] **CR-2 | The fixed item id makes the import fail every run once the old item's dedup window has passed, or when two signatures map to the same id**
    - File: `scan.py:109-115` (id), `scan.py:198-201` (failure), together with `tasks.py:2202-2206`
    - Category: Correctness
    - Problem: `item_id()` builds the id only from `sec-<advisory>-<package>`. `dedup_match` returns None for an item that closed more than `TASK_DEDUP_DAYS` (default 30) ago. Take a finding whose item was closed (for example "accepted risk") or dropped more than 30 days ago, and that Trivy still reports. `cmd_propose` then reaches `if a.id in ts: sys.exit("exists: ...")`. scan.py counts that as `failed` and ends with exit code 1. This happens on every later run, so the daily CI job fails for good and no new item is opened, even though the dedup design says a signature seen again after the window should open a new item. Two different signatures can also produce the same slug, for example npm packages `foo.bar` and `foo-bar`, or `@scope/pkg` and `scope-pkg` with the same advisory. When that happens, the second signature can never be proposed and fails in the same way. `known_signatures` already loads the board, so the information to avoid this is available.
    - Why it matters: The CI scan job fails permanently after an ordinary triage decision ages out, and a finding can be left out of the inbox for good. No test covers either case.
    - Suggested fix: Before proposing, check the loaded board for an id collision. If the id exists with a different or expired signature, add a suffix (for example the short signature hash that is already used for long ids, or `-2`). Add a test that closes an item and runs with `TASK_DEDUP_DAYS=0`.

## P3 Low

- [ ] **CR-3 | `--dry-run` still syncs the local checkout**
    - File: `scan.py:146` (`known_signatures` calls `t.sync()`), `scan.py:195-197`
    - Category: Quality
    - Problem: The `--dry-run` help says "change nothing". It still calls `tasks.sync()`, which can run `git pull --rebase --autostash` on the current checkout. The board on the remote is not changed (test_dry_run_changes_nothing checks only that), but the local branch can be changed.
    - Why it matters: Running a "dry" command can rebase local unpushed commits, which a user wouldn't expect.
    - Suggested fix: Skip `sync()` in dry-run mode and only fetch, or reword the help text to "proposes nothing".

## Notes (not findings)

- Criteria #1-#3 match the code. There is one item per advisory and package after `merge_findings`. The signature is `<advisory>:<package>`. The kind is `bug` for HIGH/CRITICAL, otherwise `chore`. The cap is applied most severe first, and findings over the cap are listed in the SUMMARY. A rerun records occurrences only. The `tests/test_scan.py` tests cover these cases on a main board and a migrated board. I ran `python3 -I tests/test_scan.py`: 22 tests passed. The integration with `tasks.py propose` (argument names and the `DUPLICATE` output prefix) matches tasks.py:2185-2241 and 2701-2706.
- The subprocess call uses an argument list without a shell, so report values can't inject commands. In the GitHub snippet, `GITHUB_TOKEN` comes from checkout's persisted credentials. In the GitLab snippet, `SCAN_TOKEN` is used in the remote URL inside the job workspace, and the comments say to make the variable masked and protected. I found no secrets in the diff.
- `python tasks.py verify p1-dep-scan` shows no evidence recorded yet for any criterion. Criterion #5 (test beds `tba-ci`/`tbb-ci`) was not run on those test beds, according to assumption #4. It must be recorded as `--skip` with a reason, not as verified.

## Review conclusion

Material issues found; fix before completing the task.
