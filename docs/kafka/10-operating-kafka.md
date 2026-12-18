---
level: Staff
summary: Running Kafka 4.x in production, KRaft controllers and the metadata log, the metrics that matter, consumer lag as records and as time with a runnable monitor that tells slow from stuck, safe rolling restarts, partition reassignment and rebalancing load, quotas, security, and capacity planning.
objectives:
  - Describe a KRaft cluster's roles and what the controller quorum does
  - Monitor a cluster and consumer groups with the metrics that predict incidents
  - Perform rolling restarts and partition moves without losing availability
related: [hld/00-foundations/04-building-blocks/04-kafka-sizing-and-limits.md, kafka/04-replication-isr-and-durability.md, kafka/03-consumers-groups-and-offsets.md]
refs: [kafka-ops44, kafka-kraft42, kafka40]
---
# Operating Kafka

## KRaft: no more ZooKeeper

Since Kafka 4.0, ZooKeeper is gone. Cluster metadata (topics, partitions, leaders, configs, ACLs) lives in an internal Raft-replicated **metadata log** managed by a quorum of **controllers**, usually 3 or 5. Brokers follow that log and keep the metadata in memory.

```mermaid
flowchart LR
    subgraph Q["controller quorum: one active, others hot standbys"]
        C1["controller 1, active"]
        C2["controller 2"]
        C3["controller 3"]
    end
    C1 --> ML[("metadata log")]
    ML --> B1["broker 1"]
    ML --> B2["broker 2"]
    ML --> B3["broker 3"]
```

- Failover of the active controller takes about as long as a Raft election, not a full metadata reload, and clusters handle far more partitions than with ZooKeeper.
- Run dedicated controller nodes in production (`process.roles=controller`); combined mode suits development.
- An odd number of controllers: 3 tolerate one failure, 5 tolerate two.

## Metrics that predict incidents

| Metric | Healthy | Meaning when not |
|---|---|---|
| Under-replicated partitions | 0 | a broker is slow, down or overloaded; durability margin is gone |
| Under-min-ISR partitions | 0 | `acks=all` producers are failing right now |
| Offline partitions | 0 | data unavailable |
| Active controller count | exactly 1 across the cluster | metadata problems |
| Request handler and network processor idle | above about 30% | brokers saturated |
| Produce and fetch request latency (p99) | stable | disk, network or GC trouble |
| Disk usage per broker | below about 70% | retention or growth problem; imbalance |
| Consumer lag in **time**, per group | within the service's objective | consumers slow or stuck |

## Lag: slow or stuck?

```java title="LagMonitor.java"
import java.util.*;

/** Consumer lag as records and as time, catch-up estimates, and the difference between "slow" and "stuck". */
public class LagMonitor {
    record Sample(long endOffset, long committed, long newestRecordTime, long committedRecordTime) {}

    public static void main(String[] args) {
        long now = 1_000_000;
        // Two samples, 60 s apart, per partition of topic orders for group shipping.
        Map<Integer, Sample[]> parts = new TreeMap<>();
        parts.put(0, new Sample[] {new Sample(50_000, 49_900, now - 60_000, now - 61_000), new Sample(56_000, 55_950, now, now - 1_000)});
        parts.put(1, new Sample[] {new Sample(48_000, 30_000, now - 60_000, now - 400_000), new Sample(54_000, 39_000, now, now - 280_000)});
        parts.put(2, new Sample[] {new Sample(51_000, 42_000, now - 60_000, now - 160_000), new Sample(57_000, 42_000, now, now - 220_000)});

        System.out.println("part  lag(records)  lag(time)  in/s  out/s  verdict");
        for (var e : parts.entrySet()) {
            Sample a = e.getValue()[0], b = e.getValue()[1];
            long lag = b.endOffset() - b.committed();
            double in = (b.endOffset() - a.endOffset()) / 60.0, out = (b.committed() - a.committed()) / 60.0;
            long timeLagS = (b.newestRecordTime() - b.committedRecordTime()) / 1000;
            String verdict;
            if (out == 0 && lag > 0) verdict = "STUCK: no progress, check for a poison record or a dead consumer";
            else if (out <= in) verdict = "FALLING BEHIND: add consumers or speed up processing";
            else verdict = String.format("ok, catches up in %.0f s", lag / (out - in));
            System.out.printf("%4d  %12d  %8ds  %4.0f  %5.0f  %s%n", e.getKey(), lag, timeLagS, in, out, verdict);
        }
    }
}
```

```text title="Output"
part  lag(records)  lag(time)  in/s  out/s  verdict
   0            50         1s   100    101  ok, catches up in 60 s
   1         15000       280s   100    150  ok, catches up in 300 s
   2         15000       220s   100      0  STUCK: no progress, check for a poison record or a dead consumer
```

