---
level: Senior
priority: critical
summary: Fault tolerance versus resiliency, idle, warm and hot standby, load distribution, and how failover works.
objectives:
  - Explain fault tolerance, high availability and resiliency precisely
  - Compare idle (cold), warm and hot standby with active-active load distribution
  - Walk through a failover and size capacity so the survivors can take the load
prereqs: [hld/00-foundations/01-reliability/02-availability-metrics.md]
related: [hld/00-foundations/07-replication/04-leader-failover.md, hld/00-foundations/07-replication/01-replication-overview.md, hld/02-scalability-reliability/availability-dr.md]
refs: [pg-standby, aws-dr, aws-wa-rel, sre-lbdc]
---
# Redundancy, standby strategies and failover

## Fault tolerance, high availability, resiliency

| Property | Meaning | Typical mechanism |
|---|---|---|
| **Redundancy** | more than one instance of a component | replicas, spare nodes, multiple zones |
| **Fault tolerance** | continues *without interruption* when a component fails | active replicas with quorum, RAID |
| **High availability** | interruptions are *short*: failure is noticed and service is restored quickly | standby plus automatic failover |
| **Resiliency** | absorbs disturbance, possibly in degraded form, and *recovers by itself* | timeouts, breakers, fallbacks, self-healing |

Redundancy is the raw material. Fault tolerance and high availability are what you build from it. Resiliency is broader: it also covers overload, dependency failures and recovery afterwards, not only dead components.

## Replication, briefly

Redundancy for **stateless** components is easy: run several and route around dead ones. For **stateful** components, the spare is only useful if it has the data, which means **replication**: copying every change from the active node to the spares. How fresh the spare's copy is determines both RPO and how quickly it can take over. Full details are in the [Replication group](../07-replication/index.md).

## Standby strategies

```mermaid
flowchart TB
    subgraph cold["Idle / cold standby"]
        P1["primary serves"] -.->|"periodic backup"| S1["spare: off or empty"]
    end
    subgraph warm["Warm standby"]
        P2["primary serves"] -->|"continuous async replication"| S2["standby: running, catching up, no traffic"]
    end
    subgraph hot["Hot standby"]
        P3["primary serves"] -->|"continuous, often synchronous replication"| S3["standby: current, ready, may serve reads"]
    end
    subgraph aa["Load distribution / active-active"]
        L["load balancer"] --> A1["node 1 serves"]
        L --> A2["node 2 serves"]
        L --> A3["node 3 serves"]
    end
```

| Strategy | Spare's state | Failover time (RTO) | Data loss (RPO) | Cost | Hidden risk |
|---|---|---|---|---|---|
| **Idle (cold) standby** | not running, or running without data | hours: provision, restore backup, replay logs | since the last backup | lowest | restore never tested; takes longer than planned |
| **Warm standby** | running, receives replication continuously, no traffic | minutes: promote, redirect | seconds of asynchronous lag | medium | lag at the moment of failure; promotion untested |
| **Hot standby** | running, up to date, ready to take over at once; may serve read-only queries | seconds, automatic | zero with synchronous replication | high | synchronous replication slows every write |
| **Active-active (load distribution)** | every node serves part of the load | near zero; load shifts | depends on data replication | highest | needs headroom; write conflicts if data is writable everywhere |

!!! info "Terminology differs by product"
    PostgreSQL calls a log-shipping standby that waits for promotion a *warm standby*, and a standby that also answers read-only queries a *hot standby*. Others use "hot" for "synchronously replicated and ready for automatic failover". State the properties (data freshness, readiness, whether it serves traffic) rather than relying on the word.

**N+1, N+2.** With idle or warm standby, you pay for spare capacity that does nothing until a failure. With load distribution, every node earns its keep, but you must keep **headroom** so that the survivors can carry the load:

```text
With N nodes that must survive the loss of k nodes,
each node may run at most (N − k) / N of its capacity in normal operation.

N = 3, k = 1:  at most 66% each      N = 10, k = 1: at most 90% each
```

Load distribution across many small nodes is therefore *cheaper* than one active plus one idle node, which wastes 50%.

