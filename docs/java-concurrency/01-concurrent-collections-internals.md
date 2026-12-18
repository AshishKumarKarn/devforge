---
level: Senior
priority: critical
summary: How ConcurrentHashMap works since Java 8, CAS into empty bins, locking only the bin head, treeified bins, cooperative resizing and striped size counting, plus atomic compound operations, the blocking queue family, CopyOnWriteArrayList and ConcurrentSkipListMap, with a runnable demo.
objectives:
  - Explain ConcurrentHashMap's write path, read path, resizing and size counting
  - Use atomic compound operations instead of check-then-act
  - Choose the right queue or concurrent collection for a workload
related: [core-java/07-collections/index.md, core-java/17-concurrency/atomics-and-cas.md, java-concurrency/03-lock-free-data-structures.md]
refs: [api-chm, chm-src, api-concurrent]
---
# Concurrent collections internals

## Why not a synchronized map?

`Collections.synchronizedMap(new HashMap<>())` puts **one lock** around every operation: readers block writers and each other, and iterating needs manual `synchronized (map)`. Java 5's `ConcurrentHashMap` used 16 **segments**, each with its own lock. Java 8 rewrote it with **finer** synchronisation, which is how it still works today.

## ConcurrentHashMap since Java 8

The map is an array (`table`) of **bins**. A key's bin is `spread(hashCode) & (n - 1)`, where `spread` mixes the high bits into the low ones.

```mermaid
flowchart TD
    P["put(k, v)"] --> E{"bin empty?"}
    E -->|"yes"| CAS["CAS a new node into the bin (no lock)"]
    E -->|"forwarding node"| H["help with the resize, then retry"]
    E -->|"no"| S["synchronized on the bin's first node"]
    S --> LT{"list or tree?"}
    LT -->|"list"| L["walk, replace or append; treeify at 8 nodes if table >= 64"]
    LT -->|"tree"| T["red-black tree insert"]
    L --> C["addCount: CAS baseCount, or a CounterCell under contention"]
    T --> C
    CAS --> C
    C --> R{"size above sizeCtl (0.75 n)?"}
    R -->|"yes"| RS["resize: threads transfer strides of bins, leaving forwarding nodes"]
```

| Part | How it works |
|---|---|
| **Reads** (`get`) | no locking: volatile reads of the table and node fields; safe because nodes are published safely |
| **Insert into empty bin** | a single CAS |
| **Other writes** | `synchronized` on the **first node of that bin only**: writers to different bins never contend |
| **Long bins** | converted to red-black trees at 8 nodes (if the table has at least 64 bins), back to lists at 6: protects against many colliding hashes |
| **Resize** | doubles the table; threads that encounter it **help** by moving strides of bins; moved bins hold a `ForwardingNode` that redirects reads to the new table |
| **size()** | `baseCount` plus an array of `CounterCell`s, the same striping idea as `LongAdder`; the result is an **estimate** while updates run |
| **Iteration** | **weakly consistent**: never throws `ConcurrentModificationException`, may or may not show concurrent updates |
| **nulls** | rejected for keys and values: `get` returning `null` must mean "absent" without a race-prone `containsKey` |

## Atomic compound operations

Every individual call is thread-safe, but a **sequence** of calls is not: `if (!map.containsKey(k)) map.put(k, create())` can create twice. Use the atomic forms:

| Need | Use |
|---|---|
| create once per key | `computeIfAbsent(k, key -> create())` |
| count or accumulate | `merge(k, 1L, Long::sum)` |
| update based on current value | `compute(k, (key, old) -> ...)` |
| insert if absent, keep existing | `putIfAbsent` |
| conditional replace or remove | `replace(k, expected, next)`, `remove(k, expected)` |

The function passed to `compute*` and `merge` runs **while holding the bin lock**. Keep it short, never block in it, and never modify the same map from inside it: that can throw `IllegalStateException("Recursive update")` or deadlock.

```java title="ConcurrentMapDemo.java"
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public class ConcurrentMapDemo {
    static int spread(int h) { return (h ^ (h >>> 16)) & 0x7fffffff; }    // as in ConcurrentHashMap

    public static void main(String[] args) {
        // 1) 8 threads count page hits with merge: no lost updates
        ConcurrentHashMap<String, Long> hits = new ConcurrentHashMap<>();
        try (ExecutorService pool = Executors.newFixedThreadPool(8)) {
            for (int t = 0; t < 8; t++)
                pool.submit(() -> { for (int i = 0; i < 10_000; i++) hits.merge("page-" + (i % 4), 1L, Long::sum); });
        }
        System.out.println("1) hits = " + new TreeMap<>(hits) + ", total = " + hits.values().stream().mapToLong(Long::longValue).sum());

        // 2) 16 threads ask for the same expensive object: computeIfAbsent creates it once
        ConcurrentHashMap<String, Object> cache = new ConcurrentHashMap<>();
        AtomicInteger created = new AtomicInteger();
        CountDownLatch start = new CountDownLatch(1);
        try (ExecutorService pool = Executors.newVirtualThreadPerTaskExecutor()) {
            for (int t = 0; t < 16; t++)
                pool.submit(() -> {
                    start.await();
                    return cache.computeIfAbsent("config", k -> { created.incrementAndGet(); return new Object(); });
                });
            start.countDown();
        }
        System.out.println("2) computeIfAbsent from 16 threads, factory calls = " + created.get());

        // 3) which bin a key lands in, in a table of 16
        for (String key : List.of("order-1", "order-2", "user-42"))
            System.out.printf("3) %-8s hash=%11d  bin=%2d of 16%n", key, key.hashCode(), spread(key.hashCode()) & 15);

        // 4) resize thresholds (0.75 of the table size)
        StringBuilder sb = new StringBuilder("4) resize when size exceeds:");
        for (int n = 16; n <= 256; n <<= 1) sb.append(' ').append(n).append("->").append(n - (n >>> 2));
        System.out.println(sb);

        // 5) nulls are rejected
        try { cache.put("x", null); } catch (NullPointerException e) { System.out.println("5) put(\"x\", null) -> NullPointerException"); }

        // 6) weakly consistent iteration: modifying while iterating is allowed
        int seen = 0;
        for (String k : hits.keySet()) { hits.put(k + "-copy", 0L); seen++; }
        System.out.println("6) iterated while inserting, no ConcurrentModificationException; visited at least 4: " + (seen >= 4));
    }
}
```

