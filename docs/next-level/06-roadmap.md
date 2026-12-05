# 6. Roadmap (proposal)

Each phase is usable on its own and is a prerequisite for the next. Order matters most for phase 2:
agents must lose access *before* they gain new powers.

| Phase | Goal | Main pieces | Blocked by questions |
|---|---|---|---|
| **0. Concepts** | Agree on this folder | answers to `questions.md`, decisions logged | - |
| **0b. Test bed** | Something real to build against (no reference project, D2) | two small contrasting demo projects with DEV/QA/PROD, runnable locally and in the cloud | Q19 |
| **1. Continuous board** | TFP works for a project that never ends | work item `kind`s, `inbox` + triage, archive of done items, living spec + ADRs, priorities across kinds; existing `chore-tier` and `model-aware-picking` fit here | Q9, Q10 |
| **2. Sandbox and runtime** | Agents provably have no secrets and no prod route, and run anywhere | agent container image, egress allow-list, `agents.py` pools on laptops and servers, model gateway, `done` via change request + merge bot | Q9, Q16 |
| **3. Environments and promotion** | What runs where is in git, gates are enforced | `environments/*.yaml`, artifacts + evidence records, portable gatekeeper, thin CI wrappers for GitHub and GitLab, human roles/approvals, dashboard lane | Q11, Q12, Q15 |
| **4. Control plane reads** | Agents can look at environments safely | MCP server with per-token policy, metrics/log/DEV-DB adapters, switchable redaction stage, audit log | Q8 |
| **5. Ops loop and rollback** | Findings flow into the board; grave issues are rolled back | scheduled reviews, alert -> incident/finding, post-release comparison, dedup + caps, "expected effect" on work items, autonomous rollback with guard rails | Q13 |
| **6. More autonomy** | Fewer human approvals where evidence is strong | autonomous PROD promotion per policy (D6), automatic agent pool scaling, agent-run incident mitigation beyond rollback | experience from 3-5 |

## Test bed instead of a reference project
There is no real project yet (D2). So that the adapters aren't guesses, TFP gets its own test bed:
small demo projects with DEV/QA/PROD that differ where projects differ most (deploy target, signal
sources). Every phase is verified against both (D10, Q19).
