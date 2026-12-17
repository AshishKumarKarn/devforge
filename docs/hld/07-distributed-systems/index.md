---
level: Senior
priority: critical
objectives:
  - Explain why partial failure makes distribution different in kind
  - State CAP precisely and apply PACELC
  - Use ACID and BASE without slogans
related: [hld/07-distributed-systems/consistency-models.md, hld/07-distributed-systems/consensus.md, hld/07-distributed-systems/clocks.md, hld/06-databases/replication-sharding.md]
refs: [cap12, pacelc, sre-consensus, spanner, jepsen]
---
# Distributed systems: failure, CAP and PACELC

## Why distribution is different

On one machine, an operation succeeds or fails. Across a network there is a third result: **unknown**. You sent a request and received no answer. Was it lost on the way? Is the server slow? Did it execute, and only the answer was lost? You cannot distinguish these cases from outside.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C-xS: case 1: request lost, nothing happened
    C->>S: case 2: request arrives, server crashes before work
    C->>S: case 3: work done
    S--xC: response lost
    Note over C: all three look the same: timeout
```

Everything in this chapter follows from this: timeouts, retries, idempotency, quorum, consensus.

### The fallacies

The network is *not* reliable, latency *not* zero, bandwidth *not* unlimited, the network *not* secure, topology *not* constant, and there is *not* one administrator. Every assumption you make silently is an outage you have not had yet.

### Failure models

!!! tip "Deep dive"
    Unreliable networks, timeouts, process pauses, truth by majority and system models: [Partial failures and system models](../00-foundations/05-distributed-fundamentals/04-partial-failures-and-system-models.md).

- **Crash-stop**: node stops for good. **Crash-recovery**: returns with what was on disk. The normal assumption.
- **Omission**: messages lost.
- **Gray failure**: the node is slow or fails for some. The hardest to detect, because its health check is green.
- **Byzantine**: node lies. Relevant for blockchains and aviation, rarely within a company.

## CAP, precisely

During a **network partition (P)**, a replicated system must choose between:

- **C**, *linearizability*: every read sees the latest completed write, as if there were only one copy
- **A**: **every** non-failed node answers every request

```mermaid
flowchart LR
    subgraph left["Side A"]
        U1["writes x = 2"] --> N1["node 1"]
    end
    subgraph right["Side B"]
        U2["reads x"] --> N2["node 2, still x = 1"]
    end
    N1 -. "partition" .-x N2
    N2 --> CP["CP: refuse or time out"]
    N2 --> AP["AP: answer 1, stale"]
```

Frequent errors:

- "Choose two of three". Partitions are not an option you may decline. The choice exists only **during** a partition: C or A.
- "CA systems". A single-node database is not a distributed system to which CAP applies.
- The C in CAP is **not** the C in ACID. ACID's C means that invariants are maintained.
- CAP's A is stricter than availability in an SLA. A CP system with a majority quorum can have 99.99%, since only the minority side refuses.
- Systems are not uniformly CP or AP. The choice can be made **per operation**: DynamoDB offers both reads, Cassandra consistency levels.

## PACELC

CAP says nothing about normal operation. PACELC adds: **if P, then A or C; Else (E), latency (L) or consistency (C)**.

| System, typical configuration | During partition | Otherwise |
|---|---|---|
| Cassandra, Dynamo style | A | L |
| DynamoDB, eventual reads | A | L |
| Spanner, etcd, ZooKeeper | C | C |
| PostgreSQL, asynchronous replicas read | depends on the failover set-up | L |
| PostgreSQL, synchronous quorum | C | C |

The second half matters daily. Partitions are rare, but **every** write to a synchronous quorum over 70 ms costs at least 70 ms.

## Choosing in practice

Ask what costs more: a wrong answer or none?

| Operation | Preference | Reason |
|---|---|---|
| Shopping cart, add | A | merge later; lost sales cost more |
| Booking the last seat | C | selling twice costs more |
| Profile picture | A, L | stale is harmless |
| Payment authorization | C | money |
| Cash machine when offline | A with limit | banks permit small amounts and settle the difference |

The cash machine shows the mature answer: **A with bounded risk and later compensation**. Many "strong" requirements turn out to be that when you ask the business.

## ACID and BASE

**ACID**: atomicity, consistency (invariants), isolation, durability. **BASE**: basically available, soft state, eventual consistency. BASE is not a guarantee but a description of what you lack. A useful statement would be: "converges within 5 s at p99, users see their own writes, conflicts are resolved by version".

## Interview questions

??? question "Is MongoDB, Kafka or Redis CP or AP?"
    Ask for configuration. Kafka with `acks=all` and `min.insync.replicas=2` refuses writes if too few replicas are in sync: it prefers consistency. With `unclean.leader.election.enable=true` it prefers availability and may lose data. Labels are less informative than the behaviour of a specific operation.

??? question "Can a system be both consistent and highly available?"
    In CAP's strict sense, not during a partition. In practice, yes to a large extent: with five replicas in three zones, a majority survives the loss of a zone. Google describes Spanner as technically CP, but with partitions so rare on its private network that users may treat it as highly available.

??? question "What is the worst kind of failure in production?"
    Gray failure. A node with 5% packet loss or a slow disk passes health checks while it delays every request that touches it. You need comparison between nodes (outlier detection), timeouts and end-to-end metrics from the user's view.

## Exercises

1. For five operations of your system, write down: stale or refuse? Who decided it?
2. Use `tc netem` or Toxiproxy to add 2 s latency to a dependency and observe what breaks.

## Summary

Timeouts mean "unknown". CAP forces a choice only during partitions, PACELC describes the daily price. Decide per operation, based on the cost of being wrong.
