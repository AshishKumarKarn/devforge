---
level: Senior
priority: critical
summary: Patterns that make concurrent code simple and correct, immutability and safe sharing, thread confinement, the single-writer principle, partitioning work by key with per-key ordering, bounded pipelines with backpressure, copy-on-write snapshots, request coalescing with single flight, and batching, with runnable keyed-executor and single-flight demos.
objectives:
  - Prefer designs that avoid shared mutable state
  - Keep per-key ordering while processing different keys in parallel
  - Coalesce duplicate work and bound every queue
related: [lld/01-foundations/04-concurrency-in-lld.md, core-java/13-java-memory-model/safe-publication.md, hld/08-messaging/kafka.md]
refs: [api-concurrent]
---
# Concurrency design patterns

The best concurrent code has very little concurrency in it: most of the program is ordinary single-threaded code, and a few well-understood patterns decide **who owns what**.

## Avoid sharing mutable state

| Pattern | Idea | Java |
|---|---|---|
| **Immutability** | objects that never change are safe to share without locks | records, `List.copyOf`, final fields |
| **Thread confinement** | data used by only one thread needs no synchronisation | local variables, per-request objects, actor-style ownership |
| **Single writer** | one thread writes, many read | an event loop or a dedicated thread owns the state; readers see published snapshots |
| **Copy-on-write snapshot** | writers build a new immutable version and publish it with one volatile write | `volatile Config current`; `AtomicReference.updateAndGet` |

```java
final class RoutingTable {
    private volatile Map<String, Route> routes = Map.of();         // immutable snapshot

    Route lookup(String key) { return routes.get(key); }         // readers: no lock, always a consistent version

    synchronized void update(Map<String, Route> changes) {        // rare writers: build and publish
        Map<String, Route> next = new HashMap<>(routes);
        next.putAll(changes);
        routes = Map.copyOf(next);
    }
}
```

## Partition by key

Many systems need **order per key** (all events for one account in order) but **parallelism across keys**. Kafka does this with partitions; inside a service, a **keyed executor** does it: tasks for the same key run one after another, tasks for different keys run concurrently.

## Coalesce duplicate work (single flight)

When many callers ask for the same expensive result at the same moment (a cache miss at peak), let **one** call do the work and the others wait for its result. Cache the **in-flight future**, not just the result.

```java title="KeyedAndSingleFlight.java"
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Function;

public class KeyedAndSingleFlight {
    /** Runs tasks for the same key in submission order, different keys concurrently. */
    static final class KeyedExecutor {
        private final ConcurrentHashMap<String, CompletableFuture<Void>> tails = new ConcurrentHashMap<>();
        private final Executor executor;
        KeyedExecutor(Executor executor) { this.executor = executor; }

        CompletableFuture<Void> submit(String key, Runnable task) {
            return tails.compute(key, (k, tail) ->
                (tail == null ? CompletableFuture.<Void>completedFuture(null) : tail).thenRunAsync(task, executor));
        }
    }

    /** Concurrent requests for the same key share one in-flight load. */
    static final class SingleFlight<K, V> {
        private final ConcurrentHashMap<K, CompletableFuture<V>> inFlight = new ConcurrentHashMap<>();
        CompletableFuture<V> get(K key, Function<K, V> loader, Executor executor) {
            return inFlight.computeIfAbsent(key, k -> {
                CompletableFuture<V> f = CompletableFuture.supplyAsync(() -> loader.apply(k), executor);
                f.whenComplete((v, e) -> inFlight.remove(k, f));        // next miss after completion loads again
                return f;
            });
        }
    }

    public static void main(String[] args) throws Exception {
        try (ExecutorService pool = Executors.newVirtualThreadPerTaskExecutor()) {
            // Keyed executor: 3 accounts x 100 events, submitted interleaved
            KeyedExecutor keyed = new KeyedExecutor(pool);
            Map<String, List<Integer>> applied = new ConcurrentHashMap<>();
            List<CompletableFuture<Void>> all = new ArrayList<>();
            for (int i = 0; i < 100; i++)
                for (String account : List.of("acct-A", "acct-B", "acct-C")) {
                    int seq = i;
                    all.add(keyed.submit(account, () -> applied.computeIfAbsent(account, k -> Collections.synchronizedList(new ArrayList<>())).add(seq)));
                }
            CompletableFuture.allOf(all.toArray(CompletableFuture[]::new)).join();
            for (String account : new TreeSet<>(applied.keySet())) {
                List<Integer> seen = applied.get(account);
                boolean inOrder = true;
                for (int i = 0; i < seen.size(); i++) inOrder &= seen.get(i) == i;
                System.out.println(account + ": " + seen.size() + " events, applied in order: " + inOrder);
            }

            // Single flight: 20 concurrent callers miss the cache for the same key
            SingleFlight<String, String> flight = new SingleFlight<>();
            AtomicInteger backendCalls = new AtomicInteger();
            CountDownLatch allCallersJoined = new CountDownLatch(20);
            List<Future<String>> callers = new ArrayList<>();
            for (int c = 0; c < 20; c++)
                callers.add(pool.submit(() -> {
                    CompletableFuture<String> f = flight.get("EUR/USD", key -> {
                        backendCalls.incrementAndGet();
                        try { allCallersJoined.await(); } catch (InterruptedException e) { throw new IllegalStateException(e); }
                        return key + "=1.0842";
                    }, pool);
                    allCallersJoined.countDown();                      // this caller now holds the shared future
                    return f.join();
                }));
            Set<String> answers = new HashSet<>();
            for (Future<String> f : callers) answers.add(f.get());
            System.out.println("\nsingle flight: 20 callers, backend calls = " + backendCalls.get() + ", answers = " + answers);
        }
    }
}
```

