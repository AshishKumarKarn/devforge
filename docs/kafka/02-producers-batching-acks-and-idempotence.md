---
level: Senior
priority: critical
summary: The producer's send path from record to acknowledged batch, the 4.4.0 defaults read from the client jar, acks and durability, batching with linger and compression, retries and delivery timeouts, and idempotence shown with a runnable sequence-number model.
objectives:
  - Trace a record through the producer's accumulator, sender and broker acknowledgement
  - Choose acks, linger, batch size and compression for a workload
  - Explain why retries without idempotence duplicate and reorder, and how sequence numbers fix it
related: [kafka/01-the-log-partitions-and-keys.md, kafka/04-replication-isr-and-durability.md, hld/08-messaging/delivery-semantics.md]
refs: [kafka-producer44, kafka-design44, kip-98]
---
# Producers: batching, acks and idempotence

## The send path

`producer.send()` does not send anything. It serialises the record, picks a partition and appends it to an in-memory **batch** for that partition. A background **sender** thread ships batches to partition leaders.

```mermaid
sequenceDiagram
    autonumber
    participant App as Application thread
    participant RA as Record accumulator
    participant S as Sender thread
    participant L as Partition leader
    participant F as Followers
    App->>RA: send, serialise, choose partition, append to that partition's batch
    Note over App,RA: send returns at once, or blocks up to max.block.ms when buffer.memory is full
    RA->>S: batch is full, or linger.ms has passed
    S->>L: produce request with batches for every partition on this broker
    L->>L: append to the log
    L->>F: followers fetch the new records
    F-->>L: caught up
    L-->>S: acknowledged, with acks all once every in-sync replica has the records
    S-->>App: callback with partition and offset, or an error after delivery.timeout.ms
```

- Step 3 is the batching trade: waiting a few milliseconds (`linger.ms`) fills bigger batches, which means fewer requests, better compression and higher throughput, at a small latency cost.
- Step 8 is where durability is decided by `acks` (next section, and [replication](04-replication-isr-and-durability.md)).
- Step 9: errors arrive in the **callback**, not at `send()`. Code that ignores the callback (or the returned `Future`) loses failures silently.

## Defaults in kafka-clients 4.4.0

Read from `ProducerConfig.configDef()` in the 4.4.0 jar, the version Spring Kafka 4.2.1 uses:

```text title="Observed: producer defaults, kafka-clients 4.4.0"
acks = all
enable.idempotence = true
linger.ms = 5
batch.size = 16384
max.in.flight.requests.per.connection = 5
retries = 2147483647
delivery.timeout.ms = 120000
request.timeout.ms = 30000
compression.type = none
max.request.size = 1048576
buffer.memory = 33554432
max.block.ms = 60000
partitioner.adaptive.partitioning.enable = true
retry.backoff.ms = 100
retry.backoff.max.ms = 1000
```

Things older tutorials get wrong for current clients: `acks` defaults to `all` (not 1), idempotence is on, and `linger.ms` is 5 (it was 0 before Kafka 4.0). Retries are effectively unlimited; the real limit is **time**: `delivery.timeout.ms` (2 minutes) bounds a send from `send()` to the callback, retries included.

## acks: who must have the record

| `acks` | The leader acknowledges when | Lost if |
|---|---|---|
| `0` | never, fire and forget | anything goes wrong |
| `1` | it wrote the record locally | the leader dies before followers copy it |
| `all` | every **in-sync** replica has it | all in-sync replicas die; with `min.insync.replicas=2` that needs two failures |

`acks=all` alone is not enough: if the in-sync set shrinks to only the leader, "all" means one. Pair it with the topic setting `min.insync.replicas=2` (and replication factor 3), so writes fail rather than becoming single-copy. That is covered with a simulation in [replication](04-replication-isr-and-durability.md).

## Batching and compression

