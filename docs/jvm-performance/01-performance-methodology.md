---
level: Senior
summary: A method for JVM performance work, define the goal as throughput and tail latency, why means and averaged percentiles mislead and how fan-out amplifies tails in a runnable model, coordinated omission in load testing with a runnable closed versus open loop comparison, the USE method, and a measure-change-verify loop.
objectives:
  - State performance goals as percentiles under a given load
  - Avoid the measurement errors that hide tail latency
  - Run a disciplined measure, hypothesise, change, verify loop
related: [jvm-performance/02-benchmarking-with-jmh.md, java-concurrency/08-performance-and-scalability.md, hld/00-foundations/02-scalability-and-qualities/index.md]
refs: [use-method, hdrhistogram, hotspot-perf]
---
# Performance methodology

Most performance work fails before any tuning starts: the goal is vague ("make it faster"), the measurement is wrong, or the change is never verified. Start with these three.

## 1. State the goal as percentiles under load

"p99 under 200 ms at 2,000 requests per second, with 4 cores and 2 GB" is a goal. "Average 50 ms" is not: averages hide exactly the requests users complain about.

```java title="TailLatency.java"
import java.util.*;

/** Means hide tails, percentiles do not average, and fan-out turns a rare slow call into a common slow request. */
public class TailLatency {
    static double pct(double[] sorted, double p) { return sorted[(int) Math.ceil(p / 100 * sorted.length) - 1]; }

    public static void main(String[] args) {
        Random r = new Random(42);
        double[] a = new double[100_000];
        for (int i = 0; i < a.length; i++) a[i] = r.nextDouble() < 0.02 ? 400 + r.nextDouble() * 600 : 8 + r.nextDouble() * 12;
        double[] s = a.clone(); Arrays.sort(s);
        System.out.printf("mean %.1f ms, p50 %.1f ms, p99 %.1f ms, p99.9 %.1f ms, max %.1f ms%n",
            Arrays.stream(a).average().getAsDouble(), pct(s, 50), pct(s, 99), pct(s, 99.9), s[s.length - 1]);

        // Two servers' p99s cannot be averaged: merge the data instead.
        double[] fast = Arrays.copyOfRange(s, 0, 90_000), slow = Arrays.copyOfRange(s, 90_000, 100_000);
        System.out.printf("server A p99 %.1f ms, server B p99 %.1f ms, average of p99s %.1f ms, real p99 of both %.1f ms%n",
            pct(fast, 99), pct(slow, 99), (pct(fast, 99) + pct(slow, 99)) / 2, pct(s, 99));

        for (int fanout : new int[] {1, 10, 50, 100})
            System.out.printf("fan-out to %3d backends, each slow 1%% of the time: %4.1f%% of requests are slow%n", fanout, 100 * (1 - Math.pow(0.99, fanout)));
    }
}
```

```text title="Output"
mean 27.9 ms, p50 14.1 ms, p99 702.8 ms, p99.9 973.0 ms, max 999.2 ms
server A p99 18.9 ms, server B p99 973.0 ms, average of p99s 495.9 ms, real p99 of both 702.8 ms
fan-out to   1 backends, each slow 1% of the time:  1.0% of requests are slow
fan-out to  10 backends, each slow 1% of the time:  9.6% of requests are slow
fan-out to  50 backends, each slow 1% of the time: 39.5% of requests are slow
fan-out to 100 backends, each slow 1% of the time: 63.4% of requests are slow
```

- The **mean** (27.9 ms) describes no real request: most take 14 ms, and 2% take 400 ms to 1 s.
- **Percentiles do not average.** The average of two servers' p99s (496 ms) is not the p99 of their combined traffic (703 ms). Merge histograms (HdrHistogram, Micrometer's histograms), never percentiles.
- **Fan-out amplifies tails.** A page that calls 50 backends, each slow 1% of the time, is slow 40% of the time. In microservices, the p99 of each service becomes the median experience of the user.

## 2. Measure correctly: coordinated omission

Many load generators are **closed loop**: each virtual user sends a request, waits for the response, then sends the next. When the server stalls, the generator stops sending, so the stall produces one slow sample instead of the hundreds of requests real users would have sent during it:

