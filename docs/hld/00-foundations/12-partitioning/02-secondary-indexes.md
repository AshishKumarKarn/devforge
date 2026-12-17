---
level: Senior
summary: Local (document-partitioned) and global (term-partitioned) secondary indexes, scatter-gather reads and asynchronous index updates.
objectives:
  - Explain why secondary indexes do not map neatly onto partitions
  - Compare local and global secondary indexes for reads and writes
  - Choose between them, and design around asynchronous global indexes
prereqs: [hld/00-foundations/12-partitioning/01-partitioning-strategies.md]
related: [hld/06-databases/dynamodb.md, hld/06-databases/storage-indexing.md]
refs: [ddia, ddb-gsi, es-docs]
---
# Partitioning secondary indexes

## The problem

Partitioning by primary key works well when you look records up by that key. But applications also search by other attributes: all red cars, all orders of customer 9, all documents containing "raft". A **secondary index** maps a value to many records, and those records live in **many partitions**. Two designs exist.

## Local (document-partitioned) indexes

Each partition maintains an index **only of its own documents**.

```mermaid
flowchart TB
    Q["query: color = red"] --> P0 & P1 & P2
    subgraph P0["partition 0: cars 0..499"]
        I0["local index: red -> 191, 306"]
    end
    subgraph P1["partition 1: cars 500..999"]
        I1["local index: red -> 768"]
    end
    subgraph P2["partition 2: cars 1000..1499"]
        I2["local index: red -> none"]
    end
```

- **Write**: one partition: the one holding the document. Cheap, and the index is updated in the same local transaction.
- **Read**: the query must go to **all partitions** and merge the results (**scatter-gather**). The slowest partition sets the response time ([tail latency amplification](../02-scalability-and-qualities/03-performance-metrics.md#percentiles-not-averages)).
- **Used by**: MongoDB, Cassandra, Elasticsearch and Solr (per shard), Riak, VoltDB.

## Global (term-partitioned) indexes

One index covers all data, and the **index itself is partitioned**, by the indexed value (term).

```mermaid
flowchart TB
    W["write car 768, color = red"] --> D1["data partition 1"]
    W --> IR["index partition for terms a .. r: red -> 191, 306, 768"]
    Q["query: color = red"] --> IR
```

- **Read**: **one** index partition answers (or a few, for a range of terms).
- **Write**: one document write may update **several index partitions** (one per indexed term), possibly on other nodes. Keeping them in sync atomically would need a distributed transaction, so most systems update global indexes **asynchronously**: a read just after a write may not find the new document.
- The index can be partitioned by term (range scans on the term) or by hash of the term (even load).
- **Used by**: DynamoDB global secondary indexes (eventually consistent, usually propagated within a fraction of a second), Riak search, data-warehouse systems.

## Comparison

| | Local | Global |
|---|---|---|
| Index location | with the data, per partition | separate, partitioned by term |
| Write cost | one partition, synchronous | several partitions, usually asynchronous |
| Read cost | all partitions (scatter-gather) | one partition |
| Read-after-write | consistent | often stale for a moment |
| Best when | writes dominate, queries also filter by partition key, or few partitions | reads by the indexed attribute dominate |

**Avoiding scatter-gather with local indexes**: include the partition key in the query (`WHERE customer_id = 9 AND status = 'open'` hits one partition). That is why choosing the partition key around the main query matters more than adding indexes.

## Engineering scenario

A marketplace's listing service sharded listings by seller ID with local indexes. The "browse by category" page queried all 64 shards; p99 was governed by the slowest shard and reached 1.8 s during compactions. The team added a separate search index (Elasticsearch, fed through CDC) for category browsing: effectively a global, asynchronously updated index. Sellers' own listing pages stayed on the shard, single-partition and consistent.

## Common mistakes

- Assuming a global index is consistent with the base table immediately.
- Many secondary indexes on a write-heavy table in a store with global indexes (write amplification across partitions).
- Scatter-gather queries in hot paths with many partitions.

## Interview questions

??? question "Local versus global secondary indexes?"
    Local: each partition indexes its own data; writes touch one partition, reads must query all partitions. Global: the index is partitioned by term; reads hit one partition, writes may update several and are usually asynchronous. **Follow-up:** "Why is a DynamoDB GSI eventually consistent?" Updating it synchronously would need a cross-partition transaction on every write.

??? question "How do you avoid scatter-gather reads?"
    Choose the partition key so the main queries include it, use a global index or a separate search system for the other access patterns, or denormalise into a second table keyed by the other attribute.

## Exercises

1. Model a "followers" feature where you look up who a user follows and who follows a user. Local index, global index, or two tables?
2. Estimate the p99 of a scatter-gather over 50 partitions whose individual p99 is 20 ms and p99.9 is 120 ms.

## Summary

Local indexes keep writes cheap and consistent but make reads by the indexed value query every partition. Global indexes make those reads cheap but spread writes and are usually updated asynchronously. Design the partition key around the dominant query.
