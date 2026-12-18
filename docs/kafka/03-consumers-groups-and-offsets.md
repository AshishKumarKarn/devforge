---
level: Senior
priority: critical
summary: Consumer groups and partition ownership, the poll loop, offsets and where to commit them (loss versus duplicates, shown by a runnable model), the 4.4.0 consumer defaults, rebalances with eager, cooperative and the KIP-848 protocol, lag, and share groups for queue-style consumption.
objectives:
  - Explain how a consumer group divides partitions and what a rebalance does
  - Place offset commits to get at-least-once processing and explain the alternatives
  - Configure a consumer for safe, steady processing and shut it down cleanly
related: [kafka/01-the-log-partitions-and-keys.md, kafka/05-transactions-and-exactly-once.md, microservices/05-events-and-messaging.md]
refs: [kafka-consumer44, kip-848, kafka42]
---
# Consumers, groups and offsets

## Groups divide partitions

Consumers with the same `group.id` share the work: each partition is assigned to exactly one member, and each member may own several partitions. Different groups are independent and each sees every record.

```mermaid
flowchart LR
    subgraph T["topic orders, 6 partitions"]
        P0["p0"]
        P1["p1"]
        P2["p2"]
        P3["p3"]
        P4["p4"]
        P5["p5"]
    end
    P0 --> S1["shipping consumer 1"]
    P1 --> S1
    P2 --> S2["shipping consumer 2"]
    P3 --> S2
    P4 --> S3["shipping consumer 3"]
    P5 --> S3
    T --> A["analytics group, one consumer reading all six"]
```

A seventh shipping consumer would sit idle: partitions cap a group's parallelism.

## Offsets: the group's bookmark

The group stores, per partition, the **next offset to read** in the internal `__consumer_offsets` topic. Committing offset 42 means "everything before 42 is done". On restart or reassignment, reading resumes from the committed offset. Where the commit happens relative to processing decides what a crash costs:

```java title="CommitSemantics.java"
import java.util.*;

/** Where the offset commit sits relative to processing decides between loss and duplicates when a consumer crashes. */
public class CommitSemantics {
    enum Strategy { COMMIT_BEFORE_PROCESSING, COMMIT_AFTER_PROCESSING, AUTO_COMMIT_EVERY_5S }

    static void run(Strategy s) {
        List<Integer> processed = new ArrayList<>();
        long committed = 0;                       // next offset to read, as stored in the group
        int total = 10, crashAfterProcessing = 6; // the consumer dies after processing offset 6
        long clock = 0, lastAuto = 0;
        // first life of the consumer
        for (long off = committed; off < total; off++) {
            clock += 1_000;                       // one record per second
            if (s == Strategy.COMMIT_BEFORE_PROCESSING) committed = off + 1;
            if (off == crashAfterProcessing + 1 && s == Strategy.COMMIT_BEFORE_PROCESSING) break;   // committed 8, crashed before processing 7
            processed.add((int) off);
            if (s == Strategy.COMMIT_AFTER_PROCESSING) {
                if (off == crashAfterProcessing) break;          // crashed after processing 6, before committing it
                committed = off + 1;
            }
            if (s == Strategy.AUTO_COMMIT_EVERY_5S) {
                if (clock - lastAuto >= 5_000) { committed = off + 1; lastAuto = clock; }   // commits on poll, on a timer
                if (off == crashAfterProcessing) break;
            }
        }
        // the replacement consumer resumes from the committed offset
        for (long off = committed; off < total; off++) processed.add((int) off);
        Map<Integer, Integer> counts = new TreeMap<>();
        processed.forEach(o -> counts.merge(o, 1, Integer::sum));
        List<Integer> lost = new ArrayList<>(), dup = new ArrayList<>();
        for (int o = 0; o < total; o++) { int c = counts.getOrDefault(o, 0); if (c == 0) lost.add(o); if (c > 1) dup.add(o); }
        System.out.printf("%-26s resumed at %d, lost %s, processed twice %s%n", s, committed, lost, dup);
    }

    public static void main(String[] args) {
        for (Strategy s : Strategy.values()) run(s);
    }
}
```

