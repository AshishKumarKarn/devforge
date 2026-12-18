---
level: Senior
summary: Choosing between time or size retention and log compaction, how the log cleaner keeps the newest record per key, tombstones and delete.retention.ms, why the active segment is never cleaned, compacted topics as tables (shown by a runnable simulation), and tiered storage for long retention.
objectives:
  - Choose a cleanup policy for a topic from how it will be read
  - Explain how compaction and tombstones work and their timing guarantees
  - Use compacted topics to rebuild state and know their limits
related: [kafka/01-the-log-partitions-and-keys.md, kafka/07-kafka-streams.md, hld/00-foundations/04-building-blocks/04-kafka-internals.md]
refs: [kafka-design44, kafka-topic42]
---
# Retention and compaction

## Two cleanup policies

| `cleanup.policy` | Keeps | Use for |
|---|---|---|
| `delete` (default) | everything newer than `retention.ms` (7 days) or within `retention.bytes` (unlimited) per partition | event streams: clicks, orders, logs |
| `compact` | at least the newest record for every key | state: the current profile per user, configuration, changelogs |
| `compact,delete` | newest per key, and nothing older than the retention time | state that may expire |

Time retention was covered in [the log lesson](01-the-log-partitions-and-keys.md): whole closed segments are deleted once their newest record is older than the limit.

## How compaction works

```mermaid
sequenceDiagram
    autonumber
    participant LC as Log cleaner thread
    participant D as Dirty segments
    participant C as Cleaned segments
    LC->>LC: pick the partition with the highest dirty ratio above min.cleanable.dirty.ratio
    LC->>D: scan the dirty part, build a map from key to newest offset
    LC->>C: copy records that are still the newest for their key
    Note over LC,C: older values of a key are dropped, offsets keep their gaps
    LC->>C: drop tombstones older than delete.retention.ms
    LC->>LC: swap the new segment files in
    Note over D: the active segment is never touched, so recent duplicates remain until it rolls
```

```java title="CompactionSim.java"
import java.util.*;

/** Log compaction: keep the newest record per key in the cleaned part of the log; tombstones remove a key, then disappear. */
public class CompactionSim {
    record Rec(long offset, String key, String value, long time) {}     // value null = tombstone

    static List<Rec> compact(List<Rec> log, long activeSegmentStart, long now, long deleteRetentionMs) {
        Map<String, Long> latest = new HashMap<>();
        for (Rec r : log) if (r.offset() < activeSegmentStart) latest.put(r.key(), r.offset());
        List<Rec> out = new ArrayList<>();
        for (Rec r : log) {
            boolean inActive = r.offset() >= activeSegmentStart;          // the active segment is never cleaned
            boolean newest = latest.get(r.key()) != null && latest.get(r.key()) == r.offset();
            boolean expiredTombstone = r.value() == null && now - r.time() > deleteRetentionMs;
            if (inActive || newest && !expiredTombstone) out.add(r);
        }
        return out;   // offsets are kept: compaction leaves gaps, it never renumbers
    }

    static void print(String title, List<Rec> log) {
        StringJoiner j = new StringJoiner("  ");
        for (Rec r : log) j.add(r.offset() + ":" + r.key() + "=" + (r.value() == null ? "null" : r.value()));
        System.out.println(title + " (" + log.size() + ")  " + j);
    }

    public static void main(String[] args) {
        List<Rec> log = new ArrayList<>();
        String[][] writes = {{"u1", "Asha, Pune"}, {"u2", "Ravi, Delhi"}, {"u1", "Asha, Mumbai"}, {"u3", "Meera, Goa"},
                             {"u2", null}, {"u1", "Asha, Bengaluru"}, {"u3", "Meera, Kochi"}, {"u4", "Dev, Pune"}};
        for (int i = 0; i < writes.length; i++) log.add(new Rec(i, writes[i][0], writes[i][1], i * 1_000L));
        print("before", log);
        long activeStart = 6;   // offsets 6 and 7 are in the active segment
        print("after compaction, tombstone kept", compact(log, activeStart, 10_000, 86_400_000));
        print("after delete.retention.ms passes ", compact(log, activeStart, 100_000_000, 86_400_000));
        Map<String, String> state = new TreeMap<>();
        for (Rec r : compact(log, activeStart, 100_000_000, 86_400_000)) { if (r.value() == null) state.remove(r.key()); else state.put(r.key(), r.value()); }
        System.out.println("state rebuilt by replaying the compacted log: " + state);
    }
}
```

