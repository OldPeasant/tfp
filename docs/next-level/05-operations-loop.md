# 5. The operations loop: observe, analyze, propose

The input's most ambitious part: agents read metrics and telemetry and find weaknesses and
improvements, in the code, in the environments and in the architecture.

## Loop
```
observe  --->  analyze  --->  finding  --->  triage  --->  work item / proposal  --->  build & deliver
(control       (ops agent,    (with           (triage agent,(normal board)               |
 plane reads)   scheduled or   evidence:       human confirms,                            |
                on alert)      queries,        D13)                                       v
                               numbers)                                         observe the effect
```
Closing the loop matters: a work item created from a finding should say what metric it expects to
improve, and after the release the loop checks whether it did ("p95 of /search down from 900 to
<400 ms"). That turns "agents suggest improvements" into something measurable.

Signals for the test bed and the first adapters (D21): OpenTelemetry for instrumentation,
Prometheus for metrics, Loki for logs.

## Triggers
- **Scheduled reviews** (daily/weekly): an ops agent reads a fixed set of dashboards/queries over the
  control plane and writes a report + findings. Like a human SRE's weekly review.
- **Alerts**: the monitoring stack's alert creates an `incident` (urgent) or a `finding` (not urgent)
  on the board via the control plane, with the alert data.
- **After each release**: compare the new version with the previous one (errors, latency, resource
  use, cost). Regressions become findings tied to the release and its tasks.
- **Security advisories** (D26): a dependency scanner in CI (from phase 1) and the forge's advisories
  (phase 5) create inbox items, deduplicated by advisory id + package; the triage agent proposes
  `bug` (exploitable or high/critical, critical marked urgent) or `chore`. The fix is a normal task.
- **Cost/capacity reports**: cloud cost per environment, utilisation; candidates for resizing.

## Kinds of output, and who decides
| Output | Example | Default route |
|---|---|---|
| Code fix | N+1 query found from slow-query metrics | finding -> `bug` work item, normal board |
| Test gap | Error type in PROD that no test covers | `chore`/`bug` with a regression test |
| Environment change | Memory limit too low, pods OOM-killed weekly | `infra` work item; DEV apply by agent, PROD via promotion |
| Architecture | Reporting queries load the OLTP DB; propose a read replica or separate service | `proposal` (ADR draft), human decides |
| Operational | Alert is noisy, runbook missing | `chore` |
| No action | Explained, expected behaviour | finding closed with reason (keeps the next agent from re-finding it) |

## Risks to design against
- **Finding floods.** Agents find *something* every time they look. Without limits the board drowns.
  Need: dedup (same signature -> same finding), thresholds, a cap per review, an `inbox` state that
  isn't claimable until triaged, and closing reasons that stick.
- **Noise as evidence.** "Latency up 10%" on low traffic is noise. Findings should carry the query,
  time range and comparison, so a human can judge in a minute.
- **Cost of always-on agents.** Scheduled reviews are cheap; agents watching continuously aren't. Use
  deterministic alerting for detection and agents for analysis.
- **Incidents at 3 a.m.** Decided (D6): agents roll back autonomously when an issue meets the
  policy's rollback triggers (04-delivery.md "Rollback"). Anything beyond rollback (config changes,
  scaling, hotfix deploys) waits for a human until the policy allows more.

## Where the ops agents run
The development agents run on laptops in bursts. The ops loop needs scheduling and must work when
every laptop is closed: a CI schedule, a small server, or cloud-scheduled Claude sessions. It also
must run in the sandbox zone with only the MCP token, never inside the control plane. Decided (D4):
it runs on servers/cloud, independent of laptops.
