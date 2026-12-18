---
level: Senior
summary: JVM startup and footprint, where startup time goes, class data sharing and the JDK 25 AOT cache observed cutting a Spring context start from 246 ms to 104 ms, AOT method profiling, CRaC checkpoints, GraalVM native images, and trimming memory footprint with compact object headers and fewer threads.
objectives:
  - Explain where a Java service spends its startup time
  - Use the AOT cache and know its limits
  - Choose between AOT cache, CRaC and native image
related: [jvm-performance/03-the-jit-compiler.md, aws/03-compute-choices.md, kubernetes/03-the-jvm-in-a-container.md]
refs: [jep483, jep514, jep515, jep310, crac, graal-native-image, jep519]
---
# Startup and footprint

Startup matters for autoscaling, serverless, rolling deploys and CLI tools. A Java service's start is spent on:

1. **JVM boot** (small, tens of ms).
2. **Class loading and linking**: reading, verifying and linking thousands of classes from jars.
3. **Framework work**: classpath scanning, reflection, proxies, bean creation.
4. **Warmup**: interpreted and C1 code until C2 catches up ([JIT](03-the-jit-compiler.md)).

## The AOT cache, observed

JDK 24 and 25 added an **ahead-of-time cache** (Project Leyden, JEPs 483, 514, 515): a training run records which classes are loaded and linked (and method profiles), and later runs map them in ready to use. A small Spring context with two beans:

```text title="Observed: JDK 26, spring-context 7.1.1, 5 runs each"
java -XX:AOTCacheOutput=app.aot -cp ... StartApp     # training run writes the cache (21.8 MB)
AOTCache creation is complete: app.aot 21839872 bytes

java -cp ... StartApp                      ready in 246, 260, 246, 246, 242 ms JVM uptime
java -XX:AOTCache=app.aot -cp ... StartApp ready in 106, 105, 104, 102, 104 ms JVM uptime
```

**58% faster** with no code change. Requirements and limits:

- The classpath must match the training run and use **jars**, not directories ("Cannot have non-empty directory in paths" was the first observed error).
- Same JDK build and compatible flags. Rebuild the cache with the image: generate it in the Dockerfile with a training run, so it ships with the exact jars.
- It speeds up loading, linking and early profiling, not your framework's own initialisation logic.

```mermaid
sequenceDiagram
    %% narration: In the image build, a training run of the app records loaded and linked classes and method profiles into an AOT cache file.
    %% narration: In production, the JVM maps that file at startup, so classes are ready without parsing and linking, and the JIT
    %% narration: starts with profiles, which shortens both startup and warmup.
    participant B as docker build
    participant T as training run
    participant F as app.aot
    participant P as production JVM
    B->>T: java -XX:AOTCacheOutput=app.aot, exercise startup
    T->>F: loaded and linked classes, method profiles
    B->>B: copy app.aot into the image with the same jars
    P->>F: -XX:AOTCache=app.aot, map the file
    F-->>P: classes already parsed and linked, profiles ready
    P->>P: start in less than half the time, compile hot code sooner
```

## Other options

| Option | How | Startup | Trade-offs |
|---|---|---|---|
| CDS archive (older) | `-XX:ArchiveClassesAtExit` | Moderate gain | Superseded by the AOT cache on new JDKs |
| **AOT cache** | Training run, `-XX:AOTCache` | Large gain, full JVM | Same JDK and classpath; still warms up, less |
| **CRaC** | Checkpoint a warmed-up JVM, restore it | Milliseconds, already warm | Linux only, needs CRaC-enabled JDK; secrets, sockets and randomness must be handled on restore; Spring Boot supports it; Lambda SnapStart is a similar idea |
| **GraalVM native image** | Compile ahead of time to a native binary | Tens of ms, small memory | Closed world: reflection and proxies need metadata; long builds; peak throughput usually below C2 (better with profile-guided builds) |
| Framework AOT | Spring AOT processing, fewer beans, lazy init | Moderate | Less runtime flexibility |

## Footprint

- **Compact object headers** (JEP 519, product in JDK 25; default from JEP 534) shrink headers from 12 to 8 bytes, often 10-20% less heap for object-heavy services.
- **Fewer platform threads**: each reserves a stack (1 MB by default, committed as used). Virtual threads for blocking work cut thread memory.
- **Right-size heap** from the live set, not from habit, and remember non-heap ([containers](../kubernetes/03-the-jvm-in-a-container.md)).
- `-XX:TieredStopAtLevel=1` (C1 only) starts faster and uses less memory for short-lived tools, at the cost of peak speed.

## Interview angle

??? question "How can you make a Spring Boot service start faster?"
    Measure where time goes first. Then: an AOT cache from a training run on JDK 25+ (observed 246 ms to 104 ms on a small context), Spring AOT and lazy or fewer beans, CRaC for near-instant warm restores, or a GraalVM native image when startup and memory matter more than peak throughput and you can manage reflection metadata.

??? question "Native image or JVM with AOT cache?"
    Native image for the smallest footprint and fastest start (serverless, CLIs, scale-to-zero) if the closed-world restrictions and build times are acceptable. The JVM with an AOT cache keeps full dynamic Java and C2 peak performance with a large startup improvement and almost no code changes, which suits long-running services.
