---
level: Senior
priority: critical
summary: Kafka interview questions with model answers across partitions and ordering, producers, consumers and rebalances, replication and durability, exactly-once, compaction, Streams, Connect and schemas, operations, plus two design questions with diagrams.
objectives:
  - Answer the common Kafka interview questions precisely and with trade-offs
  - Defend a Kafka-based design under follow-up questions
related: [kafka/index.md, hld/08-messaging/kafka.md, microservices/12-microservices-interview-questions.md]
refs: [kafka-design44, kip-98, kip-848]
---
# Kafka interview questions

Answer with mechanism, default and trade-off. "Kafka guarantees ordering" is a weak answer; "per partition, by key hash, as long as the partition count is fixed and the producer is idempotent" is a strong one.

## Partitions and ordering

??? question "How do you choose the number of partitions?"
    From the throughput target (per-partition producer and consumer rates, measured), the maximum consumer parallelism needed, and growth over two to three years, because increasing later reorders keyed data. Avoid huge counts per broker: each partition costs memory, file handles and recovery time. See [the log lesson](01-the-log-partitions-and-keys.md).

??? question "A consumer group has 10 consumers but the topic has 6 partitions. What happens?"
    Six consumers each own one partition and four sit idle as hot standbys. More throughput needs more partitions, or a share group if order does not matter.

??? question "How would you handle a hot key?"
    Find it from per-partition metrics. If per-key order only matters at a finer grain, use a finer key. Otherwise split the heavy tenant to its own topic, or pre-aggregate before producing. More partitions do not help: one key always maps to one partition.

## Producers

??? question "What are the defaults of a current Java producer for durability?"
    `acks=all`, `enable.idempotence=true`, retries effectively unlimited, bounded by `delivery.timeout.ms` of 2 minutes, up to 5 in-flight requests with ordering preserved by sequence numbers, `linger.ms=5`. Read from `kafka-clients` 4.4.0 in [the producer lesson](02-producers-batching-acks-and-idempotence.md).

??? question "How do you increase producer throughput?"
    Larger batches (`linger.ms` 10 to 50, `batch.size` 64 to 256 KiB), compression (`zstd` or `lz4`), enough partitions to spread across brokers, async sends with callbacks, and one shared producer per application.

## Consumers

??? question "Explain at-least-once, at-most-once and exactly-once consumption."
    Commit after processing gives at-least-once (replays after a crash); commit before gives at-most-once (losses). Exactly-once needs the processing output and the offset to commit atomically: Kafka transactions for Kafka outputs, or offsets stored with the results in the same database transaction.

??? question "Your consumer group keeps rebalancing. What do you look at?"
    Processing time per poll against `max.poll.interval.ms` (reduce `max.poll.records`, add timeouts), session timeouts from GC pauses, frequent deploys (use static membership), and the assignor (cooperative or the KIP-848 protocol to avoid stop-the-world).

## Replication

??? question "How do you configure a topic so one broker failure loses no data and does not stop writes?"
    Replication factor 3, `min.insync.replicas=2`, producers with `acks=all`, unclean leader election off, replicas spread across racks or zones. See the [simulation](04-replication-isr-and-durability.md).

??? question "Why can a consumer not see a record the producer already wrote?"
    Consumers read only up to the high watermark (replicated to all ISR members), and `read_committed` consumers only up to the last stable offset. A slow follower or an open transaction holds them back.

## Exactly-once and transactions

??? question "Does enabling transactions make my database writes exactly-once?"
    No. Kafka transactions cover Kafka writes and consumer offsets. A database write in the handler needs idempotency (upsert by event id) or an outbox.

## Compaction, Streams, Connect, schemas

??? question "When would you use a compacted topic?"
    When consumers need the latest value per key rather than every event: reference data, changelogs for state stores, configuration. Expect several values per key and tombstones.

??? question "How does Kafka Streams scale and recover state?"
    Tasks follow input partitions and move between instances on rebalance. State lives in local stores backed by compacted changelog topics; a new owner restores from the changelog or promotes a standby replica.

??? question "How do you publish events reliably from a service that writes to PostgreSQL?"
    The outbox: write the business change and an outbox row in one transaction; Debezium reads the outbox from the write-ahead log and its event router publishes to Kafka. No dual writes.

??? question "What compatibility mode would you choose for a schema registry?"
    BACKWARD (or BACKWARD_TRANSITIVE if consumers replay history) when consumers upgrade first; FULL when deployment order cannot be controlled. Always give new fields defaults.

## Operations

??? question "What would you alert on?"
    Under-replicated, under-min-ISR and offline partitions, broker saturation, request latency, disk usage, and per-partition consumer lag in time plus progress, so "stuck" is caught separately from "behind".

## Design question: order events for many services

??? question "Design the event backbone for an e-commerce platform's order lifecycle."
    One `orders` topic keyed by order id (per-order order), 48 partitions sized for growth, RF 3, `min.insync.replicas=2`, Avro with BACKWARD_TRANSITIVE compatibility, 7-day retention plus tiered storage for 90-day replay. The order service publishes through an outbox with Debezium. Each consumer (payments, shipping, notifications, analytics) has its own group, idempotent handlers keyed by event id, a retry topic sized like the main topic and a DLT with an owner. A compacted `order-status` topic serves the current state for services that only need the latest status.

```mermaid
flowchart LR
    OS["order service"] --> DB[("orders and outbox tables")]
    DB --> DZ["Debezium outbox router"]
    DZ --> T[("orders topic, keyed by order id")]
    T --> PAY["payments group"]
    T --> SHIP["shipping group"]
    T --> NOTE["notifications group"]
    T --> KS["Streams app: latest status per order"]
    KS --> ST[("order-status, compacted")]
    SHIP --> RT[("shipping retry and dead letter topics")]
```

Follow-ups to expect: what happens when shipping is down for an hour (lag grows, retention covers it, alert on time lag); how a schema change rolls out (registry check, consumers first); how to replay for a new consumer (new group from earliest, or from tiered storage).

## Design question: exactly-once payments ledger

??? question "Build a pipeline that turns payment events into ledger entries with no duplicates and no losses."
    A consume-transform-produce loop with a stable `transactional.id` per instance, `read_committed` input, the input offsets sent to the transaction, and `read_committed` consumers of the ledger topic. If the ledger is a database instead, store the consumed offset in the same database transaction as the ledger rows and seek to it on start. Either way, the side effect and the offset commit atomically; walk through a crash between the write and the commit to prove it.

## Summary

Strong Kafka answers name the mechanism and the default, then the trade-off: per-partition order, idempotent producers and `acks=all` with `min.insync.replicas=2`, commit placement for delivery semantics, transactions that stop at Kafka's boundary, compaction as tables, and operations driven by replication and per-partition progress.
