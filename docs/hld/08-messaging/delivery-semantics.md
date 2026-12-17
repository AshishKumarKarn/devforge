---
level: Senior
priority: critical
objectives:
  - Explain at-most-once, at-least-once and the limits of exactly-once
  - Build idempotent consumers
  - Design retry and dead-letter handling that preserves what matters
prereqs: [hld/08-messaging/index.md]
related: [hld/09-distributed-transactions/outbox-cdc.md, hld/11-reliability-patterns/index.md, hld/14-famous-system-designs/payment-gateway.md]
refs: [kafka-design, kafka42, stripe-idem, aws-queue]
---
# Delivery semantics and idempotency

## Why it cannot simply be "exactly once"

The consumer does two things: **process** and **acknowledge**. Between them it can crash.

| Order | Crash between the two | Semantics |
|---|---|---|
| acknowledge, then process | message lost | **at most once** |
| process, then acknowledge | message comes again | **at least once** |

No third order exists. Two separate systems cannot be changed atomically without a joint protocol. So "exactly-once *delivery*" over an unreliable network is not possible. What is possible is exactly-once **effect**: at least once plus deduplication or idempotency.

## Kafka's exactly-once

With `processing.guarantee=exactly_once_v2` or transactions, Kafka writes output messages **and** consumer offsets in **one** transaction. Consumers with `isolation.level=read_committed` see only completed ones.

```mermaid
flowchart LR
    I["input topic"] --> P["process"]
    subgraph tx["one Kafka transaction"]
        O["output topic"]
        OF["consumer offsets"]
        S["state changelog"]
    end
    P --> tx
    P -. "NOT covered" .-> DB["database, e-mail, HTTP"]
```

The guarantee holds for **Kafka → Kafka**. If you write to a database or send an email, it does not apply. There you need idempotency. Share groups currently do not provide exactly-once either.

## Idempotent consumers

**1. Naturally idempotent.** `SET status = 'PAID'` may be repeated; `balance = balance - 10` may not.

**2. Deduplication table in the same transaction:**

```sql
BEGIN;
INSERT INTO processed(consumer, message_id) VALUES ('billing', :id) ON CONFLICT DO NOTHING;
-- 0 rows: already processed, then COMMIT without further work
UPDATE account SET balance_minor = balance_minor - :amount WHERE id = :acc;
COMMIT;
```

The crucial point is the **same transaction**. Checking in Redis and writing to the database has the old gap again.

**3. Business key with a unique constraint**: one payment per `order_id`. The best protection, because it also works against duplicates from other sources, such as a double click.

**4. Versions**: apply only if `event.version > row.version`. Also handles reordering.

**5. External calls**: transmit an idempotency key so that the *recipient* deduplicates.

How long do you keep keys? Longer than the longest possible repetition, including manual replay. Partition by date, and drop old partitions.

## Retries and dead-letter queues

```mermaid
flowchart TD
    M["message"] --> H["handler"]
    H -- ok --> A["acknowledge"]
    H -- error --> K{"which kind?"}
    K -- "permanent: invalid, unknown type" --> D["dead-letter topic"]
    K -- "temporary: timeout, 503" --> R["retry topic 1 min"] --> R2["10 min"] --> R3["1 h"] --> D
    K -- "dependency is down" --> W["pause the consumer, do not skip"]
    D --> AL["alert, inspect, fix, replay"]
```

- **Blocking retry** keeps the order but stops the partition. Short, few times.
- **Retry topics** free the partition, but lose the order for that key.
- **If a dependency is down completely**, every message will fail. Sending a million to the DLQ helps nobody. Pause with a circuit breaker.
- A **DLQ without an owner is a rubbish bin.** Necessary: alert from the first message, original headers and error text, a tool for replay.

## Ordering and duplicates together

With at-least-once, the consumer can see: `created, updated(v2), updated(v3), updated(v2)`. Without version checking, the old state wins at the end. So include a monotonically increasing version per entity in each event.

## Engineering scenario: 12,000 duplicate emails

A mail service sent 500 emails per batch and committed afterwards. Processing took 6 minutes, exceeding the 5-minute poll interval. The group assigned the partition to another consumer, which started at the same offset and also took 6 minutes. An endless loop, and every round sent all emails. Fixes: `max.poll.records=50`, and before sending, insert into `sent(message_id)`. This leaves a small decision: insert before sending (possibly one lost) or after (possibly one duplicate). For invoices they chose duplicates, for advertising losses.

## Interview questions

??? question "Does Kafka provide exactly-once?"
    Within Kafka, yes: idempotent producers, transactions and read_committed give exactly-once *processing* from topic to topic. With external effects it is at-least-once plus idempotency. I would never promise exactly-once *delivery*.

??? question "Where do you store deduplication keys for 50,000 messages/s?"
    If the effect goes into a database, then there, in the same transaction, partitioned by day. Alternatively local state in the stream processor (RocksDB) with a time window. Redis with TTL is fast, but not atomic with the effect; acceptable where rare duplicates are harmless.

??? question "How do you replay a week of events after a bug?"
    Prerequisites: retention or archive, idempotent handlers, separated external effects (do not send emails again). Use a new consumer group with its own target table, compare, then switch. Limit the speed to protect dependencies.

## Exercises

1. Classify five handlers in your system: naturally idempotent, protected, or unsafe?
2. Design deduplication for an external SMS provider without idempotency support. What remains uncertain?

## Summary

At least once plus idempotency is the practical standard. Deduplicate in the same transaction as the effect. Distinguish permanent, temporary and systemic errors. A DLQ needs an owner.