- A batch is per partition, up to `batch.size` bytes. Higher `linger.ms` (10 to 50 ms) helps most when traffic per partition is moderate; at very high traffic batches fill anyway.
- Compression works on whole batches, so bigger batches compress better. `zstd` and `lz4` are common choices; JSON events often shrink 3 to 6 times, saving network, disk and replication.
- `max.request.size` (1 MiB) caps one request; the broker's `message.max.bytes` caps a batch. Large payloads belong in object storage with a reference in the event ([sizing page](../hld/00-foundations/04-building-blocks/04-kafka-sizing-and-limits.md)).

## Retries, duplicates and idempotence

A producer retries when it does not get an acknowledgement. But "no acknowledgement" does not mean "not written": the ack itself can be lost. Without protection, retries **duplicate**, and with several requests in flight they also **reorder**.

Idempotence fixes both. The broker gives each producer an id; the producer numbers each batch per partition; the broker keeps the last sequence number per producer and partition and drops anything it has already written:

```java title="IdempotenceModel.java"
import java.util.*;

/** What enable.idempotence buys: the broker remembers each producer's sequence numbers per partition and drops resends. */
public class IdempotenceModel {
    record Batch(long producerId, int seq, String payload) {}

    static final class Partition {
        final List<String> log = new ArrayList<>();
        final Map<Long, Integer> lastSeq = new HashMap<>();
        final boolean idempotent;
        Partition(boolean idempotent) { this.idempotent = idempotent; }

        String append(Batch b) {
            if (idempotent) {
                int last = lastSeq.getOrDefault(b.producerId(), -1);
                if (b.seq() <= last) return "duplicate, acknowledged without writing";
                if (b.seq() != last + 1) return "out of order sequence, rejected so the producer resends in order";
                lastSeq.put(b.producerId(), b.seq());
            }
            log.add(b.payload());
            return "written at offset " + (log.size() - 1);
        }
    }

    static void scenario(boolean idempotent) {
        Partition p = new Partition(idempotent);
        System.out.println(idempotent ? "enable.idempotence=true" : "enable.idempotence=false, retries on, 5 requests in flight");
        Batch b0 = new Batch(7, 0, "OrderPlaced"), b1 = new Batch(7, 1, "OrderPaid"), b2 = new Batch(7, 2, "OrderShipped");
        // b0 is written but its acknowledgement is lost in the network; b1 fails with a timeout before reaching the log.
        System.out.println("  b0 -> " + p.append(b0) + " (ack lost)");
        System.out.println("  b1 -> request timed out, not written");
        System.out.println("  b2 -> " + p.append(b2));
        // The producer retries b0 and b1.
        System.out.println("  retry b0 -> " + p.append(b0));
        System.out.println("  retry b1 -> " + p.append(b1));
        if (idempotent) System.out.println("  resend b2 -> " + p.append(b2));
        System.out.println("  log: " + p.log);
    }

    public static void main(String[] args) {
        scenario(false);
        scenario(true);
    }
}
```

```text title="Output"
enable.idempotence=false, retries on, 5 requests in flight
  b0 -> written at offset 0 (ack lost)
  b1 -> request timed out, not written
  b2 -> written at offset 1
  retry b0 -> written at offset 2
  retry b1 -> written at offset 3
  log: [OrderPlaced, OrderShipped, OrderPlaced, OrderPaid]
enable.idempotence=true
  b0 -> written at offset 0 (ack lost)
  b1 -> request timed out, not written
  b2 -> out of order sequence, rejected so the producer resends in order
  retry b0 -> duplicate, acknowledged without writing
  retry b1 -> written at offset 1
  resend b2 -> written at offset 2
  log: [OrderPlaced, OrderPaid, OrderShipped]
```

Without idempotence the log holds a duplicate `OrderPlaced` and `OrderShipped` before `OrderPaid`. With it, the broker rejects the gap, ignores the duplicate, and the log is exactly once and in order, with up to 5 requests in flight. Idempotence covers **one producer session and one partition**: it does not deduplicate an application that calls `send()` twice, and it does not span partitions or a producer restart. For that, see [transactions](05-transactions-and-exactly-once.md) and idempotent consumers.

## A production producer

This compiles against `kafka-clients` 4.4.0:

