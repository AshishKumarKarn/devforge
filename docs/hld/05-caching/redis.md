---
level: Senior
priority: critical
objectives:
  - Explain Redis's execution model, persistence and replication
  - Select data structures for typical problems
  - Operate Redis Cluster knowing its limits
prereqs: [hld/05-caching/index.md]
related: [hld/04-load-balancing/rate-limiting.md, hld/04-load-balancing/consistent-hashing.md, hld/07-distributed-systems/consensus.md]
refs: [redis-persist, redis-clusterspec, redis-cluster, redis-evict, redis-zset, redis-geo, redis-lua, redis-lock, hll, fencing]
---
# Redis architecture

!!! tip "Go deeper"
    The [Redis and Caching course](../../redis/index.md) covers encodings, eviction, persistence, replication, cluster, Lua, locks, streams and Spring Data Redis in depth, observed on Redis 8.8.

## Why Redis is fast

Data lies in memory, structures are specialised, and commands are executed by **one thread**. No locks, no context switches, and every command is atomic. Since version 6, additional threads may read and write sockets; execution remains single-threaded.

The reverse side: **one slow command blocks everybody**. `KEYS *`, `SMEMBERS` on a million elements or a long Lua script stop all clients. Use `SCAN`, limit collection sizes, and delete large keys with `UNLINK`.

## Data structures

| Structure | Use | Key commands |
|---|---|---|
| String | cache, counter, lock | `SET k v EX 60 NX`, `INCRBY` |
| Hash | object with fields | `HSET`, `HINCRBY` |
| List | simple queue | `LPUSH`, `BLMOVE` |
| Set | membership, tags | `SADD`, `SINTER` |
| **Sorted set** | leaderboard, time index, delay queue, sliding log | `ZADD`, `ZRANGE BYSCORE`, `ZRANK` |
| Stream | log with consumer groups | `XADD`, `XREADGROUP`, `XACK` |
| HyperLogLog | count distinct in 12 KB with 0.81% standard error | `PFADD`, `PFCOUNT` |
| Geo | radius search, built on sorted sets | `GEOADD`, `GEOSEARCH` |
| Bitmap | daily activity per user | `SETBIT`, `BITCOUNT` |

Sorted sets combine a hash table (member → score) with a **skip list** (order by score), hence O(log n) for insertion and rank.

## Persistence

| | RDB snapshot | AOF log |
|---|---|---|
| Content | complete state at intervals | every write command |
| Loss on crash | minutes | about 1 s with `everysec` |
| Restart | fast | slower, replay |
| Cost | `fork` and copy-on-write, memory peak | disk writes, periodic rewriting |

Both can be combined. For a pure cache, switch persistence off. And even with `appendfsync always`, a failover can lose acknowledged writes, since **replication is asynchronous**.

## Availability and scale

```mermaid
flowchart TB
    C["cluster-aware client with slot map"] --> M1["primary A: slots 0-5460"]
    C --> M2["primary B: slots 5461-10922"]
    C --> M3["primary C: slots 10923-16383"]
    M1 -. "async" .-> R1["replica A"]
    M2 -. "async" .-> R2["replica B"]
    M3 -. "async" .-> R3["replica C"]
    M1 <--> M2
    M2 <--> M3
```

- **Sentinel**: monitors one primary with replicas and performs failover. No sharding.
- **Cluster**: 16,384 hash slots, `CRC16(key) mod 16384`. Nodes exchange state by gossip, and a majority of primaries decides on failover. On a wrong node, the client receives `MOVED` and updates its map.

Limits of the cluster: operations over several keys need the same slot. A **hash tag** forces that, `cart:{42}:items` and `cart:{42}:total`. Too many keys with one tag create a hot shard. Large single keys cannot be divided.

## Memory policy

Set `maxmemory` and a policy: `allkeys-lru` or `allkeys-lfu` for a cache, `noeviction` if data must not vanish (then writes fail when full). **Do not mix** cache and durable data in one instance, because one policy applies to both. LRU is approximated by sampling. Leave memory for `fork`, buffers and fragmentation: plan about 60 to 70% for data.

## Distributed locks

```text
SET lock:invoice:42 <random token> NX PX 10000
```

Release by script only if the token still matches; otherwise you delete someone else's lock. This is good enough to **avoid duplicate work**. It does not guarantee **correctness**: a GC pause longer than the expiry yields two holders, and failover can lose the lock. For correctness the protected resource must check a [fencing token](../07-distributed-systems/consensus.md#distributed-locks-and-fencing), or the uniqueness must be enforced by the database.

## Engineering scenario: a leaderboard for 50 million players

`ZADD lb:2026-12 score player`, rank via `ZREVRANK` in O(log n). 50 million members need about 5 GB in one key, and that key lives on **one** shard with perhaps 100,000 updates/s. At higher rates: partition by score range, so the global rank is the sum of sizes of higher ranges plus the local rank. Or show exact ranks only for the top 100,000 and percentiles for the rest. Users cannot distinguish rank 8,123,456 from 8,123,460. Asking about the required precision removed the problem.

## Interview questions

??? question "Redis is single-threaded. How does it serve 100,000 requests per second?"
    Work per command takes about a microsecond in memory, I/O is multiplexed with epoll, and pipelining reduces round trips. The network and system calls usually limit first, hence I/O threads. To use more cores, run several shards.

??? question "Redis or Memcached?"
    Memcached: multi-threaded, only strings, simple and efficient for large pure caches. Redis: structures, scripts, persistence, replication. Most teams choose Redis for flexibility. Valkey is the community fork created after Redis changed its licence in 2024.

??? question "Could Redis be the primary database?"
    If the data fits in memory and you accept losing about a second of writes on failure, yes: sessions, presence, ranking with rebuildable data. Not for orders or payments.

??? question "What happens to writes during a cluster failover?"
    The slots of the failed primary are unavailable for some seconds. Writes that were confirmed but not yet replicated are lost. With a partition, the old primary in the minority accepts writes until `cluster-node-timeout` and then stops; those writes are discarded.

## Exercises

1. Design keys and commands for "last 50 notifications per user, count of unread".
2. Compute the memory for 10 million sessions of 1 KB, and select policy, shards and replicas.

## Summary

Single-threaded, in memory, rich structures. Avoid slow commands and giant keys. Replication is asynchronous, so do not trust it with irreplaceable data. Locks avoid effort, not errors.
