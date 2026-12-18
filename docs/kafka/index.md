---
level: Senior
priority: critical
summary: Apache Kafka in depth for Java engineers, the partitioned log and keys, producers and idempotence, consumer groups and rebalances, replication and durability, transactions and exactly-once, retention and compaction, Kafka Streams, Connect and CDC, schemas, operations, Spring Kafka in production and interview questions.
objectives:
  - Predict ordering, durability and delivery behaviour from configuration
  - Build producers, consumers and stream processors that survive failures
  - Operate, monitor and evolve Kafka-based systems
related: [hld/08-messaging/kafka.md, hld/00-foundations/04-building-blocks/04-kafka-internals.md, microservices/05-events-and-messaging.md]
refs: [kafka-design44, kafka-producer44, kafka-consumer44, spring-kafka]
---
# Kafka and Messaging

The [HLD Kafka page](../hld/08-messaging/kafka.md) explains where Kafka fits in a design. This course goes inside: what each setting does, what the defaults are, and what happens when brokers, consumers and networks fail.

How the examples were checked:

- **Defaults read from the jars.** Producer, consumer and Streams defaults labelled *Observed* were printed from `kafka-clients` and `kafka-streams` **4.4.0** (the versions Spring Kafka 4.2.1 uses); Spring Kafka container and retry-topic defaults from `spring-kafka` 4.2.1.
- **Real client code compiles.** Every producer, consumer, transaction, Streams and Spring Kafka snippet was compiled against those jars. The Streams topology's `describe()` output is real.
- **Mechanisms are modelled in plain Java** and run on every build: key partitioning (with Kafka's own murmur2, checked against the library over 200,000 keys), segments and retention, idempotent sequence numbers, commit placement, rebalance moves, ISR and the high watermark, transaction markers and the last stable offset, compaction, windows and grace, idempotent CDC sinks, schema compatibility, lag and retry strategies.

Versions in this course: **Apache Kafka 4.4** (KRaft only), **Spring Kafka 4.2**, **Java 25+**.

```mermaid
flowchart TD
    L["01 the log, partitions and keys"] --> P["02 producers"]
    P --> C["03 consumers and groups"]
    C --> R["04 replication and durability"]
    R --> T["05 transactions and exactly-once"]
    T --> RC["06 retention and compaction"]
    RC --> S["07 Kafka Streams"]
    S --> CN["08 Connect and CDC"]
    CN --> SC["09 schemas and evolution"]
    SC --> O["10 operating Kafka"]
    O --> SP["11 Spring Kafka in production"]
    SP --> I["12 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **Ordering or duplicates are surprising you** | [Log and keys](01-the-log-partitions-and-keys.md) → [Producers](02-producers-batching-acks-and-idempotence.md) → [Consumers](03-consumers-groups-and-offsets.md) |
| **You must not lose data** | [Replication](04-replication-isr-and-durability.md) → [Transactions](05-transactions-and-exactly-once.md) |
| **Building pipelines** | [Streams](07-kafka-streams.md) → [Connect and CDC](08-kafka-connect-and-cdc.md) → [Schemas](09-schemas-and-evolution.md) |
| **Running it in production** | [Operating Kafka](10-operating-kafka.md) → [Spring Kafka](11-spring-kafka-in-production.md) |
| **Interview next week** | [Consumers](03-consumers-groups-and-offsets.md) → [Replication](04-replication-isr-and-durability.md) → [Interview questions](12-kafka-interview-questions.md) |
| **Day before** | [Kafka revision sheet](../quick-revision/kafka/kafka.md) |

## Topic map

<!-- topic-map -->
