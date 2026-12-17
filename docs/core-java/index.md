# Core Java Masterclass

Seventeen chapters that take you from how a `.java` file becomes machine code to why a racy read can legally return a stale value. Fundamentals are covered quickly and precisely; the JVM, garbage collection, the memory model and collections internals get the space they deserve.

Version facts were checked against [OpenJDK release pages](https://openjdk.org/projects/jdk/) in December 2026. The latest generally available release is **JDK 27** (15 September 2026) and the latest long-term support release is **JDK 25** (16 September 2025).

| Chapters | Theme | Interview priority |
|---|---|---|
| 01 to 06 | Language foundations: types, OOP, strings, exceptions, generics | Medium. Contracts and dispatch rules are common warm-ups |
| 07 | [Collections and internals](07-collections/index.md) | **Critical** |
| 08 to 10 | Streams, version evolution, modern Java | High |
| 11 | [JVM architecture](11-jvm/index.md) | **Critical** |
| 12 | [Garbage collection](12-garbage-collection/index.md) | **Critical** |
| 13 | [Java Memory Model](13-java-memory-model/index.md) | **Critical** |
| 14 | [Concurrency in practice](17-concurrency/index.md): executors, locks, atomics, `CompletableFuture`, concurrency bugs | **Critical** |
| 15 to 17 | Interview preparation, revision sheets, exercises | Use these last |

## How to use this course

```mermaid
flowchart LR
    A["01-06 Language"] --> B["07 Collections"]
    B --> C["08-10 Functional and modern Java"]
    A --> D["11 JVM"]
    D --> E["12 Garbage collection"]
    D --> F["13 Memory model"]
    B --> F
    F --> H["14 Concurrency in practice"]
    C --> G["15-17 Interview, revision, exercises"]
    E --> G
    H --> G
```

With ten years of Java behind you, start at chapter 11, go through 12 and 13, then return to 07. Skim 01 to 06 by attempting the interview questions first and reading only where your answer was thin.

!!! note "About the code"
    Every block with a file name is a complete program that was compiled, and where an output block follows it, executed and compared. Unnamed blocks are fragments that were checked for syntax only. `tools/SnippetCheck.java` repeats the check in CI.