Partitions 1 and 2 have the **same lag in records**, but different problems. Partition 1 is behind but draining faster than data arrives, so it will recover by itself in about 5 minutes. Partition 2 made **no progress** in a minute: usually a poison record that throws on every retry, or a consumer stuck on a call without a timeout. Alert on "no progress with lag above zero" separately from "lag in time above the objective", because their fixes differ.

## Rolling restarts

```mermaid
sequenceDiagram
    autonumber
    participant Op as Operator
    participant B as Broker 2
    participant C as Active controller
    participant Others as Other brokers
    Op->>B: stop, controlled shutdown
    B->>C: request controlled shutdown
    C->>Others: move leadership of broker 2's partitions to other ISR members
    Note over C,Others: producers and consumers follow the new leaders with a short retry
    C-->>B: shutdown can proceed
    Op->>B: upgrade, start
    B->>Others: fetch and catch up as a follower
    Op->>Op: wait until under-replicated partitions is 0
    C->>B: preferred leader election gives leadership back
    Note over Op: only now restart the next broker
```

Step 8 is the step people skip. Restarting the next broker while the previous one is still catching up leaves partitions with one in-sync replica, and `min.insync.replicas=2` then stops writes ([replication](04-replication-isr-and-durability.md)).

## Moving partitions

Adding brokers does not move existing partitions onto them. Use `kafka-reassign-partitions.sh` (or Cruise Control for continuous balancing) with a **replication throttle**, so copying terabytes does not starve production traffic. Large moves go in batches. Tiered storage shrinks this work because only the local tail moves.

## Quotas and multi-tenancy

Client quotas limit produce and fetch bandwidth and request rate per user or client id, so one misbehaving client cannot saturate brokers. Name every client (`client.id`) so quotas, metrics and logs can tell them apart.

## Security basics

- TLS for all listeners, including between brokers.
- Authentication with SASL (SCRAM or OAuth) or mutual TLS.
- ACLs per principal: producers may write only their topics, consumer groups may read only theirs. Deny by default.
- Secrets for Connect and clients from files or a vault, not inline configuration.

## Capacity planning

The [sizing page](../hld/00-foundations/04-building-blocks/04-kafka-sizing-and-limits.md) covers partition counts and limits. The quick version: disk = ingress per day × retention days × replication factor ÷ brokers, plus headroom; network out = ingress × (replication factor − 1 + number of consumer groups); and the cluster must survive one broker's loss with that broker's load spread over the others.

## Engineering scenario

Lag on one partition of a payments topic grew for six hours before anyone noticed, because the alert was on total group lag, which stayed under its threshold: the other 23 partitions were fine. The root cause was a record with a malformed currency that threw on every attempt; Spring's default error handler retried it, then the team's custom handler re-threw instead of recovering. The fix: per-partition "no progress" alerts, and a dead-letter topic for records that fail repeatedly ([Spring Kafka lesson](11-spring-kafka-in-production.md)).

## Common mistakes

- Alerting on total lag in records instead of per-partition lag in time and progress.
- Rolling restarts without waiting for under-replicated partitions to reach zero.
- Adding brokers and expecting load to move automatically.
- Anonymous clients without `client.id`, quotas or ACLs.
- Running controllers on the same busy nodes as brokers in large clusters.

## Interview questions

??? question "What replaced ZooKeeper in Kafka 4?"
    KRaft: a quorum of controller nodes running Raft over an internal metadata log. Brokers replicate that log. It removes a separate system, speeds up controller failover and raises the practical partition limit.

??? question "Which metrics would you alert on for a Kafka cluster?"
    Under-replicated, under-min-ISR and offline partitions; active controller count; broker saturation (request handler idle ratio), request latency, disk usage; and for each consumer group, lag in time plus progress per partition.

??? question "How do you do a rolling upgrade without downtime?"
    One broker at a time: controlled shutdown so leadership moves away, upgrade, restart, wait until it has rejoined every ISR (under-replicated partitions back to 0), restore preferred leaders, then continue. Clients retry through the leadership changes.

## Exercises

1. Extend `LagMonitor` to compute, for partition 1, the maximum input rate at which it would still catch up within 10 minutes.
2. A cluster ingests 50 MB/s, keeps 3 days with replication factor 3 on 6 brokers. Estimate disk per broker with 40% headroom.

## Summary

Kafka 4 runs on KRaft controllers and a metadata log. Watch under-replicated and under-min-ISR partitions, broker saturation, and per-partition consumer progress and time lag. Restart brokers one at a time and wait for full replication in between, move partitions with throttles, and secure clients with TLS, authentication, ACLs and quotas.
