---
level: Senior
priority: critical
summary: Memtables, SSTables, sparse indexes, compaction strategies, read, write and space amplification, with a working mini LSM tree.
objectives:
  - Explain the full write and read paths of an LSM tree
  - Compare size-tiered and leveled compaction and the three amplification factors
  - Implement a small LSM tree with memtable, SSTables, Bloom filters, tombstones and compaction
prereqs: [hld/00-foundations/06-storage-engines/01-bitcask.md]
related: [hld/00-foundations/06-storage-engines/04-skip-lists.md, hld/00-foundations/06-storage-engines/05-bloom-filters.md, hld/06-databases/storage-indexing.md]
refs: [bigtable, rocksdb, ddia, bitcask]
---
# SSTables and LSM trees

## From Bitcask to sorted files

Bitcask keeps every key in memory and cannot answer range queries, because its log is in write order. The fix: **keep the data on disk sorted by key**. A file of key-value pairs sorted by key, written once and never modified, is a **Sorted String Table (SSTable)**, a name from Google's Bigtable paper (2006). An engine built from SSTables plus an in-memory buffer is a **log-structured merge tree (LSM tree)**, a structure described by O'Neil and others in 1996. LevelDB, RocksDB, Cassandra, ScyllaDB, HBase and Bigtable all use it.

## Why sorted files help

| Property | Consequence |
|---|---|
| Sorted keys | a **sparse index** is enough: remember one key per block (for example every 4 KB), binary-search to the block, scan inside it |
| Sorted keys | **range scans** read consecutive blocks |
| Sorted keys | files can be **merged** like merge sort, in one sequential pass, even if they are larger than memory |
| Immutable | no locks for readers; safe to cache, copy and back up; easy to compress per block |

## Write path

```mermaid
flowchart LR
    W["write(k, v)"] --> WAL["1. append to WAL (durability)"]
    W --> MT["2. insert into memtable (sorted, in memory: skip list or tree)"]
    MT -->|"full: e.g. 64 MB"| IM["3. becomes immutable memtable"]
    IM -->|"flush, sequential write"| L0["4. new SSTable on disk (level 0)"]
    L0 -->|"background"| C["5. compaction merges SSTables into larger ones"]
```

1. Append the write to the **write-ahead log**, so it survives a crash.
2. Insert it into the **memtable**, a sorted in-memory structure, typically a [skip list](04-skip-lists.md) (LevelDB, RocksDB).
3. When the memtable reaches a size limit, freeze it and start a new one.
4. **Flush** the frozen memtable to disk as a new SSTable, sequentially. Its WAL segment can then be deleted.
5. **Compaction** merges SSTables in the background, dropping overwritten values and tombstones.

**Deletes** write a **tombstone**: a marker saying "this key is deleted as of now". It must survive until compaction has merged it with every older SSTable that might contain the key; otherwise the old value would reappear.

## Read path

```mermaid
flowchart TD
    R["read(k)"] --> M{"memtable?"}
    M -- found --> V["return (or tombstone means not found)"]
    M -- no --> I{"immutable memtables?"}
    I -- no --> S["SSTables, newest to oldest"]
    S --> B{"Bloom filter: may contain k?"}
    B -- "definitely not" --> NEXT["skip this file"]
    B -- maybe --> X["sparse index, then read one block (often cached)"]
    X -- found --> V
    X -- "not found" --> NEXT
```

The newest version wins, so the search stops at the first hit. Without help, a read for a missing key would touch every SSTable. Each SSTable therefore carries a [Bloom filter](05-bloom-filters.md), which answers "definitely not here" for most files with no disk access.

## SSTable layout

```text
[data block 1][data block 2] ... [data block n]   sorted key-value pairs, compressed per block
[filter block]                                     Bloom filter over all keys
[index block]                                      last key of each data block -> offset
[footer]                                           offsets of the filter and index blocks
```

## Compaction strategies

| | Size-tiered (STCS) | Leveled (LCS) |
|---|---|---|
| How | when several SSTables of similar size exist, merge them into one larger file | level L1, L2, ... each about 10× larger than the previous; within a level, files have non-overlapping key ranges; a file from Ln is merged into the overlapping files of Ln+1 |
| Write amplification | lower | higher (a key is rewritten roughly once per level, with fan-out) |
| Read amplification | higher: a key may be in many files | lower: at most one file per level |
| Space amplification | higher: needs room for a full merge; duplicates linger | lower: about 10% |
| Good for | write-heavy workloads, time series | read-heavy and update-heavy workloads |
| Used by | Cassandra default, HBase | LevelDB, RocksDB default, Cassandra option |

