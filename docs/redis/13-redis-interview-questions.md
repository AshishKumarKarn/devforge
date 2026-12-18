---
level: Senior
priority: critical
summary: Redis interview questions with model answers on data structures, the threading model, caching patterns, expiry and eviction, persistence, replication and Sentinel, cluster, transactions and scripts, rate limiting, locks and streams, plus two design questions with diagrams.
objectives:
  - Answer common Redis interview questions with mechanisms and trade-offs
  - Defend a Redis-based design under follow-up questions
related: [redis/index.md, hld/05-caching/redis.md, kafka/12-kafka-interview-questions.md]
refs: [redis-types, redis-evict, redis-persist, redis-clusterspec]
---
# Redis interview questions

Strong answers name the data structure or mechanism, the default, and what fails.

## Fundamentals

??? question "Why is Redis fast if it is single-threaded?"
    In-memory data structures with microsecond operations, no locks between commands, multiplexed non-blocking I/O, optional I/O threads for socket work. Round trips usually dominate, so pipelining and multi-key commands matter more than CPU.

??? question "Which data structure would you use for a leaderboard, and what are the costs?"
    A sorted set: ZADD or ZINCRBY to update, ZREVRANGE for the top N, ZREVRANK for a player's rank, all O(log n) via a skip list with spans. For hundreds of millions of players, shard by league or region.

??? question "How would you store user profiles?"
    A hash per user if fields are read or updated separately (compact listpack encoding while small), or a JSON string if read and written whole. Avoid one key per field.

## Caching

??? question "Walk me through cache-aside and its race conditions."
    Read from Redis; on a miss load from the database and set with a TTL. On writes, update the database, then delete the key. Deleting instead of updating avoids out-of-order overwrites; the remaining race (a slow reader writing an old value after the delete) is bounded by the TTL or fixed with delayed double delete or change-stream invalidation.

??? question "Your cache hit rate dropped and the database is overloaded. What do you check?"
    Evictions (maxmemory too low or wrong policy), a deploy that changed keys or serialization, mass expiry without jitter, a stampede on a hot key, missing negative caching under a scan of non-existent ids, or Redis failover that came up empty.

## Durability and availability

??? question "Can Redis lose data?"
    Yes: with RDB, since the last snapshot; with AOF everysec, about a second on power loss; on failover, writes not yet replicated because replication is asynchronous. min-replicas-to-write and WAIT reduce the window. Treat Redis as a cache or as a store with a known loss budget.

??? question "How does Redis Cluster shard data and handle failures?"
    CRC16 of the key or its hash tag modulo 16,384 slots, slots assigned to primaries, clients routing with MOVED and ASK; replicas promoted by election among primaries when a primary is unreachable for cluster-node-timeout.

## Concurrency

??? question "How do you implement an atomic check-and-set in Redis?"
    A Lua script or function that reads, checks and writes in one atomic step; or WATCH with MULTI/EXEC and retries under low contention. MULTI alone cannot branch on values and does not roll back.

??? question "How would you build a distributed lock with Redis, and what are its limits?"
    SET key token NX PX ttl to acquire, a script that deletes only if the value equals the token to release. Limits: TTL expiry during long pauses and failover losing the key can let two holders in; protect correctness with fencing tokens checked by the resource or database constraints.

## Design question: rate limiter for an API gateway

??? question "Design a distributed rate limiter for 50,000 requests per second across 40 gateway instances."
    A token bucket per API key in a Lua script on Redis Cluster, keyed so each client's bucket is one key in one slot, with tokens and a timestamp in a hash and a TTL on idle buckets. Gateways call it with a 20 ms timeout and fail open (allow, and log) if Redis is unavailable, with a coarse local limiter as a backstop. Return remaining tokens and reset time in headers.

```mermaid
flowchart LR
    C["clients"] --> G["40 gateway instances"]
    G --> L["local coarse limiter"]
    L --> R[("Redis Cluster, token bucket script per API key")]
    R --> G
    G --> S["backend services"]
```

Follow-ups: what if one customer's key is hot (it lives on one shard: give big customers a local quota share), how to change limits live (store the limit in the bucket hash), and why fail open (availability over strictness for most APIs; fail closed for expensive endpoints).

## Design question: session store

??? question "Design session storage for 20 million active users."
    A hash per session, keyed by a random session id, with a sliding TTL refreshed on activity (EXPIRE on each request, or only when less than half remains to save writes). About 6 GB of data by measured per-field costs; two cluster shards with replicas, AOF everysec, maxmemory with noeviction so sessions are never silently evicted, and alerts on memory. Losing a second of updates on failover only logs out a few users; sensitive state (payments) stays in the database.

## Summary

Know the structures (sorted sets, hashes, streams), the single-threaded model, cache-aside with stampede protection, the eviction policies and their default, the loss windows of persistence and replication, cluster slots and hash tags, and atomic scripts with fenced locks.
