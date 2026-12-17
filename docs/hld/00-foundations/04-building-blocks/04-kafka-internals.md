---
level: Staff
priority: critical
summary: Log segments and indexes, the produce path, ISR, high watermark and leader epochs, consumer groups, idempotence, transactions, compaction and KRaft.
objectives:
  - Explain how a partition is stored on disk and how an offset is located
  - Explain replication with the ISR, high watermark and leader epochs, and what acks and min.insync.replicas guarantee
  - Explain consumer groups, idempotent producers, transactions, compaction and the KRaft controller quorum
prereqs: [hld/00-foundations/04-building-blocks/03-message-queues.md, hld/08-messaging/kafka.md]
related: [hld/00-foundations/04-building-blocks/04-kafka-sizing-and-limits.md, hld/08-messaging/delivery-semantics.md, hld/00-foundations/07-replication/04-leader-failover.md, hld/00-foundations/08-consensus/02-raft.md, hld/00-foundations/08-consensus/04-two-phase-commit.md]
refs: [kafka-design42, kafka-broker42, kafka-kraft42, kafka40, kafka42, kip-98, kip-101, kip-848]
---
# Kafka internals

The [Kafka architecture lesson](../../08-messaging/kafka.md) covers what Kafka is and how to use it. This page opens the box: how bytes are laid out on disk, how replication decides what is committed, and how consumer groups, exactly-once and the controller work. Configuration names and defaults below are from the Apache Kafka 4.2 documentation.

## Storage: a partition is a directory of segments

Each partition replica is a directory on a broker, for example `orders-3/`. The log inside is split into **segments**; only the newest (the **active** segment) receives writes.

```text
orders-3/
  00000000000000000000.log        records, offsets 0 .. 1,045,227
  00000000000000000000.index      offset index: offset -> byte position (sparse)
  00000000000000000000.timeindex  time index: timestamp -> offset (sparse)
  00000000000001045228.log        active segment: base offset in the file name
  00000000000001045228.index
  00000000000001045228.timeindex
  leader-epoch-checkpoint         epoch -> first offset of that epoch
```

| Detail | Value or behaviour |
|---|---|
| Segment size | `log.segment.bytes`, default 1 GiB; also rolled by time (`log.roll.hours`) |
| Index density | an offset-index entry roughly every `log.index.interval.bytes` = 4 KiB of records |
| Retention | deletes whole **closed segments** past `log.retention.hours` (default 168, 7 days) or a size limit; the active segment is never deleted |
| Records | written in **batches**: a header (base offset, producer ID, epoch, sequence, CRC, attributes such as compression and transactional flag) plus records with deltas |

**Finding offset 1,050,000**: choose the segment whose base offset is the largest one ≤ the target (binary search over file names), binary-search that segment's sparse `.index` for the nearest lower entry, then scan forward at most about 4 KiB. The same structure serves "seek to timestamp" through the `.timeindex`.

This is an append-only log like the ones in the [storage engines](../06-storage-engines/index.md) group, but without key lookups: Kafka only ever reads by offset.

## Why it is fast

| Technique | Effect |
|---|---|
| **Sequential I/O** | appends and reads at the tail are sequential |
| **OS page cache** | Kafka does not keep its own cache; recent data is served from the kernel's page cache. Kafka also does not `fsync` each write: its design documents that durability comes from replication, not from flushing each write |
| **Zero-copy** | data is sent from page cache to the socket with `sendfile` on Linux, skipping copies into user space (not possible when TLS encryption is applied in the broker) |
| **Batching and compression** | producers batch per partition (`linger.ms`, `batch.size`) and compress whole batches; brokers store and forward them compressed |
| **Partitioning** | independent partitions spread load over brokers and disks |

## The produce path

```mermaid
sequenceDiagram
    participant P as Producer
    participant L as Partition leader
    participant F1 as Follower 1
    participant F2 as Follower 2
    P->>P: serialize, partition by key hash, add to per-partition batch
    P->>L: ProduceRequest(batch, acks = all)
    L->>L: append to active segment, LEO = 105
    F1->>L: Fetch(from offset 100)
    L-->>F1: records 100..104
    F2->>L: Fetch(from offset 100)
    L-->>F2: records 100..104
    F1->>L: Fetch(from 105), proves it has up to 104
    F2->>L: Fetch(from 105)
    Note over L: every ISR member has 104, so high watermark = 105
    L-->>P: ack (offsets 100..104)
```

Followers **pull** from the leader with the same Fetch API consumers use. The offset a follower asks for tells the leader how far it has replicated.

## Replication: ISR, high watermark, leader epochs

