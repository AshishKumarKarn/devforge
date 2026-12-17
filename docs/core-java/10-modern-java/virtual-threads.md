---
level: Senior
priority: critical
objectives:
  - Explain mounting, unmounting and the continuation behind a virtual thread
  - Predict throughput with Little's law and know when virtual threads do nothing
  - Describe pinning before and after JDK 24
  - Use structured concurrency and scoped values, knowing what is still preview
prereqs: [core-java/13-java-memory-model/index.md]
related: [core-java/07-collections/iteration-and-concurrent.md, hld/11-reliability-patterns/index.md, core-java/17-concurrency/completablefuture.md]
refs: [jep444, jep491, jep506, jep533, jep543, vt-guide, api-sts, api-scopedvalue]
---
# Virtual threads and structured concurrency

## Why virtual threads

A platform thread wraps an OS thread. It reserves a stack (typically 1 MB or more of address space), costs tens of microseconds to create, and a machine runs out of them in the thousands. Yet a typical request thread spends almost all its time *waiting*.

**Little's law** makes the limit concrete: `concurrency = throughput × latency`. With 200 threads and 100 ms per request, the maximum is 2,000 requests per second, however idle the CPU is.

Asynchronous and reactive code breaks the limit by never blocking, but pays with callback structure, unusable stack traces and divided libraries. Virtual threads keep blocking code and make blocking **cheap**.

## How they work

```mermaid
sequenceDiagram
    participant VT as Virtual thread
    participant S as Scheduler, a ForkJoinPool
    participant C as Carrier thread
    participant IO as Poller
    S->>C: mount VT, stack frames on carrier
    VT->>VT: run until it blocks on socket read
    VT->>S: yield, copy frames to heap as stack chunk
    C->>S: carrier takes another virtual thread
    IO-->>S: socket ready, VT runnable
    S->>C: mount VT, possibly on another carrier
    VT->>VT: continue after the read
```

- A virtual thread is a Java object plus a **continuation**. Its stack lives on the heap in chunks and grows as needed, often only a few hundred bytes to a few KB.
- The scheduler is a FIFO `ForkJoinPool` with as many carriers as processors.
- JDK blocking calls (sockets, locks, `sleep`, queues) unmount. Java code does not change.
- There is **no time slicing**. A CPU-bound loop holds its carrier until it blocks.

```java title="TenThousand.java"
import java.time.Duration;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public class TenThousand {
    public static void main(String[] args) throws Exception {
        var done = new AtomicInteger();
        long start = System.nanoTime();
        try (var executor = Executors.newVirtualThreadPerTaskExecutor()) {
            for (int i = 0; i < 10_000; i++)
                executor.submit(() -> { Thread.sleep(Duration.ofMillis(500)); return done.incrementAndGet(); });
        }                                                   // close() waits for all tasks
        long ms = (System.nanoTime() - start) / 1_000_000;
        System.out.println(done.get() + " tasks, under 5 s: " + (ms < 5_000));
    }
}
```

```text title="Output"
10000 tasks, under 5 s: true
```

With 200 platform threads the same work needs at least 25 seconds.

## What they do not do

- **They do not make anything faster.** They add *concurrency*, not CPU. CPU-bound work gains nothing.
- **They do not protect downstream systems.** The old pool of 200 also limited database load. Remove it and 20,000 requests reach a pool of 20 connections. Use a `Semaphore` or bulkhead per dependency.
- **Do not pool them.** They are cheap and disposable. Use one per task.
- **`ThreadLocal` caches stop working.** A per-thread buffer is fine with 200 threads and a memory problem with 200,000.

## Pinning

A virtual thread that cannot unmount is *pinned*, and blocks its carrier.

| Situation | JDK 21 to 23 | JDK 24 and later |
|---|---|---|
| Blocking inside `synchronized` | pinned | **unmounts** (JEP 491) |
| `Object.wait()` | pinned | unmounts |
| Native frame on the stack (JNI, FFM upcall) | pinned | pinned |

On 21, the remedy was to replace `synchronized` with `ReentrantLock` around I/O. On 24 or later, do not rewrite code for that reason. Diagnose with the JFR event `jdk.VirtualThreadPinned`.

## Structured concurrency

!!! warning "Preview API"
    `StructuredTaskScope` is in its seventh preview in JDK 27 and is proposed as final for JDK 28 (JEP 543). Its shape changed in 25, 26 and 27. The example was run on JDK 26.

