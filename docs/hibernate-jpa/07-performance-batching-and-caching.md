---
level: Staff
summary: Hibernate performance engineering, JDBC batching and why IDENTITY and unordered inserts defeat it, the pooled sequence optimiser, flushing and clearing in batch jobs, StatelessSession, read-only queries, the first-level, second-level and query caches and when each helps, statistics, and a runnable model of round trips.
objectives:
  - Configure batching for high-volume writes
  - Keep memory flat in long-running batch jobs
  - Decide when second-level caching helps and when it hurts
related: [hibernate-jpa/02-mapping-entities-and-identifiers.md, hibernate-jpa/04-fetching-and-the-n-plus-1-problem.md, databases/10-scaling-and-operations.md]
refs: [hibernate-guide, vlad-hibernate]
---
# Performance: batching and caching

## Round trips dominate

Most ORM slowness is the **number of statements**, not their individual speed: N+1 reads ([fetching](04-fetching-and-the-n-plus-1-problem.md)) and one-statement-per-row writes.

```java title="BatchMath.java"
public class BatchMath {
    public static void main(String[] args) {
        int rows = 10_000;
        double rttMs = 0.5;                                    // same-region database
        int allocation = 50;
        System.out.printf("inserting %,d rows, %.1f ms per round trip%n", rows, rttMs);
        row("IDENTITY (no batching possible)", rows, rttMs);
        row("SEQUENCE, batch_size not set", rows + rows / allocation, rttMs);
        row("SEQUENCE, batch_size=50", rows / 50 + rows / allocation, rttMs);
        row("SEQUENCE, batch_size=50, 2 tables unordered", rows + rows / allocation, rttMs);
        row("... with hibernate.order_inserts=true", 2 * (rows / 2 / 50) + rows / allocation, rttMs);
    }
    static void row(String name, int trips, double rtt) {
        System.out.printf("%-46s %,7d round trips  %,8.0f ms%n", name, trips, trips * rtt);
    }
}
```

```text title="Output"
inserting 10,000 rows, 0.5 ms per round trip
IDENTITY (no batching possible)                 10,000 round trips     5,000 ms
SEQUENCE, batch_size not set                    10,200 round trips     5,100 ms
SEQUENCE, batch_size=50                            400 round trips       200 ms
SEQUENCE, batch_size=50, 2 tables unordered     10,200 round trips     5,100 ms
... with hibernate.order_inserts=true              400 round trips       200 ms
```

The "two tables unordered" line is the classic surprise: persisting parent, child, parent, child alternates statements, and a JDBC batch only groups **identical** consecutive statements, so each batch holds one row. `hibernate.order_inserts` and `hibernate.order_updates` sort pending statements by entity type.

## Batch configuration

```properties
spring.jpa.properties.hibernate.jdbc.batch_size=50
spring.jpa.properties.hibernate.order_inserts=true
spring.jpa.properties.hibernate.order_updates=true
# entities with @Version: batched updates need the driver to report per-row counts (modern drivers do)
```

Plus: `SEQUENCE` ids (observed: 60 inserts needed only 2 sequence calls with the default pooled optimiser), and for MySQL Connector/J `rewriteBatchedStatements=true` to turn batches into multi-row INSERTs.

## Batch jobs: flush, clear, or go stateless

Every entity loaded or persisted stays in the persistence context with its snapshot until the context ends. A job importing a million rows in one transaction keeps a million objects and dirty-checks all of them at every flush (auto flush before each query makes this quadratic).

```java
for (int i = 0; i < records.size(); i++) {
    em.persist(toEntity(records.get(i)));
    if (i % 50 == 49) { em.flush(); em.clear(); }      // write the batch, release memory
}
```

Alternatives:

- **`StatelessSession`**: no persistence context, no dirty checking, no cascades or lazy loading; `insert`/`update` go straight to JDBC (batched with `jdbc.batch_size`). Ideal for imports and exports.
- Chunked transactions (Spring Batch chunks) so a failure retries a chunk, not the whole job.
- Bulk JPQL or SQL (`INSERT ... SELECT`, `UPDATE ... WHERE`) when the logic fits in the database.

## Reads: lighter options

- `@Transactional(readOnly = true)` and the `org.hibernate.readOnly` query hint: entities are loaded without snapshots and not dirty-checked.
- DTO projections for read models.
- Fetch size (`hibernate.jdbc.fetch_size`) and streaming (`getResultStream()`) for large result sets.

## The three caches

| Cache | Scope | Default | Helps when |
|---|---|---|---|
| **First-level** | one persistence context | always on | repeated access to the same rows within a transaction |
| **Second-level** | the `SessionFactory`, across transactions and (with a distributed provider) nodes | off; needs a provider (JCache with Caffeine, Ehcache, Infinispan, Hazelcast) and `@Cache` on entities | read-mostly reference data loaded by id (countries, product catalogue, configuration) |
| **Query cache** | result ids of a query with given parameters | off; per query | rarely changing queries; invalidated whenever **any** involved table changes |

The second-level cache stores entity data by id, so it helps `find()`, association loading and batch fetching, not arbitrary queries. Costs: memory, stale data across services that write the same tables directly, and cluster invalidation. Usually an application-level cache of DTOs ([cache patterns](../hld/00-foundations/04-building-blocks/02-cache-patterns.md)) is simpler and more effective.

## Measure

- `hibernate.generate_statistics=true` (development or sampled): statements prepared, entities loaded, flushes, cache hits.
- Slow query logging: `hibernate.log_slow_query` (milliseconds threshold, Hibernate 6.2+).
- Statement count assertions in tests; tracing in production (one span per SQL statement makes N+1 obvious).

## Common mistakes

- `batch_size` set but IDENTITY ids, or inserts of several entity types without `order_inserts`.
- One giant transaction for a batch import.
- Second-level caching write-heavy entities.
- Query cache on frequently changing tables.
- Benchmarking with SQL logging on to the console.

## Interview questions

??? question "Why might JDBC batching not happen even with batch_size configured?"
    IDENTITY generation forces immediate inserts; interleaved statements for different tables break batches unless order_inserts and order_updates are set; and some drivers need options such as rewriteBatchedStatements to send real multi-row batches.

??? question "How do you process a million rows with JPA?"
    Chunked transactions with periodic flush and clear, or a StatelessSession with JDBC batching, or set-based SQL in the database; stream reads with a fetch size; never one persistence context holding all rows.

??? question "When is the second-level cache useful?"
    For read-mostly entities loaded by id across many transactions, when all writes go through Hibernate. Not for write-heavy data or data changed by other systems.

## Exercises

1. Using `BatchMath`, compute the effect of a 5 ms round trip (cross-region database) on the IDENTITY case.
2. Rewrite an import loop to use a `StatelessSession` with batching.

## Summary

Statement count dominates ORM performance. Enable JDBC batching with SEQUENCE ids, ordered inserts and updates; flush and clear or use a StatelessSession in batch jobs; read with readOnly and projections. The first-level cache is per transaction; the second-level cache suits read-mostly entities loaded by id; the query cache rarely pays off. Measure with statistics, slow-query logs and statement-count tests.
