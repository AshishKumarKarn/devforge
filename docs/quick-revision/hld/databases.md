---
level: Senior
priority: critical
objectives:
  - Choose a database from access patterns
  - Recall index rules, isolation anomalies, replication and sharding trade-offs
related: [hld/06-databases/index.md, hld/06-databases/storage-indexing.md, hld/06-databases/replication-sharding.md, hld/06-databases/dynamodb.md]
refs: [pg-iso, pg-index, ddb-limits, mysql-innodb]
---
# Databases in twelve minutes

## Choosing

| Need | Choose |
|---|---|
| transactions, joins, unknown queries | PostgreSQL / MySQL |
| key access at any scale, predictable latency | DynamoDB-style key-value |
| very high write rate, time series per key | Cassandra / wide column |
| full text, facets | Elasticsearch / OpenSearch (fed from the source) |
| aggregations over billions of rows | column store |
| SQL with transactions across shards | Spanner / CockroachDB |
| files | object storage |

## Storage engines

| | B+ tree | LSM tree |
|---|---|---|
| writes | in place, random | sequential, batched |
| reads | one path | several files + Bloom filters |
| pain | page splits | compaction, tombstones |

WAL makes commits durable and sequential, feeds replicas and CDC. MVCC lets readers and writers not block each other; long transactions bloat.

## Index rules

- Composite index order: **equality, then sort, then range**.
- Covering index avoids table lookups; partial index for small subsets.
- Index not used: function on column, implicit cast, leading wildcard, low selectivity, stale statistics.
- Read plans with `EXPLAIN (ANALYZE, BUFFERS)`: estimated vs actual rows, rows removed, buffers read.

## Isolation

| Level | Still allows |
|---|---|
| Read Committed | non-repeatable reads, lost updates, write skew |
| Snapshot / Repeatable Read | write skew |
| Serializable | nothing (but aborts) |

Write skew: two transactions read the same condition and update different rows. Fix with serializable, `FOR UPDATE`, or a constraint.

## Replication

- Single leader (simple), multi-leader (conflicts), leaderless (quorums).
- Async: fast, may lose acked writes on failover. Semi-sync: one replica confirms.
- Lag anomalies: read-your-writes, monotonic reads, causality. Fix: read from leader after writes, track log position.

## Sharding

- Shard key: high cardinality, even load, in most queries, keeps transactions local.
- Hash (even, no ranges), range (ranges, hot tail), directory (control).
- Many logical shards from day one; global IDs; second access paths as async copies.
- Order before sharding: indexes, cache, replicas, bigger box, functional split, then shard.

## Rapid-fire questions

??? question "Why is a random UUID primary key slow in InnoDB?"
    The table is clustered by primary key, so random keys cause random page writes and splits. Use time-ordered IDs.

??? question "What does DynamoDB give per partition?"
    About 10 GB, 3,000 RCU and 1,000 WCU per second; hot keys need write sharding.

??? question "Read replicas for a write-heavy system?"
    They don't help writes; each replica replays every write.
