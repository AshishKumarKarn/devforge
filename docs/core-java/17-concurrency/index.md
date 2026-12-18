---
level: Senior
priority: critical
objectives:
  - Explain what a thread pool is made of and how ThreadPoolExecutor decides to queue, grow or reject
  - Size pools for CPU-bound and I/O-bound work
  - Shut executors down correctly and handle task failures
related: [core-java/17-concurrency/locks-and-synchronizers.md, core-java/17-concurrency/completablefuture.md, core-java/10-modern-java/virtual-threads.md, core-java/13-java-memory-model/index.md]
refs: [api-thread, api-tpe, api-executors, api-jucpkg, vt-guide]
---
# Concurrency in practice: threads and executors

The [Java Memory Model](../13-java-memory-model/index.md) chapter explains what concurrent code *means*. This chapter is about *writing* it: executors, locks and synchronizers, atomics, `CompletableFuture`, and the bugs that appear when it goes wrong. [Virtual threads and structured concurrency](../10-modern-java/virtual-threads.md) are covered in chapter 10.

| Page | Topic |
|---|---|
| this page | threads, executors, `ThreadPoolExecutor` internals, sizing, shutdown |
| [Locks and synchronizers](locks-and-synchronizers.md) | `synchronized` versus `ReentrantLock`, read-write and stamped locks, conditions, latches, semaphores, barriers |
| [Atomics and CAS](atomics-and-cas.md) | compare-and-set, `LongAdder`, ABA, lock-free patterns |
| [CompletableFuture](completablefuture.md) | composing asynchronous work, error handling, timeouts, executors |
| [Concurrency bugs](concurrency-bugs.md) | deadlock, livelock, starvation, check-then-act, and how to diagnose them |


!!! tip "Going further"
    The [Java Concurrency course](../../java-concurrency/index.md) continues from here: ConcurrentHashMap internals, fork/join, lock-free structures, design patterns, structured concurrency, reactive streams, testing with jcstress and JMH, and scalability.

## Why executors, not threads

`new Thread(task).start()` for every request means unbounded thread creation (each platform thread reserves a stack, typically 1 MB of address space, and costs a kernel thread), no reuse, no back-pressure and no way to wait for results. An **executor** separates *submitting* work from *running* it.

## ThreadPoolExecutor internals

```mermaid
flowchart LR
    S["submit(task)"] --> A{"running threads < corePoolSize?"}
    A -->|"yes"| N["start a new core thread with this task"]
    A -->|"no"| Q{"queue.offer(task) succeeds?"}
    Q -->|"yes"| W["task waits in queue"]
    Q -->|"no, queue full"| M{"threads < maximumPoolSize?"}
    M -->|"yes"| E["start an extra thread"]
    M -->|"no"| R["RejectedExecutionHandler"]
```

The surprising consequence: **extra threads beyond the core size are created only when the queue is full**. With an unbounded `LinkedBlockingQueue` (what `Executors.newFixedThreadPool` uses), the queue is never full, `maximumPoolSize` is ignored, and tasks pile up in memory without limit.

Rejection policies: `AbortPolicy` (throw, the default), `CallerRunsPolicy` (the submitting thread runs the task, a natural back-pressure), `DiscardPolicy` and `DiscardOldestPolicy` (silent loss: rarely what you want).

```java title="PoolBehaviour.java"
import java.util.concurrent.*;

public class PoolBehaviour {
    public static void main(String[] args) throws Exception {
        CountDownLatch release = new CountDownLatch(1);
        ThreadPoolExecutor pool = new ThreadPoolExecutor(
                1, 2, 30, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(2),                 // bounded queue
                new ThreadPoolExecutor.AbortPolicy());
        Runnable blocked = () -> { try { release.await(); } catch (InterruptedException e) { Thread.currentThread().interrupt(); } };

        for (int i = 1; i <= 5; i++) {
            try {
                pool.execute(blocked);
                System.out.printf("task %d accepted: threads=%d queued=%d%n", i, pool.getPoolSize(), pool.getQueue().size());
            } catch (RejectedExecutionException e) {
                System.out.printf("task %d REJECTED: threads=%d queued=%d%n", i, pool.getPoolSize(), pool.getQueue().size());
            }
        }
        release.countDown();
        pool.shutdown();
        System.out.println("terminated: " + pool.awaitTermination(5, TimeUnit.SECONDS));
        System.out.println("completed tasks: " + pool.getCompletedTaskCount());
    }
}
```

```text title="Output"
task 1 accepted: threads=1 queued=0
task 2 accepted: threads=1 queued=1
task 3 accepted: threads=1 queued=2
task 4 accepted: threads=2 queued=2
task 5 REJECTED: threads=2 queued=2
terminated: true
completed tasks: 4
```

