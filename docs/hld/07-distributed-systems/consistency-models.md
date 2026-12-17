---
level: Senior
priority: critical
objectives:
  - Order consistency models by strength with an example for each
  - Calculate quorums and explain their limits
  - Choose the weakest model that satisfies the user
prereqs: [hld/07-distributed-systems/index.md]
related: [hld/06-databases/replication-sharding.md, hld/07-distributed-systems/consensus.md, core-java/13-java-memory-model/happens-before.md]
refs: [jepsen, dynamo, ddb-cons, spanner, pacelc]
---
# Consistency models and quorums

## Why models

With several copies, "read" is no longer a clear operation. A consistency model is a **contract**: it states which results a read may return. Stronger contracts make applications simple and the system slow. It is the same idea as the [Java Memory Model](../../core-java/13-java-memory-model/index.md), but with replicas instead of CPU cores.

## The hierarchy

```mermaid
flowchart TB
    SS["Strict serializability: transactions in real-time order"] --> LIN["Linearizability: single objects in real-time order"]
    SS --> SER["Serializability: some serial order of transactions"]
    LIN --> SEQ["Sequential: one order for all, not necessarily real time"]
    SEQ --> CAU["Causal: cause before effect"]
    CAU --> SES["Session guarantees: read your writes, monotonic reads"]
    SES --> EV["Eventual: copies converge, some time"]
```

| Model | Guarantee | Violation you would notice |
|---|---|---|
| **Linearizable** | once a write is finished, all see it | you pay, reload, "unpaid" |
| **Sequential** | all see the same order | two observers see two posts in different order |
| **Causal** | dependent events in order; independent ones in any order | answer without the question |
| **Read your writes** | you see your own changes | your comment vanished |
| **Monotonic reads** | time does not run backwards | message appears, then disappears |
| **Eventual** | without new writes, all converge | all of the above |

**Linearizability and serializability are different.** The first concerns recency of *single objects*; the second isolation of *transactions* with several objects. Serializable systems may read from an old snapshot. Both together are *strict serializability*, as Spanner provides.

**Causal consistency** is the strongest model that remains available during partitions (in its usual variants). It matches human intuition for social applications.

## Quorums

With N replicas, W write confirmations and R read answers: if **R + W > N**, read and write sets overlap, so at least one answer contains the newest acknowledged write.

| N, W, R | Property |
|---|---|
| 3, 2, 2 | balanced, tolerates one failure |
| 3, 3, 1 | fast reads, a write fails with one node down |
| 3, 1, 1 | fast, only eventual |
| 5, 3, 3 | tolerates two failures |

```mermaid
flowchart LR
    W["write v2, W = 2"] --> A["A: v2"]
    W --> B["B: v2"]
    C["C: v1, missed it"]
    R["read, R = 2"] --> B
    R --> C
    B --> N["newest version wins: v2, repair C"]
```

### Quorum alone is not linearizable

- A write in progress can be seen by one reader (which asked the updated node) and not by a *later* reader. Read repair *before* answering helps.
- A write that failed at W nodes may remain on some, and reappear later.
- *Sloppy quorum*: if home nodes are unreachable, others accept writes temporarily. This increases availability and invalidates the overlap.
- With last write wins, clock deviation decides who is "newest".

For true linearizability with conditional updates you need consensus (Raft, Paxos).

### Healing replicas

**Read repair** on reading, **hinted handoff** for nodes that were briefly absent, and **anti-entropy** with Merkle trees, which compare hash trees and transfer only differing ranges.

## Detecting concurrency

**Last write wins** drops one of two concurrent changes. **Version vectors** recognise whether A is based on B or the two are concurrent, and leave resolution to the application. **CRDTs** are data types whose merging is commutative, associative and idempotent, so copies converge automatically:

```java title="GCounter.java"
import java.util.*;

public class GCounter {
    private final Map<String, Long> counts = new HashMap<>();
    void increment(String node) { counts.merge(node, 1L, Long::sum); }
    long value() { return counts.values().stream().mapToLong(Long::longValue).sum(); }
    void merge(GCounter other) { other.counts.forEach((n, c) -> counts.merge(n, c, Math::max)); }

    public static void main(String[] args) {
        var eu = new GCounter(); var us = new GCounter();
        eu.increment("eu"); eu.increment("eu"); us.increment("us");
        eu.merge(us); us.merge(eu); us.merge(eu);       // merging twice does no harm
        System.out.println(eu.value() + " " + us.value());
    }
}
```

```text title="Output"
3 3
```

CRDTs cannot express global limits ("never below zero"), since that requires coordination.

## Practical approach

1. Start from what the **user** must not see.
2. Grant session guarantees to almost everyone; they are cheap (a version token, or routing to one replica).
3. Pay for linearizability only with money, uniqueness, locks and leader election.
4. Write down the bound: "up to 5 s behind at p99", and **measure** it.

## Engineering scenario

Users reported that "deleted" photos reappeared. The delete went to the leader; the next page load read from a replica 3 s behind; and the *cache* then stored that old state for 10 minutes. The combination of two harmless delays produced a serious error. Solution: after a change, the client sends the log position as a token, and the read service selects a sufficiently advanced replica or the leader, also for cache filling.

## Interview questions

??? question "With N=3, W=2, R=2: is the system strongly consistent?"
    It normally returns the latest *completed* write. It is not necessarily linearizable: partial and concurrent writes, sloppy quorums and timestamps create exceptions. State what extra is needed: read repair before the answer, or consensus.

??? question "How do you provide read-your-writes with asynchronous replicas?"
    Remember the log position of the last write (in the session or a cookie), and read only from a replica that has reached it, with the leader as fallback. Simpler: read from the leader for n seconds after a write. For several devices, store the token on the server.

??? question "Which consistency does a chat need?"
    Per conversation, the same order for all and causality, which is achieved by one partition with a sequencer. Between conversations nothing. Presence and read receipts may be eventual. Differentiating is the point of the answer.

## Exercises

1. Show with a time diagram how R + W > N still permits a non-linearizable read.
2. Define the guarantee for each data type of an online shop: product, stock, basket, order, review.

## Summary

Models are contracts about reads. Linearizable for money and uniqueness, causal and session guarantees for people, eventual for the rest. R + W > N gives overlap, not magic.
