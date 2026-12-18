---
level: Senior
summary: Redis primary-replica replication with full and partial resynchronisation and the backlog, read-only replicas, WAIT and min-replicas-to-write observed on Redis 8.8, Sentinel monitoring and automatic failover in a commented sequence diagram, and a runnable model of how many acknowledged writes a failover loses with and without these settings.
objectives:
  - Explain how replicas sync and when a full resync happens
  - Describe Sentinel failover and what clients must do
  - Quantify and limit write loss during failover
related: [redis/05-persistence-rdb-and-aof.md, redis/07-redis-cluster.md, hld/07-distributed-systems/consensus.md]
refs: [redis-replication, redis-sentinel]
---
# Replication and Sentinel

## Replication

A replica connects to the primary, receives a snapshot (**full sync**) and then a continuous stream of write commands. Replication is **asynchronous**: the primary replies to the client before replicas have the write.

- Each primary keeps a **replication backlog** (`repl-backlog-size`, **1 MB** by default). A replica that disconnects briefly resumes with a **partial resync** if its offset is still in the backlog; otherwise it needs a full sync, which forks the primary and copies the whole dataset. On busy primaries, raise the backlog to cover the longest expected disconnect (write rate × seconds).
- Replicas are **read-only** by default. Observed: `SET y 1` on the replica returned `READONLY You can't write against a read only replica.`
- Reads from replicas can be stale by the replication lag.

```text title="Observed: a replica of the scratch server, Redis 8.8.0"
replica  role:slave  master_link_status:up
primary  role:master  connected_slaves:1
WAIT 1 1000       -> 1     (one replica acknowledged the previous writes)
replica stopped
WAIT 1 500        -> 0     (after waiting 500 ms, no replica acknowledged)
```

`WAIT numreplicas timeout` blocks the client until that many replicas acknowledged its writes, and returns the count. It makes the write more durable, but not strongly consistent: the client must treat a low count as a failure, and a failover could still promote a replica that lacked the write.

## Sentinel failover

Sentinel is a set of processes (three or more, on separate machines) that monitor the primary, agree it is down, and promote a replica.

```mermaid
sequenceDiagram
    autonumber
    participant S1 as Sentinel 1
    participant S2 as Sentinel 2
    participant S3 as Sentinel 3
    participant P as Primary
    participant R as Replica
    participant App
    S1->>P: PING every second
    Note over S1: no valid reply for down-after-milliseconds, subjectively down
    S1->>S2: is the primary down
    S2-->>S1: yes
    Note over S1,S3: quorum reached, objectively down
    S1->>S2: vote for me as leader for this epoch
    S3-->>S1: vote granted
    S1->>R: REPLICAOF NO ONE
    S1->>S2: new configuration, primary is R
    App->>S1: SENTINEL get-master-addr-by-name orders
    S1-->>App: address of R
    Note over App,R: clients ask Sentinel for the primary and reconnect, the old primary becomes a replica when it returns
```

- The **quorum** decides that the primary is down; a **majority** of Sentinels must authorise the failover. Three Sentinels on three machines tolerate one failure.
- Clients use Sentinel-aware connection factories (Lettuce and Jedis both support it). Clients with a hard-coded primary address keep writing to the old one.

## What a failover loses

```java title="FailoverLoss.java"
import java.util.*;

/** Asynchronous replication: writes acknowledged by the primary but not yet on the replica vanish on failover. */
public class FailoverLoss {
    public static void main(String[] args) {
        int rate = 10_000;                                       // writes per second
        double lagMs = 3;                                        // normal replication delay
        double partitionAt = 1_000, detectMs = 15_000;           // primary cut off; failover after detection

        // Case A: no protection. The old primary keeps accepting writes from clients on its side until it is demoted.
        long lagLoss = (long) (rate * lagMs / 1000);
        long isolatedWrites = (long) (rate * detectMs / 1000);
        System.out.printf("A. default: lost %,d in-flight writes plus %,d written to the isolated primary = %,d%n",
            lagLoss, isolatedWrites, lagLoss + isolatedWrites);

        // Case B: min-replicas-to-write 1, min-replicas-max-lag 10: the primary stops accepting writes
        //         once no replica has acknowledged for 10 s.
        long boundedWrites = (long) (rate * 10_000 / 1000);
        System.out.printf("B. min-replicas-to-write 1, max-lag 10 s: lost %,d + at most %,d = %,d%n",
            lagLoss, boundedWrites, lagLoss + boundedWrites);

        // Case C: as B, plus WAIT 1 100 on writes that matter: the client gets the replica count and treats 0 as failure.
        System.out.println("C. WAIT 1 100 on critical writes: an acknowledged critical write is on at least one replica,");
        System.out.println("   but a later failover can still pick a replica that lacks it, so WAIT reduces loss, it does not make Redis a CP store.");
    }
}
```

```text title="Output"
A. default: lost 30 in-flight writes plus 150,000 written to the isolated primary = 150,030
B. min-replicas-to-write 1, max-lag 10 s: lost 30 + at most 100,000 = 100,030
C. WAIT 1 100 on critical writes: an acknowledged critical write is on at least one replica,
   but a later failover can still pick a replica that lacks it, so WAIT reduces loss, it does not make Redis a CP store.
```

`min-replicas-to-write` (default **0**, off) with `min-replicas-max-lag` (default **10** seconds) makes an isolated primary stop accepting writes once no replica has acknowledged recently, which bounds the "split brain" writes in case A. Lower the lag setting to tighten the bound.

## Engineering scenario

After a network partition, Sentinel promoted a replica in zone B while the old primary in zone A kept accepting writes from application servers in zone A for 40 seconds. When the partition healed, the old primary was demoted and resynced, discarding those writes: 40 seconds of shopping cart updates vanished. Setting `min-replicas-to-write 1` and `min-replicas-max-lag 5` limited the window to about 5 seconds, and carts were moved to a database-backed store with Redis as a cache.

## Common mistakes

- Two Sentinels, or all Sentinels on the same host.
- Hard-coded primary addresses in clients.
- A tiny replication backlog that forces full resyncs after every network blip.
- Assuming `WAIT` makes Redis strongly consistent.

## Interview questions

??? question "Is Redis replication synchronous?"
    No. The primary acknowledges writes before replicas receive them, so a failover can lose recent writes. WAIT lets a client wait for replica acknowledgements, and min-replicas-to-write stops an isolated primary, but neither gives linearizable writes.

??? question "How does Sentinel decide to fail over?"
    Each Sentinel marks the primary subjectively down after down-after-milliseconds without a valid reply; when a quorum agrees it is objectively down, the Sentinels elect a leader by majority for a new epoch, which promotes the best replica and reconfigures the others.

## Exercises

1. In `FailoverLoss`, what value of `min-replicas-max-lag` keeps loss under 20,000 writes?
2. A primary writes 50 MB/s. What backlog size lets a replica survive a 30-second disconnect without a full sync?

## Summary

Replication is asynchronous with a backlog for partial resync. Sentinel detects failure by quorum and fails over by majority vote; clients must discover the primary through it. Failovers lose acknowledged writes; `min-replicas-to-write` and `WAIT` reduce the loss, not eliminate it.
