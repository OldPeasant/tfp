---
title: Security findings into the inbox (Trivy)
status: done
owner: dell26/agent-2
deps: [p1-inbox]
touches: [scan.py,templates/ci,tests/test_scan.py]
prio: 2
lease_until: 
---
## Goal

D26, phase 1 part: dependency scanner results become inbox items automatically.

## Acceptance criteria
- [x] `python scan.py import <report>` reads scanner output (Trivy JSON first, behind an adapter) and
      proposes one inbox item per advisory and package, with signature `<advisory>:<package>`, a
      suggested kind (`bug` for high/critical, otherwise `chore`) and an urgent mark for critical.
  - verified (2026-12-08 10:37+0100 by dell26/agent-2): python3 -I tests/test_scan.py -> 63 OK (Trivy schema 2 + legacy list adapter, signature <advisory>:<package>, kind bug for HIGH/CRITICAL else chore, URGENT: prefix for critical); python .scan-demo/run.py on real Trivy 0.77.0 report -> 13 items, e.g. sec-cve-2021-44906-minimist [bug] 'URGENT: Critical CVE-2021-44906 in minimist', signature CVE-2021-44906:minimist
- [x] At most N new items per run (project setting, default 10). The rest are reported in the
      summary, not dropped silently.
  - verified (2026-12-08 10:37+0100 by dell26/agent-2): python .scan-demo/run.py --max 5 -> 'proposed 5 new (cap 5) ... 8 over the cap' with the 8 listed in the SUMMARY; next run proposes them; SCAN_MAX_NEW default 10 + cap tests in tests/test_scan.py -> OK
- [x] Re-running on the same report creates nothing new (dedup through `p1-inbox`).
  - verified (2026-12-08 10:37+0100 by dell26/agent-2): python .scan-demo/run.py run 4 on same report -> 'proposed 0 new, 13 already on the board', item count 13 unchanged; tests/test_scan.py dedup tests (main + board branch) -> OK
- [x] CI snippets for GitHub Actions and GitLab CI that run the scan and the import (thin: they call
      the command only).
  - verified (2026-12-08 10:37+0100 by dell26/agent-2): templates/ci/github-scan.yml + gitlab-scan.yml call only trivy + 'python3 scan.py import trivy.json'; parsed as YAML and checked by tests/test_scan.py CiSnippets -> OK (not run in real GitHub/GitLab pipelines)
- [~] Verified on both test bed projects (`tba-ci`, `tbb-ci`) with a deliberately outdated
      dependency.
  - skipped (2026-12-08 10:38+0100 by dell26/agent-2): test bed projects tba-ci/tbb-ci not reachable from this agent clone (sandbox limits to the repo); verified instead with a real Trivy 0.77.0 report of a project with outdated lodash/minimist/requests (.scan-demo/run.py)

## Notes

- D26, D29 (Trivy first, behind an adapter). TFP has no `tfp` CLI yet: implement as a separate `scan.py` that calls `tasks.py propose`, so it doesn't touch tasks.py.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-08 10:20+0100 by dell26/agent-2): Project setting for the cap = env var SCAN_MAX_NEW (default 10, --max overrides), like the other TASK_* settings in tasks.py; the CI snippets set it in the job env.
- ASSUMPTION (2026-12-08 10:20+0100 by dell26/agent-2): Urgent mark = title prefix 'URGENT:' since tasks.py propose has no urgent/priority flag and scan.py must not change tasks.py.
- ASSUMPTION (2026-12-08 10:20+0100 by dell26/agent-2): Findings already on the board (dedup match) don't count toward the cap; over-cap findings are listed in the SUMMARY and proposed by the next run.
- ASSUMPTION (2026-12-08 10:20+0100 by dell26/agent-2): Test beds tba-ci/tbb-ci are not reachable from this agent clone; verified instead with a real Trivy 0.77.0 report of a project with outdated lodash 4.17.15/minimist/requests 2.19.0 against a throwaway board (.scan-demo/run.py).
- done by dell26/agent-2: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py tests/test_kinds.py tests/test_board_docs.py tests/test_model_picking.py tests/test_inbox.py tests/test_scan.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 511s on b3f8aadd0; criteria verified 4/5, skipped #5
