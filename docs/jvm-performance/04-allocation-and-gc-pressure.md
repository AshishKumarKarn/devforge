---
level: Senior
summary: Allocation as the main driver of GC cost, generational collection, a runnable budget relating allocation rate and promotion to young and old collection frequency, finding allocation hot spots with JFR, and common allocation fixes such as avoiding boxing, String.format, intermediate collections and oversized buffers.
objectives:
  - Estimate GC frequency from allocation rate and promotion
  - Find where a service allocates
  - Reduce allocation without making code unreadable
related: [core-java/12-garbage-collection/index.md, jvm-performance/05-choosing-and-tuning-a-collector.md, jvm-performance/06-profiling-with-jfr.md]
refs: [gc-impl, jfr-api]
---
# Allocation and GC pressure

Allocating in Java is fast: a pointer bump in a thread-local buffer (TLAB). The cost comes later, when the collector has to find live objects and reclaim the rest. Two numbers decide most of it:

- **Allocation rate** (MB/s): how fast the young generation fills, so how often young collections run.
- **Promotion rate**: how much survives long enough to be copied to the old generation, so how often old-generation work (G1 mixed collections, full collections) runs.

## A GC budget on the back of an envelope

```java title="GcBudget.java"
/** Back-of-envelope GC arithmetic: young collection frequency from allocation rate, and what promotion does to old-generation cycles. */
public class GcBudget {
    public static void main(String[] args) {
        double rps = 2000, kbPerRequest = 300, edenMb = 600, survivingPercent = 2, oldFreeMb = 2000;
        double allocMbPerSec = rps * kbPerRequest / 1024;
        System.out.printf("allocation rate %.0f MB/s -> a young collection every %.2f s%n", allocMbPerSec, edenMb / allocMbPerSec);
        double promotedMbPerSec = allocMbPerSec * survivingPercent / 100;
        System.out.printf("%.0f%% survives and is promoted: %.1f MB/s -> old generation fills in %.0f s%n", survivingPercent, promotedMbPerSec, oldFreeMb / promotedMbPerSec);
        for (double kb : new double[] {300, 150, 60})
            System.out.printf("cut allocation to %3.0f KB/request: young GC every %.2f s, old fills in %4.0f s%n", kb, edenMb / (rps * kb / 1024), oldFreeMb / (rps * kb / 1024 * survivingPercent / 100));
    }
}
```

```text title="Output"
allocation rate 586 MB/s -> a young collection every 1.02 s
2% survives and is promoted: 11.7 MB/s -> old generation fills in 171 s
cut allocation to 300 KB/request: young GC every 1.02 s, old fills in  171 s
cut allocation to 150 KB/request: young GC every 2.05 s, old fills in  341 s
cut allocation to  60 KB/request: young GC every 5.12 s, old fills in  853 s
```

Halving allocation halves young GC frequency and doubles the time before old-generation work. That is often a bigger win than any GC flag. You can read both rates from GC logs (`-Xlog:gc*`) or from JFR (`jdk.GCHeapSummary`, `jdk.ObjectAllocationSample`).

```mermaid
flowchart LR
    %% narration: New objects go into thread-local buffers in eden. A young collection copies survivors to survivor space and
    %% narration: promotes objects that survive several collections to the old generation. Most objects die young and cost
    %% narration: almost nothing; promoted objects cost old-generation work later.
    A["new objects, TLAB in eden"] -->|"most die young, reclaimed for free"| Y["young collection"]
    Y -->|"survivors copied"| S["survivor spaces"]
    S -->|"survive N collections"| O["old generation"]
    O --> M["old-generation marking, mixed or full collections"]
```

## Where allocation usually comes from

| Source | Example | Fix |
|---|---|---|
| Formatting and concatenation in hot paths | `String.format`, log messages built when the level is off | Parameterised logging, direct building ([JMH lesson](02-benchmarking-with-jmh.md): 488 vs 104 bytes) |
| Boxing | `Map<Long, Long>`, `List<Integer>`, streams of boxed values | Primitive collections, `IntStream`, arrays |
| Intermediate collections | `stream().map().collect()` chains copied repeatedly | One pass, presized collections |
| Serialization | JSON to `String` then to `byte[]` | Stream directly to the output |
| Oversized buffers | 64 KB buffers per request | Pool or reuse per thread, size to need |
| Defensive copies | Copying large arrays and lists per call | Immutable views, ownership rules |

Do not chase every allocation: short-lived, non-escaping objects may be removed by the JIT ([escape analysis](03-the-jit-compiler.md)), and young collections of mostly dead objects are cheap. Find the **top allocation sites by sampled bytes** with JFR ([lesson 6](06-profiling-with-jfr.md)) and fix those.

## Interview angle

??? question "Why does reducing allocation improve GC performance?"
    Young collection frequency is eden size divided by allocation rate, and old-generation work is driven by what survives and is promoted. Less allocation means fewer young collections, fewer objects surviving by bad timing, and longer gaps before old-generation work. It often beats any GC tuning.

??? question "How do you find what allocates the most?"
    JFR's allocation sampling (jdk.ObjectAllocationSample, with stack traces) in production or under load, or async-profiler in alloc mode, aggregated by stack. Then confirm a fix with JMH -prof gc bytes per operation.
