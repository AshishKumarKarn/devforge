---
level: Staff
summary: MySQL InnoDB internals for backend engineers, the clustered primary key index and secondary index lookups, the buffer pool, redo log and undo log, purge and history list length, the doublewrite buffer, durability settings and group commit, the binary log and replication, and the MySQL 8.4 default changes, verified on a running server.
objectives:
  - Explain how InnoDB organises data around the clustered index
  - Relate redo, undo, binlog and buffer pool to durability and performance
  - Tune durability and memory settings knowingly
related: [databases/08-postgresql-internals.md, databases/04-indexing-in-practice.md, hld/06-databases/replication-sharding.md]
refs: [mysql-innodb, mysql-buffer-pool, mysql-redo, mysql-undo, mysql-params]
---
# MySQL InnoDB internals

## The table is the primary key index

InnoDB stores every table as a **clustered B+tree on the primary key**: the leaf pages hold the full rows, in key order. Each **secondary index** entry stores the indexed columns plus the **primary key**, so a secondary lookup that needs other columns does a second B-tree descent into the clustered index. Consequences:

- A short, ever-increasing primary key keeps inserts appending and secondary indexes small ([schema design](03-schema-design.md)).
- Queries covered by the secondary index plus the primary key skip the second lookup ([covering indexes](04-indexing-in-practice.md#covering-indexes)).
- Without a declared primary key, InnoDB uses the first non-null unique key, or a hidden 6-byte row id.

## Memory and logs

```mermaid
flowchart LR
    C["COMMIT"] --> R["redo log (fsync)"]
    C --> BL["binary log (fsync)"]
    BP["buffer pool: pages in memory"] -->|"flushed later"| D["data files (via doublewrite)"]
    U["undo log: old versions"] --> BP
    R -.->|"crash recovery replays"| D
```

| Component | Role |
|---|---|
| **Buffer pool** | cache of 16 KB pages, LRU with a young/old split so one big scan does not evict the hot set. Size it to most of the server's memory on a dedicated host; aim for a very high hit ratio |
| **Redo log** | write-ahead log of page changes; flushed at commit so committed data survives a crash, replayed on recovery |
| **Undo log** | old row versions for rollback and for MVCC readers; **purge** removes them once no snapshot needs them |
| **Doublewrite buffer** | pages are first written to a doublewrite area, so a torn (partially written) page can be repaired |
| **Binary log** | logical change log of the server (row-based by default) used for replication and point-in-time recovery |
| **Adaptive hash index, change buffer** | optional accelerators; **both disabled by default since MySQL 8.4** |

A long-running transaction keeps old undo records alive: the **history list length** (in `SHOW ENGINE INNODB STATUS`) grows, purge falls behind and reads slow down, the InnoDB counterpart of PostgreSQL bloat.

The settings on the server used for this course (MySQL 9.3, defaults untouched):

```text title="SELECT @@... (MySQL 9.3)"
innodb_page_size                16384
innodb_buffer_pool_size         128 MB       (tiny default: size it for production)
innodb_redo_log_capacity        100 MB
innodb_flush_log_at_trx_commit  1
sync_binlog                     1
innodb_doublewrite              ON
binlog_format                   ROW
innodb_change_buffering         none
innodb_adaptive_hash_index      OFF
innodb_lock_wait_timeout        50
transaction_isolation           REPEATABLE-READ
max_connections                 151
```

## Durability settings

| Setting | Value | Meaning |
|---|---|---|
| `innodb_flush_log_at_trx_commit` | **1** (default) | write and fsync redo at every commit: no committed transaction is lost |
| | 2 | write at commit, fsync about once per second: an OS crash or power loss can lose about a second |
| | 0 | write and fsync about once per second: even a server crash can lose about a second |
| `sync_binlog` | **1** (default) | fsync the binary log at every commit, so replicas and backups never miss a committed transaction |

Keep `1` and `1` for anything holding money or orders. **Group commit** batches the fsyncs of concurrent commits, so throughput under concurrency stays high even with full durability.

## Replication

Replicas apply the primary's binary log. Asynchronous by default; **semi-synchronous** replication waits until at least one replica has received the transaction. Use **GTIDs** (`gtid_mode = ON`) for safe failover and **multi-threaded appliers** (`replica_parallel_workers`) to keep lag down. Group Replication and InnoDB Cluster add automatic failover with a consensus protocol. Replica lag makes reads stale: see read-your-writes in [scaling and operations](10-scaling-and-operations.md).

## Engineering scenario

After moving to larger hardware, write latency did not improve. `innodb_buffer_pool_size` was still the 128 MB default, so most reads went to disk, and `innodb_redo_log_capacity` was small enough to force aggressive flushing. Sizing the buffer pool to 70% of memory and raising the redo capacity cut p99 write latency by 4×; durability settings stayed at 1 and 1.

## Common mistakes

- Leaving `innodb_buffer_pool_size` at its default.
- Setting `innodb_flush_log_at_trx_commit = 2` without accepting possible loss of about a second of commits.
- Random or long primary keys.
- Long transactions growing the history list.
- Reading from replicas without handling lag.

## Interview questions

??? question "What is a clustered index in InnoDB?"
    The table itself is a B+tree ordered by primary key with full rows in the leaves. Secondary indexes store the primary key and need a second lookup for other columns.

??? question "Redo log versus undo log versus binlog?"
    Redo is InnoDB's physical write-ahead log for crash recovery; undo keeps old row versions for rollback and MVCC reads; the binlog is the server's logical change log for replication and point-in-time recovery.

??? question "What does innodb_flush_log_at_trx_commit control?"
    When redo is written and fsynced: 1 at every commit (fully durable), 2 written at commit and fsynced about once a second, 0 both about once a second. Values other than 1 trade up to a second of commits for speed.

## Exercises

1. A secondary index on `(email)` with a `BIGINT` primary key: list the columns stored in each index entry, then repeat with a `CHAR(36)` UUID primary key.
2. Explain what happens on crash recovery to a transaction that committed but whose data pages were never flushed.

## Summary

InnoDB clusters rows by primary key, so keys should be short and increasing and secondary lookups may need a second descent. The buffer pool caches pages, redo guarantees durability, undo serves rollback and MVCC (watch the history list), doublewrite prevents torn pages and the binlog feeds replication. Keep durability settings at 1 and 1, size the buffer pool, and note MySQL 8.4 disabled the change buffer and adaptive hash index by default.
