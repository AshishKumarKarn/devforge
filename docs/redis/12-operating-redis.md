---
level: Staff
summary: Running Redis in production, memory planning from measured per-key costs with headroom for forks, fragmentation and buffers in a runnable planner, big keys (deleting a 1M-field hash blocked for 116 ms while UNLINK did not), hot keys, SLOWLOG and latency monitoring, the metrics that matter, ACLs and network security, and upgrades.
objectives:
  - Size and shard a Redis deployment
  - Find and fix big keys, hot keys and slow commands
  - Secure and monitor Redis
related: [redis/05-persistence-rdb-and-aof.md, redis/07-redis-cluster.md, hld/00-foundations/20-operating-at-scale/index.md]
refs: [redis-latency, redis-memopt, redis-acl, redis-scan]
---
# Operating Redis

## Plan memory

```java title="MemoryPlanner.java"
/** Size a Redis deployment from measured per-key costs, then add the headroom that persistence and replication need. */
public class MemoryPlanner {
    public static void main(String[] args) {
        // Measured on Redis 8.8.0: 100,000 string keys "user:N:name" -> "NameN" used 6,230 KiB,
        // the same data as 1,000 hashes of 100 fields used 2,044 KiB.
        double bytesPerStringKey = 6230.0 * 1024 / 100_000;
        double bytesPerHashField = 2044.0 * 1024 / 100_000;

        long sessions = 20_000_000;            // active sessions
        int fieldsPerSession = 12;
        double asStrings = sessions * fieldsPerSession * bytesPerStringKey;
        double asHashes = sessions * (fieldsPerSession * bytesPerHashField + 90);   // + one key's overhead per session

        double gb = 1024.0 * 1024 * 1024;
        System.out.printf("measured: %.0f bytes per small string key, %.0f bytes per small hash field%n", bytesPerStringKey, bytesPerHashField);
        System.out.printf("20 M sessions x 12 fields as separate keys: %.1f GB%n", asStrings / gb);
        System.out.printf("20 M sessions as one hash each:             %.1f GB%n", asHashes / gb);

        double data = asHashes / gb;
        double fragmentation = data * 0.2;                 // mem_fragmentation_ratio around 1.2
        double copyOnWrite = data * 0.5;                   // snapshot or AOF rewrite under heavy writes
        double buffers = 1.0;                              // replication backlog, client output buffers
        double total = data + fragmentation + copyOnWrite + buffers;
        System.out.printf("data %.1f + fragmentation %.1f + copy-on-write %.1f + buffers %.1f = %.1f GB per primary%n",
            data, fragmentation, copyOnWrite, buffers, total);
        int shards = (int) Math.ceil(total / 6.0);         // at most 6 GB per shard keeps forks, restarts and resyncs quick
        System.out.printf("with at most 6 GB per shard: %d primaries, %d replicas, maxmemory about %.1f GB each%n",
            shards, shards, data / shards * 1.1);
    }
}
```

```text title="Output"
measured: 64 bytes per small string key, 21 bytes per small hash field
20 M sessions x 12 fields as separate keys: 14.3 GB
20 M sessions as one hash each:             6.4 GB
data 6.4 + fragmentation 1.3 + copy-on-write 3.2 + buffers 1.0 = 11.8 GB per primary
with at most 6 GB per shard: 2 primaries, 2 replicas, maxmemory about 3.5 GB each
```

- Measure your own data with `MEMORY USAGE key` on samples and `INFO memory` before and after loading, as the planner's inputs were measured.
- `used_memory` is what Redis allocated; `used_memory_rss` is what the OS sees. Their ratio (`mem_fragmentation_ratio`) above about 1.5 means wasted memory; `activedefrag yes` reclaims it gradually.
- Smaller shards fork, restart, resync and fail over faster. Many teams cap a shard at a few to 25 GB.

## Big keys

A collection with millions of members is slow to read whole, to migrate between cluster nodes and to delete:

```text title="Observed: deleting a 1,000,000-field hash, Redis 8.8.0"
MEMORY USAGE bighash       51,166,476 bytes
DEL bighash                -> 1, SLOWLOG: 116,090 microseconds, the server blocked for 116 ms
UNLINK bighash2            -> 1, not in SLOWLOG (threshold 1 ms): freed in a background thread
```

```text title="Observed: lazy freeing defaults, Redis 8.8.0"
lazyfree-lazy-user-del      no     (DEL stays synchronous unless you change it)
lazyfree-lazy-expire        no
lazyfree-lazy-eviction      no
lazyfree-lazy-server-del    no
```