```text title="Output"
acct-A: 100 events, applied in order: true
acct-B: 100 events, applied in order: true
acct-C: 100 events, applied in order: true

single flight: 20 callers, backend calls = 1, answers = [EUR/USD=1.0842]
```

The keyed executor keeps one "tail" future per key; a production version also removes tails for idle keys and bounds how much work may queue per key.

## Bounded pipelines and backpressure

Split work into stages connected by **bounded** queues (`ArrayBlockingQueue`), each stage with its own threads. When a downstream stage is slow, its queue fills and `put` blocks the upstream stage: **backpressure** propagates to the source instead of memory filling up. Decide per stage what "full" means: block, reject with an error (HTTP 429/503), drop the oldest, or sample.

```mermaid
flowchart LR
    S["read events"] -->|"bounded queue 1,000"| P["parse and validate (2 threads)"]
    P -->|"bounded queue 1,000"| E["enrich (8 virtual threads, max 50 concurrent calls)"]
    E -->|"bounded queue 500"| W["batch writer (1 thread, 500 rows or 50 ms)"]
```

## Batching

Group many small operations into one: database writes in batches of hundreds, Kafka producer batches (`linger.ms`), metrics flushed every second. A single writer thread that drains a queue with `drainTo(batch, max)` gives batching and single-writer ownership at once. Bound the wait (size **or** time, whichever first) so latency stays predictable.

## Choosing a pattern

| Symptom | Pattern |
|---|---|
| state read constantly, changed rarely | immutable snapshot behind a volatile reference |
| ordering per entity, parallel across entities | partition by key |
| thundering herd on cache misses | single flight |
| producer faster than consumer | bounded queue with an explicit full policy |
| many tiny writes | batching with size and time limits |
| complex shared state with many writers | one owner thread (actor or event loop) receiving messages |

## Engineering scenario

A ledger service processed payment events from a queue with a 32-thread pool. Occasionally a refund was applied before the payment it refunded, making balances negative for a few milliseconds and triggering false fraud alerts. Locking per account fixed ordering but serialised the busiest merchant's account across all threads. A keyed executor by account restored per-account order, and the team added a bound per key so a single hot account could not hold unbounded memory.

## Common mistakes

- Sharing mutable objects and adding locks afterwards, instead of designing ownership.
- Unbounded queues between stages.
- Caching results but not in-flight work (thundering herd).
- Global locks to get per-entity ordering.
- Batching without a time limit (latency spikes at low traffic).

## Interview questions

??? question "How do you process events in order per customer but in parallel across customers?"
    Partition by customer: a keyed executor (one serial chain per key), a fixed set of single-threaded executors chosen by hash, or a log partitioned by key (Kafka). Bound the work queued per key.

??? question "What is the single-writer principle?"
    Give each piece of mutable state exactly one writing thread. Others send it messages or read published immutable snapshots. It removes write contention and most locking.

??? question "How do you prevent a thundering herd on a cache miss?"
    Coalesce concurrent loads: store the in-flight future per key so later callers wait for the same result; add jitter to expiries and refresh ahead of expiry.

## Exercises

1. Change the keyed executor so it removes a key's tail when it completes and nothing new was queued. What race must you avoid?
2. Design the pipeline above for 20,000 events per second: queue sizes, thread counts and what happens when the database slows down.

## Summary

Design ownership first: immutable data, confinement, single writers and published snapshots remove most locks. Partition by key for per-entity ordering with parallelism, coalesce duplicate loads with single flight, bound every queue so backpressure reaches the source, and batch small operations with size and time limits.
