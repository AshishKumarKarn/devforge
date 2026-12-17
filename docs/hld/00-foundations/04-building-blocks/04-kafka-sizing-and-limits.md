---
level: Senior
priority: critical
summary: Message size limits and every setting that must agree, why large messages and load interact badly, the claim-check pattern, choosing the partition count, what too many partitions cost, and choosing replication factor and min.insync.replicas, with a runnable sizing and failure calculator.
objectives:
  - Name every size limit on the path from producer to consumer and keep them consistent
  - Explain why size problems often appear only under load, and handle large payloads
  - Choose a partition count from throughput, parallelism and key distribution, and know the cost of too many
  - Choose replication factor and min.insync.replicas and predict behaviour as brokers fail
prereqs: [hld/00-foundations/04-building-blocks/04-kafka-internals.md]
related: [hld/08-messaging/kafka.md, hld/00-foundations/20-operating-at-scale/03-capacity-planning.md, hld/08-messaging/delivery-semantics.md]
refs: [kafka-broker42, kafka-producer42, kafka-consumer42, kafka-topic42, kip-126, claim-check, kafka-design42]
---
# Kafka sizing and limits: message size, partitions and ISR

[Kafka internals](04-kafka-internals.md) explains how the log, replication and consumer groups work. This page covers the numbers you must choose and the limits you hit as load grows: how big a message may be, how many partitions a topic needs, and how replication factor and the in-sync replica set (ISR) behave when brokers fail.

## Message size: one limit is not enough

A record travels through several components, and **each has its own limit**. They must agree, or records fail somewhere along the path. Defaults in Kafka 4.2:

| Where | Setting | Default | What it limits |
|---|---|---|---|
| Producer | `max.request.size` | 1 MiB (1,048,576) | one request, and effectively the largest **uncompressed** record or batch the producer will send |
| Producer | `batch.size` | 16 KiB | the target size of a batch per partition |
| Producer | `linger.ms` | 5 ms | how long to wait for a batch to fill |
| Producer | `buffer.memory` | 32 MiB | all records waiting to be sent; `send()` blocks for `max.block.ms`, then fails, when it is full |
| Broker | `message.max.bytes` | 1,048,588 (1 MiB + 12 bytes) | the largest **record batch after compression** the broker accepts |
| Topic | `max.message.bytes` | broker value | per-topic override of the line above |
| Broker (followers) | `replica.fetch.max.bytes` | 1 MiB | bytes a follower fetches per partition (soft: a larger first batch is still returned) |
| Consumer | `max.partition.fetch.bytes` | 1 MiB | bytes returned per partition per fetch (soft, same rule) |
| Consumer | `fetch.max.bytes` | 50 MiB | bytes per fetch response (soft, same rule) |
| Broker | `socket.request.max.bytes` | 100 MiB | any single request on the socket |

What happens when a record is too large:

