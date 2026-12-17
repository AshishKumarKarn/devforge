---
level: Senior
priority: critical
summary: Transaction, system and media failures, and how an append-only write-ahead log on disk makes commits durable.
objectives:
  - Classify transaction, system and media failures and what each destroys
  - Explain the write-ahead logging rule, checkpoints and crash recovery
  - Explain why append-only logs are fast and how fsync, group commit and torn pages matter
related: [hld/06-databases/storage-indexing.md, hld/00-foundations/06-storage-engines/01-bitcask.md, hld/00-foundations/07-replication/02-replication-logs.md]
refs: [pg-wal, mysql-innodb, redis-persist, ddia]
---
# Durability and the write-ahead log

## What durability must survive

A database keeps data in memory (fast, volatile) and on disk (slow, persistent). Durability means that a committed transaction survives failures. Three classes of failure destroy different things:

| Failure | Examples | What is lost | What recovers it |
|---|---|---|---|
| **Transaction failure** | constraint violation, deadlock victim, application abort, timeout | the transaction's own uncommitted changes | **undo**: roll the transaction back |
| **System failure** (crash) | process crash, kernel panic, power loss | **memory**: buffer pool, uncommitted work, unflushed pages. Disk survives | **redo** committed changes from the log, **undo** uncommitted ones |
| **Media failure** | disk dies, file corrupted, storage volume lost | **the disk itself** | a backup plus the archived log since the backup, or a replica |

A complete durability design covers all three: a log for transactions and crashes, plus replicas or backups with log archives for media failures.

## The problem with writing data pages directly

Data lives in pages (8 KB in PostgreSQL, 16 KB in InnoDB) at fixed positions in data files. A transaction may change rows on ten different pages. Writing all ten pages to their places at every commit would mean ten random writes, and a crash in the middle would leave some pages new and some old, an inconsistent state.

## Write-ahead logging

The fix is to write a **description of the change** to a separate, **append-only log** *before* changing the data pages, and to consider the transaction committed once its log records are safely on disk.

```mermaid
sequenceDiagram
    participant T as Transaction
    participant B as Buffer pool (memory)
    participant L as WAL (disk, append-only)
    participant D as Data files (disk)
    T->>B: modify pages in memory
    T->>L: append log records (redo and undo info)
    T->>L: COMMIT record, then fsync
    L-->>T: durable, commit acknowledged
    Note over B,D: later, in the background
    B->>D: write dirty pages (checkpoint)
```

**The WAL rule** has two parts:

1. A log record describing a change must reach disk **before** the changed page does (so that an uncommitted change on disk can be undone).
2. All log records of a transaction, including its commit record, must reach disk **before** the commit is acknowledged (so that a committed change can be redone).

Data pages can then be written lazily, in any order, at any time. This is the "no-force" (pages need not be forced at commit) and "steal" (uncommitted pages may be written early) policy that the classic ARIES recovery algorithm supports.

### Why it is fast

- The log is **append-only**: sequential writes, which are much faster than random writes on hard disks and still cheaper on SSDs.
- Log records are small compared with whole pages.
- Many transactions can share one disk flush: **group commit** batches the commit records of concurrent transactions into one `fsync`.

### Crash recovery

```mermaid
flowchart LR
    C["crash"] --> A["analysis: read log from last checkpoint, find active and committed transactions"]
    A --> R["redo: reapply logged changes to pages that are older than the log record"]
    R --> U["undo: roll back transactions without a commit record"]
    U --> O["open for traffic"]
```

A **checkpoint** writes dirty pages and records a position in the log from which recovery must start. Frequent checkpoints shorten recovery but write more; infrequent ones write less but make recovery after a crash longer.

### Log sequence numbers

Each log record has an increasing **LSN** (log sequence number); each page records the LSN of the last change applied to it. Redo skips records whose LSN is not greater than the page's LSN, which makes recovery **idempotent**: crashing during recovery and running it again is safe.

## Disk-resident versus memory-resident databases

