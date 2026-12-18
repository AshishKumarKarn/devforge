---
level: Staff
priority: critical
summary: What exactly-once means in Kafka and what it does not cover, transactional producers and the transaction coordinator, commit and abort markers, read_committed consumers and the last stable offset (shown with a runnable model), the consume-transform-produce loop compiled against kafka-clients, zombie fencing, and exactly-once with external systems.
objectives:
  - Explain how Kafka transactions make a read-process-write cycle atomic
  - Configure producers and consumers for exactly-once processing
  - Explain where exactly-once stops and what to do at the boundary with databases and APIs
related: [kafka/02-producers-batching-acks-and-idempotence.md, kafka/03-consumers-groups-and-offsets.md, microservices/06-sagas-and-the-outbox-in-code.md]
refs: [kip-98, kip-447, kafka-design44]
---
# Transactions and exactly-once

## What "exactly-once" means here

Kafka's exactly-once semantics (EOS) guarantee that, for a pipeline that **reads from Kafka and writes to Kafka**, each input record's effects (output records and the input offset) are committed **once, atomically**. Processing code may still run more than once after a crash; its *results* become visible once.

It does **not** cover side effects outside Kafka: an email sent, a REST call made, a database row written in your handler. Those need idempotency or the [outbox pattern](../microservices/06-sagas-and-the-outbox-in-code.md).

## How a transaction runs

```mermaid
sequenceDiagram
    autonumber
    participant App as Processor
    participant TC as Transaction coordinator
    participant TS as transaction state topic
    participant Out as ledger partitions
    participant OT as consumer offsets topic
    App->>TC: initTransactions with transactional id
    TC->>TS: bump the epoch, older producers with this id are now fenced
    App->>TC: partitions this transaction will write
    App->>Out: transactional records
    App->>TC: add the consumer group offsets
    App->>OT: offsets, as part of the transaction
    App->>TC: commit
    TC->>TS: prepare commit
    TC->>Out: write commit markers
    TC->>OT: write commit markers
    TC->>TS: complete commit
    Note over Out,OT: read committed consumers now see the output, and the input offsets are committed, both or neither
```

- Step 2 is **fencing**: a stuck old instance ("zombie") that wakes up and tries to commit gets `ProducerFencedException`, because its epoch is stale.
- Steps 5 and 6 are the trick: the consumer's offset commit is just another write to a Kafka topic, so it can be part of the same transaction as the output.
- Steps 9 and 10: **markers** are written into every partition involved, which is how consumers decide what to show.

## What consumers see

```java title="TransactionLog.java"
import java.util.*;

/** Transactional records, commit and abort markers, and what read_uncommitted and read_committed consumers see. */
public class TransactionLog {
    record Rec(long offset, String txn, String value, boolean marker) {}

    final List<Rec> log = new ArrayList<>();
    final Map<String, Boolean> outcome = new HashMap<>();   // txn -> committed?

    void write(String txn, String value) { log.add(new Rec(log.size(), txn, value, false)); }
    void end(String txn, boolean commit) { outcome.put(txn, commit); log.add(new Rec(log.size(), txn, commit ? "COMMIT" : "ABORT", true)); }

    /** Last stable offset: the first offset of the earliest transaction that is still open. read_committed stops there. */
    long lastStableOffset() {
        for (Rec r : log) if (!r.marker() && r.txn() != null && !outcome.containsKey(r.txn())) return r.offset();
        return log.size();
    }

    List<String> read(boolean committedOnly) {
        List<String> out = new ArrayList<>();
        long limit = committedOnly ? lastStableOffset() : log.size();
        for (Rec r : log) {
            if (r.offset() >= limit) break;
            if (r.marker()) continue;                                  // markers are never returned to the application
            if (committedOnly && r.txn() != null && !outcome.get(r.txn())) continue;   // aborted data is filtered out
            out.add(r.value());
        }
        return out;
    }

    public static void main(String[] args) {
        TransactionLog t = new TransactionLog();
        t.write("tx-A", "debit 100");
        t.write("tx-B", "debit 50");
        t.write("tx-A", "credit 100");
        t.end("tx-A", true);
        t.write("tx-B", "credit 50 (failed)");
        t.end("tx-B", false);
        t.write("tx-C", "debit 30");                // still open
        t.write(null, "non-transactional ping");
        System.out.println("log size " + t.log.size() + ", last stable offset " + t.lastStableOffset());
        System.out.println("read_uncommitted: " + t.read(false));
        System.out.println("read_committed:   " + t.read(true));
        t.write("tx-C", "credit 30");
        t.end("tx-C", true);
        System.out.println("after tx-C commits, read_committed: " + t.read(true));
    }
}
```