- Larger than `max.request.size` or `buffer.memory`: the **producer** rejects it immediately with `RecordTooLargeException`; it never reaches the broker.
- A batch larger than `message.max.bytes` (or the topic's `max.message.bytes`): the **broker** rejects it with `MESSAGE_TOO_LARGE` / `RecordTooLargeException`.
- The fetch limits are **soft** since Kafka 0.10.1: if the first batch is larger than the limit it is still returned so consumers and followers make progress. But they allocate memory for it, and many large batches across many partitions mean large heaps and slow fetches.

To raise the limit for one topic, change it **everywhere**: topic `max.message.bytes`, producer `max.request.size` (and `buffer.memory` well above it), and preferably the consumer and replica fetch sizes, so fetches stay efficient.

## Why size problems appear under load

Two effects make size-related failures show up only when traffic grows:

1. **Batches fill up.** At low traffic, `linger.ms` expires first and batches are small. Under load, batches reach `batch.size`. If someone raised `batch.size` above the broker's `message.max.bytes` (for throughput), small-traffic tests pass and production batches are rejected. The producer splits oversized batches and retries them (KIP-126), which hides the problem as extra latency and retries until single records are too big. Keep `batch.size` well below `message.max.bytes`.
2. **Large records slow replication.** A follower that must fetch many large batches falls behind. If it has not caught up to the leader's log end within `replica.lag.time.max.ms` (30 s), the leader **removes it from the ISR**. With `min.insync.replicas=2` and replication factor 3, losing two followers this way makes `acks=all` writes fail with `NotEnoughReplicas`. So a burst of large messages can turn into a write outage.

```mermaid
flowchart LR
    L["traffic grows"] --> B["batches reach batch.size"]
    L --> R["followers fetch more bytes"]
    B --> M{"batch > message.max.bytes?"}
    M -->|"yes"| E["rejected, producer splits and retries: latency, then errors"]
    R --> G{"caught up within replica.lag.time.max.ms?"}
    G -->|"no"| S["follower leaves the ISR"]
    S --> N{"ISR < min.insync.replicas?"}
    N -->|"yes"| W["acks=all writes fail: NotEnoughReplicas"]
```

Other costs of large records: producer and consumer heap pressure and GC pauses, page-cache churn on brokers, and **head-of-line blocking**: one 10 MB record in a partition delays every small record behind it, for that partition's consumer.

## Handling large payloads

| Approach | How | Use when |
|---|---|---|
| **Compression** | `compression.type=zstd` or `lz4` on the producer; text and JSON often shrink 3 to 10 times | always worth testing; it helps throughput too |
| **Claim check** | store the payload in object storage, send a small event with its URL, size and checksum | files, images, documents, anything above about 1 MB |
| **Slimmer events** | send ids and changed fields; consumers fetch details if needed | events that copy whole entities |
| **Chunking** | split into numbered parts with the same key, reassemble on the consumer | rarely: reassembly, ordering and partial failure are hard |
| **Raise the limits** | consistently on topic, producer, consumers and followers | modestly (a few MB), for a known topic |

The claim-check pattern is the usual answer in interviews: Kafka carries the **fact** that something happened; object storage carries the **bytes**. Delete objects with a lifecycle rule that outlives the topic's retention.

## How many partitions

Partitions are Kafka's unit of parallelism, ordering and placement. Choose from three constraints and take the largest:

1. **Write throughput**: target MB/s ÷ measured MB/s one partition sustains on your hardware (often in the 5 to 50 MB/s range; measure it).
2. **Consumer parallelism**: within a group, each partition is consumed by one consumer, so partitions ≥ the maximum number of consumers you will ever need. Target msg/s ÷ msg/s one consumer instance processes.
3. **Key distribution**: enough partitions that the hottest key's partition is not overloaded, unless that key needs a finer split.

Then add headroom for two to three years of growth, because increasing the count later **changes the key-to-partition mapping**: new records for a key go to a different partition than old ones, and per-key order across the change is lost. Partitions can never be decreased. Prefer counts with many divisors (12, 24, 48, 60), so the partitions divide evenly among different consumer counts.

### What too many partitions cost

| Cost | Why |
|---|---|
| Broker memory and file handles | every partition replica has open segment and index files |
| Replication overhead | followers fetch every partition; more partitions means more fetch work and slower commits under `acks=all` |
| Failover and recovery time | a broker failure moves leadership of all its partitions; restarts reload all of them |
| Producer batching | the same throughput spread over more partitions gives smaller batches, so less efficient compression and more requests |
| Consumer rebalances | more partitions to assign and move |
| End-to-end latency | more partitions per broker compete for fetchers and disk |

KRaft removed the old ZooKeeper bottleneck on cluster-wide partition counts (the ZooKeeper-era guidance was roughly a few thousand partition replicas per broker and about 200,000 per cluster), but the per-broker costs above remain. Measure with your hardware and keep partition counts proportional to need, not "1,000 just in case".

## Replication factor and min.insync.replicas

| Setting | Effect |
|---|---|
| Replication factor (RF) | copies of each partition, on different brokers (and racks or zones with `broker.rack`) |
| `acks=all` | the leader acknowledges after every **current** ISR member has the record |
| `min.insync.replicas` (broker and topic default **1**) | with `acks=all`, the write fails if the ISR is smaller than this |
| `replica.lag.time.max.ms` (30 s) | how long a follower may lag before leaving the ISR |
| `unclean.leader.election.enable` (false) | whether an out-of-sync replica may become leader, losing data |

The trade-off is availability of writes versus the number of copies guaranteed for each acknowledged record:

- **RF 3, min ISR 2** is the standard choice: one broker can be down (failure or rolling restart) and writes continue with two copies.
- **RF 3, min ISR 3** guarantees three copies but blocks writes during every rolling restart; rarely worth it.
- **RF 3, min ISR 1** (the default) keeps accepting writes with a single copy; acknowledged data can be lost.
- **RF 5, min ISR 3** for the most critical data: two simultaneous broker failures still allow writes with three copies.

```java title="KafkaSizing.java"
import java.util.*;

public class KafkaSizing {
    /** Smallest count with many divisors that is >= n, so partitions spread evenly over consumers. */
    static int friendly(int n) {
        for (int c : new int[]{6, 12, 24, 36, 48, 60, 96, 120, 180, 240, 360, 480, 720}) if (c >= n) return c;
        return n;
    }

    public static void main(String[] args) {
        // 1. Partition count
        double targetMBps = 120, perPartitionMBps = 8;          // measured on your brokers
        double targetMsgs = 150_000, perConsumerMsgs = 4_000;   // measured consumer throughput
        int growth = 2;                                         // planned growth before re-partitioning
        int byWrites = (int) Math.ceil(targetMBps * growth / perPartitionMBps);
        int byConsumers = (int) Math.ceil(targetMsgs * growth / perConsumerMsgs);
        int need = Math.max(byWrites, byConsumers);
        System.out.printf("partitions: writes need %d, consumers need %d -> %d, rounded to %d%n%n",
                byWrites, byConsumers, need, friendly(need));

        // 2. What producers with acks=all see as brokers fail
        int[][] setups = {{3, 1}, {3, 2}, {3, 3}, {5, 3}};
        System.out.println("RF minISR | brokers down: 0      1      2      3");
        for (int[] s : setups) {
            int rf = s[0], min = s[1];
            StringBuilder row = new StringBuilder(String.format(" %d   %d    |              ", rf, min));
            for (int down = 0; down <= 3; down++) {
                int isr = rf - down;
                String cell = isr <= 0 ? "OFFLINE" : isr >= min ? (isr == 1 ? "1 copy" : "ok") : "REJECT";
                row.append(String.format("%-7s", cell));
            }
            System.out.println(row.toString().stripTrailing());
        }
        System.out.println("(ok = acks=all writes accepted with >= 2 copies; 1 copy = accepted but unsafe;");
        System.out.println(" REJECT = NotEnoughReplicas, reads of committed data still work; OFFLINE = no replica left)");
        System.out.println();

        // 3. Do the limits agree for 4 MB records?
        long record = 4L << 20;
        Map<String, Long> limits = new LinkedHashMap<>();
        limits.put("producer max.request.size", 1L << 20);
        limits.put("producer buffer.memory", 32L << 20);
        limits.put("topic max.message.bytes", 1_048_588L);
        limits.put("consumer max.partition.fetch.bytes (soft)", 1L << 20);
        limits.put("broker replica.fetch.max.bytes (soft)", 1L << 20);
        System.out.println("4 MiB records against default limits:");
        limits.forEach((k, v) -> System.out.printf("  %-44s %,11d  %s%n", k, v,
                v >= record ? "ok" : k.contains("soft") ? "raise for efficiency" : "REJECTS the record"));
    }
}
```

```text title="Output"
partitions: writes need 30, consumers need 75 -> 75, rounded to 96

RF minISR | brokers down: 0      1      2      3
 3   1    |              ok     ok     1 copy OFFLINE
 3   2    |              ok     ok     REJECT OFFLINE
 3   3    |              ok     REJECT REJECT OFFLINE
 5   3    |              ok     ok     ok     REJECT
(ok = acks=all writes accepted with >= 2 copies; 1 copy = accepted but unsafe;
 REJECT = NotEnoughReplicas, reads of committed data still work; OFFLINE = no replica left)

4 MiB records against default limits:
  producer max.request.size                      1,048,576  REJECTS the record
  producer buffer.memory                        33,554,432  ok
  topic max.message.bytes                        1,048,588  REJECTS the record
  consumer max.partition.fetch.bytes (soft)      1,048,576  raise for efficiency
  broker replica.fetch.max.bytes (soft)          1,048,576  raise for efficiency
```

## Monitoring that catches these problems

| Metric | Meaning |
|---|---|
| `UnderReplicatedPartitions` | partitions with fewer in-sync replicas than RF: something is lagging or down |
| `UnderMinIsrPartitionCount` | partitions where `acks=all` writes are now **failing** |
| `IsrShrinksPerSec` / `IsrExpandsPerSec` | flapping ISR, often from large messages, slow disks or network |
| Producer `record-error-rate`, `record-retry-rate`, `batch-split-rate` | rejected or split batches (size limits) |
| Producer `buffer-available-bytes`, `bufferpool-wait-time` | the producer is blocking because the broker cannot keep up |
| Consumer lag per partition | hot partitions, slow consumers, poison records |

## Common mistakes

- Raising `max.message.bytes` on the topic but not `max.request.size` on producers, or the reverse.
- `batch.size` larger than `message.max.bytes`, which fails only under load.
- Sending files or whole documents through Kafka instead of a claim check.
- Choosing partitions by habit (3, or 1,000) instead of by throughput, consumers and growth.
- Adding partitions to a keyed topic without planning for the broken per-key order.
- Leaving `min.insync.replicas` at the default of 1 on topics that must not lose data.
- Setting `min.insync.replicas` equal to RF, so every rolling restart blocks writes.

## Interview questions

??? question "A producer gets RecordTooLargeException for a 3 MB event. What do you change?"
    First ask whether the payload belongs in Kafka: use a claim check (object storage plus a reference event) or slim the event. If Kafka must carry it, enable compression and raise the limits consistently: topic `max.message.bytes`, producer `max.request.size` and `buffer.memory`, and consumer and replica fetch sizes. **Follow-up:** "Why does it only fail at peak?" Batches fill to `batch.size` under load; if that exceeds the broker limit, or compression is less effective on real traffic, batches are rejected and split.

??? question "How many partitions would you create for a topic with 150,000 messages per second?"
    Measure what one partition sustains for writes and what one consumer processes, compute partitions for each, take the larger, add growth headroom because re-partitioning breaks key order, round to a number with many divisors, and check the hottest key. For example 150,000/s at 4,000/s per consumer with 2x growth gives 75, rounded to 96. **Follow-up:** "Why not 2,000 to be safe?" Each partition costs broker files and memory, replication work, failover time and smaller producer batches.

??? question "RF 3 and min.insync.replicas 2: what happens as brokers fail?"
    One broker down: the ISR has two members and `acks=all` writes succeed. Two down: the ISR has one, so `acks=all` writes fail with `NotEnoughReplicas` rather than accept a single copy; consumers can still read committed data. Three down: the partition is offline. **Follow-up:** "Why not min ISR 3?" Every rolling restart would block writes.

??? question "Can large messages cause an outage even without any broker failing?"
    Yes. Followers that fall behind fetching large batches leave the ISR after `replica.lag.time.max.ms`; if the ISR drops below `min.insync.replicas`, `acks=all` writes fail. Producers also block when `buffer.memory` fills.

## Exercises

1. In `KafkaSizing`, change the consumer throughput to 1,500 messages per second. How many partitions, and how many consumers would you run initially?
2. A topic must accept 8 MB records occasionally. Write the full set of configuration changes, and then the claim-check alternative, and compare them.

## Summary

Size limits exist at the producer (`max.request.size`, `buffer.memory`), the broker and topic (`message.max.bytes`, `max.message.bytes`) and the fetchers (soft limits); keep them consistent, keep `batch.size` well below the broker limit, and move large payloads to object storage with a claim check. Choose partitions from write throughput, consumer parallelism and key distribution plus growth headroom, because increasing them breaks key order and too many cost memory, replication and failover time. Replication factor 3 with `min.insync.replicas` 2 and `acks=all` survives one broker failure without risking single-copy writes; large or slow replication can shrink the ISR and block writes, so monitor under-replicated and under-min-ISR partitions.
