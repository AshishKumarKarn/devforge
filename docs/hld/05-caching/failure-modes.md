---
level: Senior
priority: critical
objectives:
  - Recognise and prevent stampede, penetration, avalanche and hot keys
  - Apply request coalescing, probabilistic refresh and negative caching
  - Plan operation with a cold or failed cache
prereqs: [hld/05-caching/index.md]
related: [hld/05-caching/redis.md, hld/11-reliability-patterns/index.md, core-java/16-exercises/index.md]
refs: [aws-cache, fbmemcache, bloom, sre-cascading]
---
# Cache failure modes

## Why caches cause outages

A cache hides the true load from the database. The better it works, the more dramatic the difference when it stops. Most "cache outages" are database outages that the cache had been postponing.

| Failure | What happens | Main remedy |
|---|---|---|
| **Stampede** (dogpile) | a hot key expires, thousands recompute it | coalescing, early refresh |
| **Penetration** | requests for things that do **not exist** always reach the database | negative caching, Bloom filter |
| **Avalanche** | many keys expire at once, or the cache fails | TTL jitter, high availability, load shedding |
| **Hot key** | one key overloads one shard | local cache, replicated keys |
| **Pollution** | a batch job displaces useful entries | separate cache, admission policy |

## Stampede

A key with 10,000 requests/s expires. Recomputing takes 200 ms. In that time **2,000** requests miss and start the same expensive query. The database slows down, the query takes 2 s, and 20,000 join in.

```mermaid
sequenceDiagram
    participant R as Many requests
    participant L as Single-flight
    participant C as Cache
    participant D as Database
    R->>C: GET hot
    C-->>R: miss for all
    R->>L: load hot
    L->>D: one query
    Note over R,L: the others wait or take the stale value
    D-->>L: value
    L->>C: SET
    L-->>R: same result for all
```

Remedies, in order of effort:

1. **Coalescing in the process** (single-flight): `Caffeine.get(key, loader)` guarantees one loader per key and instance. With 50 instances, 50 queries remain, which is usually acceptable.
2. **Serve stale while revalidating**: store a *soft* and a *hard* expiry. After the soft one, a single request refreshes while the others receive the old value.
3. **Distributed lock** (`SET lock NX PX 5000`): one loader overall. The others wait briefly or take the stale value. The lock needs an expiry.
4. **Probabilistic early refresh**: each reader refreshes before expiry with a probability that increases as expiry approaches, so no coordination is needed:

```java
boolean refreshEarly(long nowMs, long expiryMs, long computeMs, double beta) {
    double gap = -computeMs * beta * Math.log(Math.random());   // exponentially distributed lead time
    return nowMs + gap >= expiryMs;
}
```

## Penetration

An attacker, or a bug, asks for random IDs. There is never a hit because there is nothing to store.

- **Negative caching**: store "does not exist" with a *short* TTL (30 to 60 s), and delete it on creation. Beware of memory use with random keys.
- **Bloom filter** with all valid IDs: "definitely not present" is always correct, "probably present" is wrong in, say, 1% of cases. About 10 bits per element for 1%: 100 million IDs need 120 MB. A standard filter cannot delete.
- Validate the form of IDs, and limit clients with many misses.

## Avalanche

A deployment warmed a million keys with TTL 3600. Exactly one hour later all expired. Remedy: `ttl = base × (0.9 + random × 0.2)`.

If the entire cache tier fails, jitter does not help. Then:

- replicas and several shards, so one failure costs only a part
- a **circuit breaker** around the cache: do not wait 2 s for a dead Redis on every request
- **limit concurrent loads** to the database with a semaphore; reject or degrade the rest
- gradual warming. Letting in 100% of traffic with a cold cache brings the database down again and again. This is a *metastable failure*: the system remains broken after the cause has disappeared.

## Hot keys

Detect through sampling in clients or `redis-cli --hotkeys` (requires an LFU policy). Remedies: local cache with 1 to 5 s TTL (with 100 instances and TTL 1 s, at most 100 requests/s remain for that key), copies `key#0..9`, or precomputation. For hot *writes*, split counters into shards and sum on reading.

## Engineering scenario

After a Redis failover of 20 seconds, a site was down for **50 minutes**. Requests had gone to the database, which could deliver 5,000 queries/s and received 60,000. All timed out, so nothing was written back to the cache, so the cache stayed empty. The team had to block 90% of traffic at the gateway and increase it gradually. Afterwards they introduced: maximum 300 concurrent loads per service, stale values retained for 24 hours for emergencies, and quarterly exercises with an emptied cache.

## Interview questions

??? question "Difference between stampede, penetration and avalanche, in one sentence each?"
    Stampede: many requests for *one* expired key. Penetration: requests for keys that *never* exist. Avalanche: *many* keys expire or the cache fails as a whole.

??? question "Your lock-based loader crashes while holding the lock. What happens?"
    The expiry frees it. Until then others receive stale data or wait with a limit. If the loader was merely slow, two may run at once. For a cache this is harmless. That is the difference from locks protecting correctness, which require [fencing](../07-distributed-systems/consensus.md#distributed-locks-and-fencing).

??? question "How do you test the cache-failure case?"
    Load test with the cache disabled or added latency, in an isolated environment and then in a controlled way in production. Check that limits hold, degraded responses look acceptable, and recovery happens without manual action.

## Exercises

1. 20,000 requests/s for one key, 300 ms computation, 40 instances with single-flight. How many queries at expiry, with and without?
2. Determine the size of a Bloom filter for 50 million IDs with 0.1% error (about 14.4 bits per element).

??? success "Solutions"
    1\. Without: about 6,000. With: at most 40. 2\. 50M × 14.4 bits = 720 Mbit = 90 MB.

## Summary

Coalesce loads, scatter expiry, remember absence, limit the way to the database. Practise with an empty cache before reality does it for you.
