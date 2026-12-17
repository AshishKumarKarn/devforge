---
level: Senior
priority: critical
summary: Quorum reads and writes, sloppy quorums, hinted handoff, read repair, anti-entropy, and how to handle partially applied writes.
objectives:
  - Explain quorum conditions w + r > n and their limits
  - Explain read repair, hinted handoff and anti-entropy
  - Handle partial writes, where a write succeeded on some replicas only
prereqs: [hld/00-foundations/07-replication/01-replication-overview.md]
related: [hld/00-foundations/06-storage-engines/03-merkle-trees.md, hld/00-foundations/09-time-and-ordering/03-logical-clocks.md, hld/06-databases/dynamodb.md]
refs: [dynamo, cassandra-repair, ddia, jepsen]
---
# Leaderless replication, quorums and partial writes

## How leaderless replication works

There is no leader. The client (or a coordinator node acting for it) sends each write to **all n replicas** of the key and considers it successful when **w** of them acknowledge. A read asks **r** replicas and takes the newest version among the answers, using version numbers or vector clocks.

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant A as Replica A
    participant B as Replica B
    participant D as Replica C (down)
    C->>A: write x = 5, version 7
    C->>B: write x = 5, version 7
    C-xD: write (fails)
    A-->>C: ok
    B-->>C: ok
    Note over C: w = 2 reached, success
    C->>A: read x
    C->>D: read x (recovered, has version 6)
    A-->>C: x = 5, v7
    D-->>C: x = 4, v6
    Note over C: return v7, and repair C with v7
```

## Quorums

With n replicas, writes waiting for w and reads asking r:

```text
w + r > n   ⇒   every read set overlaps every write set in at least one replica
```

| Setting (n = 3) | Effect |
|---|---|
| w = 2, r = 2 | standard quorum: tolerates one unavailable node for both reads and writes |
| w = 3, r = 1 | fast reads; any node down blocks writes |
| w = 1, r = 3 | fast writes; any node down blocks reads |
| w = 1, r = 1 | fastest, no overlap: reads may be stale |

**Quorums are not linearizability.** Even with w + r > n, stale reads remain possible: concurrent writes and reads, a write that failed on some nodes but succeeded on others (see below), sloppy quorums, clock-based last-write-wins and node restores from old backups. Quorums make staleness unlikely, not impossible.

## Keeping replicas in sync

| Mechanism | How | Catches |
|---|---|---|
| **Read repair** | a read that sees a stale replica writes the newer value back to it | frequently read keys |
| **Hinted handoff** | when a replica is down, another node stores the write with a "hint" and delivers it when the replica returns | short outages |
| **Anti-entropy** | a background process compares replicas with [Merkle trees](../06-storage-engines/03-merkle-trees.md) and copies differences | everything, including rarely read keys |

**Sloppy quorum**: during a partition, if the key's home replicas are unreachable, accept writes on other reachable nodes (with hints). This increases write availability but means a read quorum may not overlap the write quorum until the hints are delivered.

## Detecting concurrent writes

Replicas can receive concurrent writes to the same key in different orders. Last-write-wins makes them converge by **discarding** all but one write, including writes that were acknowledged to clients. To keep every write, the store must recognise which writes are **concurrent** (neither knew about the other) and which **supersede** earlier ones. A per-key version number does this on a single replica:

1. The server keeps a version number per key, incremented on every write, stored with the value.
2. A **read** returns all current values (siblings) and the latest version number.
3. A client must **read before writing**, and send back the version it read plus the **merged** values.
4. On a write with version v, the server overwrites all values with version ≤ v, but **keeps** values with a higher version as siblings: they were written concurrently.

```mermaid
sequenceDiagram
    participant C1 as Client 1
    participant S as Server (cart)
    participant C2 as Client 2
    C1->>S: write [milk], no prior version
    S-->>C1: version 1
    C2->>S: write [eggs], no prior version
    S-->>C2: version 2, siblings [milk], [eggs]
    C1->>S: write [milk, flour] based on version 1
    S-->>C1: version 3, keeps [eggs] (concurrent), replaces [milk]
    C2->>S: write [eggs, milk, ham] based on version 2 (merged siblings)
    S-->>C2: version 4, keeps [milk, flour] (concurrent with 4)
