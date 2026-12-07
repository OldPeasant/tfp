# 6. Roadmap (proposal)

Each phase is usable on its own and is a prerequisite for the next. Order matters most for phase 2:
agents must lose access *before* they gain new powers.

| Phase | Goal | Main pieces | Blocked by questions |
|---|---|---|---|
| **0. Concepts** | Agree on this folder | answers to `questions.md`, decisions logged | - |
| **0b. Test bed** | Something real to build against (no reference project, D2) | two small contrasting demo projects with DEV/QA/PROD, runnable locally and in the cloud | Q23 (cloud part only) |
| **1. Continuous board** | TFP works for a project that never ends | work item `kind`s, `inbox` + triage, archive of done items, living spec + ADRs, priorities across kinds; dependency scanner -> inbox (D26); existing `chore-tier` and `model-aware-picking` fit here | - (D12, D13) |
| **2. Sandbox and runtime** | Agents provably have no secrets and no prod route, and run anywhere | agent container image, egress allow-list, `agents.py` pools on laptops and servers, model gateway, `done` via change request + merge bot | - (D18, D25) |
| **3. Environments and promotion** | What runs where is in git, gates are enforced | `environments/*.yaml`, artifacts + evidence records, portable gatekeeper, thin CI wrappers for GitHub and GitLab, human roles/approvals, dashboard lane | Q15 (identities) |
| **4. Control plane reads** | Agents can look at environments safely | MCP server with per-token policy, metrics/log/DEV-DB adapters, switchable redaction stage, audit log | - (D15) |
| **5. Ops loop and rollback** | Findings flow into the board; grave issues are rolled back | scheduled reviews, alert -> incident/finding, post-release comparison, dedup + caps, "expected effect" on work items, forge security advisories as a signal (D26), autonomous rollback with guard rails | - (D21) |
| **6. More autonomy** | Fewer human approvals where evidence is strong | autonomous PROD promotion per policy (D6), automatic agent pool scaling, agent-run incident mitigation beyond rollback | experience from 3-5 |

## Test bed instead of a reference project
There is no real project yet (D2). So that the adapters aren't guesses, TFP gets its own test bed:
small demo projects with DEV/QA/PROD that differ where projects differ most (deploy target, signal
sources). Every phase is verified against both (D10). Shape (D22): (a) web service + Postgres on
Kubernetes, on GitLab; (b) no Kubernetes (compose host or serverless + static frontend), on GitHub;
both instrumented with OpenTelemetry, Prometheus, Loki (D21).
