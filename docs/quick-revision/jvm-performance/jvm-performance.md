---
level: Senior
priority: critical
summary: One-page revision of JVM performance engineering, percentiles and coordinated omission, JMH pitfalls, JIT tiers and escape analysis, allocation and GC budgets, collector choice with observed pauses, JFR, leaks and NMT, scalability, false sharing, pinning and startup.
related: [jvm-performance/index.md, jvm-performance/10-jvm-performance-interview-questions.md, quick-revision/kubernetes/kubernetes.md]
refs: [jmh, jfr-api]
---
# JVM performance revision sheet

## Measure

- Goals = percentiles at a load. Means hide tails; never average percentiles, merge histograms. Fan-out: 50 calls at 1% slow = 40% slow requests.
- Coordinated omission: closed-loop load under-reports stalls (model: p99 1 ms vs 1.46 s). Use open-loop constant rate.
- USE method per resource: utilisation, saturation, errors. One change at a time.

## Benchmark and JIT

- JMH: warmup, forks, Blackhole or return values, non-constant inputs, `-prof gc` for B/op. Dead code observed at 0.6 ns. String.format 185 ns / 488 B vs manual 31 ns / 104 B.
- Tiers: interpreter → C1 (profiling) → C2; OSR for loops; deopt on broken assumptions. Interpreted 175x slower.
- Inlining: 35 bytes always, 325 if hot; megamorphic sites do not inline. Escape analysis removed 228 MB per round.

## GC

- Young GC interval = eden / allocation rate; old work follows promotion. Cut allocation first.
- Observed 1 GB heap: longest pause Serial 230 ms, Parallel 90, G1 24, ZGC 0.03 (but 52 allocation stalls).
- Tune: heap from live set (Xms = Xmx), G1 default with pause goal, reduce allocation, then switch collector. Always log GC.

## Diagnose

- JFR always on (~1%), `jcmd JFR.start/dump`, `jfr view hot-methods`, allocation-by-site, lock and I/O events. async-profiler for native frames.
- Leak = rising heap-after-GC floor; dominator tree and path to GC roots. Usual: unbounded maps, listeners, ThreadLocals, unclosed resources.
- OOM types: heap, GC overhead, Metaspace, direct buffer, native thread, container OOMKilled. NMT baseline and diff for non-heap.

## Concurrency and startup

- Amdahl caps speedup; USL coherency makes throughput fall past a peak. Size pools near the measured peak.
- False sharing observed 3.4x slower; LongAdder or padding.
- Pinning: JDK 21 synchronized + blocking pinned (13.4 s vs 0.12 s); fixed in JDK 24 (JEP 491).
- AOT cache (JDK 25): 246 ms → 104 ms on a Spring context; jars only, same JDK and classpath. CRaC, native image, compact headers.
