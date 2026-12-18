---
level: Senior
priority: critical
objectives:
  - Recall advanced Java concurrency mechanisms quickly
  - Avoid the classic traps in interview answers
related: [java-concurrency/index.md, java-concurrency/09-concurrency-interview-questions.md, quick-revision/core-java/jmm.md]
refs: [api-concurrent]
---
# Java Concurrency in ten minutes

## ConcurrentHashMap

- Reads lock-free (volatile). Empty bin: **CAS**. Otherwise **lock the bin head**. Treeify at 8 (table ≥ 64), back at 6.
- Resize: cooperative, `ForwardingNode`s. `size()`: base + `CounterCell`s (estimate under load).
- No nulls. Weakly consistent iterators. Atomic: `computeIfAbsent`, `merge`, `compute`, `putIfAbsent`, `replace(k, old, new)`.
- `compute*` functions run **under the bin lock**: short, non-blocking, no recursive updates.

## Queues and collections

ArrayBlockingQueue (one lock, bounded) · LinkedBlockingQueue (two locks, **give a capacity**) · SynchronousQueue (hand-off) · LinkedTransferQueue · PriorityBlockingQueue · DelayQueue · ConcurrentLinkedQueue (Michael-Scott, lock-free) · CopyOnWriteArrayList (read-mostly) · ConcurrentSkipListMap (sorted).

## Fork/join

Per-worker deques: own work **LIFO**, steal **FIFO** (oldest, biggest). Fork one half, compute the other, join. Threshold ≈ thousands of operations per leaf. Common pool = parallel streams + default `*Async`: **no blocking**; `ManagedBlocker` if you must.

## Lock-free

Lock-free = system progresses; wait-free = every thread in bounded steps. Treiber stack (CAS top), Michael-Scott queue (CAS next and tail, **helping**). ABA: stale CAS succeeds; fresh nodes avoid it in Java; `AtomicStampedReference` fixes reuse. Backoff under contention. Prefer JDK/JCTools.

## Design patterns

Immutability · confinement · **single writer** · volatile snapshot (copy-on-write) · **partition by key** (keyed executor) · **single flight** (cache the future) · bounded pipelines (backpressure) · batching (size **or** time).

## Structured concurrency and scoped values

`StructuredTaskScope.open()` → `fork` → `join` → results; first failure cancels the rest; `ExecutionException` in JDK 27. Joiners: default, `allSuccessfulOrThrow`, `anySuccessfulOrThrow`, `awaitAllSuccessfulOrThrow`, `allUntil`, custom; timeouts via `open(joiner, cf -> cf.withTimeout(...))`. **Preview through JDK 27, final in JDK 28.** `ScopedValue` final in **JDK 25**: `where(K, v).run/call`, immutable, bounded, inherited by scope subtasks only.

## Reactive streams

`Flow.Publisher / Subscriber / Subscription / Processor`. `request(n)` = demand; at most n `onNext`; serial signals; terminal once. Strategies: slow source, buffer, drop, latest, sample, error. Hot vs cold. Virtual threads for request/response; reactive for streams.

## Testing

Force interleavings (hook + `CyclicBarrier`) · stress tests (start gate, invariants, timeouts, many cores) · **jcstress** (declared outcomes) · **JMH** (warm-up, forks, `Blackhole`, `@Threads`) · thread dumps, JFR `JavaMonitorEnter`/`ThreadPark`/`VirtualThreadPinned`, async-profiler `-e lock`.

## Performance

Amdahl `1/((1−p)+p/N)`, limit `1/(1−p)`. USL `N/(1+α(N−1)+βN(N−1))`, peak `√((1−α)/β)`. Lock held h → max 1/h per second. Remedies: shorter, split, striped locks; `LongAdder`; avoid false sharing; single writer; batching.

## Rapid-fire questions

??? question "Two threads computeIfAbsent the same key: how many loads?"
    One: the function runs once under the bin lock.

??? question "Blocking HTTP inside parallelStream: problem?"
    Starves the shared common pool.

??? question "Treiber stack pop?"
    Read top; null if empty; CAS top to top.next; retry on failure.

??? question "First subtask fails in a default StructuredTaskScope?"
    Others interrupted, join throws.

??? question "16 to 64 threads made it slower: why?"
    Contention and coherence (USL β).

Full course: [Java Concurrency](../../java-concurrency/index.md).
