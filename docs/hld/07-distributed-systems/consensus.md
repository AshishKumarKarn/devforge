---
level: Staff
priority: critical
objectives:
  - Explain why consensus needs a majority
  - Walk through Raft's election and replication
  - Prevent split brain with leases, epochs and fencing tokens
prereqs: [hld/07-distributed-systems/consistency-models.md]
related: [hld/07-distributed-systems/clocks.md, hld/08-messaging/kafka.md, hld/05-caching/redis.md]
refs: [raft, raftsite, sre-consensus, fencing, redis-lock]
---
# Consensus, leader election and fencing

## Why consensus

Some decisions must be made **once**, and all must agree: who is leader? Who owns this lock? In which order do these writes apply? Deciding by "who has the latest timestamp" or "whoever I can reach" ends in two leaders.

Consensus guarantees: *agreement* (no two nodes decide differently), *validity* (the value was proposed) and, when enough nodes can communicate, *termination*. The FLP result shows that in a fully asynchronous system no deterministic algorithm can guarantee all of this with even one crash. Practical protocols are always **safe** and only make **progress** while the network behaves reasonably.

## Why a majority

Two majorities of the same set always share at least one member. This member remembers the earlier decision, so two contradictory decisions are impossible.

| Nodes | Majority | Tolerated failures |
|---|---|---|
| 3 | 2 | 1 |
| 4 | 3 | **1**, no gain over 3 |
| 5 | 3 | 2 |
| 7 | 4 | 3, but slower |

Two data centres do not suffice: if the one with the majority fails, the other cannot continue. You need a third location, even if only as a witness.

## Raft

```mermaid
stateDiagram-v2
    [*] --> Follower
    Follower --> Candidate: no heartbeat within random timeout
    Candidate --> Leader: votes from a majority
    Candidate --> Follower: sees leader or higher term
    Candidate --> Candidate: split vote, new term
    Leader --> Follower: sees higher term
```

**Term**: a number increasing with each election, a logical clock. Messages with an older term are rejected, which automatically disempowers an old leader.

**Replication**

```mermaid
sequenceDiagram
    participant C as Client
    participant L as Leader, term 4
    participant A as Follower A
    participant B as Follower B, slow
    C->>L: set x = 5
    L->>L: append to log, not committed
    L->>A: AppendEntries
    L->>B: AppendEntries
    A-->>L: ok
    Note over L: majority of 3 reached, committed
    L-->>C: ok
    L->>A: next message carries commit index
    L->>B: repeats until B has caught up
```

Safety rests on two rules: a node votes at most once per term, and only for candidates whose log is *at least as up to date* as its own. So every elected leader has all committed entries.

Random timeouts (e.g. 150 to 300 ms) prevent permanent split votes. The failover gap is therefore election timeout plus one round trip.

**Reading.** A leader that has been cut off does not know it. If it answers from memory, the result may be stale. So for linearizable reads it must confirm its leadership by a heartbeat round (*ReadIndex*), or hold a lease that relies on bounded clock drift.

**Cost.** Every write needs a majority round trip and an fsync. Consensus groups are for *small, important* data: configuration, membership, leader choice. Larger systems use many groups, one per partition (CockroachDB, Spanner with Paxos, Kafka's KRaft for metadata).

## Do not write your own

Use etcd, ZooKeeper or Consul, or the election built into your platform. Writing consensus yourself is possible in principle; writing it correctly took experts years.

## Split brain

Two nodes both believe they are leader. Causes: partition, or a **pause** (GC, virtual machine migration) during which the lease expired. Protection in depth:

1. majority for election
2. leases with expiry
3. **fencing**: the resource rejects the old one

## Distributed locks and fencing

```mermaid
sequenceDiagram
    participant A as Client A
    participant L as Lock service
    participant B as Client B
    participant S as Storage
    A->>L: acquire
    L-->>A: granted, token 33
    Note over A: GC pause of 15 s, lease expires
    B->>L: acquire
    L-->>B: granted, token 34
    B->>S: write, token 34
    S-->>B: ok, remembers 34
    A->>S: write, token 33
    S-->>A: rejected, 33 is less than 34
```

A lock with expiry **cannot** guarantee that only one holder is active, because the holder may not notice that it expired. The protection must be at the resource: it accepts only tokens that are not older than the newest one seen. In SQL:

```sql
UPDATE jobs SET state = 'DONE', fence = 34
WHERE id = 7 AND fence <= 34;          -- zero rows: a newer holder exists
```

Ask yourself: what is the lock for? **Efficiency** (avoid double work): Redis is good enough. **Correctness**: fencing, or let the database enforce the invariant, and you may not need a lock at all.

## Failure detection

No detector is at once complete and accurate. A fixed timeout is a compromise between speed and false alarms. *Phi accrual* detectors output a degree of suspicion based on the usual variation of heartbeats. **Gossip** (e.g. SWIM) spreads membership among thousands of nodes at constant load per node.

## Engineering scenario

Two schedulers ran the monthly billing. The leader lease was 10 s in Redis. A full GC of 14 s stopped the first, the second took over, the first woke up and continued. 3,100 customers were charged twice. The solution had three layers: idempotency key `customer + month` with a unique constraint at the payment table (this alone would have sufficed), fencing token with each batch, and a leader that checks its remaining lease before each step.

## Interview questions

??? question "Why do clusters have odd sizes?"
    Four nodes tolerate as many failures as three, but need one more confirmation and have one more node that can fail. Even numbers also permit a 2:2 split in which nobody can act.

??? question "Is ZooKeeper's ephemeral node a safe lock?"
    It disappears when the session ends, and the holder may be paused and not know. Use the `zxid` or the version number as a fencing token and check it at the resource.

??? question "2PC and Raft: what is the difference?"
    2PC asks *different* participants whether all can commit; **every one** must agree, and one failure blocks. Raft replicates the *same* decision to identical copies; a **majority** suffices, and it survives failures. They are combined: Spanner runs 2PC between groups, each replicated by Paxos.

## Exercises

1. Five nodes, partition 3:2, old leader in the minority. What happens to writes on each side, and after healing?
2. Add fencing to a scheduler in your environment. Which store can check the token?

## Summary

Majorities overlap, therefore decisions are unique. Raft: terms, one vote, up-to-date logs. Locks expire, pauses happen, so the resource must check the token. Prefer constraints to locks.
