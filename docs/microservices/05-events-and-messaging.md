---
level: Senior
priority: critical
summary: Asynchronous communication between services, commands versus events, thin and fat events, at-least-once delivery and a runnable idempotent consumer, ordering by key, Spring Kafka's defaults for acknowledgement, retries and dead-letter topics read from its jar, event schemas and evolution, and when not to use events.
objectives:
  - Choose between a call, a command and an event for an interaction
  - Make consumers idempotent and explain why duplicates are certain
  - Configure retries and dead-letter topics knowing Spring Kafka's defaults
related: [hld/08-messaging/delivery-semantics.md, hld/08-messaging/kafka.md, hld/00-foundations/15-resilience-patterns/04-idempotency.md]
refs: [spring-kafka, spring-cloud-stream, cloudevents, asyncapi, kafka-design42]
---
# Events and messaging between services

## Why go asynchronous

A synchronous call couples the caller to the callee's **availability and latency**: if shipping is down, checkout fails. Publishing an event instead lets checkout finish and shipping catch up later. The price is **eventual consistency**, duplicates, and harder debugging.

| Interaction | Use | Example |
|---|---|---|
| the caller needs the answer now | synchronous call | "is this in stock?" |
| the caller wants something done, not now | **command** on a queue, one handler | "send this email" |
| the caller announces a fact; others decide | **event** on a topic, any number of subscribers | "order placed" |

Events are named in the past tense (`OrderPlaced`), are facts that cannot be rejected, and the publisher does not know its subscribers. Commands are imperative (`ReserveStock`), have one owner, and can fail.

## Thin or fat events

| | Thin (notification) | Fat (event-carried state transfer) |
|---|---|---|
| content | `{orderId, type}` | the order's relevant state |
| consumers | call back for details | work from the event alone |
| coupling | runtime: the publisher must be up for callbacks | schema: consumers depend on the payload |
| typical use | "something changed, refresh" | building local read models, analytics |

Fat events let shipping keep its own copy of the data it needs ([querying across services](../hld/00-foundations/18-microservice-data-patterns/02-querying-across-services.md)), which removes the runtime dependency entirely.

## Duplicates are certain

