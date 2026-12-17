---
level: Senior
priority: critical
objectives:
  - Explain the dual-write problem and why ordering does not fix it
  - Implement a transactional outbox with polling or CDC
  - Combine outbox and idempotent consumer into a reliable chain
prereqs: [hld/08-messaging/delivery-semantics.md]
related: [hld/09-distributed-transactions/index.md, hld/09-distributed-transactions/cqrs-event-sourcing.md]
refs: [outbox-ms, debezium, pg-wal, pg-lock]
---
# Transactional outbox and change data capture

## The dual-write problem

!!! tip "Deep dive"
    Systems of record versus derived data, the log as the backbone, CDC versus event sourcing, lambda and kappa: [Derived data and keeping systems in sync](../00-foundations/14-batch-and-stream-processing/03-derived-data.md).

```java
@Transactional
void place(Order o) {
    orders.save(o);
    kafka.send("orders", event(o));      // two systems, no common transaction
}
```

| Sequence | Failure | Result |
|---|---|---|
| save, send, **commit fails** | constraint, connection lost | event about an order that does not exist |
| save, commit, **crash before send** | deployment, OOM | order without event; stock never reserved |

Swapping the order only swaps the error. `@TransactionalEventListener(AFTER_COMMIT)` reduces the first, not the second.

## Outbox

Write the event into a table **in the same database transaction**. A separate process transmits it.

```mermaid
flowchart LR
    subgraph tx["one local transaction"]
        O[("orders")]
        X[("outbox")]
    end
    S["order service"] --> tx
    X --> R["relay: poller or CDC"]
    R --> K["Kafka"]
    K --> C["idempotent consumer"]
```

```sql
CREATE TABLE outbox (
  id            uuid PRIMARY KEY,
  aggregate_id  text        NOT NULL,          -- becomes the Kafka key
  type          text        NOT NULL,
  payload       jsonb       NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now()
);
```

Either both exist or neither. The relay may crash after sending and before marking, so it sends again: **at least once**. Consumers must be idempotent. The chain is complete only with both halves.

### Relay by polling

```sql
DELETE FROM outbox WHERE id IN (
  SELECT id FROM outbox ORDER BY created_at LIMIT 100 FOR UPDATE SKIP LOCKED
) RETURNING *;                                 -- commit only after the broker has confirmed
```

`SKIP LOCKED` permits several relays at once, but then the order per aggregate is lost. For strict order, use one relay, or split by hash of `aggregate_id`.

A subtle trap: with ascending IDs and "everything greater than the last one read", you can **miss** rows. Transaction 5 may commit after transaction 6. Delete or mark processed rows rather than remembering a position.

### Relay by CDC

Debezium reads the write-ahead log and publishes the inserts. No polling load, latency well below a second, and commit order is preserved.

| | Polling | CDC |
|---|---|---|
| Effort | a small job | Kafka Connect, connector, monitoring |
| Latency | polling interval | milliseconds to seconds |
| Order | with care | from the log |
| Risk | load on the database | a **replication slot** that nobody reads retains WAL until the disk is full |

Monitor slot lag and set `max_slot_wal_keep_size`.

## CDC directly on business tables?

Possible and useful for search indexes, caches and data warehouses. As an *interface between teams* it is dangerous: your internal table structure becomes a public API, and consumers see row changes rather than business events ("status 3 → 5" rather than "OrderShipped"). The outbox table is a deliberately designed contract.

## Inbox

The counterpart on the recipient's side: store the message with its ID first, acknowledge, then process internally. It deduplicates, smooths peaks and permits own retries.

## Engineering scenario

A service had run for two years with `save` followed by `send`. Each deployment stopped pods between the two, and about 1 in 50,000 orders had no event. Nobody noticed, because support solved each case by hand. Reconciliation between orders and reservations showed the pattern: all gaps lay within deployment minutes. An outbox with polling took three days to build.

## Interview questions

??? question "Why not send first and then commit?"
    If the commit fails, recipients have acted on an order that does not exist. This is worse than a missing event, because it is difficult to undo.

??? question "Doesn't the outbox table become a bottleneck?"
    Every write has an additional insert in the same transaction, a moderate cost. Keep the table small by deleting or by dropping partitions. With CDC you can insert and delete in the same transaction, because the log still contains the insert.

??? question "What if you use DynamoDB?"
    DynamoDB Streams is a built-in change log: items and changes are atomic, 24 hours retention. Alternatively, write business item and outbox item in one transaction.

??? question "Listen to yourself: what is that?"
    The service only publishes the event, and consumes it itself to update its database. One write instead of two. Disadvantage: no read-your-writes, and validation against current state is difficult.

## Exercises

1. Implement a polling relay with two instances and test it by randomly killing them. Are events lost? How many are duplicated?
2. Find dual writes in your code. Search for `send`, `publish` and HTTP calls inside transactional methods.

## Summary

Two systems cannot be written atomically without a protocol. An outbox makes it one transaction, a relay gives at-least-once, idempotent consumers complete it. CDC is elegant if you watch the slot.
