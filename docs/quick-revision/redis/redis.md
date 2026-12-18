---
level: Senior
priority: critical
summary: One-page revision of Redis, types and encodings, the single thread and pipelining, cache-aside and stampedes, TTL and eviction defaults, RDB and AOF, replication, Sentinel and Cluster, transactions and Lua, rate limiters and locks, streams, Spring Data Redis defaults and operations.
related: [redis/index.md, redis/13-redis-interview-questions.md, hld/05-caching/redis.md]
refs: [redis-types, redis-evict, spring-data-redis]
---
# Redis revision sheet

Versions: Redis 8.8.0, Spring Data Redis 4.2.1, Lettuce 7.8.0, Spring Boot 4.2.1.

## Types and encodings

- Strings, hashes, lists, sets, sorted sets, streams, HyperLogLog, bitmaps, geo.
- Small = listpack or intset; large = hashtable, quicklist, skiplist. Hash: 512 entries or 64-byte values. Sets and sorted sets: 128. One big value converts the whole key.
- 100,000 string keys took 6,230 KiB; the same data in 1,000 hashes took 2,044 KiB.
- Sorted set: hash + skip list with spans, O(log n) rank and range.

## Event loop

- One thread executes commands, so each command is atomic and one slow command (`KEYS`, big `DEL`, `HGETALL` on huge hashes, long Lua) blocks all clients.
- `SCAN` instead of `KEYS`, `UNLINK` instead of `DEL`.
- Round trips dominate: 10,000 SETs took 800 ms one by one and 6 ms pipelined. A pipeline is not atomic.

## Caching

- Cache-aside: update the database, then `DEL` the key. TTL on everything, with jitter.
- Stampede: rebuild lock (`SET NX PX`), probabilistic early refresh, stale-while-revalidate.
- Negative caching for missing ids. Hot keys: local cache or client-side caching.

## Expiry and eviction

- Plain `SET` clears a TTL (`KEEPTTL` keeps it). Per-field hash TTL with `HEXPIRE` (7.4+).
- Expiry is lazy on access plus an active sampling cycle (hz 10).
- `maxmemory` 0 and `noeviction` by default: writes fail with OOM when full. Caches: `allkeys-lru` or `allkeys-lfu`.
- Approximate LRU with 5 samples is within about half a point of true LRU.

## Persistence

- RDB: forked snapshot, loses since last save; default save 3600 1 300 100 60 10000.
- AOF `everysec` (default fsync) loses about 1 s on power loss; `always` loses nothing, slowly. RDB preamble on.
- Fork + copy-on-write can nearly double memory: keep headroom, disable transparent huge pages.

## Replication, Sentinel, Cluster

- Asynchronous replication, 1 MB backlog by default, replicas read-only. `WAIT` returns replica acknowledgements; `min-replicas-to-write` 0 (off) by default.
- Sentinel: quorum marks the primary down, majority elects a leader, which promotes a replica; clients ask Sentinel for the primary.
- Cluster: CRC16 mod 16,384 slots; hash tags `{...}` co-locate keys; MOVED updates the map, ASK is a one-off; `cluster-node-timeout` 15 s; multi-key operations only within a slot.

## Atomicity

- MULTI/EXEC isolates commands with no rollback; a queue-time error aborts everything.
- WATCH for optimistic checks. Lua scripts and functions for read-decide-write; pass every key in KEYS.

## Patterns

- Rate limits: fixed window (2x boundary bursts), sliding log (exact, memory), token bucket script (smooth).
- Locks: `SET key token NX PX ttl`, compare-and-delete to release; expiry needs fencing tokens for correctness.
- Streams: consumer groups, pending list, `XACK`, `XAUTOCLAIM`, trim with `MAXLEN ~`. Pub/sub keeps nothing.

## Spring and operations

- Spring defaults: no cache TTL, nulls cached, JDK serialization, prefix `name::`; Lettuce command timeout 60 s. Set TTLs, JSON, a short timeout and a cache error handler.
- `@Cacheable(sync = true)` serialises misses per instance only.
- Watch memory vs maxmemory, evictions, hit rate, slow log, latency, clients, replication. ACLs, private networks, TLS.