```text title="Output"
1) hits = {page-0=20000, page-1=20000, page-2=20000, page-3=20000}, total = 80000
2) computeIfAbsent from 16 threads, factory calls = 1
3) order-1  hash=-1207111310  bin=14 of 16
3) order-2  hash=-1207111309  bin=15 of 16
3) user-42  hash= -147182656  bin=10 of 16
4) resize when size exceeds: 16->12 32->24 64->48 128->96 256->192
5) put("x", null) -> NullPointerException
6) iterated while inserting, no ConcurrentModificationException; visited at least 4: true
```

## The blocking queue family

| Queue | Bounded | Implementation | Use |
|---|---|---|---|
| `ArrayBlockingQueue` | yes (fixed) | array, **one** lock, two conditions | bounded producer-consumer with predictable memory |
| `LinkedBlockingQueue` | optional (default `Integer.MAX_VALUE`) | linked nodes, **separate put and take locks** | higher throughput; always give a capacity |
| `SynchronousQueue` | zero capacity | direct hand-off | `Executors.newCachedThreadPool`; producer waits for a consumer |
| `LinkedTransferQueue` | no | lock-free, `transfer` waits for a consumer | hand-off with buffering |
| `PriorityBlockingQueue` | no | heap with one lock | priority work queues (beware starvation) |
| `DelayQueue` | no | priority by delay | scheduled expiry, retry-after |
| `ConcurrentLinkedQueue` | no, non-blocking | lock-free Michael-Scott queue | non-blocking queues, see [lock-free](03-lock-free-data-structures.md) |

An **unbounded** queue in front of a slow consumer is a memory leak with a delay: always bound queues and decide what happens when full (block, reject, drop, shed load).

## Other concurrent collections

- **`CopyOnWriteArrayList`/`Set`**: every write copies the array; iterators see an immutable snapshot. Perfect for read-mostly data such as listener lists; terrible for frequent writes.
- **`ConcurrentSkipListMap`/`Set`**: sorted, lock-free, O(log n), with concurrent range views (`headMap`, `ceilingKey`). The concurrent replacement for `TreeMap`, for example for order books or time-indexed data.
- **`ConcurrentHashMap.newKeySet()`**: a concurrent `Set`.
- `Collections.synchronized*`: one lock; acceptable for low contention; iterate under `synchronized`.

## Engineering scenario

A pricing service cached exchange rates with `if (!cache.containsKey(pair)) cache.put(pair, fetchRate(pair))`. At market open, 200 requests for the same pair missed together and sent 200 identical calls to a rate-limited provider, which then throttled the service. Switching to `computeIfAbsent` was not enough, because `fetchRate` was a 300 ms HTTP call and would then block the bin's lock for every key in that bin. The final design cached a `CompletableFuture` per pair with `computeIfAbsent`, so the lock was held only to create the future and concurrent callers shared the single in-flight fetch (the single-flight pattern in [design patterns](04-concurrency-design-patterns.md)).

## Common mistakes

- Check-then-act with `containsKey` and `put`.
- Slow or blocking work inside `compute`, `computeIfAbsent` or `merge`.
- Relying on `size()` or `isEmpty()` for decisions while others write.
- Unbounded `LinkedBlockingQueue` in executors and pipelines.
- `CopyOnWriteArrayList` for write-heavy data.

## Interview questions

??? question "How does ConcurrentHashMap achieve thread safety without locking the whole map?"
    Reads are lock-free volatile reads. A write into an empty bin is a CAS; other writes lock only the first node of the target bin. Resizing is shared among threads using forwarding nodes, and the size is kept in striped counter cells.

??? question "Why does ConcurrentHashMap not allow null keys or values?"
    So that `get` returning `null` unambiguously means "absent". With nulls, distinguishing "mapped to null" from "absent" would need a second call, which is racy in a concurrent map.

??? question "Is ConcurrentHashMap.size() accurate?"
    It is exact when no updates are in progress, otherwise an estimate summed from the base count and counter cells. Do not use it for coordination.

??? question "ArrayBlockingQueue or LinkedBlockingQueue?"
    ArrayBlockingQueue: fixed memory, one lock. LinkedBlockingQueue: separate put and take locks, so producers and consumers contend less, but it allocates a node per element and is unbounded unless you give a capacity.

## Exercises

1. Write a word counter that 8 threads update with `merge`, then the same with `get` and `put`. Run both several times and compare totals.
2. Why might `computeIfAbsent` with a 300 ms loader slow down requests for **other** keys?

## Summary

ConcurrentHashMap reads without locks, writes with a CAS or a per-bin lock, treeifies long bins, resizes cooperatively and counts with striped cells. Use its atomic compound methods instead of check-then-act, and keep their functions short. Bound every queue; use copy-on-write for read-mostly lists and skip lists for sorted concurrent data.
