---
level: Senior
priority: critical
summary: Read your writes, monotonic reads, monotonic writes, writes follow reads and consistent prefix reads, with anomalies and implementations.
objectives:
  - Define the four session guarantees and consistent prefix reads
  - Recognise the anomaly each one prevents
  - Implement them on top of an eventually consistent replicated store
prereqs: [hld/00-foundations/07-replication/03-replication-lag.md]
related: [hld/00-foundations/10-consistency-models/03-causal-and-bounded-staleness.md, hld/00-foundations/10-consistency-models/01-consistency-models.md]
refs: [ddia, cosmos-consistency, jepsen]
---
# Session guarantees and consistent prefix reads

## Why session guarantees

Eventual consistency allows anomalies that confuse users even when global staleness is harmless. Terry and others (Bayou, 1994) defined four **session guarantees**: properties that hold for the operations of **one client session**, which can be provided cheaply without making the whole system strongly consistent.

## Read your writes (read my writes)

**Guarantee**: a read always reflects every write made earlier **in the same session**.

**Anomaly prevented**: a user updates their profile, refreshes, and sees the old version.

```mermaid
sequenceDiagram
    participant U as User session
    participant L as Leader
    participant F as Lagging replica
    U->>L: write bio = "SRE at X" (position 120)
    U->>F: read bio, replica at position 110
    Note over F: violates read your writes unless the read waits or is redirected
```

**Implementations**: read from the leader for things the user may have modified (their own profile, or anything within a minute of a write); the client remembers the position or timestamp of its last write and reads only from replicas that have caught up to it; sticky routing to the replica the write went to. Across devices, the "session" must be the user, not the browser, so the last-write position must be stored centrally.

## Monotonic reads

**Guarantee**: if a session has read a value, later reads never return an **older** value.

**Anomaly prevented**: time going backwards: a new comment appears, then disappears on the next refresh because the second read went to a more-lagging replica.

**Implementations**: route each session to the same replica (by hashing the user ID); or track the highest position seen and only read from replicas at or beyond it.

## Monotonic writes

**Guarantee**: writes from one session are applied **in the order** the session made them, on every replica.

**Anomaly prevented**: a user changes their password and then changes it back; a replica applies the second change before the first and ends up with the wrong password.

**Implementations**: send a session's writes through one leader or partition; or attach per-session sequence numbers and have replicas apply in sequence.

## Writes follow reads (session causality)

**Guarantee**: if a session reads a value and then writes, the write is ordered **after** the write that produced what it read, on every replica.

**Anomaly prevented**: Bob reads Alice's post and replies; on some replica the reply exists but the post does not, so others see a reply to nothing.

**Implementations**: the write carries the dependencies (positions or version vectors) of what the session has read; replicas apply it only after those dependencies.

## Consistent prefix reads

**Guarantee**: if a sequence of writes happens in a certain order, anyone reading sees them in that order: a **prefix** of the history, never a later write without the earlier ones.

**Anomaly prevented**: an observer sees the answer before the question.

```mermaid
sequenceDiagram
    participant P1 as Partition 1 (fast)
    participant P2 as Partition 2 (slow)
    participant O as Observer
    Note over P2: "How far is the moon?" written first
    Note over P1: "About 384,000 km" written second
    O->>P1: read
    P1-->>O: "About 384,000 km"
    O->>P2: read
    P2-->>O: nothing yet
    Note over O: sees the answer without the question
```

This is mostly a problem in **partitioned** databases, where different partitions replicate independently. **Implementations**: write causally related data to the same partition (the whole conversation on one partition), or track causal dependencies across partitions.

## Summary table

| Guarantee | Scope | Prevents | Typical implementation |
|---|---|---|---|
| Read your writes | one session | own update disappears | read from the leader or a caught-up replica |
| Monotonic reads | one session | values going backwards | sticky replica or position tracking |
| Monotonic writes | one session | own writes reordered | single leader/partition per session, sequence numbers |
| Writes follow reads | one session | effect visible without its cause | dependency tracking on writes |
| Consistent prefix | all readers | out-of-order history across partitions | same partition for related writes, causal tracking |

Together, the four session guarantees give **causal consistency** for each session's view. Azure Cosmos DB's **session** level provides read your writes, monotonic reads, monotonic writes and writes follow reads within a session, using a session token; its **consistent prefix** level guarantees that reads never see out-of-order writes.

## Engineering scenario

A social app spread reads across five replicas round-robin. Users complained that likes "flicker": a like count went 10, 11, 10, 11 across refreshes. Routing each user to a replica by consistent hashing of the user ID (with fallback that only moves to a replica at least as fresh) gave monotonic reads; reading the user's own actions from the leader for 30 s after each write gave read your writes. No change to the database's consistency level was needed.

## Common mistakes

- Treating a browser session as the scope when users switch devices.
- Load balancing each request independently across replicas.
- Assuming a single partition's guarantees hold across partitions (consistent prefix).

## Interview questions

??? question "Explain read your writes and how you would implement it."
    After a user writes, their subsequent reads must reflect the write. Implement by reading the user's own data from the leader (always, or for a period after a write), or by tracking the log position of the user's last write and reading only from replicas that have reached it. **Follow-up:** "Across devices?" Store the last-write position per user centrally.

??? question "What is the difference between monotonic reads and read your writes?"
    Read your writes is about seeing your own writes. Monotonic reads is about never seeing older data after newer data, whoever wrote it. A system can provide either without the other.

??? question "What is consistent prefix, and where does it break?"
    Readers see writes in the order they happened. It breaks in partitioned systems where causally related writes land on partitions with different replication lag.

## Exercises

1. Design a replica-routing layer that provides read your writes and monotonic reads using log positions. What does the client store?
2. Give a real product example for each of the five anomalies.

## Summary

Session guarantees fix the anomalies users notice: their own writes disappearing, time going backwards, their writes reordered, effects without causes. Consistent prefix keeps everyone's view in history order. All can be built cheaply on eventual consistency with routing and position tracking.
