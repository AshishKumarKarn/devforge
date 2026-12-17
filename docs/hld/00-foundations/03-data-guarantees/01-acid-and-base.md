---
level: Intermediate
priority: critical
summary: Atomicity, consistency, isolation, durability versus basically available, soft state, eventually consistent.
objectives:
  - Explain each ACID property and the mechanism that implements it
  - Explain BASE and when it is the right trade-off
  - Avoid the common confusion between ACID consistency and CAP consistency
related: [hld/06-databases/index.md, hld/00-foundations/03-data-guarantees/02-durability-and-wal.md, hld/00-foundations/05-distributed-fundamentals/01-cap-and-pacelc.md]
refs: [pg-iso, pg-mvcc, pg-wal, ddia, spanner]
---
# ACID and BASE

## Why transactions

Applications do several things that must succeed or fail together: debit one account and credit another, reserve stock and create an order. Without help, a crash, a concurrent request or a constraint violation in the middle leaves half-finished state. A **transaction** groups operations so that the application can reason as if failures and concurrency did not exist, within limits defined by the guarantees.

## ACID

| Property | Promise | Mechanism | What it does *not* mean |
|---|---|---|---|
| **Atomicity** | all writes of a transaction happen, or none do | undo information, write-ahead log, abort and rollback | nothing about concurrency |
| **Consistency** | the transaction moves the database from one valid state to another (invariants hold) | constraints, foreign keys, triggers, **and application logic** | not CAP's "consistency" (linearizability) |
| **Isolation** | concurrent transactions do not see each other's intermediate states; ideally as if run one after another | locks, MVCC snapshots, serializable validation | most databases default to a *weaker* level than serializable |
| **Durability** | once committed, data survives crashes | write-ahead log flushed to disk at commit, replication | not protection against disk loss unless replicated or backed up |

**Atomicity is really "abortability".** If anything fails before commit, the database discards all of the transaction's changes, so the application can safely retry.

**Consistency belongs to the application.** The database can enforce declared constraints (`CHECK (balance >= 0)`, unique keys), but the invariant "debits equal credits" is the application's responsibility. The C was arguably added to make the acronym work.

**Isolation has levels**, each permitting some anomalies (see [isolation levels](../../06-databases/index.md#transactions-and-isolation)): read committed prevents dirty reads and writes; snapshot isolation (often called repeatable read) gives each transaction a consistent snapshot but allows write skew; serializable prevents all anomalies.

**Durability is layered**: flushed to the local disk (survives a crash), replicated to other machines (survives the loss of a machine), copied to another region or to backups (survives disasters). See [Durability and WAL](02-durability-and-wal.md).

## BASE

Large distributed stores often relax ACID to gain availability and latency. The acronym (from Dan Pritchett's 2008 article "BASE: An Acid Alternative") describes what you get instead:

| Property | Meaning |
|---|---|
| **Basically available** | the system answers requests even during partial failures, possibly with stale or partial data |
| **Soft state** | replicas' state may change without new input, as updates propagate and conflicts are resolved |
| **Eventually consistent** | if writes stop, all replicas converge to the same value eventually |

BASE describes the *absence* of guarantees more than guarantees. A useful BASE design states what it does guarantee: "converges within 2 s at p99; you always see your own writes; conflicts resolve by version".

## Comparison

| | ACID | BASE |
|---|---|---|
| Priority | correctness, simple reasoning | availability, latency, scale |
| Consistency | strong within the transaction scope | eventual, often with session guarantees |
| Failure behaviour | may refuse or block to stay correct | answers, may be stale |
| Application burden | low: the database handles anomalies | high: handle stale reads, conflicts, idempotency |
| Typical systems | PostgreSQL, MySQL, Oracle; distributed SQL such as Spanner, CockroachDB | Dynamo-style stores, Cassandra in its default configuration, DNS, caches |
| Typical data | money, inventory, bookings, identity | feeds, counters, session data, product views, telemetry |

**This is not a binary choice of product.** Many systems offer both per operation: DynamoDB has eventual and strongly consistent reads plus transactions; Cassandra has tunable consistency and lightweight transactions. Distributed SQL databases provide ACID across shards, at the cost of coordination latency. Choose per use case, not per company.

```mermaid
flowchart TD
    A{"Would an anomaly cost money, safety or trust?"} -- yes --> B["ACID: transactions, strong isolation for that data"]
    A -- no --> C{"Need availability during partitions or very low latency at scale?"}
    C -- yes --> D["BASE: eventual consistency plus session guarantees"]
    C -- no --> B
```

## Engineering scenario

An e-commerce company kept product views and recommendations in a BASE store and orders in PostgreSQL. A new feature, "loyalty points", was first put in the BASE store "because it's just a counter". Concurrent increments from two regions lost updates, and customers noticed missing points. Points are money-like: they moved to a ledger table with transactions, and the counter shown on the product page became an eventually consistent read model of it.

## Common mistakes

- Confusing ACID consistency (invariants) with CAP consistency (linearizability).
- Assuming "ACID" means serializable; most databases default to read committed or snapshot isolation.
- Assuming durability survives disk loss without replication or backup.
- Choosing BASE for data whose invariants matter, then rebuilding transactions badly in the application.

## Interview questions

??? question "Explain ACID with one example per letter."
    Transfer of 100 from A to B. Atomicity: if the credit fails, the debit is undone. Consistency: total money stays the same and balances stay non-negative. Isolation: a concurrent report sees either before or after, not the debit alone. Durability: after "committed", a power failure does not lose it. **Follow-up:** "Which isolation level prevents a concurrent double spend?" Serializable, or explicit locking (`SELECT ... FOR UPDATE`) or a conditional update.

??? question "What is BASE, and when would you choose it?"
    Basically available, soft state, eventually consistent. Choose it when availability and latency matter more than immediate consistency and anomalies are cheap to tolerate or repair: feeds, telemetry, carts, caches.

??? question "Is the C in ACID the same as the C in CAP?"
    No. ACID's C is about preserving application invariants within a transaction; CAP's C is linearizability, a recency guarantee across replicas.

## Exercises

1. Classify the data of an online shop (catalogue, cart, stock, orders, payments, reviews, view counts) as ACID or BASE, and justify each.
2. Produce write skew in a database with snapshot isolation, then fix it with serializable or a constraint.

## Summary

ACID = abortable, invariant-preserving, isolated (to a chosen level), durable transactions. BASE = available and fast, converging eventually, with the application handling the gaps. Choose per data and per operation; modern systems offer both.