Brokers and consumers give **at-least-once** delivery in practice: a consumer that crashes after doing the work but before committing its offset will get the message again; a producer that retries after a lost acknowledgement may write it twice (Kafka's idempotent producer prevents that particular duplicate, not the consumer-side one). **Exactly-once processing is built by the consumer**, by recording what it has applied:

```java title="IdempotentConsumer.java"
import java.util.*;

public class IdempotentConsumer {
    record Event(String id, String orderId, String type, long amount) {}

    // The consumer's own database: balances plus the ids of events already applied.
    static Map<String, Long> credited = new TreeMap<>();
    static Set<String> processed = new HashSet<>();

    static void naive(Event e) { credited.merge(e.orderId(), e.amount(), Long::sum); }

    static void idempotent(Event e) {
        // In a real service these two writes share one database transaction,
        // e.g. INSERT INTO processed_event(id) ... then UPDATE, and the unique key rejects a repeat.
        if (!processed.add(e.id())) return;
        credited.merge(e.orderId(), e.amount(), Long::sum);
    }

    public static void main(String[] args) {
        List<Event> sent = List.of(
            new Event("e1", "o-1", "PaymentCaptured", 40),
            new Event("e2", "o-2", "PaymentCaptured", 25),
            new Event("e3", "o-1", "PaymentCaptured", 10));
        // At-least-once delivery: the consumer crashed after applying e2 but before committing its offset,
        // so the broker redelivers from e2. A producer retry also duplicated e3.
        List<Event> delivered = new ArrayList<>(sent);
        delivered.add(sent.get(1));
        delivered.add(sent.get(2));
        delivered.add(sent.get(2));

        delivered.forEach(IdempotentConsumer::naive);
        System.out.println("deliveries: " + delivered.size() + " for " + sent.size() + " events");
        System.out.println("naive consumer:      " + credited);
        credited.clear();
        delivered.forEach(IdempotentConsumer::idempotent);
        System.out.println("idempotent consumer: " + credited + ", duplicates skipped: " + (delivered.size() - processed.size()));
    }
}
```

```text title="Output"
deliveries: 6 for 3 events
naive consumer:      {o-1=70, o-2=50}
idempotent consumer: {o-1=50, o-2=25}, duplicates skipped: 3
```

The naive consumer credited 120 instead of 75. In a real service, the processed-event table and the business change are written in **one local transaction**; a unique key on the event id turns a duplicate into a constraint violation you can ignore. Alternatives: make the change naturally idempotent (`SET status = 'PAID'` rather than `balance = balance + 40`), or store the source's version and ignore older ones.

## Ordering

Kafka keeps order **within a partition**, and the producer picks the partition from the record key. Use the **aggregate id as the key** (`orderId`) and every event of one order arrives in order, while different orders are processed in parallel.

```mermaid
flowchart LR
    P["orders service"] -->|"key o-1"| P0["partition 0: o-1 placed, o-1 paid"]
    P -->|"key o-2"| P1["partition 1: o-2 placed"]
    P0 --> C1["shipping instance 1"]
    P1 --> C2["shipping instance 2"]
```

Order breaks when: the key changes for the same entity, a retry sends an event to a retry topic while later events continue, or consumers process one partition with several threads. When order matters across entities, put them under one key, or carry a version and let consumers ignore stale events.

## Spring Kafka's defaults

Read from the `spring-kafka` 4.2.1 jar (the version Spring Boot 4.2.1 manages):

| Behaviour | Default |
|---|---|
| offset commits | the container commits after each **batch** returned by a poll (`AckMode.BATCH`) |
| Kafka's own auto-commit | **forced off** unless you set `enable.auto.commit` yourself |
| a listener throws | the `DefaultErrorHandler` **retries 9 times with no delay** (10 deliveries), then **logs and skips** the record |
| dead-letter topic | **none** until you configure a `DeadLetterPublishingRecoverer` |

"Logs and skips" means a poison message silently disappears after ten fast attempts. Configure backoff and a dead-letter topic explicitly:

```java
@Configuration
class KafkaErrorHandling {
    @Bean
    DefaultErrorHandler errorHandler(KafkaTemplate<Object, Object> template) {
        var recoverer = new DeadLetterPublishingRecoverer(template);    // to <topic>-dlt, same partition
        var backOff = new ExponentialBackOffWithMaxRetries(4);
        backOff.setInitialInterval(500);
        backOff.setMultiplier(2.0);
        var handler = new DefaultErrorHandler(recoverer, backOff);
        handler.addNotRetryableExceptions(DeserializationException.class, IllegalArgumentException.class);
        return handler;
    }
}
```

Spring Boot uses a single `CommonErrorHandler` bean for its auto-configured listener container factory. Retrying in place **blocks the partition**: every later event for those keys waits. For long retries, Spring Kafka's non-blocking retry (`@RetryableTopic`) moves the record to retry topics, at the cost of ordering for that key.

A listener:

```java
@Component
class ShippingListener {
    private final ShipmentService shipments;

    ShippingListener(ShipmentService shipments) { this.shipments = shipments; }

    @KafkaListener(topics = "orders.events", groupId = "shipping")
    void on(OrderPlaced event, @Header(KafkaHeaders.RECEIVED_KEY) String orderId) {
        shipments.prepare(event);      // idempotent: keyed by the event id inside one transaction
    }
}
```

## Event schemas

- **Envelope**: id, type, source, time, and a trace context, so every event can be deduplicated, routed and traced. CloudEvents standardises these attributes.
- **Schema and compatibility**: Avro or Protobuf with a schema registry set to backward compatibility, or JSON Schema checked in CI; the rules are those of [API contracts](02-api-contracts-and-versioning.md#compatible-and-breaking-changes).
- **Document channels** with AsyncAPI, as OpenAPI documents HTTP.
- **Never publish your database rows as your events**: the event is a public contract and the table is a private detail.

## When not to use events

- The user needs the outcome in the response ("was my payment accepted?").
- A strict invariant spans the publisher and consumer (then they may belong in one service).
- The team cannot yet trace and replay asynchronous flows; debugging a chain of five events without tracing is guesswork.

## Engineering scenario

After a deploy, the notifications service sends some customers three identical "order shipped" emails. The consumer was slow to start, exceeded `max.poll.interval.ms`, was removed from the group, and its partitions were re-delivered from the last committed offset. The email sender had no deduplication. Fix: store sent `(eventId, template)` pairs with a unique key before sending, commit offsets more often, and alert on consumer-group rebalances.

## Common mistakes

- Assuming exactly-once delivery and writing non-idempotent consumers.
- Random or missing keys, then relying on order.
- Leaving the default error handling: ten instant retries and a silent skip.
- Events that mirror table rows, so every schema change breaks consumers.
- Commands disguised as events (`SendEmailRequested` with one consumer that must succeed).

## Interview questions

??? question "How do you achieve exactly-once processing with Kafka?"
    Delivery is at least once, so processing is made idempotent: record processed event ids (or source versions) in the same database transaction as the effect and skip repeats. Kafka transactions give exactly-once for read-process-write between Kafka topics, not for side effects in other systems.

??? question "How do you keep events for one entity in order?"
    Use the entity id as the record key so all its events go to one partition, process each partition sequentially, and avoid retry paths that let later events overtake earlier ones; carry a version so consumers can ignore stale updates.

??? question "What happens by default when a Spring Kafka listener throws?"
    The DefaultErrorHandler redelivers the record up to 9 more times with no delay, then logs it and moves on. Configure a backoff, non-retryable exceptions and a DeadLetterPublishingRecoverer so failures are kept and visible.

## Exercises

1. Change `IdempotentConsumer` so the event carries a version per order, and the consumer ignores versions it has already passed. Which duplicates does that catch, and which does it miss?
2. Design the topics, keys and consumer groups for orders, shipping and notifications.

## Summary

Use calls when the caller needs the answer, commands for work with one owner, and events for facts that others react to. Delivery is at least once, so consumers must be idempotent. Key by aggregate id for order. Spring Kafka retries a failing record 9 times instantly and then skips it unless you configure backoff and a dead-letter topic. Treat events as public contracts with envelopes and schemas.
