---
level: Senior
priority: critical
objectives:
  - Use the happens-before rules to prove or refute correctness
  - State what volatile guarantees and what it does not
  - Explain how synchronized gives visibility as well as exclusion
prereqs: [core-java/13-java-memory-model/index.md]
related: [core-java/13-java-memory-model/safe-publication.md, core-java/13-java-memory-model/barriers.md, core-java/07-collections/iteration-and-concurrent.md]
refs: [jls17, api-jucpkg, jsr133faq, jep491, jep374]
---
# Happens-before, volatile and synchronized

## Why a partial order

Promising a global order of everything would forbid all optimizations. The JMM promises order only **where you ask for it**. The relation is called *happens-before* (HB):

> If A happens-before B, then the effects of A are visible to B, and A is ordered before B from B's point of view.

It does **not** mean that A really runs earlier in time. And without HB, time means nothing: a write done a second earlier may remain invisible.

## The rules

1. **Program order**: within one thread, each action HB every later action in that thread.
2. **Monitor lock**: an unlock HB every *subsequent* lock of the **same** monitor.
3. **Volatile**: a write to a volatile field HB every *subsequent* read of the **same** field.
4. **Thread start**: `t.start()` HB every action in `t`.
5. **Thread join**: every action in `t` HB a successful return from `t.join()`.
6. **Interruption**: calling `interrupt()` HB the target detecting it.
7. **Default values**: writing the default value HB the first action of every thread.
8. **Transitivity**: A HB B and B HB C imply A HB C.

`java.util.concurrent` adds its own: putting into a concurrent collection HB taking out; submitting a task HB running it; a task's actions HB `Future.get()`; `countDown()` HB return from `await()`; releasing a `Lock` HB the next acquisition.

## Proving a program correct

```java title="Handoff.java"
public class Handoff {
    static int payload;                 // plain
    static volatile boolean ready;

    public static void main(String[] args) throws Exception {
        Thread reader = new Thread(() -> {
            while (!ready) Thread.onSpinWait();     // (3)
            System.out.println(payload);            // (4)
        });
        reader.start();
        payload = 42;                               // (1)
        ready = true;                               // (2)
        reader.join();
    }
}
```

```text title="Output"
42
```

```mermaid
sequenceDiagram
    participant W as Writer
    participant M as volatile ready
    participant R as Reader
    W->>W: (1) payload = 42
    Note over W: (1) HB (2), program order
    W->>M: (2) ready = true
    M-->>R: (3) reads true
    Note over M,R: (2) HB (3), volatile rule
    R->>R: (4) reads payload
    Note over W,R: transitivity: (1) HB (4), must print 42
```

Without `volatile`, rule 3 disappears and the chain breaks. Then both an endless loop and the output `0` are permitted.

This **piggybacking** is powerful: one volatile write publishes *everything* written before it. It is also fragile. Moving `ready = true` up one line destroys the proof. So write down the reasoning where you depend on it.

## What volatile guarantees

- **Visibility**: a read returns the most recent write in synchronization order.
- **Ordering**: accesses before a volatile write cannot move after it, accesses after a volatile read cannot move before it. All volatile accesses form one total order.
- **Atomic 64-bit access** for `long` and `double`.

## What volatile does not guarantee

**Compound actions are not atomic.**

```java title="Lost.java"
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

public class Lost {
    static volatile int hits;
    static final AtomicInteger atomic = new AtomicInteger();
    public static void main(String[] args) {
        try (var pool = Executors.newFixedThreadPool(4)) {
            for (int t = 0; t < 4; t++) pool.submit(() -> {
                for (int i = 0; i < 250_000; i++) { hits++; atomic.incrementAndGet(); }
            });
        }
        System.out.println("volatile lost updates: " + (hits < 1_000_000) + ", atomic: " + atomic);
    }
}
```

```text title="Output"
volatile lost updates: true, atomic: 1000000
```

