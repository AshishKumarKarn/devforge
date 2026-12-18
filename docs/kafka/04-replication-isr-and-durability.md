---
level: Senior
priority: critical
summary: Replication factor, leaders and followers, the in-sync replica set, the high watermark, leader epochs and truncation, and how acks, min.insync.replicas and unclean leader election decide which acknowledged writes survive a failure, with a runnable simulation of four failure cases.
objectives:
  - Explain the ISR and the high watermark and what consumers can see
  - Choose replication settings for durability and availability
  - Predict data loss for a given acks and min.insync.replicas setting
related: [kafka/02-producers-batching-acks-and-idempotence.md, hld/00-foundations/04-building-blocks/04-kafka-internals.md, hld/00-foundations/04-building-blocks/04-kafka-sizing-and-limits.md]
refs: [kafka-design44, kip-101, kafka-broker42]
---
# Replication, the ISR and durability

## Leaders, followers and the ISR

Each partition has a **replication factor** (3 in most production clusters). One replica is the **leader** and serves all writes and, by default, reads; the others are **followers** that fetch from the leader like consumers. The **in-sync replica set (ISR)** is the leader plus the followers that have caught up within `replica.lag.time.max.ms` (30 seconds).

```mermaid
sequenceDiagram
    autonumber
    participant P as Producer
    participant L as Leader b1
    participant F2 as Follower b2
    participant F3 as Follower b3
    participant C as Consumer
    P->>L: produce offsets 8 to 10, acks all
    L->>L: append, log end offset 11
    F2->>L: fetch from offset 8
    L-->>F2: records 8 to 10
    F3->>L: fetch from offset 8
    L-->>F3: records 8 to 10
    Note over L: next fetches show both followers at 11, high watermark moves to 11
    L-->>P: acknowledged
    C->>L: fetch
    L-->>C: records up to the high watermark only
```

- The **high watermark** is the offset every ISR member has reached. Consumers never see records above it, so they never read something that a failover could erase.
- Followers learn the high watermark in their next fetch response; a new leader uses **leader epochs** (KIP-101) rather than the old high watermark to decide where followers truncate, which closed several old divergence bugs.

## Which acknowledged writes survive

```java title="ReplicationSim.java"
import java.util.*;

/** Leader, followers, ISR and the high watermark: which acknowledged writes survive a leader failure under each setting. */
public class ReplicationSim {
    static final class Replica {
        final String name; final List<Integer> log = new ArrayList<>(); boolean alive = true;
        Replica(String name) { this.name = name; }
        int leo() { return log.size(); }   // log end offset
    }

    final List<Replica> replicas = List.of(new Replica("b1"), new Replica("b2"), new Replica("b3"));
    Replica leader = replicas.get(0);
    final Set<Replica> isr = new LinkedHashSet<>(replicas);
    final int minIsr; final String acks; final boolean uncleanElection;
    final List<Integer> acknowledged = new ArrayList<>();

    ReplicationSim(String acks, int minIsr, boolean unclean) { this.acks = acks; this.minIsr = minIsr; this.uncleanElection = unclean; }

    int highWatermark() { return isr.stream().mapToInt(Replica::leo).min().orElse(0); }   // consumers only see below this

    String produce(int value) {
        if (acks.equals("all") && isr.size() < minIsr) return "rejected NOT_ENOUGH_REPLICAS (isr " + isr.size() + " < min.insync.replicas " + minIsr + ")";
        leader.log.add(value);
        if (acks.equals("1")) { acknowledged.add(value); return "acked after leader write"; }
        for (Replica r : isr) if (r != leader) r.log.add(value);   // acks=all waits for every in-sync follower
        acknowledged.add(value);
        return "acked after " + isr.size() + " in-sync copies";
    }

    void followersFetch(Replica r) { while (r.leo() < leader.leo()) r.log.add(leader.log.get(r.leo())); }

    void dropFromIsr(Replica r) { isr.remove(r); }   // follower fell more than replica.lag.time.max.ms (30 s) behind

    String failLeader() {
        leader.alive = false; isr.remove(leader);
        Optional<Replica> next = isr.stream().filter(r -> r.alive).findFirst();
        if (next.isEmpty() && uncleanElection) next = replicas.stream().filter(r -> r.alive).findFirst();
        if (next.isEmpty()) return "partition OFFLINE: no in-sync replica left and unclean election disabled";
        boolean clean = isr.contains(next.get());
        leader = next.get();
        isr.add(leader);
        for (Replica r : replicas) if (r.alive && r != leader) { while (r.leo() > leader.leo()) r.log.remove(r.log.size() - 1); }  // truncate to the new leader
        List<Integer> lost = new ArrayList<>(acknowledged);
        lost.removeAll(leader.log);
        return "new leader " + leader.name + (clean ? "" : " (UNCLEAN)") + ", acknowledged but lost: " + lost;
    }

    public static void main(String[] args) {
        System.out.println("A. acks=1: followers are a little behind when the leader dies");
        ReplicationSim a = new ReplicationSim("1", 1, false);
        for (int i = 1; i <= 7; i++) a.produce(i);
        a.followersFetch(a.replicas.get(1)); a.followersFetch(a.replicas.get(2));
        for (int i = 8; i <= 10; i++) a.produce(i);
        System.out.println("   " + a.failLeader());

        System.out.println("B. acks=all, min.insync.replicas=2, same failure");
        ReplicationSim b = new ReplicationSim("all", 2, false);
        for (int i = 1; i <= 10; i++) b.produce(i);
        System.out.println("   high watermark before failure " + b.highWatermark() + "; " + b.failLeader());

        System.out.println("C. both followers fall out of the ISR");
        for (int minIsr : new int[] {2, 1}) {
            ReplicationSim c = new ReplicationSim("all", minIsr, false);
            for (int i = 1; i <= 5; i++) c.produce(i);
            c.dropFromIsr(c.replicas.get(1)); c.dropFromIsr(c.replicas.get(2));
            System.out.println("   min.insync.replicas=" + minIsr + ": produce 6 -> " + c.produce(6));
            if (minIsr == 1) System.out.println("   leader dies: " + c.failLeader());
        }

        System.out.println("D. only an out-of-sync replica survives");
        for (boolean unclean : new boolean[] {false, true}) {
            ReplicationSim d = new ReplicationSim("all", 1, unclean);
            for (int i = 1; i <= 3; i++) d.produce(i);
            d.dropFromIsr(d.replicas.get(1)); d.dropFromIsr(d.replicas.get(2));
            for (int i = 4; i <= 6; i++) d.produce(i);
            System.out.println("   unclean.leader.election.enable=" + unclean + ": " + d.failLeader());
        }
    }
}
```

