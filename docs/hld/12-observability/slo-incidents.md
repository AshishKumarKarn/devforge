---
level: Senior
priority: critical
objectives:
  - Define SLIs, SLOs and error budgets that guide decisions
  - Build burn-rate alerts
  - Lead incidents and write useful post-mortems
prereqs: [hld/12-observability/index.md]
related: [hld/02-scalability-reliability/availability-dr.md, hld/11-reliability-patterns/index.md]
refs: [sre-slo, sre-risk, sre-alerting, sre-incident]
---
# SLOs, alerting and incidents

## Why SLOs

"As reliable as possible" is not a target: nobody knows when to stop or when to slow down. 100% is wrong for nearly everything, since users cannot distinguish 99.99% from 100% behind a mobile network with 99.5%, and the last step prevents every change.

| Term | Meaning | Example |
|---|---|---|
| **SLI** | measured ratio: good events / valid events | share of checkouts answered without 5xx in under 500 ms |
| **SLO** | internal target over a period | 99.9% over 30 days |
| **SLA** | contract with consequences | 99.5%, otherwise credit |
| **Error budget** | 1 − SLO | 0.1% of requests may fail |

The SLA must be looser than the SLO, so you notice before it costs money.

### Good SLIs

Measure near the **user** (at the balancer or in the client), for journeys rather than servers. CPU is not an SLI. For pipelines use *freshness* and *correctness*; for storage *durability*.

## Error budget as a decision tool

With 100 million requests per month and 99.9%, 100,000 may fail.

- Budget remains: take risks, release quickly, experiment.
- Budget is exhausted: changes only for reliability, until it recovers.

It turns the eternal dispute between "faster" and "more stable" into a number both sides agreed beforehand. Without agreed consequences it is only a diagram.

## Alerts

**Alert on symptoms, not causes.** "Users cannot pay" wakes someone. "CPU 90%" is perhaps good utilization. Every page must be urgent, important, actionable and new.

### Burn rate

Burn rate 1 uses up the budget exactly in the period. Formula: `error rate / (1 − SLO)`.

| Burn rate | Budget used | Window (long / short) | Reaction |
|---|---|---|---|
| 14.4 | 2% in 1 h | 1 h / 5 min | page |
| 6 | 5% in 6 h | 6 h / 30 min | page |
| 1 | 10% in 3 days | 3 d / 6 h | ticket |

Example for SLO 99.9%: at an error rate of 1.44% for an hour, 14.4 × 0.1%, you are paged. The **short** window ensures that the alert ends soon after the problem does. These values come from the Google SRE Workbook.

```text
(   errors:ratio_rate1h  > 14.4 * 0.001
and errors:ratio_rate5m  > 14.4 * 0.001 )
```

## Incidents

```mermaid
flowchart LR
    D["detect"] --> T["triage: impact, severity"] --> M["MITIGATE: roll back, switch off, shift traffic"] --> F["find the cause"] --> R["repair"] --> P["post-mortem"]
```

**Restore first, then understand.** The most frequent trigger is a change, so the first question is "What changed?", and the first action is often a rollback.

| Role | Task |
|---|---|
| Incident commander | coordinates, decides, does *not* debug |
| Operations | makes changes, only these people |
| Communication | status to customers and management, at fixed intervals |
| Scribe | timeline |

In small teams one person has several roles, but commander and debugger should be separate.

## Post-mortems

**Blameless** does not mean without consequences. It means: "Why did this action appear right at that moment?" If a person could delete the database with one command, the *system* is missing protection.

Content: impact in numbers, timeline, contributing factors (rarely one cause), what helped, **few** actions with owner and date. Ask about detection, duration and prevention separately. Check completion, since ten unfinished actions mean you will meet the incident again.

## Engineering scenario

A team received 140 alerts per week, of which 4 needed action. A genuine outage was overlooked for 40 minutes. They deleted **all** cause-based pages, defined three user journeys with SLOs and burn-rate alerts, and moved the rest to dashboards. Result: 5 pages a week, each relevant, and detection in under 3 minutes.

## Interview questions

??? question "Which SLO would you set for a new service?"
    Measure first for some weeks. Ask what users notice and what dependencies can deliver. Start attainably, for example slightly below the current level, and tighten. An SLO higher than that of a hard dependency is a wish.

??? question "The error budget is used up, but an important feature is due. What do you do?"
    Follow the agreed policy; exceptions are decided by a named role and documented. Alternatives: behind a flag with 1% of users, off-peak, with a rollback plan. If exceptions become the norm, the SLO is wrong or the policy is.

??? question "How do you handle SLOs at low traffic?"
    With 100 requests a day, one error is 1%. Use longer windows, combine similar services, add synthetic probes, or count bad *minutes*. Burn-rate alerts with a minimum number of events.

## Exercises

1. Define an SLI and SLO for a nightly settlement job.
2. SLO 99.95% over 30 days, 2 billion requests. Calculate the budget and the error rate at which 14.4 is reached.

??? success "Solution to exercise 2"
    Budget: 1 million requests. Error rate: 14.4 × 0.05% = 0.72%.

## Summary

SLOs express how much unreliability is acceptable. Budgets steer speed, burn rates steer alerts. In an incident restore first. Post-mortems improve systems, not people.