| Term | Meaning |
|---|---|
| **LEO** (log end offset) | the next offset to be written on a replica |
| **ISR** (in-sync replicas) | the leader plus followers that are caught up. A follower is removed if it has not fetched, or not reached the leader's LEO, for `replica.lag.time.max.ms` (default 30 s) |
| **High watermark (HW)** | the offset up to which **every ISR member** has the data. Records below the HW are **committed**; consumers can read only below it |
| **Leader epoch** | a counter incremented each time leadership changes; stored with every batch and in `leader-epoch-checkpoint` |

Kafka's design documents that a message is committed when all replicas in the ISR have it, and that with this model and **f + 1 replicas, a topic tolerates f failures** without losing committed messages. This differs from a majority quorum: the ISR shrinks when followers fall behind, so writes continue with fewer replicas. The guard against shrinking too far is:

| Setting | Effect |
|---|---|
| `acks=0` | the producer does not wait: fastest, may lose data silently |
| `acks=1` | the leader has written it: lost if the leader dies before followers fetch |
| `acks=all` (`-1`) | every **current ISR member** has it |
| `min.insync.replicas` | with `acks=all`, the write fails (`NotEnoughReplicas`) if the ISR is smaller than this. The usual durable setup is replication factor 3, `min.insync.replicas=2`, `acks=all` |
| `unclean.leader.election.enable` | default false. If true, a replica **outside** the ISR may become leader when all ISR members are gone: available again, but committed messages may be lost |

**Leader epochs fix truncation.** Originally, a follower that restarted truncated its log to its own high watermark, which in some failure sequences lost committed data or let replicas diverge. KIP-101 changed this: a restarting follower asks the leader where the follower's last epoch ended (`OffsetsForLeaderEpoch`) and truncates exactly to that point. This is the same idea as Raft's term check on log entries.

## The controller: KRaft

Kafka needs one authority for cluster metadata: topics, partitions, which broker leads each partition, the ISR of each partition, configurations. Since **Kafka 4.0, this runs only in KRaft mode**; ZooKeeper is no longer supported.

- A small set of **controller** nodes (typically 3 or 5) form a **Raft quorum**. Their replicated log is the internal `__cluster_metadata` topic.
- The **active controller** (the Raft leader) makes decisions, such as electing a new partition leader from the ISR when a broker dies, and writes them as records to the metadata log.
- **Brokers replicate the metadata log** as observers and apply it to their in-memory view, so metadata changes propagate as a stream instead of as many RPCs.
- Snapshots of the metadata keep the log bounded.

Note the two levels: **Raft** decides cluster metadata; partition data uses **ISR replication**, whose leader is chosen by that Raft-backed controller.

## Consumer groups

```mermaid
flowchart LR
    subgraph G["consumer group 'billing'"]
        C1["consumer 1: partitions 0, 1"]
        C2["consumer 2: partitions 2, 3"]
    end
    GC["group coordinator (a broker)"] --- C1 & C2
    C1 & C2 -->|"commit offsets"| OFF[("__consumer_offsets, compacted")]
```

- Each group has a **group coordinator**: the broker leading the partition of the internal `__consumer_offsets` topic to which the group ID hashes (50 partitions and replication factor 3 by default).
- Each partition is assigned to **one** consumer in the group, so parallelism is capped by the partition count.
- Consumers **commit** the offset of the next record to read into `__consumer_offsets`, a compacted topic, so only the latest offset per group and partition is kept.
- **Rebalancing**: the classic protocol made every consumer rejoin and stop consuming while partitions were reassigned ("stop the world"). **KIP-848**, generally available in Kafka 4.0, moves assignment to the broker-side coordinator and reconciles incrementally: only the consumers whose partitions change are affected.
- **Share groups** (KIP-932, production-ready in Kafka 4.2) let several consumers read the **same** partition with per-record acknowledgement, giving queue semantics.

Delivery semantics come from the order of processing and committing: commit before processing gives at-most-once, after processing gives at-least-once. See [delivery semantics](../../08-messaging/delivery-semantics.md).

## Idempotent producer

A producer retry after a lost acknowledgement used to write the batch twice. With idempotence (the default since Kafka 3.0, `enable.idempotence=true`):

- the broker gives each producer a **producer ID** (PID) and epoch;
- each batch carries a **sequence number** per partition;
- the partition leader remembers the last sequence numbers per PID and **drops duplicates** and rejects gaps.

This gives exactly-once **writes per partition per producer session**, without coordination.

## Transactions: exactly-once across partitions

KIP-98 added transactions so that a group of writes across partitions, together with consumer offset commits, become visible atomically. This is what makes read-process-write pipelines (Kafka Streams) exactly-once.

