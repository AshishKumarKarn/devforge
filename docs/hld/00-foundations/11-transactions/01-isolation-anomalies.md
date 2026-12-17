---
level: Senior
priority: critical
summary: Dirty reads and writes, read skew, lost updates, write skew and phantoms, each with a concrete failure and a fix.
objectives:
  - Recognise the six classic concurrency anomalies from a description of a bug
  - Prevent lost updates with atomic operations, locks, compare-and-set or automatic detection
  - Explain why write skew and phantoms need serializability or materialised conflicts
related: [hld/00-foundations/11-transactions/02-weak-isolation-levels.md, hld/00-foundations/11-transactions/03-serializability.md, hld/06-databases/index.md]
refs: [ddia, pg-iso, pg-mvcc, hat]
---
# Concurrency anomalies

## Why this matters

Most production databases run by default at an isolation level **weaker than serializable**: PostgreSQL, Oracle and SQL Server default to read committed; MySQL InnoDB to repeatable read. "We use an ACID database" therefore does not mean "concurrency bugs are impossible". These bugs are rare in testing (they need precise timing) and expensive in production: lost money, double bookings, broken invariants.

## The six anomalies

### 1. Dirty read

A transaction reads data another transaction has written but **not yet committed**. If that transaction then aborts, the reader acted on data that never existed.

### 2. Dirty write

A transaction **overwrites** a value another transaction has written but not yet committed. Example: Alice and Bob buy the same car at the same time; the listing is updated to Bob but the invoice goes to Alice, because their two-row writes interleaved.

### 3. Read skew (non-repeatable read)

A transaction sees **different parts of the database at different points in time**.

```mermaid
sequenceDiagram
    participant R as Report (reads)
    participant DB as Database
    participant T as Transfer of 100
    R->>DB: read account A = 500
    T->>DB: A = 400, B = 600, commit
    R->>DB: read account B = 600
    Note over R: total looks like 1,100, but money was never created
```

Harmless if the user refreshes; serious for **backups, analytics and integrity checks**, which can capture an inconsistent state and make it permanent.

### 4. Lost update

Two transactions do **read-modify-write** on the same value concurrently; the second write is based on a stale read and overwrites the first.

```mermaid
sequenceDiagram
    participant T1 as Transaction 1
    participant DB as counter = 42
    participant T2 as Transaction 2
    T1->>DB: read 42
    T2->>DB: read 42
    T1->>DB: write 43, commit
    T2->>DB: write 43, commit
    Note over DB: two increments, counter is 43, one update lost
```

Typical sources: counters, balances, editing a JSON document, two users saving the same wiki page, ORM code that loads an entity, changes a field and saves it.

### 5. Write skew

Two transactions **read the same data**, make a decision based on it, then **write different objects**. Each write is valid alone; together they break an invariant. Lost update is the special case in which both write the same object.

```mermaid
sequenceDiagram
    participant A as Alice (on call)
    participant DB as on_call: Alice, Bob
    participant B as Bob (on call)
    A->>DB: count on call = 2, so I may leave
    B->>DB: count on call = 2, so I may leave
    A->>DB: set Alice off call, commit
    B->>DB: set Bob off call, commit
    Note over DB: nobody is on call, invariant "at least one" broken
```

The same pattern appears in meeting-room booking, claiming a username, preventing double spending, and validating a move in a multiplayer game: **check a condition, then write something that would change the result of the check**.

### 6. Phantom

A write in one transaction changes the **result of a search query** in another. Phantoms are what make write skew hard to prevent: when the check is "no row matches" (no booking for this room at 14:00, no user with this name), there is **no existing row to lock**.

## Which level prevents what

| Anomaly | Read committed | Snapshot isolation ("repeatable read") | Serializable |
|---|---|---|---|
| Dirty read | prevented | prevented | prevented |
| Dirty write | prevented | prevented | prevented |
| Read skew | **possible** | prevented | prevented |
| Lost update | **possible** | detected by some databases (PostgreSQL, Oracle, SQL Server); **not** by MySQL InnoDB | prevented |
| Write skew | possible | **possible** | prevented |
| Phantoms in read-write transactions | possible | possible | prevented |

How each level works is explained in [weak isolation levels](02-weak-isolation-levels.md) and [serializability](03-serializability.md).

## Preventing lost updates

| Technique | Example | Notes |
|---|---|---|
| **Atomic operation** | `UPDATE counters SET value = value + 1 WHERE id = 7` | best when the change can be expressed in the database; also Redis `INCR`, MongoDB `$inc` |
| **Explicit lock** | `SELECT ... FOR UPDATE`, then compute and update | needed when the logic is in application code; easy to forget |
| **Automatic detection** | snapshot isolation that aborts the second writer | no application code, but only some databases do it |
| **Compare-and-set** | `UPDATE doc SET body = :new, version = 8 WHERE id = 1 AND version = 7` | optimistic; check the affected row count and retry |
| **Commutative operations on replicas** | counters and sets as CRDTs | in multi-leader or leaderless systems, locks and compare-and-set do not apply because there is no single current copy |

Last-write-wins conflict resolution, the default in several replicated stores, **causes** lost updates.

## Preventing write skew and phantoms

1. **Serializable isolation**: the real fix.
2. **Lock the rows the decision depends on**: `SELECT * FROM doctors WHERE on_call AND shift_id = 1234 FOR UPDATE`. Works when those rows exist.
3. **A database constraint** where one exists (unique index for usernames, exclusion constraints for overlapping bookings in PostgreSQL).
4. **Materialise the conflict**: create rows that represent the thing being contended (one row per room per 15-minute slot) and lock those. It works, but it leaks concurrency control into the data model; use it as a last resort.

## Engineering scenario

A gift-card service checked the balance in one query and inserted a "spend" row in another, at read committed. A user scripted 20 parallel purchases of 50 each against a balance of 100: all 20 checks saw 100, and 1,000 was spent. The fix was an atomic conditional update (`UPDATE cards SET balance = balance - 50 WHERE id = :id AND balance >= 50`) whose row count decides success, plus serializable isolation for the rarer multi-card transfers.

## Common mistakes

- Assuming the default isolation level is serializable.
- ORM "load, modify, save" for counters and balances.
- Trusting MySQL repeatable read to detect lost updates.
- Fixing write skew with `FOR UPDATE` when the condition is "no rows exist".

## Interview questions

??? question "What is write skew? Give an example and a fix."
    Two transactions read the same data, decide based on it and write different rows, breaking an invariant together. Example: two doctors each see two on call and both go off call. Fix with serializable isolation, by locking the rows the decision reads, or by materialising the conflict. **Follow-up:** "Does snapshot isolation prevent it?" No.

??? question "How do you prevent lost updates?"
    Atomic update statements, explicit row locks, compare-and-set with a version column, or a database that detects them automatically under snapshot isolation. In replicated multi-writer systems, use commutative operations or conflict merging.

??? question "What is a phantom, and why is it hard to lock?"
    A write that changes the result of another transaction's search. If the search found no rows, there is nothing to lock; you need predicate or index-range locks (serializable) or a materialised lock row.

## Exercises

1. For a seat reservation system, write the race that double-books a seat at read committed, and two fixes.
2. Classify each bug: a dashboard total off by one transfer; a like count that loses clicks; two admins removing each other's admin rights.

## Summary

Weak isolation allows dirty reads and writes (prevented almost everywhere), read skew, lost updates, write skew and phantoms. Atomic operations, locks and compare-and-set fix lost updates; write skew and phantoms need serializability, row locks on existing rows, constraints, or materialised conflicts.
