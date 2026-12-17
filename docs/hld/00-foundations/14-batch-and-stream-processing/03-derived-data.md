---
level: Staff
summary: Systems of record and derived data, keeping many stores in sync through logs, CDC versus event sourcing, lambda and kappa, and unbundling the database.
objectives:
  - Distinguish systems of record from derived data and design data flows explicitly
  - Explain why dual writes fail and how a log keeps derived systems consistent
  - Compare CDC, event sourcing, lambda and kappa architectures
related: [hld/09-distributed-transactions/outbox-cdc.md, hld/09-distributed-transactions/cqrs-event-sourcing.md, hld/00-foundations/09-time-and-ordering/04-event-ordering.md]
refs: [ddia, debezium, kafka-design42, es-fowler]
---
# Derived data and keeping systems in sync

## Systems of record and derived data

A real application uses several data systems: an OLTP database, a cache, a search index, a warehouse, a recommendation store. Classify each dataset:

| | System of record (source of truth) | Derived data |
|---|---|---|
| Role | authoritative; new data is written here first | computed from other data |
| If lost | data is lost | can be **rebuilt** from the source |
| Examples | orders table, ledger, event log | caches, search indexes, materialised views, aggregates, ML features |

The distinction is about **how a system is used**, not which product it is: PostgreSQL can be either. Writing it down makes the data flow explicit: what feeds what, and in which order.

## Why dual writes fail

The tempting approach is for the application to write to every system:

```mermaid
sequenceDiagram
    participant A as App instance 1
    participant B as App instance 2
    participant DB as Database
    participant S as Search index
    A->>DB: set price = 10
    B->>DB: set price = 12
    B->>S: set price = 12
    A->>S: set price = 10
    Note over DB,S: database says 12, search says 10, forever
```

Concurrent writers interleave differently in each system, and a crash between the two writes leaves them inconsistent. There is no transaction across them.

## The log as the backbone

Instead, write to **one** system first, and derive everything else from its ordered **log of changes**:

```mermaid
flowchart LR
    APP["application"] --> DB[("system of record")]
    DB -->|"CDC: ordered changelog"| LOG[["log (Kafka)"]]
    LOG --> SI["search index"]
    LOG --> C["cache invalidation"]
    LOG --> W["warehouse"]
    LOG --> MV["materialised views"]
```

- Every consumer applies the **same changes in the same order**, so they converge.
- A slow or failed consumer catches up from its offset; it does not affect the source.
- A new derived system is built by **replaying** the log from a snapshot, the same way a database builds a new index or a new follower.
- Consumers must be idempotent; with log compaction, the log can hold the latest state of every key indefinitely.

## Change data capture versus event sourcing

| | Change data capture | Event sourcing |
|---|---|---|
| Source of truth | the database's current state | the log of **events** |
| Events describe | low-level row changes (row 42: status A → B) | business facts (`OrderShipped`) |
| Application writes | to the database, as usual | append events; state is derived by replaying them |
| Strength | retrofits onto existing systems; no app changes | full history, audit, temporal queries, new projections from old events |
| Cost | consumers see the database schema, coupling them to it | event schema evolution, snapshots, a different programming model |

See [Outbox and CDC](../../09-distributed-transactions/outbox-cdc.md) and [CQRS and event sourcing](../../09-distributed-transactions/cqrs-event-sourcing.md) for implementations.

## Lambda and kappa

- **Lambda architecture**: run a batch layer (accurate, recomputed from all history) and a streaming layer (fast, approximate) side by side, and merge the results. It works but requires the same logic in two systems.
- **Kappa architecture**: one stream processing system; to reprocess, replay the retained log through a new version of the job and switch over once it catches up. Modern engines that handle both bounded and unbounded data (Flink, Beam, Spark) make this practical.

## Unbundling the database

A database internally does many of these things: it keeps indexes, materialised views and replicas in sync with its tables through its own log. At the scale of an organisation, the same pattern appears **across** systems: CDC plus a log plus stream processors act as triggers, index maintenance and view maintenance between specialised stores. Designing this way means:

- prefer **asynchronous, log-based** propagation with idempotent consumers over distributed transactions across heterogeneous systems;
- accept that derived systems lag, and show or bound that lag;
- keep integrity (no data lost, no corruption, no duplicates) strict, while relaxing timeliness (results may be briefly stale);
- verify end to end: checksums, reconciliation jobs and audits, since every component has bugs.

And the counterpoint: if one database meets all your needs, use it. Unbundling pays off only when the workloads are truly different.

## Engineering scenario

An e-commerce company updated its catalogue in PostgreSQL and, in the same request handler, pushed updates to Elasticsearch and Redis. About once a week, prices in search disagreed with checkout, always after deploys or timeouts. Replacing the dual writes with Debezium CDC into Kafka, and idempotent consumers keyed by product ID with the source LSN as a version, removed the drift. A nightly reconciliation job compared counts and checksums and found none in the following quarter.

## Common mistakes

- Dual writes from the application to several stores.
- Treating a cache or search index as a system of record.
- Consumers that are not idempotent or not ordered by key.
- Lambda architecture by default, doubling the code to maintain.

## Interview questions

??? question "How do you keep a database, a cache and a search index consistent?"
    Make the database the system of record and propagate its ordered changelog (CDC or outbox) through a log to idempotent consumers that update the cache and the index. Avoid dual writes; accept and monitor a small lag; reconcile periodically. **Follow-up:** "Why not a distributed transaction?" Heterogeneous systems rarely support it, it couples availability, and it blocks on failures.

??? question "CDC or event sourcing?"
    CDC captures row changes from an existing database without changing the application; event sourcing makes business events the source of truth and derives state from them. Choose event sourcing when history and replaying business facts are core requirements; CDC to integrate existing systems.

## Exercises

1. Draw the data flow of a system you know, labelling systems of record and derived data. Where are dual writes?
2. Design the rebuild of a search index from scratch without downtime, using a log.

## Summary

Separate systems of record from derived data, and derive everything from one ordered log of changes instead of dual writes. CDC retrofits this onto databases; event sourcing makes events the truth. Replays build new views; kappa replaces lambda's duplicated logic. Keep integrity strict and timeliness flexible.
