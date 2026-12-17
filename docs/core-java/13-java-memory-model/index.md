---
level: Senior
priority: critical
objectives:
  - Separate the JVM's memory layout from the Java Memory Model
  - Explain why a thread may never see another thread's write
  - Distinguish atomicity, visibility and ordering with an example of each
  - Define data race and race condition, and show that neither implies the other
related: [core-java/13-java-memory-model/happens-before.md, core-java/13-java-memory-model/safe-publication.md, core-java/13-java-memory-model/barriers.md, core-java/11-jvm/memory.md, core-java/17-concurrency/index.md]
refs: [jls17, jsr133faq, shipilev-jmm, jcstress]
---
# Why the memory model exists

## Two things with similar names

| | JVM memory structure | Java Memory Model (JMM) |
|---|---|---|
| Question | Where is data stored? | Which values may a read return? |
| Content | heap, stacks, Metaspace | rules about reads, writes, locks, `volatile`, `final` |
| Defined in | JVMS chapter 2 | JLS chapter 17.4 |

If an interviewer asks about the memory *model* and you describe Eden, you answered a different question.

## The problem

Intuition says threads take turns executing lines in order against one shared memory. That is **sequential consistency**. No modern system provides it by default, because it would be too slow:

- **The compiler** keeps variables in registers, removes repeated reads, hoists them out of loops and reorders independent statements.
- **The CPU** executes out of order and holds writes in a *store buffer* before they reach the cache.
- **Caches** are coherent on all mainstream hardware, so the popular explanation "the value is stuck in the other core's cache" is mostly wrong. Store buffers and the JIT are the real culprits.

```mermaid
flowchart LR
    subgraph C1["Core 1"]
        R1["registers"] --> SB1["store buffer"] --> L1["L1 and L2"]
    end
    subgraph C2["Core 2"]
        R2["registers"] --> SB2["store buffer"] --> L2["L1 and L2"]
    end
    L1 <-->|"coherence protocol"| L3["shared cache and memory"]
    L2 <--> L3
```

All these optimizations preserve the meaning of a **single** thread (*as-if-serial*). They become visible only when another thread looks without coordination. The JMM is the contract: *if you follow these rules, your program behaves as if it were sequentially consistent. If not, here is the limited set of surprises that may happen.*

## Surprise 1: the update that never arrives

```java title="Stuck.java"
public class Stuck {
    static boolean stop;                       // try again with volatile
    public static void main(String[] args) throws Exception {
        Thread worker = new Thread(() -> { long spins = 0; while (!stop) spins++; System.out.println("stopped"); });
        worker.setDaemon(true);
        worker.start();
        Thread.sleep(500);
        stop = true;
        worker.join(2_000);
        System.out.println("worker still running: " + worker.isAlive());
    }
}
```

```text title="Output"
worker still running: true
```

That is the real output. The JIT compiled the loop, saw that nothing *in this thread* changes `stop`, and read it once before the loop: `if (!stop) while (true) spins++`. The transformation is legal. It is not a delay: the value will **never** be seen. With `volatile` the worker stops at once.

!!! tip "Why adding a println often 'fixes' it"
    `println` synchronizes and is opaque to the JIT, which prevents hoisting. A bug that disappears when you log it is a strong hint of a data race.

## Surprise 2: reordering you can count

```java title="StoreBuffering.java"
import java.util.concurrent.CyclicBarrier;

public class StoreBuffering {
    public static void main(String[] args) throws Exception {
        int rounds = 200_000, pad = 16;                        // padding reduces false sharing
        int[] x = new int[rounds * pad], y = new int[rounds * pad], r1 = new int[rounds], r2 = new int[rounds];
        var start = new CyclicBarrier(2);
        Thread a = new Thread(() -> { await(start); for (int i = 0; i < rounds; i++) { x[i * pad] = 1; r1[i] = y[i * pad]; } });
        Thread b = new Thread(() -> { await(start); for (int i = 0; i < rounds; i++) { y[i * pad] = 1; r2[i] = x[i * pad]; } });
        a.start(); b.start(); a.join(); b.join();
        int impossible = 0;
        for (int i = 0; i < rounds; i++) if (r1[i] == 0 && r2[i] == 0) impossible++;
        System.out.println("both read 0 in " + impossible + " of " + rounds + " rounds");
    }
    static void await(CyclicBarrier b) { try { b.await(); } catch (Exception e) { throw new IllegalStateException(e); } }
}
```

Each thread writes its own variable and then reads the other's. In any interleaving, at least one write comes first, so *both* reads returning 0 should be impossible. Five runs on an Apple M1 with JDK 26 counted **22398, 7108, 1982, 1519 and 2055** such rounds. With volatile array access (`AtomicIntegerArray`), it was **0** each time.

It happens on x86 too: a load may overtake an earlier store that still sits in the store buffer.

## Three separate properties

| Property | Question | Broken by | Provided by |
|---|---|---|---|
| **Atomicity** | Is the action indivisible? | `count++`: read, add, write | locks, atomics |
| **Visibility** | Will others see my write? | caching in registers, hoisting | `volatile`, locks, happens-before |
| **Ordering** | Do others see my writes in my order? | reordering by compiler and CPU | same |

Reads and writes of references and all primitives except `long` and `double` are atomic. Non-volatile `long` and `double` **may be split** into two 32-bit halves (JLS 17.7). 64-bit HotSpot does not split them, but the specification permits it.

## Data race versus race condition

- **Data race**, a precise term: two threads access the same non-volatile variable, at least one writes, and the accesses are not ordered by happens-before.
- **Race condition**, a logical term: the result depends on timing.

| | Data race | No data race |
|---|---|---|
| **Race condition** | `count++` on a plain field | `if (!map.containsKey(k)) map.put(k, v)` on a `ConcurrentHashMap` |
| **No race condition** | `String.hashCode` caching: racy but harmless | correct code |

The upper right cell matters most in practice. Replacing a `HashMap` with a `ConcurrentHashMap` removes the data race and leaves the bug.

**The guarantee (DRF-SC).** A program without data races behaves as if it were sequentially consistent. Synchronize properly and you may reason with simple interleavings again.

## Where data lives for a thread

Locals, parameters and captured values are confined to a thread and never need synchronization. Instance fields, static fields and array elements are shared. The old JMM spoke of "working memory" and "main memory". That is a useful metaphor, but the specification since Java 5 is expressed as an ordering of actions, not copies.

## Interview questions

??? question "Why might a thread not see another thread's update?"
    Because without a happens-before relationship the JMM permits it. In practice, the JIT reads the field once and keeps it in a register, or the writing core still holds the value in its store buffer. The first may last for ever, the second nanoseconds. Cache incoherence is not the reason on mainstream hardware.

??? question "Does Thread.sleep or yield establish visibility?"
    No. The JLS says explicitly that neither has synchronization semantics. The compiler need not reload fields after them.

??? question "My program has had this race for years without a problem. Is it correct?"
    It is untested luck. A different JIT decision, a JDK upgrade or a move from x86 to ARM can expose it. The last is very common now, with Graviton and Apple Silicon, because ARM allows more reordering.

## Exercises

1. Change `stop` to `volatile` and confirm. Then instead add `Thread.onSpinWait()` to the loop and explain the result.
2. Classify five concurrency bugs you remember as data race, race condition or both.

## Summary

Optimizations are invisible to one thread and visible to others. The JMM defines what they may see. Atomicity, visibility and ordering are separate. Data-race-free programs are sequentially consistent.