```text title="Output"
before (8)  0:u1=Asha, Pune  1:u2=Ravi, Delhi  2:u1=Asha, Mumbai  3:u3=Meera, Goa  4:u2=null  5:u1=Asha, Bengaluru  6:u3=Meera, Kochi  7:u4=Dev, Pune
after compaction, tombstone kept (5)  3:u3=Meera, Goa  4:u2=null  5:u1=Asha, Bengaluru  6:u3=Meera, Kochi  7:u4=Dev, Pune
after delete.retention.ms passes  (4)  3:u3=Meera, Goa  5:u1=Asha, Bengaluru  6:u3=Meera, Kochi  7:u4=Dev, Pune
state rebuilt by replaying the compacted log: {u1=Asha, Bengaluru, u3=Meera, Kochi, u4=Dev, Pune}
```

Read the output carefully:

- `u3` still has two records: one in the cleaned part and one in the **active segment**. Compaction guarantees *at least* the newest value per key, not *only* the newest. Consumers must expect several values per key and keep the last.
- A **tombstone** (a record with a `null` value) deletes a key. It is kept for `delete.retention.ms` (1 day by default) so that consumers that are behind still see the delete; then it disappears too.
- Offsets never change. A compacted partition has gaps, so code must never assume `offset + 1` exists.
- Replaying the compacted log from the beginning rebuilds the **current state**: that is how Kafka Streams restores state stores and how `__consumer_offsets` works.

Timing knobs: `min.cleanable.dirty.ratio` (0.5) waits until half the log is uncleaned, so compaction is lazy; `min.compaction.lag.ms` keeps records uncompacted for a minimum time; `max.compaction.lag.ms` forces cleaning within a maximum time, useful when compaction is used to delete personal data on request.

## Compacted topics as tables

A compacted topic keyed by entity id is a **changelog**: a table you can rebuild by reading it. Uses:

- Reference data that many services cache locally (products, prices, feature flags), loaded on startup.
- Kafka Streams state store changelogs and `KTable` sources ([Streams lesson](07-kafka-streams.md)).
- Connect's own configuration and offset topics.

Limits: no secondary indexes or queries; a full rebuild reads the whole compacted topic; very large values belong elsewhere.

## Tiered storage

With **tiered storage** (KIP-405, production-ready since Kafka 3.9), closed segments are copied to object storage and deleted from broker disks after `local.retention.ms`, while `retention.ms` still governs the total. Brokers keep only recent data locally, so long retention (months, years) no longer means huge disks, and replacing a broker copies far less data. Reads of old data are slower and come from the remote tier.

## Engineering scenario

A team stored user profiles in a compacted topic and implemented "delete my account" by producing a tombstone. An audit found the profile still readable on disk two weeks later: the topic had little traffic, the dirty ratio never reached 0.5, and the segment holding the profile had not rolled. Setting `max.compaction.lag.ms` to 1 day and `segment.ms` to 1 day bounded the time to physical deletion.

## Common mistakes

- Expecting a compacted topic to contain exactly one record per key.
- Producing tombstones without keys, or compacted records without keys (rejected by the broker).
- Assuming contiguous offsets.
- Using compaction for privacy deletion without bounding the compaction lag.
- Infinite retention on a `delete` topic without tiered storage, then running out of disk.

## Interview questions

??? question "What is log compaction?"
    A cleanup policy that retains at least the newest record for each key and removes older ones, so the topic holds the latest state per key. A `null` value (tombstone) deletes the key after `delete.retention.ms`.

??? question "Why can a compacted topic still contain duplicates for a key?"
    The active segment is never cleaned, and cleaning only runs when the dirty ratio passes `min.cleanable.dirty.ratio`. Compaction is a background, eventual process.

## Exercises

1. Add `max.compaction.lag.ms` to `CompactionSim`: force records older than it to be compacted even inside a segment that would otherwise wait.
2. Which cleanup policy fits: payment events kept for audit for 7 years; the latest exchange rate per currency; session state that expires after 30 days?

## Summary

`delete` keeps a time or size window; `compact` keeps at least the newest record per key, removes deleted keys via tombstones after `delete.retention.ms`, never cleans the active segment and never renumbers offsets. Compacted topics act as rebuildable tables. Tiered storage makes long retention affordable.
