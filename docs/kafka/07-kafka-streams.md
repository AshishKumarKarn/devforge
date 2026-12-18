---
level: Senior
summary: Kafka Streams as a library, KStream and KTable, stateful processing with local state stores and changelog topics, tasks and scaling, event time, windows and grace periods (shown with a runnable model), a real topology compiled against kafka-streams 4.4.0 with its described sub-topology, and exactly_once_v2.
objectives:
  - Model a problem with streams, tables, joins and windows
  - Explain how state is stored, restored and scaled across instances
  - Handle out-of-order and late events with windows and grace periods
related: [kafka/05-transactions-and-exactly-once.md, kafka/06-retention-and-compaction.md, hld/08-messaging/kafka.md]
refs: [kafka-streams44, kip-447]
---
# Kafka Streams

## A library, not a cluster

Kafka Streams is a Java library inside your application. There is no separate processing cluster: you run more instances of your app to scale, and Kafka itself coordinates them through a consumer group named after `application.id`.

| Abstraction | Meaning | Example |
|---|---|---|
| `KStream` | every record is an event | orders placed |
| `KTable` | every record is the latest value for its key (an upsert); null deletes | current customer tier |
| `GlobalKTable` | a table fully copied to every instance | small reference data, country codes |

## State, tasks and changelogs

```mermaid
sequenceDiagram
    autonumber
    participant In as orders partition 3
    participant T as Task 0_3
    participant S as Local state store
    participant CL as Changelog topic partition 3
    participant Out as revenue topic
    In->>T: poll records
    T->>S: read the running total for the key and window
    T->>S: write the new total
    S->>CL: the same update, a compacted changelog
    T->>Out: emit result
    T->>T: commit offsets every commit.interval.ms
    Note over T,CL: if the instance dies, another instance takes task 0_3 and replays the changelog into a fresh store
```

- Each input partition becomes a **task**; tasks are the unit of parallelism and move between instances like partitions in a consumer group.
- State lives in local **state stores** (RocksDB by default) and is backed up to compacted **changelog** topics. Restoring a big store after a failover can take minutes; `num.standby.replicas` (default 0) keeps warm copies on other instances to make failover fast.
- Re-keying (`groupBy`, `selectKey` before a join or aggregation) creates an internal **repartition topic** so records with the new key meet in the same task.

## Event time, windows and grace

Streams aggregates by **event time** (the timestamp in the record), not arrival time. **Stream time** is the highest event time seen so far on a task. A window stays open until stream time passes its end plus the **grace period**; records for a closed window are dropped as late.

```java title="WindowedCounts.java"
import java.util.*;

/** Event-time tumbling windows with a grace period: what Kafka Streams does with out-of-order and late records. */
public class WindowedCounts {
    record Event(String key, long eventTime, long arrivalOrder) {}

    public static void main(String[] args) {
        long size = 60_000, grace = 30_000;               // 1-minute windows, 30 s grace
        Map<String, Integer> counts = new TreeMap<>();    // "key@windowStart" -> count
        long streamTime = 0;                              // the highest event time seen so far
        List<Event> input = List.of(
            new Event("store-1", 5_000, 1), new Event("store-1", 61_000, 2), new Event("store-2", 30_000, 3),
            new Event("store-1", 59_000, 4),              // out of order, still inside the grace period: counted
            new Event("store-1", 125_000, 5),             // stream time jumps to 125 s
            new Event("store-2", 40_000, 6));             // 85 s behind stream time; window [0,60) closed at 90 s: dropped
        for (Event e : input) {
            streamTime = Math.max(streamTime, e.eventTime());
            long windowStart = e.eventTime() / size * size;
            boolean closed = streamTime >= windowStart + size + grace;
            if (closed) {
                System.out.printf("event %d (%s at %ds) is late: window [%d,%d)s closed at stream time %ds, dropped%n",
                    e.arrivalOrder(), e.key(), e.eventTime() / 1000, windowStart / 1000, (windowStart + size) / 1000, streamTime / 1000);
                continue;
            }
            counts.merge(e.key() + "@" + windowStart / 1000 + "s", 1, Integer::sum);
        }
        System.out.println("counts per key and window: " + counts);
        System.out.println("final stream time: " + streamTime / 1000 + "s");
    }
}
```

```text title="Output"
event 6 (store-2 at 40s) is late: window [0,60)s closed at stream time 125s, dropped
counts per key and window: {store-1@0s=2, store-1@120s=1, store-1@60s=1, store-2@0s=1}
final stream time: 125s
```

The record at 59 s arrived after one at 61 s and was still counted in the first window, thanks to the grace period. The record at 40 s arrived when stream time was 125 s, beyond the window's end plus 30 s of grace, and was dropped. Choose grace from measured lateness: too small loses data, too large delays final results and holds more state.

## A real topology

This compiles against `kafka-streams` 4.4.0:

