---
level: Senior
priority: critical
summary: Auto-increment, UUIDv4 and UUIDv7, ULID, Snowflake IDs and ticket servers, with a working Snowflake generator and the clock problems it must handle.
objectives:
  - Compare ID schemes by uniqueness, ordering, size, coordination and index friendliness
  - Implement a Snowflake-style generator and handle clock regressions and sequence overflow
  - Choose an ID scheme for a given system
related: [hld/14-famous-system-designs/url-shortener.md, hld/00-foundations/06-storage-engines/06-b-trees.md, hld/00-foundations/09-time-and-ordering/01-physical-clocks.md]
refs: [snowflake, rfc9562, ulid, ddia]
---
# Unique ID generation

## Requirements

Every order, message, tweet and file needs an ID. In a distributed system the requirements pull in different directions:

| Requirement | Why |
|---|---|
| **Unique** without coordination | no single point of failure or bottleneck |
| **Roughly time-ordered** | new rows append to the end of B-tree indexes; sorting by ID is sorting by time |
| **Compact** | 64-bit integers are cheaper in indexes, foreign keys and caches than 128-bit values or strings |
| **Not guessable** (sometimes) | public IDs that reveal volume or allow enumeration are a privacy and security issue |

## The options

| Scheme | Size | Ordered | Coordination | Notes |
|---|---|---|---|---|
| Database auto-increment | 64 bits | yes | one database | simple; a bottleneck and single point of failure at scale; reveals volume |
| Ticket server or ID ranges | 64 bits | per range | central service hands out **blocks** of IDs (for example 1,000 at a time) | coordination is rare; ranges make IDs only roughly ordered |
| **UUIDv4** | 128 bits | **no**, random | none | random inserts scatter across B-tree pages: page splits, poor cache use |
| **UUIDv7** (RFC 9562) | 128 bits | yes, millisecond timestamp first | none | the modern default for 128-bit IDs: unique and index-friendly |
| **ULID** | 128 bits, 26-character string | yes | none | similar idea to UUIDv7, Crockford base-32 text |
| **Snowflake** | 64 bits | yes, roughly | worker IDs assigned once | compact, time-ordered, very fast |

## Snowflake

Twitter's Snowflake, released in 2010, composes a 64-bit ID from:

```text
| 1 bit unused | 41 bits: ms since custom epoch | 10 bits: machine id | 12 bits: sequence |
   sign = 0      ~69 years of milliseconds          1,024 machines        4,096 per ms per machine
```

Each worker can create up to **4,096 IDs per millisecond** (about 4 million per second) without talking to anyone. IDs sort by time across machines to within clock skew, so they are "k-sorted": roughly, not strictly, ordered.

```java title="SnowflakeDemo.java"
import java.util.*;
import java.util.function.LongSupplier;

public class SnowflakeDemo {
    static final long EPOCH = 1_735_689_600_000L;            // 2025-01-01T00:00:00Z, a custom epoch
    static final int MACHINE_BITS = 10, SEQUENCE_BITS = 12;
    static final long MAX_SEQUENCE = (1L << SEQUENCE_BITS) - 1;

    private final long machineId;
    private final LongSupplier clock;
    private long lastMillis = -1, sequence = 0;

    SnowflakeDemo(long machineId, LongSupplier clock) {
        if (machineId < 0 || machineId >= (1L << MACHINE_BITS)) throw new IllegalArgumentException("machine id");
        this.machineId = machineId; this.clock = clock;
    }

    synchronized long nextId() {
        long now = clock.getAsLong();
        if (now < lastMillis)                                   // clock moved backwards (NTP step, VM migration)
            throw new IllegalStateException("clock moved back " + (lastMillis - now) + " ms; refusing to issue IDs");
        if (now == lastMillis) {
            sequence = (sequence + 1) & MAX_SEQUENCE;
            if (sequence == 0) {                                // 4,096 IDs used this millisecond: wait for the next
                while ((now = clock.getAsLong()) <= lastMillis) { }
            }
        } else sequence = 0;
        lastMillis = now;
        return ((now - EPOCH) << (MACHINE_BITS + SEQUENCE_BITS)) | (machineId << SEQUENCE_BITS) | sequence;
    }

    static String decode(long id) {
        long seq = id & MAX_SEQUENCE;
        long machine = (id >>> SEQUENCE_BITS) & ((1L << MACHINE_BITS) - 1);
        long millis = (id >>> (MACHINE_BITS + SEQUENCE_BITS)) + EPOCH;
        return "time=" + java.time.Instant.ofEpochMilli(millis) + " machine=" + machine + " seq=" + seq;
    }

    public static void main(String[] args) {
        long[] fakeNow = {1_766_000_000_000L};                  // a fixed instant in December 2025
        SnowflakeDemo gen = new SnowflakeDemo(42, () -> fakeNow[0]);
        long a = gen.nextId(), b = gen.nextId();
        fakeNow[0] += 1;
        long c = gen.nextId();
        for (long id : new long[] {a, b, c}) System.out.println(id + "  " + decode(id));
        System.out.println("sorted by time: " + (a < b && b < c));

        int issued = 0;
        long[] reads = {0};                                     // clock advances 1 ms every 5,000 reads
        long start = fakeNow[0] + 1;
        SnowflakeDemo burst = new SnowflakeDemo(7, () -> start + reads[0]++ / 5_000);
        Set<Long> ids = new HashSet<>();
        for (int i = 0; i < 10_000; i++) if (ids.add(burst.nextId())) issued++;
        System.out.println("10,000 IDs in a burst, unique: " + issued);

        fakeNow[0] -= 5;                                        // simulate an NTP step backwards
        try { gen.nextId(); } catch (IllegalStateException e) { System.out.println(e.getMessage()); }
    }
}
```

