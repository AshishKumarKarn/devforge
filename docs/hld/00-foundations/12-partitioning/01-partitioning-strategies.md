---
level: Senior
priority: critical
summary: Key-range versus hash partitioning, compound keys, skewed workloads and how to relieve hot spots.
objectives:
  - Compare key-range and hash partitioning for range queries and load distribution
  - Use compound keys to get both even distribution and ordered access
  - Recognise hot spots and spread a hot key across partitions
related: [hld/06-databases/replication-sharding.md, hld/00-foundations/05-distributed-fundamentals/02-consistent-and-rendezvous-hashing.md, hld/00-foundations/12-partitioning/03-rebalancing-and-request-routing.md]
refs: [ddia, bigtable, ddb-pk, dynamo]
---
# Partitioning strategies and hot spots

## Goal

Spread data **and load** evenly. If partitioning is unfair, one partition (a **hot spot**) receives a disproportionate share and becomes the bottleneck: ten nodes doing the work of one. The two main approaches differ in whether they keep keys in order.

## Partitioning by key range

Each partition owns a **contiguous range** of keys, like the volumes of an encyclopaedia (A to Ce, Cf to Fz, and so on). Boundaries are chosen to fit the data, by an administrator or automatically.

```mermaid
flowchart LR
    K["keys sorted"] --> P1["partition 1: a .. f"]
    K --> P2["partition 2: g .. m"]
    K --> P3["partition 3: n .. s"]
    K --> P4["partition 4: t .. z"]
```

- **Strength**: keys are sorted within and across partitions, so **range scans** are efficient (all events of a sensor between two times).
- **Weakness**: some access patterns hit one partition. A key that starts with a timestamp sends **all of today's writes to one partition**, while the others sit idle.
- **Fix**: prefix the key with something that spreads writes (`sensor_id + timestamp`), accepting that a time range across all sensors becomes one query per sensor.
- **Users**: Bigtable, HBase, CockroachDB, TiKV, MongoDB range sharding.

## Partitioning by hash of key

Each partition owns a **range of hash values**. A good hash function makes skewed keys uniformly distributed.

```mermaid
flowchart LR
    K1["user:alice"] --> H["hash(key)"]
    K2["user:bob"] --> H
    K3["user:carol"] --> H
    H --> P1["partition 1: hashes 0 .. 2^62"]
    H --> P2["partition 2: 2^62 .. 2^63"]
    H --> P3["partition 3: 2^63 .. 3·2^62"]
    H --> P4["partition 4: 3·2^62 .. 2^64"]
```

- **Strength**: even distribution of keys and load.
- **Weakness**: adjacent keys are scattered, so **range queries must ask every partition**.
- **Users**: Cassandra, DynamoDB, Riak, Redis Cluster (hash slots), MongoDB hashed sharding.
- The hash function must be **stable across processes**: not Java's `Object.hashCode()` for arbitrary objects, nor a randomly seeded hash.

## Compound keys: the best of both

Cassandra's primary key shows the hybrid: the **first part** (the partition key) is hashed to choose the partition; the **remaining columns** (clustering columns) sort rows **within** the partition.

```text
PRIMARY KEY ((user_id), posted_at)
             ^ hashed: spreads users   ^ sorted inside each user's partition
```

"All posts by user 42 between Monday and Friday, newest first" is then a single-partition range scan, while users are spread evenly. DynamoDB's partition key plus sort key works the same way.

## Comparison

| | Key range | Hash | Compound (hash + sort) |
|---|---|---|---|
| Range scans | efficient | scatter to all partitions | efficient within one partition key |
| Even load | at risk with sequential keys | yes, for distinct keys | yes, across partition keys |
| Boundaries | adapt to data (split, merge) | fixed hash ranges or vnodes | hashed |
| Typical systems | HBase, Bigtable, CockroachDB | Riak, Redis Cluster | Cassandra, DynamoDB |

## Skew and hot keys

Hashing spreads **different keys**, but it cannot spread **one** key. If a celebrity posts and millions of reads and writes target their ID, all of them land on one partition.

Most databases do not fix this automatically; the application must:

1. **Split the hot key**: write to `celebrity_id#00` to `celebrity_id#99` (a random two-digit suffix). Writes spread across up to 100 partitions.
2. **Pay on read**: a read must query all 100 sub-keys and combine.
3. **Track which keys are split**: only the few hot keys deserve this; the bookkeeping is extra code.

Read hot spots are usually better handled by **caching or replicating** the hot item (many read replicas, a CDN, an in-process cache) than by splitting.

## Engineering scenario

An IoT platform stored readings in HBase with row keys `timestamp#device`. Ingest throughput hit the limit of a single region server, while the other 19 were idle: every new write targeted the region holding the latest timestamps. Switching to `hash(device) % 32 # device # timestamp` spread writes across 32 key prefixes. Queries for one device's history stayed single-range; dashboards querying "all devices in the last minute" now issue 32 parallel scans, which was acceptable.

## Common mistakes

- Monotonic keys (timestamps, auto-increment IDs) at the start of a range-partitioned key.
- Hashing and then needing range queries on the same key.
- Assuming hashing fixes a single hot key.
- Splitting every key "just in case", which makes every read a scatter-gather.

## Interview questions

??? question "Key-range or hash partitioning?"
    Key range keeps order, so range scans are cheap, but sequential keys create hot spots. Hash spreads load evenly but destroys order, so range queries go to all partitions. Compound keys hash one part and sort by the rest. **Follow-up:** "Which for a chat app's messages?" Partition by conversation ID (hashed), sort by message timestamp within it.

??? question "How do you handle a hot key?"
    For reads, cache or replicate it. For writes, split it with a suffix across N sub-keys and aggregate on read, tracking which keys are split. Rate limit if necessary.

## Exercises

1. Design the partition key for an order table queried by customer (recent orders) and by day (daily totals). What about the second query?
2. A metrics system writes 2 million points per second, keyed by metric name and time. Propose a key that avoids hot spots and keeps per-metric range scans.

## Summary

Key-range partitioning keeps order for range scans but risks hot spots; hash partitioning balances load but scatters ranges; compound keys combine them. No scheme fixes a single hot key: split it, cache it or replicate it.