```

No write is lost, but the application must **merge siblings** (a union for a cart, with tombstones so that removed items do not reappear), or use CRDTs that merge automatically. With several replicas, one version number per replica per key forms a **version vector** (see [logical clocks](../09-time-and-ordering/03-logical-clocks.md#version-vectors)); Riak sends it to clients as a "causal context".

## Partial writes: the problem

A write is sent to three replicas with w = 2. Only one acknowledges before the timeout. The client is told **"failed"**, but:

- the write is **not rolled back** on the replica that applied it (leaderless stores have no distributed transaction);
- later reads may or may not see it, depending on which replicas they reach;
- read repair may **spread** the "failed" write to the other replicas, so it eventually succeeds after all.

The same ambiguity exists in any distributed write: a timeout tells you nothing about whether the write happened.

```mermaid
flowchart LR
    W["write x = 9 (w = 2)"] --> A["replica A: applied"]
    W --> B["replica B: timeout"]
    W --> C["replica C: timeout"]
    A --> R["client told: failure"]
    R --> Q{"later read with r = 2"}
    Q -->|"A and B"| S1["sees 9, repairs B"]
    Q -->|"B and C"| S2["sees old value"]
```

## How to handle partial writes

1. **Make writes idempotent and retry them.** Give every write a unique ID or a deterministic version; retrying until success is then safe, and a "failed" write that actually landed does no harm.
2. **Treat timeouts as "unknown", not "failed".** Tell the user "processing" and reconcile, rather than "failed, try again" with a new ID.
3. **Use conditional writes** (compare-and-set, lightweight transactions in Cassandra) when the outcome must be all-or-nothing.
4. **Version values with vector clocks or version vectors**, so that concurrent or partial writes are detected and resolved deterministically instead of silently overwritten by clock-based last-write-wins.
5. **Run anti-entropy repair regularly**, at least within the tombstone grace period, so that partial writes and deletes converge everywhere.
6. **Do not use a leaderless store as a lock or a counter** that requires atomicity; use consensus-backed primitives.

In leader-based systems the equivalent is a transaction that may or may not have committed when the connection dropped: the remedy is the same (idempotency keys, query the outcome).

## Engineering scenario

An inventory service on Cassandra wrote reservations with `QUORUM` and retried on timeout with a **new** reservation ID. Under a network blip, the first attempt had landed on one replica, read repair later propagated it, and the retry created a second reservation: stock was decremented twice. The fix used a deterministic reservation ID derived from the order ID, so retries overwrote the same row, plus a lightweight transaction for the final stock decrement.

## Common mistakes

- Believing w + r > n gives linearizability.
- Retrying non-idempotent writes after a timeout.
- Never running repair, so deleted data reappears after tombstones are purged.
- Last-write-wins with unsynchronised clocks silently dropping writes.

## Interview questions

??? question "What is a quorum in leaderless replication, and does it guarantee strong consistency?"
    Writes wait for w acknowledgements, reads ask r replicas, and w + r > n ensures overlap. It does not guarantee linearizability: concurrent operations, partial writes, sloppy quorums and LWW can still yield stale or lost data. **Follow-up:** "How would you get linearizable operations?" A consensus-based protocol, such as Cassandra lightweight transactions (Paxos) for the critical operations.

??? question "A write timed out after reaching one of three replicas. What happens, and how do you handle it?"
    It is not rolled back; reads may see it or not, and read repair may propagate it. Treat the result as unknown, retry idempotently with the same ID, and rely on versions and repair to converge.

??? question "Explain read repair, hinted handoff and anti-entropy."
    Read repair fixes stale replicas detected during reads. Hinted handoff stores writes for an unavailable replica on another node and delivers them later. Anti-entropy compares replicas in the background with Merkle trees and copies differences.

## Exercises

1. For n = 5, list every (w, r) combination that satisfies w + r > n. Which tolerate two failed nodes for both reads and writes?
2. Show a sequence of events in which a read with w = r = 2, n = 3 returns a value older than one returned by an earlier read.

## Summary

Leaderless systems write to and read from quorums; w + r > n gives overlap but not linearizability. Read repair, hinted handoff and anti-entropy make replicas converge. A partial write is neither committed nor rolled back: handle it with idempotent retries, versioning and repair.
