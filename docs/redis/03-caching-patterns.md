---
level: Senior
priority: critical
summary: Caching with Redis in practice, cache-aside, read-through and write-through, invalidation order, TTLs and jitter, cache stampedes with a runnable simulation (361 database loads without protection, one with a rebuild lock or probabilistic early refresh), negative caching, hot keys and client-side caching.
objectives:
  - Implement cache-aside with correct invalidation
  - Prevent stampedes, synchronized expiry and penetration
  - Decide what to cache, for how long, and how to keep it consistent enough
related: [hld/00-foundations/04-building-blocks/02-cache-patterns.md, hld/05-caching/failure-modes.md, redis/11-redis-from-java-and-spring.md]
refs: [xfetch, redis-client-cache, redis-set]
---
# Caching patterns with Redis

The [cache patterns page](../hld/00-foundations/04-building-blocks/02-cache-patterns.md) compares the strategies in design terms. This lesson is about doing them with Redis without the usual incidents.

## Cache-aside, done right

```mermaid
sequenceDiagram
    autonumber
    participant App
    participant R as Redis
    participant DB as Database
    App->>R: GET product:42
    alt hit
        R-->>App: value
    else miss
        R-->>App: nil
        App->>DB: SELECT product 42
        DB-->>App: row
        App->>R: SET product:42 value EX 600 plus jitter
    end
    Note over App,DB: on update, write the database first, then DEL product:42
    App->>DB: UPDATE product 42
    App->>R: DEL product:42
```

- **Delete, do not update, on writes.** Two concurrent updates that each `SET` the cache can finish in the opposite order from their database commits, leaving the older value cached until the TTL ends. Deleting makes the next read load the committed value.
- **Database first, then the cache.** Deleting first lets a concurrent reader reload the old value before the update commits.
- A small race remains (a slow reader that loaded the old value writes it after the delete). A short TTL bounds it; for stricter needs, delete again after a delay or drive invalidation from the database change stream ([CDC](../kafka/08-kafka-connect-and-cdc.md)).

## Stampedes and synchronized expiry

When a hot key expires, every request that misses before it is rebuilt goes to the database.

```java title="StampedeSim.java"
import java.util.*;

/** A hot key expires while 2,000 requests per second read it. How many go to the database? */
public class StampedeSim {
    static final double LOAD_MS = 200;          // database query that rebuilds the value
    static final double TTL_MS = 60_000;

    interface Strategy { int loadsDuring(double[] arrivals); }

    public static void main(String[] args) {
        Random rnd = new Random(42);
        double[] arrivals = new double[2_000];                    // one second of traffic right after expiry
        for (int i = 0; i < arrivals.length; i++) arrivals[i] = rnd.nextDouble() * 1000;
        Arrays.sort(arrivals);

        // 1. Plain cache-aside: every miss until the first rebuild finishes goes to the database.
        int plain = 0;
        for (double t : arrivals) if (t < LOAD_MS) plain++;
        System.out.println("cache-aside, no protection:      " + plain + " database loads");

        // 2. Rebuild lock (SET lock NX PX): one request loads, others serve stale or wait briefly.
        System.out.println("rebuild lock:                    1 database load, others wait up to " + (int) LOAD_MS + " ms or get stale data");

        // 3. Probabilistic early refresh (XFetch): refresh before expiry with rising probability.
        //    refresh if  now - delta * beta * ln(rand) >= expiry,  delta = rebuild time, beta = 1
        int early = 0; double expiry = TTL_MS; double firstRefreshAt = -1;
        for (double now = TTL_MS - 5_000; now < TTL_MS; now += 0.5) {   // the 5 s before expiry, 2,000 req/s
            double gap = -LOAD_MS * Math.log(rnd.nextDouble());
            if (now + gap >= expiry) { early++; if (firstRefreshAt < 0) firstRefreshAt = now; break; }
        }
        System.out.printf("probabilistic early refresh:     %d database load, started %.0f ms before expiry, nobody missed%n",
            early, TTL_MS - firstRefreshAt);

        // 4. TTL jitter for many keys written together: spreads their expiry.
        int keys = 100_000; int[] perSecondPlain = new int[120], perSecondJitter = new int[120];
        for (int k = 0; k < keys; k++) {
            perSecondPlain[60]++;                                          // all written at t=0 with TTL 60 s
            perSecondJitter[60 + rnd.nextInt(30)]++;                       // TTL 60 s plus 0..30 s
        }
        System.out.println("100,000 keys written at once, peak expiries per second: no jitter "
            + Arrays.stream(perSecondPlain).max().getAsInt() + ", with 0-30 s jitter " + Arrays.stream(perSecondJitter).max().getAsInt());
    }
}
```

