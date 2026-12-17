---
level: Senior
priority: critical
summary: What CAP really says, whether it is "mostly C versus A", and PACELC's latency versus consistency trade-off.
objectives:
  - State CAP precisely with its definitions of consistency, availability and partition tolerance
  - Explain why the practical choice is between C and A during a partition, and its limits
  - Use PACELC to describe the trade-off when there is no partition
prereqs: [hld/00-foundations/03-data-guarantees/01-acid-and-base.md]
related: [hld/07-distributed-systems/index.md, hld/00-foundations/10-consistency-models/01-consistency-models.md, quick-revision/hld/cap-consistency.md]
refs: [cap12, pacelc, dynamo, spanner, jepsen, ddia]
---
# CAP and PACELC

## The theorem

Eric Brewer presented the CAP conjecture in 2000; Seth Gilbert and Nancy Lynch proved a formal version in 2002. In that formal version:

| Letter | Precise meaning | Common misreading |
|---|---|---|
| **C**onsistency | **linearizability**: every read sees the most recent completed write, as if there were one copy of the data | "ACID consistency" or "replicas eventually agree" |
| **A**vailability | **every** request received by a **non-failing** node gets a non-error response (no time limit, but it must not wait forever) | "high uptime" or "99.99%" |
| **P**artition tolerance | the system keeps working (according to C or A) when the network drops or delays any number of messages between nodes | "partitions are rare, so we can skip them" |

**The theorem**: when a network partition occurs, a system cannot provide both linearizability and availability. A node cut off from the others must either **answer** (possibly with stale data, or accepting a write the others do not know about), giving up C, or **refuse or wait** until the partition heals, giving up A.

```mermaid
sequenceDiagram
    participant C1 as Client 1
    participant N1 as Node 1
    participant N2 as Node 2
    participant C2 as Client 2
    C1->>N1: write x = 2
    N1--xN2: replicate, network partition
    C2->>N2: read x
    alt choose availability (AP)
        N2-->>C2: x = 1, stale
    else choose consistency (CP)
        N2-->>C2: error or wait until the partition heals
    end
```

## "Pick two of three" is misleading

CAP is often drawn as a triangle with three combinations: CA, CP, AP. That picture is wrong in an important way. **In a distributed system you cannot choose to have no partitions**: networks drop packets, switches fail, cables get cut, GC pauses look like partitions. P is not a design choice; it is a fact about the environment. A "CA" system is either a single node, or a system that silently breaks one of its guarantees when a partition happens.

Brewer himself made this point in 2012 ("CAP Twelve Years Later"). So:

## Is CAP in distributed systems mostly a choice between C and A?

**Yes, during a partition, and only then.** That is the correct short answer, with four refinements that separate a senior answer from a textbook one:

1. **Only while partitioned.** CAP says nothing about normal operation, which is most of the time. There, the real trade-off is latency versus consistency (PACELC, below).
2. **The choice need not be global.** It can differ per operation, per data type or per user. A shop can stay available for browsing and the cart (AP) while refusing to confirm payments it cannot verify (CP). Cassandra and DynamoDB let you choose per request.
3. **Both definitions are extreme.** CAP's C is linearizability, the strongest model. Many useful models in between (causal consistency, read-your-writes) can stay available during partitions. CAP's A means *every* non-failing node answers; a "CP" system like a Raft cluster remains available on the majority side of a partition, and only the minority side refuses. In practice, both kinds of system are "available" most of the time.
4. **It is about the partition, not about node failures.** A crashed node is not the issue: CAP talks about nodes that are alive but cannot communicate. Detection matters too: a node cannot tell a partition from a slow network, which is why timeouts effectively make the decision.

| System behaviour during a partition | Classification | Examples |
|---|---|---|
| Minority side refuses writes (and linearizable reads) | CP | Raft- or Paxos-based stores: etcd, ZooKeeper, Spanner; HBase |
| Every reachable replica accepts reads and writes; conflicts reconciled later | AP | Dynamo-style stores; Cassandra and Riak in their usual configurations; DNS |

## PACELC

Daniel Abadi (2012) extended CAP to cover the normal case:

> **If** there is a **P**artition, choose between **A**vailability and **C**onsistency; **E**lse (normal operation), choose between **L**atency and **C**onsistency.

