---
level: Senior
priority: critical
objectives:
  - Explain tiered compilation, its thresholds and on-stack replacement
  - Describe inlining, speculation and deoptimization
  - Read PrintCompilation output and recognise warm-up problems
prereqs: [core-java/01-introduction/bytecode.md]
related: [core-java/11-jvm/troubleshooting.md, core-java/03-oop/index.md]
refs: [jvms6, jep197, jep514, jmh, java-cmd]
---
# Interpreter and JIT compiler

## Why two engines

Compiling everything first makes start-up slow and forces the compiler to work without knowledge of the program's behaviour. Interpreting everything is perhaps 20 to 50 times slower at peak. Most programs spend nearly all their time in a small fraction of methods. So: interpret at once, *measure*, and compile what is hot with the measurements in hand.

## Tiered compilation

```mermaid
stateDiagram-v2
    [*] --> Tier0
    Tier0: Level 0, interpreter
    Tier3: Level 3, C1 with full profiling
    Tier4: Level 4, C2 optimized
    Tier1: Level 1, C1 without profiling
    Tier0 --> Tier3: 200 invocations, or loops
    Tier3 --> Tier4: 5000 invocations with profile
    Tier3 --> Tier1: trivial method
    Tier4 --> Tier0: deoptimization
```

(Level 2 is C1 with limited profiling, used when the C2 queue is long.)

Defaults on JDK 26, confirmed with `-XX:+PrintFlagsFinal`: `Tier3InvocationThreshold=200` and `Tier4InvocationThreshold=5000`. Loop iterations count as well. The often quoted 10,000 belongs to the older, non-tiered server mode.

Real output of `java -XX:+PrintCompilation` for a small method called in a loop:

```text
14    8       3       Hot::sq (4 bytes)
14    9       4       Hot::sq (4 bytes)
14    8       3       Hot::sq (4 bytes)   made not entrant: not used
15   10 %     3       Hot::main @ 4 (32 bytes)
15   12 %     4       Hot::main @ 4 (32 bytes)
```

The columns are milliseconds, compilation ID, attributes, **tier**, method. `%` means **on-stack replacement**: `main` was called once, but its loop is hot, so the JVM replaced the running interpreted frame with compiled code at bytecode 4. "Made not entrant" retires the tier 3 version once tier 4 exists.

## The optimizations that matter

1. **Inlining**, the mother of all optimizations: it removes the call and, more importantly, lets everything else see across the boundary. Limits: 35 bytes of bytecode for ordinary methods (`MaxInlineSize`), 325 for hot ones (`FreqInlineSize`). Small methods are good for speed as well as for readers.
2. **Devirtualization** through class hierarchy analysis and profiled types.
3. **Escape analysis**: scalar replacement and lock elision.
4. **Loop optimizations**: range-check elimination, unrolling, vectorization.
5. **Null-check elimination**: the check disappears and a hardware fault is turned into a `NullPointerException`.
6. **Branch pruning**: a branch never taken is replaced by a trap.

## Speculation and deoptimization

C2 compiles for what it *observed*, guarded by cheap checks. If an assumption fails, it **deoptimizes**: rebuilds interpreter frames from the compiled frame and continues there.

```mermaid
sequenceDiagram
    participant App
    participant C2 as Compiled code
    participant I as Interpreter
    App->>C2: pay(CardGateway) many times, inlined
    App->>C2: pay(WalletGateway) for the first time
    C2->>I: uncommon trap: unexpected type
    I->>I: continue correctly, update profile
    Note over C2,I: recompiled for two types
```

Occasional deoptimization is normal. *Repeated* deoptimization of one method is a performance bug. JFR records it as `jdk.Deoptimization`.

## Code cache

Compiled code goes to a native region with a default maximum of 240 MB with tiered compilation, in segments for JVM code, profiled and fully optimized code. If it fills, HotSpot removes cold code, and in bad cases prints `CodeCache is full. Compiler has been disabled.` The symptom is an application that becomes slower after days of running.

## Engineering scenario: every deployment causes a latency spike

Fresh pods receive full traffic while code is interpreted, so latency rises tenfold, requests queue, and autoscaling adds *more* cold pods. Remedies, cheapest first:

1. A readiness probe that passes only after synthetic requests exercised the main paths.
2. Slow-start weighting in the load balancer.
3. Sufficient CPU at start: compiler threads compete with requests under a tight quota.
4. An AOT cache with method profiles (JDK 25).

## Benchmarking honestly

```java
// Misleading: no warm-up, dead code, constant folding, on-stack replacement
long t = System.nanoTime();
for (int i = 0; i < 1_000_000; i++) Math.log(42.0);    // result unused, may be removed
System.out.println(System.nanoTime() - t);
```

Use JMH. It forks JVMs, warms up, and consumes results through a `Blackhole`. Then ask whether the measured difference matters in the context of a request that makes three network calls.

## Interview questions

??? question "What are C1 and C2?"
    C1 compiles fast with modest optimization, and can insert profiling. C2 compiles slowly with aggressive, speculative optimization. Tiered mode uses C1 to get fast early and to gather the profile C2 needs.

??? question "Why can Java outperform C++ compiled with ordinary flags?"
    Profile-guided devirtualization and inlining across libraries, elimination of branches never taken in *this* run, and code for the exact CPU. C++ can obtain similar results with PGO and LTO. So the honest claim is "comparable in steady state for many workloads", at the price of memory and warm-up.

??? question "What does volatile or a lock do to the JIT?"
    They constrain reordering and caching values in registers, so some optimizations across them are impossible. An uncontended lock on a non-escaping object is removed entirely.

??? question "When would you set -XX:TieredStopAtLevel=1?"
    For short-lived tools and tests where C2 never pays back, or tiny containers. Peak performance drops noticeably, so never for a throughput service.

## Exercises

1. Run any service with `-Xlog:jit+compilation=debug` for a minute and find its largest compiled method.
2. Write a JMH benchmark with one, two and three implementations at the same call site. Explain the step from two to three.

## Summary

Interpret, profile with C1, specialize with C2, and fall back when wrong. Inlining enables everything else. Manage warm-up explicitly, and measure with JMH.
