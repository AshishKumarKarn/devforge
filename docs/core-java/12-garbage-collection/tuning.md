---
level: Staff
priority: critical
objectives:
  - Run GC tuning as a measurement process
  - Read unified GC logs and compute allocation and promotion rates
  - Change the few flags that matter, in the right order
prereqs: [core-java/12-garbage-collection/g1.md]
related: [core-java/12-garbage-collection/troubleshooting.md, core-java/11-jvm/memory.md, hld/12-observability/slo-incidents.md]
refs: [gctuning, gc-g1tune, gc-zgc, java-cmd]
---
# GC logging and tuning

## Why most tuning fails

People copy flags, change five at once, and measure with a load that does not resemble production. Tuning is an experiment: state the objective, measure, change **one** thing, measure again. Often the correct change is in the code, because *the cheapest garbage is the garbage you do not create*.

## Order of work

```mermaid
flowchart TD
    A["1. Objective: p99 latency, throughput or memory"] --> B["2. GC log under realistic load"]
    B --> C{"3. Is GC really the cause?"}
    C -- no --> X["Profile the application"]
    C -- yes --> D["4. Live set: heap after full marking"]
    D --> E["5. Heap size: about 2 to 4 times the live set"]
    E --> F["6. Collector fits the objective?"]
    F --> G["7. Reduce allocation at top sites, JFR"]
    G --> H["8. Only now collector-specific flags"]
    H --> B
```

## Turning on logs

```text
-Xlog:gc*,gc+age=trace,safepoint:file=gc.log:time,uptime,level,tags:filecount=10,filesize=50m
```

`-XX:+PrintGCDetails` and its relatives belong to Java 8. Since 9 there is unified logging, and several old flags stop the JVM from starting. In zsh, quote the argument because of `*`.

## Numbers to compute

From two consecutive young pauses:

```text
[10.0s] GC(100) Pause Young (Normal) 3000M->800M(4096M) 45ms
[12.0s] GC(101) Pause Young (Normal) 3000M->820M(4096M) 47ms
```

| Quantity | Calculation | Result |
|---|---|---|
| Allocation rate | (3000 - 800) MB / 2 s | 1100 MB/s |
| Growth after GC, an upper estimate of promotion | (820 - 800) MB / 2 s | 10 MB/s |
| GC overhead | 47 ms / 2000 ms | 2.4% |

**Interpretation.** Overhead below about 5% is usually fine. An allocation rate beyond about 1 GB/s per few cores deserves an allocation profile. If heap after *each marking cycle* keeps rising, it is a leak, and no flag will help.

## Flags that matter

| Flag | Use | Caution |
|---|---|---|
| `-Xmx`, or `MaxRAMPercentage` | first and most effective | leave room for native memory |
| `-Xms` | equal to max for stable latency | higher idle memory |
| `MaxGCPauseMillis` | G1's main control | too low reduces throughput and may cause full GCs |
| `InitiatingHeapOccupancyPercent` | start marking earlier | adaptive by default; rarely needed |
| `G1HeapRegionSize` | avoid humongous allocations | fewer regions mean less flexibility |
| `G1ReservePercent` | evacuation failures | reserves memory |
| `ParallelGCThreads`, `ConcGCThreads` | containers with odd CPU limits | wrong CPU detection is better fixed at its source |
| `SoftMaxHeapSize` | ZGC, Shenandoah: normal operating size | a goal, not a limit |

**Do not** set `-Xmn` or `NewRatio` with G1. A fixed young size disables its pause-time control.

## Reducing allocation

Find sites with JFR (`jdk.ObjectAllocationSample`) before touching code. Frequent winners:

- boxing in streams and maps
- `String.format`, regular expressions compiled per call, string building in disabled log statements
- converting between DTO layers without need
- reading a whole payload into `byte[]` and then a `String`, where streaming works

Do **not** pool small objects. Pooling makes them old, forces synchronization and defeats cheap young collection. Pool only what is expensive to create: connections, threads, direct buffers.

## Engineering scenario: pauses every night at 02:00

A service had 180 ms p99 all day and 4 s at 02:00. The log showed `Pause Full (G1 Compaction Pause)` at 02:03, after repeated `Humongous Allocation`. A report loaded 800,000 rows into a list and serialized it into one `byte[]` of 300 MB. No flag was changed. The report now uses a cursor with a fetch size of 1,000 and streams to object storage. Full GCs disappeared, and the heap could be *reduced* by a quarter.

## Interview questions

??? question "You have a 4 GB live set. How big should the heap be?"
    Start between 8 and 16 GB, then measure. With less, G1 marks almost continuously. More gives rarer cycles at higher cost. Below 32 GB, references stay compressed.

??? question "GC overhead is 15%. First three actions?"
    Check the trend of the live set, to exclude a leak. Compare heap with live set, and enlarge if the ratio is below 2. Take an allocation profile and fix the top site. Only then consider other collectors or flags.

??? question "Would you reduce MaxGCPauseMillis from 200 to 50?"
    If pauses violate an objective, yes, carefully. G1 shrinks the young generation, so collections are more frequent and objects have less time to die, which increases promotion. Watch overhead and mixed collections. If 50 is not reachable, ZGC is the more honest solution.

## Exercises

1. Compute allocation rate, promotion rate and overhead from one of your production logs.
2. Cut the allocation of one endpoint by half using JFR, and document the effect on GC frequency.

## Summary

Objective, log, live set, heap size, collector, allocation, then flags. Compute rates from logs. Change one thing at a time, and prefer removing garbage to tuning its removal.
