---
level: Senior
priority: critical
summary: Advanced Java concurrency beyond the Core Java chapter, concurrent collection internals, fork/join and work stealing, lock-free data structures, concurrency design patterns, structured concurrency and scoped values, reactive streams, testing with jcstress and JMH, and performance and scalability.
objectives:
  - Go beyond using java.util.concurrent to understanding how it works
  - Design, test and tune concurrent code with evidence
related: [core-java/17-concurrency/index.md, core-java/13-java-memory-model/index.md, core-java/10-modern-java/virtual-threads.md]
refs: [api-concurrent, jls17, jcstress]
---
# Java Concurrency

The [Core Java concurrency chapter](../core-java/17-concurrency/index.md) covers the essentials: executors and `ThreadPoolExecutor`, locks and synchronizers, atomics, `CompletableFuture` and the classic bugs. The [memory model](../core-java/13-java-memory-model/index.md) and [virtual threads](../core-java/10-modern-java/virtual-threads.md) lessons explain visibility and the new thread model.

This course goes deeper, for engineers who build or review concurrent infrastructure and for senior interviews that go past "use a `ConcurrentHashMap`". Every lesson has a runnable program with deterministic output: where a real race would be timing-dependent, the program **forces** the interleaving so the effect is visible every time.

```mermaid
flowchart TD
    C["01 concurrent collections internals"] --> F["02 fork/join and work stealing"]
    F --> L["03 lock-free data structures"]
    L --> P["04 concurrency design patterns"]
    P --> S["05 structured concurrency and scoped values"]
    S --> R["06 reactive streams and backpressure"]
    R --> T["07 testing concurrent code"]
    T --> PF["08 performance and scalability"]
    PF --> Q["09 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **Interview soon** | [Interview questions](09-concurrency-interview-questions.md) → [Collections internals](01-concurrent-collections-internals.md) → [Design patterns](04-concurrency-design-patterns.md) |
| **Building infrastructure** | 01 → 03 → 04 → 07 → 08 |
| **Modern Java (21 to 28)** | [Structured concurrency and scoped values](05-structured-concurrency-and-scoped-values.md) → [Reactive streams](06-reactive-streams-and-backpressure.md) |
| **Day before the interview** | [Java Concurrency revision sheet](../quick-revision/java-concurrency/java-concurrency.md) |

Prerequisites: the Core Java concurrency chapter and the happens-before rules. If `volatile`, CAS and `ReentrantLock` are unfamiliar, start there.

## Topic map

<!-- topic-map -->