```text title="Output"
log size 8, last stable offset 6
read_uncommitted: [debit 100, debit 50, credit 100, credit 50 (failed), debit 30, non-transactional ping]
read_committed:   [debit 100, credit 100]
after tx-C commits, read_committed: [debit 100, credit 100, debit 30, non-transactional ping, credit 30]
```

- A `read_uncommitted` consumer (the default) sees everything, including the aborted `credit 50 (failed)` and the still-open `debit 30`.
- A `read_committed` consumer sees only committed transactional data and stops at the **last stable offset**: the start of the earliest open transaction. Even the non-transactional `ping` behind it waits. A long-running or stuck transaction therefore **blocks** read-committed consumers of that partition, which is why `transaction.timeout.ms` (60 s by default) aborts transactions that run too long.

## Consume, transform, produce

This compiles against `kafka-clients` 4.4.0:

```java
import org.apache.kafka.clients.consumer.*;
import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.KafkaException;
import org.apache.kafka.common.TopicPartition;
import org.apache.kafka.common.errors.ProducerFencedException;
import org.apache.kafka.common.serialization.*;
import java.time.Duration;
import java.util.*;

/** Consume from payments, produce to ledger, and commit the input offsets in the same transaction. */
public class ExactlyOncePipeline {
    public static void main(String[] args) {
        Properties c = new Properties();
        c.put(ConsumerConfig.BOOTSTRAP_SERVERS_CONFIG, "localhost:9092");
        c.put(ConsumerConfig.GROUP_ID_CONFIG, "ledger-writer");
        c.put(ConsumerConfig.ENABLE_AUTO_COMMIT_CONFIG, false);
        c.put(ConsumerConfig.ISOLATION_LEVEL_CONFIG, "read_committed");     // default read_uncommitted would see aborted input
        c.put(ConsumerConfig.KEY_DESERIALIZER_CLASS_CONFIG, StringDeserializer.class);
        c.put(ConsumerConfig.VALUE_DESERIALIZER_CLASS_CONFIG, StringDeserializer.class);

        Properties p = new Properties();
        p.put(ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, "localhost:9092");
        p.put(ProducerConfig.TRANSACTIONAL_ID_CONFIG, "ledger-writer-1");    // stable per instance: fences its zombie predecessor
        p.put(ProducerConfig.KEY_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
        p.put(ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, StringSerializer.class);

        try (KafkaConsumer<String, String> consumer = new KafkaConsumer<>(c);
             KafkaProducer<String, String> producer = new KafkaProducer<>(p)) {
            producer.initTransactions();
            consumer.subscribe(List.of("payments"));
            while (true) {
                ConsumerRecords<String, String> batch = consumer.poll(Duration.ofMillis(500));
                if (batch.isEmpty()) continue;
                producer.beginTransaction();
                try {
                    Map<TopicPartition, OffsetAndMetadata> offsets = new HashMap<>();
                    for (ConsumerRecord<String, String> r : batch) {
                        producer.send(new ProducerRecord<>("ledger", r.key(), "entry for " + r.value()));
                        offsets.put(new TopicPartition(r.topic(), r.partition()), new OffsetAndMetadata(r.offset() + 1));
                    }
                    producer.sendOffsetsToTransaction(offsets, consumer.groupMetadata());   // offsets join the transaction
                    producer.commitTransaction();
                } catch (ProducerFencedException fenced) {
                    return;                        // a newer instance with the same transactional.id took over: stop
                } catch (KafkaException e) {
                    producer.abortTransaction();   // outputs discarded, offsets not committed
                    // rewind to the last committed offsets so the batch is reprocessed
                    for (TopicPartition tp : consumer.assignment()) {
                        OffsetAndMetadata committed = consumer.committed(Set.of(tp)).get(tp);
                        consumer.seek(tp, committed == null ? 0 : committed.offset());
                    }
                }
            }
        }
    }
}
```

