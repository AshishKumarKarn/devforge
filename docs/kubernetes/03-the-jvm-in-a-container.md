---
level: Senior
summary: Running the JVM in a container, how it reads cgroup limits, observed ergonomics on JDK 26 for heap size and garbage collector by CPU and memory, a runnable memory budget showing why MaxRAMPercentage 75 gets OOMKilled at 1 GiB, CPU limits and throttling with a runnable model, and the flags to set.
objectives:
  - Predict the heap size and collector the JVM picks in a container
  - Budget container memory for heap and non-heap use
  - Decide on CPU requests, limits and ActiveProcessorCount
related: [kubernetes/02-building-java-images.md, kubernetes/08-scheduling-resources-and-qos.md, core-java/12-garbage-collection/tuning.md]
refs: [cgroup-v2, k8s-resources]
---
# The JVM in a container

Since JDK 10 (and 8u191) the JVM reads the container's cgroup limits instead of the host's memory and CPU count. That fixed the old disaster of a JVM sizing itself for a 64 GB host inside a 1 GB container. It did not make the defaults *good*.

## What the JVM picks, observed

`-XX:MaxRAM` and `-XX:ActiveProcessorCount` make the JVM behave as if it had that much memory and that many CPUs, which is what it reads from cgroups in a container:

```text title="Observed: JDK 26 (Corretto 26), -XX:+PrintFlagsFinal"
CPUs  memory  MaxRAMPercentage   collector   max heap   ParallelGCThreads
1     1 GiB   25 (default)       Serial      256 MB     0
2     1 GiB   25 (default)       G1          256 MB     2
2     2 GiB   25 (default)       G1          512 MB     2
2     2 GiB   75                 G1          1.5 GB     2
4     4 GiB   75                 G1          3 GB       4
```

Two surprises worth remembering:

