---
level: Intermediate
priority: critical
summary: What a topic really is on disk, partitions as ordered append-only logs, how a key picks a partition (murmur2, verified against the Java client), why adding partitions breaks key order, hot keys, segments, sparse offset indexes and time retention, with runnable models.
objectives:
  - Explain topics, partitions, offsets and segments precisely
  - Predict which partition a key lands on and what changes when partitions are added
  - Explain how a broker finds an offset quickly and how retention deletes data
related: [hld/00-foundations/04-building-blocks/04-kafka-internals.md, hld/00-foundations/04-building-blocks/04-kafka-sizing-and-limits.md, kafka/02-producers-batching-acks-and-idempotence.md]
refs: [kafka-design44, kafka-producer44, kafka-topic42]
---
# The log, partitions and keys

## A topic is a set of logs

A **topic** is a name. The data lives in its **partitions**, and each partition is an **append-only log**: records are only ever added at the end, each gets the next **offset** (0, 1, 2, ...), and nothing is updated in place.

```mermaid
flowchart LR
    P["producers"] --> T0["orders partition 0: offsets 0 to 8,412"]
    P --> T1["orders partition 1: offsets 0 to 9,107"]
    P --> T2["orders partition 2: offsets 0 to 7,960"]
    T0 --> C["consumers read each partition in offset order"]
    T1 --> C
    T2 --> C
```

Three facts follow from that shape and explain most of Kafka's behaviour:

- **Order exists only within a partition.** Offsets in different partitions are unrelated numbers.
- **Reading does not remove anything.** A consumer just remembers an offset; ten consumer groups can read the same data at their own pace, and a group can rewind.
- **The partition is the unit of parallelism.** Within one consumer group, one partition is read by at most one consumer, so the partition count caps the group's parallelism.

## How a key chooses a partition

For a record with a key, the Java producer's default partitioner computes `murmur2(keyBytes)`, clears the sign bit, and takes the remainder by the partition count. Records with the same key therefore go to the same partition and stay in order. Records **without** a key are spread by the built-in "sticky" partitioner: it fills a batch for one partition, then moves on, and since Kafka 3.3 it adapts to slow brokers (`partitioner.adaptive.partitioning.enable` is `true` by default in 4.4.0).

The program below reimplements the hash. Before publishing, it was checked against the client's own `Utils.murmur2` from `kafka-clients` 4.4.0 on 200,000 keys, with zero mismatches.

```java title="KeyPartitioner.java"
import java.nio.charset.StandardCharsets;
import java.util.*;

/** The default partitioner for keyed records: positive(murmur2(keyBytes)) % partitions, the same function the Java client uses. */
public class KeyPartitioner {
    static int murmur2(byte[] data) {
        int length = data.length, seed = 0x9747b28c, m = 0x5bd1e995, r = 24;
        int h = seed ^ length, length4 = length / 4;
        for (int i = 0; i < length4; i++) {
            int i4 = i * 4;
            int k = (data[i4] & 0xff) + ((data[i4 + 1] & 0xff) << 8) + ((data[i4 + 2] & 0xff) << 16) + ((data[i4 + 3] & 0xff) << 24);
            k *= m; k ^= k >>> r; k *= m;
            h *= m; h ^= k;
        }
        switch (length % 4) {
            case 3: h ^= (data[(length & ~3) + 2] & 0xff) << 16;
            case 2: h ^= (data[(length & ~3) + 1] & 0xff) << 8;
            case 1: h ^= data[length & ~3] & 0xff; h *= m;
        }
        h ^= h >>> 13; h *= m; h ^= h >>> 15;
        return h;
    }

    static int partition(String key, int partitions) {
        return (murmur2(key.getBytes(StandardCharsets.UTF_8)) & 0x7fffffff) % partitions;
    }

    public static void main(String[] args) {
        List<String> keys = List.of("order-1001", "order-1002", "order-1003", "customer-42", "customer-43");
        for (String k : keys) System.out.printf("%-12s -> partition %d of 6, partition %d of 12%n", k, partition(k, 6), partition(k, 12));

        // Adding partitions moves keys: per-key ordering across the change is lost.
        int moved = 0, total = 100_000;
        for (int i = 0; i < total; i++) if (partition("order-" + i, 6) != partition("order-" + i, 8)) moved++;
        System.out.printf("going from 6 to 8 partitions moves %.1f%% of keys%n", 100.0 * moved / total);

        // A hot key: one customer produces 30% of traffic, so one partition gets far more than its share.
        int[] load = new int[6];
        Random rnd = new Random(1);
        for (int i = 0; i < total; i++) load[partition(rnd.nextDouble() < 0.3 ? "customer-7" : "customer-" + rnd.nextInt(5_000), 6)]++;
        System.out.println("records per partition with one hot key: " + Arrays.toString(load));
    }
}
```

