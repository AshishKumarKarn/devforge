---
level: Staff
priority: critical
objectives:
  - State the happens-before rules from memory
  - Choose between volatile, locks, atomics and immutability
  - Recognise unsafe publication and double-checked locking errors
related: [core-java/13-java-memory-model/index.md, core-java/13-java-memory-model/happens-before.md, core-java/13-java-memory-model/safe-publication.md, core-java/13-java-memory-model/barriers.md]
refs: [jls17, jsr133faq, dcl, api-varhandle, shipilev-jmm]
---
# Java Memory Model in twelve minutes

## In one minute

- Without synchronisation, a thread may **never** see another thread's write, or see writes in a different order. Compilers and CPUs reorder.
- The JMM defines **happens-before**: if A happens-before B, B sees A's effects.
- Programs without data races behave as if sequentially consistent (**DRF-SC**).
- Three problems: **visibility**, **ordering**, **atomicity**. `volatile` solves the first two for a single variable, not compound atomicity.

## Happens-before rules

| Rule | A happens-before B when |
|---|---|
| Program order | A precedes B in the same thread |
| Monitor | unlock of M precedes a later lock of M |
| Volatile | write of v precedes a later read of v that sees it |
| Thread start | `t.start()` precedes everything in t |
| Thread join | everything in t precedes `t.join()` returning |
| Final fields | constructor end precedes reads through a properly published reference |
| Transitivity | A hb B and B hb C ⇒ A hb C |
| `java.util.concurrent` | e.g. putting into a concurrent collection precedes taking it out |

```mermaid
sequenceDiagram
    participant W as Writer
    participant R as Reader
    W->>W: data = 42
    W->>W: ready = true (volatile write)
    R->>R: reads ready == true (volatile read)
    R->>R: reads data, guaranteed 42
```

## Tools

| Need | Use |
|---|---|
| Flag, published once | `volatile` |
| Counter | `AtomicLong`, `LongAdder` under contention |
| Compound invariant over several fields | `synchronized` or `Lock` |
| Shared configuration | immutable object behind a `volatile` or `final` reference |
| Fine-grained memory ordering | `VarHandle` acquire/release, opaque |

## Traps

- `count++` on a `volatile` is read-modify-write: lost updates.
- **Double-checked locking** needs the field to be `volatile`; otherwise a thread may see a reference to a partially constructed object.
- Unsafe publication: assigning `this` to a static field in the constructor, or publishing a mutable object through a plain field.
- `long` and `double` plain writes may be split (non-atomic) on some platforms; `volatile` makes them atomic.
- A busy loop on a plain boolean may never terminate: the JIT may hoist the read.

## Rapid-fire questions

??? question "Is `volatile` enough for a singleton?"
    With double-checked locking, yes: the volatile write publishes the fully constructed object. Simpler: an enum or the holder class idiom.

??? question "Why are immutable objects thread-safe?"
    Final fields are guaranteed visible after construction if `this` does not escape, and no state changes afterwards, so there is nothing to race on.

??? question "What does `synchronized` give besides mutual exclusion?"
    Visibility and ordering: everything before the unlock is visible to the next thread that locks the same monitor.

??? question "Do virtual threads change the JMM?"
    No. They are threads; the same happens-before rules apply.

## Say it in an interview

"The JMM promises sequential consistency only for data-race-free programs, and defines races via happens-before: program order, monitor unlock-lock, volatile write-read, start and join, final fields, plus transitivity. I use volatile for flags and publication, atomics for counters, locks for multi-field invariants, and immutability wherever I can."
