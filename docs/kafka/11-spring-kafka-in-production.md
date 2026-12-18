---
level: Senior
summary: Spring for Apache Kafka in production, listener containers and concurrency, the container and retry-topic defaults read from the spring-kafka 4.2.1 jar, blocking versus non-blocking retries shown with a runnable timeline, @RetryableTopic with a dead-letter handler compiled against the jar, transactions with a database, observation and testing.
objectives:
  - Configure listener concurrency, acknowledgement and error handling deliberately
  - Choose between blocking retries and retry topics knowing their ordering cost
  - Test Kafka code against a real broker and observe it in production
related: [microservices/05-events-and-messaging.md, kafka/03-consumers-groups-and-offsets.md, kafka/05-transactions-and-exactly-once.md]
refs: [spring-kafka, kafka-consumer44]
---
# Spring Kafka in production

The [microservices events lesson](../microservices/05-events-and-messaging.md) covers the basics: `AckMode.BATCH`, Kafka auto-commit forced off, and the `DefaultErrorHandler` retrying 9 times with no delay before logging and skipping. This lesson goes further.

## Listener containers

`@KafkaListener` methods run inside a **listener container** that owns a `KafkaConsumer`, polls it, calls your method and commits offsets. `concurrency = "3"` creates three consumers in one application instance; with 4 instances that is 12 consumers, which only helps if the topic has at least 12 partitions.

```text title="Observed: ContainerProperties defaults, spring-kafka 4.2.1"
ackMode = BATCH
pollTimeout = 5000
shutdownTimeout = 10000
observationEnabled = false
idleBetweenPolls = 0
```

- `BATCH` commits after all records from one poll were handled; `RECORD` commits after each (slower, fewer replays); `MANUAL` and `MANUAL_IMMEDIATE` hand you an `Acknowledgment`.
- **Observation is off by default**: no trace spans for listeners or the template until you enable it (`spring.kafka.listener.observation-enabled=true` and `spring.kafka.template.observation-enabled=true` in Boot), after which trace context flows through record headers.

## Retries: block the partition, or reorder the key?

```java title="RetryStrategies.java"
import java.util.*;

/** Blocking retries in place versus non-blocking retry topics, on one partition with one failing record. */
public class RetryStrategies {
    record Rec(int offset, String key, int failuresBeforeSuccess) {}

    public static void main(String[] args) {
        List<Rec> partition = List.of(new Rec(0, "o1", 0), new Rec(1, "o2", 3), new Rec(2, "o3", 0),
                                      new Rec(3, "o2", 0), new Rec(4, "o4", 0));
        long work = 10, backoff = 1_000;   // ms per attempt, ms between retries

        System.out.println("blocking: DefaultErrorHandler retries in place");
        long t = 0;
        for (Rec r : partition) {
            for (int f = 0; f < r.failuresBeforeSuccess(); f++) t += work + backoff;
            t += work;
            System.out.printf("  offset %d key %s done at %5d ms%n", r.offset(), r.key(), t);
        }

        System.out.println("non-blocking: failed record goes to orders-retry-1000, the main topic moves on");
        t = 0;
        List<String> done = new ArrayList<>();
        Deque<long[]> retryQueue = new ArrayDeque<>();   // {offset, due time, failures left}
        for (Rec r : partition) {
            t += work;
            if (r.failuresBeforeSuccess() > 0) { retryQueue.add(new long[] {r.offset(), t + backoff, r.failuresBeforeSuccess() - 1}); continue; }
            System.out.printf("  offset %d key %s done at %5d ms%n", r.offset(), r.key(), t);
            done.add(r.key());
        }
        while (!retryQueue.isEmpty()) {
            long[] x = retryQueue.poll();
            long at = x[1] + work;
            if (x[2] > 0) { retryQueue.add(new long[] {x[0], at + backoff, x[2] - 1}); continue; }
            Rec r = partition.get((int) x[0]);
            System.out.printf("  offset %d key %s done at %5d ms (from the retry topic)%n", r.offset(), r.key(), at);
            done.add(r.key());
        }
        System.out.println("  processing order of keys: " + done + "  <- the second o2 event overtook the first");
    }
}
```

```text title="Output"
blocking: DefaultErrorHandler retries in place
  offset 0 key o1 done at    10 ms
  offset 1 key o2 done at  3050 ms
  offset 2 key o3 done at  3060 ms
  offset 3 key o2 done at  3070 ms
  offset 4 key o4 done at  3080 ms
non-blocking: failed record goes to orders-retry-1000, the main topic moves on
  offset 0 key o1 done at    10 ms
  offset 2 key o3 done at    30 ms
  offset 3 key o2 done at    40 ms
  offset 4 key o4 done at    50 ms
  offset 1 key o2 done at  3050 ms (from the retry topic)
  processing order of keys: [o1, o3, o2, o4, o2]  <- the second o2 event overtook the first
```

- **Blocking** (the `DefaultErrorHandler` with a backoff) keeps order, but every record behind the failing one waits, three seconds here; with long backoffs a partition can stall for minutes, and if the total exceeds `max.poll.interval.ms` the consumer is kicked out.
- **Non-blocking** (`@RetryableTopic`) moves the failing record to a retry topic and keeps going, so others are not delayed, but a later event for the same key (`o2`) can overtake the earlier one. Use it only where handlers tolerate that, for example with version checks.

## Retry topics in code

```text title="Observed: @RetryableTopic defaults, spring-kafka 4.2.1"
attempts = 3
backOff = fixed 1000 ms
retryTopicSuffix = -retry
dltTopicSuffix = -dlt
topicSuffixingStrategy = SUFFIX_WITH_DELAY_VALUE
autoCreateTopics = true
numPartitions = 1
replicationFactor = -1 (broker default)
dltStrategy = ALWAYS_RETRY_ON_ERROR
```