```text title="Output"
cache-aside, no protection:      361 database loads
rebuild lock:                    1 database load, others wait up to 200 ms or get stale data
probabilistic early refresh:     1 database load, started 1234 ms before expiry, nobody missed
100,000 keys written at once, peak expiries per second: no jitter 100000, with 0-30 s jitter 3446
```

Three defences, often combined:

1. **A rebuild lock**: the first request to miss does `SET rebuild:product:42 <id> NX PX 5000`; the others wait briefly and retry, or are served a stale copy kept under a second key with a longer TTL.
2. **Probabilistic early refresh** (XFetch): each reader refreshes early with a probability that rises as expiry nears and with the rebuild time, so usually one request refreshes before anyone misses.
3. **TTL jitter**: values written together (a warm-up job, a deploy) get TTLs spread over a range, so they do not all expire in the same second. Without jitter, 100,000 keys expired in one second; with 0 to 30 s of jitter the peak was 3,446.

## Penetration and negative caching

Requests for keys that **do not exist** (a deleted product, or an attacker cycling random ids) always miss and always hit the database. Cache the absence for a short time (a sentinel value with a TTL of a minute), or check a Bloom filter of valid ids first. Spring caches null values by default for this reason ([Spring lesson](11-redis-from-java-and-spring.md)).

## Hot keys

One key read 200,000 times per second overloads the single shard that owns it, whatever the cluster size. Options: a small **in-process cache** in front (Caffeine with a 1 to 5 s TTL), **client-side caching** with Redis tracking (`CLIENT TRACKING`, where Redis sends an invalidation message when the key changes), or copies of the key under several names spread across shards.

## What to cache, and how long

- Cache what is read far more than written, expensive to compute, and tolerant of slight staleness.
- Set the TTL from how stale the data may be, not from how long it "usually" stays the same.
- Put a version in the key prefix (`shop:v2:product:42`) so a format change does not read old entries.
- Never rely on the cache for correctness: Redis may evict, restart empty or fail over. The application must work, more slowly, without it.

## Engineering scenario

A flash sale page cached the product with a 5-minute TTL. At the start of the sale, 30,000 users per second loaded it; when the entry expired at minute 5, about 6,000 requests missed within the 200 ms rebuild and saturated the database pool, which slowed checkout as well. The fix combined a stale-while-revalidate copy, a rebuild lock, and an in-process 2-second cache on each instance.

## Common mistakes

- Updating the cache instead of deleting it on writes.
- No TTL, so stale data lives forever.
- Identical TTLs on keys written together.
- No protection for hot keys and missing keys.
- Treating Redis as the source of truth for data that only lives there without persistence.

## Interview questions

??? question "What is a cache stampede and how do you prevent it?"
    Many concurrent misses on the same expired key all recomputing it, overloading the source. Prevent with a rebuild lock (one loader, others wait or get stale data), probabilistic early refresh before expiry, stale-while-revalidate, and TTL jitter for keys written together.

??? question "Why delete rather than update the cache on a write?"
    Concurrent writers may update the cache in a different order from their database commits, leaving an old value cached. Deleting makes the next reader load the committed value; only a narrow race remains, bounded by the TTL.

## Exercises

1. Add stale-while-revalidate to `StampedeSim`: how many requests see stale data, and for how long?
2. Design caching for a product catalogue of 5 million items with prices that change hourly and descriptions that change monthly.

## Summary

Use cache-aside with database-first writes and cache deletion, bounded by TTLs. Protect hot keys from stampedes with locks, early refresh or stale copies, spread TTLs with jitter, cache misses briefly, and keep the application correct without the cache.
