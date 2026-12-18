---
level: Staff
summary: Choosing and tuning a garbage collector, Serial, Parallel, G1 and generational ZGC run on the same workload with a 1 GB heap on JDK 26 and compared on pauses, throughput and request latency, ZGC allocation stalls, a tuning order that starts with heap size and pause goals, and reading GC logs.
objectives:
  - Choose a collector from throughput and latency goals
  - Read GC logs and spot pauses and allocation stalls
  - Tune in the right order with few flags
related: [core-java/12-garbage-collection/collectors.md, core-java/12-garbage-collection/tuning.md, kubernetes/03-the-jvm-in-a-container.md]
refs: [gc-avail, gc-g1tune, gc-zgc, jep439, jep523]
---
# Choosing and tuning a collector

## One workload, four collectors

A service-like loop: a 300 MB cache whose entries are replaced at random (old-generation churn) plus short-lived garbage per "request", 2 million requests, `-Xms1g -Xmx1g`, 8 CPUs:

```java
import java.util.*;

/** Allocation-heavy service with a live set: a 300 MB cache that churns, plus short-lived garbage per request. */
public class GcLoad {
    public static void main(String[] a) {
        int entries = 300_000; byte[][] cache = new byte[entries][];
        Random r = new Random(1); long t0 = System.nanoTime(), maxLatency = 0; long[] lat = new long[2_000_000]; int n = 0;
        for (int i = 0; i < entries; i++) cache[i] = new byte[1024];
        while (n < lat.length) {
            long s = System.nanoTime();
            cache[r.nextInt(entries)] = new byte[1024];                   // old-generation churn
            List<String> tmp = new ArrayList<>();
            for (int k = 0; k < 20; k++) tmp.add("item-" + k + "-" + n);    // young garbage
            lat[n++] = System.nanoTime() - s;
        }
        Arrays.sort(lat);
        System.out.printf("%s: total %d ms, p50 %.1f us, p99.9 %.1f us, p99.99 %.1f us, max %.1f ms%n",
            a.length > 0 ? a[0] : "?", (System.nanoTime() - t0) / 1_000_000, lat[lat.length / 2] / 1e3,
            lat[(int) (lat.length * 0.999)] / 1e3, lat[(int) (lat.length * 0.9999)] / 1e3, lat[lat.length - 1] / 1e6);
    }
}
```

```text title="Observed: JDK 26, -Xms1g -Xmx1g, GC logs parsed for pauses"
collector  total time  GC pauses  longest pause  total paused  request p99.99  request max
Serial      2490 ms        18       229.7 ms       1489 ms         20.7 us       229.8 ms
Parallel    1609 ms        42        90.3 ms        722 ms          6.5 us        90.5 ms
G1          1272 ms        40        23.9 ms        318 ms         13.4 us        24.0 ms
ZGC         1580 ms       139         0.029 ms        1.0 ms       72.9 us         9.6 ms   (52 allocation stalls)
```

- **Serial and Parallel** stop the world for the whole collection: long pauses grow with the heap. Parallel uses all cores and has the best throughput on large batch jobs, here less so because of the old-generation churn.
- **G1** (the default) collects in regions and aims for a pause goal (`MaxGCPauseMillis`, default 200 ms): short pauses and the best total time here.
- **ZGC** does almost everything concurrently: its pauses never exceeded 0.03 ms. But the longest request still took 9.6 ms, because the heap was too small for the allocation rate and threads hit **allocation stalls**, waiting for ZGC to free memory. Concurrent collectors need **headroom**: more heap or less allocation. A pause log alone would have hidden this; the request latency did not.

| Collector | Pick when |
|---|---|
| G1 | Default for services: balanced latency and throughput, heaps from hundreds of MB to tens of GB |
| ZGC (generational) | Tail latency matters most, heaps large, CPU and memory headroom available |
| Parallel | Batch and throughput jobs where pauses do not matter |
| Serial | Tiny heaps, single CPU, CLI tools (JDK 27 makes G1 the default even there, JEP 523) |
| Shenandoah | Low-pause alternative available in OpenJDK builds such as Corretto and Temurin |

```mermaid
flowchart TD
    %% narration: If pauses do not matter, use Parallel for throughput. If they do, start with G1. If G1 cannot meet the tail
    %% narration: latency goal after sizing the heap and reducing allocation, try ZGC with enough heap headroom to avoid allocation stalls.
    Q{"do pauses matter?"} -->|no, batch| P["Parallel"]
    Q -->|yes| G["G1, set heap size"]
    G --> T{"meets p99 goal?"}
    T -->|yes| D["done, keep flags minimal"]
    T -->|no| A["reduce allocation, check promotion"]
    A --> T2{"meets goal now?"}
    T2 -->|yes| D
    T2 -->|no| Z["ZGC with heap headroom, watch allocation stalls"]
```

## Tuning order

1. **Heap size** first: `-Xmx` (or `MaxRAMPercentage` in containers), with `-Xms` equal for services so the heap does not resize under load. Live set after full collection times 3 to 4 is a reasonable start for G1.
2. **Pause goal** for G1 (`-XX:MaxGCPauseMillis`) if the default does not fit; lower goals cost throughput.
3. **Reduce allocation and promotion** ([lesson 4](04-allocation-and-gc-pressure.md)).
4. **Switch collector** only with evidence.
5. Leave the many other flags alone unless a GC log shows a specific problem (for example humongous allocations in G1: objects over half a region, fixed with a larger `G1HeapRegionSize` or smaller objects).

Always log: `-Xlog:gc*:file=gc.log:time,uptime:filecount=5,filesize=20m`. Look for pause times, frequency, heap after GC (the live set trend), `To-space exhausted` or `Full GC` in G1, and `Allocation Stall` in ZGC.

## Interview angle

??? question "G1 or ZGC?"
    G1 by default: good balance, region-based, pause goal. ZGC when tail latency is critical and you can afford more heap and CPU: its pauses are sub-millisecond, but it needs headroom, or threads stall on allocation. In the observed run ZGC's pauses stayed under 0.03 ms but allocation stalls still produced a 9.6 ms request.

??? question "How would you approach GC tuning?"
    Turn on GC logging, measure pauses, frequency and live set under real load. Size the heap from the live set, set Xms equal to Xmx, keep the default collector and pause goal unless the logs show a problem, reduce allocation in the top sites, and only then change collector or advanced flags, one at a time with re-measurement.