The *else* part is the everyday cost. Keeping replicas consistent requires coordination: a write waits for other replicas (possibly in another region) to acknowledge, a linearizable read may contact a quorum or the leader. Skipping that coordination is faster but may return stale data.

```mermaid
flowchart TD
    Q{"Is there a network partition?"} -- yes --> P{"A or C?"}
    Q -- no --> E{"L or C?"}
    P --> PA["PA: stay available, accept divergence"]
    P --> PC["PC: refuse or wait to stay consistent"]
    E --> EL["EL: answer from the nearest replica, fast, maybe stale"]
    E --> EC["EC: coordinate, slower, always current"]
```

| Class | Meaning | Examples (Abadi's 2012 classification; depends on configuration) |
|---|---|---|
| **PA/EL** | available under partition, low latency normally | Dynamo, Cassandra, Riak |
| **PC/EC** | consistent always, pay in availability and latency | Spanner-like systems, VoltDB/H-Store, BigTable/HBase |
| **PA/EC** | consistent normally, available under partition | MongoDB in the configuration Abadi analysed |
| **PC/EL** | low latency normally, consistent under partition | Yahoo! PNUTS |

**The cost of EC is measurable**: a write that waits for a replica in another region adds at least one cross-region round trip (tens to hundreds of milliseconds). Spanner pays a commit wait for clock uncertainty on top of consensus. Many systems are configurable: Cassandra `QUORUM` versus `ONE`, DynamoDB strongly consistent versus eventually consistent reads, Cosmos DB's five levels.

## How to use this in an interview

1. Identify the data and the operations that would be harmed by staleness or by divergent writes (money, stock, uniqueness, permissions).
2. For those: CP behaviour (and EC normally). Say what the user sees during a partition: an error, a retry, a read-only mode.
3. For the rest: AP (and EL), with a conflict strategy and session guarantees such as read-your-writes.
4. Quantify: "a quorum read in one region adds about 1 ms; a cross-region synchronous write adds about 70 ms".

## Engineering scenario

A ticketing platform kept seat inventory in an AP store replicated across two regions. During a 4-minute inter-region network failure, both regions kept selling, and 340 seats were sold twice. The redesign split the data: seat reservations went to a per-venue CP partition (one home region per venue, consensus within it), while the event catalogue and search stayed AP. During a partition, users far from the venue's home region now see "booking temporarily unavailable" for a few minutes instead of a double-booked seat.

## Common mistakes

- Claiming a distributed system is "CA".
- Treating CAP's C as ACID's C.
- Saying "we chose AP" without explaining how conflicts are resolved.
- Ignoring the else-branch: most latency complaints come from EC coordination, not from partitions.

## Interview questions

??? question "Is CAP mostly about choosing between consistency and availability?"
    Yes, but only during a partition, because partitions cannot be ruled out in a distributed system. Outside partitions the trade-off is latency versus consistency (PACELC). The choice can also be made per operation rather than for the whole system, and there are useful consistency models weaker than linearizability that remain available. **Follow-up:** "Give an example of per-operation choice." Browsing and cart writes accept stale or merged data; checkout requires a consistent stock decrement and fails rather than oversell.

??? question "Why can't we have a CA distributed system?"
    Because the network can always partition. When it does, a node must either answer without coordination (losing C) or not answer (losing A). Claiming CA means ignoring what happens in that case.

??? question "What does PACELC add to CAP?"
    The normal-operation trade-off: even without partitions, consistency requires coordination, which costs latency. Systems choose low latency (EL) or consistency (EC) in the common case, which affects users far more often than partitions do.

??? question "Is a Raft-based database unavailable during a partition?"
    Only on the minority side. The majority elects or keeps a leader and continues; minority nodes refuse writes and linearizable reads. So it is CP in CAP terms, yet highly available for most clients if they can reach the majority.

## Exercises

1. Classify five data types in a ride-hailing app by the CAP/PACELC behaviour each needs. Describe what the user sees during a partition.
2. For a store you use, find the configuration options that move it between EL and EC.

## Summary

CAP: during a partition, choose linearizability or availability; partitions are not optional, so "CA" is not a real option. That choice is per operation and only matters during partitions. PACELC adds the everyday cost: consistency needs coordination, coordination costs latency.