Cassandra also offers time-window compaction for time series, and recent Cassandra versions add unified compaction. RocksDB also offers universal (tiered) and FIFO compaction.

## The three amplifications

| Factor | Definition | LSM tree | B-tree |
|---|---|---|---|
| **Write amplification** | bytes written to disk / bytes written by the application | moderate to high (compaction rewrites data) | high for small updates (a whole page per change, plus WAL) |
| **Read amplification** | disk reads per query | higher (several files), reduced by Bloom filters and caches | low: one path from root to leaf |
| **Space amplification** | disk space / live data size | depends on compaction; leveled ≈ 1.1 | fragmentation, half-empty pages |

There is no free lunch (the "RUM conjecture": you can optimise for two of read, update and memory overheads at the expense of the third). LSM trees favour writes; B-trees favour reads.

## A working mini LSM tree

```java title="MiniLsm.java"
import java.util.*;

public class MiniLsm {
    static final String TOMBSTONE = "<tombstone>";

    /** An immutable sorted run: what a flushed memtable becomes on disk. */
    static final class SSTable {
        final int id;
        final String[] keys, values;
        final BitSet bloom = new BitSet(256);

        SSTable(int id, SortedMap<String, String> data) {
            this.id = id;
            keys = data.keySet().toArray(String[]::new);
            values = data.values().toArray(String[]::new);
            for (String k : keys) for (int h : hashes(k)) bloom.set(h);
        }
        static int[] hashes(String k) {
            int h1 = k.hashCode(), h2 = Integer.reverse(h1) * 31 + 7;
            return new int[] {Math.floorMod(h1, 256), Math.floorMod(h1 + h2, 256), Math.floorMod(h1 + 2 * h2, 256)};
        }
        boolean mightContain(String k) {
            for (int h : hashes(k)) if (!bloom.get(h)) return false;
            return true;
        }
        SortedMap<String, String> asMap() {
            TreeMap<String, String> m = new TreeMap<>();
            for (int i = 0; i < keys.length; i++) m.put(keys[i], values[i]);
            return m;
        }
        SortedMap<String, String> subMap(String from, String to) { return asMap().subMap(from, to); }
        String find(String k) {
            int i = Arrays.binarySearch(keys, k);         // sorted: binary search (real files use a sparse index)
            return i >= 0 ? values[i] : null;
        }
        @Override public String toString() {
            StringJoiner j = new StringJoiner(", ", "SST-" + id + " [", "]");
            for (int i = 0; i < keys.length; i++) j.add(keys[i] + "=" + values[i]);
            return j.toString();
        }
    }

    private final int memtableLimit;
    private final List<String> wal = new ArrayList<>();
    private TreeMap<String, String> memtable = new TreeMap<>();
    private final Deque<SSTable> sstables = new ArrayDeque<>();   // newest first
    private int nextId = 1;
    int filesRead;

    MiniLsm(int memtableLimit) { this.memtableLimit = memtableLimit; }

    void put(String k, String v) { wal.add("PUT " + k); memtable.put(k, v); maybeFlush(); }
    void delete(String k) { wal.add("DEL " + k); memtable.put(k, TOMBSTONE); maybeFlush(); }

    private void maybeFlush() {
        if (memtable.size() < memtableLimit) return;
        sstables.addFirst(new SSTable(nextId++, memtable));      // sequential write of a sorted run
        memtable = new TreeMap<>();
        wal.clear();                                              // flushed data no longer needs the WAL
    }

    String get(String k) {
        filesRead = 0;
        String v = memtable.get(k);
        if (v == null) {
            for (SSTable t : sstables) {                          // newest to oldest
                if (!t.mightContain(k)) continue;                 // Bloom filter: definitely not here
                filesRead++;
                if ((v = t.find(k)) != null) break;
            }
        }
        return TOMBSTONE.equals(v) ? null : v;
    }

    SortedMap<String, String> scan(String from, String to) {
        TreeMap<String, String> merged = new TreeMap<>();
        Iterator<SSTable> oldestFirst = sstables.descendingIterator();
        while (oldestFirst.hasNext()) merged.putAll(oldestFirst.next().subMap(from, to));
        merged.putAll(memtable.subMap(from, to));                 // newer versions overwrite older ones
        merged.values().removeIf(TOMBSTONE::equals);
        return merged;
    }

    void compact() {
        TreeMap<String, String> merged = new TreeMap<>();
        Iterator<SSTable> oldestFirst = sstables.descendingIterator();
        while (oldestFirst.hasNext()) merged.putAll(oldestFirst.next().asMap());
        merged.values().removeIf(TOMBSTONE::equals);              // safe: no older file remains
        sstables.clear();
        sstables.add(new SSTable(nextId++, merged));
    }

    public static void main(String[] args) {
        MiniLsm db = new MiniLsm(3);
        db.put("apple", "1"); db.put("cherry", "1"); db.put("banana", "1");   // flush -> SST-1
        db.put("apple", "2"); db.delete("banana"); db.put("date", "1");       // flush -> SST-2
        db.put("elder", "1"); db.put("apple", "3");                           // still in the memtable
        db.sstables.forEach(System.out::println);
        System.out.println("memtable " + db.memtable + ", WAL " + db.wal);
        for (String k : List.of("apple", "banana", "cherry", "fig"))
            System.out.println("get(" + k + ") = " + db.get(k) + "  SSTables read: " + db.filesRead);
        System.out.println("scan [a, e) = " + db.scan("a", "e"));
        db.compact();
        System.out.println("after compaction: " + db.sstables);
    }
}
```

