---
level: Senior
priority: critical
objectives:
  - Choose between synchronized, ReentrantLock, ReadWriteLock and StampedLock
  - Build a bounded buffer with conditions and explain why waits loop
  - Use CountDownLatch, Semaphore and CyclicBarrier for coordination
related: [core-java/13-java-memory-model/happens-before.md, core-java/17-concurrency/concurrency-bugs.md, core-java/17-concurrency/atomics-and-cas.md]
refs: [api-locks, api-jucpkg, jls17, jep491]
---
# Locks and synchronizers

## synchronized versus ReentrantLock

Both give mutual exclusion **and** visibility (unlock happens-before the next lock of the same monitor).

| | `synchronized` | `ReentrantLock` |
|---|---|---|
| Release | automatic at block exit, even on exception | manual: always `unlock()` in `finally` |
| Try without blocking, or with timeout | no | `tryLock()`, `tryLock(timeout)` |
| Interruptible wait for the lock | no | `lockInterruptibly()` |
| Fairness option | no | `new ReentrantLock(true)` (slower, FIFO-ish) |
| Several wait conditions | one wait set per monitor | many `Condition` objects |
| Virtual threads | pinned the carrier before JDK 24; fixed by JEP 491 | never pinned |

Default to `synchronized` for simple critical sections; use `ReentrantLock` when you need timeouts, interruptibility or multiple conditions.

```java
lock.lock();
try {
    // critical section
} finally {
    lock.unlock();
}
```

## Conditions: a bounded buffer

A `Condition` lets threads wait for a state ("not full", "not empty") while releasing the lock. Waits must be in a `while` loop: wake-ups can be spurious, and another thread may have taken the item first.

```java title="BoundedBuffer.java"
import java.util.ArrayDeque;
import java.util.concurrent.locks.*;

public class BoundedBuffer<T> {
    private final ArrayDeque<T> items = new ArrayDeque<>();
    private final int capacity;
    private final ReentrantLock lock = new ReentrantLock();
    private final Condition notFull = lock.newCondition(), notEmpty = lock.newCondition();

    BoundedBuffer(int capacity) { this.capacity = capacity; }

    void put(T item) throws InterruptedException {
        lock.lock();
        try {
            while (items.size() == capacity) notFull.await();   // loop, never if
            items.addLast(item);
            notEmpty.signal();
        } finally { lock.unlock(); }
    }

    T take() throws InterruptedException {
        lock.lock();
        try {
            while (items.isEmpty()) notEmpty.await();
            T item = items.removeFirst();
            notFull.signal();
            return item;
        } finally { lock.unlock(); }
    }

    public static void main(String[] args) throws Exception {
        BoundedBuffer<Integer> buffer = new BoundedBuffer<>(4);
        int producers = 3, perProducer = 10_000;
        Thread[] ps = new Thread[producers];
        for (int p = 0; p < producers; p++) {
            ps[p] = Thread.ofPlatform().start(() -> {
                try { for (int i = 1; i <= perProducer; i++) buffer.put(i); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            });
        }
        long sum = 0;
        for (int i = 0; i < producers * perProducer; i++) sum += buffer.take();
        for (Thread t : ps) t.join();
        System.out.println("items consumed: " + producers * perProducer);
        System.out.println("sum: " + sum + " (expected " + producers * (long) perProducer * (perProducer + 1) / 2 + ")");
    }
}
```

```text title="Output"
items consumed: 30000
sum: 150015000 (expected 150015000)
```

In real code use `ArrayBlockingQueue`, which is exactly this; the point is to understand it.

## Read-write and stamped locks

- **`ReentrantReadWriteLock`**: many readers or one writer. Helps only when reads are long and frequent and writes rare; for short critical sections its bookkeeping often makes it slower than a plain lock. Writers can starve under constant reads in non-fair mode.
- **`StampedLock`**: adds **optimistic reads**: read without locking, then `validate(stamp)`; if a write happened, retry with a real read lock. Very fast for read-mostly data, but not reentrant and no conditions.

```java
long stamp = sl.tryOptimisticRead();
double cx = x, cy = y;                 // read fields into locals
if (!sl.validate(stamp)) {             // a writer intervened: fall back
    stamp = sl.readLock();
    try { cx = x; cy = y; } finally { sl.unlockRead(stamp); }
}
```

## Synchronizers

| Tool | Purpose | Reusable |
|---|---|---|
| `CountDownLatch(n)` | wait until n events have happened (startup, all tasks done) | no |
| `Semaphore(n)` | at most n holders at once (limit concurrent calls) | yes |
| `CyclicBarrier(n)` | n threads wait for each other, then all continue, repeatedly | yes |
| `Phaser` | barrier with a changing number of parties and phases | yes |
| `Exchanger` | two threads swap objects | yes |

A semaphore is the standard way to cap concurrency to a downstream, which is especially important with virtual threads where thread count no longer limits it:

```java title="SemaphoreLimit.java"
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public class SemaphoreLimit {
    public static void main(String[] args) throws Exception {
        Semaphore permits = new Semaphore(3);
        AtomicInteger inFlight = new AtomicInteger(), maxSeen = new AtomicInteger();
        CountDownLatch done = new CountDownLatch(20);

        try (ExecutorService vt = Executors.newVirtualThreadPerTaskExecutor()) {
            for (int i = 0; i < 20; i++) {
                vt.submit(() -> {
                    try {
                        permits.acquire();
                        try {
                            maxSeen.accumulateAndGet(inFlight.incrementAndGet(), Math::max);
                            Thread.sleep(20);                       // the slow downstream call
                            inFlight.decrementAndGet();
                        } finally { permits.release(); }
                    } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                    finally { done.countDown(); }
                });
            }
            done.await();
        }
        System.out.println("20 tasks on 20 virtual threads, concurrent calls never above 3: " + (maxSeen.get() <= 3));
    }
}
```

```text title="Output"
20 tasks on 20 virtual threads, concurrent calls never above 3: true
```

## Interview questions

??? question "Why must await or wait be called in a loop?"
    Spurious wake-ups are allowed, and between the signal and re-acquiring the lock another thread may change the state. The loop re-checks the condition. **Follow-up:** "signal or signalAll?" `signal` when any single waiter can proceed and all waiters wait for the same condition; `signalAll` when waiters wait for different things on one condition, or when unsure.

??? question "When is a ReadWriteLock slower than a plain lock?"
    When critical sections are short or writes are frequent: the extra state tracking and cache-line contention on the shared reader count cost more than the parallelism gains. Measure; consider `StampedLock` optimistic reads or immutable snapshots instead.

??? question "CountDownLatch versus CyclicBarrier?"
    A latch is a one-shot gate opened by n count-downs from any threads; waiting threads do not count. A barrier makes n participating threads wait for each other, then resets for the next round.

## Exercises

1. Replace the `ReentrantLock` in `BoundedBuffer` with `synchronized`, `wait` and `notifyAll`. Why is `notify` risky here?
2. Use a `CyclicBarrier` to run a simulation in steps where four workers must finish step k before any starts k + 1.

## Summary

`synchronized` is the simple default; `ReentrantLock` adds timeouts, interruptibility and conditions. Read-write and stamped locks pay off only for read-heavy, longer critical sections. Waits always loop. Latches, semaphores and barriers coordinate threads; semaphores are the way to bound concurrency to a downstream.
