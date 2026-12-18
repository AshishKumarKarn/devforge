---
level: Senior
priority: critical
summary: One-page revision of Kafka, partitions and keys, producer defaults and idempotence, consumer commits and rebalances, replication and min ISR, transactions, compaction, Streams windows, Connect and CDC, schema compatibility, operations and Spring Kafka defaults.
related: [kafka/index.md, kafka/12-kafka-interview-questions.md, quick-revision/hld/kafka.md]
refs: [kafka-design44, spring-kafka]
---
# Kafka revision sheet

Versions: Apache Kafka 4.4.0 (KRaft only), Spring Kafka 4.2.1.

## Log, partitions, keys

- Order is per partition only. Key → murmur2 hash mod partitions; null key → sticky batches.
- Adding partitions remaps most keys (6 → 8 moved about 75%). Size partitions for 2 to 3 years up front.
- A hot key stays on one partition; fix with a finer key or a separate topic.
- Partitions are segment files; retention deletes whole closed segments by their newest timestamp.

## Producers (4.4.0 defaults)

- `acks=all`, `enable.idempotence=true`, retries unlimited within `delivery.timeout.ms` 120 s, `max.in.flight` 5 with order kept, `linger.ms` 5, `batch.size` 16 KiB, no compression.
- Idempotence: producer id plus per-partition sequence numbers; the broker drops duplicates from retries.
- Throughput: bigger batches, `linger.ms` 10 to 50, `zstd` or `lz4`, one shared producer.

## Consumers

- Defaults: auto-commit every 5 s, `auto.offset.reset=latest`, `max.poll.records` 500, `max.poll.interval.ms` 5 min, `session.timeout.ms` 45 s, `group.protocol=classic`.
- Commit after processing = at-least-once, so handlers must be idempotent. Commit before = at-most-once.
- Consumers above the partition count sit idle. KIP-848 (`group.protocol=consumer`) rebalances incrementally on the broker.
- Share groups: queue-style, per-record acknowledgement, no per-partition order.

## Replication

- RF 3, `min.insync.replicas=2`, `acks=all`, unclean leader election off, rack-aware replicas.
- Consumers read up to the high watermark. A leader stuck with only itself in the ISR rejects `acks=all` writes.

## Transactions

- `transactional.id` gives atomic writes across partitions plus offsets (`sendOffsetsToTransaction`).
- `read_committed` readers stop at the last stable offset. Covers Kafka only; use idempotency or an outbox for databases.

## Retention and compaction

- `delete`: 7 days default. `compact`: at least the newest record per key; the active segment is never cleaned; offsets keep gaps.
- Tombstone (null value) removed after `delete.retention.ms` (1 day). Bound deletion time with `max.compaction.lag.ms`.
- Tiered storage keeps old segments in object storage.

## Streams

- A library; tasks follow partitions; state in RocksDB, backed by compacted changelogs; `num.standby.replicas` 0 by default.
- Event-time windows close at end + grace; later records dropped. Defaults `at_least_once`, commit 30 s; `exactly_once_v2` commits every 100 ms.
- Stream-table joins need co-partitioned topics; re-keying creates repartition topics; check `describe()`.

## Connect, CDC, schemas

- Connect: workers, connectors, tasks, converters, SMTs; at-least-once, so sinks must be idempotent (check the source position).
- Debezium reads the write-ahead log; the outbox event router publishes designed events. Watch replication slot lag.
- Registry: 5-byte header with the schema id. BACKWARD (default) = consumers first; FORWARD = producers first; FULL = both. Every field gets a default; rename by expand and contract.

## Operations

- KRaft controllers (3 or 5) own the metadata log. No ZooKeeper since 4.0.
- Alert on under-replicated, under-min-ISR and offline partitions, saturation, latency, disk, per-partition lag in time and progress.
- Rolling restart: one broker at a time; wait for zero under-replicated partitions in between. Reassign with throttles.

## Spring Kafka (4.2.1)

- `AckMode.BATCH`, Kafka auto-commit forced off, observation off by default.
- `DefaultErrorHandler`: 9 retries with no delay, then log and skip; add a `DeadLetterPublishingRecoverer`.
- `@RetryableTopic` defaults: 3 attempts, fixed 1 s, `-retry` and `-dlt` suffixes, **1 partition** for retry topics. Non-blocking retries reorder a key.
