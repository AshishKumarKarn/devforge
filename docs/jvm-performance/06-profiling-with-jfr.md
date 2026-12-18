---
level: Senior
summary: Profiling with JDK Flight Recorder, starting recordings with jcmd and flags in production, streaming events in-process with RecordingStream in a program that finds String.format as the hottest code and byte arrays as the top allocation, reading flame graphs, lock and I/O events, and async-profiler.
objectives:
  - Record and analyse JFR in production safely
  - Find CPU and allocation hot spots from samples
  - Use JFR events for locks, I/O and GC
related: [jvm-performance/04-allocation-and-gc-pressure.md, core-java/11-jvm/troubleshooting.md, kubernetes/11-debugging-and-operating.md]
refs: [jep328, jfr-api, jcmd, async-profiler, flame-graphs]
---
# Profiling with JFR

**JDK Flight Recorder** is built into the JVM and designed to run in production: the default settings cost around 1% overhead. It records events: method samples, allocation samples, GC, locks, file and socket I/O, thread parks, class loading, safepoints, and your own custom events.

## Starting a recording

```text title="Recording in production"
# at startup, continuous, keep the last hour in a ring buffer
-XX:StartFlightRecording=name=always,settings=default,maxage=1h,disk=true

# on a running JVM, on demand
jcmd <pid> JFR.start name=incident settings=profile duration=120s filename=/tmp/incident.jfr
jcmd <pid> JFR.dump name=always filename=/tmp/last-hour.jfr

# summaries without a GUI
jfr print --events jdk.ExecutionSample /tmp/incident.jfr | head
jfr view hot-methods /tmp/incident.jfr
jfr view allocation-by-site /tmp/incident.jfr
```

Open recordings in **JDK Mission Control** for flame graphs, or use `jfr view` on the command line. In Kubernetes, write to a mounted volume and copy out with `kubectl cp`.

## Streaming events in-process

JFR events can also be consumed live with the `RecordingStream` API, for example to export to metrics. This program formats IDs with `String.format` for three seconds while sampling itself:

```java
import java.time.Duration;
import java.util.*;
import java.util.concurrent.atomic.*;
import jdk.jfr.consumer.RecordingStream;

/** In-process JFR: sample which methods are on CPU and what allocates, while the app runs. */
public class HotSpot {
    static String render(int i) { return String.format("order-%08d-%s", i, Integer.toHexString(i * 31)); }   // slow formatting
    static long checksum(String s) { long h = 0; for (char c : s.toCharArray()) h = h * 31 + c; return h; }

    public static void main(String[] a) throws Exception {
        Map<String, Integer> cpu = new HashMap<>(); Map<String, Long> alloc = new HashMap<>();
        try (var rs = new RecordingStream()) {
            rs.enable("jdk.ExecutionSample").withPeriod(Duration.ofMillis(10));
            rs.enable("jdk.ObjectAllocationSample");
            rs.onEvent("jdk.ExecutionSample", e -> { var f = e.getStackTrace().getFrames().get(0).getMethod(); cpu.merge(f.getType().getName() + "." + f.getName(), 1, Integer::sum); });
            rs.onEvent("jdk.ObjectAllocationSample", e -> alloc.merge(e.getClass("objectClass").getName(), e.getLong("weight"), Long::sum));
            rs.startAsync();
            long sum = 0; long end = System.nanoTime() + 3_000_000_000L;
            for (int i = 0; System.nanoTime() < end; i++) sum += checksum(render(i));
            rs.stop();
            System.out.println("checksum " + (sum & 0xff));
        }
        System.out.println("top on-CPU frames (samples):");
        cpu.entrySet().stream().sorted(Map.Entry.<String, Integer>comparingByValue().reversed()).limit(6).forEach(e -> System.out.printf("  %5d  %s%n", e.getValue(), e.getKey()));
        System.out.println("top allocated types (sampled weight, MB):");
        alloc.entrySet().stream().sorted(Map.Entry.<String, Long>comparingByValue().reversed()).limit(4).forEach(e -> System.out.printf("  %5d  %s%n", e.getValue() >> 20, e.getKey()));
    }
}
```

```text title="Observed: JDK 26, 3 s run"
top on-CPU frames (samples):
     48  java.util.Formatter$FormatSpecifier.print
     38  java.lang.Integer.formatUnsignedInt
     25  java.util.Formatter$FormatSpecifierParser.parseFlag
     18  java.util.Formatter$FormatSpecifier.conversion
     17  java.lang.AbstractStringBuilder.needsNewBuffer
     15  java.util.Formatter.parse
top allocated types (sampled weight, MB):
   2739  [B
    946  [Ljava.lang.Object;
    831  java.util.Formatter$FixedString
    528  java.util.Formatter$FormatSpecifierParser
```

Every hot frame is inside `Formatter`, and the format string is re-parsed on every call. The program's own logic (`checksum`) does not even appear. That is the typical profiling result: the time goes somewhere you did not expect. The fix, building the string directly, was 6 times faster in [JMH](02-benchmarking-with-jmh.md).

## Reading a flame graph

```mermaid
flowchart BT
    %% narration: A flame graph stacks sampled call stacks. Width is the share of samples, so the widest boxes at the top,
    %% narration: here Formatter print and parse, are where CPU time is actually spent. Vertical order is the call chain, not time.
    M["main 100%"] --> R["render 85%"]
    M --> C["checksum 12%"]
    R --> F["String.format 84%"]
    F --> P["Formatter.parse 30%"]
    F --> PR["FormatSpecifier.print 45%"]
    PR --> I["Integer.formatUnsignedInt 20%"]
```

Width is the fraction of samples; look for wide **plateaus** at the top (code doing the work) and wide frames you own just below them (the call you can change).

## Beyond CPU

| Question | JFR events | Typical finding |
|---|---|---|
| Why is latency high with low CPU? | `jdk.JavaMonitorEnter`, `jdk.ThreadPark`, `jdk.SocketRead` | Lock contention, pool exhaustion, a slow downstream |
| Are virtual threads pinned? | `jdk.VirtualThreadPinned` | Blocking inside native frames (JDK 24+ no longer pins on `synchronized`) |
| Is GC the problem? | `jdk.GarbageCollection`, `jdk.GCPhasePause`, `jdk.ZAllocationStall` | Pause times, stalls, allocation rate |
| Is the JVM stopping for other reasons? | `jdk.SafepointBegin` | Time-to-safepoint from long counted loops |

**async-profiler** complements JFR: it samples both Java and native frames (including the JVM and kernel) without safepoint bias and produces flame graphs directly, with CPU, wall-clock, allocation and lock modes.

## Interview angle

??? question "How would you find why a Java service uses too much CPU in production?"
    Take a JFR recording (it is cheap enough to run continuously) or async-profiler during the problem, aggregate execution samples into a flame graph or hot-methods view, and look for wide frames at the top. Check GC CPU separately in the GC events. Fix the top item, verify with the same recording under the same load.

??? question "Why can't you trust a profiler that only samples at safepoints?"
    Threads are only interrupted at safepoint polls, so samples cluster at loop back-edges and method returns, not where time is really spent. JFR samples without waiting for safepoints, and async-profiler uses signals plus AsyncGetCallTrace, so both avoid this bias.