Use `UNLINK` (or set `lazyfree-lazy-user-del yes`), `FLUSHALL ASYNC`, and lazy freeing for eviction and expiry on instances with big values. Find big keys with `redis-cli --bigkeys` or `--memkeys` (they use `SCAN`, safe on production), and redesign them into bucketed keys.

## Hot keys

`redis-cli --hotkeys` (with an LFU policy) or client-side metrics reveal keys that receive a large share of traffic. One shard serves each key, so scale-out does not help; use a local cache in front, client-side caching, or replicate the key under several names ([caching patterns](03-caching-patterns.md)).

## Slow commands and latency

- `SLOWLOG GET` lists commands slower than `slowlog-log-slower-than` (10 ms by default; 1 ms is a better threshold for a cache) with their arguments and client.
- `LATENCY DOCTOR` and `LATENCY LATEST` (after `CONFIG SET latency-monitor-threshold 10`) attribute spikes to forks, AOF fsync, expiry or commands.
- `redis-cli --latency` measures round trips from a client host; the scratch server showed min 0, average 0.67 ms over a few seconds.

## Metrics that matter

| Metric | Watch for |
|---|---|
| `used_memory` vs `maxmemory` | approaching the limit, then evictions or OOM errors |
| `evicted_keys`, `expired_keys` | unexpected evictions in a store that must not evict |
| `keyspace_hits` / `keyspace_misses` | falling hit rate |
| `connected_clients`, `blocked_clients`, `rejected_connections` | connection leaks (`maxclients` defaults to 10,000) |
| `instantaneous_ops_per_sec`, CPU of the main thread | one core saturated |
| `master_link_status`, replication offset lag | replicas behind or disconnected |
| `rdb_last_bgsave_status`, `aof_last_write_status`, `latest_fork_usec` | failing persistence, slow forks |

## Security

- **Never expose Redis to the internet.** `protected-mode` (on by default) refuses remote clients when no password is set and Redis is bound to all interfaces, but private networks and security groups are the real control.
- Use **ACLs** (`ACL SETUSER app on >secret ~app:* +@read +@write -@dangerous`): a user per application, limited to its key prefix and command categories. Disable or rename `CONFIG`, `FLUSHALL`, `DEBUG` and `KEYS` for application users.
- Enable **TLS** for traffic between application and Redis and between nodes when the network is not fully trusted.
- `timeout` is 0 (idle clients are never closed) by default and `tcp-keepalive` 300 s; lower keepalive helps detect dead clients behind NAT.

## Upgrades and changes

Upgrade replicas first, fail over to an upgraded replica, then upgrade the old primary. In a cluster, do it shard by shard. Test configuration changes with `CONFIG SET` on one replica, and persist them with `CONFIG REWRITE` or your configuration management.

## Engineering scenario

Latency on a shared Redis spiked to 300 ms every night at 02:00. `LATENCY LATEST` pointed to command latency, and `SLOWLOG` showed `DEL` of a 3 GB sorted set by a cleanup job, followed by `KEYS report:*`. The job switched to `UNLINK` and `SCAN`, and the sorted set was split into daily keys that expire on their own.

## Common mistakes

- No `maxmemory`, no memory headroom for forks.
- `DEL` on big keys, `KEYS` anywhere.
- One shared Redis for unrelated workloads with different eviction and durability needs.
- Default user with no password on a reachable network.
- Monitoring only up/down, not memory, evictions and latency.

## Interview questions

??? question "How do you find and handle big keys?"
    Scan with redis-cli --bigkeys or --memkeys (SCAN-based), check MEMORY USAGE, delete them with UNLINK rather than DEL, and redesign them into bucketed keys so no single key holds millions of members.

??? question "What would you monitor on a Redis cache?"
    Memory against maxmemory, evictions, hit ratio, latency (client side and LATENCY), slow log, connected and rejected clients, main thread CPU, replication link and lag, and persistence status if enabled.

## Exercises

1. Rerun `MemoryPlanner` for 200 million sessions. How many shards, and what changes if snapshots run only on replicas?
2. Write the ACL rules for an application that may read and write `cart:*` keys and run one Lua function, nothing else.

## Summary

Plan memory from measured costs plus headroom for forks, fragmentation and buffers, and keep shards small. Delete big keys with `UNLINK`, find them with SCAN-based tools, spread hot keys, and watch slow log, latency and evictions. Keep Redis on private networks with ACLs and TLS, and upgrade replicas first.
