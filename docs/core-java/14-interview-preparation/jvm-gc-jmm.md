---
level: Staff
priority: critical
objectives:
  - Handle chained follow-up questions on JVM, GC and JMM
  - Correct common myths politely and precisely
prereqs: [core-java/11-jvm/index.md, core-java/12-garbage-collection/index.md, core-java/13-java-memory-model/index.md]
related: [core-java/14-interview-preparation/scenarios.md, quick-revision/core-java/jvm.md, quick-revision/core-java/gc.md, quick-revision/core-java/jmm.md]
refs: [jvms2, jls17, gctuning]
---
# JVM, GC and JMM questions

## Question chains

Senior interviews rarely stop at one question. Practise the chains.

### Chain 1: from `new` to the pause

??? question "1. What happens on `new Order()`?"
    If escape analysis proves that it stays local, C2 may never allocate. Otherwise: ensure that the class is initialized, take space by moving the TLAB pointer, zero the fields, write the header, run the constructor.

??? question "2. The TLAB is full. And then?"
    The thread retires it and requests a new one from Eden, or allocates directly in Eden if the remaining space is too valuable to waste. If Eden is full, a young collection starts.

??? question "3. Why is the young pause short although the heap is 16 GB?"
    Cost is proportional to survivors plus dirty cards, not to heap size. Dead objects cost nothing.

??? question "4. Then why did my young pause suddenly take 800 ms?"
    Many survivors (a burst of long-lived data, or a cache being loaded), survivor overflow, a large reference array with many dirty cards, swapping or CPU throttling, or a long time to safepoint. I'd look at `Evacuate Collection Set`, the age table, and user/sys/real times. If real is far above user divided by workers, the threads did not get CPU.

### Chain 2: one flag

??? question "1. A thread loops on `while (running)`. Another sets running to false. Will it stop?"
    Not necessarily ever, if `running` is plain. The JIT may hoist the read.

??? question "2. It works if I add a log statement. Why?"
    The call is opaque and synchronizes, so the field is reread. That is an accident, not a fix.

??? question "3. With volatile, is everything written before it visible?"
    Yes, to a thread that reads the new value: program order plus volatile rule plus transitivity.

??? question "4. Could I use opaque mode instead?"
    For a pure stop flag, yes: eventual visibility is enough. Not if other data is handed over with it; that needs acquire/release. I would still use `volatile` unless measurements speak against it.

### Chain 3: memory grows

??? question "1. RSS is 3 GB, -Xmx is 2 GB. Is it a leak?"
    Not yet a conclusion. Metaspace, code cache, stacks, direct buffers and GC structures add up. I'd compare NMT with RSS.

??? question "2. NMT shows 600 MB under Thread. What now?"
    Thread count times stack. Look for pools without limits or one client instance per request. Virtual threads do not count here, because their stacks are on the heap.

??? question "3. NMT is stable but RSS still grows."
    Memory outside the JVM's knowledge: native libraries such as compression or TLS, or malloc fragmentation. Try jemalloc with profiling, or limit arenas.

## Single questions

??? question "What exactly is a GC root? Give four."
    A reference the collector considers live without proof: stack locals of live threads, statics of loaded classes, JNI global references, held monitors. In a young collection, dirty cards act as additional roots.

??? question "Is G1 generational, concurrent, compacting, parallel?"
    All four. Generational regions, concurrent marking, compaction by evacuation, parallel workers in pauses. Evacuation itself is *not* concurrent, which is the difference from ZGC and Shenandoah.

??? question "What is a safepoint and how can it hurt latency?"
    A state in which all threads are at known positions. The pause includes waiting for the slowest thread. Look at `-Xlog:safepoint` and compare "reaching" with "at safepoint".

??? question "What does deoptimization mean?"
    A speculative assumption failed, for example a new subclass appeared. The compiled frame is converted to an interpreter frame and execution continues. Normal in warm-up; repeated in one method it is a problem.

??? question "Why is double-checked locking broken without volatile although the write is inside synchronized?"
    The fast-path reader does not take the lock. So there is no happens-before between the constructor's writes and its read. It can see the reference before the fields.

??? question "Is `i++` on a volatile int atomic? On a field accessed only under a lock?"
    The first no: three steps. The second yes in effect, if *every* access uses the same lock.

??? question "How are final fields different in the memory model?"
    They are frozen at the end of construction. Any thread obtaining the reference sees them initialized, even through a data race, if `this` did not escape.

??? question "What changed in recent JVMs that older books get wrong?"
    PermGen is gone (8). Biased locking disabled (15). CMS removed (14). ZGC is generational only (24). `synchronized` no longer pins virtual threads (24). G1 is the default even on small machines, and headers are 8 bytes by default (27).

## Myths

| Myth | Correction |
|---|---|
| "volatile reads go to main memory" | caches are coherent; volatile limits reordering and register caching |
| "Minor GC has no pause" | it stops the world, except in ZGC and Shenandoah |
| "Static variables are in Metaspace" | they are in the `Class` mirror on the heap |
| "Objects are stack-allocated after escape analysis" | HotSpot replaces them by their fields |
| "System.gc() only runs if the JVM feels like it" | by default HotSpot performs a full collection |
| "Nulling references helps GC" | rarely; liveness is known |
| "More heap always improves GC" | not beyond 32 GB compressed references, and not for a leak |

## Summary

Prepare chains and not isolated facts. Name the version when behaviour changed. Use numbers from logs, and say which tool would confirm your hypothesis.