```text title="Output"
SST-2 [apple=2, banana=<tombstone>, date=1]
SST-1 [apple=1, banana=1, cherry=1]
memtable {apple=3, elder=1}, WAL [PUT elder, PUT apple]
get(apple) = 3  SSTables read: 0
get(banana) = null  SSTables read: 1
get(cherry) = 1  SSTables read: 1
get(fig) = null  SSTables read: 0
scan [a, e) = {apple=3, cherry=1, date=1}
after compaction: [SST-3 [apple=2, cherry=1, date=1]]
```

Follow the output: `apple` is answered from the memtable without reading any file. `banana` finds a tombstone in SST-2, the newest file, and stops: the older value in SST-1 is never seen. A key that does not exist is usually rejected by every Bloom filter without reading a file. Compaction folds both SSTables into one and drops the tombstone, which is safe here only because no older file remains. (The newer `apple=3` is still in the memtable and wins on reads until it is flushed.)

## Engineering scenario

A Cassandra cluster storing sensor readings deleted data older than 30 days with explicit deletes. Reads of recent data slowed down month after month: each query scanned over hundreds of thousands of tombstones that size-tiered compaction had not yet purged (tombstones must also outlive `gc_grace_seconds` so that repairs cannot resurrect data). Switching to a TTL on insert plus time-window compaction meant whole SSTables expired at once and were dropped as files, with no tombstones to scan.

## Common mistakes

- Using many deletes, or queue-like access patterns (insert then delete), on an LSM store: tombstones accumulate.
- Ignoring compaction capacity: if compaction falls behind, read amplification and disk usage grow until writes are throttled.
- Leveled compaction for a write-heavy time series (too much rewriting), or size-tiered for a read-heavy workload.
- Forgetting that disk space must leave room for compaction to write its output before deleting its input.

## Interview questions

??? question "Walk through the write path and read path of an LSM tree."
    Write: append to the WAL, insert into the memtable; when it is full, flush it as an immutable SSTable; compact in the background. Read: memtable, then immutable memtables, then SSTables from newest to oldest, skipping files whose Bloom filter rules the key out, using the sparse index to read one block. **Follow-up:** "Why are writes fast?" They are sequential and batched; no in-place updates.

??? question "LSM tree or B-tree?"
    LSM: higher write throughput, better compression, good for write-heavy workloads, but compaction work, read amplification and less predictable latency. B-tree: predictable reads, each key in one place (simple transactions and locking), but random writes and page-level write amplification. Benchmark with your workload.

??? question "Why do tombstones exist, and when can they be removed?"
    In an append-only design, a delete cannot erase older copies in other files, so it writes a marker that hides them. It can be dropped only when compaction has merged it with every older file that might contain the key, and in replicated systems only after all replicas have seen it (otherwise a replica that missed the delete would resurrect the data during repair).

## Exercises

1. Add a sparse index to `SSTable`: keep every second key with its position and search inside the block.
2. Implement leveled compaction with two levels and count how often each key is rewritten.

## Summary

An LSM tree buffers writes in a sorted memtable, flushes them as immutable sorted SSTables and merges them in the background. Writes are sequential and fast; reads check newest data first and use Bloom filters and sparse indexes to avoid most disk reads. Compaction strategy trades write, read and space amplification.
