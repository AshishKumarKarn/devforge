---
level: Senior
priority: critical
objectives:
  - Describe every runtime data area, its sharing and its failure
  - Calculate object sizes from header, fields and alignment
  - Size a JVM for a container, including native memory
  - Explain TLAB allocation and escape analysis
prereqs: [core-java/11-jvm/index.md]
related: [core-java/12-garbage-collection/index.md, core-java/13-java-memory-model/index.md, core-java/11-jvm/troubleshooting.md]
refs: [jvms2, jep122, jep387, jep519, jep534, java-cmd, jol]
---
# Runtime memory

## The areas

| Area | Shared? | Holds | Error when exhausted |
|---|---|---|---|
| Program counter | per thread | address of the current bytecode, undefined in native methods | none |
| JVM stack | per thread | frames | `StackOverflowError`, or `OutOfMemoryError` if a thread cannot be created |
| Native method stack | per thread | C frames; same stack in HotSpot | same |
| Heap | shared | objects, arrays, pooled strings, `Class` mirrors with **static fields** | `OutOfMemoryError: Java heap space` |
| Metaspace | shared, native | class metadata, methods, constant pools | `OutOfMemoryError: Metaspace` |
| Code cache | shared, native | compiled code | compilation stops, application slows down |

Two common corrections: static fields live in the **heap** (in the `Class` mirror, since Java 7 and 8), not in Metaspace. And the string pool's strings live in the heap as well.

## Inside a frame

```mermaid
flowchart TB
    subgraph TS["Thread stack, grows down"]
        subgraph F1["frame: controller.place"]
            L1["locals"]
            O1["operand stack"]
        end
        subgraph F2["frame: service.reserve"]
            L2["locals: this, order, i"]
            O2["operand stack"]
            R2["constant pool reference, return address"]
        end
    end
    F1 --> F2
```

Default stack size is 1 MB on Linux x64 and 2 MB on macOS AArch64 (measured with `-XX:+PrintFlagsFinal`). It is *reserved* address space; physical memory is committed page by page as used. A thousand threads therefore reserve 1 GB but usually occupy much less.

## Object layout

```mermaid
flowchart LR
    subgraph C["Classic header: 12 bytes with compressed class pointers"]
        M1["mark word, 8: lock bits, hash, GC age"] --- K1["class pointer, 4"] --- FI1["fields"] --- P1["padding to 8"]
    end
    subgraph N["Compact header: 8 bytes, default in JDK 27"]
        M2["mark word plus 22-bit class pointer, 8"] --- FI2["fields"] --- P2["padding to 8"]
    end
```

Objects are aligned to 8 bytes. Measured on JDK 26 by allocating two million instances and dividing the heap growth:

| Object | Classic header | Compact header |
|---|---|---|
| `new Object()` | 16 bytes | 8 bytes |
| `Integer` | 16 | 16 |
| class with one reference and one `int` | 24 | 16 |

Arrays add a 4-byte length. The JVM reorders fields to reduce padding.

**Compressed references.** Since objects are aligned to 8 bytes, a 32-bit value shifted left by 3 can address 32 GB. Below about 32 GB of heap, references take 4 bytes. At 33 GB they take 8 bytes, and the larger heap may hold *fewer* objects than a 31 GB one. Either stay below, or go well beyond it. ZGC does not use compressed references, so its small heaps look bigger.

## Allocation is nearly free

Each thread owns a **thread-local allocation buffer** (TLAB), a private slice of Eden. Allocating means moving a pointer: about ten instructions, no lock.

```mermaid
flowchart TD
    N["new Order()"] --> E{"Escapes the compiled method?"}
    E -- no --> S["scalar replacement: fields in registers, no object"]
    E -- yes --> T{"fits in TLAB?"}
    T -- yes --> B["bump pointer"]
    T -- no --> W{"worth a new TLAB?"}
    W -- yes --> NT["take a new TLAB from Eden"]
    W -- no --> ED["allocate directly in Eden with CAS"]
    ED --> G{"no space?"}
    G -- yes --> Y["young collection"]
```

**Escape analysis** in C2 shows that an object never leaves the method (after inlining). The object is then *scalar-replaced*. People call this "stack allocation", but HotSpot does not put the object on the stack; it dissolves it into its fields.

## Metaspace

Metadata is allocated per class loader in arenas, freed in bulk when the loader dies. It has no limit by default. Set `-XX:MaxMetaspaceSize` in services, so that a class-loader leak ends in a clear error rather than a container kill. With `UseCompressedClassPointers`, class structures live in a separate, 1 GB address range by default (`CompressedClassSpaceSize`).

## Sizing for a container

```text
container limit  >=  heap + metaspace + code cache + threads × stack + direct buffers + GC overhead + margin
```

Example for a 2 GB container with 200 platform threads:

| Component | Estimate |
|---|---|
| Heap, `-XX:MaxRAMPercentage=60` | 1229 MB |
| Metaspace and class space | 150 MB |
| Code cache | 100 MB |
| Threads, 200 with about 0.3 MB touched | 60 MB |
| Direct buffers (Netty, NIO) | 128 MB, capped with `-XX:MaxDirectMemorySize` |
| GC structures, G1 at roughly 5 to 10% | 100 MB |
| **Total** | about 1770 MB, leaving 280 MB of margin |

Without flags, the JVM uses 25% of container memory for the maximum heap (`MaxRAMPercentage=25`), which wastes most of a dedicated container. Setting 90% is the opposite error.

## Interview questions

??? question "Where does a static variable live, and the object it refers to?"
    The variable is a slot in the `Class` mirror object, on the heap. The object it refers to is an ordinary heap object. Only the class *metadata* is in Metaspace.

??? question "The container is OOM-killed but there is no OutOfMemoryError. What do you do?"
    The kernel killed the process because resident memory exceeded the limit. The heap may be healthy. Enable `-XX:NativeMemoryTracking=summary`, take a baseline and compare with `jcmd <pid> VM.native_memory summary.diff`. Look for growth in Thread, Class, Internal or Other. If NMT's total is far below RSS, suspect native libraries or malloc fragmentation; limiting glibc arenas (`MALLOC_ARENA_MAX`) or using jemalloc often helps.

??? question "Does setting a local variable to null help GC?"
    Almost never. In compiled code, liveness analysis knows that a variable is dead after its last use, even before the method ends. It can matter in long-running *interpreted* methods, and for fields or collection slots.

??? question "Why set -Xms equal to -Xmx?"
    It avoids resizing pauses and makes the footprint predictable: memory shortage shows at start, not at 3 a.m. Add `-XX:+AlwaysPreTouch` to really commit the pages. In dense or scale-to-zero environments, leaving room to shrink may be better.

## Exercises

1. Predict, then measure with JOL, the size of `record P(boolean a, long b, boolean c)` with both header layouts.
2. Take a service's NMT summary and reconcile it with RSS.

## Summary

Heap is only part of the process. Objects carry 8 or 12 bytes of header and 8-byte alignment; allocation is a pointer bump; non-escaping objects may vanish. Budget native memory explicitly.
