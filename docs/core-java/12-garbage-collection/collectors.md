---
level: Senior
priority: critical
objectives:
  - Compare all HotSpot collectors on throughput, latency and footprint
  - Choose a collector from workload facts
  - Explain Serial and Parallel as the baseline for the concurrent collectors
prereqs: [core-java/12-garbage-collection/index.md]
related: [core-java/12-garbage-collection/g1.md, core-java/12-garbage-collection/low-latency.md, core-java/12-garbage-collection/tuning.md]
refs: [gc-avail, gctuning, jep363, jep523, jep318, jep248]
---
# Collectors and how to choose

## Why there are several

No collector wins on throughput, latency and footprint at once. A nightly batch job does not care about a two-second pause. A trading gateway cares about 5 ms. A 256 MB sidecar cares about neither, only about memory.

## Comparison

| | Serial | Parallel | G1 | ZGC | Shenandoah |
|---|---|---|---|---|---|
| Flag | `UseSerialGC` | `UseParallelGC` | `UseG1GC` | `UseZGC` | `UseShenandoahGC` |
| GC threads | 1 | many | many | many | many |
| Young collection | pause, copying | pause, copying | pause, copying regions | concurrent | concurrent (generational mode) |
| Old collection | pause, mark-compact | pause, mark-compact | concurrent mark, then mixed pauses | concurrent, including relocation | concurrent, including evacuation |
| Pause depends on | live data | live data | collection set, tuned to a goal | root set, almost constant | root set, almost constant |
| Typical pause | up to seconds | up to seconds | tens to 200 ms | well below 1 ms | about 1 ms and below |
| Barriers | card mark | card mark | card mark, SATB | load and store (coloured pointers) | load reference, SATB |
| Best for | tiny heaps, CLI tools | batch, throughput | general servers | large heaps, strict latency | strict latency, also with compressed references |
| Status in JDK 27 | supported | supported | **default everywhere** | generational only | available in most builds, not in Oracle's |

**Epsilon** (`-XX:+UnlockExperimentalVMOptions -XX:+UseEpsilonGC`) allocates and never reclaims. It is for performance testing and jobs that end before memory does.

**CMS** was deprecated in 9 and **removed in 14**. It did not compact, so it fragmented and finally fell back to a long single-threaded full collection. Knowing *why* it disappeared is more valuable than its phases.

## Serial and Parallel

Both use contiguous generations and stop the world for everything. Parallel uses several threads and adapts generation sizes to goals: `MaxGCPauseMillis`, then `GCTimeRatio`, then footprint.

```mermaid
gantt
    title One CPU-second, seen by the application (schematic)
    dateFormat X
    axisFormat %L ms
    section Parallel
    app runs       :0, 400
    young pause    :crit, 400, 440
    app runs       :440, 800
    full pause     :crit, 800, 1000
    section G1
    app plus marking :0, 480
    young pause    :crit, 480, 510
    app runs       :510, 900
    mixed pause    :crit, 900, 940
    app runs       :940, 1000
    section ZGC
    app plus concurrent GC :0, 1000
```

The concurrent collectors do not reduce work. They **move it** from pauses into CPU shared with your threads, and usually do somewhat more in total. On a machine without spare CPU, a concurrent collector can make latency worse.

## Default selection

Until JDK 26, the JVM chose G1 only on "server-class" machines, and otherwise Serial: below 2 processors or below 1792 MB of memory. JDK 27 always chooses G1 (JEP 523). Check with `-Xlog:gc`, whose first line names the collector.

## Choosing

```mermaid
flowchart TD
    A{"Heap under about 100 MB or one CPU?"} -- yes --> S["Serial, or keep G1 on 27 and measure"]
    A -- no --> B{"Only total run time matters?"}
    B -- yes --> P["Parallel"]
    B -- no --> C{"p99 or p99.9 target below about 100 ms violated by GC?"}
    C -- no --> G["G1, the default"]
    C -- yes --> D{"Spare CPU and 20 to 30% more heap?"}
    D -- yes --> Z["ZGC or Shenandoah"]
    D -- no --> T["Reduce allocation, tune G1, or add capacity"]
```

Begin with the default. Change when **GC logs show** that the collector causes a violated objective.

## Interview questions

??? question "Which collector for a 64 GB in-memory service with a p99.9 of 20 ms?"
    ZGC. Pauses do not grow with heap or live set. Plan headroom, because allocation continues while it collects, and spare cores. Validate with production-like allocation rates and watch for allocation stalls.

??? question "Which for a Spark-like batch job?"
    Parallel, if jobs are judged by completion time and pauses do not trigger heartbeat timeouts. Otherwise G1. Measure total run time and not pause length.

??? question "Why is throughput higher with Parallel than with ZGC?"
    Cheaper barriers, no concurrent threads competing, better locality through full compaction. With ZGC, each reference load and store passes a small check, and relocation runs beside the application.

??? question "Is G1 'always' better than Parallel?"
    No, and in an interview any "always" is a warning sign. JEP 522 in JDK 26 narrowed the throughput gap, but G1 still does concurrent marking and maintains remembered sets.

## Exercises

1. Run the same allocation-heavy program with each collector on your JDK and tabulate total time, longest pause and CPU time.
2. Find out which collector your smallest production container really uses.

## Summary

Serial for tiny, Parallel for batch, G1 for nearly everything, ZGC or Shenandoah for strict latency with headroom. Concurrent collectors trade CPU for pauses. Let logs decide.