```text title="Output"
COMMIT_BEFORE_PROCESSING   resumed at 8, lost [7], processed twice []
COMMIT_AFTER_PROCESSING    resumed at 6, lost [], processed twice [6]
AUTO_COMMIT_EVERY_5S       resumed at 5, lost [], processed twice [5, 6]
```

- **Commit before processing** gives at-most-once: a crash loses the record that was committed but not processed.
- **Commit after processing** gives at-least-once: a crash replays the last uncommitted records, so **handlers must be idempotent**.
- **Auto-commit** (the default, every 5 s, done inside `poll()`) is at-least-once with a wider replay window, and it can commit records that were handed to another thread and not yet processed.
- Exactly-once processing needs the offset and the output to be written atomically: Kafka transactions when the output is Kafka ([next lessons](05-transactions-and-exactly-once.md)), or the offset stored in the same database transaction as the result.

## Defaults in kafka-clients 4.4.0

```text title="Observed: consumer defaults, kafka-clients 4.4.0"
group.protocol = classic
enable.auto.commit = true
auto.commit.interval.ms = 5000
auto.offset.reset = latest
max.poll.records = 500
max.poll.interval.ms = 300000
session.timeout.ms = 45000
heartbeat.interval.ms = 3000
fetch.min.bytes = 1
fetch.max.wait.ms = 500
max.partition.fetch.bytes = 1048576
isolation.level = read_uncommitted
partition.assignment.strategy = [RangeAssignor, CooperativeStickyAssignor]
```

Two defaults surprise people: `auto.offset.reset=latest` means a **new** group starts at the end and silently skips everything already in the topic, and `isolation.level=read_uncommitted` means consumers see records from transactions that later abort.

`max.poll.interval.ms` (5 minutes) is the processing deadline: if the code between two `poll()` calls takes longer, the member is considered stuck and its partitions are reassigned, while it is still working on them. Slow handlers need a smaller `max.poll.records`, not a longer interval.

## Rebalances

When members join, leave or time out, partitions are reassigned.

```mermaid
sequenceDiagram
    autonumber
    participant C1 as Consumer 1
    participant C2 as Consumer 2
    participant N as New consumer 3
    participant G as Group coordinator
    N->>G: join group shipping
    Note over G: with the KIP-848 protocol the broker computes the target assignment
    G-->>C1: heartbeat reply, give up p1
    C1->>C1: finish in-flight work, commit p1
    C1->>G: p1 released
    G-->>N: you now own p1
    Note over C1,C2: C1 keeps p0 and C2 keeps its partitions throughout, no stop-the-world pause
    N->>N: resume p1 from the committed offset
```

- **Eager** (classic protocol with the range assignor): everyone gives up everything, then a new assignment is made. Processing stops for the whole group.
- **Cooperative** (`CooperativeStickyAssignor`): only the partitions that must move are revoked, over a couple of rounds.
- **KIP-848 `consumer` protocol** (generally available since Kafka 4.0): assignment moves to the broker and is incremental by design, with no global synchronisation barrier. The client default in 4.4.0 is still `classic`; set `group.protocol=consumer` to opt in.

How much moves when a fourth member joins 12 partitions:

