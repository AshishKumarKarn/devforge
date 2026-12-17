---
level: Senior
priority: critical
objectives:
  - Explain compare-and-set and write a CAS retry loop
  - Choose between AtomicLong, LongAdder and a lock for counters under contention
  - Recognise the ABA problem and prevent it
related: [core-java/13-java-memory-model/barriers.md, core-java/07-collections/iteration-and-concurrent.md, core-java/17-concurrency/locks-and-synchronizers.md]
refs: [api-atomic, api-longadder, api-varhandle, jcstress]
---
# Atomics and CAS

## Why count++ is broken

`count++` is three steps: read, add, write. Two threads can both read 41 and both write 42. This program usually loses updates (its result varies, so it has no expected output):

```java title="LostUpdates.java"
public class LostUpdates {
    static int count = 0;
    public static void main(String[] args) throws Exception {
        Runnable r = () -> { for (int i = 0; i < 1_000_000; i++) count++; };
        Thread a = new Thread(r), b = new Thread(r);
        a.start(); b.start(); a.join(); b.join();
        System.out.println("expected 2000000, got " + count);
    }
}
```

`volatile` does not fix it: it makes each read and write visible, not the read-modify-write atomic.

## Compare-and-set

CPUs provide an atomic instruction (`LOCK CMPXCHG` on x86, `LDXR`/`STXR` or `CAS` on ARM): "set the value to *new* only if it is still *expected*; tell me whether it worked". Every atomic class is built on it, through `VarHandle` (or `Unsafe` internally).

The retry loop: read, compute, try to swap, retry on failure.

```java title="CasLoop.java"
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

public class CasLoop {
    static final AtomicLong max = new AtomicLong(Long.MIN_VALUE);

    static void recordMax(long value) {
        long current;
        do {
            current = max.get();
            if (value <= current) return;              // nothing to do
        } while (!max.compareAndSet(current, value));  // someone changed it: re-read and retry
    }

    public static void main(String[] args) throws Exception {
        AtomicInteger atomic = new AtomicInteger();
        LongAdder adder = new LongAdder();
        try (ExecutorService pool = Executors.newFixedThreadPool(8)) {
            for (int t = 0; t < 8; t++) {
                int seed = t;
                pool.submit(() -> {
                    for (int i = 0; i < 250_000; i++) {
                        atomic.incrementAndGet();
                        adder.increment();
                        recordMax((long) seed * 1_000_000 + i);
                    }
                });
            }
        }
        System.out.println("AtomicInteger: " + atomic.get());
        System.out.println("LongAdder:     " + adder.sum());
        System.out.println("max recorded:  " + max.get());
        // updateAndGet hides the loop; the function may run more than once, so it must have no side effects
        System.out.println("updateAndGet:  " + atomic.updateAndGet(v -> v / 2));
    }
}
```

```text title="Output"
AtomicInteger: 2000000
LongAdder:     2000000
max recorded:  7249999
updateAndGet:  1000000
```

## AtomicLong versus LongAdder

Under heavy contention, every thread's CAS on one `AtomicLong` fights for the same cache line; most fail and retry. **`LongAdder`** keeps a base value plus an array of padded **cells**; a thread that fails a CAS moves to its own cell, and `sum()` adds them up.

| | `AtomicLong` | `LongAdder` |
|---|---|---|
| Throughput with many writers | degrades | scales |
| Exact current value | yes, `get()` | `sum()` is not an atomic snapshot |
| Compare-and-set | yes | no |
| Use for | sequence numbers, ids, CAS state | statistics, metrics, hit counters |

`ConcurrentHashMap.merge(key, 1L, Long::sum)` or `computeIfAbsent(k, x -> new LongAdder()).increment()` give per-key counters.

## Lock-free data structures

`ConcurrentLinkedQueue` (Michael-Scott queue) and `ConcurrentSkipListMap` use CAS on node links. Lock-free means some thread always makes progress, even if others are paused; it does **not** mean faster in all cases. Under high contention a well-implemented lock can beat a CAS loop that keeps failing.

## The ABA problem

A CAS checks that the value is the same, not that **nothing happened**. Thread 1 reads A; thread 2 changes A to B and back to A; thread 1's CAS succeeds although the state changed in between. In a lock-free stack this can corrupt links when a node is popped, freed or reused, and pushed again.

```java title="AbaStamp.java"
import java.util.concurrent.atomic.*;

public class AbaStamp {
    public static void main(String[] args) {
        AtomicReference<String> plain = new AtomicReference<>("A");
        String seen = plain.get();
        plain.set("B"); plain.set("A");                    // another thread: A -> B -> A
        System.out.println("plain CAS succeeds after A->B->A:   " + plain.compareAndSet(seen, "C"));

        AtomicStampedReference<String> stamped = new AtomicStampedReference<>("A", 0);
        int[] stampHolder = new int[1];
        String seenRef = stamped.get(stampHolder);
        int seenStamp = stampHolder[0];
        stamped.set("B", seenStamp + 1); stamped.set("A", seenStamp + 2);
        System.out.println("stamped CAS succeeds after A->B->A: " + stamped.compareAndSet(seenRef, "C", seenStamp, seenStamp + 1));
        System.out.println("stamp is now " + stamped.getStamp());
    }
}
```

```text title="Output"
plain CAS succeeds after A->B->A:   true
stamped CAS succeeds after A->B->A: false
stamp is now 2
```

In Java, garbage collection prevents the worst form (memory reuse while a thread still holds a reference), but ABA still matters when values can legitimately return to an earlier state. Version stamps fix it.

## Interview questions

??? question "How does AtomicInteger.incrementAndGet work?"
    It is a compare-and-set on a volatile int through a `VarHandle` (on x86 the JIT emits a single `LOCK XADD`). It has volatile visibility semantics. **Follow-up:** "Why can LongAdder be faster?" It spreads contended updates over per-thread cells, avoiding failed CAS retries on one cache line, at the cost of an inexact `sum()` during updates.

??? question "Is lock-free always faster?"
    No. Lock-free guarantees system-wide progress, not speed. CAS loops under heavy contention waste work; locks can queue threads efficiently. Measure with JMH.

??? question "What is ABA and how do you fix it?"
    A CAS succeeds because the value matches, although it changed and changed back. Add a version: `AtomicStampedReference`, or a counter packed with the value, so every change is detectable.

## Exercises

1. Benchmark `AtomicLong` against `LongAdder` with 1, 4 and 16 threads using JMH.
2. Implement a lock-free stack with `AtomicReference<Node>` and explain where ABA could appear.

## Summary

Read-modify-write needs atomicity, which `volatile` does not give. CAS retry loops build atomic operations; `LongAdder` scales contended counters; lock-free is about progress, not guaranteed speed; version stamps defend against ABA.
