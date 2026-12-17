---
level: Intermediate
priority: critical
objectives:
  - Compare vertical and horizontal scaling with their real limits
  - Find the bottleneck and apply the right scaling dimension
  - Explain why statelessness matters and where state goes
related: [hld/02-scalability-reliability/availability-dr.md, hld/04-load-balancing/index.md, hld/06-databases/replication-sharding.md, hld/00-foundations/20-operating-at-scale/03-capacity-planning.md]
refs: [tail, aws-cell, sre-nalsd]
---
# Scalability

## Why systems stop scaling

A system scales if additional resources bring proportional additional capacity. Two things prevent that, described by the Universal Scalability Law:

- **Contention**: a part that must run serially (a lock, a leader, a hot row). By Amdahl's law, with 5% serial work, the speed-up is limited to 20 times, however many machines you have.
- **Coherence**: nodes must agree with one another. This cost grows with the number of *pairs*, so beyond a point, extra nodes make the system **slower**.

Scaling therefore means **removing coordination**, not adding machines.

## Vertical or horizontal

| | Vertical (bigger machine) | Horizontal (more machines) |
|---|---|---|
| Complexity | none | partitioning, balancing, partial failure |
| Limit | largest machine, hundreds of cores, terabytes of RAM | practically none, if coordination is avoided |
| Cost | above linear at the top end | linear, plus operational effort |
| Failure | everything | a fraction |
| Suited to | databases at first, caches | stateless services, partitionable data |

Vertical scaling is underrated. One large PostgreSQL server carries many businesses for years. Go horizontal for **availability** early (you need at least two of everything) and for **capacity** when numbers require it.

## Three dimensions (the scale cube)

```mermaid
flowchart LR
    M["one instance of everything"] --> X["X: clones behind a load balancer"]
    M --> Y["Y: split by function, services"]
    M --> Z["Z: split by data, shards, cells"]
```

| Axis | Solves | Does not solve |
|---|---|---|
| X, replicas | stateless CPU load, read load | write load, data size |
| Y, services | team independence, different resource profiles | one hot function |
| Z, shards | write load, data size, blast radius | queries across shards |

## Stateless services

A service is stateless if **any** instance can answer **any** request. State still exists, but somewhere suited to it: database, cache, client token, object storage. Benefits are simple balancing, rolling deployments, autoscaling. Session stickiness is a makeshift: it creates uneven load and loses sessions when instances die.

Some workloads are inherently stateful: WebSockets, stream processing, games. Then make ownership *explicit*: a registry of who owns which key, and a protocol for handing it over.

## Finding the bottleneck

```mermaid
flowchart TD
    A["Load test until latency bends upward"] --> B{"What is saturated?"}
    B -- "service CPU" --> C["profile, then X axis"]
    B -- "database CPU or IOPS" --> D["indexes, cache, replicas, then shard"]
    B -- "connections or pool" --> E["shorter hold times, proxy pooling"]
    B -- "nothing is" --> F["lock, hot key, or external limit"]
    C --> A
    D --> A
    E --> A
```

Removing one bottleneck exposes the next. Stop when the target is met with a margin.

### Order for data layers

1. Fix queries and indexes
2. Cache
3. Read replicas
4. Bigger machine
5. Split by function
6. Shard

Every step costs more than the one before and is harder to undo.

## Performance is not scalability

A system that answers one user in 5 ms and collapses at 1,000 users is fast, not scalable. One that answers in 300 ms for anyone, up to 10 million, is scalable, not fast. Adding a cache improves performance; partitioning improves scalability. Ask which is missing.

## Tail latency

With fan-out, rare slowness becomes normal. Countermeasures from "The Tail at Scale":

- **Hedged requests**: send a second request after the p95 time and take the first answer. Costs about 5% more load.
- Return partial results instead of waiting for the last shard.
- Keep background work away from request time, or synchronize it across replicas.
- Small queues, and cancel work nobody waits for.

Hedge only *idempotent* operations, and disable hedging under overload, or it makes matters worse.

## Engineering scenario: autoscaling made it worse

A shop scaled from 20 to 120 pods at a sale. Every pod opened a pool of 20 connections, so 2,400 connections hit a database with a limit of 1,000. New pods failed their health checks and were restarted. The service layer had been scaled against a **fixed** downstream capacity. Fixes: a connection proxy (PgBouncer or RDS Proxy), smaller pools, a pod maximum derived from the database limit, and load shedding at the gateway.

## Interview questions

??? question "A service must grow from 1,000 to 100,000 QPS. What do you ask first?"
    Read or write? Cacheable? What is limiting now? How large is the data, and does it have a natural partition key? Is growth steady or in bursts? 100,000 cacheable reads is an easy CDN problem. 100,000 writes to one counter is a completely different one.

??? question "Why does adding replicas not help a write-heavy database?"
    Each replica must apply every write, so write capacity stays that of one node. It even falls slightly with synchronous replication. Writes need partitioning, batching, or fewer writes.

??? question "What is a cell-based architecture?"
    Complete, independent copies of the stack, each serving a subset of customers. It is Z-axis scaling that limits the *blast radius*: a bad deployment or a poison request hits one cell. The router in front must stay very simple, since it is the remaining shared part.

## Exercises

1. Name the serial part of three systems you know. How would you reduce it?
2. Design the capacity limits of a chain gateway → service → database so that overload is rejected at the front.

## Summary

Scaling is the removal of coordination. Clone stateless parts, split functions, shard data, in the order of cost. Respect fixed downstream limits, and design for the tail.
