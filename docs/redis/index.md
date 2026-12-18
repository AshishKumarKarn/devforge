---
level: Senior
priority: critical
summary: Redis in depth for Java engineers, data structures and encodings, the single-threaded event loop and pipelining, caching patterns and stampedes, expiry and eviction, persistence, replication and Sentinel, Redis Cluster, transactions and Lua, rate limiting and locks, streams, Spring Data Redis defaults, operations and interview questions.
objectives:
  - Choose Redis structures and patterns that fit the access pattern
  - Predict Redis behaviour under memory pressure, failover and load
  - Run Redis from Spring with safe defaults and operate it in production
related: [hld/05-caching/redis.md, hld/00-foundations/04-building-blocks/02-cache-patterns.md, spring-boot/index.md]
refs: [redis-types, redis-evict, redis-persist, spring-data-redis]
---
# Redis and Caching

The [HLD Redis page](../hld/05-caching/redis.md) shows where Redis fits in a design. This course covers how it works inside, what its defaults do, and how to use it from Java without the usual incidents.

How the examples were checked:

- **Observed on a real server.** Blocks labelled *Observed* were copied from a scratch **Redis 8.8.0** server (and a cluster-mode node and a replica) started for this course: encodings and memory, config defaults, pipelining timings, MULTI and WATCH, Lua and functions, expiry, eviction under `maxmemory`, replication and `WAIT`, streams and consumer groups, and deleting big keys.
- **Spring facts read from the jars.** Spring Data Redis **4.2.1**, Lettuce **7.8.0** and Spring Boot **4.2.1** defaults were printed from the libraries; the Spring configuration and service code compile against them.
- **Mechanisms are modelled in plain Java** and run on every build: a skip list with rank, the event loop under a slow command, cache stampedes, approximate LRU, durability windows, failover loss, CRC16 key slots (matching `CLUSTER KEYSLOT` for every sample key), rate limiters, fenced locks and memory planning.

Versions in this course: **Redis 8.8**, **Spring Boot 4.2**, **Spring Data Redis 4.2**, **Lettuce 7.8**, **Java 25+**.

```mermaid
flowchart TD
    D["01 data structures and encodings"] --> E["02 event loop and pipelining"]
    E --> C["03 caching patterns"]
    C --> X["04 expiry and eviction"]
    X --> P["05 persistence"]
    P --> R["06 replication and Sentinel"]
    R --> CL["07 Redis Cluster"]
    CL --> T["08 transactions, Lua and functions"]
    T --> RL["09 rate limiting and locks"]
    RL --> S["10 streams and pub/sub"]
    S --> J["11 Redis from Java and Spring"]
    J --> O["12 operating Redis"]
    O --> I["13 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **Adding a cache to a Spring service** | [Caching patterns](03-caching-patterns.md) → [Expiry and eviction](04-expiry-and-eviction.md) → [Java and Spring](11-redis-from-java-and-spring.md) |
| **Rate limits or locks** | [Transactions and Lua](08-transactions-lua-and-functions.md) → [Rate limiting and locks](09-rate-limiting-and-locks.md) |
| **Running Redis reliably** | [Persistence](05-persistence-rdb-and-aof.md) → [Replication](06-replication-and-sentinel.md) → [Cluster](07-redis-cluster.md) → [Operations](12-operating-redis.md) |
| **Interview next week** | [Data structures](01-data-structures-and-encodings.md) → [Caching patterns](03-caching-patterns.md) → [Interview questions](13-redis-interview-questions.md) |
| **Day before** | [Redis revision sheet](../quick-revision/redis/redis.md) |

## Topic map

<!-- topic-map -->
