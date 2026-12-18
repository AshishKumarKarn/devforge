---
level: Senior
priority: critical
summary: JVM performance engineering, methodology and tail latency, benchmarking with JMH, the JIT compiler and escape analysis, allocation and GC pressure, choosing and tuning collectors, profiling with JFR, leaks and native memory, concurrency and CPU effects, startup and footprint, and interview questions, with numbers observed on real JVMs.
objectives:
  - Measure Java performance without fooling yourself
  - Diagnose CPU, GC, memory, contention and startup problems
  - Answer JVM performance questions with observed evidence
related: [core-java/12-garbage-collection/index.md, core-java/11-jvm/index.md, java-concurrency/08-performance-and-scalability.md]
refs: [jmh, jfr-api, gc-avail]
---
# JVM Performance Engineering

The [JVM](../core-java/11-jvm/index.md) and [garbage collection](../core-java/12-garbage-collection/index.md) chapters explain how the runtime works. This course is about making a real service fast and keeping it fast: measuring honestly, finding the bottleneck, and knowing which JVM mechanism is involved.

How the examples were checked:

- **Observed on real JVMs**, mostly JDK 26 (Corretto) on an 8-core arm64 laptop: JIT warmup and escape analysis, `PrintCompilation`, four collectors on one workload with parsed GC logs, JFR streaming, false sharing, virtual-thread pinning on JDK 21 versus 26, and the AOT cache on a Spring context. Timings vary by machine; the ratios are the point.
- **JMH 1.37** for the microbenchmarks, including `-prof gc`.
- **Models in plain Java** run on every build: tail latency and fan-out, coordinated omission, GC budget arithmetic, Amdahl and the Universal Scalability Law, and a leak.

```mermaid
flowchart TD
    M["01 methodology"] --> B["02 JMH"]
    B --> J["03 the JIT"]
    J --> A["04 allocation and GC pressure"]
    A --> G["05 choosing a collector"]
    G --> P["06 profiling with JFR"]
    P --> L["07 leaks and native memory"]
    L --> C["08 concurrency and CPU effects"]
    C --> S["09 startup and footprint"]
    S --> Q["10 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **A service is slow and I need to find out why** | [Methodology](01-performance-methodology.md) → [JFR](06-profiling-with-jfr.md) → [GC](05-choosing-and-tuning-a-collector.md) |
| **Memory keeps growing or pods get OOMKilled** | [Leaks and native memory](07-memory-leaks-and-native-memory.md) → [Allocation](04-allocation-and-gc-pressure.md) |
| **Prove an optimisation** | [JMH](02-benchmarking-with-jmh.md) → [JIT](03-the-jit-compiler.md) |
| **Interview next week** | [GC choice](05-choosing-and-tuning-a-collector.md) → [Concurrency effects](08-concurrency-and-cpu-effects.md) → [Interview questions](10-jvm-performance-interview-questions.md) |
| **Day before** | [JVM performance revision sheet](../quick-revision/jvm-performance/jvm-performance.md) |

## Topic map

<!-- topic-map -->