```java title="RebalanceMoves.java"
import java.util.*;

/** How many partitions change owner when a fourth consumer joins: eager range assignment versus sticky cooperative assignment. */
public class RebalanceMoves {
    static Map<String, List<Integer>> range(List<String> members, int partitions) {
        Map<String, List<Integer>> out = new TreeMap<>();
        int per = partitions / members.size(), extra = partitions % members.size(), p = 0;
        for (int i = 0; i < members.size(); i++) {
            List<Integer> mine = new ArrayList<>();
            for (int n = 0; n < per + (i < extra ? 1 : 0); n++) mine.add(p++);
            out.put(members.get(i), mine);
        }
        return out;
    }

    /** Sticky: keep current owners where possible; take partitions only from members above the fair share. */
    static Map<String, List<Integer>> sticky(Map<String, List<Integer>> current, List<String> members, int partitions) {
        Map<String, List<Integer>> out = new TreeMap<>();
        for (String m : members) out.put(m, new ArrayList<>(current.getOrDefault(m, List.of())));
        int max = (partitions + members.size() - 1) / members.size(), min = partitions / members.size();
        Deque<Integer> freed = new ArrayDeque<>();
        for (List<Integer> owned : out.values()) while (owned.size() > max) freed.add(owned.remove(owned.size() - 1));
        for (String m : members) {
            List<Integer> owned = out.get(m);
            while (owned.size() < min) {
                if (freed.isEmpty())   // take from the most loaded member
                    out.values().stream().max(Comparator.comparingInt(List::size)).ifPresent(l -> freed.add(l.remove(l.size() - 1)));
                owned.add(freed.poll());
            }
        }
        return out;
    }

    static int moved(Map<String, List<Integer>> before, Map<String, List<Integer>> after) {
        Map<Integer, String> owner = new HashMap<>();
        before.forEach((m, ps) -> ps.forEach(p -> owner.put(p, m)));
        int n = 0;
        for (var e : after.entrySet()) for (int p : e.getValue()) if (!e.getKey().equals(owner.get(p))) n++;
        return n;
    }

    public static void main(String[] args) {
        int partitions = 12;
        List<String> three = List.of("c1", "c2", "c3"), four = List.of("c1", "c2", "c3", "c4");
        Map<String, List<Integer>> before = range(three, partitions);
        Map<String, List<Integer>> eager = range(four, partitions);
        Map<String, List<Integer>> coop = sticky(before, four, partitions);
        System.out.println("before:            " + before);
        System.out.println("range after join:  " + eager + "  moved " + moved(before, eager));
        System.out.println("sticky after join: " + coop + "  moved " + moved(before, coop));
    }
}
```

```text title="Output"
before:            {c1=[0, 1, 2, 3], c2=[4, 5, 6, 7], c3=[8, 9, 10, 11]}
range after join:  {c1=[0, 1, 2], c2=[3, 4, 5], c3=[6, 7, 8], c4=[9, 10, 11]}  moved 6
sticky after join: {c1=[0, 1, 2], c2=[4, 5, 6], c3=[8, 9, 10], c4=[3, 7, 11]}  moved 3
```

The sticky result moves half as many partitions, and the others keep processing. Fewer moves also mean fewer warm caches and local state stores thrown away.

## A production poll loop

This compiles against `kafka-clients` 4.4.0:

```java
import org.apache.kafka.clients.consumer.*;
import org.apache.kafka.common.TopicPartition;
import org.apache.kafka.common.errors.WakeupException;
import org.apache.kafka.common.serialization.StringDeserializer;
import java.time.Duration;
import java.util.*;

public class OrderConsumer implements Runnable {
    private final KafkaConsumer<String, String> consumer;
    private final Map<TopicPartition, OffsetAndMetadata> pending = new HashMap<>();

    public OrderConsumer(String bootstrap) {
        Properties p = new Properties();
        p.put(ConsumerConfig.BOOTSTRAP_SERVERS_CONFIG, bootstrap);
        p.put(ConsumerConfig.GROUP_ID_CONFIG, "shipping");
        p.put(ConsumerConfig.KEY_DESERIALIZER_CLASS_CONFIG, StringDeserializer.class);
        p.put(ConsumerConfig.VALUE_DESERIALIZER_CLASS_CONFIG, StringDeserializer.class);
        p.put(ConsumerConfig.ENABLE_AUTO_COMMIT_CONFIG, false);        // default true: commit only what was processed
        p.put(ConsumerConfig.AUTO_OFFSET_RESET_CONFIG, "earliest");    // default latest: a new group would skip existing data
        p.put(ConsumerConfig.GROUP_PROTOCOL_CONFIG, "consumer");       // KIP-848 protocol; the 4.4.0 default is still classic
        p.put(ConsumerConfig.MAX_POLL_RECORDS_CONFIG, 200);            // keep each loop well inside max.poll.interval.ms
        this.consumer = new KafkaConsumer<>(p);
    }

    @Override public void run() {
        try {
            consumer.subscribe(List.of("orders"), new ConsumerRebalanceListener() {
                @Override public void onPartitionsRevoked(Collection<TopicPartition> partitions) {
                    consumer.commitSync(pending);                      // hand over cleanly: commit before losing ownership
                    pending.clear();
                }
                @Override public void onPartitionsAssigned(Collection<TopicPartition> partitions) { }
            });
            while (true) {
                ConsumerRecords<String, String> records = consumer.poll(Duration.ofMillis(500));
                for (ConsumerRecord<String, String> r : records) {
                    handle(r);                                         // must be idempotent: redelivery is always possible
                    pending.put(new TopicPartition(r.topic(), r.partition()), new OffsetAndMetadata(r.offset() + 1));
                }
                if (!pending.isEmpty()) { consumer.commitAsync(new HashMap<>(pending), null); }
            }
        } catch (WakeupException shuttingDown) {
            // wakeup() from another thread ends poll(); fall through to the final commit
        } finally {
            try { consumer.commitSync(pending); } finally { consumer.close(); }   // close() leaves the group at once
        }
    }

    public void shutdown() { consumer.wakeup(); }

    private void handle(ConsumerRecord<String, String> r) { /* upsert by event id, then side effects */ }
}
```