- **The default heap is 25% of the limit.** A 2 GiB container gets a 512 MB heap and 1.5 GB of unused memory you pay for.
- **One CPU means the Serial collector.** With fewer than 2 CPUs the JVM does not consider itself a "server class machine" and picks Serial, with long stop-the-world pauses on a large heap. JDK 21 and 11 behave the same way. [JEP 523](https://openjdk.org/jeps/523) makes G1 the default in all environments from JDK 27; until you run that, give latency-sensitive services at least 2 CPUs, or choose the collector explicitly.

## Memory: the heap is not the whole bill

The kernel kills the container when the **whole process** exceeds the memory limit, and the heap is only part of it. Metaspace, the JIT's code cache, GC structures, one stack per thread and direct buffers (Netty, NIO) all sit outside the heap:

```java title="ContainerMemory.java"
/** A JVM uses more than its heap. Add it up against the container's memory limit before the kernel does it for you. */
public class ContainerMemory {
    static void budget(String label, int limitMb, double maxRamPercent, int threads, int directMb) {
        double heap = limitMb * maxRamPercent / 100;
        double metaspace = 120, codeCache = 48, gcOverhead = heap * 0.05, threadStacks = threads * 1.0, other = 40;
        double total = heap + metaspace + codeCache + gcOverhead + threadStacks + directMb + other;
        System.out.printf("%-38s heap %5.0f + non-heap %4.0f = %5.0f MB of %d -> %s%n", label, heap,
            total - heap, total, limitMb, total > limitMb ? "OOMKilled under full load" : String.format("%.0f MB headroom", limitMb - total));
    }

    public static void main(String[] args) {
        // Heap sizes match the JVM's own choice: observed MaxHeapSize with -XX:MaxRAM and MaxRAMPercentage on JDK 26.
        budget("1 GiB, default MaxRAMPercentage 25", 1024, 25, 200, 64);
        budget("1 GiB, MaxRAMPercentage 75", 1024, 75, 200, 64);
        budget("1 GiB, MaxRAMPercentage 75, 50 threads", 1024, 75, 50, 16);
        budget("2 GiB, MaxRAMPercentage 70", 2048, 70, 200, 64);
        budget("2 GiB, MaxRAMPercentage 80, Netty 256 MB", 2048, 80, 200, 256);
    }
}
```

```text title="Output"
1 GiB, default MaxRAMPercentage 25     heap   256 + non-heap  485 =   741 MB of 1024 -> 283 MB headroom
1 GiB, MaxRAMPercentage 75             heap   768 + non-heap  510 =  1278 MB of 1024 -> OOMKilled under full load
1 GiB, MaxRAMPercentage 75, 50 threads heap   768 + non-heap  312 =  1080 MB of 1024 -> OOMKilled under full load
2 GiB, MaxRAMPercentage 70             heap  1434 + non-heap  544 =  1977 MB of 2048 -> 71 MB headroom
2 GiB, MaxRAMPercentage 80, Netty 256 MB heap  1638 + non-heap  746 =  2384 MB of 2048 -> OOMKilled under full load
```

The non-heap figures are typical, not universal. Measure yours with Native Memory Tracking (`-XX:NativeMemoryTracking=summary`, then `jcmd <pid> VM.native_memory summary`) under load. The lesson holds: **heap plus about 300 to 700 MB must fit**, so 75% is only safe on larger containers.

```mermaid
flowchart TD
    %% narration: The container memory limit must cover the heap plus metaspace, code cache, thread stacks, direct buffers and GC overhead.
    %% narration: If the total crosses the limit the kernel kills the process, which shows up as OOMKilled with exit code 137,
    %% narration: while a full heap alone gives a Java OutOfMemoryError instead.
    L["container memory limit"] --> H["heap: MaxRAMPercentage x limit"]
    L --> N["non-heap: metaspace, code cache, GC, thread stacks, direct buffers"]
    H --> J{"heap full?"}
    J -->|yes| E["java.lang.OutOfMemoryError, exit with ExitOnOutOfMemoryError"]
    N --> K{"heap + non-heap over the limit?"}
    K -->|yes| O["kernel OOM kill, exit 137, OOMKilled"]
```

| Symptom | Meaning | Fix |
|---|---|---|
| `OOMKilled`, exit 137, no Java error in logs | Process total exceeded the cgroup limit | Lower `MaxRAMPercentage`, cut threads or direct memory, or raise the limit |
| `java.lang.OutOfMemoryError: Java heap space` | Heap too small or a leak | Heap dump (`-XX:+HeapDumpOnOutOfMemoryError` to a volume), then size or fix |
| Pod restarts with no clear error | Often the OOM kill | `kubectl describe pod`: `Last State: Terminated, Reason: OOMKilled` |

Set `-XX:+ExitOnOutOfMemoryError` so a JVM with a full heap exits and gets restarted instead of limping on half-broken.

## CPU: requests, limits and throttling

A CPU **limit** becomes a cgroup quota: so many milliseconds of CPU per 100 ms period. A multi-threaded burst (a parallel stream, GC threads, JIT compilation at startup) can spend the whole quota early in the period and then wait for the next one:

```java title="CpuThrottle.java"
/** A CPU limit is a quota per 100 ms period. A burst of parallel work can use the quota early and then wait. */
public class CpuThrottle {
    static double latency(double cpuMsNeeded, int threads, double limitCores) {
        double period = 100, quota = limitCores * period;                // ms of CPU per period
        double wall = 0, remaining = cpuMsNeeded;
        while (remaining > 0) {
            double canRun = Math.min(quota, remaining);                    // CPU time used in this period
            double busyWall = canRun / threads;                           // threads run in parallel
            remaining -= canRun;
            wall += remaining > 0 ? period : busyWall;                     // throttled until the next period
        }
        return wall;
    }

    public static void main(String[] args) {
        System.out.println("request needing 400 ms of CPU, spread over 8 threads (parallel stream, GC threads):");
        for (double limit : new double[] {1, 2, 4, 0}) {
            double ms = limit == 0 ? 400.0 / 8 : latency(400, 8, limit);
            System.out.printf("  CPU limit %-9s -> %4.0f ms%n", limit == 0 ? "none" : limit + " core", ms);
        }
        System.out.println("request needing 20 ms of CPU on 1 thread, limit 1 core -> " + (int) latency(20, 1, 1) + " ms (no throttling)");
    }
}
```

```text title="Output"
request needing 400 ms of CPU, spread over 8 threads (parallel stream, GC threads):
  CPU limit 1.0 core  ->  313 ms
  CPU limit 2.0 core  ->  125 ms
  CPU limit 4.0 core  ->   50 ms
  CPU limit none      ->   50 ms
request needing 20 ms of CPU on 1 thread, limit 1 core -> 20 ms (no throttling)
```

The same 400 ms of work takes 313 ms instead of 50 ms under a 1-core limit, and the CPU graph shows the pod at "only" 100% of one core. Throttling shows up as tail latency, not as high CPU. Check `container_cpu_cfs_throttled_periods_total` in your metrics.

```mermaid
sequenceDiagram
    %% narration: With a one core limit, eight busy threads burn the 100 millisecond quota in about 12 milliseconds,
    %% narration: then the kernel stops them until the next period starts. The request finishes only after several periods.
    participant T as 8 app threads
    participant K as kernel CFS quota, 100 ms per 100 ms period
    T->>K: run in parallel, 8 ms of CPU per 1 ms of wall time
    K-->>T: quota used after 12.5 ms, throttled
    Note over T,K: idle for the remaining 87.5 ms of the period
    K->>T: new period, quota refilled
    T->>K: run again until quota is used
    Note over T,K: 400 ms of CPU takes 4 periods, about 313 ms of wall time
```

Common practice for latency-sensitive JVM services:

- **Set a CPU request** (it reserves capacity and drives scheduling) and either **no CPU limit** or a generous one. Memory limits, by contrast, should always be set.
- Since JDK 19 (backported to 17 and 11) **the JVM ignores CPU requests (shares)** and counts only the limit. With no limit it sees every core on the node and sizes GC threads, the common ForkJoinPool and many libraries for, say, 32 cores. Set `-XX:ActiveProcessorCount` to match the request.
- JVM startup is CPU-heavy (class loading, JIT). A tight CPU limit can stretch a 10 s start to a minute and trip probes ([lesson 6](06-probes-and-graceful-shutdown.md)).

## The flags to set

```text title="JAVA_TOOL_OPTIONS for a 2 GiB, 2 CPU container"
-XX:MaxRAMPercentage=70          # then verify with NMT under load
-XX:+ExitOnOutOfMemoryError      # fail fast and let Kubernetes restart
-XX:ActiveProcessorCount=2       # only if you run without a CPU limit
-Xlog:gc*:stdout:time,uptime     # GC logs in the container logs
```

Avoid hard-coding `-Xmx` in the image: percentages follow the limit when you resize the pod.

## Interview angle

??? question "Your Java pod keeps getting OOMKilled but heap usage looks fine. Why?"
    The kernel counts the whole process, not just the heap. Metaspace, code cache, thread stacks, GC structures and direct buffers add hundreds of MB. With a heap at 75% of a 1 GiB limit, heap plus non-heap exceeds the limit. Lower MaxRAMPercentage, measure with Native Memory Tracking, cut threads or direct memory, or raise the limit.

??? question "Should you set CPU limits on Java services?"
    Set requests always. Limits cause CFS throttling, which turns multi-threaded bursts and GC into tail latency without showing high CPU. Many teams run latency-sensitive services with requests and no CPU limit, and set ActiveProcessorCount so the JVM sizes its threads to the request. Memory limits stay mandatory.
