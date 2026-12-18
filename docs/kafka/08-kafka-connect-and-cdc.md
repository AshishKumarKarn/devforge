---
level: Senior
summary: Kafka Connect workers, connectors, tasks, converters and single message transforms, source and sink delivery guarantees, change data capture with Debezium from a database log, the outbox event router, an idempotent CDC sink shown with a runnable model, and the operational traps of replication slots.
objectives:
  - Explain how Connect moves data in and out of Kafka and how it tracks progress
  - Set up change data capture and the outbox pattern with Debezium
  - Build sinks that stay correct under redelivery
related: [microservices/06-sagas-and-the-outbox-in-code.md, kafka/06-retention-and-compaction.md, hld/00-foundations/18-microservice-data-patterns/index.md]
refs: [kafka-connect44, debezium-postgres, debezium]
---
# Kafka Connect and change data capture

## Connect in one picture

Kafka Connect is a framework for moving data between Kafka and other systems **without writing consumers and producers**. You run a cluster of **workers** and submit **connectors** as JSON through a REST API; each connector runs as one or more **tasks** spread over the workers.

```mermaid
flowchart LR
    DB[("PostgreSQL")] --> SRC["source connector: Debezium"]
    SRC --> CV1["converter: JSON or Avro"]
    CV1 --> K[("Kafka topics")]
    K --> CV2["converter"]
    CV2 --> SMT["single message transforms"]
    SMT --> SNK["sink connector: Elasticsearch, S3, JDBC"]
    SNK --> ES[("search index")]
```

- **Converters** turn records into bytes and back (JSON, Avro or Protobuf with a schema registry).
- **Single message transforms (SMTs)** make small per-record changes: rename fields, route to another topic, extract a key. Anything heavier belongs in Kafka Streams.
- Progress is stored in Kafka: source connectors keep **source offsets** (for Debezium, the database log position) in a Connect topic; sink connectors use ordinary **consumer group** offsets.
- Failed records can go to a **dead letter queue** (`errors.tolerance=all`, `errors.deadletterqueue.topic.name`) instead of stopping the task.

## Change data capture with Debezium

Polling a table for changes (`WHERE updated_at > ?`) misses deletes and intermediate updates and loads the database. **Log-based CDC** reads the database's own write-ahead log (PostgreSQL logical replication, the MySQL binlog), so every committed insert, update and delete becomes an event, in commit order.

```mermaid
sequenceDiagram
    autonumber
    participant App as Order service
    participant DB as PostgreSQL
    participant DZ as Debezium source task
    participant K as Kafka
    participant OS as Connect offsets topic
    participant S as Sink
    DZ->>DB: initial snapshot of the included tables
    DZ->>K: read events for every existing row
    App->>DB: commit a transaction
    DB-->>DZ: change from the replication slot, with its log position
    DZ->>K: change event with before, after, op and source position
    DZ->>OS: periodically, the last published log position
    DZ->>DB: confirm the position so the slot can release old log
    K->>S: change events in order per key
    Note over DZ,OS: after a crash the task restarts from the stored position, so recent events are published again
```

A Debezium PostgreSQL connector, submitted to the Connect REST API:

```json
{
  "name": "orders-cdc",
  "config": {
    "connector.class": "io.debezium.connector.postgresql.PostgresConnector",
    "plugin.name": "pgoutput",
    "database.hostname": "orders-db",
    "database.port": "5432",
    "database.user": "debezium",
    "database.password": "${file:/secrets/db.properties:password}",
    "database.dbname": "orders",
    "topic.prefix": "orders",
    "table.include.list": "public.orders,public.outbox",
    "slot.name": "orders_cdc",
    "transforms": "outbox",
    "transforms.outbox.type": "io.debezium.transforms.outbox.EventRouter",
    "transforms.outbox.route.by.field": "aggregatetype",
    "transforms.outbox.table.field.event.key": "aggregateid"
  }
}
```

- The password comes from a **config provider**, never inline JSON that ends up in the Connect config topic.
- The **outbox event router** turns rows of an `outbox` table into clean domain events: routed to a topic per aggregate type, keyed by aggregate id. That is the relay half of the [outbox pattern](../microservices/06-sagas-and-the-outbox-in-code.md), with no polling code to write.

## Sinks must be idempotent

Connect gives **at-least-once** delivery: step 9 in the diagram means duplicates after any restart. A sink that applies change events must therefore tolerate replays, and the source log position makes that easy:

