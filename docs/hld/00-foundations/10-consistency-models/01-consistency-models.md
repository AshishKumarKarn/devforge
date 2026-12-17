---
level: Senior
priority: critical
summary: Strong versus eventual consistency, linearizability in detail, sequential consistency, and the hierarchy of models.
objectives:
  - Define linearizability and recognise violations in a history
  - Distinguish linearizability from serializability
  - Place the main consistency models on the spectrum and explain the cost of each
related: [hld/07-distributed-systems/consistency-models.md, hld/00-foundations/05-distributed-fundamentals/01-cap-and-pacelc.md, hld/00-foundations/03-data-guarantees/01-acid-and-base.md]
refs: [jepsen, cosmos-consistency, ddia, spanner]
---
# Consistency models: from strong to eventual

## Strong versus eventual consistency

| | Strong consistency | Eventual consistency |
|---|---|---|
| Promise | the system behaves as if there were a single copy; reads see the latest completed write | if writes stop, all replicas eventually return the same value |
| What a read may return | the latest value | any value written at some point, possibly stale, possibly going backwards |
| Cost | coordination on every write (and on some reads): latency, lower availability during partitions | none at write time |
| Programming | simple | must handle stale reads, reordering and conflicts |

"Strong consistency" usually means **linearizability**. Between the two extremes are many useful models.

```mermaid
flowchart TB
    L["Linearizability (strict, real-time order)"] --> S["Sequential consistency (one order, per-process order)"]
    S --> C["Causal consistency (causes before effects)"]
    C --> SG["Session guarantees: read your writes, monotonic reads, monotonic writes, writes follow reads"]
    C --> CP["Consistent prefix"]
    SG --> E["Eventual consistency"]
    CP --> E
    BS["Bounded staleness: at most K versions or T seconds behind"] -.-> L
    BS -.-> E
```

## Linearizability

**Definition**: every operation appears to take effect **atomically at a single instant** between its start and its completion, and the order of those instants respects **real time**: if operation A completed before operation B started, B must see the effects of A.

In practice: once any client has seen a new value, every later read by **any** client must also see it (or a newer one). There is a single, up-to-date copy as far as anyone can tell.

```mermaid
sequenceDiagram
    participant W as Writer
    participant S as Store
    participant R1 as Reader 1
    participant R2 as Reader 2
    W->>S: write x = 1 (starts)
    R1->>S: read x
    S-->>R1: 1 (the write has taken effect)
    R2->>S: read x (starts after R1 finished)
    S-->>R2: 0, violates linearizability
    S-->>W: write done
```

Reader 2 started after Reader 1 had already seen 1, so it must not see the older 0, even though the write had not yet returned to the writer.

**Uses**: leader election and locks (exactly one winner), uniqueness constraints (one user per username), bank balances and stock where two decisions must not be based on different values, and cross-channel timing (an image is uploaded, then a message tells a worker to process it: the worker must see the image).

**How to get it**: single-leader replication with reads from the leader (and the leader confirming it is still leader), consensus (Raft or Paxos for writes and reads), or synchronised clocks with uncertainty waits (Spanner). Leaderless quorums and multi-leader replication do **not** provide it in general.

**Cost**: every linearizable operation coordinates with a majority or the leader; across regions that is a cross-region round trip, and during partitions the minority side cannot serve (CAP).

### Which replication methods can be linearizable?

| Replication | Linearizable? | Why |
|---|---|---|
| Single-leader, reads from the leader | potentially | only if the leader really is the leader (fenced) and reads are not served from snapshots or asynchronous followers |
| Consensus (Raft, Paxos, ZAB) | yes | designed for it; used for locks and leader election (etcd, ZooKeeper) |
| Multi-leader | no | concurrent writes on different leaders, resolved later |
| Leaderless with quorums | usually not | last-write-wins with clock skew, sloppy quorums and partial writes break it; even strict quorums can return an older value after a newer one unless reads perform synchronous read repair |

**It is slow even without faults.** Attiya and Welch proved that the response time of linearizable reads and writes is at least proportional to the uncertainty of network delay. Systems that drop linearizability do so mainly for **performance**, not only for availability during partitions.

## Linearizability is not serializability

| | Linearizability | Serializability |
|---|---|---|
| About | single operations on single objects (registers, keys) | transactions over many objects |
| Guarantees | recency in real time | the result equals *some* serial order of transactions |
| Real time | required | not required (a serial order may put a later transaction first) |
| Both together | **strict serializability**: serializable and respects real time (Spanner's external consistency) | |

## Sequential consistency

All operations appear in **one total order** that is the same for every client and respects each client's own program order, but **not** necessarily real time. A read may return a stale value as long as everyone agrees on the order. It is cheaper than linearizability and is the model offered by some memory systems; in Java, data-race-free programs behave with sequential consistency under the Java memory model.

## Eventual consistency

The weakest useful model: convergence, without saying when or what you see meanwhile. It is what you get from asynchronous replication with no extra guarantees. Because it allows almost every anomaly, real systems usually add [session guarantees](02-session-guarantees.md) or [causal consistency](03-causal-and-bounded-staleness.md) on top.

## A product example: Azure Cosmos DB

Cosmos DB documents five consistency levels, from strongest to weakest: **strong, bounded staleness, session, consistent prefix, eventual**. Choosing per account or per request makes the trade-off explicit: stronger levels cost more latency and lower availability across regions; weaker levels are cheaper.

## Engineering scenario

A username service checked "is this name free?" by reading a replica, then inserted the name on the leader with no unique constraint. Two users in different regions registered the same name within the same second. Both reads saw "free". The fix used a linearizable operation for the claim itself: a conditional insert on a unique key (or a consensus-backed compare-and-set), while profile display kept using eventually consistent replicas.

## Common mistakes

- Calling quorum reads and writes "strongly consistent".
- Confusing linearizability with serializability.
- Paying for linearizability everywhere when only a few operations need it.
- Using an eventually consistent read to make a decision that a later write depends on.

## Interview questions

??? question "What is linearizability?"
    Each operation appears to happen atomically at one point between its start and end, consistent with real time; once any read has returned a value, all later reads return it or something newer. It makes a replicated system look like one copy. **Follow-up:** "How do you implement it?" A single leader confirmed via consensus for reads and writes, or consensus on every operation.

??? question "How does linearizability differ from serializability?"
    Linearizability is about single objects and real-time recency; serializability is about transactions being equivalent to some serial order, not necessarily the real-time one. Strict serializability combines both.

??? question "Strong or eventual consistency: how do you decide?"
    By the cost of an anomaly: if a stale read can cause double booking, overspending or a security hole, use a strong operation for that decision. Otherwise, use eventual consistency with session guarantees for performance and availability.

## Exercises

1. Draw a history with two writers and two readers that is sequentially consistent but not linearizable.
2. List the operations in a ticket-booking system that need linearizability.

## Summary

Linearizability makes a replicated store behave as one copy in real time: needed for locks, uniqueness and decisions, at the cost of coordination. Sequential consistency drops real time; eventual consistency only promises convergence. Most systems mix: strong for a few critical operations, weaker for everything else.
