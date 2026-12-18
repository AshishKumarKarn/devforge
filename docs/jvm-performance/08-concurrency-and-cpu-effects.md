---
level: Staff
summary: CPU and concurrency effects on JVM performance, Amdahl and the Universal Scalability Law in a runnable model showing throughput falling past a peak, false sharing observed costing 3.4 times, virtual thread pinning on synchronized observed on JDK 21 versus fixed in JDK 26, lock contention, and sizing thread pools.
objectives:
  - Predict how throughput scales with threads and where it peaks
  - Recognise false sharing and contention in measurements
  - Choose between virtual threads and pools with JDK version in mind
related: [java-concurrency/08-performance-and-scalability.md, java-concurrency/index.md, jvm-performance/06-profiling-with-jfr.md]
refs: [usl, jep142, jep491, jep444]
---
# Concurrency and CPU effects

## More threads, more throughput, until not

**Amdahl's law**: if 5% of the work is serial, speedup can never exceed 20x. The **Universal Scalability Law** adds coherency cost (threads coordinating: cache lines bouncing, locks handed over), which makes throughput **fall** past a peak:

```java title="Scalability.java"
/** Amdahl: the serial fraction caps speedup. Universal Scalability Law: coordination cost makes throughput fall past a peak. */
public class Scalability {
    static double amdahl(double serial, int n) { return 1 / (serial + (1 - serial) / n); }
    static double usl(double contention, double coherency, int n) { return n / (1 + contention * (n - 1) + coherency * n * (n - 1)); }

    public static void main(String[] args) {
        System.out.println("threads  Amdahl 5% serial  USL (5% contention, 0.2% coherency)");
        for (int n : new int[] {1, 2, 4, 8, 16, 32, 64, 128})
            System.out.printf("%7d  %16.1fx  %10.1fx%n", n, amdahl(0.05, n), usl(0.05, 0.002, n));
    }
}
```

```text title="Output"
threads  Amdahl 5% serial  USL (5% contention, 0.2% coherency)
      1               1.0x         1.0x
      2               1.9x         1.9x
      4               3.5x         3.4x
      8               5.9x         5.5x
     16               9.1x         7.2x
     32              12.5x         7.1x
     64              15.4x         5.2x
    128              17.4x         3.2x
```

With a little contention and coherency cost, 16 threads give 7.2x and 128 give only 3.2x: adding threads made it slower. Fit the two parameters to load-test results at a few concurrency levels, then size pools near the peak instead of guessing.

## False sharing, observed

CPUs move memory in **cache lines** of 64 bytes (128 on some ARM cores). Two threads writing different variables that share a line keep stealing it from each other:

```java
public class FalseSharing {
    static final long N = 50_000_000L;
    static void run(String label, java.util.concurrent.atomic.AtomicLongArray arr, int a, int b) throws Exception {
        Thread t1 = new Thread(() -> { for (long i = 0; i < N; i++) arr.incrementAndGet(a); });
        Thread t2 = new Thread(() -> { for (long i = 0; i < N; i++) arr.incrementAndGet(b); });
        long t0 = System.nanoTime(); t1.start(); t2.start(); t1.join(); t2.join();
        System.out.printf("%-34s %5d ms%n", label, (System.nanoTime() - t0) / 1_000_000);
    }
    public static void main(String[] x) throws Exception {
        for (int r = 0; r < 2; r++) {
            run("adjacent longs (same cache line)", new java.util.concurrent.atomic.AtomicLongArray(32), 0, 1);
            run("16 longs apart (different lines)", new java.util.concurrent.atomic.AtomicLongArray(32), 0, 16);
        }
    }
}
```

```text title="Observed: JDK 26, 8-core arm64 laptop, 2 threads x 50 million atomic increments"
adjacent longs (same cache line)    2048 ms
16 longs apart (different lines)     562 ms
adjacent longs (same cache line)    1801 ms
16 longs apart (different lines)     563 ms
```

