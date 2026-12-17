---
level: Intermediate
objectives:
  - Choose a caching pattern and invalidation strategy
  - Name and prevent the five cache failure modes
related: [hld/05-caching/index.md, hld/05-caching/failure-modes.md, hld/05-caching/redis.md]
refs: [aws-cache, redis-evict, fbmemcache]
---
# Caching in eight minutes

## Patterns

| Pattern | Read | Write | Risk |
|---|---|---|---|
| Cache-aside | app loads on miss | DB, then delete key | stale window |
| Read-through | cache loads | DB, then delete | needs support |
| Write-through | warm | cache + DB synchronously | slower writes |
| Write-behind | warm | cache, DB later | data loss |
| Refresh-ahead | warm | reload before expiry | wasted work |

**Default**: cache-aside, delete after commit, TTL with jitter, CDC for completeness.

## Why delete, not update

Concurrent updates can reach the cache in the wrong order and leave an old value. Delete is idempotent and order-insensitive.

## Failure modes

| Mode | Fix |
|---|---|
| Stampede (one hot key expires) | single-flight, stale-while-revalidate, early probabilistic refresh, lock |
| Penetration (keys that never exist) | negative caching, Bloom filter, validation |
| Avalanche (many expire / cache dies) | TTL jitter, replicas, breaker, limit DB concurrency, gradual warm-up |
| Hot key | local cache with short TTL, key replicas |
| Pollution | separate caches, admission (W-TinyLFU) |

## Numbers

Hit ratio 95% → 99% cuts DB load 5×. Think in **misses per second**: 99% of 1M/s is still 10,000/s.

## Redis in five facts

1. Single-threaded command execution; avoid `KEYS`, large collections.
2. Replication asynchronous: acknowledged writes can be lost on failover.
3. Cluster: 16,384 slots, multi-key ops need one slot (hash tags).
4. Set `maxmemory` and an eviction policy; do not mix cache and durable data.
5. `SET NX PX` locks avoid duplicate work; correctness needs fencing.

## Rapid-fire questions

??? question "Delete before or after the DB write?"
    After the commit. Before allows a reader to reload the old value in between.

??? question "The cache was flushed and the DB fell over. What was missing?"
    A concurrency limit on loads, stale fallback, and gradual warm-up. The cache had become load-bearing without a plan for its absence.
