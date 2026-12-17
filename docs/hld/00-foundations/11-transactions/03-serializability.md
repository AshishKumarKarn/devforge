---
level: Staff
priority: critical
summary: The three ways to get serializable isolation, actual serial execution, two-phase locking and serializable snapshot isolation, and their costs.
objectives:
  - Explain actual serial execution and when it is feasible
  - Explain two-phase locking with predicate and index-range locks, and why it hurts latency
  - Explain serializable snapshot isolation and why it suits low-contention workloads
prereqs: [hld/00-foundations/11-transactions/02-weak-isolation-levels.md]
related: [hld/00-foundations/08-consensus/04-two-phase-commit.md, hld/00-foundations/10-consistency-models/01-consistency-models.md]
refs: [ddia, pg-ssi, pg-iso]
---
# Implementing serializability

**Serializable** isolation guarantees that the result of concurrent transactions equals the result of running them **one at a time in some order**. It prevents every anomaly in the [anomalies table](01-isolation-anomalies.md#which-level-prevents-what). Databases implement it in one of three ways.

```mermaid
flowchart LR
    S["Serializable"] --> A["Actual serial execution: one thread, no concurrency"]
    S --> B["Two-phase locking: pessimistic, block on conflict"]
    S --> C["Serializable snapshot isolation: optimistic, abort on conflict"]
```

## 1. Actual serial execution

Run transactions **one at a time on a single thread**. No concurrency, no anomalies. Used by VoltDB (H-Store), Redis and Datomic. It became practical once RAM could hold the active data set (no disk waits) and OLTP transactions were recognised to be short.

**Requirements**:

- Transactions must be **short and fast**: one slow transaction stalls everything.
- No network round trips inside a transaction, so the whole transaction is sent as a **stored procedure** (Lua scripts in Redis, Java in VoltDB).
- Data in memory.
- Write throughput fits one CPU core, or the data is **partitioned** so that each transaction touches one partition with its own thread. Cross-partition transactions require coordination and are much slower: VoltDB has reported about 1,000 cross-partition writes per second.

## 2. Two-phase locking (2PL)

For decades the main way to get serializability. **Not** to be confused with [two-phase commit](../08-consensus/04-two-phase-commit.md).

- Reading an object takes a **shared** lock; writing takes an **exclusive** lock; a read followed by a write upgrades the lock.
- **Readers block writers and writers block readers**, unlike snapshot isolation.
- Locks are held until the transaction ends. Phase 1: acquire locks while executing. Phase 2: release all at commit or abort.
- Deadlocks are common; the database detects them and aborts one transaction, which the application retries.

**Phantoms** need locks on things that do not exist yet:

| Lock | Locks | Cost |
|---|---|---|
| **Predicate lock** | all rows matching a condition, including future rows (`room = 123 AND time overlaps 12:00 to 13:00`) | checking predicates is slow |
| **Index-range (next-key) lock** | a range of an index that covers the predicate, for example all bookings of room 123, or all rooms at that time | coarser but cheap; falls back to a table lock without a suitable index |

**Cost**: lower concurrency and **unstable tail latency**: a transaction can wait behind any other for as long as that one runs. MySQL InnoDB and SQL Server use 2PL at the serializable level.

## 3. Serializable snapshot isolation (SSI)

Described in 2008 (Cahill and others), used for PostgreSQL's serializable level since 9.1 and by FoundationDB. It is **optimistic**: transactions run on snapshots without blocking; at commit, the database checks whether serializability could have been violated, and aborts if so.

A transaction makes decisions based on **premises** ("two doctors are on call"). SSI detects when a premise may have become false:

| Detection | How |
|---|---|
| **Stale MVCC reads** | the transaction read a version while ignoring an uncommitted write by another transaction; if that writer commits first, the reader is aborted at its own commit |
| **Writes that affect earlier reads** | the database records which transactions read which index ranges (like index-range locks, but without blocking); a later write to that range notifies the readers, and whoever commits second is aborted |

```mermaid
sequenceDiagram
    participant A as T1 Alice
    participant DB as Database (SSI)
    participant B as T2 Bob
    A->>DB: read doctors on call (records read set)
    B->>DB: read doctors on call (records read set)
    A->>DB: update Alice off call
    B->>DB: update Bob off call
    A->>DB: commit, OK
    B->>DB: commit
    DB-->>B: abort, serialization failure: retry
```

| | Serial execution | 2PL | SSI |
|---|---|---|---|
| Style | no concurrency | pessimistic: wait | optimistic: abort |
| Reads block writes | n/a | yes | no |
| Good when | short transactions, data in memory, partitionable | high contention with short transactions | low contention, many read-only queries |
| Bad when | slow or cross-partition transactions | long transactions, contention: unpredictable latency | high contention: many aborts and retries |
| Examples | VoltDB, Redis scripts | MySQL InnoDB serializable, SQL Server | PostgreSQL serializable, FoundationDB, CockroachDB (serializable by default) |

**Applications must retry** aborted transactions (PostgreSQL error `40001`), which in turn requires transactions to be safe to retry: no external side effects inside them.

## Engineering scenario

A booking system moved its reservation transaction to PostgreSQL serializable to fix double bookings. Under a promotion, 30% of transactions aborted with serialization failures and the retries doubled the load. The transaction read all bookings of a venue for the day although it needed only one room's slot. Narrowing the read to the room and slot (with an index, so the read set was small), and making the retry loop back off with jitter, brought aborts below 1%.

## Common mistakes

- Turning on serializable without retry logic.
- Long transactions under 2PL or SSI.
- Side effects (emails, HTTP calls) inside a transaction that may be retried.
- Confusing two-phase locking with two-phase commit.

## Interview questions

??? question "How do databases implement serializable isolation?"
    Actual serial execution on one thread (short, in-memory, stored-procedure transactions), two-phase locking (shared and exclusive locks held to commit, plus index-range locks for phantoms), or serializable snapshot isolation (snapshot reads, conflict detection and abort at commit). **Follow-up:** "Which would you pick for a read-heavy workload with rare conflicts?" SSI.

??? question "Why is two-phase locking bad for latency?"
    Readers and writers block each other and locks are held to the end of the transaction, so one slow transaction can make many others wait, and deadlocks cause aborts. Tail latency becomes unpredictable under contention.

??? question "What does an application need to do differently under SSI?"
    Retry transactions that abort with a serialization failure, keep transactions short, and keep side effects outside them.

## Exercises

1. For the doctors example, list which locks 2PL takes and show where it blocks.
2. Design a retry wrapper for serializable transactions: error codes, maximum attempts, backoff, idempotency.

## Summary

Serializability comes from running transactions one at a time (fast if they are short, in memory and single-partition), from two-phase locking (safe, but blocking and with unpredictable latency), or from SSI (optimistic snapshot reads with abort on conflict, good under low contention). All require retries on abort.
