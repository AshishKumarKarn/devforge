---
level: Senior
priority: critical
summary: Rate limiting and distributed locks with Redis, fixed window, sliding log and token bucket compared on the same burst by a runnable model, a token bucket Lua script tested on Redis 8.8, SET NX PX locks with safe release, why lock expiry needs fencing tokens (shown by a runnable scenario), and the Redlock debate.
objectives:
  - Implement and choose a rate limiting algorithm in Redis
  - Build a lock that cannot be released by the wrong client
  - Explain when a Redis lock is safe and when you need fencing or a database
related: [hld/04-load-balancing/rate-limiting.md, redis/08-transactions-lua-and-functions.md, hld/07-distributed-systems/consensus.md]
refs: [redis-lock, fencing, redis-set, redis-lua]
---
# Rate limiting and distributed locks

## Three rate limiters

```java title="RateLimiters.java"
import java.util.*;

/** Three Redis rate limiters, as their Redis commands would behave, on the same bursty traffic. Limit: 10 per 10 s. */
public class RateLimiters {
    interface Limiter { boolean allow(long nowMs); }

    /** INCR rl:{user}:{window}; EXPIRE on first hit. One key per window, cheap, allows 2x bursts at boundaries. */
    static Limiter fixedWindow(int limit, long windowMs) {
        Map<Long, Integer> counters = new HashMap<>();
        return now -> counters.merge(now / windowMs, 1, Integer::sum) <= limit;
    }

    /** ZREMRANGEBYSCORE old; ZCARD; ZADD now. Exact, but stores one entry per request. */
    static Limiter slidingLog(int limit, long windowMs) {
        TreeMap<Long, Integer> log = new TreeMap<>();
        return now -> {
            log.headMap(now - windowMs, true).clear();
            int count = log.values().stream().mapToInt(Integer::intValue).sum();
            if (count >= limit) return false;
            log.merge(now, 1, Integer::sum);
            return true;
        };
    }

    /** A Lua script on a hash {tokens, ts}: refill by elapsed time, take one if available. Smooth, allows bursts up to capacity. */
    static Limiter tokenBucket(int capacity, double refillPerMs) {
        double[] state = {capacity, 0};
        return now -> {
            state[0] = Math.min(capacity, state[0] + (now - state[1]) * refillPerMs);
            state[1] = now;
            if (state[0] < 1) return false;
            state[0] -= 1;
            return true;
        };
    }

    public static void main(String[] args) {
        // A client sends 10 requests at 9.9 s and 10 more at 10.1 s, then one per 200 ms.
        List<Long> times = new ArrayList<>();
        for (int i = 0; i < 10; i++) times.add(9_900L);
        for (int i = 0; i < 10; i++) times.add(10_100L);
        for (long t = 10_300; t <= 12_000; t += 200) times.add(t);

        Map<String, Limiter> limiters = new LinkedHashMap<>();
        limiters.put("fixed window", fixedWindow(10, 10_000));
        limiters.put("sliding log", slidingLog(10, 10_000));
        limiters.put("token bucket", tokenBucket(10, 10 / 10_000.0));
        limiters.forEach((name, l) -> {
            int allowedFirst = 0, allowedTotal = 0;
            for (int i = 0; i < times.size(); i++) {
                boolean ok = l.allow(times.get(i));
                if (ok) { allowedTotal++; if (i < 20) allowedFirst++; }
            }
            System.out.printf("%-13s allowed %2d of the 20 requests within 200 ms, %2d of %d in total%n", name, allowedFirst, allowedTotal, times.size());
        });
    }
}
```

```text title="Output"
fixed window  allowed 20 of the 20 requests within 200 ms, 20 of 29 in total
sliding log   allowed 10 of the 20 requests within 200 ms, 10 of 29 in total
token bucket  allowed 10 of the 20 requests within 200 ms, 12 of 29 in total
```

| Algorithm | Redis structure | Accuracy | Memory per client |
|---|---|---|---|
| Fixed window | `INCR` + `EXPIRE` on `rl:{user}:{window}` | allows up to 2x the limit across a window boundary (20 in 200 ms above) | one counter |
| Sliding log | sorted set of timestamps | exact | one entry per request |
| Sliding window counter | two fixed counters, weighted | close | two counters |
| Token bucket | hash `{tokens, ts}` in a Lua script | smooth, allows bursts up to capacity | two fields |

A token bucket as one atomic script (the Spring bean in [lesson 11](11-redis-from-java-and-spring.md)), run against Redis 8.8 with capacity 20 and 10 tokens per second:

```text title="Observed: token bucket script, Redis 8.8.0"
25 calls at once:            1111111111111111111100000    (20 allowed, 5 refused)
6 calls 500 ms later:        111110                        (5 tokens refilled)
PTTL of the bucket key:      1994 ms                       (idle buckets expire on their own)
```

Pass the time as an argument (or use `redis.call('TIME')`); keep each client's key in its own slot so the limiter scales out in a cluster.

## A lock with SET NX PX

```mermaid
sequenceDiagram
    autonumber
    participant A as Worker A
    participant B as Worker B
    participant R as Redis
    A->>R: SET lock:order42 token-a NX PX 30000
    R-->>A: OK, A holds the lock for at most 30 s
    B->>R: SET lock:order42 token-b NX PX 30000
    R-->>B: nil, B backs off and retries later
    A->>A: do the work
    A->>R: script, if GET lock equals token-a then DEL
    R-->>A: 1, released
    Note over A,R: a plain DEL could remove a lock that expired and was taken by someone else
```

