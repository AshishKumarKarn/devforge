---
level: Senior
summary: Statement-based, WAL shipping, logical (row-based) and trigger-based replication, and how the write-ahead log becomes the replication stream.
objectives:
  - Compare the four ways of implementing a replication log
  - Explain how WAL shipping works and why it couples versions
  - Explain logical replication and its use for change data capture and upgrades
prereqs: [hld/00-foundations/03-data-guarantees/02-durability-and-wal.md, hld/00-foundations/07-replication/01-replication-overview.md]
related: [hld/09-distributed-transactions/outbox-cdc.md, hld/00-foundations/07-replication/03-replication-lag.md]
refs: [pg-standby, pg-logical, pg-wal, mysql-repl, debezium, ddia]
---
# Implementing replication logs

## The question

The leader changes its data; how does it describe those changes to followers? There are four approaches, which differ in **what** is recorded.

```mermaid
flowchart LR
    W["UPDATE accounts SET balance = balance - 10 WHERE id = 7"] --> S["statement-based: send the SQL text"]
    W --> P["physical / WAL shipping: send changed bytes on pages"]
    W --> L["logical / row-based: send 'row id=7: balance 100 -> 90'"]
    W --> T["trigger-based: a trigger writes the change to a table, an external process copies it"]
```

## 1. Statement-based replication

The leader logs every write statement (`INSERT`, `UPDATE`, `DELETE`) and followers execute it.

| Pros | Cons |
|---|---|
| compact: one statement may change millions of rows | **non-deterministic** statements diverge: `NOW()`, `RAND()`, `UUID()` |
| human-readable | statements depending on existing data (`UPDATE ... WHERE`, auto-increment) must run in exactly the same order |
| | triggers, stored procedures and side effects may behave differently |

Leaders can replace non-deterministic functions with fixed values, but edge cases remain. MySQL used statement-based replication before version 5.1 and now defaults to row-based.

## 2. WAL shipping (physical replication)

The leader already writes every change to its [write-ahead log](../03-data-guarantees/02-durability-and-wal.md) for crash recovery. Physical replication simply **sends that same log** to followers, which replay it exactly as crash recovery would. PostgreSQL streaming replication and Oracle Data Guard (physical standby) work this way.

```mermaid
sequenceDiagram
    participant L as Leader
    participant WAL as Leader WAL
    participant F as Follower
    L->>WAL: append record LSN 1000 (page 42, offset 96: new bytes)
    WAL->>F: stream record LSN 1000
    F->>F: apply to page 42 (same as crash recovery)
    F-->>L: confirmed up to LSN 1000
```

| Pros | Cons |
|---|---|
| no extra log to write: the WAL exists anyway | describes **bytes on disk pages**, so it is tied to the storage format |
| exact copy: byte-for-byte identical replica | leader and follower usually must run the **same major version**, so zero-downtime upgrades are hard |
| efficient and complete, including indexes | cannot replicate a subset (one table) or into a different system |
| the same stream serves PITR archives and standbys | |

## 3. Logical (row-based) replication

A separate log of changes at the **row** level, independent of the storage format:

- insert: all column values of the new row
- delete: enough to identify the row (primary key)
- update: identifying key plus the new values of changed columns
- transaction boundaries (commit markers)

MySQL's binlog in row format and PostgreSQL logical replication (logical decoding of the WAL into row changes, published per table) are examples.

| Pros | Cons |
|---|---|
| decoupled from storage internals: **different versions** or even different databases can consume it | larger than statements for bulk updates |
| replicate **a subset** of tables or rows | some objects are not replicated (in PostgreSQL: DDL, sequences) |
| the basis of **change data capture**: Debezium turns it into Kafka events for caches, search indexes, warehouses | requires primary keys or replica identity for updates and deletes |
| enables zero-downtime major upgrades and migrations | |

## 4. Trigger-based replication

Database triggers write every change into a changelog table; an external process reads it and applies it elsewhere (historically Slony for PostgreSQL, Oracle GoldenGate in some modes).

| Pros | Cons |
|---|---|
| maximum flexibility: custom filtering, transformation, conflict resolution | overhead on every write; triggers are fragile |
| works where the database offers nothing built in | more bugs and operational burden than built-in replication |

The **transactional outbox** is a related application-level technique: the application writes an event row in the same transaction, and a relay publishes it (see [Outbox and CDC](../../09-distributed-transactions/outbox-cdc.md)).

## Comparison

| | Statement | WAL shipping | Logical / row | Trigger |
|---|---|---|---|---|
| What is sent | SQL text | page-level byte changes | row changes | rows from a changelog table |
| Size | smallest | medium | medium to large | large |
| Determinism risk | high | none | none | low |
| Version coupling | low | high | low | low |
| Partial replication | hard | no | yes | yes |
| Other consumers (CDC) | no | no | yes | yes |

## Positions in the log

Every approach needs a way for a follower to say "I have everything up to here": PostgreSQL's **LSN**, MySQL binlog file and offset, or **GTIDs** (global transaction IDs, which survive a change of leader and make failover easier). Replication lag is measured as the distance between the leader's current position and the follower's applied position.

## Engineering scenario

A company had to upgrade PostgreSQL across two major versions with under five minutes of downtime. Physical replication could not cross versions. They created the new cluster, copied the schema, used logical replication to copy and then stream all tables, verified row counts and checksums, and switched the application in a two-minute write freeze once lag was zero. Sequences had to be set manually before the switch because logical replication does not copy them.

## Common mistakes

- Statement-based replication with non-deterministic functions.
- Assuming physical replication can cross major versions.
- Forgetting that logical replication needs primary keys and does not copy DDL or sequences.
- Not monitoring replication slots: an abandoned slot makes the leader retain WAL until the disk fills.

## Interview questions

??? question "What are the ways to implement replication, and their trade-offs?"
    Statement-based (compact, but non-determinism), WAL shipping (exact and efficient, but coupled to the storage format and version), logical row-based (decoupled, supports partial replication and CDC, larger), trigger-based (flexible, slow and fragile). **Follow-up:** "Which supports a zero-downtime major upgrade?" Logical.

??? question "How is the WAL used in replication?"
    The WAL records every change for crash recovery. Physical replication streams the WAL so followers replay it; logical replication decodes it into row changes. Followers report the log position they have applied, which defines lag.

## Exercises

1. Write the statement-based and row-based log entries for `UPDATE users SET last_login = NOW() WHERE country = 'IN'` and explain the difference in size and safety.
2. Design CDC from a PostgreSQL orders table to Elasticsearch. Which log, which tool, and how do you handle a re-sync?

## Summary

Replication logs record changes as statements, page bytes, rows or trigger-captured rows. WAL shipping reuses the crash-recovery log and gives exact copies tied to one version. Logical replication describes rows, decouples versions and powers CDC. All rely on log positions to track progress.