The trap is `numPartitions = 1`: auto-created retry topics get a single partition, so under a burst of failures one consumer processes all retries. This compiles against `spring-kafka` 4.2.1:

```java
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.springframework.kafka.annotation.BackOff;
import org.springframework.kafka.annotation.DltHandler;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.annotation.RetryableTopic;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.kafka.support.KafkaHeaders;
import org.springframework.kafka.support.serializer.DeserializationException;
import org.springframework.messaging.handler.annotation.Header;
import org.springframework.stereotype.Component;

@Component
public class ShippingListener {
    private final KafkaTemplate<String, String> template;

    public ShippingListener(KafkaTemplate<String, String> template) { this.template = template; }

    @RetryableTopic(
        attempts = "4",                                           // default 3: the first delivery plus retries
        backOff = @BackOff(delay = 1000, multiplier = 2.0, maxDelay = 10000),   // default: fixed 1 s
        numPartitions = "12",                                     // match the main topic; the default creates retry topics with 1
        exclude = {DeserializationException.class, IllegalArgumentException.class})  // bugs go straight to the DLT
    @KafkaListener(topics = "orders", groupId = "shipping", concurrency = "3")
    public void onOrder(ConsumerRecord<String, String> record) {
        // Idempotent by event id: retries and rebalances redeliver.
        createShipmentIfAbsent(record.key(), record.value());
    }

    @DltHandler
    public void onDeadLetter(ConsumerRecord<String, String> record,
                             @Header(name = KafkaHeaders.DLT_EXCEPTION_MESSAGE, required = false) String error) {
        // Park for a human or a repair job; alert on the rate of arrivals here.
        template.send("orders-parked", record.key(), record.value() + " | " + error);
    }

    private void createShipmentIfAbsent(String orderId, String payload) { }
}
```

```mermaid
sequenceDiagram
    autonumber
    participant M as orders
    participant L as Listener
    participant R1 as orders-retry-1000
    participant R2 as orders-retry-2000
    participant D as orders-dlt
    participant H as DLT handler
    M->>L: record
    L-->>R1: throws, forwarded with a due time header
    Note over R1,L: the retry consumer pauses the partition until the due time, nothing sleeps in a thread
    R1->>L: second attempt after 1 s
    L-->>R2: throws again
    R2->>L: third attempt after 2 s
    L-->>D: the last attempt, from orders-retry-4000, fails, or a non-retryable exception at any point
    D->>H: dead letter with exception headers
    H->>H: park, alert, repair later
```

Every dead letter needs an owner: a dashboard of DLT arrival rates, and a replay tool that sends repaired records back to the main topic.

## Transactions with a database

Spring can run a listener inside a Kafka transaction (a `KafkaTransactionManager` on the container) so the output records and the consumed offsets commit together ([exactly-once](05-transactions-and-exactly-once.md)). Adding a database transaction in the same method does **not** make the two atomic: they commit one after the other, and a crash in between leaves one committed. Order them so the failure is recoverable (commit the database first, then Kafka, with an idempotent database write), or use the outbox pattern so only one system is written.

## Testing

- **Unit-test the handler** as a plain method; most logic does not need Kafka.
- **Integration tests with a real broker**: Testcontainers' Kafka module (a KRaft broker in Docker) or Spring Kafka's embedded broker (`@EmbeddedKafka`). Test the real serializers, the error handler wiring and the DLT routing, which mocks never exercise.
- **Assert on outcomes with a timeout** (poll the DLT or the target table until the record appears), never with `Thread.sleep`.

## Engineering scenario

An inventory listener used `@RetryableTopic` with defaults. During a downstream outage, 40,000 records failed within minutes and all went to the single-partition `inventory-retry` topic; when the dependency recovered, one consumer worked through them for 50 minutes while the main topic was long caught up. Setting `numPartitions` to the main topic's 24 and `concurrency` to match cut recovery to a few minutes.

## Common mistakes

- Relying on the default error handler and losing poison records after ten instant retries.
- Retry topics for handlers that need per-key order.
- Default single-partition retry topics.
- Expecting a database transaction and a Kafka transaction to commit atomically.
- No tracing because observation is off by default.

## Interview questions

??? question "What happens by default when a Spring Kafka listener throws?"
    The `DefaultErrorHandler` seeks back and redelivers the record, up to 9 retries with no delay, then logs and skips it. There is no dead-letter topic unless you configure a `DeadLetterPublishingRecoverer` or use `@RetryableTopic`.

??? question "Blocking or non-blocking retries?"
    Blocking keeps per-key order but stalls the whole partition while retrying. Non-blocking retry topics keep the partition flowing but let later events for the same key overtake. Choose by whether the handler can tolerate reordering, and keep blocking retries short.

??? question "How do you test a Kafka listener?"
    Unit-test the handler logic without Kafka; then integration-test with a real broker (Testcontainers or the embedded broker) to cover serialization, error handling and dead-letter routing, asserting with timeouts rather than sleeps.

## Exercises

1. Change `RetryStrategies` so the non-blocking path holds back later records of a key that has a record in retry. What does that cost?
2. Write the Boot properties that enable listener and template observation and set listener concurrency to 6.

## Summary

Spring Kafka's container commits per batch, traces nothing until observation is enabled, and its retry topics default to 3 attempts, a fixed 1 s backoff and one partition. Blocking retries keep order and stall the partition; retry topics keep flowing and reorder keys. Give every dead letter an owner, keep database and Kafka commits recoverable, and test against a real broker.