```text title="Observed: SET NX and compare-and-delete, Redis 8.8.0"
SET lock:o1 tokA NX PX 30000        -> OK
release script with tokB            -> 0   (not the owner, nothing deleted)
release script with tokA            -> 1
```

- `NX` makes acquisition atomic; `PX` guarantees the lock disappears if the holder crashes.
- The **random token** plus compare-and-delete stops a client from releasing someone else's lock.

## Expiry breaks mutual exclusion

A TTL is what makes the lock safe against crashes, and also what makes it unsafe against pauses: a GC pause, a slow disk or a network delay longer than the TTL lets a second holder in while the first still believes it holds the lock.

```java title="FencedLock.java"
import java.util.*;

/** A Redis lock with a TTL can expire while its holder is paused. Fencing tokens let the storage reject the late write. */
public class FencedLock {
    static String holder; static long expiresAt; static long token = 0;

    /** SET lock <id> NX PX <ttl>, plus INCR lock:token to hand out a fencing token. */
    static OptionalLong acquire(String client, long now, long ttl) {
        if (holder != null && now < expiresAt) return OptionalLong.empty();
        holder = client; expiresAt = now + ttl;
        return OptionalLong.of(++token);
    }

    static final class Storage {
        long highestToken = 0; final List<String> rows = new ArrayList<>(); final boolean fenced;
        Storage(boolean fenced) { this.fenced = fenced; }
        void write(String who, long tok, String value) {
            if (fenced && tok < highestToken) { System.out.println("    storage rejects " + who + " (token " + tok + " < " + highestToken + ")"); return; }
            highestToken = Math.max(highestToken, tok);
            rows.add(value + " by " + who);
        }
    }

    static void scenario(boolean fenced) {
        holder = null; token = 0;
        Storage db = new Storage(fenced);
        System.out.println(fenced ? "with fencing tokens:" : "without fencing:");
        long a = acquire("A", 0, 10_000).getAsLong();
        System.out.println("  t=0     A acquires, token " + a + ", then pauses for a 15 s GC");
        long b = acquire("B", 11_000, 10_000).getAsLong();
        System.out.println("  t=11s   lock expired, B acquires, token " + b);
        db.write("B", b, "balance=70");
        System.out.println("  t=15s   A wakes up, still believes it holds the lock, writes");
        db.write("A", a, "balance=50");
        System.out.println("  rows: " + db.rows);
    }

    public static void main(String[] args) { scenario(false); scenario(true); }
}
```

```text title="Output"
without fencing:
  t=0     A acquires, token 1, then pauses for a 15 s GC
  t=11s   lock expired, B acquires, token 2
  t=15s   A wakes up, still believes it holds the lock, writes
  rows: [balance=70 by B, balance=50 by A]
with fencing tokens:
  t=0     A acquires, token 1, then pauses for a 15 s GC
  t=11s   lock expired, B acquires, token 2
  t=15s   A wakes up, still believes it holds the lock, writes
    storage rejects A (token 1 < 2)
  rows: [balance=70 by B]
```

A **fencing token** (a number that increases with each acquisition, from `INCR`) is sent with every write, and the storage rejects tokens lower than the highest it has seen. That requires the storage to check it, for example a version column in the database.

## Redlock and when to use what

**Redlock** acquires the lock on a majority of independent Redis primaries to survive one failing. Critics (notably Kleppmann) point out that it still depends on bounded pauses and clock behaviour, and provides no fencing token. The practical guidance:

- **Efficiency locks** (avoid doing the same work twice; a duplicate is merely wasteful): a single-Redis `SET NX PX` lock is fine.
- **Correctness locks** (a duplicate corrupts data): use fencing tokens checked by the storage, or let the database enforce it (unique constraints, row locks, optimistic versions), or use a consensus system such as etcd or ZooKeeper.

## Engineering scenario

A nightly billing job used a Redis lock with a 60-second TTL so that only one instance ran. One night the database was slow and a batch took 75 seconds; a second instance acquired the expired lock and billed the same customers again. The team kept the lock to avoid duplicate work, added an idempotency key per customer and billing period with a unique constraint, and turned duplicate attempts into no-ops.

## Common mistakes

- `SETNX` followed by a separate `EXPIRE` (a crash between them leaves a lock forever).
- `DEL` without checking the token.
- A TTL shorter than the worst-case work time, with no renewal or fencing.
- Fixed windows where boundary bursts matter.
- Rate limiter keys without TTLs.

## Interview questions

??? question "How would you implement a rate limiter with Redis?"
    For a simple limit, INCR a per-window key and set its expiry on the first hit. For smooth limits, a token bucket in a Lua script keeping tokens and a timestamp in a hash, refilled by elapsed time, atomically. For exact sliding windows, a sorted set of timestamps trimmed per request, at more memory.

??? question "Is a Redis lock safe?"
    With SET NX PX and a token-checked release, it is safe against crashes and accidental release, but not against pauses longer than the TTL or failover losing the lock key. For correctness, add fencing tokens checked by the protected resource, or rely on database constraints or a consensus store.

## Exercises

1. Implement the sliding window counter in `RateLimiters` and compare it on the same traffic.
2. Add lock renewal (a watchdog extending the TTL while work runs) to `FencedLock`. Which failure does it not fix?

## Summary

Token buckets in a Lua script give smooth, atomic limits; fixed windows are cheapest but burst at boundaries. Redis locks need `SET NX PX`, a random token and compare-and-delete. TTL expiry can let two holders in, so locks that protect correctness need fencing tokens or database enforcement.
