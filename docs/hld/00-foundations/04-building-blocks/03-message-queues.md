---
level: Intermediate
priority: critical
summary: Point-to-point and publish-subscribe messaging, acknowledgements, ordering, back-pressure, and when a queue helps.
objectives:
  - Explain how a message queue decouples producers and consumers
  - Compare point-to-point queues, publish-subscribe and logs
  - Describe acknowledgements, visibility timeouts, dead-letter queues and back-pressure
related: [hld/08-messaging/index.md, hld/08-messaging/kafka.md, hld/08-messaging/delivery-semantics.md]
refs: [aws-queue, kafka, kafka42, ddia]
---
# Message queues

## What a queue does

A **message queue** is a buffer between a **producer** that sends messages and a **consumer** that processes them. The producer does not wait for the consumer, and neither needs to know where the other is. Three things are decoupled:

| Decoupled | Without a queue | With a queue |
|---|---|---|
| **Availability** | consumer down → producer fails | messages wait until the consumer returns |
| **Speed** | producer waits for processing | producer continues immediately |
| **Load** | a burst hits the consumer directly | the queue absorbs it; consumers work at their own pace |

```mermaid
flowchart LR
    P1["producer"] --> Q[["queue"]]
    P2["producer"] --> Q
    Q --> C1["consumer"]
    Q --> C2["consumer"]
    Q --> C3["consumer"]
```

## Messaging models

| Model | Each message goes to | Typical use | Examples |
|---|---|---|---|
| **Point-to-point (work queue)** | **one** of the competing consumers | distributing jobs: send emails, resize images | SQS, RabbitMQ queues |
| **Publish-subscribe** | **every** subscriber (each subscription gets a copy) | notify several systems of an event | SNS, RabbitMQ fanout exchanges, Google Pub/Sub |
| **Log (stream)** | every consumer *group*, which reads at its own position; within a group, one consumer per partition | event streaming, replay, ordered processing per key | Kafka, Kinesis, Pulsar |

Kafka 4.2 added production-ready **share groups**, which give queue-style consumption (several consumers per partition, individual acknowledgements) on top of the log.

### Log-based versus traditional brokers

| | Traditional (AMQP/JMS: RabbitMQ, ActiveMQ, SQS) | Log-based (Kafka, Kinesis, Pulsar) |
|---|---|---|
| Consumption unit | individual message to one of many consumers | a whole partition to one consumer in the group |
| Acknowledgement | per message; acknowledged messages are **deleted** | consumer commits an **offset**; messages stay until retention |
| Replay | not possible | yes: rewind the offset |
| Order | lost with parallel consumers and redelivery | preserved within a partition |
| Parallelism | fine-grained, per message | at most the number of partitions |
| A slow message | another consumer takes the next ones | blocks its partition (head-of-line blocking) |
| Best for | task queues with expensive, independent jobs | high-throughput ordered streams, feeding derived data (CDC, event sourcing, analytics) |

## Mechanics you must know

**Acknowledgement.** The broker removes a message (or advances the consumer's position) only after the consumer acknowledges it. If the consumer crashes before acknowledging, the message is delivered again. That gives **at-least-once** delivery, so consumers must be **idempotent**.

**Visibility timeout / lease.** In SQS-style queues, a received message is hidden from other consumers for a period. If not acknowledged in time, it becomes visible again. Set it longer than the processing time, or extend it while working.

**Dead-letter queue (DLQ).** After N failed attempts, a message moves to a separate queue so it does not block others or loop forever. Someone must monitor and handle it.

**Ordering.** Strict global order requires a single consumer. Most systems offer order per partition, per message group (SQS FIFO), or none. Retries and parallel consumers reorder messages.

**Delays and priorities.** Some queues support delayed delivery and priority levels; logs generally do not.

**Back-pressure.** If producers are faster than consumers, the queue grows. A queue moves the problem in time, it does not solve it. Decide in advance: scale consumers, shed or sample low-value messages, slow producers, or set a maximum queue size. Alert on the **age of the oldest message**.

## Pros and cons

| Pros | Cons |
|---|---|
| producers keep working when consumers are slow or down | no immediate result for the caller: eventual consistency |
| absorbs bursts; consumers sized for average, not peak | another component to operate, secure and keep available |
| easy horizontal scaling: add consumers | duplicates and reordering must be handled |
| retries and DLQs isolate failures | debugging across asynchronous hops is harder (trace IDs in headers) |
| several consumers can react to one event independently | backlog can hide a failure until it is huge |

## When to use a queue, and when not

Use it for: work the user does not wait for, bursty load, slow or unreliable consumers, fan-out to several independent systems, and retries over long periods.

Avoid it for: operations whose result the user needs now, request/response disguised as two queues, or when the "decoupling" only hides a synchronous dependency.

## Engineering scenario

An image service processed uploads synchronously. On a holiday, upload traffic rose 8×, the thumbnail workers saturated CPU, and uploads timed out. With a queue, the upload endpoint stores the original, enqueues a job and returns `202 Accepted` immediately; workers autoscale on queue age; the UI shows "processing" until a completion event arrives. Peak load now increases the delay for thumbnails, not the error rate of uploads.

## Common mistakes

- Non-idempotent consumers combined with at-least-once delivery.
- Visibility timeouts shorter than processing time, causing duplicate parallel work.
- A DLQ that nobody monitors.
- Unbounded queues without alerts on age.

## Interview questions

??? question "Queue versus publish-subscribe versus log?"
    Queue: each message to one consumer, deleted after acknowledgement. Pub/sub: each subscriber gets a copy. Log: messages retained; each consumer group reads at its own offset and can replay; order per partition. **Follow-up:** "Which for order events consumed by billing, email and analytics?" A log or pub/sub, so that each gets every event independently.

??? question "How do you guarantee a message is processed exactly once?"
    Delivery is at-least-once in practice; make the effect exactly-once with idempotent consumers: a deduplication table in the same transaction, unique business keys, or versioned updates.

??? question "Your queue keeps growing. What do you do?"
    Find whether consumers are slow (profile, batch) or producers spiked. Scale consumers up to the parallelism limit, shed low-priority messages, slow producers. Alert on age, not count.

## Exercises

1. Design the message flow for "order placed" consumed by inventory, email and analytics: topology, keys, retries, DLQs.
2. Choose a visibility timeout for jobs taking 30 s at p50 and 4 minutes at p99.

## Summary

Queues decouple availability, speed and load. Work queues distribute jobs, pub/sub copies events, logs retain them for replay. Acknowledgements give at-least-once, so make consumers idempotent; handle ordering, DLQs and back-pressure explicitly.
