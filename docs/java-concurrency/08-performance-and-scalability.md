---
level: Staff
priority: critical
summary: Why adding threads stops helping, Amdahl's law and the Universal Scalability Law, contention and coherence costs, lock hold time as a throughput ceiling, false sharing, reducing contention with striping, splitting and batching, spinning versus parking, and measuring with JFR and profilers, with a runnable scalability model.
objectives:
  - Predict scalability limits with Amdahl's law and the Universal Scalability Law
  - Find and reduce contention in concurrent Java code
  - Measure lock contention and false sharing instead of guessing
related: [java-concurrency/07-testing-concurrent-code.md, core-java/13-java-memory-model/barriers.md, hld/02-scalability-reliability/index.md]
refs: [usl, async-profiler]
---
# Performance and scalability

## Two models

**Amdahl's law**: if a fraction `p` of the work can run in parallel, the speedup on `N` processors is

`S(N) = 1 / ((1 − p) + p / N)`

so the serial part caps the speedup at `1 / (1 − p)`: 95% parallel code never goes beyond 20 times faster.

**The Universal Scalability Law** (Neil Gunther) adds the cost of **coherence**, the work threads do to agree with each other (cache-line transfers, lock hand-offs):

`C(N) = N / (1 + α(N − 1) + βN(N − 1))`

where `α` is contention (serialisation) and `β` is coherence (crosstalk). With `β > 0`, throughput **peaks** at `N* = √((1 − α) / β)` and then **falls**: adding threads makes things slower. That is what real systems show.

```java title="ScalabilityModels.java"
public class ScalabilityModels {
    static double amdahl(double p, int n) { return 1 / ((1 - p) + p / n); }
    static double usl(double alpha, double beta, int n) { return n / (1 + alpha * (n - 1) + beta * n * (n - 1.0)); }

    public static void main(String[] args) {
        double p = 0.95, alpha = 0.05, beta = 0.001;
        System.out.printf("%8s %20s %26s%n", "threads", "Amdahl (p=0.95)", "USL (a=0.05, b=0.001)");
        for (int n : new int[]{1, 2, 4, 8, 16, 32, 64, 128})
            System.out.printf("%8d %20.2f %26.2f%n", n, amdahl(p, n), usl(alpha, beta, n));
        System.out.printf("Amdahl limit 1/(1-p) = %.0f%n", 1 / (1 - p));
        System.out.printf("USL peak at N* = sqrt((1-a)/b) = %.1f threads%n", Math.sqrt((1 - alpha) / beta));

        // A lock held for 0.2 ms per request caps throughput no matter how many threads wait for it
        double holdMs = 0.2;
        System.out.printf("%nlock held %.1f ms per request -> at most %.0f requests/s through it%n", holdMs, 1000 / holdMs);
        for (double arrival : new double[]{2_000, 4_000, 4_900})
            System.out.printf("  at %,.0f req/s the lock is busy %.0f%% of the time%n", arrival, 100 * arrival * holdMs / 1000);
    }
}
```

```text title="Output"
 threads      Amdahl (p=0.95)      USL (a=0.05, b=0.001)
       1                 1.00                       1.00
       2                 1.90                       1.90
       4                 3.48                       3.44
       8                 5.93                       5.69
      16                 9.14                       8.04
      32                12.55                       9.03
      64                15.42                       7.82
     128                17.41                       5.42
Amdahl limit 1/(1-p) = 20
USL peak at N* = sqrt((1-a)/b) = 30.8 threads

lock held 0.2 ms per request -> at most 5000 requests/s through it
  at 2,000 req/s the lock is busy 40% of the time
  at 4,000 req/s the lock is busy 80% of the time
  at 4,900 req/s the lock is busy 98% of the time
```

The table shows why "add threads" is not a plan: by 128 threads, the USL model delivers **less** than at 32. And a lock that is busy 98% of the time has long queues: by queueing theory, waiting grows sharply as utilisation approaches 100%.

## Where contention comes from

