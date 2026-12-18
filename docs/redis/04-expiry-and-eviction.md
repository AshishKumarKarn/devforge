---
level: Senior
summary: How Redis expires keys lazily and actively, TTL semantics observed on Redis 8.8 including SET clearing a TTL and per-field hash expiry, maxmemory and the eviction policies, what noeviction does when memory runs out, and a runnable comparison showing sampled LRU with 5 samples within half a point of true LRU.
objectives:
  - Predict when an expired key actually disappears
  - Choose a maxmemory policy for a cache or a data store
  - Explain approximate LRU and LFU
related: [redis/03-caching-patterns.md, redis/05-persistence-rdb-and-aof.md, hld/05-caching/redis.md]
refs: [redis-evict, redis-set]
---
# Expiry and eviction

## TTL semantics

```text title="Observed: TTL behaviour, Redis 8.8.0"
SET t v EX 100        TTL t -> 100
SET t v2              TTL t -> -1      (a plain SET removes the TTL)
SET t v3 EX 100
SET t v4 KEEPTTL      TTL t -> 100     (KEEPTTL preserves it)
PERSIST t             TTL t -> -1
TTL nokey             -> -2            (no such key)
HSET sess a 1 b 2
HEXPIRE sess 60 FIELDS 1 a      -> 1
HTTL sess FIELDS 2 a b          -> 60, -1   (per-field expiry, Redis 7.4 and later)
```

The trap in line 2 is common: code that updates a cached value with a plain `SET` silently makes it permanent. Use `SET ... EX` every time, or `KEEPTTL`. Operations that modify a value in place (`INCR`, `HSET`, `LPUSH`) keep the TTL.

## How expired keys disappear

1. **Lazily**: any access to a key checks its expiry first and deletes it if due. An expired key is never returned.
2. **Actively**: about `hz` (10) times per second, Redis samples keys that have a TTL and deletes the expired ones, repeating while many samples were expired, within a time budget (`active-expire-effort`, default 1).

So expired keys can occupy memory for a while if they are never read and the active cycle is behind. Memory for a big batch of expired keys is reclaimed gradually, not at the exact second. Replicas do not expire keys themselves; they wait for the primary to send a `DEL`, but they hide expired keys from reads.

## When memory runs out

`maxmemory` is **0 (no limit)** by default on 64-bit builds, and the policy is **noeviction**. Observed with `maxmemory 2mb` while writing 30,000 small keys:

```text title="Observed: maxmemory 2mb, Redis 8.8.0"
noeviction:   5,075 writes OK, then 24,925 x "OOM command not allowed when used memory > 'maxmemory'"
allkeys-lru:  30,000 writes OK, 4,737 keys kept, 25,523 evicted
```

| Policy | Evicts | Use for |
|---|---|---|
| `noeviction` (default) | nothing, writes fail | Redis as a data store, queues, locks |
| `allkeys-lru` | least recently used of all keys | a pure cache |
| `allkeys-lfu` | least frequently used | a cache with a stable hot set |
| `volatile-lru` / `volatile-lfu` / `volatile-ttl` / `volatile-random` | only keys with a TTL | mixed: cache entries with TTLs, permanent data without |
| `allkeys-random` | random | uniform access |

Always set `maxmemory` below the machine's memory, leaving room for fork copy-on-write during persistence ([next lesson](05-persistence-rdb-and-aof.md)), replication buffers and fragmentation. Without a limit, a cache can grow until the operating system kills Redis.

## Approximate LRU

Redis does not keep a linked list of all keys in access order, which would cost memory per key. To evict, it **samples** `maxmemory-samples` keys (default 5), adds the best candidates to a small pool, and evicts the oldest.

