---
level: Senior
priority: critical
objectives:
  - Compare replication topologies and their anomalies
  - Choose a shard key and plan resharding
  - Distinguish vertical and horizontal partitioning
prereqs: [hld/06-databases/storage-indexing.md]
related: [hld/04-load-balancing/consistent-hashing.md, hld/07-distributed-systems/consistency-models.md, hld/07-distributed-systems/consensus.md]
refs: [pg-ha, pg-part, mysql-repl, dynamo, ddb-pk, spanner]
---
# Replication, partitioning and sharding

## Why two different things

**Replication** copies the *same* data to several nodes: for availability, read capacity and proximity. **Partitioning** divides *different* data among nodes: for write capacity and size. Large systems do both: each shard is replicated.

## Replication

| Topology | Writes | Advantage | Problem |
|---|---|---|---|
| **Single leader** | one node | no conflicts, simple | leader is the limit; failover |
| **Multi-leader** | one per region | local writes, survives region failure | **conflicts** |
| **Leaderless** | any, with quorum | high availability | conflicts, read repair, subtle consistency |

### Synchronous or asynchronous

```mermaid
sequenceDiagram
    participant C as Client
    participant L as Leader
    participant F1 as Follower 1, synchronous
    participant F2 as Follower 2, asynchronous
    C->>L: write
    L->>L: WAL fsync
    L->>F1: log record
    F1-->>L: durable
    L-->>C: committed
    L-->>F2: log record, later
```

- Asynchronous: fast, but acknowledged writes can be lost on failover.
- Synchronous to all: one slow follower stops everything.
- **Semi-synchronous or quorum**: wait for one or a majority. The usual compromise for important data.

### Lag anomalies

| Anomaly | Example | Remedy |
|---|---|---|
| Read-your-writes violated | saved profile, the page shows the old one | read from the leader for some seconds after a write, or only from replicas that have reached the write's log position |
| Non-monotonic reads | comment appears, disappears on reload | bind the user to one replica |
| Causality violated | answer visible before the question | same partition, or causal tokens |

Read replicas **do not help** with write load, and consume memory for the same hot data.

## Partitioning in one database

- **Vertical**: split columns. Move large, rarely read ones (`description`, `blob`) into a separate table. Hot rows get smaller, and more fit in memory.
- **Horizontal**: split rows, e.g. `PARTITION BY RANGE (created_at)` by month. Queries with a date read only matching partitions (*pruning*), and deleting old data means dropping a partition rather than a million-row `DELETE`.

This is still *one* server. **Sharding** places partitions on several servers.

## Sharding

!!! tip "Deep dive"
    Key-range versus hash partitioning, secondary indexes across shards, rebalancing schemes and request routing: [Foundations: Partitioning](../00-foundations/12-partitioning/index.md).

### Strategies

| Strategy | Advantage | Risk |
|---|---|---|
| **Hash of key** | even | no range queries |
| **Range** | range queries | hot spot at the end for time-based keys |
| **Directory** (tenant → shard) | complete control, large customers get their own | the directory must be available and cached |
| Geography | proximity, legal requirements | uneven |

### Choosing the key

A good shard key satisfies four conditions:

1. **High cardinality**: many different values.
2. **Even load**, not only even data.
3. **Contained in nearly every query**, so each touches one shard.
4. **Keeps together what is changed together**, so transactions stay local.

| System | Good | Bad, because |
|---|---|---|
| Multi-tenant SaaS | `tenant_id` | `created_at`: all writes on the last shard |
| Chat | `conversation_id` | `sender_id`: a conversation spans many shards |
| Orders | `customer_id` | `order_id`: "my orders" asks all shards |

Second access paths (orders by `seller_id`) need a second, asynchronously maintained copy, or a *global secondary index*.

### What sharding costs

- Joins and transactions across shards become difficult ([sagas](../09-distributed-transactions/index.md)).
- Unique constraints apply only within a shard. So use global IDs: Snowflake (time, machine, sequence) or UUIDv7.
- Fan-out queries suffer from the slowest shard.
- Every schema change, backup and restore happens n times.

### Resharding without downtime

```mermaid
flowchart LR
    A["1. Many logical shards from the start, e.g. 1024"] --> B["2. Copy logical shard to new node"]
    B --> C["3. Follow changes through the log"]
    C --> D["4. Compare, checksum"]
    D --> E["5. Stop writes briefly, catch up, switch map"]
    E --> F["6. Keep the old copy, then delete"]
```

With 1,024 logical shards on 8 machines, growth to 16 means moving 512 complete shards, without a new hash computation. This is the most important decision, and it costs almost nothing on day one.

### Hot shards

One customer produces 40% of the load. Options: own shard (directory), split its key (`tenant#0..15`) with fan-out on reading, cache in front, or limit it. *Isolate large customers before they notice the small ones, and vice versa.*

## Engineering scenario

A company sharded orders by `hash(order_id)`. Writes were even. But the most frequent query, "orders of this customer", went to all 64 shards, and its p99 was the slowest of 64. A year later they moved to `customer_id` with dual writing, backfill, shadow reads and comparison. It took seven months. *List queries by frequency before choosing the key.*

## Interview questions

??? question "When do you shard?"
    As late as possible: after indexes, caching, replicas, archiving, larger machines and functional splitting. Triggers: write rate near the limit of the largest affordable node, data size that makes maintenance and restore too slow, or blast radius. Prepare logical shards and global IDs earlier.

??? question "Leader fails. Describe the failover and its risks."
    Detect by missed heartbeats; select the most advanced replica; **fence the old leader** (revoke its lease, epoch number); promote; redirect clients. Risks: lost asynchronous writes, split brain, duplicate IDs, replicas that cannot follow the new leader, false alarms.

??? question "How do you resolve conflicts in multi-leader replication?"
    Best to avoid them: a home region per record. Otherwise: last write wins, which silently loses data and depends on clocks; merging by the application; CRDTs for counters and sets; or keep both versions and let the user choose.

## Exercises

1. Choose shard keys for Uber trips (queries by driver, passenger, city) and justify the main copy and secondary copies.
2. Write a plan for moving from one PostgreSQL to four shards in ten steps, with a way back at each one.

## Summary

Replicas for reads and availability, shards for writes and size. Name the lag anomaly and its remedy. The shard key follows the most frequent query, and logical shards make growth bearable.
