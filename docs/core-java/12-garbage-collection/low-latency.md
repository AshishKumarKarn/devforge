---
level: Staff
priority: critical
objectives:
  - Explain concurrent relocation with coloured pointers and load barriers
  - Compare ZGC and Shenandoah designs
  - Recognise allocation stalls and size for them
prereqs: [core-java/12-garbage-collection/g1.md]
related: [core-java/12-garbage-collection/tuning.md, core-java/13-java-memory-model/barriers.md]
refs: [gc-zgc, jep439, jep490, jep521, jep535, zgc-wiki, shen-wiki]
---
# ZGC and Shenandoah

## Why moving objects is the hard part

Marking concurrently was solved by CMS and G1. *Moving* objects while threads use them is harder: after a copy, two versions exist, and some references still point to the old one. G1 avoids the problem by stopping the world during evacuation. ZGC and Shenandoah let the application **help repair references as it touches them**.

## ZGC

### Coloured pointers and barriers

ZGC stores state in unused bits of 64-bit references. A **load barrier** runs when a reference is loaded from the heap:

```mermaid
flowchart TD
    L["load reference from a field"] --> C{"Colour good for the current phase?"}
    C -- "yes, nearly always" --> U["use it"]
    C -- no --> S["slow path: mark, or look up the forwarding table"]
    S --> H["heal: write the corrected reference back to the field"]
    H --> U
```

Because the field is corrected, each stale reference costs the slow path once. The application never sees an old address, even if the object has just moved.

### The cycle

1. **Pause**: switch colours and phase. Constant time.
2. **Concurrent mark**, including thread stacks, which are processed concurrently with the help of stack watermarks.
3. **Pause**: end of marking.
4. **Concurrent relocate**: copy objects from sparsely used pages, record forwarding.
5. Remaining stale references are fixed by load barriers, or at the latest during the next marking.

Pauses are typically far below a millisecond and do not depend on heap or live-set size. Heaps from a few hundred MB up to 16 TB are supported.

### Generational ZGC

The first ZGC had one generation and had to mark *everything* to reclaim anything. Generational ZGC (JEP 439) arrived in 21, became the default mode in 23, and the old mode was **removed in 24** (JEP 490). `-XX:+ZGenerational` is therefore obsolete; `-XX:+UseZGC` suffices. It adds a *store* barrier to track old-to-young references.

In logs you see *Minor* and *Major Collection*:

```text
GC(2) Major Collection (Warmup) 78M(30%)->72M(28%) 0.007s
GC(3) Minor Collection (Allocation Rate) 114M(45%)->72M(28%) 0.006s
```

!!! warning "Those times are not pauses"
    0.007 s is the duration of the **concurrent** cycle. The pauses appear with `-Xlog:gc+phases`.

## Shenandoah

Shenandoah also evacuates concurrently but keeps forwarding information in the **old copy's object header**, and uses a load-reference barrier. It is region-based like G1, and supports compressed references, an advantage below 32 GB. Generational mode became a product feature in 25 (JEP 521), and JEP 535 makes it the default in JDK 28. Until then: `-XX:+UseShenandoahGC -XX:ShenandoahGCMode=generational`.

| | ZGC | Shenandoah |
|---|---|---|
| State kept in | the pointer | the old object's header |
| Compressed references | no | yes |
| Generational | only mode since 24 | product option since 25 |
| Availability | all OpenJDK builds | most vendors, not Oracle builds |

## Allocation stalls

The collector races the application. If allocation outruns reclamation, ZGC stalls the **allocating threads** (`Allocation Stall` in the log); Shenandoah paces, then degenerates to a stop-the-world collection. So pauses are tiny until the heap is too small, and then latency becomes terrible.

Rough sizing: free heap during a cycle must exceed `allocation rate × cycle duration`. With 2 GB/s and a 1 s cycle, you need more than 2 GB **on top of** the live set, plus margin for bursts.

## Engineering scenario

A search service with a 40 GB heap had a p99.9 of 350 ms with G1, dominated by mixed pauses. With ZGC, pauses vanished from the percentiles, and CPU rose by 12%. A week later, a bulk reindex caused multi-second latencies: allocation stalls. `-XX:SoftMaxHeapSize` was set to 40 GB and `-Xmx` to 52 GB, so that ZGC normally works within 40 GB and uses the rest for bursts.

## Interview questions

??? question "How can ZGC move an object while my thread reads it?"
    My thread obtains the reference through a load barrier, which ensures it refers to the current copy. If the object lies in a page being relocated, the barrier copies it or finds the copy made by someone else. A CAS on the forwarding entry decides the winner. An address already held in a register was handled at the safepoint or handshake that changed the phase.

??? question "Why does ZGC memory look three times too high in some tools?"
    Earlier versions mapped the heap at several virtual addresses, so RSS counted it repeatedly. Generational ZGC no longer uses multi-mapping.

??? question "If pauses are below 1 ms, why not always use it?"
    Barrier cost, concurrent CPU, no compressed references, and more headroom. For a service with a 2 GB heap whose G1 pauses are 15 ms and whose downstream calls take 50 ms, nobody notices the gain, only the bill.

## Exercises

1. Run an allocation-heavy program with ZGC and reduce `-Xmx` until stalls appear. Compute the free-heap formula with the logged rates.
2. Explain why "self-healing" makes the slow path rare.

## Summary

Both collectors relocate concurrently by letting barriers repair references. Pauses are independent of heap size. The bill is CPU, headroom and the danger of stalls when you allocate faster than they collect.