```text title="Output"
order-1001   -> partition 0 of 6, partition 6 of 12
order-1002   -> partition 0 of 6, partition 0 of 12
order-1003   -> partition 4 of 6, partition 4 of 12
customer-42  -> partition 3 of 6, partition 9 of 12
customer-43  -> partition 5 of 6, partition 11 of 12
going from 6 to 8 partitions moves 74.9% of keys
records per partition with one hot key: [11916, 41677, 11291, 11903, 12091, 11122]
```

Two lessons from the output:

1. **Adding partitions remaps most keys.** Going from 6 to 8 moved about three quarters of them. Records for `order-1001` written before the change sit in one partition, records after it in another, and a consumer can process the new ones first. If per-key order matters, choose the partition count up front (over-provision), or create a new topic and migrate.
2. **One hot key overloads one partition**, and therefore one consumer, no matter how many partitions exist. Fixes: a finer key (`customer-7:order-123` when per-order order is enough), or a dedicated topic for the heavy tenant.

## Segments and the offset index

A partition is a directory of **segment** files. Each segment is named after its first offset, for example `00000000000000004000.log`, with an `.index` (offset to byte position) and a `.timeindex` (timestamp to offset) beside it. Only the newest segment, the **active** one, is written to.

```mermaid
sequenceDiagram
    autonumber
    participant C as Consumer
    participant B as Broker
    participant S as Segment files
    C->>B: fetch partition 0 from offset 4123
    B->>B: segment with the greatest base offset not above 4123, file 4000
    B->>S: look up 4123 in 4000.index
    Note over B,S: the index is sparse, one entry about every 4 KiB of log, so it fits in memory
    S-->>B: nearest entry at or below, offset 4119 at byte 29750
    B->>S: read the log from byte 29750, skip to offset 4123
    S-->>B: record batches
    B-->>C: batches sent from the page cache, often with zero copy
```

```java title="SegmentedLog.java"
import java.util.*;

/** A partition on disk: append-only segments named by base offset, a sparse offset index per segment, retention by whole segment. */
public class SegmentedLog {
    record Entry(long offset, int position) {}
    static final class Segment {
        final long baseOffset; int bytes = 0; long lastOffset; long maxTimestamp;
        final List<Entry> index = new ArrayList<>();          // sparse: one entry per indexIntervalBytes
        int bytesSinceIndex = Integer.MAX_VALUE;
        Segment(long baseOffset) { this.baseOffset = baseOffset; }
    }

    final NavigableMap<Long, Segment> segments = new TreeMap<>();
    final int segmentBytes, indexIntervalBytes;
    long nextOffset = 0;

    SegmentedLog(int segmentBytes, int indexIntervalBytes) { this.segmentBytes = segmentBytes; this.indexIntervalBytes = indexIntervalBytes; }

    long append(int recordBytes, long now) {
        Segment active = segments.isEmpty() ? null : segments.lastEntry().getValue();
        if (active == null || active.bytes + recordBytes > segmentBytes) {      // roll a new segment
            active = new Segment(nextOffset);
            segments.put(nextOffset, active);
        }
        if (active.bytesSinceIndex >= indexIntervalBytes) { active.index.add(new Entry(nextOffset, active.bytes)); active.bytesSinceIndex = 0; }
        active.maxTimestamp = Math.max(active.maxTimestamp, now);
        active.bytes += recordBytes; active.bytesSinceIndex += recordBytes; active.lastOffset = nextOffset;
        return nextOffset++;
    }

    /** Find offset: floor segment by base offset, then floor index entry, then scan forward from that byte position. */
    String locate(long offset) {
        Map.Entry<Long, Segment> e = segments.floorEntry(offset);
        if (e == null || offset > e.getValue().lastOffset) return "offset " + offset + " out of range";
        Segment s = e.getValue();
        Entry start = s.index.get(0);
        for (Entry en : s.index) if (en.offset() <= offset) start = en;
        return String.format("offset %d: segment %020d.log, index says start at byte %d (offset %d), scan %d records",
            offset, s.baseOffset, start.position(), start.offset(), offset - start.offset());
    }

    /** Time retention: a closed segment goes when its NEWEST record is older than the cutoff. Never part of a segment, never the active one. */
    int deleteOlderThan(long cutoff) {
        int removed = 0;
        Iterator<Segment> it = segments.values().iterator();
        while (it.hasNext()) {
            Segment s = it.next();
            if (s == segments.lastEntry().getValue()) break;
            if (s.maxTimestamp < cutoff) { it.remove(); removed++; }
        }
        return removed;
    }

    public static void main(String[] args) {
        SegmentedLog log = new SegmentedLog(1_000_000, 4_096);   // tiny segments so the example rolls; the default segment.bytes is 1 GiB
        for (int i = 0; i < 20_000; i++) log.append(250, i / 1_000);   // 250-byte records, timestamps 0 to 19
        System.out.println("segments: " + log.segments.size() + ", index entries in first segment: " + log.segments.firstEntry().getValue().index.size());
        System.out.println(log.locate(0));
        System.out.println(log.locate(4_123));
        System.out.println(log.locate(19_999));
        System.out.println("retention removed " + log.deleteOlderThan(10) + " segments, earliest offset now " + log.segments.firstKey());
        System.out.println(log.locate(100));
    }
}
```

