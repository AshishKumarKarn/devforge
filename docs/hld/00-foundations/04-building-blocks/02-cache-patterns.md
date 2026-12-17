---
level: Intermediate
priority: critical
summary: Cache-aside, read-through, write-through, write-around, write-back and refresh-ahead with their pros and cons.
objectives:
  - Describe every common caching pattern with its read and write paths
  - Compare their consistency, latency and failure behaviour
  - Choose eviction and invalidation strategies
related: [hld/05-caching/index.md, hld/05-caching/failure-modes.md, hld/05-caching/redis.md]
refs: [aws-cache, redis-evict, fbmemcache, rfc9111]
---
# Cache patterns

## Why patterns matter

A cache is a second copy of data. Every pattern answers two questions: **who loads data into the cache on a read**, and **what happens to the cache on a write**. The answers decide freshness, latency, complexity and what happens when the cache fails.

## Read patterns

### Cache-aside (lazy loading)

```mermaid
sequenceDiagram
    participant A as Application
    participant C as Cache
    participant D as Database
    A->>C: get(k)
    C-->>A: miss
    A->>D: read k
    A->>C: set(k, v, ttl)
```

The application talks to both. Only requested data is cached.

| Pros | Cons |
|---|---|
| simple; works with any cache and database | first request for each key is slow (cold miss) |
| cache failure degrades to slower, not broken | stale data until TTL or explicit invalidation |
| caches only what is used | cache logic repeated in every service, unless wrapped in a library |

### Read-through

The application asks only the cache; on a miss the **cache** loads from the database through a configured loader.

| Pros | Cons |
|---|---|
| loading logic in one place; application code simpler | requires a cache that supports loaders (or a library such as Caffeine's `LoadingCache`) |
| natural place for request coalescing | cold misses as with cache-aside |
| | the cache becomes a critical dependency on the read path |

## Write patterns

```mermaid
flowchart TB
    subgraph wt["Write-through"]
        A1["app"] --> C1["cache"] --> D1["database: synchronous"]
    end
    subgraph wa["Write-around"]
        A2["app"] --> D2["database"]
        A2 -. "invalidate or nothing" .-> C2["cache"]
    end
    subgraph wb["Write-back / write-behind"]
        A3["app"] --> C3["cache"] -. "later, batched" .-> D3["database"]
    end
```

| Pattern | Write path | Pros | Cons |
|---|---|---|---|
| **Write-through** | write to cache and database synchronously, both before acknowledging | cache always fresh for written keys; reads after writes hit | every write pays both latencies; caches data that may never be read; needs failure handling if one write succeeds and the other fails |
| **Write-around** | write to the database only; delete (or ignore) the cache entry | cache is not filled with write-once data (logs, bulk imports) | the next read after a write is a miss |
| **Write-back (write-behind)** | write to the cache only; flush to the database asynchronously, often batched | lowest write latency; absorbs bursts; coalesces repeated writes to the same key | **data loss** if the cache fails before flushing; database lags; complex ordering and failure handling |
| **Invalidate on write** (with cache-aside) | update the database, then delete the key | simple, avoids out-of-order updates to the cache | brief staleness; a rare race can reinsert an old value (bounded by TTL) |

### Refresh-ahead

The cache reloads popular entries **before** they expire, so readers rarely see a miss.

| Pros | Cons |
|---|---|
| no latency spike at expiry for hot keys | wasted loads for keys nobody reads again |
| smooths load on the database | needs a good prediction of what is hot |

## Choosing

| Situation | Pattern |
|---|---|
| general read-heavy service, staleness of seconds acceptable | cache-aside + delete on write + TTL with jitter |
| many services share the same cached data | read-through via a shared library or cache service |
| reads immediately after writes must hit | write-through |
| bulk writes rarely read again | write-around |
| very high write rate, small loss acceptable (view counters, metrics) | write-back |
| hot keys with expensive computation | refresh-ahead or stale-while-revalidate |

## Eviction policies

When the cache is full, something must go:

| Policy | Evicts | Good for | Weakness |
|---|---|---|---|
| LRU | least recently used | recency-driven workloads | one big scan pollutes the cache |
| LFU | least frequently used | stable popularity | slow to forget yesterday's favourites without ageing |
| FIFO | oldest inserted | simple | ignores usage |
| Random | any | very cheap | unpredictable |
| TTL-based | expired entries | freshness bounds | not a capacity policy by itself |
| W-TinyLFU (Caffeine) | admits new entries only if more popular than the victim | mixed workloads | more complex |

## Invalidation strategies

TTL (simple, bounded staleness); explicit delete on write; event-driven invalidation from change data capture (catches every writer); versioned keys (`product:42:v7`); immutable content-addressed keys for assets. Always keep a TTL as a safety net.

## Engineering scenario

A profile service used write-back to Redis to make profile edits instant. A Redis failover lost about two seconds of unflushed writes; users who had just changed their email address saw the old one come back, and some password-reset emails went to the old address. Profiles moved to write-through for the email and password fields, and write-back was kept only for "last seen" timestamps.

## Common mistakes

- Write-back for data that must not be lost.
- Updating the cache (rather than deleting) from concurrent writers, which can leave an old value in place.
- No TTL, so a missed invalidation means stale data forever.
- Forgetting the cache-failure path: when the cache empties, all reads hit the database at once.

## Interview questions

??? question "Compare cache-aside, write-through and write-back."
    Cache-aside: the application loads on a miss and invalidates on write; simple and robust, briefly stale. Write-through: writes go to cache and database synchronously; fresh but slower writes. Write-back: writes go to the cache, flushed later; fastest writes, risk of loss. **Follow-up:** "Which for a bank balance?" None of the write-back variants; read the balance from the database for decisions, and cache only for display.

??? question "Why delete the cache entry on write instead of updating it?"
    Two concurrent writers can update the database in one order and the cache in the other, leaving an old value. Delete is idempotent and order-insensitive; the next read loads the current value.

??? question "When would you use write-around?"
    When written data is rarely read soon after: logs, bulk imports, archival writes. Caching them would evict useful entries.

## Exercises

1. For each entity in a social app (profile, post, like count, follower list, session), choose a caching pattern and TTL.
2. Show the race in cache-aside that reinserts an old value, and two ways to bound or prevent it.

## Summary

Cache-aside and read-through decide who loads; write-through, write-around and write-back decide what writes do; refresh-ahead hides expiry. Freshness, write latency and loss risk trade against each other. Delete on write, always keep a TTL, and plan for the empty cache.
