---
level: Senior
priority: critical
summary: Pages, branching factor, splits, the WAL and latches, copy-on-write variants, and a full B-tree versus LSM-tree comparison.
objectives:
  - Explain how a B-tree finds, updates and inserts keys with page splits
  - Explain how B-trees stay crash-safe and concurrent
  - Compare B-trees and LSM trees and choose between them
related: [hld/06-databases/storage-indexing.md, hld/00-foundations/06-storage-engines/02-sstables-and-lsm-trees.md, hld/00-foundations/03-data-guarantees/02-durability-and-wal.md]
refs: [ddia, pg-btree, mysql-innodb, rocksdb]
---
# B-trees

## The idea

Introduced in 1970, the B-tree is the standard index of almost every relational database and many others. Like an [SSTable](02-sstables-and-lsm-trees.md) it keeps keys **sorted**, so it supports lookups and range scans. Unlike log-structured storage, it **updates in place**: the database is divided into fixed-size **pages** (traditionally 4 KB; 8 KB in PostgreSQL, 16 KB in InnoDB), read and written one page at a time.

![B+ tree with root, internal and leaf pages](../../../assets/diagrams/bplus-tree.svg)

## Structure

- One page is the **root**. Each page holds keys and references to child pages; each child covers the key range between two adjacent keys.
- Following references leads to a **leaf page**, which holds the values (or references to rows).
- The **branching factor** is the number of child references per page, typically several hundred.
- The tree is always **balanced**: every leaf is at the same depth, O(log n).

**Capacity is enormous at small depth.** With a branching factor of 500 and 4 KB pages, four levels address 500⁴ ≈ 6.25 × 10¹⁰ pages, about **256 TB**. Most lookups therefore read three or four pages, and the upper levels are almost always in memory.

In the common **B+ tree** variant, values live only in the leaves, internal pages hold only (possibly abbreviated) keys, which raises the branching factor, and leaves are linked to their siblings for fast range scans.

## Operations

| Operation | Steps |
|---|---|
| **Lookup** | from the root, follow the child whose range contains the key until a leaf |
| **Update** | find the leaf, change the value, write the page back; references stay valid |
| **Insert** | find the leaf; if there is room, add the key; if the page is **full**, **split** it into two half-full pages and add a key to the parent for the new page. A full parent splits too; a root split adds a level |
| **Delete** | remove the key; pages that become too empty may merge (many databases leave them and reclaim space later) |

```mermaid
flowchart TB
    subgraph before["insert 35 into a full leaf"]
        P1["parent: .. 20 | 50 .."] --> L1["leaf: 21 27 33 41 48 (full)"]
    end
    subgraph after["after the split"]
        P2["parent: .. 20 | 33 | 50 .."] --> L2["leaf: 21 27"]
        P2 --> L3["leaf: 33 35 41 48"]
    end
    before --> after
```

## Making it reliable

A split overwrites **several pages** (two children and the parent). A crash in the middle could leave an orphan page or a corrupted tree. Two techniques protect it:

- **Write-ahead log**: every change is appended to the [WAL](../03-data-guarantees/02-durability-and-wal.md) and flushed before the pages are modified; recovery replays it. Partially written pages are handled with full-page images (PostgreSQL) or a doublewrite buffer (InnoDB).
- **Latches** (short-lived locks on pages) let many threads read and modify the tree concurrently without seeing a half-split page.

**Copy-on-write B-trees** (LMDB, and the append-only designs of CouchDB) never overwrite a page: a modified page is written to a new location, and so are its ancestors up to a new root. No WAL is needed, and each root is a consistent snapshot, which makes snapshot isolation cheap.

## B-tree versus LSM tree

| | B-tree | LSM tree |
|---|---|---|
| Writes | in place: random writes, WAL plus page; small changes rewrite whole pages | sequential appends and background merges: usually higher write throughput |
| Reads | one path from root to leaf: fast and predictable | check memtable and several SSTables (Bloom filters help): slower |
| Write amplification | WAL + page writes + splits | compaction rewrites data several times, often lower overall |
| Space | fragmentation, half-empty pages | compresses better; space for compaction needed |
| Tail latency | predictable | compaction competes for disk bandwidth and can raise p99; if it falls behind, files pile up |
| Each key exists | in **exactly one place**: natural for range locks and transactions | in several files until compaction |
| Examples | PostgreSQL, MySQL InnoDB, Oracle, SQL Server, LMDB | RocksDB, LevelDB, Cassandra, ScyllaDB, HBase |

**Rule of thumb**: LSM trees tend to be faster for writes, B-trees for reads. Benchmarks are sensitive to workload; measure with yours. LSM engines also need monitoring of compaction backlog, because many do not throttle writes on their own when compaction falls behind.

## Engineering scenario

A table with a random UUID primary key in InnoDB (a clustered B-tree) slowed down as it grew past memory: each insert landed in a random leaf, which had to be read from disk, and frequent splits left pages half full. Switching to time-ordered keys (UUIDv7) made inserts append to the rightmost leaves, cut page splits dramatically and brought insert throughput back. Range scans by creation time became cheap as a bonus.

## Common mistakes

- Random keys as clustered primary keys in B-tree tables.
- Assuming LSM is always faster: read-heavy and latency-sensitive workloads often favour B-trees.
- Ignoring index bloat after mass deletes and updates.

## Interview questions

??? question "How does a B-tree handle an insert into a full page?"
    It splits the page into two half-full pages and inserts a separator key and a reference to the new page into the parent, which may split in turn; a root split increases the depth. The changes are logged in the WAL first so a crash cannot corrupt the tree. **Follow-up:** "Why is the tree shallow?" A branching factor of hundreds: four levels of 4 KB pages hold hundreds of terabytes.

??? question "B-tree or LSM tree for a write-heavy event store? For an OLTP database with range queries and transactions?"
    Write-heavy append workloads: LSM. Transactional OLTP with predictable reads and range locks: B-tree. Verify with a benchmark on real data and access patterns.

## Exercises

1. Compute the depth needed for 10 billion keys with a branching factor of 300.
2. Explain why a copy-on-write B-tree gives snapshot isolation almost for free.

??? success "Solution to exercise 1"
    300⁴ = 8.1 × 10⁹, slightly less than 10¹⁰, so 5 levels (300⁵ ≈ 2.4 × 10¹²).

## Summary

B-trees keep sorted keys in fixed-size pages, with a high branching factor and a balanced depth of three or four. Inserts split full pages; a WAL and latches keep the tree crash-safe and concurrent; copy-on-write variants avoid the WAL. Compared with LSM trees, they read faster and more predictably and keep each key in one place, at the cost of random writes.