| Source | Symptom | Remedy |
|---|---|---|
| **One hot lock** | threads `BLOCKED` on the same monitor | shrink the critical section; split the lock by purpose; stripe by key |
| **One hot atomic** | high CPU in CAS retries, poor scaling | `LongAdder`, per-thread or per-core counters merged later |
| **False sharing** | independent variables on the **same cache line** (64 bytes) written by different cores | padding, separate objects, `@jdk.internal.vm.annotation.Contended` (internal; needs `-XX:-RestrictContended`) |
| **Shared queue** | contention on head and tail | per-worker queues, work stealing, batching (`drainTo`) |
| **Allocation and GC** | many threads allocating → GC pressure | reuse buffers carefully, reduce garbage, tune GC |
| **Coherence traffic** | data written by one core and read by many | single writer, read-mostly snapshots |
| **Pools** (connections, threads) | waiting for a pooled resource | size from Little's law; shorten hold times |

## Lock techniques

- **Hold locks briefly**: compute outside, lock only to publish. Never do I/O while holding a lock.
- **Split locks** guarding independent state (one lock for stats, another for the cache).
- **Stripe** by key: `locks[hash(key) % 64]`, as `ConcurrentHashMap` does per bin.
- **Read-mostly**: `ReadWriteLock` helps only when read sections are long; for tiny reads, an immutable snapshot behind a `volatile` reference or a `StampedLock` optimistic read is faster.
- **Spin or park**: very short waits spin briefly (`Thread.onSpinWait()`) to avoid a context switch; longer waits must park. The JVM's locks already spin adaptively; do not hand-roll spin locks in application code.
- Biased locking, an old JVM optimisation for uncontended locks, was disabled by default in JDK 15 and later removed: do not rely on advice that assumes it.

## Measure first

1. **Thread states** over time in thread dumps: many `BLOCKED` threads at the same lock = contention; `WAITING` on a pool = pool exhaustion.
2. **JFR**: `jdk.JavaMonitorEnter` (blocking on `synchronized`, with duration and the lock's class), `jdk.ThreadPark` (`ReentrantLock`, queues), `jdk.VirtualThreadPinned`. JDK Mission Control summarises them by lock.
3. **async-profiler** in lock mode (`-e lock`) shows where time is spent waiting for locks, and in CPU mode exposes CAS retry loops.
4. **JMH** for micro-level comparisons at realistic thread counts.
5. **Load tests** to fit α and β: measure throughput at 1, 2, 4, 8, 16 ... threads or instances and fit the USL to predict the peak before production finds it.

## Engineering scenario

A logging library wrote every line through one `synchronized` method that formatted the message and then wrote to a buffered stream. At 64 request threads, CPU was only 40% used but latency doubled. JFR showed most `jdk.JavaMonitorEnter` time on the logger's lock, with formatting taking 80% of the hold time. Formatting moved outside the lock and lines went to a bounded queue drained by one writer thread in batches (single writer plus batching). Lock wait time disappeared from the profile and p99 latency fell by 35%.

## Common mistakes

- Adding threads or instances without knowing where the serial part is.
- Optimising code that is not on the contended path.
- I/O or logging inside critical sections.
- `ReadWriteLock` for tiny read sections.
- Measuring with one thread and deploying with sixty-four.

## Interview questions

??? question "Why did adding threads make my service slower?"
    Beyond some point, contention (serialised sections) and coherence costs (cache-line transfers, lock hand-offs) grow faster than parallel work; the Universal Scalability Law predicts a peak followed by decline. Find the shared resource and reduce contention or coherence.

??? question "What is false sharing and how do you fix it?"
    Independent variables written by different cores sit on the same cache line, so each write invalidates the line in other cores' caches and it bounces between them. Fix by padding or separating the variables (the JDK uses `@Contended` internally, for example in `LongAdder`'s cells).

??? question "How do you find lock contention in production?"
    Repeated thread dumps showing BLOCKED threads at the same monitor, JFR monitor-enter and park events summarised by lock, and async-profiler's lock mode.

## Exercises

1. Using `ScalabilityModels`, find the thread count with the highest throughput if β is 0.0001. What does that say about coherence costs?
2. A cache uses one lock held for 50 µs per access. What is the maximum accesses per second, and how would you raise it?

## Summary

Amdahl's law limits speedup by the serial fraction; the Universal Scalability Law adds coherence costs and predicts a peak beyond which more threads reduce throughput. Lock hold time caps throughput through that lock. Reduce contention by shortening, splitting and striping locks, spreading counters, avoiding false sharing, and using single writers and snapshots, and always find the contended resource with thread dumps, JFR and profilers first.
