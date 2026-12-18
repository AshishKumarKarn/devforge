---
level: Staff
priority: critical
summary: JVM performance interview questions for senior Java engineers, methodology and tail latency, coordinated omission, JMH pitfalls, JIT and escape analysis, allocation and GC choice, profiling with JFR, leaks and native memory, scalability and false sharing, virtual thread pinning and startup, with model answers backed by observed numbers.
objectives:
  - Answer JVM performance questions with mechanisms and measured numbers
  - Walk through a performance investigation end to end
related: [jvm-performance/index.md, quick-revision/jvm-performance/jvm-performance.md, core-java/12-garbage-collection/index.md]
refs: [jmh, jfr-api, gc-avail]
---
# JVM performance interview questions

## Method and measurement

??? question "How do you approach a performance problem?"
    Define the goal as percentiles at a load. Reproduce it with open-loop load. Use the USE method across CPU, memory, GC, threads, pools, locks and downstreams to find the bottleneck. Profile (JFR), change one thing, re-measure under the same load. [Lesson 1](01-performance-methodology.md)

??? question "Why not average percentiles?"
    Percentiles of subsets do not combine: averaging two p99s gave 496 ms when the real p99 was 703 ms. Merge histograms. [Lesson 1](01-performance-methodology.md)

??? question "What is coordinated omission?"
    Closed-loop load stops sending during stalls and under-reports them: p99 1 ms instead of 1.46 s in the model. Use constant-rate load and intended start times. [Lesson 1](01-performance-methodology.md)

??? question "What are the classic microbenchmark mistakes?"
    No warmup, no forks, dead-code elimination (0.6 ns observed for an unused Math.log), constant folding, and benchmarking something irrelevant to the real bottleneck. Use JMH with Blackholes and -prof gc. [Lesson 2](02-benchmarking-with-jmh.md)

## JIT, allocation and GC

??? question "Explain tiered compilation and deoptimisation."
    Interpreter, then C1 with profiling, then C2 using the profiles; OSR compiles long loops mid-run; broken assumptions trigger uncommon traps and recompilation. Interpreted code was 175 times slower in the observed run. [Lesson 3](03-the-jit-compiler.md)

??? question "What is escape analysis?"
    Proving an object never leaves the compiled code, then replacing it with locals. Observed: 228 MB of allocation per round became zero; disabling it brought the allocation back. [Lesson 3](03-the-jit-compiler.md)

??? question "How do allocation and GC frequency relate?"
    Young GC interval = eden / allocation rate; old-generation work follows promotion. Halving allocation halves young GCs. [Lesson 4](04-allocation-and-gc-pressure.md)

??? question "G1, ZGC or Parallel?"
    Parallel for batch throughput, G1 as the default, ZGC for tail latency with headroom. Observed on one workload: longest pause Serial 230 ms, Parallel 90 ms, G1 24 ms, ZGC 0.03 ms, though ZGC still had allocation stalls. [Lesson 5](05-choosing-and-tuning-a-collector.md)

## Diagnosis

??? question "How do you profile in production?"
    JFR, continuously or on demand with jcmd, at about 1% overhead: execution and allocation samples, locks, I/O, GC. Or async-profiler for native frames and flame graphs. In the observed program, every hot frame was in String.format. [Lesson 6](06-profiling-with-jfr.md)

??? question "Leak or large live set?"
    A rising heap-after-GC floor is a leak; find the growing dominator in heap dumps and its path to GC roots. A flat high floor is a big live set. [Lesson 7](07-memory-leaks-and-native-memory.md)

??? question "What does Native Memory Tracking show?"
    Non-heap JVM memory by category (threads, class metadata, code, GC, internal, other), with baseline and diff to find growth. It misses memory from native libraries outside the JVM. [Lesson 7](07-memory-leaks-and-native-memory.md)

## Concurrency and startup

??? question "What is false sharing?"
    Independent variables on one cache line written by different cores: observed 3.4 times slower. Pad, or use LongAdder. [Lesson 8](08-concurrency-and-cpu-effects.md)

??? question "Is synchronized bad with virtual threads?"
    On JDK 21 blocking inside it pins the carrier (observed 13.4 s vs 0.12 s for 1,000 sleeping tasks); JDK 24+ fixed it (JEP 491). Native frames still pin. [Lesson 8](08-concurrency-and-cpu-effects.md)

??? question "How do you cut startup time?"
    AOT cache on JDK 25+ (observed 246 ms to 104 ms), framework AOT and fewer beans, CRaC, or native image. [Lesson 9](09-startup-and-footprint.md)

## Scenario

??? question "After a release, p99 latency doubled but CPU and throughput are unchanged. Walk through it."
    Compare GC logs before and after (pause times, allocation rate, allocation stalls); a higher allocation rate from new code is common. Take JFR from both versions and diff allocation-by-site and hot methods. Check lock and park events for new contention, and pool metrics and downstream latency. Fix the top difference, confirm with the same open-loop load test, and add a JMH -prof gc test for the hot path if allocation was the cause.
