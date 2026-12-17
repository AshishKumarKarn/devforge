---
level: Staff
objectives:
  - Explain why wall clocks cannot order events
  - Use Lamport clocks, vector clocks and hybrid clocks
  - Design globally unique, sortable IDs
prereqs: [hld/07-distributed-systems/index.md]
related: [hld/07-distributed-systems/consistency-models.md, core-java/13-java-memory-model/happens-before.md, hld/14-famous-system-designs/url-shortener.md]
refs: [lamport, spanner, dynamo, api-time]
---
# Time, clocks and ordering

## Why time is difficult

Each machine has its own quartz clock. Typical drift is some tens of ppm, which amounts to seconds per day without correction. NTP corrects to milliseconds under good conditions, and more badly under bad ones, and may set the clock **backwards**. So two timestamps from different machines that are 5 ms apart say nothing about which event was first.

| Clock | Property | Use |
|---|---|---|
| Wall clock (`Instant.now()`) | comparable across machines, approximately; can jump | display, TTL, logs |
| Monotonic (`System.nanoTime()`) | never goes back; meaningful only within one process | durations, timeouts |
| Logical | order without time | causality, versions |

**Last write wins with wall clocks loses data**: if node B's clock is 200 ms fast, its older value beats newer writes from A for 200 ms.

## Lamport clocks

Each node has a counter: increment on every event, attach on sending, on receipt set `max(own, received) + 1`.

```mermaid
sequenceDiagram
    participant A
    participant B
    participant C
    Note over A: a1 = 1
    A->>B: message, 1
    Note over B: b1 = max(0, 1) + 1 = 2
    Note over C: c1 = 1, independent
    B->>C: message, 2
    Note over C: c2 = max(1, 2) + 1 = 3
```

If X happened before Y, then `L(X) < L(Y)`. **The converse is not true**: a1 and c1 are independent. With the node ID as tie-breaker you get a total order consistent with causality.

## Vector clocks

One counter **per node**. X is before Y if all components are less than or equal and at least one is smaller. If neither holds, the events are **concurrent**, which is precisely what conflict detection needs.

```java title="VectorClock.java"
import java.util.*;

public class VectorClock {
    enum Order { BEFORE, AFTER, EQUAL, CONCURRENT }
    static Order compare(Map<String, Integer> a, Map<String, Integer> b) {
        boolean less = false, more = false;
        var nodes = new TreeSet<>(a.keySet()); nodes.addAll(b.keySet());
        for (String n : nodes) {
            int x = a.getOrDefault(n, 0), y = b.getOrDefault(n, 0);
            less |= x < y; more |= x > y;
        }
        return less && more ? Order.CONCURRENT : less ? Order.BEFORE : more ? Order.AFTER : Order.EQUAL;
    }
    public static void main(String[] args) {
        System.out.println(compare(Map.of("A", 1), Map.of("A", 2, "B", 1)));
        System.out.println(compare(Map.of("A", 2), Map.of("A", 1, "B", 1)));
    }
}
```

```text title="Output"
BEFORE
CONCURRENT
```

They grow with the number of writers, so systems limit them to replicas and not clients.

## Hybrid logical clocks and TrueTime

**HLC** combines wall-clock time with a logical counter. Timestamps remain close to real time, respect causality and fit into 64 bits. CockroachDB and others use them.

**TrueTime** (Spanner) returns an *interval* `[earliest, latest]` with guaranteed bounds, based on GPS and atomic clocks. Before a commit becomes visible, Spanner waits until the uncertainty has passed. This gives real-time order across the world at the price of a few milliseconds. The lesson: **treat uncertainty explicitly** instead of ignoring it.

## Unique, sortable IDs

| Scheme | Size | Sortable | Coordination | Remark |
|---|---|---|---|---|
| Database sequence | 64 bit | yes | central | reveals volumes; single point |
| UUIDv4 | 128 | no | none | bad locality in B+ trees |
| **UUIDv7** | 128 | by ms | none | good default |
| **Snowflake style** | 64 | by ms | machine ID | compact |
| Range allocation | 64 | roughly | rarely | gaps on failure |

Snowflake layout: 1 bit unused, 41 bits milliseconds (69 years), 10 bits machine (1,024), 12 bits sequence (4,096 per ms).

```java title="Snowflake.java"
import java.util.function.LongSupplier;

public class Snowflake {
    private static final long EPOCH = 1_735_689_600_000L;       // 2025-01-01T00:00:00Z
    private final long machine;
    private final LongSupplier clock;
    private long last = -1, seq;

    public Snowflake(long machine, LongSupplier clock) {
        if (machine < 0 || machine > 1023) throw new IllegalArgumentException("machine id");
        this.machine = machine; this.clock = clock;
    }
    public synchronized long next() {
        long now = clock.getAsLong();
        if (now < last) throw new IllegalStateException("clock moved back by " + (last - now) + " ms");
        seq = now == last ? (seq + 1) & 4095 : 0;
        if (now == last && seq == 0) while ((now = clock.getAsLong()) <= last) Thread.onSpinWait();
        last = now;
        return (now - EPOCH) << 22 | machine << 12 | seq;
    }
    public static void main(String[] args) {
        var ids = new Snowflake(7, () -> EPOCH + 1000);
        long a = ids.next(), b = ids.next();
        System.out.println(a + " " + (b - a) + " machine " + (a >> 12 & 1023));
    }
}
```

```text title="Output"
4194332672 1 machine 7
```

Critical points: what if the clock goes back (wait if slightly, refuse if more)? Who assigns machine IDs without duplicates (lease in etcd, or the StatefulSet ordinal)? Sortable IDs also reveal creation time and volume, so do not use them as secrets.

## Interview questions

??? question "Can you order events from different servers by timestamp?"
    Only with a margin for uncertainty. For causal order use a sequencer (one partition), Lamport or hybrid clocks. For analysis over minutes, wall clocks suffice.

??? question "How do you implement a timeout correctly?"
    With the monotonic clock. For a distributed deadline, transmit the *remaining duration*, not an absolute time, as gRPC does.

??? question "Why does Snowflake order only roughly?"
    Between machines, clocks differ, so IDs within some milliseconds can be reversed. Within a machine they increase strictly. For a feed this is sufficient, for bookkeeping it is not.

## Exercises

1. Assign Lamport and vector clocks to a sequence of six events on three nodes. Which are concurrent?
2. How does the bit layout change for 10,000 machines? What do you give up?

## Summary

Wall clocks measure approximately and jump. Durations use monotonic time, causality uses logical clocks, global order uses a sequencer or bounded uncertainty. Choose IDs consciously for order, size and what they reveal.
