---
level: Senior
priority: critical
objectives:
  - Calculate availability of serial and redundant systems
  - Distinguish availability, reliability, fault tolerance and resilience
  - Choose a disaster recovery strategy from RTO and RPO
prereqs: [hld/02-scalability-reliability/index.md]
related: [hld/11-reliability-patterns/index.md, hld/12-observability/slo-incidents.md, hld/06-databases/replication-sharding.md, hld/00-foundations/20-operating-at-scale/02-disaster-recovery-and-backups.md]
refs: [aws-dr, sre-risk, sre-cascading, aws-cell]
---
# Availability and disaster recovery

## Vocabulary

| Term | Meaning | Example of the difference |
|---|---|---|
| **Availability** | share of requests (or time) served successfully | restarting every minute in 1 ms: highly available, unreliable |
| **Reliability** | probability of correct work over a period | a system that answers quickly but wrongly is available, not reliable |
| **Durability** | stored data remains | data can be durable while the service is down |
| **Fault tolerance** | continues without visible effect when a part fails | RAID, quorum |
| **Resilience** | absorbs disturbance and recovers, perhaps in reduced form | shows bestsellers when recommendations fail |

## Availability arithmetic

**In series**, all must work: multiply. Five dependencies at 99.9% each give 0.999^5 = **99.5%**, more than 3.6 hours of downtime per month.

**Redundant**, one is enough: `1 - (1 - a)^n`. Two instances at 99% give 99.99%, **if failures are independent**. They rarely are: same deployment, same configuration, same zone, same bug.

```mermaid
flowchart LR
    subgraph serial["In series: 99.8%"]
        A["API 99.9"] --> B["DB 99.9"]
    end
    subgraph parallel["Redundant: 99.9999% in theory"]
        L["entry"] --> C["copy 1: 99.9"]
        L --> D["copy 2: 99.9"]
    end
```

Two design rules follow. First, **turn hard dependencies into soft ones**: a service that can live without recommendations does not inherit their failures. Second, correlated failure dominates, so diversify zones, stagger deployments, and separate configuration changes from each other.

| Availability | Downtime per 30 days | Requires, roughly |
|---|---|---|
| 99% | 7.2 h | one instance and a pager |
| 99.9% | 43 min | redundancy, automated deployment and rollback |
| 99.99% | 4.3 min | several zones, automatic failover; no human reacts that quickly |
| 99.999% | 26 s | several regions active, extreme change discipline |

## Redundancy patterns

| Pattern | Normal operation | Failover | Cost |
|---|---|---|---|
| Active-passive, cold | standby off | minutes to hours | low |
| Active-passive, warm/hot | standby replicates | seconds to minutes | medium |
| Active-active | all serve | capacity is redistributed | high; write conflicts must be solved |

**An untested standby is a hope, not a standby.** Active-active has the great advantage that the second side demonstrably works.

### Failover is the dangerous part

Detection needs a compromise: too quick, and a network hiccup triggers failover; too slow, and users suffer. The old primary may still be alive, hence *split brain*. Fence it off before promoting a new one, with epochs or fencing tokens. See [Consensus](../07-distributed-systems/consensus.md).

## Disaster recovery

- **RPO** (recovery point objective): how much data, measured in time, may be lost?
- **RTO** (recovery time objective): how long may recovery take?

```mermaid
flowchart LR
    B["last recoverable state"] -- "RPO: lost data" --> D["disaster"]
    D -- "RTO: outage" --> R["service restored"]
```

| Strategy | RPO | RTO | Running in the second region |
|---|---|---|---|
| Backup and restore | hours | hours to a day | only backups |
| Pilot light | minutes | tens of minutes | data replicated, services off |
| Warm standby | seconds to minutes | minutes | complete but small |
| Multi-site active-active | about 0 | about 0 | complete |

RPO 0 needs **synchronous** replication; between distant regions, each write pays the round trip. So classify data: payments may need it, page views do not.

!!! danger "Replication is not backup"
    Replication copies `DELETE FROM orders` within milliseconds. You need point-in-time recovery, copies in a separate account, immutability against ransomware, and **regular restore tests**. The only backup that counts is one you have restored.

## Static stability

A system is *statically stable* if it continues working when its control plane fails. Example: run enough instances in three zones that losing one needs **no** scaling action, because the scaling API may be impaired in exactly that event. Reacting to failure is weaker than having prepared for it.

## Engineering scenario: the failover that lost orders

An asynchronous replica was 8 seconds behind when the primary died. Promotion took 40 seconds, and 1,900 confirmed orders were missing. Worse, sequence-generated IDs were issued *again*. Measures: semi-synchronous replication for the orders database (at least one replica confirms), alerting on replication lag, promoting only the most advanced replica, and reconciliation from the event log.

## Interview questions

??? question "How do you reach 99.99% with dependencies of 99.9%?"
    Not with hard serial dependencies. Make them soft (caches, defaults, queues), duplicate them, or make calls asynchronous. Retries help with independent short failures. Then measure from the *user's* point of view.

??? question "RTO 15 minutes, RPO 1 minute, limited budget. What do you propose?"
    Warm standby or pilot light: asynchronous cross-region replication with lag typically in seconds and an alert at 30 seconds, infrastructure as code, minimal capacity running, documented and rehearsed switch by DNS or global load balancer with low TTL. Practise quarterly. Backup and restore would miss the RTO.

??? question "Why is active-active for writes difficult?"
    Two regions can change the same record at the same time. Either you accept conflicts and resolve them (last write wins loses data; CRDTs fit some types), or each record has a home region that owns writes, or you pay for synchronous consensus. Home region is the most common practical answer.

## Exercises

1. Calculate the availability of a request path in your system with hard dependencies only. Which one would you soften first?
2. Write a one-page restore test for your most important database. When did it last happen?

## Summary

Serial multiplies, redundancy helps only against independent failures. Failover needs detection, fencing and practice. RPO and RTO choose the strategy, per class of data. Test restores.
