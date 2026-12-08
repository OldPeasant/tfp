# Architecture decision records

`SPEC.md` describes *what* the product is now; ADRs record *why* it is that way. One file per
decision: `NNNN-<short-title>.md`, numbered in order (`0001-...`, `0002-...`). Copy
`0000-template.md` to start one.

Status, in the `Status:` line:
- `proposed`: a draft. A `proposal` item writes one; nothing is implemented from it yet.
- `accepted`: a human accepted it. The implementation items are filed and the ADR names them.
- `rejected`: a human rejected it. Keep the file: the reasons stay useful.
- `superseded by NNNN`: a later ADR replaced it. Don't rewrite an accepted ADR; write a new one.

**Proposal flow.** The agent working a `proposal` item writes `docs/adr/NNNN-<title>.md` with
`Status: proposed` and names it in the item's Notes. The human who accepts the proposal sets
`Status: accepted` (or `rejected`), the date and `Deciders:` in the same commit that records the
decision; the implementation items filed for it name the ADR.

**Decisions inside ordinary tasks** that others must follow (a library, a data format, an API rule)
get an ADR too: written as `accepted` by that task when the spec or a human already decided it,
otherwise as `proposed` plus `python tasks.py assume <id> "..."` so a human confirms it.
