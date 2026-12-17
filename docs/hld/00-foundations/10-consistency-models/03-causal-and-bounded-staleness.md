---
level: Senior
summary: Causal consistency, the strongest model that stays available under partitions, and bounded staleness by versions or time.
objectives:
  - Define causal consistency and explain how it is implemented
  - Explain why causal consistency can remain available during partitions
  - Define bounded staleness and choose its K and T parameters
prereqs: [hld/00-foundations/10-consistency-models/02-session-guarantees.md, hld/00-foundations/09-time-and-ordering/03-logical-clocks.md]
related: [hld/00-foundations/09-time-and-ordering/04-event-ordering.md, hld/00-foundations/10-consistency-models/01-consistency-models.md]
refs: [cosmos-consistency, jepsen, ddia]
---
# Causal consistency and bounded staleness

## Causal consistency

**Guarantee**: writes that are **causally related** are seen by every process in the same order (causes before effects). Writes that are **concurrent** may be seen in different orders by different processes.

"Causally related" means happens-before: the same session wrote both, or the second writer had read the first write (directly or through a chain).

| Scenario | Causal? | Must everyone see them in order? |
|---|---|---|
| Alice posts, then Alice edits the post | yes (same session) | yes |
| Alice posts, Bob reads it and comments | yes (read then write) | yes |
| Alice and Bob each post independently | no (concurrent) | no |

**Why it matters**: causal consistency is the strongest model known to remain **available during network partitions** with low latency (no cross-region coordination on writes), while preventing the anomalies users notice most. Research has shown that no stronger model can be both always available and convergent in this sense.

**Implementation**: each write carries its **dependencies**: the versions it causally depends on, tracked with vector clocks, version vectors, or explicit dependency lists. A replica makes a write visible only after all its dependencies are visible locally (exactly like [causal delivery](../09-time-and-ordering/04-event-ordering.md#causal-delivery)). MongoDB offers causally consistent sessions; research systems such as COPS and Eiger explored scalable causal consistency across geo-replicated data.

**Cost**: dependency metadata, delayed visibility when a dependency is slow, and no protection against concurrent writes to the same object (they still need conflict resolution).

## Bounded staleness

**Guarantee**: reads may lag behind writes, but by **no more than a bound**:

- **K versions** (updates) of an item, or
- **T time** (for example 5 seconds),

whichever is reached first. Within the bound you get eventual-consistency performance; outside it, the system behaves strongly (it waits, throttles writes or refuses reads from stale replicas).

```mermaid
flowchart LR
    W["writes on primary region"] --> R["replica region"]
    R --> Q{"lag > K versions or > T seconds?"}
    Q -- no --> OK["serve read locally (fast, slightly stale)"]
    Q -- yes --> X["do not serve stale data: wait, redirect, or slow writes"]
```

**Documented example**: Azure Cosmos DB's bounded staleness level lets you configure K and T. Its documentation describes that for single-region-write accounts with several regions, data is replicated from the primary region to the read regions, and the lag between regions is kept below the configured amount; if a region's lag exceeds the bound, writes for that partition are throttled until staleness is back within the limit.

**When to use it**: applications that tolerate slightly stale reads but need a known worst case: stock tickers, leaderboards, inventory displays, analytics dashboards, global read replicas with an SLA on freshness.

**Choosing K and T**: from the business tolerance ("prices may be at most 10 s old") and the measured normal replication lag (the bound must comfortably exceed it, or the system will spend its time throttling).

## Putting the models together

| Model | Stale reads? | Order guarantee | Available during partition? | Coordination cost |
|---|---|---|---|---|
| Linearizable | no | real-time single order | no (minority side) | highest |
| Bounded staleness | up to K or T | within the bound | partly (stops when the bound is exceeded) | medium |
| Causal | yes | causes before effects | yes | dependency metadata |
| Session guarantees | yes, never your own or backwards | per session | yes (with sticky routing) | low |
| Consistent prefix | yes | history order | yes | low |
| Eventual | yes | none | yes | none |

## Engineering scenario

A trading dashboard served prices from replicas in three regions. Traders tolerated a second of delay but not stale prices during spikes, when lag sometimes reached 30 s without anyone knowing. The team switched the read path to bounded staleness with T = 2 s: replicas that fell further behind stopped serving prices and readers fell back to the primary region with a visible "delayed" indicator. Order entry itself always used the primary, with strong consistency.

## Common mistakes

- Expecting causal consistency to resolve concurrent writes to the same key: it does not.
- Setting a staleness bound below normal replication lag.
- Assuming "bounded" holds during a partition: the system must then choose to refuse or to exceed the bound.

## Interview questions

??? question "What is causal consistency, and why is it interesting?"
    Causally related writes are seen by everyone in the same order, concurrent ones may vary. It prevents the anomalies users notice (replies before posts, lost own writes) yet can be implemented without coordination on writes, so it remains available during partitions. **Follow-up:** "How is it implemented?" Track dependencies with version vectors or explicit lists, and make a write visible only after its dependencies.

??? question "What is bounded staleness?"
    Reads may lag by at most K versions or T time. Inside the bound reads are fast and local; beyond it, the system waits, redirects or throttles writes, so the worst case is known. **Follow-up:** "Give a use case." Global read replicas for prices or leaderboards with a freshness SLA.

## Exercises

1. A forum uses causal consistency. Which pairs of actions (post, reply, edit, like, delete) must appear in order, and which may not?
2. Choose K and T for a sports score service with a measured p99 replication lag of 300 ms. Justify the choice.

## Summary

Causal consistency orders causes before effects and stays available during partitions; it needs dependency tracking and still needs conflict resolution for concurrent writes. Bounded staleness caps how stale reads can be by versions or time. Choose the weakest model whose anomalies the product can tolerate.