## Failover step by step

```mermaid
sequenceDiagram
    participant M as Monitor or peers
    participant P as Primary
    participant S as Standby
    participant C as Clients
    M->>P: heartbeat
    Note over P: crashes
    M->>P: heartbeat, timeout
    M->>M: declare failed after N missed beats
    M->>P: fence: revoke lease, power off or block
    M->>S: promote, new epoch
    S->>S: replay remaining log, accept writes
    M->>C: update DNS, virtual IP or service registry
    C->>S: traffic resumes
```

1. **Detect.** Missed heartbeats over a timeout. Too short: false failovers on a network blip. Too long: users wait.
2. **Decide.** Ideally by a quorum, so that a monitor cut off from the primary does not trigger a needless failover.
3. **Fence the old primary.** It may be alive but unreachable. If it keeps accepting writes, you get **split brain**. Revoke its lease, block it at the network or storage layer, or power it off ("shoot the other node in the head", STONITH).
4. **Promote** the most up-to-date standby, with a new epoch number so that messages from the old primary are rejected.
5. **Redirect** clients: virtual IP, DNS with a short TTL, a service registry, or clients that discover the leader themselves.
6. **Repair** and re-add the old node as a standby, after reconciling any writes it took that the new primary never received.

**Failback** (returning to the original primary) is a second failover with the same risks. Many teams simply keep the new primary.

## Engineering scenario

A company ran a primary database with a warm standby in another zone and had "tested failover" once, years earlier. When the primary's zone failed, promotion worked, but the application's connection strings used a hard-coded IP, the standby was sized at half the CPU "because it's only a spare", and replication had been 40 minutes behind for weeks because nobody alerted on lag. RTO was 3 hours and RPO 40 minutes against targets of 15 minutes and 1 minute. The lessons: alert on lag, size spares like the primary, use a stable endpoint, and rehearse failover regularly.

## Common mistakes

- An untested standby. Failover must be exercised, ideally on a schedule.
- No fencing, which leads to split brain and two diverging copies of the data.
- Active-active at 80% utilisation: the first failure overloads the survivors (see [cascading failures](04-cascading-failures.md)).
- Automatic failover with a very short timeout, which flaps on transient network problems.

## Interview questions

??? question "Compare cold, warm and hot standby."
    Cold: spare not running or without data; restore from backup; hours of RTO, RPO up to the last backup; cheapest. Warm: running and replicating asynchronously, not serving; minutes of RTO, seconds of RPO. Hot: up to date, often synchronous, ready for automatic failover in seconds, sometimes serving reads; most expensive and slows writes if synchronous. **Follow-up:** "Which would you pick for a payments database?" Hot standby with synchronous replication to another zone, plus point-in-time backups.

??? question "What is split brain, and how do you prevent it?"
    Two nodes both believe they are the primary and both accept writes, so the data diverges. Prevent it with a quorum-based decision, leases that expire before a new leader is chosen, epoch numbers, and fencing the old primary at the resource it writes to.

??? question "You run 4 active nodes at 70% CPU. Is that safe?"
    If one fails, the remaining three must carry 4 × 70% = 280% of one node, or about 93% each. That is too close to saturation: latency climbs steeply and the survivors may fail in turn. With four nodes, (N − 1)/N = 75% is the absolute ceiling for surviving one loss; a practical target is 50 to 60%, or add nodes.

## Exercises

1. For a service you own, write down which standby strategy each stateful component uses, its measured lag and when failover was last tested.
2. You need to survive the loss of one of three zones with 30,000 requests per second. Each node handles 2,000 at 60% target utilisation. How many nodes per zone?

??? success "Solution to exercise 2"
    After losing a zone, two zones must handle 30,000 requests per second, so 15,000 each. At 60% of 2,000 = 1,200 per node, that is 12.5, so 13 nodes per zone (39 in total).

## Summary

Redundancy enables fault tolerance; standby freshness sets RPO, readiness sets RTO. Cold, warm and hot standby trade cost for recovery time; active-active uses all capacity but needs headroom. Failover = detect, decide, fence, promote, redirect, and it must be rehearsed.
