---
level: Staff
priority: critical
summary: Testing concurrent Java code, why ordinary unit tests miss races, forcing interleavings with barriers and hooks, stress tests with start gates and invariants, jcstress for memory-model outcomes, JMH for trustworthy benchmarks, and diagnosing with thread dumps and JFR, with a runnable forced-interleaving demo.
objectives:
  - Make races reproducible by forcing interleavings
  - Write stress tests and jcstress tests that check invariants and allowed outcomes
  - Benchmark concurrent code with JMH without fooling yourself
related: [core-java/17-concurrency/concurrency-bugs.md, core-java/13-java-memory-model/happens-before.md, java-concurrency/08-performance-and-scalability.md]
refs: [jcstress, jmh]
---
# Testing concurrent code

## Why races escape tests

A race needs a particular interleaving. On a developer laptop with a light load, the window may be a few nanoseconds wide and appear once in a million runs; in production, with more cores, more load and GC pauses, it appears every day. A passing test says little unless it **controls** or **multiplies** interleavings.

| Technique | What it gives |
|---|---|
| **Forced interleaving** | a specific schedule, reproduced every time |
| **Stress test** | many threads, many iterations, invariant checks |
| **jcstress** | systematic exploration of memory-model outcomes, with allowed results declared |
| Model checking (for example Lincheck, TLA+) | exhaustive checks of small configurations |
| Static analysis, review | lock order, guarded-by annotations, publication |

## Forcing an interleaving

Insert a **hook** at the dangerous point and use a barrier so both threads stop there before continuing. The race then happens every run:

```java title="ForcedInterleaving.java"
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public class ForcedInterleaving {
    static int unsafeCount;
    static void unsafeIncrement(Runnable betweenReadAndWrite) {
        int read = unsafeCount;            // 1. read
        betweenReadAndWrite.run();         // 2. test hook: both threads pause here
        unsafeCount = read + 1;            // 3. write
    }

    static void await(CyclicBarrier barrier) {
        try { barrier.await(5, TimeUnit.SECONDS); } catch (Exception e) { throw new IllegalStateException(e); }
    }

    static void runTwice(Runnable task) throws InterruptedException {
        Thread a = new Thread(task), b = new Thread(task);
        a.start(); b.start(); a.join(); b.join();
    }

    public static void main(String[] args) throws Exception {
        CyclicBarrier bothRead = new CyclicBarrier(2);
        runTwice(() -> unsafeIncrement(() -> await(bothRead)));
        System.out.println("read-modify-write, both threads read before either writes: count = " + unsafeCount + " (expected 2: one update lost)");

        AtomicInteger atomic = new AtomicInteger();
        AtomicInteger functionCalls = new AtomicInteger();
        CyclicBarrier bothComputed = new CyclicBarrier(2);
        ThreadLocal<Boolean> paused = ThreadLocal.withInitial(() -> false);
        runTwice(() -> atomic.updateAndGet(v -> {
            functionCalls.incrementAndGet();
            if (!paused.get()) { paused.set(true); await(bothComputed); }   // pause only on the first attempt
            return v + 1;
        }));
        System.out.println("updateAndGet under the same schedule: count = " + atomic.get()
                + ", update function ran " + functionCalls.get() + " times (one CAS failed and retried)");
    }
}
```

```text title="Output"
read-modify-write, both threads read before either writes: count = 1 (expected 2: one update lost)
updateAndGet under the same schedule: count = 2, update function ran 3 times (one CAS failed and retried)
```

The first test **proves** the bug instead of hoping to see it. The second shows the fix under exactly the same schedule: both threads computed from 0, one CAS failed, and that thread recomputed from 1. Production code exposes hooks through a package-private test seam or a fake dependency (for example a repository whose method blocks on a latch).

## Stress tests

When you cannot place a hook, multiply interleavings and check an **invariant**:

```java
@RepeatedTest(20)
void transfersPreserveTotal() throws Exception {
    Bank bank = new Bank(100, 1_000);                               // 100 accounts with 1,000 each
    CountDownLatch start = new CountDownLatch(1);                   // start gate: maximise overlap
    try (ExecutorService pool = Executors.newFixedThreadPool(16)) {
        for (int t = 0; t < 16; t++)
            pool.submit(() -> {
                start.await();
                ThreadLocalRandom r = ThreadLocalRandom.current();
                for (int i = 0; i < 50_000; i++) bank.transfer(r.nextInt(100), r.nextInt(100), r.nextInt(10));
                return null;
            });
        start.countDown();
    }
    assertThat(bank.total()).isEqualTo(100_000);                    // money is neither created nor destroyed
}
```

Good stress tests: a **start gate** so threads really overlap, more threads than cores, many iterations, invariants rather than exact values, **timeouts** so deadlocks fail the test instead of hanging the build, and runs on machines with many cores (CI agents often have few).

## jcstress: testing the memory model

