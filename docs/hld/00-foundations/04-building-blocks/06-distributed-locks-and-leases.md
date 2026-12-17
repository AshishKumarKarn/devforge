---
level: Staff
priority: critical
summary: Leases versus locks, implementations with Redis, ZooKeeper and etcd, why expiry alone is unsafe, and fencing tokens.
objectives:
  - Distinguish locks for efficiency from locks for correctness
  - Implement leases with Redis, ZooKeeper or etcd and know their guarantees
  - Use fencing tokens so a paused former lock holder cannot corrupt data
related: [hld/00-foundations/08-consensus/01-leader-election-and-split-brain.md, hld/00-foundations/05-distributed-fundamentals/04-partial-failures-and-system-models.md, hld/00-foundations/04-building-blocks/10-distributed-job-scheduling.md]
refs: [fencing, redis-lock, redis-set, chubby, zk-recipes, etcd-api, ddia]
---
# Distributed locks and leases

## Two very different purposes

Before choosing an implementation, decide **why** you need the lock. Martin Kleppmann's analysis, also in DDIA, makes the distinction:

| Purpose | Example | If two holders occur |
|---|---|---|
| **Efficiency** | avoid two workers recomputing the same report or sending the same digest twice | some wasted work or a duplicate email: tolerable |
| **Correctness** | only one writer may modify a file, account or leader-owned resource | data corruption: not tolerable |

For efficiency, a simple single-node Redis lock is fine. For correctness, you need a **consensus-backed** lock service **and** fencing, because no lock with timeouts can prevent two holders by itself.

## Leases

A distributed lock must expire, or a crashed holder blocks everyone forever. A lock with an expiry is a **lease**: "you hold this until time T unless you renew it".

```mermaid
sequenceDiagram
    participant A as Worker A
    participant L as Lock service
    participant B as Worker B
    A->>L: acquire job-42, lease 10 s
    L-->>A: granted
    loop every 3 s
        A->>L: renew
    end
    Note over A: crashes, stops renewing
    L->>L: lease expires after 10 s
    B->>L: acquire job-42
    L-->>B: granted
```

The problem is the other case: A did **not** crash but was **paused** (GC, VM migration) or partitioned past its lease. A still believes it holds the lock when B gets it, as shown on the [partial failures page](../05-distributed-fundamentals/04-partial-failures-and-system-models.md#process-pauses).

## Fencing tokens

The lock service returns a **monotonically increasing token** with each grant. Every write to the protected resource carries the token, and the **resource rejects any token older than the newest it has seen**.

```mermaid
sequenceDiagram
    participant A as Worker A
    participant L as Lock service
    participant B as Worker B
    participant S as Storage
    A->>L: acquire
    L-->>A: granted, token 33
    Note over A: long GC pause, lease expires
    B->>L: acquire
    L-->>B: granted, token 34
    B->>S: write, token 34
    S-->>B: OK, highest token now 34
    A->>S: write, token 33
    S-->>A: rejected, stale token
```

The **resource** enforces safety, so it must support the check: a conditional write (`WHERE fence < :token`), a version column, or a storage API that accepts a fencing token. If it cannot, the lock is only advisory.

## Implementations

| Service | Mechanism | Fencing token | Guarantee |
|---|---|---|---|
| **Redis, single node** | `SET key <random value> NX PX 30000`; release with a Lua script that deletes only if the value matches | none built in | lost on failover with asynchronous replication; fine for efficiency |
| **Redlock** (Redis, majority of N independent nodes) | acquire on a majority within a time bound | none built in | depends on timing assumptions; disputed for correctness use |
| **ZooKeeper** | ephemeral sequential znodes; the lowest sequence holds the lock; others watch their predecessor; the session acts as the lease | the znode's sequence number or `zxid` | consensus-backed (ZAB) |
| **etcd** | key attached to a **lease** with TTL, kept alive by the client; create only if absent in a transaction | the key's **revision** (globally increasing) | consensus-backed (Raft) |
| **Database row** | `SELECT ... FOR UPDATE`, or an `UPDATE ... WHERE owner IS NULL OR expires_at < now()` | a version column | as reliable as the database; fine for moderate rates |
| **Chubby** (Google) | coarse-grained locks with sequencers | sequencers, checked by servers | the original design paper for this approach |

Practical rules: give leases a **TTL** longer than normal pauses but short enough for recovery (seconds to tens of seconds); **renew** well before expiry; **stop work** if renewal fails; **release** only your own lock (compare the random value); prefer coarse-grained locks held for a long time over many fine-grained ones.

## Alternatives to locks

Often the best distributed lock is not having one:

- **Partition the work** so each key has one owner (Kafka consumer groups, [consistent hashing](../05-distributed-fundamentals/02-consistent-and-rendezvous-hashing.md)).
- **Optimistic concurrency**: conditional writes with versions, retried on conflict.
- **Idempotent operations**, so a duplicate does no harm.
- **A queue with one consumer per message** (visibility timeouts) instead of locking jobs.

## Engineering scenario

A billing system used a Redis lock with a 30-second TTL to ensure one worker generated each invoice. During a slow period, a worker took 45 seconds; the lock expired, a second worker started, and 1,200 customers received two invoices with different numbers. The fix combined three things: the invoice insert used a unique constraint on (customer, period), which made duplicates impossible; the lock remained but only to avoid wasted work; and workers renewed their lease every 10 seconds and aborted if renewal failed.

## Common mistakes

- Using an expiring lock as the only protection for correctness.
- Releasing a lock with a plain `DEL`, possibly deleting someone else's lock.
- Holding a lock across slow external calls without renewal.
- Building a lock where partitioning or a unique constraint would do.

## Interview questions

??? question "How do you implement a distributed lock, and is it safe?"
    For efficiency: Redis `SET NX PX` with a random value and a compare-and-delete release. For correctness: a lease from a consensus system (etcd, ZooKeeper) plus fencing tokens checked by the resource, because a paused holder can outlive its lease. **Follow-up:** "What is a fencing token?" A monotonically increasing number issued with each grant; the resource rejects writes with tokens older than the newest seen.

??? question "Why is a lock with a timeout not enough?"
    The holder can be paused or delayed after checking it still holds the lock; the lease expires, another client acquires it, and both write. Only the resource can reject the stale writer.

## Exercises

1. Write the conditional SQL update that makes a table enforce fencing tokens.
2. Replace a distributed lock in a design you know with partitioning or a unique constraint.

## Summary

Decide whether a lock is for efficiency or correctness. Locks must be leases, and leases can be outlived by paused holders, so correctness needs a consensus-backed lock service plus fencing tokens enforced by the resource. Often partitioning, conditional writes or idempotency remove the need for a lock.
