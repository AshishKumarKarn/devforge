---
level: Senior
priority: critical
summary: An advanced Java concurrency interview bank covering collections internals, fork/join, lock-free code, design patterns, structured concurrency, reactive streams, testing and performance, plus classic coding problems such as print in order and odd-even printing, and a 45-minute mock with a rubric.
objectives:
  - Answer advanced concurrency questions with the mechanism behind them
  - Solve the classic thread-coordination coding problems
  - Practise a timed concurrency design and coding round
related: [quick-revision/java-concurrency/java-concurrency.md, core-java/14-interview-preparation/scenarios.md, java-concurrency/04-concurrency-design-patterns.md]
refs: [api-concurrent, jcstress]
---
# Concurrency interview questions

For the fundamentals (thread pools, `volatile`, `synchronized` versus `ReentrantLock`, deadlock) see the [Core Java interview preparation](../core-java/14-interview-preparation/index.md). This bank assumes them.

## Rapid fire

??? question "How does ConcurrentHashMap.put work?"
    Spread the hash, find the bin; CAS into an empty bin, help if a resize is in progress, otherwise lock the bin's first node and update its list or tree; then add to the striped count and maybe resize.

??? question "Why can computeIfAbsent hurt other keys?"
    The mapping function runs while holding the bin lock; a slow function blocks every writer to keys in that bin, and recursive updates of the same map can fail.

??? question "Work stealing in one sentence?"
    Each worker uses its own deque LIFO, and idle workers steal FIFO from others, taking the oldest, largest tasks.

??? question "When would you use a parallel stream on a server?"
    Rarely: only for large, CPU-bound, splittable work, measured with JMH, knowing that it shares the common pool with every other parallel stream and default async task.

??? question "Lock-free versus wait-free?"
    Lock-free: the system always progresses, individual threads may retry forever. Wait-free: every thread finishes in bounded steps.

??? question "Does ABA happen in Java?"
    Not for freshly allocated nodes (the GC keeps referenced nodes alive), but yes with node reuse, value comparison or indices. Use versioned references.

??? question "How do you keep per-key ordering with parallelism?"
    Partition by key: a serial chain per key (keyed executor) or a hash-selected single-threaded executor, bounded per key.

??? question "What does StructuredTaskScope do on the first failure?"
    With the default policy it cancels the scope, interrupts the remaining subtasks, and `join` throws. Preview through JDK 27, final in JDK 28.

??? question "ScopedValue versus ThreadLocal?"
    Immutable per binding, bounded to the call, inherited by structured subtasks, cheap with virtual threads; ThreadLocal is mutable, leaks without `remove()`, and copies with inheritance.

??? question "How does request(n) provide backpressure?"
    The publisher may only emit as many items as the subscriber has requested, so demand flows upstream and the producer never overwhelms the consumer.

??? question "How do you make a race reproducible?"
    Insert a hook at the critical point and use a barrier so both threads reach it before either continues.

??? question "Why does throughput drop when adding threads?"
    Contention and coherence costs: the Universal Scalability Law's β term makes throughput peak and then decline.

## Coding: thread coordination classics

Two classic problems, solved with the simplest correct tool for each:

```java title="Coordination.java"
import java.util.*;
import java.util.concurrent.*;

public class Coordination {
    /** Three threads, started in any order, must print first, second, third. */
    static final class InOrder {
        private final Semaphore secondMayRun = new Semaphore(0), thirdMayRun = new Semaphore(0);
        void first(List<String> out)  { out.add("first");  secondMayRun.release(); }
        void second(List<String> out) throws InterruptedException { secondMayRun.acquire(); out.add("second"); thirdMayRun.release(); }
        void third(List<String> out)  throws InterruptedException { thirdMayRun.acquire();  out.add("third"); }
    }

    /** Two threads alternate printing 1..n: one prints odd numbers, the other even. */
    static final class OddEven {
        private final int n; private int next = 1;
        OddEven(int n) { this.n = n; }
        void run(boolean odd, List<String> out) throws InterruptedException {
            while (true) {
                synchronized (this) {
                    while (next <= n && (next % 2 == 1) != odd) wait();   // not my turn
                    if (next > n) { notifyAll(); return; }
                    out.add((odd ? "odd:" : "even:") + next++);
                    notifyAll();
                }
            }
        }
    }

    public static void main(String[] args) throws Exception {
        for (int trial = 1; trial <= 3; trial++) {
            InOrder io = new InOrder();
            List<String> out = Collections.synchronizedList(new ArrayList<>());
            List<Thread> threads = new ArrayList<>(List.of(
                Thread.ofPlatform().unstarted(() -> io.first(out)),
                Thread.ofPlatform().unstarted(() -> { try { io.second(out); } catch (InterruptedException e) { } }),
                Thread.ofPlatform().unstarted(() -> { try { io.third(out); } catch (InterruptedException e) { } })));
            Collections.rotate(threads, trial);                    // start them in a different order each trial
            for (Thread t : threads) t.start();
            for (Thread t : threads) t.join();
            System.out.println("print in order, trial " + trial + ": " + out);
        }

        OddEven oe = new OddEven(10);
        List<String> out = Collections.synchronizedList(new ArrayList<>());
        Thread even = new Thread(() -> { try { oe.run(false, out); } catch (InterruptedException e) { } });
        Thread odd = new Thread(() -> { try { oe.run(true, out); } catch (InterruptedException e) { } });
        even.start(); odd.start(); even.join(); odd.join();
        System.out.println("odd-even: " + out);
    }
}
```

```text title="Output"
print in order, trial 1: [first, second, third]
print in order, trial 2: [first, second, third]
print in order, trial 3: [first, second, third]
odd-even: [odd:1, even:2, odd:3, even:4, odd:5, even:6, odd:7, even:8, odd:9, even:10]
```

Interviewers look for: a condition **loop** around `wait()` (spurious wake-ups and stale conditions), `notifyAll` rather than `notify` when several conditions share one monitor, termination that does not leave a thread waiting forever, and a reason for the chosen tool (semaphores for one-shot ordering, a monitor or `Condition` for alternation).

## Mock: concurrency round (45 minutes)

**Prompt**: "Implement an in-memory cache for an expensive lookup used by a service handling 5,000 requests per second. Values expire after 60 seconds. Then tell me how it behaves under contention and how you would test it."

| Minutes | Strong candidate |
|---|---|
| 0–5 | clarifies: read/write ratio, key count, staleness allowed, load latency, memory bound, what happens on load failure |
| 5–20 | `ConcurrentHashMap<K, CompletableFuture<Entry>>` with `computeIfAbsent` creating the future (short lock), **single flight** for concurrent misses, expiry check on read with **compare-and-remove** (`remove(k, staleFuture)`), failed loads removed so they are retried |
| 20–28 | bounding memory (size limit with an eviction policy or a library such as Caffeine), refresh-ahead to avoid expiry stampedes, jittered TTLs |
| 28–36 | contention analysis: reads lock-free; misses lock one bin briefly; load runs outside locks on a bounded executor; metrics for hits, misses, loads in flight |
| 36–45 | tests: forced interleaving of two concurrent misses (one load), expiry race with a fake clock, failure of a load, stress test with invariant "loads ≤ distinct keys × expiries", JMH for read throughput |

| Area | 1: weak | 4: strong |
|---|---|---|
| Correctness | check-then-act, double loads | atomic operations, single flight, safe expiry races |
| Contention awareness | one big lock | lock-free reads, no blocking inside `compute` |
| Failure handling | cached exceptions forever | failed loads evicted, timeouts on loads |
| Testing | "I would run it a lot" | deterministic interleavings, fake clock, stress invariants |

## Summary

Advanced concurrency answers name mechanisms: CAS and bin locks in ConcurrentHashMap, deques and stealing in fork/join, CAS loops and versioning in lock-free code, ownership and partitioning in designs, cancellation in structured scopes, demand in reactive streams, forced interleavings in tests, and contention and coherence in performance. Practise the coordination classics until the wait loop and termination are automatic.
