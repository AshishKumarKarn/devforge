---
level: Senior
priority: critical
summary: Reactive streams and backpressure, the Publisher, Subscriber and Subscription contract in java.util.concurrent.Flow, demand signalling with request(n), SubmissionPublisher, backpressure strategies, reactive libraries, and how reactive compares with virtual threads, with a runnable demand-driven publisher.
objectives:
  - Explain the reactive streams contract and how request(n) implements backpressure
  - Choose a backpressure strategy for a fast producer and slow consumer
  - Decide between reactive pipelines and virtual threads
related: [java-concurrency/04-concurrency-design-patterns.md, spring-boot/07-virtual-threads-and-webflux.md, hld/08-messaging/index.md]
refs: [reactive-streams, api-flow]
---
# Reactive streams and backpressure

## Why backpressure

A fast producer and a slow consumer need a rule for the difference in speed. Without one, data piles up in a buffer until memory runs out. Backpressure lets the **consumer** say how much it can take. Blocking queues do this by blocking the producer's thread; **reactive streams** do it **without blocking**, by signalling demand.

## The contract

The [Reactive Streams](https://www.reactive-streams.org/) specification, included in Java 9 as `java.util.concurrent.Flow`, has four interfaces:

| Interface | Methods | Role |
|---|---|---|
| `Publisher<T>` | `subscribe(Subscriber)` | source of items |
| `Subscriber<T>` | `onSubscribe`, `onNext`, `onError`, `onComplete` | consumer of signals |
| `Subscription` | `request(n)`, `cancel()` | the link: demand and cancellation |
| `Processor<T,R>` | both | a stage in the middle |

```mermaid
sequenceDiagram
    participant S as Subscriber
    participant P as Publisher
    S->>P: subscribe(subscriber)
    P->>S: onSubscribe(subscription)
    S->>P: request(2)
    P->>S: onNext(1)
    P->>S: onNext(2)
    S->>P: request(2)
    P->>S: onNext(3)
    P->>S: onNext(4)
    S->>P: cancel() or more requests
    P->>S: onComplete() or onError(e) when finished
```

Key rules: the publisher sends **at most** as many `onNext` as requested; signals to one subscriber are **serial** (never concurrent); after `onComplete` or `onError`, nothing more is sent; `request(n)` with n ≤ 0 is an error; and `request` may be called **from inside `onNext`**, so publishers must avoid unbounded recursion.

```java title="FlowDemo.java"
import java.util.concurrent.*;

public class FlowDemo {
    /** A synchronous publisher of a range of numbers that honours demand. */
    static final class RangePublisher implements Flow.Publisher<Integer> {
        final int from, to;
        RangePublisher(int from, int to) { this.from = from; this.to = to; }

        public void subscribe(Flow.Subscriber<? super Integer> subscriber) {
            subscriber.onSubscribe(new Flow.Subscription() {
                int next = from; long demand; boolean emitting, cancelled, done;

                public void request(long n) {
                    if (cancelled || done) return;
                    if (n <= 0) { cancelled = true; subscriber.onError(new IllegalArgumentException("request must be positive")); return; }
                    demand += n;
                    System.out.println("    publisher: request(" + n + "), outstanding demand " + demand);
                    if (emitting) return;                 // re-entrant call from onNext: the loop below will continue
                    emitting = true;
                    while (demand > 0 && !cancelled && next <= to) { demand--; subscriber.onNext(next++); }
                    if (next > to && !cancelled) { done = true; subscriber.onComplete(); }
                    emitting = false;
                }

                public void cancel() { cancelled = true; System.out.println("    publisher: cancel()"); }
            });
        }
    }

    /** Requests 2 at a time and stops after 5 items. */
    static final class BatchingSubscriber implements Flow.Subscriber<Integer> {
        Flow.Subscription subscription; int received;
        public void onSubscribe(Flow.Subscription s) { subscription = s; s.request(2); }
        public void onNext(Integer item) {
            received++;
            System.out.println("  subscriber: onNext(" + item + ")");
            if (received == 5) { subscription.cancel(); return; }
            if (received % 2 == 0) subscription.request(2);
        }
        public void onError(Throwable t) { System.out.println("  subscriber: onError " + t.getMessage()); }
        public void onComplete() { System.out.println("  subscriber: onComplete"); }
    }

    public static void main(String[] args) throws Exception {
        System.out.println("Range 1..1,000,000, subscriber wants 5:");
        BatchingSubscriber s = new BatchingSubscriber();
        new RangePublisher(1, 1_000_000).subscribe(s);
        System.out.println("received " + s.received + " items; the other 999,995 were never produced\n");

        // SubmissionPublisher: asynchronous, buffered; submit() blocks the producer when a subscriber's buffer is full
        CountDownLatch done = new CountDownLatch(1);
        long[] sum = new long[1]; int[] count = new int[1];
        try (SubmissionPublisher<Integer> publisher = new SubmissionPublisher<>(ForkJoinPool.commonPool(), 4)) {
            publisher.subscribe(new Flow.Subscriber<>() {
                Flow.Subscription sub;
                public void onSubscribe(Flow.Subscription sub) { this.sub = sub; sub.request(1); }
                public void onNext(Integer item) { sum[0] += item; count[0]++; sub.request(1); }   // one at a time: slow consumer
                public void onError(Throwable t) { done.countDown(); }
                public void onComplete() { done.countDown(); }
            });
            System.out.println("SubmissionPublisher buffer capacity per subscriber: " + publisher.getMaxBufferCapacity());
            for (int i = 1; i <= 100; i++) publisher.submit(i);
        }                                                          // close() sends onComplete after buffered items
        done.await();
        System.out.println("delivered " + count[0] + " items, sum " + sum[0] + " (1 + ... + 100 = 5050)");
    }
}
```

```text title="Output"
Range 1..1,000,000, subscriber wants 5:
    publisher: request(2), outstanding demand 2
  subscriber: onNext(1)
  subscriber: onNext(2)
    publisher: request(2), outstanding demand 2
  subscriber: onNext(3)
  subscriber: onNext(4)
    publisher: request(2), outstanding demand 2
  subscriber: onNext(5)
    publisher: cancel()
received 5 items; the other 999,995 were never produced

SubmissionPublisher buffer capacity per subscriber: 4
delivered 100 items, sum 5050 (1 + ... + 100 = 5050)
```

The first part shows demand-driven production: the publisher produced only what was requested, even though the range had a million elements. Requests made **inside** `onNext` are added to the outstanding demand instead of recursing.

## Backpressure strategies

When the consumer cannot keep up and the source cannot be slowed (user clicks, market data, sensor readings), choose explicitly:

| Strategy | Behaviour | Fits |
|---|---|---|
| **Slow the source** | pull-based: request only what you can handle | databases, files, Kafka (poll), paginated APIs |
| **Bounded buffer** | absorb bursts up to a limit, then another strategy | short bursts |
| **Drop newest / oldest** | discard items | metrics, telemetry |
| **Latest only** | keep only the newest value | UI state, prices, positions |
| **Sample or aggregate** | one item per interval, or windowed sums | dashboards |
| **Error** | fail when overwhelmed | when loss is unacceptable and must be visible |

Kafka consumers implement pull-based backpressure naturally: the consumer polls only when ready, and `pause()`/`resume()` on partitions stop fetching while downstream is busy.

## Reactive libraries

The JDK provides only the interfaces and `SubmissionPublisher`. Libraries provide hundreds of operators (`map`, `flatMap` with a concurrency limit, `buffer`, `window`, `retry`, `timeout`, `onBackpressureDrop`) and schedulers: **Project Reactor** (`Mono`, `Flux`; Spring WebFlux), **RxJava**, **Mutiny**, and **Akka/Pekko Streams**. All interoperate through the Reactive Streams interfaces.

Two terms you will be asked about:

- **Cold** publishers start producing for each subscriber (a database query); **hot** publishers emit regardless of subscribers (a price feed).
- Nothing happens until something **subscribes**: building a `Flux` pipeline only describes the work.

## Reactive or virtual threads?

| Reactive pipelines | Virtual threads |
|---|---|
| streaming, unbounded data, backpressure across async boundaries | request/response with blocking calls |
| rich time and flow operators (windows, debouncing, merging streams) | plain sequential code, normal stack traces and debugging |
| every library in the path must be non-blocking | blocking libraries (JDBC) work as is |
| steep learning curve, hard debugging | familiar model; limit concurrency explicitly |

For request/response services, virtual threads remove most reasons to adopt reactive code. For **streams** of data with flow control, reactive remains the better model. See also [Spring MVC with virtual threads vs WebFlux](../spring-boot/07-virtual-threads-and-webflux.md).

## Engineering scenario

A telemetry ingester subscribed to device events with an unbounded in-memory buffer between the network reader and the database writer. During a database slowdown the buffer grew to several gigabytes and the JVM ran out of memory, losing everything in it. The redesign used a bounded buffer with explicit `request(n)` demand from the writer, aggregated readings per device per second when demand was low (sample/aggregate), and exposed the dropped and aggregated counts as metrics.

## Common mistakes

- Requesting `Long.MAX_VALUE` everywhere, which disables backpressure.
- Blocking inside reactive operators.
- Unbounded buffers hidden in operators or queues.
- Forgetting that nothing runs until subscription.
- Choosing reactive for simple CRUD where virtual threads would be clearer.

## Interview questions

??? question "What is backpressure, and how do reactive streams implement it?"
    Backpressure lets a slow consumer limit a fast producer. In reactive streams the subscriber calls `request(n)` on its subscription; the publisher may emit at most the requested number of items, so demand flows upstream without blocking threads.

??? question "What is the difference between a hot and a cold publisher?"
    A cold publisher starts producing for each subscriber (each gets the full sequence); a hot publisher emits regardless of subscribers, which see only items emitted after subscribing.

??? question "With virtual threads, is reactive programming still useful?"
    For request/response with blocking I/O, mostly not. For streaming data, backpressure across asynchronous boundaries, and time-based operators, yes.

## Exercises

1. Make `RangePublisher` asynchronous by emitting on an executor, keeping signals serial. What must you add?
2. For a stock price feed of 50,000 updates per second consumed by a UI that renders 10 times per second, choose a backpressure strategy and explain it.

## Summary

Reactive streams (`java.util.concurrent.Flow`) connect publishers and subscribers through a subscription in which `request(n)` carries demand upstream, so producers never send more than consumers can take, without blocking. Choose an explicit strategy when the source cannot slow down: buffer, drop, latest, sample or error. Use reactive pipelines for streaming and flow control, and virtual threads for ordinary request/response code.
