---
level: Senior
priority: critical
objectives:
  - Recall Kafka's structure, durability settings and consumer behaviour
  - Explain delivery semantics and idempotent consumers
related: [hld/08-messaging/kafka.md, hld/08-messaging/delivery-semantics.md, hld/08-messaging/index.md]
refs: [kafka, kafka-design, kafka42]
---
# Kafka in nine minutes

## Structure

- Topic → partitions (unit of order, parallelism, storage) → offsets.
- Key → partition by hash; same key, same order. Changing partition count remaps keys.
- Consumer group: each partition to exactly one member; members beyond partitions idle.
- Share groups (Kafka 4.2, production-ready): queue-like consumption, several consumers per partition, individual acknowledgements, no order guarantee.
- Metadata in KRaft (Raft); ZooKeeper removed in 4.0.

## Durability recipe

| Setting | Value |
|---|---|
| `replication.factor` | 3 |
| `min.insync.replicas` | 2 |
| `acks` | all |
| `enable.idempotence` | true (default since 3.0) |
| `unclean.leader.election.enable` | false |

## Consumers

- Disable auto-commit; commit **after** processing → at least once.
- `max.poll.interval.ms` exceeded → rebalance → duplicates. Smaller batches or pause partitions.
- Lag per partition, not just total.
- Poison messages: permanent errors to DLQ immediately; temporary to retry topics; systemic: pause.

## Semantics

| | |
|---|---|
| At most once | commit, then process |
| At least once | process, then commit |
| Exactly once (Kafka→Kafka) | transactions, `read_committed`, Streams `exactly_once_v2` |
| Exactly-once *effect* externally | at least once + idempotency (dedupe table in the same DB transaction, unique business keys, versions) |

## Sizing

partitions ≥ target throughput / per-consumer throughput, with headroom. Storage = rate × retention × RF.

## Rapid-fire questions

??? question "How do you keep per-customer order?"
    Customer ID as key, fixed partition count, idempotent producer, one processing lane per key in the consumer.

??? question "Why is Kafka fast?"
    Sequential appends, batching, compression, page cache, zero-copy, minimal per-message state.

??? question "What is the high watermark?"
    The offset up to which all in-sync replicas have the data; consumers only read below it.
