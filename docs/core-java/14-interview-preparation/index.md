---
level: Senior
priority: critical
objectives:
  - Answer language and collections questions at senior depth
  - Structure an answer so that follow-ups work in your favour
related: [core-java/14-interview-preparation/jvm-gc-jmm.md, core-java/14-interview-preparation/output-puzzles.md, core-java/14-interview-preparation/scenarios.md]
refs: [jls, devjava, api-hashmap]
---
# Core Java questions

## How senior answers differ

A mid-level answer states a fact. A senior answer gives the **fact, the mechanism, the consequence and a limit**, in under a minute, then stops.

> *"HashMap is O(1)"* versus *"Expected O(1), because the hash selects a bucket and the load factor keeps buckets short. With many collisions, buckets become red-black trees, so the worst case is O(log n) for comparable keys. It depends on immutable keys and a consistent hashCode. For concurrent use I'd take ConcurrentHashMap."*

If you do not know: say so, then reason aloud from what you do know. Interviewers at this level test how you think at the edge of your knowledge.

## Language and OOP

??? question "Why is Java not purely object-oriented, and does that matter?"
    Primitives are not objects. That gives cheap arithmetic and dense arrays, at the cost of boxing at generic boundaries. Project Valhalla aims to reduce the gap: "codes like a class, works like an int". In practice it matters in hot loops and large collections.

??? question "Why does Java have both abstract classes and interfaces with default methods?"
    Interfaces describe capabilities and permit multiple inheritance of behaviour. Abstract classes share *state* and construction. Default methods were added for API evolution. My default is an interface, with a skeletal class if there is real shared state.

    **Follow-up: two interfaces supply the same default method?** The class must override; it can select one with `A.super.m()`.

??? question "What does `final` mean in its four positions, and what does it guarantee between threads?"
    Variable: assigned once. Method: not overridable. Class: not extendable. Field: assigned once **and** safely visible after construction, even through racy publication, if `this` did not escape. It does not make the referenced object immutable.

??? question "Design a class that is safe to use as a map key."
    Final class or record, final fields, deep copies of mutable inputs, `equals` and `hashCode` from all significant fields, no arrays as record components, and cached hash if computing it is expensive. If keys must be ordered, `compareTo` should be consistent with equals.

??? question "When would you choose composition over inheritance? Give a case where inheritance was right."
    Composition by default, because inheritance couples to undocumented self-use in the parent, as in the counting `HashSet`. Inheritance was right for framework extension points designed for it, such as `AbstractList` or `OncePerRequestFilter`, where the template and its hooks are documented.

??? question "What is the difference between static and dynamic binding? Where does it surprise people?"
    Overloads, fields, static and private methods are bound from static types at compile time. Only instance method overrides are selected at run time. The surprise is overloaded `equals(MyType)` that a `HashSet` never calls, or a field read through a parent reference.

## Strings, exceptions, generics

??? question "Why is String immutable, final, and why is its hash cached?"
    Immutability enables pooling, safe sharing between threads, secure validation and the cached hash. Final prevents a mutable subclass from breaking these assumptions.

??? question "Is string concatenation still slow?"
    Within an expression it is efficient: one `invokedynamic` call site allocating the exact size. In a loop it is quadratic, because each iteration copies the accumulated text.

??? question "How do you decide between checked and unchecked exceptions in an API?"
    Checked if the direct caller can plausibly recover and should be forced to think about it. Otherwise unchecked. For business outcomes I prefer a sealed result. I translate at layer boundaries and keep the cause.

??? question "Explain PECS without the acronym."
    If a parameter gives me values, I need to know an upper bound to use them, so `? extends T`. If it receives values from me, it must accept at least my type, so `? super T`. If both, exact type.

??? question "How does Jackson know that it must create List<User> when generics are erased?"
    `new TypeReference<List<User>>() {}` is an anonymous subclass, and the class file records its generic superclass. Reflection reads that. Instances are erased, declarations are not.

## Collections

??? question "ArrayList versus LinkedList, beyond big-O?"
    `ArrayList` is contiguous: cache-friendly, 4 bytes per reference. `LinkedList` needs 24 bytes per node and a likely cache miss per step. Even insertion in the middle is usually faster in `ArrayList` because `arraycopy` beats walking. For queues I use `ArrayDeque`.

??? question "How does HashMap resize, and why is capacity a power of two?"
    At 75% load it doubles. With a power of two, the index is `hash & (n-1)`, and after doubling one additional bit decides whether an entry stays or moves by the old capacity. No hash recomputation and no reordering within a bucket.

??? question "How does ConcurrentHashMap achieve concurrency in Java 8+?"
    Volatile reads without locks; CAS into empty buckets; `synchronized` on the first node otherwise; resizing with help from several threads through forwarding nodes; striped counters for size. Compound actions via `merge` and `compute`.

??? question "Your TreeSet loses elements. Why?"
    The comparator returns 0 for elements that are not equal, for instance comparing employees by salary alone. Add a unique tie-breaker. `TreeSet` ignores `equals`.

??? question "How would you implement an LRU cache? Thread-safe?"
    `LinkedHashMap` with access order and `removeEldestEntry`, or a hash map plus a doubly linked list. For threads: in access order even `get` mutates, so a read lock is insufficient; use a mutex, or Caffeine, which buffers accesses and applies them in batches.

## Streams and modern Java

??? question "What makes streams lazy, and why does it matter?"
    Intermediate operations only build a pipeline. The terminal operation pulls elements through fused sinks, so one pass and short-circuiting are possible, and infinite sources work.

??? question "When is parallelStream a mistake?"
    With blocking I/O, small data, sources that split poorly, shared mutable state, or on a busy server. It shares the common pool with the whole JVM.

??? question "Records, sealed types, patterns: what do they solve together?"
    Data-oriented modelling with checked completeness: closed alternatives, transparent data, and a `switch` that fails to compile when a case is missing. They replace most visitors.

??? question "What would you watch when moving a service to virtual threads?"
    Implicit limits disappear: protect databases and downstream services with semaphores. Check `ThreadLocal` caches. On 21 check pinning in `synchronized`; from 24 that is resolved. CPU-bound work gains nothing.

## Coding exercises to practise aloud

1. Thread-safe bounded blocking queue with `ReentrantLock` and two conditions.
2. LRU cache in O(1) without `LinkedHashMap`.
3. Rate limiter (token bucket) with an injected clock.
4. Custom collector that computes mean and variance in one pass, with a correct combiner.
5. In-memory event bus with typed subscriptions.

Solutions for the first three are in [Practical exercises](../16-exercises/index.md).

## Summary

Fact, mechanism, consequence, limit. Know one production story for each major topic. Prefer a precise small claim to an impressive vague one.
