---
level: Staff
summary: PostgreSQL internals that matter in production, the process model and connection cost, heap storage with tuple versions, vacuum and autovacuum, bloat, HOT updates and fillfactor, transaction ID wraparound, the write-ahead log and checkpoints, replication slots, and what PostgreSQL 18 and 19 changed.
objectives:
  - Explain how PostgreSQL stores row versions and why vacuum exists
  - Diagnose bloat, wraparound risk and checkpoint pressure
  - Configure connections, autovacuum and WAL sensibly
related: [databases/06-transactions-isolation-and-mvcc.md, databases/09-mysql-innodb-internals.md, hld/06-databases/replication-sharding.md]
refs: [pg-mvcc, pg-vacuum, pg-hot, pg-wal, pg-release-19]
---
# PostgreSQL internals

## Process model

PostgreSQL forks **one operating-system process per connection**. Each costs memory (several MB plus `work_mem` per sort or hash operation) and scheduling overhead, so thousands of direct connections hurt. Use a **pooler** (PgBouncer in transaction mode, or the application pool sized as in [scaling and operations](10-scaling-and-operations.md)). Background processes include the checkpointer, background writer, WAL writer, autovacuum launcher and workers, and (since PostgreSQL 18) I/O workers for asynchronous I/O.

## Heap storage and tuple versions

Tables are **heaps** of 8 KB pages. An `UPDATE` never changes a row in place: it marks the old **tuple** with `xmax` and writes a new tuple with `xmin` (the model in [MVCC](06-transactions-isolation-and-mvcc.md) works the same way). A `DELETE` only sets `xmax`. Every index points at a tuple location (`ctid`), so a new tuple version normally needs **new entries in every index** too.

## Vacuum

Dead tuples stay until **vacuum** removes them once no snapshot can still see them:

- **VACUUM** marks dead space reusable, updates the **visibility map** (enables index-only scans) and **freezes** old tuples. It does not usually shrink the file.
- **Autovacuum** runs it automatically when dead tuples exceed a threshold (by default 20% of the table plus 50 rows). Large tables often need a lower `autovacuum_vacuum_scale_factor` per table.
- **VACUUM FULL** rewrites the table compactly but takes an `ACCESS EXCLUSIVE` lock. PostgreSQL 19 adds **`REPACK`**, and `REPACK (CONCURRENTLY)` reorganises a table without blocking reads and writes (previously the job of the `pg_repack` extension).

**Bloat** happens when dead tuples accumulate faster than vacuum removes them. The usual root cause is something holding back the **oldest snapshot**: a long-running transaction, an `idle in transaction` session, an abandoned replication slot or a prepared transaction. Vacuum cannot remove anything newer than that horizon. Find it with `pg_stat_activity` (`backend_xmin`, `state`), `pg_replication_slots` and `pg_prepared_xacts`.

## HOT updates and fillfactor

A **heap-only tuple** (HOT) update avoids new index entries when no indexed column changed **and** the new version fits on the same page. Lowering `fillfactor` (for example 80 to 90 for update-heavy tables) leaves room on each page for HOT updates. Indexing a frequently updated column (like `updated_at`) disables HOT for every update: weigh that index carefully. Watch `n_tup_hot_upd` versus `n_tup_upd` in `pg_stat_user_tables`.

## Transaction ID wraparound

Transaction IDs are 32-bit and compared in a circle, so after about 2 billion transactions old IDs would appear to be in the future. Vacuum **freezes** old tuples to prevent this. If freezing falls behind, PostgreSQL warns, then stops assigning new transaction IDs to protect data, an outage. Monitor `age(datfrozenxid)` per database and `age(relfrozenxid)` per table, and never block vacuum for long.

## WAL, checkpoints and durability

Every change is written to the **write-ahead log** before data pages; on commit the WAL is flushed (`synchronous_commit = on`), and dirty pages are written later. **Checkpoints** flush dirty pages so recovery only replays WAL after the last checkpoint. Too frequent checkpoints (small `max_wal_size`) cause write spikes and **full-page writes** after each checkpoint inflate WAL volume. The WAL also drives **physical replication** (streaming standbys) and **logical decoding** (logical replication, change data capture). A replication slot keeps WAL until its consumer reads it, so a dead consumer can fill the disk: monitor slot lag.

## Recent releases

| Release | Production-relevant changes |
|---|---|
| **18** (2025) | asynchronous I/O subsystem, B-tree **skip scan** for multicolumn indexes, `uuidv7()`, virtual generated columns |
| **19** (November 2026) | `REPACK` and `REPACK (CONCURRENTLY)`, read-your-writes on standbys with a new `WAIT` command, parallel autovacuum of indexes with prioritisation, logical replication enabled without a restart, `pg_plan_advice` for planner hints |

## Engineering scenario

A table of 40 million rows grew to 300 GB and queries slowed. Dead tuples were 70% of the table. `pg_stat_activity` showed an analytics session `idle in transaction` for six days, pinning the vacuum horizon. Terminating it and setting `idle_in_transaction_session_timeout` let autovacuum catch up; a one-off repack reclaimed the disk, and per-table autovacuum settings kept it healthy.

## Common mistakes

- Thousands of direct connections without a pooler.
- Disabling or starving autovacuum.
- Long or idle-in-transaction sessions.
- Abandoned replication slots.
- Indexing hot, frequently updated columns without considering HOT.

## Interview questions

??? question "Why does PostgreSQL need vacuum?"
    Updates and deletes leave old tuple versions in the table for MVCC. Vacuum removes versions no snapshot can see, keeps the visibility map current and freezes old transaction IDs to prevent wraparound.

??? question "What causes table bloat and how do you fix it?"
    Dead tuples accumulating faster than vacuum reclaims them, usually because a long transaction, idle-in-transaction session or replication slot holds the oldest snapshot back, or autovacuum is too conservative. Remove the blocker, tune autovacuum, and repack if needed.

??? question "What is a HOT update?"
    An update where no indexed column changes and the new version fits on the same page, so indexes need no new entries. A lower fillfactor helps.

## Exercises

1. Write a query listing sessions idle in transaction for more than 5 minutes with their `backend_xmin`.
2. Estimate WAL volume per day for 2,000 updates per second of 300-byte rows, ignoring full-page writes, and then discuss what full-page writes add.

## Summary

PostgreSQL uses a process per connection (pool them), stores every row version in the heap and relies on vacuum to reclaim dead tuples, maintain the visibility map and freeze transaction IDs before wraparound. Bloat usually means something holds the snapshot horizon back. HOT updates and fillfactor reduce index churn. WAL provides durability, replication and change capture, with checkpoints and slots to watch. Version 19 adds concurrent REPACK and standby read-your-writes.
