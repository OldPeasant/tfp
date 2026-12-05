# TFP next level: from "build it fast" to "develop and run it continuously"

Discussion notes for the next big version of TFP. Nothing here is implemented yet; this folder is
where we think it through before writing code. Status of every statement: **proposal** until it
appears as *decided* in [decisions.md](decisions.md).

| File | What it covers |
|---|---|
| [00-input.md](00-input.md) | The original ideas, verbatim |
| [01-vision.md](01-vision.md) | What changes, what stays, guiding principles |
| [02-domain-model.md](02-domain-model.md) | The new nouns: work items, artifacts, environments, releases, evidence, findings |
| [03-trust-and-control.md](03-trust-and-control.md) | Who may do what where; secrets; production data; the control plane (MCP and GitOps) |
| [04-delivery.md](04-delivery.md) | Build once, promote through DEV -> QA -> PROD, gates and evidence |
| [05-operations-loop.md](05-operations-loop.md) | Metrics and telemetry -> findings -> tasks; incidents; improvement proposals |
| [06-roadmap.md](06-roadmap.md) | Proposed phases, smallest useful steps first |
| [07-portability-and-runtime.md](07-portability-and-runtime.md) | Platform independence (GitHub <-> GitLab), adapters, where agents run, scaling |
| [questions.md](questions.md) | Open questions, numbered `Q<n>`, to be answered by humans |
| [decisions.md](decisions.md) | Decision log, numbered `D<n>`: what was decided, when, why |

How we work on it: answer or challenge a question in `questions.md` (in chat is fine), and the answer
moves to `decisions.md` and is folded into the topic file. When the open questions of a phase in the
roadmap are answered, that phase becomes a task board like any other TFP project.

## Where we stopped (2026-12-05)
- Three rounds of discussion done: decisions D1-D22 in [decisions.md](decisions.md).
- Open in [questions.md](questions.md): Q15 (identities), Q21 (DEV lease defaults), Q23 (cloud
  account/budget for the test bed), and two new ones from this round: Q24 (one project settings file
  as a control file) and Q25 (no enforced budget for laptop agents).
- None of them blocks phases 0b-2. Next step after these: turn phase 0b (test bed) and phase 1
  (continuous board) into task boards.
- To resume in a new session: "Continue the next-level discussion in docs/next-level/: read README.md,
  decisions.md and questions.md, then go on with the open questions."
