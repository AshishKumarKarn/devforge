---
level: Senior
summary: Memory problems in Java services, telling a leak from a large live set by heap after GC with a runnable leak model, heap dumps and dominator trees, common leak sources, OutOfMemoryError types, and native memory outside the heap measured with Native Memory Tracking.
objectives:
  - Diagnose a heap leak from GC data and a heap dump
  - Recognise the common leak patterns in Java services
  - Account for native memory with NMT
related: [core-java/11-jvm/memory.md, kubernetes/03-the-jvm-in-a-container.md, jvm-performance/05-choosing-and-tuning-a-collector.md]
refs: [jdk-nmt, jdk-diagnostic-tools, jcmd]
---
# Memory leaks and native memory

## Leak or just big?

A Java leak is memory that is still **reachable** but no longer **needed**. The signal is the **heap after full GC** (the live set) rising steadily over hours or days, not heap usage before GC, which always saw-tooths.

```java title="LeakModel.java"
import java.util.*;

/** A leak is memory that is reachable but no longer needed. Heap after each full GC grows; the dominator is what to fix. */
public class LeakModel {
    record Session(String id, byte[] data) {}
    static final Map<String, Session> SESSIONS = new HashMap<>();          // never evicted: the leak

    public static void main(String[] args) {
        long liveBaselineKb = 180_000;
        for (int hour = 1; hour <= 6; hour++) {
            for (int i = 0; i < 2_000; i++) { String id = "s-" + hour + "-" + i; SESSIONS.put(id, new Session(id, new byte[0])); }
            long leakedKb = SESSIONS.size() * 24L;                           // 24 KB of state per abandoned session
            System.out.printf("hour %d: heap after full GC %4d MB (sessions retained: %d)%n", hour, (liveBaselineKb + leakedKb) / 1024, SESSIONS.size());
        }
        System.out.println("dominator in the heap dump: static HashMap SESSIONS retains " + SESSIONS.size() * 24 / 1024 + " MB");
        System.out.println("fix: bound and expire (Caffeine maximumSize + expireAfterAccess), or remove on logout");
    }
}
```

```text title="Output"
hour 1: heap after full GC  222 MB (sessions retained: 2000)
hour 2: heap after full GC  269 MB (sessions retained: 4000)
hour 3: heap after full GC  316 MB (sessions retained: 6000)
hour 4: heap after full GC  363 MB (sessions retained: 8000)
hour 5: heap after full GC  410 MB (sessions retained: 10000)
hour 6: heap after full GC  457 MB (sessions retained: 12000)
dominator in the heap dump: static HashMap SESSIONS retains 281 MB
fix: bound and expire (Caffeine maximumSize + expireAfterAccess), or remove on logout
```

A rising floor means a leak; a flat but high floor means the live set is simply large (size the heap, or shrink the data).

## Finding it with a heap dump

```text title="Heap dump workflow"
-XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/dumps     # always on in production, to a volume
jcmd <pid> GC.heap_dump /dumps/orders.hprof                  # on demand; pauses the JVM, size of the live heap
jcmd <pid> GC.class_histogram | head -20                     # quick: which classes have the most instances and bytes
```

Open the dump in Eclipse MAT or IntelliJ and look at the **dominator tree**: the objects whose removal would free the most memory (their retained size). A leak is usually one dominator, a static map, a cache, a listener list, retaining far more than expected. Then follow its **path to GC roots** to see who holds it.

```mermaid
flowchart TD
    %% narration: Start from the trend of heap after GC. If it rises steadily, take two heap dumps some time apart,
    %% narration: compare the dominator trees, find the structure that grows, and follow its path to the GC roots to the code holding it.
    T["heap after full GC over time"] --> Q{"rising floor?"}
    Q -->|no| L["large live set: size heap or reduce data"]
    Q -->|yes| D["two heap dumps, an hour apart"]
    D --> DT["dominator tree: biggest retained sizes"]
    DT --> G["growing collection, for example a static map"]
    G --> R["path to GC roots: who references it"]
    R --> F["fix: bound, expire, remove, or close"]
```

## Usual suspects

| Leak | Example | Fix |
|---|---|---|
| Unbounded caches and maps | Static `HashMap` keyed by session or request ID | Bounded cache with expiry (Caffeine) |
| Listeners and callbacks | Registered on every request, never removed | Unregister, weak listeners, scope to a lifecycle |
| ThreadLocals in pools | Values set on pooled threads and never cleared | `try/finally remove()`, or `ScopedValue` |
| Classloader leaks | Redeploys in app servers keeping old classloaders | Restart instead of redeploy; fix static references |
| Unclosed resources | Streams, connections, `HttpClient` per request | `try-with-resources`, shared clients |
| Interned or huge strings | Unbounded `String.intern`, logging payloads | Avoid; truncate |

## OutOfMemoryError is several different errors

| Message | Meaning |
|---|---|
| `Java heap space` | Heap full of live objects (leak or undersized heap) |
| `GC overhead limit exceeded` | Parallel collector spending over 98% of time in GC recovering under 2% |
| `Metaspace` | Too many classes: classloader leak, runaway proxies or generated classes |
| `Direct buffer memory` | `-XX:MaxDirectMemorySize` reached: Netty or NIO buffers not released |
| `unable to create native thread` | OS thread or memory limit: thread leak or too many platform threads |
| Container `OOMKilled` (no Java error) | Process total over the cgroup limit, see [JVM in containers](../kubernetes/03-the-jvm-in-a-container.md) |

## Native memory

Heap is only part of the process. **Native Memory Tracking** breaks down the rest:

```text title="Native Memory Tracking"
java -XX:NativeMemoryTracking=summary ...          # 5-10% overhead; 'detail' costs more
jcmd <pid> VM.native_memory summary                # Java Heap, Class, Thread, Code, GC, Internal, Other ...
jcmd <pid> VM.native_memory baseline               # then later:
jcmd <pid> VM.native_memory summary.diff           # what grew since the baseline
```

Typical growth sources: thread stacks (one per platform thread), metaspace (class generation), direct buffers ("Other"), and code cache. Memory allocated by native libraries outside the JVM (JNI, some compression and crypto libraries, glibc arenas) does not appear in NMT; compare NMT's total with the process RSS to spot it.

## Interview angle

??? question "How do you confirm and find a memory leak in production?"
    Watch heap after full GC over time: a rising floor is a leak. Take heap dumps (two, apart in time, or the automatic one on OOM), open the dominator tree, find the structure whose retained size grows, and follow its path to GC roots to the code holding it. Typical causes are unbounded caches, unremoved listeners and ThreadLocals on pooled threads.

??? question "The container is OOMKilled but the heap is fine. Where is the memory?"
    Outside the heap: thread stacks, metaspace, code cache, GC structures, direct buffers, or native libraries. Turn on Native Memory Tracking, take a baseline and a diff under load, and compare with RSS to catch allocations NMT cannot see.
