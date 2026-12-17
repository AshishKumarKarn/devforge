---
level: Senior
summary: How databases store and find data on disk, from append-only logs to LSM trees, and the data structures that make them fast.
objectives:
  - Navigate the storage engine topics
---
# Storage engines

A database does two things: store data when you give it, and give it back when you ask. How it does that decides its write speed, read speed, space usage and recovery behaviour. This group follows the line of log-structured storage, from the simplest design (**Bitcask**: an append-only log with an in-memory index) to **SSTables and LSM trees** (the basis of Cassandra, RocksDB, LevelDB and Bigtable), and the data structures they rely on: **skip lists**, **Bloom filters** and **Merkle trees**. The B-tree alternative is covered in [Storage and indexing](../../06-databases/storage-indexing.md); durability through a write-ahead log is covered in [Durability and the WAL](../03-data-guarantees/02-durability-and-wal.md).

<!-- topic-map -->