```java title="CoordinatedOmission.java"
import java.util.*;

/** A closed-loop load generator waits for each response, so it stops sending during a stall and records one slow sample instead of hundreds. */
public class CoordinatedOmission {
    static double serviceTime(double t) { return (t >= 10_000 && t < 12_000) ? (12_000 - t) + 1 : 1; }   // 2 s freeze at t = 10 s

    static double p(List<Double> l, double q) { List<Double> s = new ArrayList<>(l); Collections.sort(s); return s.get((int) Math.ceil(q * s.size()) - 1); }

    public static void main(String[] args) {
        double interval = 10, end = 60_000;                  // intended rate: one request every 10 ms for 60 s
        List<Double> closed = new ArrayList<>(), open = new ArrayList<>();
        // Closed loop: next request only after the previous response.
        for (double t = 0; t < end; ) { double d = serviceTime(t); closed.add(d); t += Math.max(interval, d); }
        // Open loop (or corrected): requests are due every 10 ms, latency measured from when they were due.
        double free = 0;
        for (double due = 0; due < end; due += interval) { double start = Math.max(due, free); double done = start + serviceTime(start); free = done; open.add(done - due); }
        System.out.printf("closed loop: %5d samples, p99 %6.1f ms, p99.9 %6.1f ms, max %6.1f ms%n", closed.size(), p(closed, .99), p(closed, .999), Collections.max(closed));
        System.out.printf("open loop:   %5d samples, p99 %6.1f ms, p99.9 %6.1f ms, max %6.1f ms%n", open.size(), p(open, .99), p(open, .999), Collections.max(open));
    }
}
```

```text title="Output"
closed loop:  5801 samples, p99    1.0 ms, p99.9    1.0 ms, max 2001.0 ms
open loop:    6000 samples, p99 1461.0 ms, p99.9 1947.0 ms, max 2001.0 ms
```

Same server, same 2-second freeze: the closed-loop test reports a p99 of 1 ms; the honest p99 is 1.46 s. Use **open-loop, constant-rate** generators (wrk2, Gatling's open injection, k6 with arrival-rate executors) or tools that correct for coordinated omission, and record latency from the **intended** send time.

```mermaid
sequenceDiagram
    %% narration: A closed-loop generator sends a request, waits 2 seconds for the stalled server, records one slow sample,
    %% narration: then continues. An open-loop generator keeps sending every 10 milliseconds during the stall, so 200 requests
    %% narration: queue up and each records its real wait, which is what users would experience.
    participant C as closed-loop generator
    participant O as open-loop generator
    participant S as server, frozen 2 s at t=10 s
    C->>S: request at t=10.000 s
    Note over S: frozen
    S-->>C: response at t=12.000 s, one sample of 2 s
    O->>S: request due at t=10.000 s
    O->>S: request due at t=10.010 s
    O->>S: ... 200 requests during the freeze
    S-->>O: all answered after t=12 s, latencies from 2 s down to 0 s
    Note over C,O: closed loop: 1 slow sample of 5800. Open loop: 200 slow samples of 6000
```

## 3. Find the bottleneck before changing anything

The **USE method**: for every resource (CPU, memory, disks, network, and in a JVM also threads, connection pools, locks, GC), check **U**tilisation, **S**aturation (queueing) and **E**rrors.

| Symptom | Likely resource | Look at |
|---|---|---|
| High CPU, throughput flat | CPU-bound code, GC | Profiler ([JFR](06-profiling-with-jfr.md)), GC logs |
| Low CPU, high latency | Waiting: locks, pools, I/O, downstreams | Thread dumps, pool metrics, JFR lock and I/O events |
| Latency spikes at intervals | GC pauses, allocation stalls, CPU throttling | GC logs, container throttling metrics |
| Gradual slowdown over hours | Leak, growing data structure | Heap after GC trend ([memory](07-memory-leaks-and-native-memory.md)) |

Then: **one hypothesis, one change, re-measure under the same load**, and keep the change only if the goal metric improved. Production profiles (JFR is cheap enough to run always) beat guesses and laptop benchmarks.

## Interview angle

??? question "Why is average latency a poor goal?"
    It hides the tail, which is what users and fan-out callers feel. A small fraction of very slow requests barely moves the mean. Use percentiles (p50, p99, p99.9) at a stated load, computed from merged histograms, not averaged percentiles.

??? question "What is coordinated omission?"
    A load generator that waits for each response stops sending while the server stalls, so the stall is recorded as one slow sample instead of the many requests that would have queued. Percentiles look far better than reality. Use constant-rate open-loop load and measure from the intended send time.
