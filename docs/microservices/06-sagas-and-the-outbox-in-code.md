---
level: Senior
priority: critical
summary: Keeping data consistent across services in code, a runnable saga orchestrator with compensations and a pivot step, choreography versus orchestration, persisting saga state, the dual-write problem and a runnable transactional outbox with a crashing relay, inbox deduplication, and workflow engines.
objectives:
  - Implement a saga with compensations and identify its pivot step
  - Explain the dual-write problem and fix it with an outbox
  - Combine the outbox with idempotent consumers for effectively-once processing
related: [hld/09-distributed-transactions/index.md, hld/09-distributed-transactions/outbox-cdc.md, microservices/05-events-and-messaging.md]
refs: [saga-ms, outbox-ms, sagas, debezium, temporal, spring-modulith]
---
# Sagas and the outbox in code

The theory (why two-phase commit is avoided, saga types, missing isolation) is in [distributed transactions](../hld/09-distributed-transactions/index.md). Here is what the code looks like and where it breaks.

## A saga orchestrator

Placing an order touches three services. No transaction spans them, so each step commits locally and has a **compensation** that semantically undoes it:

```java title="OrderSaga.java"
import java.util.*;

public class OrderSaga {
    interface Action { boolean run(); }
    record Step(String name, Action action, String compensation) {}

    // The orchestrator stores its progress after every step (here: a list) so it can resume after a crash.
    static List<String> run(String failAt) {
        List<String> log = new ArrayList<>();
        List<Step> steps = List.of(
            new Step("reserve stock",      () -> !failAt.equals("reserve stock"),      "release stock"),
            new Step("authorise payment",  () -> !failAt.equals("authorise payment"),  "void authorisation"),
            new Step("book courier",       () -> !failAt.equals("book courier"),       "cancel courier booking"),
            new Step("capture payment",    () -> true,                                 null));   // pivot: no undo after this
        Deque<Step> done = new ArrayDeque<>();
        for (Step s : steps) {
            if (s.action().run()) { log.add("ok   " + s.name()); done.push(s); continue; }
            log.add("FAIL " + s.name());
            while (!done.isEmpty()) {                   // compensate completed steps, newest first
                Step c = done.pop();
                if (c.compensation() != null) log.add("undo " + c.compensation());
            }
            log.add("order REJECTED");
            return log;
        }
        log.add("order CONFIRMED");
        return log;
    }

    public static void main(String[] args) {
        for (String f : List.of("none", "authorise payment", "book courier")) {
            System.out.println("failure at: " + f);
            run(f).forEach(l -> System.out.println("  " + l));
        }
    }
}
```

```text title="Output"
failure at: none
  ok   reserve stock
  ok   authorise payment
  ok   book courier
  ok   capture payment
  order CONFIRMED
failure at: authorise payment
  ok   reserve stock
  FAIL authorise payment
  undo release stock
  order REJECTED
failure at: book courier
  ok   reserve stock
  ok   authorise payment
  FAIL book courier
  undo void authorisation
  undo release stock
  order REJECTED
```

Design points the model makes visible:

- **Compensations run in reverse order** and only for steps that completed.
- **Capturing the payment is the pivot**: once it succeeds there is no undo, so every step after it must be retryable until it succeeds (send the confirmation, notify shipping). Put the steps that can fail for business reasons (stock, card authorisation) **before** the pivot.
- **Compensations are not rollbacks.** "Void authorisation" is a new action with its own failure modes; it must be idempotent and retried until it succeeds.

## Saga state must survive a crash

A real orchestrator stores its state after every step, so that a restart continues instead of forgetting a half-finished order:

```sql
CREATE TABLE order_saga (
    order_id     varchar PRIMARY KEY,
    step         varchar NOT NULL,          -- RESERVING, AUTHORISING, BOOKING, CAPTURING, DONE, COMPENSATING
    status       varchar NOT NULL,
    attempts     int NOT NULL DEFAULT 0,
    updated_at   timestamptz NOT NULL,
    version      int NOT NULL               -- optimistic locking against two workers
);
```

Each step's request carries an idempotency key (`orderId + step`), because after a crash the orchestrator cannot know whether its last request was processed and will send it again. A scheduled job picks up sagas whose `updated_at` is old and resumes them.

## Choreography or orchestration in code

| | Choreography | Orchestration |
|---|---|---|
| shape | services react to each other's events | one orchestrator sends commands and waits for replies |
| where the flow lives | spread across listeners | in one class or workflow definition |
| adding a step | another listener; nobody sees the whole flow | edit the orchestrator |
| good for | 2 or 3 steps, loosely related reactions | business processes with compensations and timeouts |

Orchestration is usually easier to reason about for anything with compensations, because the sequence, the pivot and the timeouts are in one place.

## The dual-write problem

The orders service must save the order **and** publish `OrderPlaced`. Two systems, no shared transaction:

```java title="OutboxRelay.java"
import java.util.*;

public class OutboxRelay {
    record Row(long id, String event) {}

    static List<String> orders = new ArrayList<>();
    static List<Row> outbox = new ArrayList<>();      // same database as orders
    static Set<Long> sent = new HashSet<>();          // outbox.sent_at IS NOT NULL
    static List<String> broker = new ArrayList<>();

    // Dual write: commit to the database, then publish. A crash in between loses the event.
    static void dualWrite(String order, boolean crashBeforePublish) {
        orders.add(order);                                  // COMMIT
        if (!crashBeforePublish) broker.add("OrderPlaced " + order);
    }

    // Outbox: one local transaction writes the order and the event row together.
    static void placeWithOutbox(String order) {
        orders.add(order);
        outbox.add(new Row(outbox.size() + 1, "OrderPlaced " + order));   // same COMMIT
    }

    // Relay: publish unsent rows in id order, then mark them sent. A crash after publishing
    // but before marking means the row is published again on the next poll.
    static void relay(boolean crashBeforeMark) {
        for (Row r : outbox) {
            if (sent.contains(r.id())) continue;
            broker.add(r.event());
            if (crashBeforeMark) return;
            sent.add(r.id());
        }
    }

    public static void main(String[] args) {
        dualWrite("o-1", false);
        dualWrite("o-2", true);
        System.out.println("dual write: orders=" + orders + " broker=" + broker);

        orders.clear(); broker.clear();
        placeWithOutbox("o-1");
        placeWithOutbox("o-2");
        relay(true);      // publishes o-1, crashes before marking it sent
        relay(false);     // restarts: publishes o-1 again, then o-2
        System.out.println("outbox:     orders=" + orders + " broker=" + broker);
        System.out.println("every order published at least once: " + broker.containsAll(List.of("OrderPlaced o-1", "OrderPlaced o-2")));
    }
}
```

```text title="Output"
dual write: orders=[o-1, o-2] broker=[OrderPlaced o-1]
outbox:     orders=[o-1, o-2] broker=[OrderPlaced o-1, OrderPlaced o-1, OrderPlaced o-2]
every order published at least once: true
```

With a dual write, the crash between commit and publish **lost the event for o-2**: shipping never hears of an order that exists. Publishing first and committing second has the opposite failure (an event for an order that does not exist).

With an **outbox**, the event row is committed in the same local transaction as the order, so they exist together or not at all. A relay publishes unsent rows. Its crash between publishing and marking caused a **duplicate** of o-1, never a loss: the outbox converts "maybe lost" into "maybe duplicated", which [idempotent consumers](05-events-and-messaging.md#duplicates-are-certain) absorb.

```mermaid
sequenceDiagram
    participant S as orders service
    participant DB as orders database
    participant R as relay
    participant B as broker
    participant C as consumer
    S->>DB: one transaction inserts order and outbox row
    R->>DB: read unsent rows in id order
    R->>B: publish
    R->>DB: mark sent
    B->>C: deliver, maybe twice
    C->>C: skip event ids already processed
```

## Running the relay

| Relay | How | Notes |
|---|---|---|
| polling | `SELECT ... WHERE sent_at IS NULL ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED` every few hundred ms | simple; several relay instances share work; adds load and latency |
| change data capture | Debezium reads the database log and publishes outbox inserts | low latency, no polling; one more component to run |
| framework | Spring Modulith's event publication registry, or a workflow engine | less code; learn its failure semantics |

Keep the outbox small: delete or archive sent rows, index `sent_at`, and alert when the oldest unsent row is older than a minute.

## Workflow engines

For long-running processes with timers, human steps and many compensations, a durable workflow engine (Temporal, Camunda, AWS Step Functions) stores the saga's progress for you and replays it after crashes. The trade: a new platform to operate and a programming model to learn. For a three-step checkout, a table and a scheduled resumer are enough.

## Engineering scenario

Customers occasionally get a confirmation email for an order that does not exist. The orders service published `OrderPlaced` before committing, and some transactions then rolled back on a constraint violation. Fix: an outbox table written in the same transaction, a polling relay with `SKIP LOCKED`, consumers deduplicating by event id, and an alert on outbox lag.

## Common mistakes

- Publishing to the broker inside the database transaction (a dual write in disguise).
- Compensations that are not idempotent or are never retried.
- Steps that can fail for business reasons placed after the pivot.
- Saga state held only in memory.
- An outbox relay that publishes rows out of order or that one stuck row blocks forever.

## Interview questions

??? question "What is the dual-write problem?"
    Updating a database and publishing a message are two separate operations without a shared transaction, so a crash between them leaves one done and the other not: a lost or a phantom event. The outbox pattern fixes it by writing the event to a table in the same local transaction and publishing it afterwards.

??? question "Why does the outbox give at-least-once rather than exactly-once delivery?"
    The relay can publish a row and crash before marking it sent, so it publishes it again after restarting. Consumers must therefore be idempotent; together the two give effectively-once processing.

??? question "What is the pivot transaction in a saga?"
    The step after which the saga can no longer be compensated and must complete. Steps before it must be compensable; steps after it must be retryable until they succeed, so failures that depend on business rules belong before the pivot.

## Exercises

1. Add a fourth case to `OrderSaga` where the compensation "void authorisation" fails once. How should the orchestrator behave?
2. Write the polling relay's SQL for PostgreSQL and explain how two relay instances avoid publishing the same row at the same time.

## Summary

A saga is a sequence of local transactions with compensations, run in reverse on failure; order the steps so that business failures happen before the pivot, persist saga state, and make every step and compensation idempotent. The dual write loses or invents events; an outbox in the same transaction plus a relay turns that into duplicates, which idempotent consumers absorb.
