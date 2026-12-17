---
level: Senior
priority: critical
objectives:
  - Explain fail-fast, weakly consistent and snapshot iteration
  - Describe ConcurrentHashMap's locking, counting and resizing
  - Write compound operations that stay atomic
  - Pick the right concurrent queue
prereqs: [core-java/07-collections/hashmap.md]
related: [core-java/13-java-memory-model/happens-before.md, core-java/14-interview-preparation/scenarios.md]
refs: [api-chm, chm-src, api-cowal, api-jucpkg]
---
# Iteration and concurrent collections

## Three iterator behaviours

| Kind | Classes | If modified during iteration |
|---|---|---|
| **Fail-fast** | `ArrayList`, `HashMap`, most of `java.util` | throws `ConcurrentModificationException`, best effort |
| **Weakly consistent** | `ConcurrentHashMap`, `ConcurrentLinkedQueue`, `ConcurrentSkipListMap` | never throws, may or may not show the change |
| **Snapshot** | `CopyOnWriteArrayList` | never throws, never shows the change |

Fail-fast works by comparing `modCount` with the value saved at iterator creation. The field is not volatile. It is a **bug detector**, not a safety mechanism, and the name misleads: one thread alone can trigger it. Safe ways to remove while iterating are `iterator.remove()` and `removeIf`.

## ConcurrentHashMap

### Why not just synchronize everything

`Collections.synchronizedMap` uses one lock for all operations, so readers block each other, and compound actions still need external locking. `ConcurrentHashMap` observes that reads vastly outnumber writes and that writes to different buckets do not conflict.

### How it works since Java 8

```mermaid
flowchart TD
    P["put(k, v)"] --> A{"table initialised?"}
    A -- no --> I["one thread initialises via CAS on sizeCtl"] --> A
    A -- yes --> B{"bucket empty?"}
    B -- yes --> C["CAS new node into the slot, no lock"]
    B -- no --> D{"forwarding node?"}
    D -- yes --> H["help move buckets, then retry"]
    D -- no --> E["synchronized on first node of bucket"]
    E --> F["update list or tree"]
    C --> G["addCount: striped counter cells"]
    F --> G
```

- **Reads take no lock.** Table slots are read with volatile semantics and `Node.val` and `Node.next` are `volatile`.
- **Writes** CAS into an empty bucket, or lock only the first node of that bucket. Contention requires two writers in the *same* bucket.
- **Resizing is cooperative.** Moved buckets hold a `ForwardingNode`. A writer that hits one helps with the transfer; a reader is redirected to the new table.
- **Counting is striped**, like `LongAdder`. `size()` sums cells and is an estimate while updates run. Use `mappingCount()` for a `long`.

Java 7 used 16 lock segments. If an interviewer asks about `concurrencyLevel`, explain that it is now only a sizing hint.

### Atomic compound operations

```java title="Atomic.java"
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.LongAdder;

public class Atomic {
    public static void main(String[] args) throws Exception {
        var racy = new ConcurrentHashMap<String, Integer>(Map.of("k", 0));
        var safe = new ConcurrentHashMap<String, Integer>();
        var adders = new ConcurrentHashMap<String, LongAdder>();
        try (var pool = Executors.newFixedThreadPool(8)) {
            for (int t = 0; t < 8; t++) pool.submit(() -> {
                for (int i = 0; i < 50_000; i++) {
                    racy.put("k", racy.get("k") + 1);                         // two atomic calls, not one
                    safe.merge("k", 1, Integer::sum);
                    adders.computeIfAbsent("k", k -> new LongAdder()).increment();
                }
            });
        }
        System.out.println("racy lost updates: " + (racy.get("k") < 400_000));
        System.out.println(safe.get("k") + " " + adders.get("k").sum());
    }
}
```

```text title="Output"
racy lost updates: true
400000 400000
```

!!! danger "Inside compute functions"
    `compute`, `merge` and `computeIfAbsent` hold the bucket lock while your function runs. Keep it short, do no I/O, and **never touch the same map** inside it: that can throw `IllegalStateException: Recursive update` or deadlock with another thread. `computeIfAbsent` also locks even when the key exists in some paths, so on very hot keys call `get` first.

## Other concurrent collections

| Class | Mechanism | Use for |
|---|---|---|
| `CopyOnWriteArrayList` | copies the array on each write | listeners, routing tables: read-mostly and small |
| `ConcurrentSkipListMap` | probabilistic levels, CAS | sorted concurrent map |
| `ArrayBlockingQueue` | one lock, two conditions, bounded | back-pressure with predictable memory |
| `LinkedBlockingQueue` | separate put and take locks | higher throughput; **unbounded by default** |
| `SynchronousQueue` | no storage, direct hand-off | `newCachedThreadPool` |
| `DelayQueue` | heap ordered by expiry | in-process timers |
| `ConcurrentLinkedQueue` | lock-free | non-blocking producers and consumers |

## Engineering scenario: an unbounded queue

`Executors.newFixedThreadPool(50)` uses an unbounded `LinkedBlockingQueue`. When a dependency slowed from 20 ms to 2 s, tasks arrived faster than they finished, the queue reached millions of entries, and the service died of `OutOfMemoryError` ten minutes later. By then every queued request had long timed out at the client. A bounded queue with a rejection policy would have failed some requests quickly and protected the rest. *Every queue needs a limit and a decision about what happens at the limit.*

## Interview questions

??? question "Is ConcurrentHashMap fully thread-safe?"
    Each method is atomic and safely publishes values. Sequences of calls are not atomic. `if (!map.containsKey(k)) map.put(k, v)` is a race; use `putIfAbsent`. And the *values* need their own safety: a shared `ArrayList` inside the map is still unsafe.

??? question "What memory guarantee does it give?"
    Actions before putting a key or value happen-before actions after another thread's access that sees it. So a fully built object can be published through the map without extra synchronization.

??? question "Why does it use synchronized instead of ReentrantLock per bucket?"
    Memory. A lock object per bucket would be wasteful; every Java object can already act as a monitor, and an uncontended monitor is cheap. The JVM can also optimize it further.

??? question "How would you iterate over a consistent snapshot of a ConcurrentHashMap?"
    You cannot with the map alone. Either hold an immutable map in a `volatile` or `AtomicReference` field and replace it on write, or accept weak consistency. Copying with `new HashMap<>(chm)` is not atomic either.

## Exercises

1. Implement a memoizer that computes each key at most once without holding a bucket lock during the computation. Hint: store `FutureTask` or `CompletableFuture` values.
2. Show the deadlock or exception from a recursive `computeIfAbsent`.

## Summary

Fail-fast detects bugs, weak consistency permits progress, snapshots cost copies. `ConcurrentHashMap` reads without locks, writes per bucket and resizes cooperatively. Use its atomic methods for compound steps, and bound every queue.
