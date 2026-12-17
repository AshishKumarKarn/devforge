---
level: Intermediate
priority: critical
objectives:
  - Draw the JVM from memory and explain each part's job
  - Separate what the specification requires from what HotSpot does
  - Follow one method call from class loading to compiled code
related: [core-java/11-jvm/class-loading.md, core-java/11-jvm/memory.md, core-java/11-jvm/execution-engine.md, core-java/11-jvm/troubleshooting.md, core-java/12-garbage-collection/index.md]
refs: [jvms2, jvms5, jvms6, java-cmd]
---
# JVM architecture

## Why you should care

At senior level, problems stop being about code that is wrong and start being about code that is right but slow, memory that grows, or pauses nobody can explain. Those answers live below the language. The goal here is a mental model accurate enough to turn a symptom into a *specific subsystem* and then a *specific tool*.

## The big picture

![JVM architecture: class loading subsystem, runtime data areas and execution engine](../../assets/diagrams/jvm-architecture.svg)

| Subsystem | Responsibility | Typical failure |
|---|---|---|
| Class loading | find, verify, link and initialize classes | `NoClassDefFoundError`, `LinkageError`, Metaspace growth |
| Runtime data areas | heap, stacks, metadata, code | `OutOfMemoryError`, `StackOverflowError` |
| Execution engine | interpret, profile, compile, deoptimize | slow warm-up, deoptimization storms |
| Memory manager | allocate and reclaim | long pauses, high GC CPU |
| Native interface | JNI and the FFM API | crashes, native leaks |
| Runtime services | threads, monitors, safepoints, JFR | long time-to-safepoint |

## Specification versus implementation

Interviewers like this distinction because many "facts" are HotSpot facts.

| The specification says | HotSpot does |
|---|---|
| There is a heap shared by all threads | Divides it into generations or regions, depending on the collector |
| There is a method area, logically part of the heap | Metaspace in native memory |
| Each thread has JVM stacks and may have native stacks | One native stack per platform thread serves both |
| GC is not required to follow any algorithm | Ships Serial, Parallel, G1, ZGC, Shenandoah (in most builds) and Epsilon |
| Nothing about JIT compilation | Interpreter plus C1 and C2 |

## One call, end to end

```mermaid
sequenceDiagram
    participant T as Thread
    participant CL as Class loading
    participant MS as Metaspace
    participant I as Interpreter
    participant H as Heap
    participant C as JIT
    T->>CL: first use of OrderService
    CL->>MS: parse, verify, build metadata and vtable
    CL->>H: create Class mirror, run static initializer
    T->>I: invoke place()
    I->>I: push frame, run bytecode, count and profile
    I->>H: allocate Order in the thread's TLAB
    Note over I,C: after thousands of calls
    I->>C: request compilation
    C->>MS: install machine code in the code cache
    T->>C: later calls jump straight to compiled code
```

(The code cache is a separate native area; it is drawn with Metaspace only to keep the picture small.)

## The threads you did not create

A hello-world program runs more than a dozen JVM threads: GC workers, C1 and C2 compiler threads, the VM thread that performs safepoint operations, the service thread, reference handler, signal dispatcher. In a container with a small CPU quota, they compete with your requests. Throttling under a CFS quota frequently shows up as "random" latency during GC or warm-up.

## Safepoints

Some operations need all application threads stopped at a place where the JVM knows the exact layout of every frame: many GC phases, some deoptimizations, class redefinition, thread dumps. Such a place is a **safepoint**. Compiled code polls at method returns and loop back-edges; blocked and native threads already count as safe.

The pause an application sees is **time to safepoint plus the operation itself**. One thread in a long, unpolled stretch delays everybody. HotSpot's loop strip mining keeps counted loops from doing that by default with G1 and the concurrent collectors. `-Xlog:safepoint` shows both parts.

## Interview questions

??? question "What is the difference between the JVM stack and the heap?"
    Stacks are per thread and hold frames: locals, operand stack, return information. They are freed automatically on return and need no synchronization. The heap is shared, holds objects and arrays, and is reclaimed by GC. Exhaustion gives `StackOverflowError` and `OutOfMemoryError` respectively. The JIT may keep non-escaping objects out of the heap completely.

??? question "Name all the memory a Java process uses besides -Xmx."
    Metaspace and compressed class space, code cache, thread stacks, GC structures such as card tables, remembered sets and mark bitmaps, direct byte buffers, JIT arenas, symbol and string tables, and memory allocated by native libraries. This is why a container limit equal to `-Xmx` leads to an OOM kill.

??? question "Is the JVM a process or a library?"
    Both views are valid. `java` is a small launcher that loads `libjvm` and creates a VM through the JNI Invocation API. Any native program can embed a JVM the same way.

## Exercises

1. Draw the architecture from memory, then compare with the diagram above.
2. Run `jcmd <pid> Thread.print` on an idle application and explain every thread.

## Summary

Classes are loaded into metadata, objects into the heap, frames onto stacks. Bytecode is interpreted, profiled and compiled. Safepoints coordinate the whole. Keep "specified" and "HotSpot does" apart.