```mermaid
sequenceDiagram
    participant P as Producer (transactional.id)
    participant TC as Transaction coordinator
    participant A as Partition A leader
    participant B as Partition B leader
    P->>TC: InitProducerId (fences older instances with the same id)
    P->>TC: AddPartitionsToTxn(A, B)
    P->>A: produce (transactional batch)
    P->>B: produce (transactional batch)
    P->>TC: EndTxn(commit)
    TC->>TC: write PrepareCommit to __transaction_state
    TC->>A: write COMMIT marker
    TC->>B: write COMMIT marker
    TC->>TC: write CompleteCommit
```

- The **transaction coordinator** is the broker leading the `__transaction_state` partition for the `transactional.id`. Its log of transaction states makes the coordinator recoverable.
- **Zombie fencing**: a restarted producer with the same `transactional.id` gets a higher epoch, and the old instance's writes are rejected.
- Consumers with `isolation.level=read_committed` read only up to the **last stable offset** (LSO): the first offset of any still-open transaction. Aborted records are filtered out using the abort markers.
- The commit is a [two-phase commit](../08-consensus/04-two-phase-commit.md) in structure: decide and log at the coordinator, then write markers to every participant partition. Because the coordinator's decision is in a replicated log, a coordinator failure does not leave the transaction blocked.

Exactly-once holds **inside Kafka**. Side effects in external systems (a database write, an email) still need idempotency or the outbox pattern.

## Log compaction

With `cleanup.policy=compact`, Kafka keeps at least the **latest record for each key** instead of deleting by age. The tail of the log is rewritten by a background cleaner; records keep their original offsets, so offsets become sparse. A record with a null value is a **tombstone**; it is removed after `delete.retention.ms`. Compaction turns a topic into a durable changelog: `__consumer_offsets`, Kafka Streams state stores and CDC topics depend on it.

## Engineering scenario

A team ran replication factor 3 with `acks=all` but left `min.insync.replicas=1`. During a disk slowdown, two followers dropped out of the ISR. Writes kept succeeding with the leader as the only ISR member, and producers believed every write was replicated. The leader's disk then failed, and about 40 minutes of acknowledged orders were gone, because no other replica had them. With `min.insync.replicas=2`, producers would have received `NotEnoughReplicas` errors and failed visibly instead of losing data silently.

## Common mistakes

- `acks=all` with `min.insync.replicas=1`, which can degrade to a single copy.
- Enabling unclean leader election on topics that must not lose data.
- More consumers than partitions in a group (the extra ones sit idle).
- Expecting exactly-once to cover external side effects.
- Too many partitions per broker: each has segment files, index files and replication traffic.

## Interview questions

??? question "What is the high watermark in Kafka, and why can consumers not read beyond it?"
    The offset up to which all in-sync replicas have the data. Records below it are committed and survive leader failure; records above it might be truncated if the leader fails, so consumers would otherwise see data that later disappears. **Follow-up:** "What is the last stable offset?" For read-committed consumers, the first offset of an open transaction, which can be below the high watermark.

??? question "How does Kafka avoid losing acknowledged messages?"
    Replication factor at least 3, `acks=all` so the leader waits for the ISR, `min.insync.replicas=2` so the ISR cannot shrink to the leader alone, unclean leader election disabled, and leader epochs so followers truncate correctly after failures.

??? question "How does Kafka achieve exactly-once processing?"
    Idempotent producers (PID plus sequence numbers) remove duplicates from retries. Transactions make writes to several partitions plus the consumer's offset commit atomic, using a transaction coordinator, commit markers and read-committed consumers. Zombie producers are fenced by epoch.

??? question "What does KRaft replace, and how does it work?"
    It replaced ZooKeeper for metadata (removed in Kafka 4.0). Controllers form a Raft quorum whose log is `__cluster_metadata`; the active controller writes decisions to it and brokers replicate and apply it.

??? question "Why is Kafka fast even though it writes to disk?"
    Sequential appends, the OS page cache, zero-copy transfer with `sendfile`, batching with compression end to end, and partitioning across brokers. It relies on replication for durability rather than syncing every write.

## Exercises

1. A topic has replication factor 3 and `min.insync.replicas=2`. Walk through what producers with `acks=all` experience as one, then two, followers fail.
2. Describe what a consumer with `read_committed` sees when a producer aborts a transaction in the middle of a partition.

## Summary

A Kafka partition is a directory of append-only segments with sparse offset and time indexes, served from the page cache with zero-copy. Committed means replicated to the whole ISR, marked by the high watermark; `acks=all` with `min.insync.replicas` sets durability, and leader epochs make truncation safe. A Raft quorum (KRaft) manages metadata. Consumer groups assign partitions through a coordinator; idempotent producers and transactions give exactly-once inside Kafka.