Since KIP-447, `sendOffsetsToTransaction` takes the consumer's **group metadata**, so fencing works through the consumer group generation and one `transactional.id` per application instance is enough (it used to need one per input partition).

**Kafka Streams** does all of this with one setting: `processing.guarantee=exactly_once_v2` (the default is `at_least_once`, read from the 4.4.0 jar). The commit interval then drops to 100 ms by default, so transactions stay short.

## At the boundary with other systems

| Pattern | How it gets effectively-once |
|---|---|
| **Outbox** (database to Kafka) | write the business row and the event row in one database transaction; a relay or CDC publishes the event |
| **Idempotent sink** (Kafka to database) | upsert by event id, or store processed ids, in the same database transaction as the effect |
| **Offsets in the sink** | store the consumed offset in the database with the result, and seek to it on start |
| **Idempotency keys** (Kafka to an API) | pass the event id as the request's idempotency key so a retried call is a no-op |

## Costs

- Every transaction adds coordinator round trips and markers; batch many records per transaction (by time or count) to amortise them.
- Read-committed consumers lag by up to the transaction duration.
- Transactions are per producer instance; throughput comes from more instances and partitions, not bigger single producers.

## Engineering scenario

A fraud scorer read payments, wrote scores to a topic and also inserted a row into PostgreSQL in the same handler, with EOS enabled "so everything is exactly once". After a crash mid-batch, the transaction aborted and the batch was reprocessed: the scores were correct, but the database had duplicate rows. The fix was an upsert keyed by payment id. Kafka's transaction covered only the Kafka writes, as designed.

## Common mistakes

- Turning on transactions in the producer but leaving consumers on `read_uncommitted`.
- Assuming EOS covers database writes or HTTP calls in the handler.
- Random `transactional.id` per start, which defeats fencing of zombies.
- Very long transactions that stall read-committed consumers.
- Catching `ProducerFencedException` and carrying on: the instance must stop.

## Interview questions

??? question "How does Kafka achieve exactly-once processing?"
    The idempotent producer removes duplicates from retries; transactions make the output records and the consumer's offset commit atomic across partitions, using a coordinator and commit or abort markers; `read_committed` consumers only see committed data. Together a read-process-write cycle takes effect exactly once, within Kafka.

??? question "What is a zombie producer and how is it fenced?"
    An old instance that was presumed dead (a long GC pause, a network partition) but resumes. `initTransactions` with the same `transactional.id` bumps an epoch at the coordinator; writes and commits from the older epoch are rejected with `ProducerFencedException`.

??? question "Why might a read_committed consumer stop making progress?"
    It cannot read past the last stable offset, the start of the earliest open transaction in the partition. A producer that hangs mid-transaction blocks it until the transaction commits, aborts, or times out.

## Exercises

1. In `TransactionLog`, open a transaction and never end it. Add a timeout that aborts it after a given number of writes, and show read_committed progress resuming.
2. Rewrite the pipeline's database variant: no Kafka output, offsets stored in the database row. What does the restart code need to do?

## Summary

Kafka's exactly-once covers Kafka-to-Kafka pipelines: idempotent producers, transactions that include the consumer offsets, markers, and `read_committed` consumers that stop at the last stable offset. A stable `transactional.id` fences zombies. Anything outside Kafka still needs idempotency, an outbox, or offsets stored with the results.
