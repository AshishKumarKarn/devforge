---
level: Senior
objectives:
  - Answer the twenty most common Core Java questions crisply
  - Turn each answer into a follow-up you can lead
related: [core-java/14-interview-preparation/index.md, core-java/14-interview-preparation/jvm-gc-jmm.md, core-java/14-interview-preparation/scenarios.md]
refs: [api-hashmap, gctuning, jls17, vt-guide]
---
# Core Java interview checklist

Answer each question aloud in under a minute, then check against the short answer. The *lead* is the follow-up you can steer towards to show depth.

| # | Question | Short answer | Lead |
|---|---|---|---|
| 1 | How does HashMap work? | spread hash, power-of-two table, chaining, treeify at 8 with table ≥ 64, resize at 0.75 | mutable keys, ConcurrentHashMap bins |
| 2 | equals and hashCode? | equal objects, equal hashes; both from the same fields | records, `compareTo` consistency |
| 3 | Why is String immutable? | security, pooling, hash caching, thread safety | compact strings |
| 4 | Checked vs unchecked exceptions? | checked must be declared, for recoverable conditions; unchecked for bugs | exception translation at boundaries |
| 5 | `final`, `finally`, `finalize`? | modifier; block that always runs; deprecated finalisation (JEP 421) | `Cleaner`, try-with-resources |
| 6 | ArrayList vs LinkedList? | ArrayList nearly always; LinkedList loses on cache locality | `ArrayDeque` for queues |
| 7 | Comparable vs Comparator? | natural order inside the class vs external strategies | `Comparator.comparing(...).thenComparing` |
| 8 | What is a functional interface? | exactly one abstract method; target of lambdas | `@FunctionalInterface`, default methods |
| 9 | Stream laziness? | nothing runs until a terminal op; elements flow one by one | short-circuiting, stateful ops |
| 10 | volatile? | visibility and ordering for one variable, not atomic compound ops | DCL, `AtomicLong` |
| 11 | synchronized vs ReentrantLock? | built-in monitor vs explicit lock with tryLock, fairness, conditions | virtual threads since JDK 24 |
| 12 | What are virtual threads? | cheap JVM-scheduled threads for blocking I/O | pinning, limiting downstream concurrency |
| 13 | Deadlock: cause and prevention? | circular wait; lock ordering, timeouts | thread dump analysis |
| 14 | ExecutorService sizing? | CPU-bound ≈ cores, I/O-bound by Little's law | bounded queues, rejection policy |
| 15 | JVM memory areas? | heap, Metaspace, stacks, code cache, direct memory | container RSS vs heap |
| 16 | How does GC work? | reachability from roots; generational | G1 vs ZGC |
| 17 | Memory leak in Java? | unintentionally reachable objects | heap dump, dominator tree |
| 18 | Class loading? | parent-first delegation; load, link, initialise | holder idiom, classloader leaks |
| 19 | Records? | immutable data carriers with generated members | compact constructors, shallow immutability |
| 20 | Sealed classes and pattern matching? | closed hierarchies; exhaustive `switch` without default | data-oriented programming |

## Three answers worth rehearsing in full

??? question "Your service's p99 latency doubled after a deploy. How do you investigate as a Java expert?"
    Check what changed (code, JDK, flags, dependencies). Compare GC logs before and after: pause time, frequency, allocation rate. Profile with JFR (allocation and CPU) and async-profiler. Look at thread dumps for contention. Check JIT warm-up and deoptimisation if it is worse just after start. Then fix the cause, not the GC flags.

??? question "Design a thread-safe cache."
    `ConcurrentHashMap` with `computeIfAbsent` for single-flight loading per key, bounded size and expiry (or Caffeine, which adds W-TinyLFU eviction), values immutable, metrics for hit ratio. Avoid long computations inside `compute` because they block the bin.

??? question "When would you not use virtual threads?"
    CPU-bound work (no benefit), code relying on `ThreadLocal` caches of expensive objects (one per virtual thread), long native calls that pin the carrier, and when the real bottleneck is a downstream limit that needs a semaphore anyway.
