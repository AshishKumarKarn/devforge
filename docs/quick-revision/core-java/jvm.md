---
level: Senior
priority: critical
objectives:
  - Draw the JVM's runtime areas and say what lives where
  - Explain class loading, linking and initialisation order
  - Describe tiered compilation and its common optimisations
related: [core-java/11-jvm/index.md, core-java/11-jvm/memory.md, core-java/11-jvm/class-loading.md, core-java/11-jvm/execution-engine.md, core-java/11-jvm/troubleshooting.md]
refs: [jvms2, jvms5, java-cmd, jcmd, troubleshoot]
---
# JVM in twelve minutes

## The picture

![JVM architecture: class loaders, runtime data areas, execution engine](../../assets/diagrams/jvm-architecture.svg)

## Runtime areas

| Area | Per | Holds | Error when full |
|---|---|---|---|
| Heap | JVM | objects, arrays | `OutOfMemoryError: Java heap space` |
| Metaspace (native) | JVM | class metadata | `OutOfMemoryError: Metaspace` |
| Code cache | JVM | JIT-compiled code | JIT stops compiling (warning) |
| Java stack | thread | frames: locals, operand stack | `StackOverflowError` |
| PC register | thread | current instruction | |
| Native stack | thread | native frames | |
| Direct memory | JVM | `ByteBuffer.allocateDirect` | `OutOfMemoryError: Direct buffer memory` |

PermGen was removed in JDK 8 (JEP 122). The string pool and static fields live in the heap.

## Class loading

```mermaid
flowchart LR
    L["Load: find bytes, create Class"] --> V["Verify"] --> P["Prepare: statics to defaults"] --> R["Resolve symbols, lazily"] --> I["Initialise: static initialisers, once, thread-safe"]
```

- Loaders: bootstrap → platform → application (system), each delegating to its **parent first**.
- A class's identity is name **plus** loader; the same class from two loaders is two types.
- Initialisation happens on first active use (new, static method, static non-constant field), which is why the holder idiom gives lazy, thread-safe singletons.

## Execution

- Interpreter first; **tiered compilation**: C1 compiles quickly with profiling, C2 compiles hot code with aggressive optimisation.
- Key optimisations: inlining (the gateway to all others), escape analysis with scalar replacement, loop unrolling, null-check and bounds-check elimination, lock elision.
- **Deoptimisation**: when an assumption fails (a new subclass is loaded), compiled code is discarded and execution returns to the interpreter.
- Warm-up matters: measure after JIT has settled, with JMH, not with `System.nanoTime` loops.

## Diagnostics you should name

`jcmd <pid> GC.heap_info`, `Thread.print`, `GC.heap_dump`, `VM.native_memory` (with `-XX:NativeMemoryTracking=summary`), JFR (`JFR.start`), `-Xlog:gc*`, `-XX:+HeapDumpOnOutOfMemoryError`.

## Rapid-fire questions

??? question "Where are static variables stored?"
    In the heap, with the `Class` object (since JDK 8). Class metadata itself is in Metaspace.

??? question "Why would two identical classes cause `ClassCastException`?"
    Loaded by different class loaders, they are different runtime types. Common with application servers, plugins and hot reload.

??? question "What is escape analysis?"
    The JIT proves an object never leaves a method or thread; it can then replace it with scalars (no allocation) and remove locks on it.

??? question "What does `-Xss` change?"
    The stack size per thread: deeper recursion possible, more memory per platform thread.

## Say it in an interview

"The heap holds objects and statics, Metaspace class metadata, each thread its stack. Classes are loaded parent-first and initialised lazily and thread-safely. Code starts interpreted, then C1 and C2 compile hot paths, mainly via inlining and escape analysis, and deoptimise if assumptions break."
