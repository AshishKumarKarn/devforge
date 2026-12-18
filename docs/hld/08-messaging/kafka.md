---
level: Senior
priority: critical
objectives:
  - Explain topics, partitions, offsets, ISR and the controller
  - Choose partition count and key
  - Configure producers and consumers for durability
prereqs: [hld/08-messaging/index.md]
related: [hld/08-messaging/delivery-semantics.md, hld/07-distributed-systems/consensus.md, hld/00-foundations/04-building-blocks/04-kafka-sizing-and-limits.md]
refs: [kafka, kafka-design, kafka42]
---
# Kafka architecture

!!! tip "Go deeper"
    The [Kafka and Messaging course](../../kafka/index.md) covers producers, consumers, replication, transactions, Streams, Connect and operations in depth, with runnable models and defaults read from the 4.4.0 jars.

## Why a log

LinkedIn needed to distribute activity data to many systems. Traditional brokers track the state of each message for each consumer, which becomes expensive. Kafka's idea: the broker only maintains an **append-only log**, and each consumer remembers its position. Sequential writing, the page cache and zero-copy transfer make this very fast, and reading does not disturb others.

## Structure

![Kafka topic with three partitions, replicas across brokers and a consumer group](../../assets/diagrams/kafka-topic.svg)

- **Topic**: logical stream. **Partition**: unit of order, parallelism and storage.
- **Offset**: position in a partition.
- **Key** determines the partition: `murmur2(key) mod partitions`. Same key, same partition, **same order**.
- Without a key, producers fill batches for one partition at a time (*sticky*).
- **Consumer group**: each partition is read by exactly **one** consumer of the group. More consumers than partitions remain idle. Different groups are independent.

## Replication

Each partition has one leader and followers. Followers that keep up belong to the **in-sync replicas** (ISR). A message is *committed* once all ISR have it; consumers read only committed messages (up to the *high watermark*).

```mermaid
sequenceDiagram
    participant P as Producer, acks=all
    participant L as Leader
    participant F1 as Follower 1, ISR
    participant F2 as Follower 2, ISR
    P->>L: batch, producer id, sequence
    L->>L: append
    F1->>L: fetch
    F2->>L: fetch
    L->>L: both have it, advance high watermark
    L-->>P: ack
```

| Setting | For durable data | Reason |
|---|---|---|
| `replication.factor` | 3 | one broker may fail during maintenance of another |
| `min.insync.replicas` | 2 | with fewer, writes are refused rather than risked |
| `acks` | `all` | waits for the ISR |
| `enable.idempotence` | `true` (default since 3.0) | no duplicates through producer retries |
| `unclean.leader.election.enable` | `false` | no leader that lacks data |

All three levers belong together. `acks=all` with `min.insync.replicas=1` confirms when only the leader is left. Kafka does not fsync each message by default; it relies on replication to several machines.

**KRaft.** Metadata lies in a Raft-replicated log. ZooKeeper was **removed in Kafka 4.0** (2025).

## Consumers

```java
// enable.auto.commit=false
while (running) {
    ConsumerRecords<String, Order> records = consumer.poll(Duration.ofMillis(500));
    for (ConsumerRecord<String, Order> r : records) handler.handle(r.value());   // must be idempotent
    consumer.commitSync();                                                        // after processing
}
```

- **Rebalancing**: when members join or leave, partitions are redistributed. The old protocol stopped the whole group. Cooperative rebalancing moves only what is necessary, and the protocol from KIP-848 (generally available in 4.0) moves the logic to the broker.
- `max.poll.interval.ms` (5 min): if processing takes longer, the consumer is considered dead, its partitions are reassigned and messages processed twice. Reduce `max.poll.records`, or move work to other threads and `pause` the partition.
- **Lag** = end of log − committed offset.

## Number of partitions

Take the largest of three numbers:

- **writes**: target MB/s ÷ what one partition sustains on your brokers;
- **consumers**: target msg/s ÷ what one consumer processes (a group can use at most one consumer per partition);
- **keys**: enough that the hottest key's partition is not overloaded.

Example: 100,000 messages/s, one consumer processes 2,000/s: at least 50 partitions; with growth headroom 60 to 100, ideally a number with many divisors such as 60 or 96.

Too many cost memory, open files, replication work, smaller producer batches and longer failover. And **increasing changes the key mapping**: new messages for a key go to a different partition, and order is broken across the change; partitions can never be decreased. So plan a reserve at the beginning.

## Message size

The broker accepts record batches up to `message.max.bytes` (about 1 MiB by default, after compression; per topic `max.message.bytes`), and the producer refuses records above `max.request.size` (1 MiB). Raise them together, or better, keep events small: compress, send ids instead of whole entities, and put files in object storage with a reference in the event (claim check). Size problems often appear only under load, when batches fill up and large records slow followers until they drop out of the ISR.

Every limit, why load makes them worse, partition sizing in depth and how replication factor and `min.insync.replicas` behave as brokers fail are covered in [Kafka sizing and limits](../00-foundations/04-building-blocks/04-kafka-sizing-and-limits.md).

## Retention

- **Delete**: by time or size.
- **Compact**: keeps the newest value per key. Suits state (customer master data); null deletes (*tombstone*).
- **Tiered storage**: older segments in object storage.

## Order and hot partitions

Order exists only **within a partition**. Usually you need it per entity, so use the entity as key. A large customer as key can overload one partition: choose a finer key (`customer#order`), if order per order suffices.

With `enable.idempotence=true`, order is preserved on retries with up to five open requests.

## Engineering scenario: the poison message

A message with invalid JSON threw an exception. The consumer did not commit, restarted, read it again, failed again. Lag on this partition grew for six hours while all others were fine. Solution: distinguish *permanent* errors (deserialization, validation → dead-letter topic at once) from *temporary* ones (retry with delay), and alert on lag **per partition**. See [delivery semantics](delivery-semantics.md#retries-and-dead-letter-queues).

## Interview questions

??? question "Why is Kafka fast although it writes to disk?"
    Sequential access, batching and compression across the entire path, the page cache instead of its own cache, zero-copy from cache to socket (not with TLS), and almost no state per message.

??? question "Three consumers, two partitions. And two consumers, three partitions?"
    In the first case, one is idle. In the second, one has two partitions. With share groups, several consumers may read from the same partition, but without order guarantees.

??? question "How do you guarantee that a customer's events are processed in order?"
    Customer ID as key, constant number of partitions, idempotent producer, and one processing sequence per partition in the consumer. With parallel processing, split by key in the consumer. And a retry topic breaks the order: either block the key or make handlers tolerate it through versions.

??? question "A consumer is slow. Do you add partitions?"
    First find out why: database call per message, or missing batching? Often batching brings a factor of ten. Then more consumers up to the number of partitions. More partitions last, because of the key mapping.

## Exercises

1. Determine partitions, replication and retention for 50 MB/s, 7 days, three replicas. How much storage?
2. What happens with RF=3, min ISR=2, if one broker fails? Two?

??? success "Solutions"
    1\. 50 MB/s × 604,800 s = 30 TB, × 3 = 91 TB, plus reserve. 2\. One: continues. Two: partitions with both replicas lost refuse writes with `acks=all`; reading committed data still works.

## Summary

Partitioned, replicated log. Key gives order, partitions give parallelism, ISR with `min.insync.replicas` gives durability. Commit after processing, handle poison messages, plan partitions with a reserve.
