---
level: Senior
summary: Messaging on AWS, SQS standard and FIFO queues with a runnable model of how the visibility timeout causes duplicates, dead-letter queues, SNS fan-out, EventBridge routing, Kinesis and MSK for streams, and how to choose between them.
objectives:
  - Consume SQS safely with visibility timeouts, idempotency and DLQs
  - Choose between SQS, SNS, EventBridge, Kinesis and MSK
  - Design fan-out and event routing
related: [hld/00-foundations/04-building-blocks/03-message-queues.md, kafka/index.md, hld/00-foundations/15-resilience-patterns/04-idempotency.md]
refs: [aws-sqs-visibility, aws-sns-sqs, aws-eventbridge, aws-queue]
---
# Messaging: SQS, SNS and EventBridge

| Service | Model | Ordering | Delivery | Use |
|---|---|---|---|---|
| **SQS standard** | Queue, competing consumers | Best effort | At least once | Work queues, decoupling, buffering |
| **SQS FIFO** | Queue with message groups | Per message group | Exactly-once processing within a 5-minute dedup window | Ordered workflows per entity |
| **SNS** | Pub/sub topic, push | FIFO topics only | At least once, with retries | Fan-out to queues, Lambda, HTTP, email |
| **EventBridge** | Event bus with content-based rules | No | At least once | Routing domain and AWS events, SaaS integrations, schedules |
| **Kinesis Data Streams** | Partitioned log, retention | Per shard | At least once, replayable | Streaming analytics, replay |
| **MSK** | Managed Kafka | Per partition | Kafka semantics | Kafka ecosystem ([Kafka course](../kafka/index.md)) |

## The visibility timeout

SQS does not hand a message to one consumer forever. `ReceiveMessage` hides it for the **visibility timeout**; the consumer must `DeleteMessage` before that ends, or the message becomes visible again and another consumer receives it:

```java title="VisibilityTimeout.java"
import java.util.*;

/** SQS gives at-least-once delivery. If processing outlasts the visibility timeout, another consumer gets the same message. */
public class VisibilityTimeout {
    public static void main(String[] args) {
        Random r = new Random(5);
        double[] processing = new double[10_000];
        for (int i = 0; i < processing.length; i++) processing[i] = 5 + (r.nextDouble() < 0.03 ? 40 * r.nextDouble() : 10 * r.nextDouble());
        for (int timeout : new int[] {15, 30, 60}) {
            long dup = Arrays.stream(processing).filter(p -> p > timeout).count();
            System.out.printf("visibility timeout %2d s: %3d of 10000 messages delivered twice%n", timeout, dup);
        }
        System.out.println("with idempotent processing (dedupe on message id in a table), duplicates are harmless at any timeout");
        System.out.println("poison message, maxReceiveCount 5: moved to the dead-letter queue after 5 failed receives instead of looping forever");
    }
}
```

```text title="Output"
visibility timeout 15 s: 215 of 10000 messages delivered twice
visibility timeout 30 s: 114 of 10000 messages delivered twice
visibility timeout 60 s:   0 of 10000 messages delivered twice
with idempotent processing (dedupe on message id in a table), duplicates are harmless at any timeout
poison message, maxReceiveCount 5: moved to the dead-letter queue after 5 failed receives instead of looping forever
```

```mermaid
sequenceDiagram
    %% narration: Consumer A receives a message, which becomes invisible for 30 seconds. A takes 40 seconds, so the message
    %% narration: reappears and consumer B processes it too. A's delete then fails because its receipt handle is stale.
    %% narration: Idempotent processing makes the duplicate harmless, and extending the timeout avoids it.
    participant Q as SQS queue
    participant A as consumer A
    participant B as consumer B
    A->>Q: ReceiveMessage, visibility 30 s
    Q-->>A: message m1, receipt handle h1
    Note over A: processing takes 40 s
    Q->>Q: 30 s pass, m1 visible again
    B->>Q: ReceiveMessage
    Q-->>B: m1 again, receipt handle h2
    A->>Q: DeleteMessage h1
    Q-->>A: fails, handle no longer valid
    B->>Q: DeleteMessage h2
    Note over A,B: m1 processed twice, so processing must be idempotent
```

Rules for consumers:

- Set the visibility timeout **above your worst-case processing time**, or extend it while working (`ChangeMessageVisibility`, as a heartbeat).
- Make processing **idempotent** anyway: duplicates also come from standard queues themselves and from producer retries ([idempotency](../hld/00-foundations/15-resilience-patterns/04-idempotency.md)).
- Use **long polling** (`WaitTimeSeconds` 20) to cut empty receives and cost.
- Attach a **dead-letter queue** with a `maxReceiveCount` so poison messages stop looping, and alarm on DLQ depth and on the age of the oldest message.
- For Lambda consumers, report partial batch failures so one bad message does not retry the whole batch.

## Fan-out and routing

```mermaid
flowchart LR
    %% narration: The orders service publishes one OrderPlaced event. SNS fans it out to a queue per consumer, so billing,
    %% narration: shipping and analytics each process at their own pace and failures in one do not affect the others.
    %% narration: EventBridge can instead route by event content, for example only large orders to a fraud check.
    O["orders service"] --> T["SNS topic order-events"]
    T --> Q1["SQS billing"]
    T --> Q2["SQS shipping"]
    T --> Q3["SQS analytics"]
    O --> EB["EventBridge bus"]
    EB -->|"rule: total over 1000"| F["fraud check Lambda"]
    EB -->|"rule: all events"| AR["archive, replay"]
```

- **SNS to SQS** gives each consumer its own buffer and retry policy. Use subscription filter policies to send each queue only what it needs.
- **EventBridge** routes on event content, connects AWS service events and SaaS sources, archives and replays, and schedules. It has higher latency and lower default throughput than SNS; use it for routing domain events between teams.
- Publish events reliably with the **outbox pattern** ([microservice data patterns](../microservices/index.md)): write the event in the same database transaction, then relay it.

## Interview angle

??? question "Why can an SQS consumer process the same message twice?"
    Delivery is at least once. If processing outlasts the visibility timeout, or the consumer crashes before deleting, the message becomes visible again and another consumer gets it; standard queues can also deliver duplicates on their own. Set the timeout above the worst case (or heartbeat it), and make processing idempotent.

??? question "SQS, SNS, EventBridge or Kinesis?"
    SQS for work queues with competing consumers. SNS to fan one message out to many subscribers, usually SQS queues. EventBridge for content-based routing of events across teams, accounts and SaaS, with archive and replay. Kinesis or MSK for ordered, replayable, high-throughput streams with multiple independent readers.
