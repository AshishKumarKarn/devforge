---
level: Senior
summary: How HotSpot's JIT turns bytecode into fast code, the interpreter, C1 and C2 tiers and on-stack replacement observed with PrintCompilation, inlining and intrinsics, escape analysis observed eliminating 228 MB of allocation, deoptimisation, and what this means for writing and measuring Java.
objectives:
  - Explain tiered compilation, OSR and deoptimisation
  - Explain how inlining and escape analysis remove work and allocation
  - Write code the JIT can optimise and measure it after warmup
related: [core-java/11-jvm/execution-engine.md, jvm-performance/02-benchmarking-with-jmh.md, jvm-performance/04-allocation-and-gc-pressure.md]
refs: [hotspot-perf, jmh]
---
# The JIT compiler

HotSpot starts by **interpreting** bytecode, counts how often methods and loops run, and compiles the hot ones in tiers:

| Tier | Compiler | Purpose |
|---|---|---|
| 0 | Interpreter | Runs everything at first, collects nothing much |
| 3 | **C1** with profiling | Quick compile, gathers type and branch profiles |
| 4 | **C2** | Slow, aggressive compile using those profiles: inlining, escape analysis, loop optimisations, intrinsics |

## Warmup, observed

The same method, 10 million iterations per round, each creating a small record:

```java
import java.lang.management.ManagementFactory;

public class Escape {
    record Point(int x, int y) { int dist() { return Math.abs(x) + Math.abs(y); } }
    static long sum(int n) { long s = 0; for (int i = 0; i < n; i++) { Point p = new Point(i, -i); s += p.dist(); } return s; }
    public static void main(String[] a) {
        var mx = (com.sun.management.ThreadMXBean) ManagementFactory.getThreadMXBean();
        long tid = Thread.currentThread().threadId();
        for (int round = 1; round <= 5; round++) {
            long before = mx.getThreadAllocatedBytes(tid), t0 = System.nanoTime();
            long r = sum(10_000_000);
            long ms = (System.nanoTime() - t0) / 1_000_000, mb = (mx.getThreadAllocatedBytes(tid) - before) / (1024 * 1024);
            System.out.printf("round %d: %4d ms, %4d MB allocated (%d)%n", round, ms, mb, r % 10);
        }
    }
}
```

```text title="Observed: JDK 26 (Corretto 26)"
default (tiered JIT)         -XX:-DoEscapeAnalysis        -Xint (interpreter only)
round 1:   12 ms,   7 MB     round 1:   35 ms, 228 MB     round 1: 1053 ms, 228 MB
round 2:    9 ms,   4 MB     round 2:   51 ms, 228 MB     round 2: 1041 ms, 228 MB
round 3:    6 ms,   0 MB     round 3:   28 ms, 228 MB
round 4:    6 ms,   0 MB     round 4:   17 ms, 228 MB
round 5:    6 ms,   0 MB     round 5:   58 ms, 228 MB
```

- Interpreted, a round takes over a second; compiled, 6 ms: a **175x** difference. A freshly started JVM is slow until its hot paths compile, which is why benchmarks need warmup and services need warm-up traffic before taking full load.
- **Escape analysis**: once `sum` is compiled with `Point` constructor and `dist` inlined, the JIT sees that no `Point` escapes the loop and replaces it with two local integers (scalar replacement). 228 MB of allocation per round becomes **zero**. Disable escape analysis and the allocation, and the GC work it causes, comes back.

```text title="Observed: -XX:+PrintCompilation, filtered (ms, id, % = OSR, tier, method)"
25   73       3       Escape$Point::<init> (15 bytes)
25   75       4       Escape$Point::<init> (15 bytes)
25   74       3       Escape$Point::dist (16 bytes)
26   76       4       Escape$Point::dist (16 bytes)
26   74       3       Escape$Point::dist (16 bytes)   made not entrant: not used
27   77 %     3       Escape::sum @ 4 (38 bytes)
28   79 %     4       Escape::sum @ 4 (38 bytes)
36   79 %     4       Escape::sum @ 4 (38 bytes)   made not entrant: uncommon trap
48  148 %     4       Escape::sum @ 4 (38 bytes)
```

- `%` marks **on-stack replacement**: `sum` is stuck in one long loop, so the JVM compiles the loop and jumps into the compiled version mid-execution.
- `made not entrant: uncommon trap` is **deoptimisation**: C2 compiled under an assumption from the profile (a branch never taken, a single receiver type), the assumption broke, and the code went back to the interpreter to be recompiled. Occasional deopts are normal; constant churn shows up as CPU spent in compilation.
- `-XX:+PrintInlining` (diagnostic) showed `Math::abs` handled as an **intrinsic**: replaced by a hand-written machine instruction sequence, as are `System.arraycopy`, `String.equals`, many `Math` and crypto methods.

```mermaid
stateDiagram-v2
    %% narration: A method starts in the interpreter. When it gets hot, C1 compiles it with profiling. When it gets hotter, C2
    %% narration: compiles it using the profile. If an assumption in the C2 code breaks, it deoptimises back to the interpreter
    %% narration: and the cycle repeats with the new profile.
    [*] --> Interpreted
    Interpreted --> C1_profiled: invocation and loop counters pass threshold
    C1_profiled --> C2_optimised: hotter, profile collected
    C2_optimised --> Interpreted: uncommon trap, deoptimise
    C2_optimised --> C2_optimised: steady state
```

## What this means for your code

- **Small methods are fine**: they inline (default limits: 35 bytes of bytecode always, up to 325 bytes if hot). Write clear code; do not hand-inline.
- **Megamorphic call sites** (more than two receiver types seen at one call site) cannot be inlined through type profiles and become virtual calls. Rarely worth fighting, but it explains why some abstractions cost more in hot loops.
- **Allocation of short-lived objects is cheap and sometimes free** thanks to escape analysis, but only when everything is inlined. Storing the object in a field, a collection or passing it to a non-inlined method makes it escape.
- **Measure after warmup** ([JMH](02-benchmarking-with-jmh.md)), and give services warmup or a startup cache ([startup](09-startup-and-footprint.md)) so the first users do not pay for compilation.

## Interview angle

??? question "What is tiered compilation?"
    HotSpot interprets first, compiles hot methods quickly with C1 while collecting profiles, then recompiles the hottest with C2 using those profiles for aggressive optimisation. Loops can be compiled and entered mid-execution (on-stack replacement), and code whose assumptions break is deoptimised and recompiled.

??? question "What does escape analysis do?"
    It proves that an object does not escape the compiled method (after inlining), then removes the allocation by keeping its fields in registers (scalar replacement) and can remove locks on it. In the observed run it cut 228 MB of allocation per round to zero.
