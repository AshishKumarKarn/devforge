---
level: Staff
priority: critical
objectives:
  - Distinguish the kinds of OutOfMemoryError and act on each
  - Find a leak with a heap dump in a few steps
  - Recognise the recurring leak patterns in Java services
prereqs: [core-java/12-garbage-collection/tuning.md, core-java/11-jvm/troubleshooting.md]
related: [core-java/12-garbage-collection/references.md, core-java/11-jvm/class-loading.md, core-java/16-exercises/debugging.md]
refs: [troubleshoot-mem, troubleshoot, mat, jcmd]
---
# Leaks and OutOfMemoryError

## What a leak is in Java

The collector reclaims everything unreachable. A Java leak is therefore an object that is **reachable but no longer useful**. GC works perfectly; your object graph is wrong. So the question is never "why does GC not collect this?" but "**who still refers to it?**"

## Reading the error

| Message | Meaning | First step |
|---|---|---|
| `Java heap space` | no room even after full GC | heap dump: leak, or too small? |
| `GC overhead limit exceeded` | Parallel GC: over 98% of time in GC for under 2% of heap | same |
| `Metaspace` | class metadata exhausted | class-loader leak, run-time class generation |
| `unable to create native thread` | OS limit or native memory | thread count, `ulimit -u`, pids cgroup. **Not** a heap problem |
| `Direct buffer memory` | above `MaxDirectMemorySize` | buffers not released, Netty leak detector |
| `Requested array size exceeds VM limit` | array near 2^31 elements | a bug in size computation, or no pagination |
| no error, exit code 137 | killed by the kernel | native memory budget |

The *stack trace* of the error often shows an innocent thread that merely asked for memory last.

What it looks like in the log, from a program that puts 10 KB arrays into a static map with `-Xmx64m`:

```text
GC(24) Pause Full (G1 Compaction Pause) 63M->63M(64M) 1.336ms
GC(25) Pause Full (G1 Compaction Pause) 63M->63M(64M) 1.510ms
Exception: java.lang.OutOfMemoryError thrown from the UncaughtExceptionHandler in thread "main"
```

`63M->63M` after a **full** collection says it all: nothing could be freed. Note the last line, too. Even the handler had no memory left to print a stack trace, so do not count on application logging in this situation.

## Leak or just too small?

Plot heap use **after** old collections:

```mermaid
xychart-beta
    %% narration: Chart of heap used after each marking cycle over 8 hours, in megabytes.
    %% narration: The healthy service stays flat at around 1,400 to 1,520 megabytes.
    %% narration: The leaking service rises steadily from 1,400 to 3,850 megabytes, about 350 more every hour.
    title "Heap after marking cycles (MB)"
    x-axis "hours" [1, 2, 3, 4, 5, 6, 7, 8]
    y-axis "MB" 0 --> 4000
    line "healthy" [1400, 1500, 1450, 1520, 1480, 1500, 1470, 1510]
    line "leaking" [1400, 1750, 2100, 2480, 2800, 3150, 3500, 3850]
```

A flat floor means no leak, whatever the saw-tooth above it looks like. A rising floor means a leak, or a cache that has not reached its limit.

## Heap dump procedure

1. Capture: `jcmd <pid> GC.heap_dump /dumps/a.hprof`, or automatically on OOM. This pauses the JVM, so first take the instance out of rotation.
2. Open in Eclipse MAT. Start with the **dominator tree**, sorted by **retained** size.
3. For the largest suspect: *Path to GC roots, excluding weak and soft references*.
4. Ask at each step of the path: should this reference still exist?

*Shallow* size is the object itself. *Retained* size is everything that would be freed with it. A `HashMap` is 48 bytes shallow and may retain 3 GB.

With two dumps an hour apart, the comparison of histograms shows what grows. Often that is enough.

## Recurring patterns

| Pattern | Sign in the dump | Fix |
|---|---|---|
| Static map as a cache without limit | one `ConcurrentHashMap` dominates | bounded cache with TTL |
| `ThreadLocal` not removed on pool threads | `Thread` → `ThreadLocalMap` → your object | `remove()` in `finally`, or scoped values |
| Listeners never deregistered | publisher → list → many controllers | deregister, or weak listeners |
| Inner class or lambda holds outer object | `this$0` in the path | static nested class, capture only what is needed |
| Mutable map keys | many equal keys | immutable keys |
| Unbounded queue | `LinkedBlockingQueue$Node` millions | bounded queue with rejection |
| Hibernate session in a long batch | `StatefulPersistenceContext` huge | `flush` and `clear` in chunks, or stateless session |
| Metrics tagged with user IDs | meter registry dominates | only low-cardinality tags |

```java title="LeakyPool.java"
import java.util.concurrent.*;

public class LeakyPool {
    static final ThreadLocal<byte[]> BUFFER = new ThreadLocal<>();

    static void handle(boolean cleanup) {
        BUFFER.set(new byte[1_000_000]);
        try { /* use the buffer */ }
        finally { if (cleanup) BUFFER.remove(); }
    }
    static boolean stillThere(ExecutorService pool) throws Exception {
        return pool.submit(() -> BUFFER.get() != null).get();
    }
    public static void main(String[] args) throws Exception {
        try (var pool = Executors.newFixedThreadPool(1)) {
            pool.submit(() -> handle(false)).get();
            System.out.println("next request sees old data: " + stillThere(pool));
            pool.submit(() -> handle(true)).get();
            System.out.println("after remove: " + stillThere(pool));
        }
    }
}
```

```text title="Output"
next request sees old data: true
after remove: false
```

This is more than a leak. The next request on that thread can read the **previous user's** data.

## Runbook: memory alert at 3 a.m.

1. Is it one instance or all? One: take it out of rotation and keep it for analysis. All: correlate with the last deployment and consider rollback.
2. Look at heap after GC. If flat, go to native memory.
3. Take a histogram (pause!) or a dump on the isolated instance.
4. Mitigate: rolling restart buys hours. Say so clearly, and do not call it fixed.
5. Analyse, write a test that reproduces the growth, fix, and add an alert on *heap after GC*, not on heap used.

## Interview questions

??? question "Memory rises to 90% and falls, repeatedly. Is that a leak?"
    No, that is a normal saw-tooth. The JVM uses what it was given. Alerting on heap used produces noise. Look at the floor after old collections, and at GC overhead.

??? question "How do you find a leak when the dump is 60 GB?"
    Run MAT in batch mode on a large machine (`ParseHeapDump`), or compare two class histograms first. JFR's `OldObjectSample` event shows sampled old objects with allocation traces and paths to roots, at a fraction of the cost.

??? question "Should the application catch OutOfMemoryError and continue?"
    No. Another thread may have been interrupted in the middle of an update, with locks and shared state inconsistent. Exit, restart, analyse the dump.

??? question "A leak only appears in production. What next?"
    Compare traffic features, not only volume: a tenant, locale or error path absent in tests. Take histograms an hour apart in production, identify the growing class, and look for the code that adds to its container. Error paths that skip cleanup are the classic.

## Exercises

1. Build three leaks from the table, take a dump for each and find the path to the root in MAT.
2. Define alerts for a service based on heap after GC, GC overhead and allocation stalls.

## Summary

Leaks are unwanted references. Read the exact error, look at the floor after collection, then at retained size and the path to the roots. Restarting mitigates; only removing the reference fixes.