```java title="CdcApplier.java"
import java.util.*;

/** A sink applying change events: idempotent by source position, so connector restarts and replays cannot corrupt the copy. */
public class CdcApplier {
    enum Op { SNAPSHOT_READ, CREATE, UPDATE, DELETE }
    record Change(Op op, String id, String after, long lsn) {}   // lsn: position in the source database's write-ahead log

    final Map<String, String> table = new TreeMap<>();
    final Map<String, Long> appliedLsn = new HashMap<>();
    int skipped = 0;

    void apply(Change c) {
        long last = appliedLsn.getOrDefault(c.id(), -1L);
        if (c.lsn() <= last) { skipped++; return; }          // already applied: a replay after a restart
        if (c.op() == Op.DELETE) table.remove(c.id()); else table.put(c.id(), c.after());
        appliedLsn.put(c.id(), c.lsn());                     // in a database, store this in the same transaction as the row
    }

    public static void main(String[] args) {
        CdcApplier sink = new CdcApplier();
        List<Change> stream = List.of(
            new Change(Op.SNAPSHOT_READ, "p1", "Laptop 55000", 100),
            new Change(Op.SNAPSHOT_READ, "p2", "Phone 20000", 100),
            new Change(Op.UPDATE, "p1", "Laptop 52000", 120),
            new Change(Op.CREATE, "p3", "Tablet 30000", 130),
            new Change(Op.DELETE, "p2", null, 140));
        stream.forEach(sink::apply);
        System.out.println("after first pass: " + sink.table);

        // The connector crashed after publishing lsn 140 but before committing its source offset at 120:
        // on restart it re-reads from 120, so 120..140 arrive again, followed by new changes.
        List<Change> replay = List.of(stream.get(2), stream.get(3), stream.get(4),
            new Change(Op.UPDATE, "p3", "Tablet 28000", 150));
        replay.forEach(sink::apply);
        System.out.println("after replay:     " + sink.table + ", duplicates skipped " + sink.skipped);
    }
}
```

```text title="Output"
after first pass: {p1=Laptop 52000, p3=Tablet 30000}
after replay:     {p1=Laptop 52000, p3=Tablet 28000}, duplicates skipped 3
```

The replayed events (positions 120 to 140) were skipped, and the delete was not undone by a replayed older update. In a JDBC sink the same idea is an upsert with a condition on a stored position or version column (`WHERE excluded.lsn > target.lsn`).

## Operational traps

- **Replication slots retain WAL.** If the connector is stopped for a day, PostgreSQL keeps a day of write-ahead log for the slot and the database disk can fill. Monitor slot lag, and drop slots of retired connectors.
- **Schema changes** in the source table flow into events; pair CDC with a schema registry and compatibility rules ([next lesson](09-schemas-and-evolution.md)).
- **Exposing internal tables** as events couples consumers to your schema. Prefer the outbox (designed events) over raw table CDC for integration between services; raw CDC suits replication into search and analytics.
- **Snapshots** of big tables take hours; plan incremental snapshots and the topic retention needed to hold them.

## Engineering scenario

A team paused its Debezium connector during a weekend migration and forgot to resume it. On Monday the primary database disk was at 92%: the replication slot had held 300 GB of WAL. Resuming the connector drained it within an hour, but the near-outage led to an alert on `pg_replication_slots` retained bytes and a runbook entry: pausing a CDC connector is a database operation, not just a Kafka one.

## Common mistakes

- Query-based polling where log-based CDC is available, losing deletes.
- Non-idempotent sinks under at-least-once delivery.
- Using SMTs for business logic.
- Secrets inline in connector JSON.
- Abandoned replication slots.

## Interview questions

??? question "Why use log-based CDC instead of polling the table?"
    It captures every committed change including deletes, in commit order, with low load on the database and low latency. Polling misses deletes and intermediate states and needs an indexed timestamp column.

??? question "How does Debezium relate to the outbox pattern?"
    The service writes its business change and an outbox row in one database transaction. Debezium reads the outbox inserts from the log and its outbox event router publishes them as events keyed by aggregate id, so publishing is reliable without dual writes or a polling relay.

??? question "What delivery guarantee does Kafka Connect give?"
    At-least-once by default: after a failure, sources republish from their last stored offset and sinks reprocess from their last committed consumer offset. Sinks must be idempotent; some source connectors also support exactly-once with transactional producers.

## Exercises

1. In `CdcApplier`, deliver the delete for `p2` **before** its update (out of order). What happens, and which ordering guarantee prevents it in practice?
2. Write the JDBC upsert statement for a sink table `products(id, name, price, lsn)` that ignores stale changes.

## Summary

Connect runs connectors and tasks on workers, with converters, SMTs and offsets stored in Kafka. Debezium turns a database's log into ordered change events and, with the outbox router, into clean domain events. Delivery is at-least-once, so sinks must be idempotent, and replication slots must be watched.
