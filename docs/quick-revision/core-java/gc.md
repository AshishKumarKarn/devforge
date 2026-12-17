---
level: Senior
priority: critical
objectives:
  - Explain generational collection and why it works
  - Compare Serial, Parallel, G1, ZGC and Shenandoah
  - Follow a tuning and diagnosis checklist
related: [core-java/12-garbage-collection/index.md, core-java/12-garbage-collection/g1.md, core-java/12-garbage-collection/low-latency.md, core-java/12-garbage-collection/tuning.md, core-java/12-garbage-collection/troubleshooting.md]
refs: [gctuning, gc-g1, gc-zgc, jep523, jep439, jep521, jep535]
---
# Garbage collection in fifteen minutes

## In one minute

- GC finds **reachable** objects from roots (stacks, statics, JNI, etc.) and reclaims the rest. Reference counting is not used; cycles are no problem.
- **Generational hypothesis**: most objects die young. So collect the young generation often and cheaply (copying survivors), and the old generation rarely.
- Three goals compete: **throughput**, **latency** (pause times) and **footprint**. Every collector picks a balance.
- G1 is the default (and in JDK 27 in all environments, JEP 523). ZGC for very low pauses with large heaps.

## The generational heap

![Generational heap with eden, survivors and old generation](../../assets/diagrams/generational-heap.svg)

Minor GC: live objects from eden and one survivor space copied to the other survivor or promoted to old after the tenuring threshold. Cost proportional to **live** objects, not garbage.

## Collectors

| Collector | Flag | Pauses | Best for |
|---|---|---|---|
| Serial | `-XX:+UseSerialGC` | stop-the-world, one thread | small heaps, containers with 1 CPU |
| Parallel | `-XX:+UseParallelGC` | stop-the-world, many threads | batch throughput |
| **G1** | `-XX:+UseG1GC` (default) | short, target `MaxGCPauseMillis=200` | general purpose |
| **ZGC** | `-XX:+UseZGC` | sub-millisecond, concurrent, generational only since 24 | large heaps, latency |
| Shenandoah | `-XX:+UseShenandoahGC` | concurrent compaction; generational mode product in 25 | latency |
| Epsilon | `-XX:+UseEpsilonGC` | none; no collection | tests, very short jobs |

CMS was removed in JDK 14.

## G1 in five lines

1. Heap of equal **regions**; each is eden, survivor, old or humongous.
2. Young collections evacuate eden and survivors.
3. Concurrent marking starts at `InitiatingHeapOccupancyPercent` (adaptive).
4. **Mixed collections** then evacuate young regions plus the old regions with the most garbage ("garbage first").
5. Objects ≥ half a region are humongous and allocated directly in old regions.

![G1 regions](../../assets/diagrams/g1-regions.svg)

## Tuning checklist

1. Set `-Xms` = `-Xmx` for servers, or `-XX:MaxRAMPercentage` in containers.
2. Pick the collector by goal; set a pause goal rather than generation sizes.
3. Turn on logs: `-Xlog:gc*:file=gc.log:time,uptime,level,tags`.
4. Look for: allocation rate, promotion rate, pause distribution, full GCs, humongous allocations, to-space exhausted.
5. Fix the application first: allocation hot spots (JFR), leaks (heap dump, dominator tree), caches without bounds.

## Symptoms and causes

| Symptom | Likely cause |
|---|---|
| Frequent young GCs | high allocation rate |
| Old gen grows after each full GC | leak |
| Long G1 pauses with "to-space exhausted" | not enough free regions; heap too small or IHOP too late |
| Many humongous allocations | large arrays or buffers; raise region size or change code |
| `OutOfMemoryError: GC overhead limit exceeded` | (Parallel) almost all time spent in GC |
| High RSS but small heap | Metaspace, threads, direct buffers, code cache: use Native Memory Tracking |

## Rapid-fire questions

??? question "Can Java have memory leaks?"
    Yes: unintentionally reachable objects, such as growing static maps, listeners never removed, ThreadLocals in pools, and caches without eviction.

??? question "Why is a young collection cheap?"
    It copies only live objects, which are few, and reclaims eden wholesale.

??? question "When choose ZGC over G1?"
    When pause times must stay in the low milliseconds or below regardless of heap size, and you can afford some throughput and memory overhead.

??? question "What are soft, weak and phantom references for?"
    Soft: cleared under memory pressure (rarely the right cache). Weak: cleared at the next GC once only weakly reachable (`WeakHashMap` keys). Phantom: post-mortem cleanup via `Cleaner`, replacing finalisation.

## Say it in an interview

"GC reclaims unreachable objects; generational collectors exploit that most objects die young. G1 is the default: region-based, with a pause-time goal and mixed collections. For strict latency I'd evaluate generational ZGC. I tune with logs and JFR, and fix allocation and leaks before touching flags."