```text title="Output"
127131031961772032  time=2025-12-17T19:33:20Z machine=42 seq=0
127131031961772033  time=2025-12-17T19:33:20Z machine=42 seq=1
127131031965966336  time=2025-12-17T19:33:20.001Z machine=42 seq=0
sorted by time: true
10,000 IDs in a burst, unique: 10000
clock moved back 5 ms; refusing to issue IDs
```

### What can go wrong

| Problem | Handling |
|---|---|
| **Clock moves backwards** (NTP step, VM migration) | refuse to issue IDs (or wait) until the clock passes the last timestamp; run NTP in slewing mode; alert |
| **Sequence exhausted** within a millisecond | wait for the next millisecond, as above |
| **Duplicate machine IDs** | assign worker IDs from a coordination service (ZooKeeper, etcd) or from the deployment (StatefulSet ordinal), and lease them |
| Epoch runs out | 41 bits of milliseconds last about 69 years from the chosen epoch |
| IDs leak information | the timestamp and machine are decodable; do not use Snowflake IDs where creation time is secret |

## Choosing

- **Internal primary keys in one database**: auto-increment or UUIDv7.
- **Distributed system, 64-bit IDs, high rate**: Snowflake-style (Discord, Instagram and others published their own variants).
- **Client-generated IDs** (offline mobile, idempotency): UUIDv7 or ULID.
- **Public, unguessable identifiers** (share links, password reset tokens): random, with enough entropy; never sequential.
- **Short URLs**: a counter or a range allocator encoded in base 62, see the [URL shortener](../../14-famous-system-designs/url-shortener.md).

## Engineering scenario

An events table with UUIDv4 primary keys in MySQL InnoDB grew to 2 billion rows. Insert throughput fell steadily because each insert went to a random leaf page of the clustered index, and the working set no longer fitted in the buffer pool. New tables switched to UUIDv7, which kept the same column type and client-side generation; inserts now append to the right edge of the index, and throughput returned to its early levels.

## Common mistakes

- UUIDv4 as the clustered key of a large, insert-heavy table.
- Snowflake without handling clock regression.
- Hard-coded worker IDs copied between instances.
- Sequential public IDs that reveal business volume or allow enumeration.

## Interview questions

??? question "Design a distributed unique ID generator."
    Snowflake-style 64-bit IDs: timestamp in milliseconds since a custom epoch, a worker ID assigned once from a coordination service, and a per-millisecond sequence; no per-request coordination, roughly time-ordered. Handle clock regression and sequence exhaustion by waiting or refusing. **Follow-up:** "Why not UUIDs?" 128 bits and, for UUIDv4, random order that hurts B-tree indexes; UUIDv7 solves the order problem if 128 bits are acceptable.

??? question "Why does ID ordering matter for databases?"
    Time-ordered keys append to the right side of B-tree indexes, keeping inserts in a few hot, cached pages; random keys cause page splits and random I/O across the whole index.

## Exercises

1. Change the bit layout to support 8,192 machines. What do you give up?
2. Design worker-ID assignment for a Kubernetes deployment that scales between 5 and 500 pods.

## Summary

Pick IDs for uniqueness, order, size and secrecy. UUIDv7 and ULID give coordination-free, time-ordered 128-bit IDs; Snowflake gives 64-bit, time-ordered IDs with a one-time worker assignment, but must handle clock regression and sequence overflow. Never expose sequential IDs where enumeration matters.