- The rebalance listener commits processed offsets **before** ownership moves, which shrinks replays during rebalances.
- `commitAsync` in the loop keeps throughput; `commitSync` at shutdown makes the final commit certain.
- `wakeup()` is the only thread-safe way to interrupt a consumer; `KafkaConsumer` itself is not thread-safe.

## Lag

**Consumer lag** is the log end offset minus the committed offset, per partition. Rising lag means consumers are slower than producers; lag that grows on one partition only usually means a hot key or one stuck consumer. Alert on lag expressed as **time** (how far behind the newest record is), which is comparable across topics, rather than on a record count. [Operations](10-operating-kafka.md) builds a lag monitor.

## Share groups: Kafka as a queue

A consumer group cannot have more busy members than partitions, and one slow record blocks its partition. **Share groups** (KIP-932, production-ready in Kafka 4.2) let many consumers read the same partitions cooperatively: records are acquired individually with a lock, acknowledged one by one (accept, release, reject), and redelivered if a consumer fails. Use them for work queues where per-key order does not matter; use consumer groups when order per key does. The client is `KafkaShareConsumer`.

## Engineering scenario

A notification consumer called an email API inside the poll loop. When the API slowed to 2 seconds per call, 500 records per poll took over 16 minutes, the member exceeded `max.poll.interval.ms`, was kicked out, and its partitions went to another member that hit the same wall: a rebalance storm with almost no progress and growing duplicates. The fix: `max.poll.records=20`, a timeout on the email call, and failed sends moved to a retry topic instead of blocking the partition.

## Common mistakes

- Relying on auto-commit while processing records on other threads: offsets are committed for unfinished work.
- A new group on an existing topic with `auto.offset.reset=latest`, then wondering where the backlog went.
- More consumers than partitions, expecting more throughput.
- Long blocking work in the poll loop with the default `max.poll.records=500`.
- Non-idempotent handlers under at-least-once delivery.

## Interview questions

??? question "What delivery guarantee does a Kafka consumer give?"
    It depends on the commit placement: committing after processing gives at-least-once, before gives at-most-once. Exactly-once needs the output and the offset committed atomically, with transactions or by storing offsets with the results.

??? question "What triggers a rebalance and how do you reduce its impact?"
    Members joining, leaving, missing heartbeats (`session.timeout.ms`) or exceeding `max.poll.interval.ms`. Reduce impact with the cooperative assignor or the KIP-848 protocol, static membership (`group.instance.id`) for rolling restarts, committing in `onPartitionsRevoked`, and keeping each poll loop short.

??? question "When would you use a share group instead of a consumer group?"
    When you need queue semantics: more workers than partitions, per-record acknowledgement and redelivery, and no need for per-key ordering. Consumer groups keep order per partition and suit event processing; share groups suit job queues.

## Exercises

1. Extend `CommitSemantics` with a handler that stores the processed offset in the same database transaction as its result. What do lost and duplicated look like after a crash?
2. In `RebalanceMoves`, remove a member instead of adding one. How many partitions move under each strategy?

## Summary

A group gives each partition to one member; the committed offset is the group's bookmark, and committing after processing gives at-least-once delivery, so handlers must be idempotent. Watch `auto.offset.reset`, auto-commit and `max.poll.interval.ms`. Cooperative and KIP-848 rebalances move only what must move. Share groups add queue semantics when order per key is not needed.