```java
import org.apache.kafka.common.serialization.Serdes;
import org.apache.kafka.streams.*;
import org.apache.kafka.streams.kstream.*;
import java.time.Duration;
import java.util.Properties;

public class OrderAnalytics {
    public static Topology topology() {
        StreamsBuilder b = new StreamsBuilder();

        // Table: latest customer tier per customer id, from a compacted topic.
        KTable<String, String> tiers = b.table("customer-tiers", Consumed.with(Serdes.String(), Serdes.String()));

        // Stream: orders keyed by customer id, value = amount in paise.
        KStream<String, Long> orders = b.stream("orders", Consumed.with(Serdes.String(), Serdes.Long()));

        // Enrich each order with the tier as of now (a stream-table join is a lookup, not a window).
        KStream<String, String> enriched = orders.join(tiers, (amount, tier) -> tier + ":" + amount);
        enriched.to("orders-enriched", Produced.with(Serdes.String(), Serdes.String()));

        // Revenue per customer per 5-minute window, accepting records up to 1 minute late.
        orders.groupByKey(Grouped.with(Serdes.String(), Serdes.Long()))
              .windowedBy(TimeWindows.ofSizeAndGrace(Duration.ofMinutes(5), Duration.ofMinutes(1)))
              .reduce(Long::sum, Materialized.as("revenue-5m"))
              .suppress(Suppressed.untilWindowCloses(Suppressed.BufferConfig.unbounded()))   // emit once, when final
              .toStream((windowedKey, total) -> windowedKey.key() + "@" + windowedKey.window().startTime())
              .to("revenue-5m", Produced.with(Serdes.String(), Serdes.Long()));
        return b.build();
    }

    public static void main(String[] args) {
        Properties p = new Properties();
        p.put(StreamsConfig.APPLICATION_ID_CONFIG, "order-analytics");          // also the consumer group and state topic prefix
        p.put(StreamsConfig.BOOTSTRAP_SERVERS_CONFIG, "localhost:9092");
        p.put(StreamsConfig.PROCESSING_GUARANTEE_CONFIG, StreamsConfig.EXACTLY_ONCE_V2);   // default at_least_once
        p.put(StreamsConfig.NUM_STANDBY_REPLICAS_CONFIG, 1);                     // default 0: warm copy of state for fast failover
        p.put(StreamsConfig.REPLICATION_FACTOR_CONFIG, 3);                       // internal topics

        Topology t = topology();
        System.out.println(t.describe());                                        // print and review the sub-topologies and repartitions
        KafkaStreams streams = new KafkaStreams(t, p);
        Runtime.getRuntime().addShutdownHook(new Thread(streams::close));
        streams.start();
    }
}
```

`Topology.describe()` for it, printed from the 4.4.0 jar (excerpt):

```text title="Observed: Topology.describe(), kafka-streams 4.4.0 (excerpt)"
Sub-topology: 0
  Source: KSTREAM-SOURCE-0000000003 (topics: [orders])
    --> KSTREAM-REDUCE-0000000006, KSTREAM-JOIN-0000000004
  Processor: KSTREAM-REDUCE-0000000006 (stores: [revenue-5m])
    --> KTABLE-SUPPRESS-0000000007
  Processor: KTABLE-SUPPRESS-0000000007 (stores: [KTABLE-SUPPRESS-STATE-STORE-0000000008])
  Processor: KSTREAM-JOIN-0000000004 (stores: [customer-tiers-STATE-STORE-0000000000])
    --> KSTREAM-SINK-0000000005
  Source: KSTREAM-SOURCE-0000000001 (topics: [customer-tiers])
    --> KTABLE-SOURCE-0000000002
```

- One sub-topology, because both inputs are already keyed by customer id: no repartition topic was needed. For the stream-table join, the two topics must be **co-partitioned** (same partition count and key), or Streams fails at startup.
- `suppress(untilWindowCloses)` emits each window's total once, when final, instead of an update per record. That needs the grace period to end, so results arrive later.
- Review `describe()` output in code review: unexpected repartition topics are the most common hidden cost.

## Guarantees and operations

- `processing.guarantee`: `at_least_once` by default (read from the 4.4.0 jar), commit interval 30 s. `exactly_once_v2` uses transactions ([previous lesson](05-transactions-and-exactly-once.md)) with a 100 ms default commit interval.
- Interactive queries expose state stores over your own API, so another service can ask "what is customer 42's revenue this window?" without a database.
- Upgrades that change the topology can change internal topic names; name your stores and repartition topics explicitly (`Materialized.as`, `Grouped.as`) so they stay stable.

## Engineering scenario

A fraud feature computed "payments per card in 10 minutes" with a 0 s grace period. Mobile clients buffer events when offline, so 3% of payments arrived minutes late and were silently dropped, and fraud scores were lower than reality. The team measured the lateness distribution (p99 4 minutes), set grace to 5 minutes, and added a metric for dropped late records (`dropped-records`) with an alert.

## Common mistakes

- Joining topics that are not co-partitioned.
- Re-keying without realising a repartition topic is created (extra write and read of all data).
- Zero grace for data from clients with unreliable clocks or connectivity.
- No standby replicas for large state, then long restores after every deployment.
- Unnamed state stores, then a topology change that orphans the state.

## Interview questions

??? question "What is the difference between a KStream and a KTable?"
    A KStream treats each record as an independent event; a KTable treats each record as the newest value for its key, so a new record replaces the old one and a null deletes it. Aggregating a stream produces a table; a table's changes form a stream.

??? question "How does Kafka Streams handle failure of an instance?"
    Its tasks move to other instances through the consumer group rebalance. Each task rebuilds its state stores from the changelog topics (or promotes a standby replica), then resumes from the committed offsets.

??? question "How are late events handled in windowed aggregations?"
    Windows are based on event time and stay open until stream time passes the window end plus the grace period. Later records for that window are dropped and counted in a metric.

## Exercises

1. Change `WindowedCounts` to hopping windows of 60 s advancing every 20 s. How many windows does each event update?
2. Rewrite the topology to compute revenue per **tier** instead of per customer. Where does a repartition topic appear, and why?

## Summary

Kafka Streams is a library: tasks follow partitions, state lives in local stores backed by compacted changelogs, and scaling means running more instances. Streams and tables model events and current state; windows use event time with a grace period for late data. Read `describe()` for hidden repartitions, and use `exactly_once_v2` for exactly-once results.
