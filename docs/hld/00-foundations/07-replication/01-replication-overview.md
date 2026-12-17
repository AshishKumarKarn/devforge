---
level: Senior
priority: critical
summary: Why replicate, pros and cons, synchronous versus asynchronous, and single-leader, multi-leader and leaderless topologies.
objectives:
  - List the benefits and costs of replication
  - Compare synchronous, semi-synchronous and asynchronous replication
  - Compare single-leader, multi-leader and leaderless replication and pick one for a workload
related: [hld/06-databases/replication-sharding.md, hld/00-foundations/01-reliability/03-redundancy-and-failover.md, hld/00-foundations/05-distributed-fundamentals/01-cap-and-pacelc.md]
refs: [ddia, pg-standby, mysql-repl, dynamo]
---
# Replication: why, how, and which topology

## Why replicate

| Goal | How replication helps |
|---|---|
| **High availability** | if one node fails, another copy can serve |
| **Durability** | data survives the loss of a disk or a machine |
| **Read scaling** | many replicas serve reads in parallel |
| **Latency** | a replica in each region serves local users |
| **Disconnected operation** | a device or data centre keeps working while cut off |

## Pros and cons

| Pros | Cons |
|---|---|
| survives machine, disk and (with geography) zone or region failures | every write must be sent to every replica: more network and storage |
| read throughput scales with replicas | **consistency problems**: replicas may be behind (lag) or disagree (conflicts) |
| lower latency for distant users | **failover is hard**: detection, promotion, split brain, lost writes |
| maintenance without downtime (upgrade replicas one by one) | synchronous replication slows writes and can block them |
| replicas for backups, analytics, testing | more operational complexity: monitoring lag, rebuilding replicas |
| | replicates mistakes too: a `DELETE` without `WHERE` is copied everywhere, so backups are still required |

## Synchronous versus asynchronous

```mermaid
sequenceDiagram
    participant C as Client
    participant L as Leader
    participant F1 as Follower 1 (sync)
    participant F2 as Follower 2 (async)
    C->>L: write
    L->>F1: replicate
    L->>F2: replicate
    F1-->>L: ack
    L-->>C: OK (after F1 ack)
    F2-->>L: ack (later, nobody waits)
```

| Mode | The leader acknowledges after | Durability on leader loss | Write latency | Availability of writes |
|---|---|---|---|---|
| **Synchronous** (all followers) | every follower has the write | no loss | slowest replica decides | any follower down blocks writes |
| **Semi-synchronous** (one or a quorum) | at least one (or k) follower(s) have it | no loss if that follower survives | one extra round trip | survives some follower failures |
| **Asynchronous** | the leader alone has it | **recent writes lost** if the leader dies | fastest | best |

Fully synchronous replication to all followers is rarely used: any single slow follower stalls every write. PostgreSQL's `synchronous_standby_names` with `ANY 1 (...)`, MySQL semi-sync, and quorum-based systems (Raft acknowledges after a majority) are the common middle ground.

## The three topologies

```mermaid
flowchart TB
    subgraph single["Single-leader"]
        C1["clients"] -->|"writes"| L1["leader"]
        L1 --> F11["follower"] & F12["follower"]
        C1 -.->|"reads"| F11
    end
    subgraph multi["Multi-leader"]
        LA["leader, region A"] <-->|"async, conflicts possible"| LB["leader, region B"]
    end
    subgraph leaderless["Leaderless"]
        C3["client"] -->|"write to n replicas, wait for w"| R1["replica"] & R2["replica"] & R3["replica"]
    end
```

| | Single-leader | Multi-leader | Leaderless |
|---|---|---|---|
| Who accepts writes | one leader per partition | several leaders (often one per region or device) | any replica; the client or a coordinator writes to several |
| Write conflicts | none (the leader orders writes) | **yes**, must be resolved | **yes**, resolved by versions, LWW or CRDTs |
| Write latency for remote users | high: go to the leader's region | low: write locally | low with local quorums |
| Leader failure | failover needed | other leaders continue | no failover concept; quorums tolerate failed nodes |
| Consistency | can offer linearizable reads (from the leader) | eventual, conflict-prone | eventual; tunable with quorums, still not linearizable by default |
| Examples | PostgreSQL, MySQL, MongoDB replica sets, Kafka partitions, Raft-based stores | multi-region active-active setups, CouchDB, collaborative editing, offline-first apps | Dynamo, Cassandra, Riak, ScyllaDB |
| Choose when | most OLTP workloads | writes must be local in several regions, or offline clients | very high availability for writes, tolerance of node failure without failover |

Details: [replication logs](02-replication-logs.md), [lag](03-replication-lag.md), [failover](04-leader-failover.md), [leaderless and partial writes](05-leaderless-quorums-and-partial-writes.md), [multi-leader conflicts](06-multi-leader-and-conflicts.md).

## Adding a new follower

You cannot simply copy the data files while writes continue. The standard procedure:

1. Take a **consistent snapshot** of the leader at a known position in its log (an LSN, binlog coordinates, a GTID set).
2. Copy the snapshot to the new follower.
3. The follower requests **all changes since that position** and applies them.
4. When it has caught up, it streams changes continuously.

## Engineering scenario

A SaaS company replicated its PostgreSQL primary asynchronously to two replicas and served dashboards from them. A bulk import made the replicas fall 6 minutes behind; customers who had just uploaded data saw empty dashboards and uploaded again, creating duplicates. The team kept asynchronous replication for scale but routed each user's reads to the primary for 10 minutes after they wrote (read-your-writes), and added a lag alert at 30 s.

## Common mistakes

- Treating replicas as backups.
- Fully synchronous replication to every follower, then wondering why writes stall.
- Multi-leader "for availability" without a conflict strategy.
- Ignoring that replicas need the same capacity as the leader if they are to replace it.

## Interview questions

??? question "Compare single-leader, multi-leader and leaderless replication."
    Single-leader: one node orders all writes; simple and consistent, but remote writes are slow and failover is needed. Multi-leader: local writes in several places; conflicts must be resolved. Leaderless: clients write to and read from quorums of replicas; no failover, high availability, eventual consistency and conflicts handled with versions. **Follow-up:** "Which for a bank's core ledger?" Single-leader (or consensus) per account partition, with synchronous replication across zones.

??? question "What are the pros and cons of replication?"
    Pros: availability, durability, read scaling, lower latency. Cons: write overhead, replication lag and inconsistency, conflicts in multi-writer setups, complex failover, and mistakes are replicated too.

??? question "Synchronous or asynchronous replication?"
    Synchronous gives zero data loss on leader failure but adds latency and can block writes; asynchronous is fast but may lose recent writes. Usually: one synchronous follower or a majority quorum, the rest asynchronous.

## Exercises

1. Draw the replication topology of a database you use, with each link marked synchronous or asynchronous.
2. For a global chat application, choose a topology for messages, user profiles and presence, and justify each.

## Summary

Replication buys availability, durability, read scale and locality at the price of lag, conflicts and failover complexity. Synchronous replication trades latency for zero loss. Single-leader is simplest; multi-leader and leaderless accept conflicts for local writes and failover-free availability.
