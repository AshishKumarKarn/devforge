---
level: Senior
priority: critical
objectives:
  - Explain reachability, GC roots and tri-colour marking
  - Describe Eden, survivors, promotion and the generational hypothesis
  - Use minor, major and full GC terms precisely
  - Explain why card tables and write barriers exist
related: [core-java/12-garbage-collection/references.md, core-java/12-garbage-collection/collectors.md, core-java/12-garbage-collection/g1.md, core-java/12-garbage-collection/low-latency.md, core-java/11-jvm/memory.md]
refs: [gctuning, gc-impl, jep534, jep523, jvms2]
---
# Garbage collection fundamentals

!!! tip "Go deeper"
    The [JVM Performance Engineering course](../../jvm-performance/index.md) puts these collectors side by side on one workload, and covers allocation budgets, JFR profiling, leaks, native memory and startup.

## Why automatic collection

Manual memory management has two symmetrical bugs. Free too early and you corrupt memory; free too late, or never, and you leak. In concurrent programs, *nobody* may know when the last user has finished. A collector answers the question globally, at the price of CPU, memory headroom and pauses.

You always trade three quantities: **throughput** (share of CPU left for the application), **latency** (length of pauses) and **footprint** (memory needed). You may improve two at the expense of the third.

## What is garbage?

An object is live if it can be reached through references from a **GC root**:

- locals and operands in the frames of live threads
- static fields of loaded classes
- JNI references
- monitors in use, system classes and other JVM-internal references

```mermaid
flowchart LR
    subgraph Roots
        S["stack local"]
        ST["static field"]
    end
    S --> A["Order"] --> B["Customer"]
    ST --> C["Cache"] --> D["entry"]
    X["Node X"] --> Y["Node Y"]
    Y --> X
    style X stroke-dasharray: 5 5
    style Y stroke-dasharray: 5 5
```

X and Y refer to each other and are garbage all the same. Reference counting would miss that cycle and would also need atomic counter updates on each assignment. That is why the JVM traces.

Notice what follows: **GC work is proportional to what is alive, not to what is dead.** (Sweeping is the exception.) Creating garbage is cheap. Keeping things alive is expensive.

## Basic algorithms

| Algorithm | Steps | Cost | Weakness |
|---|---|---|---|
| Mark-sweep | mark live, put the rest on free lists | heap size | fragmentation, slower allocation |
| Mark-compact | mark, slide live objects together | several passes over live data | long pauses if not concurrent |
| Copying | copy live objects to an empty space, drop the old one | live data only | needs reserve space |

Young collections copy, because few objects survive. Old collections mark and then compact, or evacuate selected regions.

### Tri-colour marking

Concurrent marking runs while the application changes the graph. Objects are *white* (not seen), *grey* (seen, fields not scanned) or *black* (done). An object is lost only if both happen during marking:

1. a black object gets a reference to a white object, **and**
2. every grey path to that white object is deleted.

Collectors break one condition with barriers. **Snapshot-at-the-beginning** (G1, Shenandoah) records overwritten references, so everything alive at the start survives. It may keep some *floating garbage* until the next cycle.

## Generations

**Weak generational hypothesis**: most objects die young, and few references go from old to young objects. So collect a small young area often, where almost everything is dead, and the old area rarely.

![Generational heap: Eden, two survivor spaces and the old generation](../../assets/diagrams/generational-heap.svg)

Life of an object:

1. Allocated in a TLAB in **Eden**. Very large objects may go directly to old (or humongous regions in G1).
2. Eden fills: a **young collection** copies survivors to a survivor space and increments their **age**, kept in 4 bits of the header, hence at most 15.
3. In later collections, survivors move between the two survivor spaces and age further.
4. At the tenuring threshold, they are **promoted** to the old generation.

The threshold is adaptive. If survivors of some age would fill more than half of a survivor space (`TargetSurvivorRatio=50`), everything that age and older is promoted at once. If survivors do not fit at all, objects are promoted immediately: **premature promotion**. It fills old with objects about to die, the most common reason for needlessly frequent old collections.

### Old to young references

A young collection must find references *from* old objects without scanning the old generation. The JVM divides memory into 512-byte **cards**. A **write barrier**, a few instructions after every reference store, marks the card as dirty. Young collections scan only dirty cards.

This is why reference stores cost slightly more than primitive stores, and why a huge long-lived array that constantly receives new objects makes young collections slow.

## Minor, major, full

These terms come from tools, not a specification.

| Term | Use it for |
|---|---|
| **Minor / young** | collection of the young generation only. It **does** stop the world (except in ZGC and Shenandoah, where almost all of it is concurrent) |
| **Major / old** | collection of the old generation. With G1 it is concurrent marking followed by *mixed* pauses. Ambiguous, so say what you mean |
| **Full** | whole heap and Metaspace, usually stop-the-world with compaction. In G1 it is a *failure mode* |

## Stop-the-world and safepoints

Pauses are needed because moving an object requires all references to it to change as if at once. Collectors differ in how much they do inside the pause. Threads must first reach a [safepoint](../11-jvm/index.md#safepoints), and that waiting time is part of what users feel.

## Interview questions

??? question "Walk me through the life of an object from new to reclamation."
    Escape analysis may remove it. Otherwise it is placed in the thread's TLAB in Eden. If reachable at the next young GC, it is copied to a survivor space with age 1. It may be copied several more times, then promoted by age, or earlier if survivors overflow. In the old generation it stays until marking finds it unreachable, and its region is evacuated or compacted. If it died in Eden, nothing was ever done for it: the whole space is simply reused.

??? question "Why two survivor spaces?"
    Copying needs an empty target. Survivors from Eden **and** the occupied survivor space are copied to the empty one, which leaves memory compact. With a single space, survivors would have to be compacted in place or promoted at once. Region-based collectors use any free regions, so "S0 and S1" does not apply literally to G1.

??? question "Does a bigger heap mean longer pauses?"
    For Serial and Parallel full collections, roughly yes, with the amount of *live* data. For G1 young pauses, what counts is surviving data and remembered-set work. For ZGC, practically no. A bigger heap usually makes collections rarer, which also gives objects more time to die.

??? question "Can you force garbage collection?"
    `System.gc()` is a request. By default HotSpot performs a full collection, which is a long pause with some collectors. `-XX:+DisableExplicitGC` ignores it, but that may break direct-buffer cleanup, which relies on it. With G1, `-XX:+ExplicitGCInvokesConcurrent` is a better compromise.

## Exercises

1. Explain with the tri-colour model why G1 must remember *overwritten* references.
2. Run a program with `-Xlog:gc+age=trace` and relate the tenuring threshold to survivor occupancy.

## Summary

Trace from roots; work follows live data. Generations exploit early death, cards make young collection independent of old size, barriers make concurrent marking correct. Use "full GC" only for full collections.
