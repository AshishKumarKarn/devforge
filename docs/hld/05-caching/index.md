---
level: Intermediate
priority: critical
objectives:
  - Decide whether, where and what to cache using hit ratio arithmetic
  - Compare cache-aside, read-through, write-through and write-behind
  - Choose TTL, eviction and invalidation strategies
related: [hld/05-caching/failure-modes.md, hld/05-caching/redis.md, hld/06-databases/index.md]
refs: [aws-cache, rfc9111, redis-evict, fbmemcache]
---
# Caching strategies

## Why caches work

Access is uneven: few items receive most requests (often close to a Zipf distribution), and what was just read will probably be read again. A small, fast store can therefore answer most requests.

**Hit ratio arithmetic.** Cache 1 ms, database 20 ms:

| Hit ratio | Average latency | Load on the database |
|---|---|---|
| 80% | 5 ms | 20% |
| 95% | 2 ms | 5% |
| 99% | 1.2 ms | 1% |

The step from 95% to 99% hardly changes latency, but reduces database load **five times**. Conversely, if the ratio falls from 99% to 95%, the database suddenly receives five times the load. The cache has become load-bearing, and you must plan for its failure.

**When not to cache**: data that changes as often as it is read, results that are cheap anyway, data that must be exact at all times (balances in a transaction), and unique queries.

## Layers

```mermaid
flowchart LR
    B["browser: private"] --> C["CDN: shared, near the user"] --> G["gateway cache"] --> L["in-process: Caffeine, ns"] --> R["distributed: Redis, under 1 ms"] --> D["database buffer pool"] --> S["disk"]
```

The closer to the user, the cheaper the hit, and the harder the invalidation. **In-process** caches are fastest, but each instance has its own, possibly different content. A combination of a small local cache with a TTL of seconds in front of Redis absorbs hot keys.

## Patterns

### Cache-aside (lazy loading)

```mermaid
sequenceDiagram
    participant A as Application
    participant C as Cache
    participant D as Database
    A->>C: GET product:42
    C-->>A: miss
    A->>D: SELECT
    D-->>A: row
    A->>C: SET product:42, TTL 300 plus jitter
    Note over A,D: on change
    A->>D: UPDATE, commit
    A->>C: DEL product:42
```

The application controls everything. Only what is requested gets cached, and a cache failure means slow rather than broken. This is the default choice.

| Pattern | Read | Write | Advantage | Risk |
|---|---|---|---|---|
| **Cache-aside** | app loads on a miss | DB, then delete the key | simple, robust | stale window, first access slow |
| **Read-through** | cache loads itself | as above | logic in one place | needs support by the cache |
| **Write-through** | always warm | cache and DB synchronously | fresh reads | slower writes, caches data nobody reads |
| **Write-behind** | always warm | cache first, DB later in batches | very fast writes, coalescing | **data loss** if the cache fails |
| **Refresh-ahead** | always warm | reload before expiry | no waiting on expiry | useless work for cold keys |

Write-behind is suitable for view counters, not for orders.

### Why delete instead of update?

Two concurrent writers may update the database in order 1, 2 and the cache in order 2, 1. The cache then keeps the **old** value until it expires. Deleting is idempotent and commutative, so order does not matter. It also avoids calculating values nobody asks for.

### The remaining race in cache-aside

1. Reader A misses and reads the *old* value from the database.
2. Writer B updates the database and deletes the key.
3. A stores the old value. It stays until the TTL.

This is rare, since A must be slower than B's entire write. Remedies: a TTL as an upper bound, versioned values (store only if newer), a lease as in Facebook's memcache paper, or invalidation from the database log by CDC, which also catches writes that bypass the application.

## Invalidation

| Method | Staleness | Effort |
|---|---|---|
| TTL only | up to the TTL | none |
| Delete on write | milliseconds, if every writer does it | discipline |
| CDC to invalidation | about a second, complete | pipeline |
| Versioned keys `product:42:v7` | none for those who know the version | old versions expire |
| Immutable content with hash in the name | none | ideal for assets and images |

**Always set a TTL**, even with explicit invalidation. It is the safety net for messages that get lost.

## Eviction

| Policy | Evicts | Weakness |
|---|---|---|
| LRU | longest unused | one large scan replaces everything useful |
| LFU | least used | yesterday's favourites stay; needs ageing |
| W-TinyLFU (Caffeine) | admits only what is more popular than the victim | very good overall |
| FIFO, random | oldest, any | cheap, sometimes sufficient |
| Segmented LRU, 2Q | protects what was seen twice | a little more state |

## Engineering scenario: a price that lied

A shop cached product pages for 10 minutes. A price error was corrected in the database within a minute, but for nine more minutes customers saw the wrong price and *ordered* at the right one, and complained. Conclusions: display may be stale, but the **checkout reads the authoritative price** and shows a change for confirmation. The TTL became 60 s, with CDC invalidation for prices. Define staleness per use, not per system.

## Interview questions

??? question "How do you keep cache and database consistent?"
    Strictly, only with a joint protocol such as a transaction or lock, which defeats the purpose. In practice: database first, commit, delete key, TTL as upper limit, CDC for completeness. State the accepted staleness, and let critical decisions read from the database.

??? question "Delete before or after writing to the database?"
    After the commit. If you delete first, a reader can load and store the old value before the commit, and it remains. Deleting afterwards leaves only the rare race described above. What if the delete fails? Retry via outbox or CDC, and the TTL limits the damage.

??? question "What hit ratio is good?"
    The one at which the database holds its target load, *and* survives with a margin if the cache fails partially. Look at misses per second rather than percentages: 99% of 1 million is still 10,000 misses per second.

??? question "When is a local cache better than Redis?"
    Small, rarely changing, very hot data that may be seconds old: configuration, feature flags, exchange rates. It saves the network and serialization. For many instances and large data, Redis.

## Exercises

1. Calculate the database load for 50,000 reads/s at 97% hit ratio, and after the loss of one of five cache shards.
2. Find a key in your system whose staleness nobody has defined.

## Summary

Caches exploit uneven access. Cache-aside with delete after commit, TTL with jitter and defined staleness is the robust default. Watch misses per second, and plan for the day the cache is empty.
