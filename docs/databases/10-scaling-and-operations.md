---
level: Staff
priority: critical
summary: Running relational databases at scale, connection pool sizing with Little's law and the HikariCP formula, read replicas and read-your-writes, partitioning and when to shard, zero-downtime schema changes with expand and contract, online index builds, backups and point-in-time recovery, and the metrics that matter.
objectives:
  - Size connection pools from throughput and latency rather than guesses
  - Scale reads and data volume with replicas, partitioning and sharding
  - Change schemas and recover data without downtime
related: [hld/06-databases/replication-sharding.md, databases/08-postgresql-internals.md, databases/09-mysql-innodb-internals.md, hld/00-foundations/20-operating-at-scale/index.md]
refs: [hikari-pool-sizing, pg-createindex, pg-part, pg-pitr, mysql-online-ddl]
---
# Scaling and operations

## Connection pools: smaller than you think

A database does a limited amount of work at once (roughly its CPU cores plus whatever is waiting on disk). Beyond that, more connections add context switching, memory and lock contention, and **latency rises without more throughput**. Two ways to size a pool:

- **Little's law**: connections needed = queries per second × average time each query holds a connection.
- **HikariCP's starting formula**: `connections = ((core_count * 2) + effective_spindle_count)` for the database server, then measure.

```java title="PoolSizing.java"
public class PoolSizing {
    public static void main(String[] args) {
        double qps = 4_000, holdMs = 6;                                // measured: 4k queries/s, 6 ms each including network
        double busy = qps * holdMs / 1000;                             // Little's law: L = lambda * W
        System.out.printf("Little's law: %,.0f q/s x %.0f ms = %.0f connections busy on average%n", qps, holdMs, busy);
        System.out.printf("with headroom for bursts (x1.5): %.0f across ALL app instances%n", Math.ceil(busy * 1.5));

        int instances = 12;
        System.out.printf("per instance (%d instances): %.0f%n", instances, Math.ceil(busy * 1.5 / instances));

        int cores = 16, spindles = 1;                                  // SSD: count as 1
        System.out.println("HikariCP starting point for a 16-core server: " + (cores * 2 + spindles) + " connections in total");

        // Why "max = 200 per instance" hurts: the server queues internally anyway
        int configured = 200 * instances;
        System.out.printf("configured 200 per instance = %,d connections for a server that does about %d things at once%n", configured, cores * 2);
        // Simple model: work beyond capacity waits, plus per-connection overhead
        for (int conns : new int[]{20, 40, 80, 400, 2400}) {
            double capacity = cores * 2;
            double overhead = 1 + conns / 2000.0;                      // context switches and memory, rising slowly
            double throughput = Math.min(conns, capacity) / (holdMs / 1000) / overhead;
            double latency = conns <= capacity ? holdMs * overhead : holdMs * overhead * conns / capacity;
            System.out.printf("%5d active connections: throughput %,7.0f q/s, latency %6.1f ms%n", conns, throughput, latency);
        }
    }
}
```

```text title="Output"
Little's law: 4,000 q/s x 6 ms = 24 connections busy on average
with headroom for bursts (x1.5): 36 across ALL app instances
per instance (12 instances): 3
HikariCP starting point for a 16-core server: 33 connections in total
configured 200 per instance = 2,400 connections for a server that does about 32 things at once
   20 active connections: throughput   3,300 q/s, latency    6.1 ms
   40 active connections: throughput   5,229 q/s, latency    7.7 ms
   80 active connections: throughput   5,128 q/s, latency   15.6 ms
  400 active connections: throughput   4,444 q/s, latency   90.0 ms
 2400 active connections: throughput   2,424 q/s, latency  990.0 ms
```

The model is crude, but the shape is real: once active connections exceed what the server can execute, throughput flattens or falls while latency grows linearly. Put the queue **in the application pool** (where you can time out and shed load) rather than inside the database. Total connections across every instance, plus migrations and admin tools, must stay below the server limit (`max_connections`). With many instances, add a pooler (PgBouncer, ProxySQL, RDS Proxy).

## Read replicas and read-your-writes

Replicas scale reads, but replication is usually asynchronous, so a user who just saved something may not see it on a replica. Options:

- read from the **primary** for a short window after the user's own write (sticky session or a "last write" timestamp);
- wait until the replica has applied the user's write position (MySQL `WAIT_FOR_EXECUTED_GTID_SET`; PostgreSQL 19's `WAIT` command, or checking replay LSN);
- route only tolerant reads (reports, listings) to replicas.

Monitor replica lag and remove lagging replicas from rotation.

## Partitioning

Splitting one table into partitions by range (time), list (region) or hash:

| Benefit | Detail |
|---|---|
| **partition pruning** | queries with the partition key read only matching partitions |
| **cheap retention** | drop or detach an old month instead of deleting millions of rows |
| **smaller indexes and vacuum units** | maintenance per partition |

Costs: queries without the partition key scan all partitions; unique constraints must include the partition key; too many partitions slow planning. Partitioning stays on **one server**; it is not sharding.

## When to shard

Shard (split data across servers) only after vertical scaling, replicas, caching, partitioning and archiving run out, because sharding makes cross-shard joins, transactions, unique constraints and rebalancing your problem. Choose a shard key that keeps each request on one shard (tenant id, user id), avoid hot keys, and plan resharding from the start (many logical shards mapped onto fewer physical ones). Distributed SQL databases (CockroachDB, YugabyteDB, Spanner, Vitess for MySQL) handle some of this for you. Background in [replication and sharding](../hld/06-databases/replication-sharding.md).

## Zero-downtime schema changes

Use **expand and contract** so old and new application versions both work during a deployment:

```mermaid
flowchart LR
    E["1 expand: add new column, nullable"] --> W["2 deploy code writing both"]
    W --> B["3 backfill in small batches"]
    B --> R["4 deploy code reading new"]
    R --> C["5 contract: drop old column"]
```

Rules that keep migrations safe:

- Add columns as nullable or with a constant default (instant in PostgreSQL 11+ and MySQL 8 `ALGORITHM=INSTANT`); add `NOT NULL` after backfilling (PostgreSQL: add a `CHECK ... NOT VALID`, `VALIDATE` it, then set `NOT NULL`).
- Build indexes online: PostgreSQL `CREATE INDEX CONCURRENTLY` (slower, cannot run in a transaction, leaves an invalid index if it fails); MySQL online DDL (`ALGORITHM=INPLACE, LOCK=NONE`) or tools such as gh-ost and pt-online-schema-change for large tables.
- Never rename or drop a column the running code still uses.
- Backfill in batches with pauses, watching replica lag.
- Always set a lock timeout ([locking](07-locking-and-concurrency-control.md#table-level-locks-from-schema-changes)).

## Backups and recovery

- **Logical** dumps (`pg_dump`, `mysqldump`, `mysqlsh` dump utilities): portable, slow to restore at scale.
- **Physical** backups (`pg_basebackup`, pgBackRest, Percona XtraBackup, managed snapshots) plus **continuous log archiving** (WAL or binlog) give **point-in-time recovery**: restore the base backup, replay logs to just before the bad `DELETE`.
- Define RPO and RTO, **test restores regularly**, and keep backups in another account or region. A backup never restored is a hope, not a backup.

## What to monitor

| Area | Signals |
|---|---|
| load | QPS, active connections versus pool size, CPU, I/O wait |
| queries | top queries by total time, p95/p99 latency, slow log |
| contention | lock waits, deadlocks, blocked sessions |
| MVCC health | PostgreSQL dead tuples, autovacuum lag, `age(datfrozenxid)`; InnoDB history list length |
| replication | replica lag, slot lag |
| capacity | disk growth, buffer cache hit ratio, connections versus `max_connections` |

## Common mistakes

- Pool sizes chosen per instance without summing across the fleet.
- Reading from replicas without handling lag.
- Sharding before exhausting single-node options.
- Renaming columns in one deployment; non-concurrent index builds on large tables.
- Untested backups.

## Interview questions

??? question "How do you size a database connection pool?"
    From throughput and hold time with Little's law, sanity-checked against the server's real concurrency (about twice its cores plus effective disks), summed across all instances and kept under max_connections. Then measure; bigger pools usually increase latency, not throughput.

??? question "How would you add a NOT NULL column to a 500-million-row table without downtime?"
    Expand and contract: add it nullable (instant), deploy code writing it, backfill in batches, add and validate a CHECK constraint, set NOT NULL, then deploy code relying on it. Use lock timeouts throughout.

??? question "Partitioning versus sharding?"
    Partitioning splits a table inside one server for pruning, retention and maintenance. Sharding spreads data across servers for capacity, at the cost of cross-shard queries, transactions and rebalancing.

## Exercises

1. Using `PoolSizing`, find the pool size for 9,000 q/s at 4 ms across 30 instances.
2. Plan the migration to split `name` into `first_name` and `last_name` with zero downtime.

## Summary

Size pools by Little's law and server concurrency, keep the queue in the application and sum connections across the fleet. Scale reads with replicas while handling read-your-writes, partition for pruning and retention, and shard last. Change schemas with expand and contract, online index builds and lock timeouts. Back up with point-in-time recovery and test restores, and monitor queries, contention, MVCC health and replication.