```text title="Output"
segments: 5, index entries in first segment: 236
offset 0: segment 00000000000000000000.log, index says start at byte 0 (offset 0), scan 0 records
offset 4123: segment 00000000000000004000.log, index says start at byte 29750 (offset 4119), scan 4 records
offset 19999: segment 00000000000000016000.log, index says start at byte 998750 (offset 19995), scan 4 records
retention removed 2 segments, earliest offset now 8000
offset 100 out of range
```

- **Lookups are cheap** because the segment is found by binary search on base offsets and the index narrows the scan to a few kilobytes (`index.interval.bytes` is 4096 by default).
- **Retention deletes whole closed segments.** A segment goes only when its *newest* record is older than `retention.ms` (7 days by default), so data can live up to one segment's span longer than the setting. The active segment is never deleted; `segment.ms` (7 days) and `segment.bytes` (1 GiB) decide when it rolls.
- A consumer asking for a deleted offset gets "out of range", and its `auto.offset.reset` decides what happens (in the next lessons).

The [HLD internals page](../hld/00-foundations/04-building-blocks/04-kafka-internals.md) covers the broker architecture and the page cache; the [sizing page](../hld/00-foundations/04-building-blocks/04-kafka-sizing-and-limits.md) covers partition counts and record size limits.

## Engineering scenario

An order service keys events by `orderId`. Traffic doubles, and the team raises the topic from 12 to 24 partitions on a Friday. Over the weekend, shipping occasionally processes `OrderCancelled` before `OrderPlaced` for the same order: in-flight orders had earlier events in the old partition and later events in the new one, and the consumers of the two partitions ran at different speeds. The fix was a consumer that tolerates out-of-order events for one order during the transition (a version number on each event, ignoring older versions); the lesson was to size partitions for two to three years of growth at creation time.

## Common mistakes

- Expecting order across partitions, or across keys.
- Using a low-cardinality key (country, status), which leaves most partitions idle.
- Adding partitions to a keyed topic without planning for the reordering.
- Treating retention as exact: data can outlive `retention.ms` by up to a segment.
- Very many tiny partitions: each one costs file handles, memory and recovery time on the broker.

## Interview questions

??? question "How does Kafka guarantee ordering?"
    Only within a partition: records are appended and read in offset order. Records with the same key go to the same partition (murmur2 hash of the key modulo the partition count), so per-key order holds, as long as the partition count does not change and the producer is idempotent so retries cannot reorder (next lesson).

??? question "What happens to keyed data when you add partitions?"
    The modulo changes, so most keys map to a different partition from then on. Existing records stay where they are. Consumers can see a key's new records before its old ones. Kafka does not move data; plan the count up front or migrate to a new topic.

??? question "How does a broker serve a read from an arbitrary offset quickly?"
    Binary search over segment base offsets to pick the file, a lookup in that segment's sparse offset index to get a nearby byte position, then a short forward scan. Data usually comes from the OS page cache.

## Exercises

1. In `KeyPartitioner`, measure how many keys move from 6 to 12 partitions. Why is it about half, not three quarters?
2. Change `SegmentedLog` to roll segments by time as well as size (like `segment.ms`) and show retention becoming more precise.

## Summary

A topic is a set of append-only partition logs; order and parallelism are both per partition. The key's murmur2 hash picks the partition, so adding partitions reorders keyed data and hot keys overload one partition. On disk, segments with sparse indexes make reads from any offset cheap, and retention removes whole old segments.