Task 1 starts the core thread, tasks 2 and 3 fill the queue, task 4 finds the queue full and starts the second (maximum) thread, task 5 is rejected.

## Sizing

| Work | Starting point |
|---|---|
| CPU-bound | number of cores (`Runtime.getRuntime().availableProcessors()`), perhaps plus one |
| I/O-bound on platform threads | cores × (1 + wait time / compute time); 8 cores, 90 ms waiting per 10 ms computing gives 80 |
| I/O-bound, many concurrent blocking calls | virtual threads, with a `Semaphore` to limit pressure on the downstream |

Then measure. Little's law (concurrency = throughput × latency) tells you how many tasks are in flight. Use **separate pools** for work with different latency profiles (a bulkhead), so slow calls cannot starve fast ones, and **bounded queues** so overload is visible as rejections instead of hidden as memory growth.

## Getting results and failures

```java title="ExecutorResults.java"
import java.util.*;
import java.util.concurrent.*;

public class ExecutorResults {
    public static void main(String[] args) throws Exception {
        try (ExecutorService pool = Executors.newFixedThreadPool(4)) {   // ExecutorService is AutoCloseable since 19
            List<Callable<Long>> parts = new ArrayList<>();
            for (int p = 0; p < 4; p++) {
                long from = p * 250_000L + 1, to = (p + 1) * 250_000L;
                parts.add(() -> { long s = 0; for (long i = from; i <= to; i++) s += i; return s; });
            }
            long total = 0;
            for (Future<Long> f : pool.invokeAll(parts)) total += f.get();
            System.out.println("sum 1..1,000,000 = " + total);

            Future<Integer> failing = pool.submit(() -> Integer.parseInt("not a number"));
            try {
                failing.get();
            } catch (ExecutionException e) {
                System.out.println("task failed: " + e.getCause().getClass().getSimpleName());
            }
        } // close(): shutdown, then wait for tasks to finish
        System.out.println("pool closed");
    }
}
```

```text title="Output"
sum 1..1,000,000 = 500000500000
task failed: NumberFormatException
pool closed
```

- An exception in a task given to `submit` is **stored in the Future**; if nobody calls `get`, it is silently lost.
- With `execute`, the exception reaches the thread's uncaught exception handler (printed to standard error by default) and the worker thread is replaced.

## Shutting down

```java
pool.shutdown();                                   // stop accepting, finish queued tasks
if (!pool.awaitTermination(30, TimeUnit.SECONDS)) {
    pool.shutdownNow();                            // interrupt running tasks, return queued ones
}
```

Tasks must respond to **interruption** (check `Thread.interrupted()`, let `InterruptedException` propagate or restore the flag with `Thread.currentThread().interrupt()`), otherwise `shutdownNow` cannot stop them. Pools with non-daemon threads that are never shut down keep the JVM alive.

## Engineering scenario: the memory leak that was a queue

A service used `Executors.newFixedThreadPool(50)` for calls to a partner API. When the partner slowed from 100 ms to 5 s, throughput dropped fifty-fold while requests kept arriving; the unbounded queue grew to millions of tasks and the JVM ran out of heap. The fix: a `ThreadPoolExecutor` with a bounded queue sized from the latency budget, rejection mapped to a fast 503, a timeout on the partner call and a circuit breaker.

## Interview questions

??? question "When does ThreadPoolExecutor create threads beyond corePoolSize?"
    Only when the queue rejects the task (it is full). With an unbounded queue that never happens, so `maximumPoolSize` has no effect. **Follow-up:** "How would you make it grow before queuing?" Use a `SynchronousQueue` (no capacity, as `newCachedThreadPool` does) or a queue whose `offer` returns false while the pool can still grow.

??? question "What happens to an exception thrown inside a task?"
    With `submit`, it is captured and rethrown as an `ExecutionException` from `Future.get()`; if nobody calls `get`, it disappears. With `execute`, it goes to the uncaught exception handler and the worker is replaced.

??? question "How many threads for an I/O-heavy service?"
    Roughly cores × (1 + wait/compute) for platform threads, validated by load tests, or virtual threads with explicit limits (semaphores, connection pools) on the scarce downstream resources.

## Exercises

1. Change `PoolBehaviour` to use `CallerRunsPolicy`. Which thread runs task 5, and what does that do to the submitter?
2. Write a `ThreadFactory` that names threads `orders-worker-N` and sets an uncaught exception handler that logs.

## Summary

Executors decouple submission from execution. `ThreadPoolExecutor` runs core threads, then queues, then grows to the maximum only when the queue is full, then rejects. Size pools from the work type and measurements, keep queues bounded, read failures from futures, and shut pools down with interruption-aware tasks.