Same work, no shared data, **3.4 times** slower. It appears in per-thread counters, ring-buffer head and tail indexes, and arrays of per-worker stats. The JDK uses `@jdk.internal.vm.annotation.Contended` (`LongAdder` cells, `ForkJoinPool`) to pad hot fields; in your code, prefer `LongAdder` for contended counters, or pad manually.

## Virtual threads and pinning, observed

1,000 virtual threads, each sleeping 100 ms while holding its own monitor:

```java
import java.time.*;
import java.util.concurrent.*;

/** 1,000 virtual threads each sleep 100 ms while holding a monitor. If synchronized pins the carrier, they run a few at a time. */
public class Pinning {
    static final Object[] locks = new Object[1000];
    public static void main(String[] a) throws Exception {
        for (int i = 0; i < locks.length; i++) locks[i] = new Object();
        Instant t0 = Instant.now();
        try (ExecutorService ex = Executors.newVirtualThreadPerTaskExecutor()) {
            for (int i = 0; i < 1000; i++) { int k = i; ex.submit(() -> { synchronized (locks[k]) { try { Thread.sleep(100); } catch (InterruptedException e) {} } }); }
        }
        System.out.println(Runtime.version().feature() + ": 1000 tasks sleeping 100 ms inside synchronized took " + Duration.between(t0, Instant.now()).toMillis() + " ms on " + Runtime.getRuntime().availableProcessors() + " carriers");
    }
}
```

```text title="Observed: same program on two JDKs"
21: 1000 tasks sleeping 100 ms inside synchronized took 13373 ms on 8 carriers
26: 1000 tasks sleeping 100 ms inside synchronized took 121 ms on 8 carriers
```

On JDK 21, blocking inside `synchronized` **pins** the virtual thread to its carrier, so only 8 sleep at a time: 125 batches of 100 ms. JDK 24 (JEP 491) lets virtual threads release the carrier inside `synchronized`, and the same code finishes in 121 ms. On JDK 21, replace `synchronized` around blocking calls with `ReentrantLock`, or upgrade. Pinning still happens when blocking inside native frames; `jdk.VirtualThreadPinned` events in JFR show where.

```mermaid
sequenceDiagram
    %% narration: On JDK 21 a virtual thread that sleeps inside synchronized keeps its carrier thread, so other virtual threads
    %% narration: wait for a free carrier. On JDK 24 and later the virtual thread unmounts while sleeping and the carrier runs others.
    participant V1 as virtual thread 1
    participant C as carrier thread
    participant V2 as virtual thread 2
    V1->>C: mounted, enters synchronized, sleeps
    Note over V1,C: JDK 21: pinned, carrier blocked for 100 ms
    V2->>C: waits for a free carrier
    Note over V1,C: JDK 24+: V1 unmounts while sleeping
    C->>V2: carrier runs virtual thread 2 immediately
```

## Thread pools and contention

- **Platform-thread pools for blocking I/O**: size by Little's law, threads = throughput x time per request. 200 req/s x 0.25 s = 50 threads, plus headroom. Or use virtual threads and bound the **downstream** (connection pool, semaphore) instead.
- **CPU-bound pools**: about the number of cores. More threads only add context switching.
- **Contended locks** show up as low CPU with high latency. JFR `jdk.JavaMonitorEnter` and thread dumps (many threads `BLOCKED` on one monitor) point to them. Shrink critical sections, shard locks, or use concurrent structures ([concurrency course](../java-concurrency/index.md)).

## Interview angle

??? question "Why can adding threads reduce throughput?"
    Serial sections cap speedup (Amdahl), and coordination costs, lock handoffs and cache-line transfers between cores, grow with the number of threads (the coherency term in the Universal Scalability Law). Past the peak, each extra thread adds more coordination than work. Measure at several concurrency levels and size pools near the peak.

??? question "What is virtual thread pinning and is it still a problem?"
    A virtual thread that blocks while it cannot unmount keeps its carrier platform thread blocked. On JDK 21, blocking inside synchronized pinned it: observed, 1,000 sleeping tasks took 13.4 s instead of 0.12 s. JDK 24 removed pinning for synchronized (JEP 491); blocking in native code still pins. Use JFR's VirtualThreadPinned event to find it.
