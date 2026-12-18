---
level: Senior
priority: critical
summary: How ForkJoinPool works, per-worker deques with LIFO own work and FIFO stealing, writing RecursiveTask divide and conquer with a sensible threshold, the common pool and its users, blocking inside fork/join with ManagedBlocker, and when parallel streams help or hurt, with a runnable demo.
objectives:
  - Explain work stealing and why it balances load without a shared queue
  - Write correct and efficient divide-and-conquer tasks
  - Decide when parallel streams and the common pool are appropriate
related: [core-java/08-functional-programming/index.md, core-java/17-concurrency/completablefuture.md, java-concurrency/08-performance-and-scalability.md]
refs: [api-forkjoinpool, fj-paper]
---
# Fork/join and work stealing

## The problem with one shared queue

A `ThreadPoolExecutor` has one queue that every worker takes from. For many **tiny** tasks that spawn more tasks (divide and conquer, recursive graph work), that queue becomes a contention point, and tasks waiting for subtasks block their threads.

## Work stealing

`ForkJoinPool` gives each worker its **own double-ended queue**:

- a worker **pushes** tasks it forks onto its own deque and **pops** from the same end (LIFO): it works on the most recent, smallest, cache-warm task;
- an idle worker **steals** from the **other** end (FIFO) of another worker's deque: it takes the oldest, usually **largest** task, so one steal gives it a lot of work;
- the two ends rarely collide, so most operations need no lock.

```mermaid
flowchart LR
    subgraph W1["worker 1 deque"]
      direction LR
      A["sum 0..1M (oldest)"] --- B["sum 0..500k"] --- C["sum 0..250k (newest)"]
    end
    W1 -->|"owner pops newest (LIFO)"| O["worker 1 continues with 0..250k"]
    W1 -->|"thief takes oldest (FIFO)"| T["idle worker 2 steals the big task"]
```

When a task calls `join()` on a subtask that is not done, the worker does not just block: it runs other tasks (often the one it is waiting for), so the pool keeps making progress with a fixed number of threads.

## Divide and conquer with RecursiveTask

```java title="ForkJoinSum.java"
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.LongAdder;
import java.util.stream.LongStream;

public class ForkJoinSum {
    static final int THRESHOLD = 10_000;
    static final LongAdder leaves = new LongAdder();

    static final class SumTask extends RecursiveTask<Long> {
        final long[] data; final int lo, hi;
        SumTask(long[] data, int lo, int hi) { this.data = data; this.lo = lo; this.hi = hi; }

        @Override protected Long compute() {
            if (hi - lo <= THRESHOLD) {                         // small enough: do it sequentially
                leaves.increment();
                long sum = 0;
                for (int i = lo; i < hi; i++) sum += data[i];
                return sum;
            }
            int mid = (lo + hi) >>> 1;
            SumTask left = new SumTask(data, lo, mid);
            left.fork();                                        // push left half onto this worker's deque
            long right = new SumTask(data, mid, hi).compute();  // work on the right half ourselves
            return right + left.join();                         // join: maybe it was stolen, maybe we run it now
        }
    }

    public static void main(String[] args) {
        int n = 1_000_000;
        long[] data = LongStream.range(0, n).toArray();

        long forkJoin = ForkJoinPool.commonPool().invoke(new SumTask(data, 0, n));
        long stream = Arrays.stream(data).parallel().sum();
        long formula = (long) n * (n - 1) / 2;
        System.out.println("fork/join sum   = " + forkJoin);
        System.out.println("parallel stream = " + stream);
        System.out.println("n(n-1)/2        = " + formula);
        System.out.println("leaf tasks      = " + leaves.sum() + " (1,000,000 halved 7 times: about 7,800 elements each)");

        // A model of one worker's deque: own work is LIFO, stealing is FIFO
        Deque<String> deque = new ArrayDeque<>();
        for (String task : List.of("sum 0..1M", "sum 0..500k", "sum 0..250k")) deque.addLast(task);
        System.out.println("\nworker 1 pushed: " + deque);
        System.out.println("worker 1 pops (newest): " + deque.pollLast());
        System.out.println("worker 2 steals (oldest): " + deque.pollFirst());
        System.out.println("left on worker 1's deque: " + deque);
    }
}
```

```text title="Output"
fork/join sum   = 499999500000
parallel stream = 499999500000
n(n-1)/2        = 499999500000
leaf tasks      = 128 (1,000,000 halved 7 times: about 7,800 elements each)

worker 1 pushed: [sum 0..1M, sum 0..500k, sum 0..250k]
worker 1 pops (newest): sum 0..250k
worker 2 steals (oldest): sum 0..1M
left on worker 1's deque: [sum 0..500k]
```

