---
level: Senior
priority: critical
objectives:
  - Explain pages, buffer pool, WAL and MVCC
  - Compare B+ trees with LSM trees
  - Design composite and covering indexes and read query plans
prereqs: [hld/06-databases/index.md]
related: [hld/06-databases/replication-sharding.md, core-java/07-collections/sorted-and-heaps.md]
refs: [pg-index, pg-btree, pg-explain, pg-wal, pg-mvcc, mysql-innodb]
---
# Storage engines, indexes and query plans

## Why internals help

"Add an index" is a guess, unless you know what is read from disk. Databases are programs that minimize page accesses. With that in mind, plans and index rules explain themselves.

## Inside a relational engine

```mermaid
flowchart TB
    Q["SQL"] --> P["parser, planner with statistics"] --> X["executor"]
    X --> BP["buffer pool: 8 or 16 KB pages in memory"]
    X --> W["WAL: append, fsync on commit"]
    BP <-->|"read on a miss, write dirty pages at checkpoint"| D["data files"]
    W -. "replay after crash" .-> D
    W -. "stream" .-> R["replicas"]
```

**Write-ahead log.** A commit must be durable. Writing all changed pages at random positions would be slow. So the engine appends a short record to a sequential log, syncs *that*, and writes pages later. After a crash, replay restores them. The same log feeds replication and CDC. One mechanism serves three purposes.

**MVCC.** Writers create a new version, and readers see the version matching their snapshot. *Readers do not block writers, and vice versa.* The price is old versions. A transaction left open for hours prevents their cleanup, and tables and indexes bloat. Monitor the oldest transaction.

## B+ tree

!!! tip "Deep dive"
    Splits, crash safety, copy-on-write variants and a full comparison with LSM trees: [B-trees](../00-foundations/06-storage-engines/06-b-trees.md). For analytics workloads, see [column-oriented storage](../00-foundations/06-storage-engines/07-column-oriented-storage.md).

![B+ tree with a root, inner pages and linked leaves](../../assets/diagrams/bplus-tree.svg)

- A node is a page with **hundreds** of keys. With fan-out 300, three levels address 27 million entries and four levels 8 billion. The upper levels are in memory, so a lookup usually costs one or two disk reads.
- Data (or row pointers) are **only in the leaves**, which are linked. So range scans read neighbouring pages. A plain *B-tree* also stores data in inner nodes, which reduces fan-out.
- Why not a binary tree? Its height would be about 30 for a billion entries, meaning 30 random reads.

## LSM tree

Used by Cassandra, RocksDB, ScyllaDB and HBase. Writes go to a log and a sorted table in memory, which is flushed as an immutable sorted file. Background **compaction** merges files.

```mermaid
flowchart LR
    W["write"] --> L["commit log"]
    W --> M["memtable, sorted"]
    M -->|"full: flush"| S0["SSTable"]
    S0 -->|"compaction"| S1["larger SSTables"]
    R["read"] --> M
    R --> B["Bloom filter per file"] --> S0
    B --> S1
```

| | B+ tree | LSM tree |
|---|---|---|
| Write | page update in place, random | sequential, batched |
| Read | one path | several files, reduced by Bloom filters |
| Range scan | very good | good, needs merging |
| Weak point | write-heavy loads, page splits | compaction consumes I/O, latency peaks |
| Deletion | direct | **tombstones**, removed later |

A queue in Cassandra is an anti-pattern for that reason: reads must skip masses of tombstones.

## Index design

### Composite indexes and the leftmost prefix

`INDEX (customer_id, status, created_at)` is sorted like a phone book: first by customer, then status, then time.

| Condition | Uses the index? |
|---|---|
| `customer_id = 7` | yes |
| `customer_id = 7 AND status = 'OPEN' ORDER BY created_at` | fully, without sorting |
| `customer_id = 7 AND created_at > ?` | first column for the search, the rest only as a filter |
| `status = 'OPEN'` | not efficiently |

**Rule: equality, then sort, then range.** After the first range column, later columns cannot narrow the search.

### Other kinds

- **Covering** (`INCLUDE` in PostgreSQL): all needed columns are in the index, so an *index-only scan* avoids the table.
- **Partial**: `WHERE status = 'PENDING'` indexes only the 0.1% of interesting rows. Ideal for work queues.
- **Expression**: `lower(email)`.
- **GIN** for arrays, JSON and full text; **GiST** for geometry and ranges; **BRIN** for huge, naturally ordered tables.
- **Hash**: equality only.

Every index costs memory and slows writes. Remove unused ones (`pg_stat_user_indexes`).

### Why an index is not used

A function on the column (`date(created_at) = ...`), implicit type conversion, a leading wildcard, low selectivity (if 40% of rows match, a sequential scan is cheaper), or outdated statistics.

## Reading a plan

```text
EXPLAIN (ANALYZE, BUFFERS)
Limit (actual time=812.4..812.5 rows=20)
  -> Sort (actual time=812.4..812.4 rows=20)  Sort Method: top-N heapsort
       -> Seq Scan on orders (actual time=0.02..640.1 rows=1204331)
            Filter: (customer_id = 7)   Rows Removed by Filter: 38795669
            Buffers: shared hit=1200 read=498000
```

Check in this order: (1) estimated against actual rows; a large deviation means wrong statistics and therefore wrong decisions. (2) Rows read against rows returned: here 40 million for 20. (3) Buffers read. The solution is `(customer_id, created_at DESC)`, after which 20 entries are read directly in order.

| Join | Good if |
|---|---|
| Nested loop | few outer rows, inner index |
| Hash join | large, unsorted, equality |
| Merge join | both sides sorted |

## Engineering scenario: the index that stopped the shop

`CREATE INDEX` on a table of 200 million rows blocked writes for 14 minutes. In PostgreSQL use `CREATE INDEX CONCURRENTLY`, which takes longer but does not block writes, and check afterwards that the index is valid. Also set `lock_timeout` for all migrations: an `ALTER TABLE` waiting behind a long query blocks all *following* queries too.

## Interview questions

??? question "Why B+ tree and not hash index by default?"
    Hash answers only equality. A B+ tree also supports ranges, sorting, prefixes and min/max, at three or four page accesses, mostly in memory. The difference for single lookups is small, the flexibility large.

??? question "Random UUID as primary key: what is the problem?"
    Inserts hit random leaves. Once the index exceeds memory, each insert requires a read, pages split and stay half empty, and the WAL grows through full-page images. Time-ordered IDs (UUIDv7, Snowflake) insert on the right edge. The opposite problem, a hot right edge, only matters at very high rates or in distributed stores.

??? question "Query slow although the index exists. How do you proceed?"
    `EXPLAIN (ANALYZE, BUFFERS)` with real parameters. Estimation errors, filter after range, many table accesses, poor selectivity? Check statistics, then the index order or covering columns. Also consider waiting for locks, which does not appear in the plan.

## Exercises

1. Design indexes for: last 20 orders of a customer; open orders older than an hour; revenue per day. Which need the table?
2. Calculate fan-out and height for 2 billion entries with 8 KB pages and 24 bytes per entry.

## Summary

Databases save page accesses. WAL makes commits sequential, MVCC separates readers and writers. B+ trees favour reads, LSM trees writes. Index order: equality, sort, range. Verify with the plan.