`ExecutorService` lets subtasks outlive the method that started them: if one fails, its siblings continue, and cancelling the parent leaves orphans. Structured concurrency binds subtasks to a lexical block.

```java title="Page.java"
// preview
import java.util.concurrent.*;

public class Page {
    static String user() throws Exception { Thread.sleep(50); return "asha"; }
    static Integer orders() throws Exception { Thread.sleep(80); return 3; }
    static String broken() { throw new IllegalStateException("recommendations down"); }

    public static void main(String[] args) throws Exception {
        try (var scope = StructuredTaskScope.open()) {        // default: all must succeed
            var u = scope.fork(Page::user);
            var o = scope.fork(Page::orders);
            scope.join();                                      // waits, throws if any failed
            System.out.println(u.get() + " has " + o.get() + " orders");
        }
        try (var scope = StructuredTaskScope.open()) {
            scope.fork(Page::broken);
            scope.fork(Page::orders);                          // cancelled when its sibling fails
            scope.join();
        } catch (Exception e) {
            System.out.println("cause: " + e.getCause().getMessage());
        }
    }
}
```

```text title="Output"
asha has 3 orders
cause: recommendations down
```

```mermaid
flowchart TB
    P["handle request"] --> S["scope opens"]
    S --> A["fork user"]
    S --> B["fork orders"]
    A --> J["join"]
    B --> J
    A -. "failure cancels sibling" .-> B
    J --> C["scope closes: no thread survives"]
```

## Scoped values (final in JDK 25)

`ThreadLocal` is mutable from anywhere, lives as long as the thread, and is copied expensively by `InheritableThreadLocal`. A `ScopedValue` is immutable and bound only for the duration of a call, and subtasks in a structured scope inherit it at no copying cost.

```java title="Tenant.java"
public class Tenant {
    static final ScopedValue<String> TENANT = ScopedValue.newInstance();
    static void audit(String what) { System.out.println(TENANT.orElse("none") + ": " + what); }
    public static void main(String[] args) {
        ScopedValue.where(TENANT, "acme").run(() -> {
            audit("login");
            ScopedValue.where(TENANT, "globex").run(() -> audit("impersonate"));
            audit("logout");
        });
        audit("after");
    }
}
```

```text title="Output"
acme: login
globex: impersonate
acme: logout
none: after
```

## Engineering scenario: the stalled service on 21

After enabling virtual threads, a Java 21 service froze under load with idle CPU. Thread dumps showed eight carriers, all inside a `synchronized` method of an older driver, waiting for the network. Eight cores meant eight carriers, so eight slow calls stopped everything. Short term: raise `-Djdk.virtualThreadScheduler.maxPoolSize` and limit that driver with a semaphore. Proper fix: upgrade the driver, or move to JDK 25.

## Interview questions

??? question "Virtual threads or reactive programming?"
    For request-response services with blocking I/O, virtual threads give similar scalability with ordinary code, debuggers and stack traces. Reactive remains useful for streaming with fine-grained back-pressure and event composition. "Reactive is faster" is usually a claim about thread limits that virtual threads have removed.

??? question "You switch Tomcat to virtual threads and the database falls over. Why?"
    The thread pool was acting as an accidental bulkhead. Now all requests run, then queue for connections and time out. Limit concurrency explicitly, shed load early, and set connection acquisition timeouts.

??? question "Where is a virtual thread's stack while it is blocked, and what does that mean for GC?"
    In heap stack-chunk objects. Millions of blocked threads are heap data that GC must trace. They are not GC roots the way platform threads are: an unreferenced, blocked virtual thread may not show in some tools.

??? question "Does synchronized still have disadvantages compared with ReentrantLock on JDK 25?"
    Pinning is no longer one. `ReentrantLock` still offers timed and interruptible acquisition, fairness and multiple conditions. Choose by feature.

## Exercises

1. Reproduce pinning on JDK 21 and show it gone on 24 or later, using JFR.
2. Build a fan-out endpoint that calls three services with a common deadline and returns partial results for an optional one.

## Summary

Virtual threads make blocking cheap by parking stacks on the heap. They raise concurrency, not speed, so add explicit limits. Since JDK 24 `synchronized` is no longer a concern. Scoped values are final; structured concurrency is close.
