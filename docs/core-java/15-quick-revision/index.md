---
level: Senior
priority: critical
objectives:
  - Refresh the entire course in about twenty minutes
  - Use the tables as a checklist the evening before an interview
related: [quick-revision/core-java/jvm.md, quick-revision/core-java/gc.md, quick-revision/core-java/jmm.md, quick-revision/core-java/collections.md]
refs: [jdk27, gctuning, jls17]
---
# Course summary sheets

This page condenses the course, chapter by chapter. For standalone refreshers with traps and questions, see the [Quick Revision Academy](../../quick-revision/index.md).

## Language in twelve lines

1. Everything is passed by value, including references.
2. Arithmetic on small types happens in `int`. Overflow is silent.
3. `==` on wrappers compares references outside -128 to 127.
4. Overloads are chosen at compile time (widening, boxing, varargs). Overrides at run time.
5. Fields and static methods are not polymorphic.
6. Never call overridable methods in constructors.
7. Equal objects need equal hash codes. Keys must not change.
8. Immutable: final class, final fields, copy in and out, no escaping `this`.
9. `finally` runs after the return value is computed.
10. Try-with-resources closes in reverse order and keeps suppressed exceptions.
11. Generics are erased. Producer extends, consumer super.
12. Lambdas copy effectively final locals and share the enclosing `this`.

## Collections

| Need | Class | Key fact |
|---|---|---|
| List | `ArrayList` | grows 1.5 times; amortized O(1) |
| Stack, queue | `ArrayDeque` | circular array, no nulls |
| Map | `HashMap` | load 0.75; tree from more than 8 nodes with 64 slots |
| Order by insertion or access | `LinkedHashMap` | LRU with `removeEldestEntry` |
| Sorted, ranges | `TreeMap` | red-black, O(log n) |
| Next best element | `PriorityQueue` | heap, iteration unsorted |
| Concurrent map | `ConcurrentHashMap` | CAS on empty bucket, lock per bucket, no nulls |
| Read-mostly list | `CopyOnWriteArrayList` | snapshot iteration |

## JVM

| Area | Scope | Error |
|---|---|---|
| Heap | shared | `Java heap space` |
| Stack | thread | `StackOverflowError` |
| Metaspace | shared, native | `Metaspace` |
| Code cache | shared, native | compiler disabled |

Load → verify → prepare → resolve → initialize. Interpreter → C1 with profile (200) → C2 (5000). Header 12 bytes, 8 with compact headers (default in 27).

## GC

| Collector | One sentence |
|---|---|
| Serial | one thread, tiny heaps |
| Parallel | maximum throughput, long full pauses |
| G1 | regions with a pause goal; default everywhere since 27 |
| ZGC | concurrent relocation through load barriers, pauses below 1 ms |
| Shenandoah | like ZGC in aim, keeps compressed references |

```mermaid
flowchart LR
    E["Eden"] -->|"survives"| S["Survivor, age up to 15"] -->|"old enough or overflow"| O["Old"]
    O -->|"over IHOP"| M["concurrent mark"] --> X["mixed pauses"]
    O -->|"no space"| F["full GC: incident"]
```

## JMM

- Data race: conflicting accesses without happens-before.
- HB edges: program order, unlock to lock, volatile write to read, `start`, `join`, class initialization, concurrent collections, transitivity.
- `volatile`: visibility and order, **not** compound atomicity.
- `final`: safe even through racy publication if `this` did not escape.
- Double-checked locking: `volatile` plus second check plus local variable.

## Versions

| 5 | 7 | 8 | 9 | 11 | 17 | 21 | 25 | 27 |
|---|---|---|---|---|---|---|---|---|
| generics, j.u.c, JMM | TWR, indy | lambdas, streams | modules, G1 | HTTP client | sealed | virtual threads, patterns | scoped values, flexible constructors | G1 everywhere, compact headers |

Records 16, text blocks 15, switch expressions 14, gatherers 24, no monitor pinning 24. **Still preview in 27**: structured concurrency, lazy constants, primitive patterns.

## Last hour

1. Explain `HashMap.put` aloud in 90 seconds.
2. Draw the JVM.
3. Follow an object from Eden to old.
4. Prove the volatile hand-off with three HB rules.
5. Tell one production story: symptom, evidence, cause, prevention.

## Summary

If you can do those five without notes, you are prepared. Sleep is worth more than another chapter.