Guidelines for tasks:

- **Threshold**: each leaf should do enough work to outweigh task overhead. Doug Lea's guideline is roughly 100 to 10,000 basic computational steps per task; measure.
- `fork()` one half and `compute()` the other directly; do not fork both and join both from the same thread in the wrong order (`a.fork(); b.fork(); a.join(); b.join()` loses the cheap LIFO path). `invokeAll(a, b)` is a safe shorthand.
- Tasks should be **pure** or write to disjoint ranges: no shared mutable state, no locks.
- `RecursiveAction` returns nothing; `CountedCompleter` suits irregular task graphs without blocking joins (parallel streams use it internally).

## The common pool

`ForkJoinPool.commonPool()` is shared by the whole JVM: **parallel streams**, `CompletableFuture.*Async` methods without an executor, and `Arrays.parallelSort`. Its parallelism defaults to the number of available processors minus one (the calling thread also works).

Consequences:

- One library that does **blocking I/O** in a parallel stream or default-async `CompletableFuture` can starve every other user of the common pool.
- In containers, "available processors" comes from the CPU limit; with a limit of 1 the common pool's parallelism is 1.
- Use your **own executor** for I/O-bound async work, and keep the common pool for CPU-bound, non-blocking computation.

If fork/join tasks must block, implement `ForkJoinPool.ManagedBlocker`: the pool may add a compensating thread while one is blocked.

Note: the scheduler for **virtual threads** is also a `ForkJoinPool` (in FIFO mode), separate from the common pool.

## Parallel streams: when they help

| Helps | Hurts |
|---|---|
| large data (roughly 10,000+ elements, or expensive per-element work) | small collections: overhead dominates |
| splittable sources: arrays, `ArrayList`, `IntStream.range` | `LinkedList`, `Stream.iterate`, I/O-backed iterators |
| stateless, independent operations | shared mutable state, locks, `synchronized` collections in lambdas |
| unordered or cheap-to-order operations (`findAny`, `unordered()`) | `forEachOrdered`, `limit` and `sorted` on ordered streams |
| primitive streams (`mapToLong`) | boxing heavy pipelines |
| CPU-bound work | blocking I/O (starves the common pool) |

Measure with JMH (see [testing](07-testing-concurrent-code.md)) before turning on `.parallel()` in a server: a request thread that fans out over all cores competes with every other request.

## Engineering scenario

A reporting endpoint used `orders.parallelStream().map(o -> fxClient.convert(o))` to speed up currency conversion. Under load, unrelated `CompletableFuture.supplyAsync` work across the service slowed to a crawl: the HTTP calls blocked the common pool's few workers. The team moved the conversion to a bounded executor of virtual threads with a concurrency limit for the FX service, and kept parallel streams only for in-memory aggregation.

## Common mistakes

- Blocking I/O in parallel streams or default-executor `CompletableFuture`s.
- Thresholds so small that task overhead dominates.
- Forking both halves and joining in an order that blocks.
- Shared mutable accumulators in parallel lambdas instead of reductions or collectors.
- Assuming `.parallel()` is faster without measuring.

## Interview questions

??? question "What is work stealing?"
    Each worker has its own deque; it pushes and pops its own tasks at one end (LIFO), and idle workers steal from the other end (FIFO) of busy workers' deques, taking the oldest, largest tasks. Load balances without a central queue.

??? question "Why is blocking I/O in a parallel stream dangerous?"
    Parallel streams run on the shared common pool, which has about one thread per core. Blocking those threads stalls every parallel stream and default-async `CompletableFuture` in the JVM.

??? question "How do you choose the threshold for a RecursiveTask?"
    Large enough that each leaf's sequential work dwarfs task overhead (on the order of thousands of simple operations), small enough to create several times more tasks than workers for balancing. Then measure.

## Exercises

1. Change `THRESHOLD` to 100 and to 500,000 in `ForkJoinSum`. How many leaf tasks are created in each case, and what would you expect for speed?
2. Write a `RecursiveAction` that increments every element of an array in place. Why is it safe without locks?

## Summary

ForkJoinPool balances divide-and-conquer work by giving each worker a deque and letting idle workers steal the oldest tasks. Fork one half and compute the other, use a threshold that amortises overhead, and keep tasks pure. The common pool is shared by parallel streams and default async operations: keep blocking work off it. Parallel streams help for large, splittable, CPU-bound work and hurt elsewhere.
