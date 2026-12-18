---
level: Senior
summary: Microbenchmarking Java correctly with JMH, why hand-written timing loops lie, warmup, forks and dead-code elimination observed with JMH 1.37 on JDK 26, measuring allocation per operation with the GC profiler, String.format at 185 ns and 488 bytes versus 31 ns and 104 bytes, and when a microbenchmark answers the wrong question.
objectives:
  - Write a JMH benchmark that measures what you intend
  - Recognise dead-code elimination, constant folding and warmup effects
  - Use the GC profiler to compare allocation per operation
related: [jvm-performance/01-performance-methodology.md, jvm-performance/03-the-jit-compiler.md, java-concurrency/08-performance-and-scalability.md]
refs: [jmh, jmh-samples]
---
# Benchmarking with JMH

## Why a timing loop lies

`long t = System.nanoTime(); for (...) work(); print(System.nanoTime() - t)` measures a mix of interpreted code, compilation, on-stack replacement and finally optimised code, and the JIT may delete `work()` entirely if its result is unused. The [JIT lesson](03-the-jit-compiler.md) shows the same loop running at 1,053 ms, then 12 ms, then 6 ms.

**JMH** (the Java Microbenchmark Harness, by the OpenJDK team) handles warmup, forks a fresh JVM per run, prevents dead-code elimination with `Blackhole` and return values, and reports error bars.

## A benchmark

```java
package bench;

import java.util.concurrent.TimeUnit;
import org.openjdk.jmh.annotations.*;
import org.openjdk.jmh.infra.Blackhole;

@BenchmarkMode(Mode.AverageTime)
@OutputTimeUnit(TimeUnit.NANOSECONDS)
@Warmup(iterations = 3, time = 1)
@Measurement(iterations = 5, time = 1)
@Fork(1)
@State(Scope.Thread)
public class FormatBench {
    int i = 12345;

    @Benchmark public void deadCode() { Math.log(i); }                   // result unused: the JIT may remove it
    @Benchmark public double returned() { return Math.log(i); }          // returning keeps it alive
    @Benchmark public void consumed(Blackhole bh) { bh.consume(Math.log(i)); }

    @Benchmark public String stringFormat() { return String.format("order-%08d", i); }
    @Benchmark public String manual() {
        String digits = Integer.toString(i);
        return "order-" + "0".repeat(Math.max(0, 8 - digits.length())) + digits;
    }
}
```

```text title="Observed: JMH 1.37, JDK 26, 8-core arm64 laptop, 3 x 1 s warmup, 5 x 1 s measurement, 1 fork"
Benchmark                 Mode  Cnt    Score    Error  Units
FormatBench.deadCode      avgt    5    0.604 ±  0.290  ns/op    <- Math.log was eliminated
FormatBench.returned      avgt    5    6.230 ±  0.541  ns/op
FormatBench.consumed      avgt    5    6.141 ±  0.050  ns/op
FormatBench.manual        avgt    5   30.911 ±  2.083  ns/op
FormatBench.stringFormat  avgt    5  185.271 ± 15.333  ns/op
```

- `deadCode` "runs" in 0.6 ns, faster than a logarithm can be computed: the result was unused, so the JIT removed the call. **Return or consume every result.**
- The field `i` (not a constant) stops **constant folding**; a `final` constant input could be computed once at compile time.
- `String.format` costs 6 times more than building the string directly. That matters in a hot path (logging, keys, IDs), not in code that runs once per request.

## Allocation per operation

Add `-prof gc` to measure allocation, which drives GC cost:

```text title="Observed: -prof gc, JMH 1.37, JDK 26"
FormatBench.manual:gc.alloc.rate.norm        104.000 B/op
FormatBench.stringFormat:gc.alloc.rate.norm  488.001 B/op
```

`gc.alloc.rate.norm` (bytes per operation) is stable across machines and runs, unlike time; use it to compare variants. At 100,000 calls per second, the difference is 38 MB/s of extra garbage.

```mermaid
flowchart LR
    %% narration: JMH generates harness code, forks a fresh JVM, runs warmup iterations until the code is compiled,
    %% narration: then measurement iterations whose results are kept alive through a Blackhole, and reports the mean with an error.
    B["@Benchmark method"] --> G["annotation processor generates harness"]
    G --> F["fork a fresh JVM"]
    F --> W["warmup iterations: interpreter, C1, C2"]
    W --> M["measurement iterations, results into Blackhole"]
    M --> R["score with error, optional profilers: gc, stack, perfasm"]
```

## Pitfalls checklist

- **No forks or one fork**: JIT decisions differ per JVM run. Use at least 1 fork, more for close calls.
- **Loops inside the benchmark**: the JIT unrolls and hoists them. Let JMH do the iteration.
- **Shared state** with `Scope.Benchmark` under multiple threads measures contention, which may be what you want, or not.
- **Laptop thermals and turbo**: run on quiet, representative hardware.
- **Wrong question**: a 150 ns win means nothing in a request dominated by a 20 ms database call. Profile the system first ([methodology](01-performance-methodology.md)), then microbenchmark the hot spot.

## Interview angle

??? question "Why use JMH instead of System.nanoTime around a loop?"
    The JVM changes the code while you measure: interpretation, tiered compilation, on-stack replacement, inlining and dead-code elimination. JMH warms up, forks fresh JVMs, keeps results alive with Blackholes, controls state and reports error, so you measure steady-state optimised code doing the real work.

??? question "Your benchmark shows 0.5 ns per call. What happened?"
    Almost certainly dead-code elimination or constant folding: the result was unused or the inputs were constants, so the JIT removed or precomputed the work. Return or consume the result and read inputs from non-final state fields.
