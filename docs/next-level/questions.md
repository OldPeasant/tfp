# Open questions

Answer in any order. When answered, the question moves to [decisions.md](decisions.md) as `D<n>`.
Answered so far: Q1 (D2), Q2 (D3), Q3 (D4), Q4 (D7), Q5 (D5, D8), Q6 (D6), Q7 (D14), Q8 (D15),
Q9 (D12), Q10 (D13), Q11 (D19), Q12 (D20), Q13 (D21), Q14 (D10), Q15 roles (D16), Q16 (D18),
Q17 (D9), Q18 (D11), Q19 shape (D22), Q20 (D17).

## Trust and governance
- **Q15 (rest). Identities.** Roles are decided (D16); where do identities come from? Options: the
  forge's users (simplest, moves with D2 only if users are mapped again), the company IdP via OIDC
  (portable, more setup), or both (IdP as the source, forge accounts linked). Can wait until phase 3.

## Delivery
- **Q21. DEV leases (D7) defaults.** Max hold time 30 min, DEV reset to main + synthetic DB baseline
  on release, number of slots configurable per project (default 1). OK?

## Test bed
- **Q23. Cloud account and budget for the test bed (D22).** Which cloud account, and what monthly
  budget? *Suggestion:* start local only (k3d for (a), docker compose for (b)), which is enough for
  phases 0b-2; decide on the cloud part before phase 3, with a hard budget cap and everything torn
  down by script when idle.

## Project setup (new, follows from D15, D17, D20)
- **Q24. Project settings file.** Several decisions name a setting "defined at project setup,
  changeable later": audit retention (D15), "big" thresholds (D17), preview environments (D20), DEV
  slots (Q21), sensitive paths. *Suggestion:* one file, e.g. `tfp/project.yaml`, written by the setup
  and listed as a control file, so every later change needs a human (D17). In particular an agent can
  then never shorten the audit retention. OK?

## Runtime
- **Q25. Budgets for laptop agents (follows from D18).** Laptop agents use personal subscriptions,
  so they bypass the model gateway: the per-project budget and usage log cover only unattended
  agents. *Suggestion:* accept this; the runner on the laptop still reports token usage to the board
  (as `chore-tier`'s `rate_limit_event` work starts to), so the dashboard shows the whole picture, but
  only the gateway enforces limits. OK?