In separate runs with only the volatile counter, about 264,000 to 350,000 of one million increments survived.

Other limits:

- `volatile int[] a` makes the **reference** volatile, not the elements. Use `AtomicIntegerArray` or a `VarHandle`.
- Invariants over two volatile fields can still be seen half updated. Put both into one immutable object behind one volatile reference.
- `if (flag) act();` remains check-then-act.

**Use it for**: stop flags, publishing immutable snapshots, one writer with many readers.

## How synchronized works

`synchronized` gives **mutual exclusion** and, by rule 2, **visibility**. The second half is often forgotten:

```java
class Counter {
    private int value;
    synchronized void increment() { value++; }
    int get() { return value; }              // BUG: no lock, so possibly stale for ever
}
```

Both sides must lock the **same** monitor. Locking only the writer proves nothing about the reader.

```mermaid
sequenceDiagram
    participant A as Thread A
    participant L as monitor of counter
    participant B as Thread B
    A->>L: lock
    A->>A: value = 1
    A->>L: unlock
    Note over L: everything A did before unlock ...
    B->>L: lock the same monitor
    Note over B: ... is visible after this lock
    B->>B: reads 1
    B->>L: unlock
```

### Monitor implementation in HotSpot

- **Uncontended**: a *lightweight* lock, done with CAS on the object header.
- **Contended** or when `wait()` is called: *inflated* to an `ObjectMonitor` with an entry list and a wait set. Waiting threads spin briefly and then park.
- *Biased locking* was disabled in 15 and removed later. Do not present it as current.
- Monitors are **reentrant** and not fair.

### wait and notify

```java
synchronized (lock) {
    while (!condition) lock.wait();     // loop: spurious wake-ups, and others may be faster
    // the condition holds and we own the lock
}
```

`wait` releases the monitor atomically with going to sleep. If it did not, a notification could fall between the check and the sleep and be lost.

## volatile, lock or atomic?

| Need | Choose |
|---|---|
| One flag or immutable snapshot | `volatile` |
| Counter or single-variable update | `AtomicLong`; `LongAdder` under heavy contention |
| Invariant over several fields | `synchronized` or `ReentrantLock` |
| Timeout, interruptible, several conditions | `ReentrantLock` |
| Many readers, long read sections | `ReadWriteLock`, after measuring |
| Read-mostly and tiny sections | `StampedLock` optimistic read, with care |

## Interview questions

??? question "Is this correct? Thread 1: `a = 1; v = 1;` Thread 2: `if (v == 1) print(a)`, with v volatile."
    Yes. If thread 2 reads 1 from `v`, the write to `v` happens-before that read, and by program order and transitivity `a = 1` is visible. If it does not read 1, it prints nothing. Change the order of thread 1's statements and the guarantee is gone.

??? question "Two threads synchronize on different objects. Is there any guarantee?"
    None between them, neither exclusion nor visibility. Frequent causes: synchronizing on a reassigned field, on a boxed value, or instance lock against `static synchronized`.

??? question "Is an empty synchronized block useful?"
    In theory it establishes HB with the previous unlock of the same monitor, but only if the other side uses that monitor. If the JIT proves the lock object is thread-local, it removes the block altogether. Never design with it.

??? question "Does volatile flush caches?"
    No. Caches are coherent. A volatile write has to leave the store buffer before later volatile reads take effect, and the compiler may not keep the value in a register. The cost is in the ordering constraint and cache-line transfer, not in flushing to RAM.

## Exercises

1. For each line of a producer-consumer with `ArrayBlockingQueue`, name the HB rule that makes the consumer see the item's fields.
2. Find a class with synchronized setters and unsynchronized getters in your code. Fix it and explain the proof.

## Summary

Correctness means finding a happens-before chain from each write to the read that needs it. Volatile gives visibility and order but not compound atomicity. Locks give both, when both sides use the same one.