| | Disk-resident (PostgreSQL, MySQL) | Memory-resident (Redis, in-memory engines) |
|---|---|---|
| Primary copy | on disk; memory is a cache of pages | in memory; disk is for recovery |
| Durability | WAL plus data files | append-only log (Redis AOF) and/or snapshots (RDB) |
| Size limit | disk | RAM |
| Restart | replay the WAL tail since the last checkpoint | load a snapshot, replay the log: slower for large data sets |

In-memory databases are fast because they avoid encoding data into disk pages, not merely because they avoid reading from disk (the OS cache already keeps hot pages in memory for a disk-resident database).

## The hard parts

**fsync really matters.** A write to a file normally lands in the operating system's page cache. Only `fsync` (or `O_DSYNC`) forces it to stable storage. Some disks also have volatile write caches that must be flushed. A configuration that skips syncing (`fsync = off`, `innodb_flush_log_at_trx_commit = 0` or `2`, Redis `appendfsync no`) trades durability for speed: a crash or power loss loses recent commits.

**fsync errors are hard to handle.** In 2018 PostgreSQL developers found that on Linux, after a failed `fsync`, the kernel could discard the dirty pages and a retried `fsync` would report success, silently losing data. PostgreSQL now treats an `fsync` failure as fatal and recovers from the WAL (the `data_sync_retry` setting, off by default).

**Torn pages.** A crash during a page write can leave a page half old and half new, because the disk's atomic write unit (often 512 bytes or 4 KB) is smaller than the database page. PostgreSQL writes a full image of each page into the WAL the first time it changes after a checkpoint (`full_page_writes`); InnoDB uses a doublewrite buffer. Checksums detect torn or corrupted pages.

**Durability across machines.** A local fsync survives a crash, not a dead disk. For media failures you need the WAL **shipped** to replicas (streaming replication) or **archived** with periodic base backups, allowing point-in-time recovery. The same log is the basis of replication and change data capture: one append-only log, three uses.

## Engineering scenario

A team set `synchronous_commit = off` in PostgreSQL to cut commit latency from 4 ms to 0.5 ms "because we have replicas". After a power loss in one zone, the primary lost the last 200 ms of acknowledged transactions, and asynchronous replicas were further behind. About 1,100 orders that customers saw confirmed were gone. The setting was restored for the orders database and kept for a clickstream database where losing a fraction of a second is acceptable. Durability settings should be chosen per data class.

## Common mistakes

- Believing that "written" means "durable" without `fsync`.
- Relying on replication alone and having no backups: replication copies `DROP TABLE` too.
- Long checkpoint intervals without measuring recovery time.
- Disabling `full_page_writes` or the doublewrite buffer on storage that does not guarantee atomic page writes.

## Interview questions

??? question "What is a write-ahead log, and why is it called write-ahead?"
    An append-only log of changes that is written to disk before the data pages change. Commits wait only for the sequential log flush; pages are written later. After a crash, the log is replayed to redo committed changes and undo uncommitted ones. **Follow-up:** "Why not write the pages directly?" Many random writes per commit, and a crash in the middle leaves an inconsistent mix.

??? question "What is the difference between system failure and media failure?"
    A system failure loses memory but not disk, so the WAL on disk recovers it. A media failure loses the disk, so you need a backup plus archived WAL, or a replica on another machine.

??? question "How does group commit improve throughput?"
    Concurrent transactions append their commit records, and one `fsync` makes all of them durable together. Throughput rises with concurrency; each commit's latency may rise slightly while it waits for the batch.

## Exercises

1. Find the durability settings of a database you use (`synchronous_commit`, `innodb_flush_log_at_trx_commit`, `appendfsync`). What can be lost in a power failure?
2. Explain why WAL redo must be idempotent, and how LSNs achieve it.

## Summary

Transaction failures need undo, system failures need redo from the log, media failures need replicas or backups with archived logs. The WAL makes commits durable with one sequential, append-only flush; pages are written lazily; checkpoints bound recovery time. fsync, torn pages and log shipping decide whether durability is real.