```java
import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.errors.RetriableException;
import org.apache.kafka.common.serialization.StringSerializer;
import java.util.Properties;

public class OrderEventsProducer implements AutoCloseable {
    private final Producer<String, String> producer;

    public OrderEventsProducer(String bootstrap) {
        Properties p = new Properties();
        p.put(ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, bootstrap);
        p.put(ProducerConfig.KEY_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
        p.put(ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
        // Defaults in 4.4.0 already give acks=all and enable.idempotence=true. Set them anyway: a reviewer can see the intent,
        // and a config that conflicts with idempotence then fails at startup instead of silently disabling it.
        p.put(ProducerConfig.ACKS_CONFIG, "all");
        p.put(ProducerConfig.ENABLE_IDEMPOTENCE_CONFIG, true);
        p.put(ProducerConfig.LINGER_MS_CONFIG, 20);                 // wait up to 20 ms to fill batches (default 5)
        p.put(ProducerConfig.BATCH_SIZE_CONFIG, 64 * 1024);         // per-partition batch, default 16 KiB
        p.put(ProducerConfig.COMPRESSION_TYPE_CONFIG, "zstd");      // default none; compresses whole batches
        p.put(ProducerConfig.DELIVERY_TIMEOUT_MS_CONFIG, 120_000);  // total time budget for a send, retries included
        this.producer = new KafkaProducer<>(p);
    }

    public void publish(String orderId, String eventJson) {
        // Key by the entity whose events must stay in order.
        producer.send(new ProducerRecord<>("orders", orderId, eventJson), (metadata, error) -> {
            if (error == null) return;                               // metadata.partition() and offset() are known here
            if (error instanceof RetriableException) {
                // Only reached after delivery.timeout.ms: the client already retried. Alert, park the event, or fail the request.
            }
            // Non-retriable (record too large, authorization, serialization): a bug or config problem, never retry blindly.
        });
    }

    @Override public void close() { producer.close(); }   // flushes pending batches; call on shutdown or events are lost
}
```

## Engineering scenario

A payments service published with `acks=1` "for latency". A broker was replaced during maintenance; its partitions' leaders failed over to followers that were a few hundred milliseconds behind, and those records were gone, although every `send()` had succeeded. The p99 latency difference between `acks=1` and `acks=all` measured afterwards was 3 ms. The team moved to `acks=all` with `min.insync.replicas=2` and added an alert on under-replicated partitions.

## Common mistakes

- Ignoring the send callback or future: failures vanish.
- Creating a producer per request. Producers are thread-safe, expensive to create and meant to be shared.
- Not calling `close()` or `flush()` on shutdown, losing buffered batches.
- Setting `retries=0` to "avoid duplicates": it trades duplicates for loss. Keep idempotence on instead.
- Big payloads in events instead of references.

## Interview questions

??? question "Does acks=all guarantee no data loss?"
    Only together with `min.insync.replicas` of at least 2 and a replication factor of 3. Otherwise the in-sync set can shrink to the leader alone and "all" means one copy. Unclean leader election must also stay disabled (the default).

??? question "Why can retries reorder records, and how does Kafka prevent it?"
    With several requests in flight, batch 1 can fail while batch 2 succeeds; retrying batch 1 then writes it after batch 2. The idempotent producer numbers batches per partition, and the broker rejects a sequence gap, so batches are written in order even with up to 5 in flight.

??? question "What does linger.ms do?"
    It lets the producer wait up to that long for more records before sending a batch for a partition. Larger batches mean fewer requests and better compression. It defaults to 5 ms in Kafka 4.x.

## Exercises

1. In `IdempotenceModel`, add a producer restart (a new producer id) and resend `b1`. What does the broker do, and which feature prevents the duplicate?
2. For a topic receiving 2,000 records per second of 1 KiB spread over 12 partitions, estimate the batch size reached in 5 ms and in 50 ms of linger.

## Summary

`send()` appends to a per-partition batch; a sender thread ships batches when full or after `linger.ms`. Current clients default to `acks=all` and idempotence, and retry until `delivery.timeout.ms`. Durability needs `acks=all` plus `min.insync.replicas=2`. Idempotence uses producer ids and sequence numbers to make retries safe and ordered within a partition and a producer session.