```text title="Output"
A. acks=1: followers are a little behind when the leader dies
   new leader b2, acknowledged but lost: [8, 9, 10]
B. acks=all, min.insync.replicas=2, same failure
   high watermark before failure 10; new leader b2, acknowledged but lost: []
C. both followers fall out of the ISR
   min.insync.replicas=2: produce 6 -> rejected NOT_ENOUGH_REPLICAS (isr 1 < min.insync.replicas 2)
   min.insync.replicas=1: produce 6 -> acked after 1 in-sync copies
   leader dies: partition OFFLINE: no in-sync replica left and unclean election disabled
D. only an out-of-sync replica survives
   unclean.leader.election.enable=false: partition OFFLINE: no in-sync replica left and unclean election disabled
   unclean.leader.election.enable=true: new leader b2 (UNCLEAN), acknowledged but lost: [4, 5, 6]
```

- **A**: with `acks=1` the producer heard "success" for 8, 9 and 10, but only the dead leader had them.
- **B**: with `acks=all` an acknowledgement means every ISR member has the record, so any new ISR leader has it too.
- **C**: when followers drop out, `min.insync.replicas=2` makes writes **fail** (the producer retries until `delivery.timeout.ms`) instead of accepting single-copy data. With `min.insync.replicas=1` the write is accepted, and the partition goes offline when that one copy's broker dies.
- **D**: with unclean leader election disabled (the default), a partition whose only survivor is out of sync stays **offline** until an in-sync replica returns. Enabling it restores availability by electing the stale replica and **silently discarding** acknowledged records.

That is the core trade: `replication.factor=3`, `min.insync.replicas=2`, `acks=all`, unclean election off. One broker can fail with no loss and no write outage; two failures stop writes rather than lose data.

## Settings that matter

| Setting | Scope | Default | Production choice |
|---|---|---|---|
| `replication.factor` | topic | `default.replication.factor` (1 on a bare broker) | 3 |
| `min.insync.replicas` | topic or broker | 1 | 2 with RF 3 |
| `acks` | producer | `all` (4.x clients) | `all` |
| `unclean.leader.election.enable` | topic or broker | false | false, except for data you can lose |
| `replica.lag.time.max.ms` | broker | 30000 | default |
| `broker.rack` | broker | none | set it, so replicas spread across zones |

With `broker.rack` set to the availability zone, Kafka places a partition's replicas in different zones, so a zone outage costs at most one replica. Consumers can then fetch from a follower in their own zone (`client.rack` and the rack-aware replica selector) to avoid cross-zone transfer charges.

## Engineering scenario

A cluster ran three brokers with `min.insync.replicas=2`. During a rolling upgrade, one broker was restarted while another was still catching up after its own restart: for 40 seconds several partitions had a one-member ISR, producers got `NOT_ENOUGH_REPLICAS`, and checkout requests piled up. The settings were right; the runbook was wrong. The fix was to wait for **zero under-replicated partitions** before restarting the next broker, and to watch that metric during every change.

## Common mistakes

- `acks=all` with `min.insync.replicas=1`: the guarantee quietly degrades to one copy.
- Replication factor 2 with `min.insync.replicas=2`: any single broker failure stops writes.
- Enabling unclean leader election to "fix" an offline partition without understanding that it discards data.
- All replicas in one availability zone.
- Rolling restarts that do not wait for the ISR to recover.

## Interview questions

??? question "What is the ISR and why does it matter?"
    The set of replicas fully caught up with the leader (within `replica.lag.time.max.ms`). `acks=all` waits for all of them, and only they can become leader in a clean election, so durability guarantees are defined in terms of the ISR.

??? question "What is the high watermark?"
    The highest offset replicated to every ISR member. Consumers only read below it, so a record a consumer has seen cannot disappear in a clean failover.

??? question "What is unclean leader election?"
    Electing an out-of-sync replica when no ISR member is alive. It restores availability but loses the records the new leader never had. It is off by default.

## Exercises

1. Add a fourth case to `ReplicationSim`: replication factor 2 with `min.insync.replicas=2`, then one broker fails. What happens to writes?
2. Compute the maximum data loss window for `acks=1` if followers typically lag by 200 ms at 5,000 records per second.

## Summary

Followers fetch from the leader; the ISR is the caught-up set and the high watermark is what all of it has. `acks=all` plus `min.insync.replicas=2` with replication factor 3 survives one broker failure without loss and refuses writes rather than going single-copy. Keep unclean election off unless the data is disposable.
