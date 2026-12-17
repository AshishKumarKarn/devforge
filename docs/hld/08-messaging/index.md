---
level: Intermediate
priority: critical
objectives:
  - Explain what asynchronous messaging buys and costs
  - Compare queues and logs
  - Design events, commands and their evolution
related: [hld/08-messaging/kafka.md, hld/08-messaging/delivery-semantics.md, hld/09-distributed-transactions/outbox-cdc.md]
refs: [kafka, kafka42, aws-queue, azure-patterns]
---
# Messaging and event-driven architecture

## Why asynchronous

A synchronous call couples three things: caller and callee must be **available at the same time**, the caller waits as long as the callee needs, and load passes on undamped. A broker between them removes all three. The price: no immediate result, eventual consistency, and more difficult error analysis.

```mermaid
flowchart LR
    subgraph sync["Synchronous: 99.9% each gives 99.6%, latencies add"]
        O1["orders"] --> I1["inventory"] --> M1["mail"] --> A1["analytics"]
    end
    subgraph async["Asynchronous: orders depends only on the broker"]
        O2["orders"] --> B["broker"]
        B --> I2["inventory"]
        B --> M2["mail"]
        B --> A2["analytics"]
    end
```

Use it for: absorbing peaks, several independent recipients, slow or unreliable recipients, and retries over long periods. **Do not** use it if the user needs the answer now, or only because it is considered modern. Request and reply via two queues is a slow HTTP call without a stack trace.

## Queue or log

| | Queue (RabbitMQ, SQS) | Log (Kafka, Kinesis, Pulsar) |
|---|---|---|
| Message after processing | deleted | remains until retention ends |
| Distribution | competing consumers, per message | per partition |
| Order | limited | per partition |
| Several independent readers | a copy each | each has its own position |
| Replay | no | **yes** |
| Acknowledgement | individual, with delay and priority | position (offset) |
| Suits | job distribution, varying durations | event streams, integration, stream processing |

The boundary is blurring: Kafka's **share groups** offer queue semantics with individual acknowledgement and were declared production-ready with Kafka 4.2 in February 2026.

## Commands, events, documents

- **Command**: "ReserveStock". Directed at one recipient, may be refused.
- **Event**: "OrderPlaced". A fact in the past, the sender does not know who listens.
- **Event with state**: contains the data recipients need, so they need not ask back. Reduces coupling at run time, increases coupling to the schema.

| Style | Event contains | Consequence |
|---|---|---|
| Notification | only ID | small; every recipient calls back, load peaks |
| **State transfer** | relevant data | autonomous recipients; larger, schema is an API |
| Event sourcing | the change itself, as source of truth | see [CQRS and event sourcing](../09-distributed-transactions/cqrs-event-sourcing.md) |

## An event is an API

```json
{
  "id": "0193f0c2-7e1a-7c55-9f0e-5b1d2a9f6c11",
  "type": "com.shop.order.placed.v1",
  "source": "orders",
  "time": "2026-12-17T09:15:00Z",
  "subject": "order/91",
  "data": { "orderId": "91", "customerId": "7", "totalMinor": 4999, "currency": "EUR" }
}
```

ID for deduplication, event time, versioned type, partition key as subject. Evolution: only add optional fields. A schema registry checks compatibility in the build. **Backward compatible** (new reader reads old data) is mandatory if you replay old events.

## Back-pressure

If producers are faster than consumers, the backlog grows. A broker stores this, it does not solve it. Decide in advance: scale consumers, discard less important messages, process the newest first, or slow the producer. Monitor the **age of the oldest message** rather than the count: "12 minutes late" tells the business something, "400,000 messages" does not.

## Engineering scenario

A shop made checkout fully event-driven. Support now got calls: "I ordered, but my order isn't in the list". The read model was up to 8 s behind. Solution: the command returns the new order and the client shows it at once as "being processed"; the read model catches up. Eventual consistency is a *user interface* problem as much as a technical one.

## Interview questions

??? question "When would you choose SQS or RabbitMQ over Kafka?"
    Individual jobs with very different durations, delayed delivery, priorities, individual retries, no need for replay, small team. Kafka when several consumers read the same stream, order per key matters, high throughput, or replay is needed.

??? question "How do you trace a problem in an event-driven system?"
    Propagate trace context in message headers, plus a correlation ID for the business process and a causation ID for the triggering message. Log offset and partition. Provide a tool that displays the entire history of an order.

??? question "How large may a message be?"
    Small, at most some tens of KB. Place large content in object storage and send the reference (claim check). Large messages block partitions, fill memory and slow replication.

## Exercises

1. Take a synchronous chain in your system and mark which calls the user actually waits for. Make the rest asynchronous, on paper.
2. Write three events for a library (lent, returned, overdue). Who triggers "overdue"?

## Summary

Brokers decouple availability, speed and load. Queues distribute work, logs distribute facts. Events are public APIs with a schema. Monitor age, and design the interface for delay.
