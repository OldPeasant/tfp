# Open questions

Answer in any order. When answered, the question moves to [decisions.md](decisions.md) as `D<n>`.
Answered so far: Q1 (D2), Q2 (D3), Q3 (D4), Q4 (D7), Q5 (D5, D8), Q6 (D6), Q7 (D14), Q8 (D15),
Q9 (D12), Q10 (D13), Q11 (D19), Q12 (D20), Q13 (D21), Q14 (D10), Q15 roles (D16), Q16 (D18),
Q17 (D9), Q18 (D11), Q19 shape (D22), Q20 (D17), Q21 (D23),
Q24 (D24), Q25 (D25).

## Trust and governance
- **Q15 (rest). Identities.** Roles are decided (D16); where do identities come from? Options: the
  forge's users (simplest, moves with D2 only if users are mapped again), the company IdP via OIDC
  (portable, more setup), or both (IdP as the source, forge accounts linked). Can wait until phase 3.

## Test bed
- **Q23. Cloud account and budget for the test bed (D22).** Which cloud account, and what monthly
  budget? *Suggestion:* start local only (k3d for (a), docker compose for (b)), which is enough for
  phases 0b-2; decide on the cloud part before phase 3, with a hard budget cap and everything torn
  down by script when idle.

## Maintenance
- **Q26. Security updates of dependencies.** How do we deal with necessary security updates of the
  libraries a project uses? Can detection of security issues be automated (dependency and
  vulnerability scanners in CI, advisories from the forge), with tasks to fix them created on the
  board automatically, e.g. as `chore` or `bug` items through the operations loop?
