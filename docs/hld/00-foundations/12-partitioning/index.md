---
level: Senior
summary: Splitting data across nodes, by key range or hash, partitioning secondary indexes, rebalancing and routing requests.
objectives:
  - Navigate the partitioning topics
---
# Partitioning (sharding)

When data or write throughput outgrows one machine, it is split into **partitions** (shards, regions, ranges, vnodes, tablets: every system has its own word), each owned by one node and usually replicated. This group follows chapter 6 of *Designing Data-Intensive Applications*: how to split, how secondary indexes are split, how partitions move as the cluster changes, and how a request finds the right node. The practical sharding chapter is [Replication and sharding](../../06-databases/replication-sharding.md); placement by hashing is covered in [consistent and rendezvous hashing](../05-distributed-fundamentals/02-consistent-and-rendezvous-hashing.md).

<!-- topic-map -->