The [OpenJDK jcstress](https://github.com/openjdk/jcstress) harness runs small concurrent "actors" millions of times with varied timing and compilation, records every outcome and compares them with what you declare acceptable. It finds reorderings and visibility bugs that stress tests almost never surface.

```java
@JCStressTest
@Outcome(id = {"0, 1", "1, 0", "1, 1"}, expect = Expect.ACCEPTABLE, desc = "a sequentially consistent order")
@Outcome(id = "0, 0", expect = Expect.ACCEPTABLE_INTERESTING, desc = "store buffering: both reads ran before the other write was visible")
@State
public class StoreBuffering {
    int x, y;

    @Actor public void actor1(II_Result r) { x = 1; r.r1 = y; }
    @Actor public void actor2(II_Result r) { y = 1; r.r2 = x; }
}
```

With plain fields, `0, 0` is allowed and observed on real hardware. Declare the fields `volatile` and change `0, 0` to `FORBIDDEN`: the test then checks that volatile gives sequential consistency for these accesses. See [happens-before](../core-java/13-java-memory-model/happens-before.md).

## JMH: benchmarks you can trust

Naive timing loops measure the JIT, not your code: the compiler removes unused results (dead-code elimination), hoists constants, and the first iterations run interpreted. [JMH](https://github.com/openjdk/jmh) handles warm-up, forking, threads and result consumption:

```java
@State(Scope.Benchmark)
@BenchmarkMode(Mode.Throughput)
@OutputTimeUnit(TimeUnit.MICROSECONDS)
@Warmup(iterations = 5, time = 1)
@Measurement(iterations = 5, time = 1)
@Fork(2)
public class CounterBenchmark {
    final AtomicLong atomic = new AtomicLong();
    final LongAdder adder = new LongAdder();

    @Benchmark @Threads(8)
    public long atomicIncrement() { return atomic.incrementAndGet(); }   // return the value: no dead code

    @Benchmark @Threads(8)
    public void adderIncrement() { adder.increment(); }
}
```

JMH rules of thumb:

- return results or pass them to a `Blackhole`; never compute and discard;
- use `@State` for inputs so constants are not folded;
- benchmark with the **thread counts** you care about (`@Threads`, `-t`): contention changes everything;
- run multiple forks; report error bars; compare on the same hardware;
- profile with JMH's profilers (`-prof gc`, `-prof perfasm` on Linux) before drawing conclusions.

## Diagnosing in running systems

| Tool | Shows |
|---|---|
| `jcmd <pid> Thread.print` (or `jstack`) | stacks, held and awaited locks, **deadlocks detected** |
| `jcmd <pid> Thread.dump_to_file -format=json <file>` | includes virtual threads, grouped by structured scopes |
| JFR events `jdk.JavaMonitorEnter`, `jdk.ThreadPark`, `jdk.VirtualThreadPinned` | where threads wait on locks, parks and pinning |
| async-profiler `-e lock` | lock contention profiles |
| `ThreadMXBean.findDeadlockedThreads()` | programmatic deadlock detection for health checks |

## Engineering scenario

A cache's "refresh if stale" logic passed thousands of unit test runs, yet in production two refreshes occasionally overlapped and the older one overwrote the newer data. A developer added a hook in the refresh path behind a test-only interface and used a barrier to stop both refreshes after loading and before storing. The bug reproduced on every run; the fix (compare-and-set on a version number) was then verified under the same schedule, and the test stayed in the suite as a regression guard.

## Common mistakes

- Concluding "thread-safe" from a passing single run.
- Stress tests without a start gate, invariants or timeouts.
- Benchmarks without warm-up or with discarded results.
- Running concurrency tests only on 2-core CI agents.
- `Thread.sleep` to "make" a race happen, instead of barriers and latches.

## Interview questions

??? question "How do you test code for race conditions?"
    Force the suspected interleaving with hooks and barriers so it reproduces deterministically; run stress tests with start gates and invariant checks; use jcstress for memory-model questions; and add timeouts so deadlocks fail fast.

??? question "Why is a simple System.nanoTime loop a bad benchmark?"
    It mixes interpreted and compiled code, lets the JIT eliminate unused work or fold constants, ignores GC and run-to-run variance, and usually uses one thread. JMH controls warm-up, forks, threads and result consumption.

??? question "What does jcstress do that a stress test does not?"
    It runs tiny actor methods enormous numbers of times under varied timing and compilation, records every observed outcome, and checks them against declared acceptable, interesting and forbidden outcomes, so it detects reorderings and visibility problems.

## Exercises

1. Use `ForcedInterleaving`'s technique to show the lost update in `if (!map.containsKey(k)) map.put(k, v)` with a `ConcurrentHashMap`.
2. Write the JMH benchmark you would use to decide between `synchronized` and `ReentrantLock` for a short critical section with 4 and 32 threads.

## Summary

Races escape tests because the dangerous interleaving is rare. Force it with hooks and barriers, multiply interleavings with stress tests that have start gates, invariants and timeouts, and use jcstress for memory-model outcomes. Benchmark only with JMH, at realistic thread counts, and diagnose production with thread dumps, JFR and lock profiling.