```java title="ApproxLru.java"
import java.util.*;

/** Redis approximates LRU: on eviction it samples a few keys and evicts the oldest of them (plus a small pool). */
public class ApproxLru {
    static double hitRate(String policy, int samples, int[] trace, int capacity, long seed) {
        Random rnd = new Random(seed);
        Map<Integer, Long> lastUsed = new HashMap<>();
        List<Integer> keys = new ArrayList<>(); Map<Integer, Integer> index = new HashMap<>();
        TreeMap<Long, Integer> byTime = new TreeMap<>();
        int hits = 0; long clock = 0;
        for (int k : trace) {
            clock++;
            if (lastUsed.containsKey(k)) { hits++; byTime.remove(lastUsed.get(k)); }
            else if (keys.size() == capacity) {
                int victim;
                if (policy.equals("true LRU")) victim = byTime.firstEntry().getValue();
                else if (policy.equals("random")) victim = keys.get(rnd.nextInt(keys.size()));
                else {                                                  // sampled LRU
                    victim = -1; long oldest = Long.MAX_VALUE;
                    for (int s = 0; s < samples; s++) {
                        int c = keys.get(rnd.nextInt(keys.size()));
                        if (lastUsed.get(c) < oldest) { oldest = lastUsed.get(c); victim = c; }
                    }
                }
                byTime.remove(lastUsed.remove(victim));
                int i = index.remove(victim), last = keys.remove(keys.size() - 1);
                if (last != victim) { keys.set(i, last); index.put(last, i); }
            }
            if (!index.containsKey(k)) { index.put(k, keys.size()); keys.add(k); }
            lastUsed.put(k, clock); byTime.put(clock, k);
        }
        return 100.0 * hits / trace.length;
    }

    public static void main(String[] args) {
        // Zipf-like workload: a few keys are very hot, a long tail is cold.
        Random rnd = new Random(3); int universe = 100_000; int[] trace = new int[1_000_000];
        double[] cdf = new double[universe]; double sum = 0;
        for (int i = 0; i < universe; i++) { sum += 1.0 / Math.pow(i + 1, 0.9); cdf[i] = sum; }
        for (int t = 0; t < trace.length; t++) {
            int i = Arrays.binarySearch(cdf, rnd.nextDouble() * sum);
            trace[t] = i < 0 ? -i - 1 : i;
        }
        int capacity = 10_000;
        System.out.printf("cache holds 10%% of keys, 1,000,000 requests%n");
        System.out.printf("  true LRU            hit rate %.1f%%%n", hitRate("true LRU", 0, trace, capacity, 1));
        for (int s : new int[] {10, 5, 3, 1})
            System.out.printf("  sampled LRU, %2d     hit rate %.1f%%%s%n", s, hitRate("sampled", s, trace, capacity, 1), s == 5 ? "   <- maxmemory-samples default" : "");
        System.out.printf("  random eviction     hit rate %.1f%%%n", hitRate("random", 0, trace, capacity, 1));
    }
}
```

```text title="Output"
cache holds 10% of keys, 1,000,000 requests
  true LRU            hit rate 60.3%
  sampled LRU, 10     hit rate 60.2%
  sampled LRU,  5     hit rate 59.9%   <- maxmemory-samples default
  sampled LRU,  3     hit rate 59.4%
  sampled LRU,  1     hit rate 56.3%
  random eviction     hit rate 56.3%
```

Five samples come within half a point of true LRU at a fraction of the memory. Raising `maxmemory-samples` to 10 buys a little accuracy for CPU. **LFU** keeps an 8-bit logarithmic counter per key that decays over time, so a key read heavily an hour ago but not since gradually loses its protection.

## Engineering scenario

A team used one Redis for both the session cache and a rate-limiter's counters, with `allkeys-lru`. During a traffic spike, memory filled and Redis evicted rate-limit counters, which reset users' limits and let an abusive client through. They split the workloads: the cache on `allkeys-lru`, counters and locks on a separate instance with `noeviction` and alerts on memory.

## Common mistakes

- No `maxmemory` on a cache.
- `noeviction` on a cache, so writes fail when it fills.
- `allkeys-*` on an instance that also holds data you cannot lose.
- Plain `SET` on keys that should keep their TTL.
- Expecting memory to drop the moment many keys expire.

## Interview questions

??? question "How does Redis expire keys?"
    Lazily on access, and actively by a background cycle that samples keys with TTLs about 10 times per second and deletes expired ones, repeating while many are expired. An expired key is never returned, but may use memory until removed.

??? question "Which eviction policy would you choose for a cache, and why?"
    allkeys-lru, or allkeys-lfu if there is a stable hot set, with maxmemory set below the instance's memory. Use volatile policies only when the same instance also holds keys without TTLs that must never be evicted, and better still separate the two workloads.

## Exercises

1. Add an LFU policy with a decaying counter to `ApproxLru` and compare hit rates on the same trace.
2. Your Redis has 16 GB and uses RDB snapshots under heavy writes. What `maxmemory` would you set, and why?

## Summary

Keys expire lazily on access and actively by sampling; a plain `SET` clears the TTL. Without `maxmemory` and an eviction policy, a cache grows without bound; `noeviction` (the default) makes writes fail when full. Redis approximates LRU and LFU by sampling, and 5 samples are nearly as good as exact LRU.
