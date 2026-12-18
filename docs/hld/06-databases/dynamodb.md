---
level: Senior
objectives:
  - Explain DynamoDB's partitioning, replication and capacity model
  - Design keys and indexes from access patterns
  - Separate the Dynamo paper from the DynamoDB service
prereqs: [hld/06-databases/replication-sharding.md]
related: [hld/07-distributed-systems/consensus.md, hld/14-famous-system-designs/url-shortener.md]
refs: [ddb-core, ddb-pk, ddb-cons, ddb-gsi, ddb-limits, ddb-paper, dynamo]
---
# DynamoDB architecture

!!! tip "Go deeper"
    The [AWS course](../../aws/index.md) applies this on AWS: [DynamoDB capacity, hot partitions and conditional writes](../../aws/06-databases-aurora-and-dynamodb.md), plus IAM, S3, SQS, resilience and cost.

## Why it exists

Amazon found that many critical services needed only access by key, but always at the same low latency, at any size, and without operational effort. DynamoDB sells **predictability**: it offers few operations, and all of them scale.

!!! info "Dynamo is not DynamoDB"
    The 2007 *Dynamo* paper describes a leaderless system with consistent hashing, sloppy quorums and vector clocks. The *DynamoDB* service uses a **leader per partition**, elected with Multi-Paxos, according to the 2022 USENIX paper. Confusing the two is a common interview error.

## Architecture

```mermaid
flowchart TB
    C["client"] --> RR["request router: auth, limits"]
    RR --> MD["partition metadata, heavily cached"]
    RR --> P1
    subgraph P1["partition replication group, three zones"]
        L["leader: writes, strong reads"]
        R1["replica"]
        R2["replica"]
        L --> R1
        L --> R2
    end
```

- The hash of the **partition key** determines the partition. Within it, items are sorted by **sort key**.
- A write is confirmed when a **majority of the three replicas** has it durably in the log.
- **Eventually consistent** reads (default) go to any replica and cost half. **Strongly consistent** reads go to the leader.
- A partition holds about **10 GB** and up to **3,000 read units and 1,000 write units per second**. Beyond that, DynamoDB splits it.

| Unit | Meaning |
|---|---|
| 1 read unit | one strongly consistent read/s up to 4 KB, or two eventually consistent |
| 1 write unit | one write/s up to 1 KB |

Adaptive capacity moves throughput to where it is needed, and can isolate a hot item. It cannot lift the limit per partition. **One item with over 1,000 writes/s remains a problem.**

## Modelling

Start with the list of queries. Example shop:

| Query | Key condition |
|---|---|
| Customer profile | `PK = CUST#7`, `SK = PROFILE` |
| Customer's orders, newest first | `PK = CUST#7`, `SK begins_with ORDER#`, descending |
| Order with lines | `PK = ORDER#91`, all `SK` |
| Open orders per warehouse | GSI1: `PK = WH#3#OPEN`, `SK = created_at` |

Putting several entity types in one table (*single-table design*) allows reading related items with **one** query. It also makes the table difficult to understand and analytics difficult. Use it where the reduction in requests matters.

### Secondary indexes

| | GSI | LSI |
|---|---|---|
| Partition key | any | same as the table |
| Created | any time | only with the table |
| Consistency | eventual only | strong possible |
| Capacity | its own | shared with the table |
| Limit | none per key | 10 GB per partition key |

A **sparse index** contains only items that have the attribute. `openSince` exists only on open orders, so the index lists exactly those.

Caution: if a GSI in provisioned mode has too little write capacity, it throttles writes to the **table**.

### Avoiding hot partitions

`PK = 2026-12-17` for events concentrates all writes. Better `2026-12-17#<0..31>` with random or computed suffix, and 32 parallel queries on reading.

## Important features

- **Conditional writes**: `attribute_not_exists(PK)` for uniqueness and idempotency, `version = :v` for optimistic locking.
- **Transactions**: up to 100 items, at twice the unit cost.
- **Streams**: change log for CDC, 24 hours retention.
- **TTL**: free deletion, but with a delay, so filter expired items when reading.
- **Global tables**: multi-region replication, by default asynchronous with last writer wins.
- **Query against Scan**: `Scan` reads, and charges for, the whole table. Filters apply *after* reading.

## When not to use it

Unknown or changing queries, reporting, many relations, items over 400 KB, or strong need to be independent of a provider. Small systems are usually better served by PostgreSQL.

## Interview questions

??? question "How would you count likes on a viral post in DynamoDB?"
    Atomic `ADD` on one item is limited to about 1,000/s. Split: `POST#9#LIKES#<0..49>` gives 50,000/s; sum on reading, cached for a second. Alternatively write events to a stream and aggregate. Store who liked as separate items with a conditional write, so that a user counts once.

??? question "Why can a strongly consistent read fail while an eventual one succeeds?"
    The strong one needs the leader. If it has just failed or is in a partition, there is a short gap until a new one is elected. Other replicas can still deliver older data. This is CAP at partition level.

??? question "How do you guarantee a unique email address?"
    An additional item `PK = EMAIL#a@b.com` with `attribute_not_exists`, in one transaction with the user. Secondary indexes do not enforce uniqueness.

## Exercises

1. Model a ticket system: tickets by project, by assignee and status, comments by ticket. One table or several?
2. Calculate read and write units for 2,000 writes/s of 1.5 KB and 10,000 eventual reads/s of 6 KB.

??? success "Solution to exercise 2"
    Writes: 1.5 KB rounds to 2 units, so 4,000 WCU. Reads: 6 KB rounds to 2 units of 4 KB; eventual halves that, so 1 per read: 10,000 RCU. At least four partitions for writes.

## Summary

One leader per partition, quorum over three zones, hard limits per partition. Design keys from queries, scatter hot ones, use conditions for correctness. Its restrictions are the reason for its predictability.
