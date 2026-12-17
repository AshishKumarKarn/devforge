---
level: Intermediate
priority: critical
summary: MTBF, MTTF, MTTR, RTO, RPO, SLI, SLO and SLA, with the arithmetic that connects them.
objectives:
  - Define MTTF, MTBF, MTTR, MTTD and compute availability from them
  - Explain why reducing MTTR is often cheaper than increasing MTBF
  - Distinguish RTO from RPO, and SLI from SLO from SLA
prereqs: [hld/00-foundations/01-reliability/01-faults-and-failures.md]
related: [hld/12-observability/slo-incidents.md, hld/02-scalability-reliability/availability-dr.md, hld/00-foundations/01-reliability/03-redundancy-and-failover.md]
refs: [sre-slo, sre-risk, aws-dr, aws-wa-rel]
---
# Availability metrics: MTTR, RTO, RPO, SLI, SLO, SLA

## Why numbers

"Highly available" is not a requirement anyone can test. Reliability becomes engineering only when it is expressed in numbers: how often something fails, how quickly it recovers, how much data may be lost, and what users were promised.

## Time-based metrics

```mermaid
flowchart LR
    U1["up"] -- "fault occurs" --> D["detect: MTTD"] --> R["repair: rest of MTTR"] --> U2["up again"]
    U2 -- "time to next failure: MTTF" --> F2["next fault"]
```

| Metric | Meaning | How to improve |
|---|---|---|
| **MTTF**: mean time to failure | average operating time before a failure (for non-repaired or repaired items) | better components, fewer risky changes |
| **MTBF**: mean time between failures | for repairable systems, MTTF + MTTR | as above |
| **MTTD**: mean time to detect | how long a failure goes unnoticed | user-centric alerting, synthetic probes |
| **MTTR**: mean time to repair, recover or restore | from failure to service restored (includes detection, diagnosis and repair) | automation, rollback, runbooks, redundancy |

Availability follows directly:

```text
Availability = MTTF / (MTTF + MTTR)
```

**Example.** A service fails on average every 30 days (MTTF = 720 hours) and takes 2 hours to restore:
720 / 722 = **99.72%**. Two ways to reach 99.9%:

| Change | New value | Availability |
|---|---|---|
| Fail 3 times less often | MTTF = 2,160 h, MTTR = 2 h | 99.91% |
| Restore 3 times faster | MTTF = 720 h, MTTR = 40 min | 99.91% |

The two are mathematically equal, but **reducing MTTR is usually much cheaper**: automated rollback, failover and good alerting are within your control, while preventing every failure is not. That is why modern reliability practice focuses on fast detection and recovery.

!!! note "MTTR is ambiguous"
    The R is used for repair, recovery, restore and respond. In a design discussion, say which one you mean. For availability, the relevant one is **time until users are served again**, which may be long before the broken component is repaired (failover restores service; repairing the dead node happens later).

## RTO and RPO

These two describe disaster recovery, and are set per class of data:

```mermaid
flowchart LR
    B["last safe copy"] -- "RPO: data you may lose" --> X["disaster"] -- "RTO: time you may be down" --> S["service restored"]
```

| | **RPO**: recovery point objective | **RTO**: recovery time objective |
|---|---|---|
| Question | How much data, measured in time, may be lost? | How long may the service be unavailable? |
| Driven by | replication mode, backup frequency | standby readiness, automation, data size |
| RPO 0 / RTO near 0 needs | synchronous replication | hot standby or active-active with automatic failover |
| Hours are fine with | daily backups | restore from backup |

RTO is a **target**; MTTR is what you actually **measure**. If measured MTTR exceeds RTO, the design or the procedures do not meet the requirement.

## SLI, SLO, SLA

| | Definition | Example | Owner |
|---|---|---|---|
| **SLI** (service level indicator) | a measured ratio of good events to valid events | share of checkout requests answered successfully within 500 ms | engineering |
| **SLO** (service level objective) | a target for an SLI over a time window | 99.9% over 30 days | engineering with product |
| **SLA** (service level agreement) | a contract with consequences if missed | 99.5% per month, otherwise 10% service credit | business, legal |
| **Error budget** | 1 − SLO | 0.1%: about 43 minutes per 30 days | shared |

Rules of thumb:

- Measure SLIs **where the user is**: at the load balancer or in the client, not by CPU or host health.
- The SLA must be **looser** than the SLO, so you notice and react before you owe money.
- Your SLO cannot be higher than that of a **hard** dependency in series (see [availability arithmetic](../../02-scalability-reliability/availability-dr.md#availability-arithmetic)).

| SLO | Downtime per 30 days | Per year |
|---|---|---|
| 99% | 7.2 h | 3.65 days |
| 99.9% | 43.2 min | 8.8 h |
| 99.95% | 21.6 min | 4.4 h |
| 99.99% | 4.3 min | 53 min |
| 99.999% | 26 s | 5.3 min |

## Engineering scenario

A team had an SLA of 99.9% and believed they met it because their dashboards showed 99.95% host uptime. Customers disagreed. The hosts were up, but a dependency timed out for 2% of checkout requests during peak hours, which host metrics did not show. After switching to a request-based SLI measured at the load balancer, the real number was 99.6%. The team had been measuring the components, not the service.

## Common mistakes

- Equating availability with "servers are up".
- Setting one RPO for all data instead of classifying (payments versus analytics).
- Promising an SLA tighter than your SLO, or tighter than a dependency can provide.
- Improving MTBF with expensive hardware while MTTR is hours because recovery is manual.

## Interview questions

??? question "What is the difference between RTO and RPO?"
    RPO is how much data you may lose, measured backwards from the disaster; RTO is how long you may be down, measured forwards. RPO drives replication and backup frequency; RTO drives standby readiness and automation. **Follow-up:** "How do you get RPO zero?" Synchronous replication to another failure domain, which costs write latency.

??? question "Is it better to increase MTBF or decrease MTTR?"
    Both improve availability equally in the formula, but MTTR is usually cheaper and more controllable: automation, rollback and failover. Rare failures also give little practice, so a fast and frequently exercised recovery path is more reliable than an attempt to prevent everything.

??? question "Explain SLI, SLO and SLA with one example."
    SLI: percentage of searches returning in under 300 ms without error. SLO: 99.9% of them over 30 days. SLA: if below 99.5% in a month, customers get a credit. The error budget, 0.1%, decides whether the team ships features or works on reliability.

## Exercises

1. Your service fails twice per month and each incident lasts 45 minutes. Compute availability. What MTTR would give 99.95%?
2. Write SLIs for a batch job that must finish nightly, and for a storage service.

??? success "Solution to exercise 1"
    Downtime 90 minutes in about 43,200 minutes: 99.79%. For 99.95%, total downtime must be at most 21.6 minutes, so each of the two incidents must be resolved within about 11 minutes.

## Summary

Availability = MTTF / (MTTF + MTTR), and MTTR is the cheaper lever. RPO bounds data loss, RTO bounds downtime. SLIs measure, SLOs target, SLAs promise. Measure at the user.
