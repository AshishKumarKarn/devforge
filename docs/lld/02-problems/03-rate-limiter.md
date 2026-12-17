---
level: Intermediate
priority: critical
summary: In-process rate limiter with token bucket and sliding-window-log algorithms behind one interface, per-key state, an injectable clock for testing, and thread safety.
objectives:
  - Implement token bucket and sliding window limiters behind one interface
  - Make time injectable so the limiter can be tested deterministically
  - Keep per-key state thread-safe and bounded
related: [hld/04-load-balancing/rate-limiting.md, hld/14-famous-system-designs/rate-limiter.md, lld/01-foundations/03-design-patterns-essentials.md]
refs: [stripe-rl, cf-rl]
---
# Rate limiter

## Requirements

- `allow(key)` returns whether a request for that key (user, API key, IP) is allowed.
- Algorithms are configurable: token bucket (allows bursts up to a capacity, then a steady rate) or sliding window (at most N in any window).
- Correct under concurrent calls; testable without sleeping.

The distributed version is in the [rate limiter case study](../../hld/14-famous-system-designs/rate-limiter.md); this page is the in-process object design.

## Design

```mermaid
classDiagram
    class RateLimiter {
        <<interface>>
        +allow(String key) boolean
    }
    class TokenBucketLimiter
    class SlidingWindowLimiter
    class Clock {
        <<interface>>
        +nanos() long
    }
    RateLimiter <|.. TokenBucketLimiter
    RateLimiter <|.. SlidingWindowLimiter
    TokenBucketLimiter --> Clock
    SlidingWindowLimiter --> Clock
```

- A **strategy** interface with two algorithms.
- A **clock** interface, so tests advance time manually.
- Per-key state in a `ConcurrentHashMap`; each key's state is updated under its own lock, so keys never contend with each other.

## Code

```java title="RateLimiterDemo.java"
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;

public class RateLimiterDemo {
    interface Clock { long nanos(); }
    static final class FakeClock implements Clock {
        long now;
        public long nanos() { return now; }
        void advanceMillis(long ms) { now += ms * 1_000_000; }
    }

    interface RateLimiter { boolean allow(String key); }

    /** Refills `ratePerSecond` tokens per second up to `capacity`; each request takes one token. */
    static final class TokenBucketLimiter implements RateLimiter {
        private static final class Bucket { double tokens; long last; }
        private final double capacity, ratePerNano;
        private final Clock clock;
        private final ConcurrentHashMap<String, Bucket> buckets = new ConcurrentHashMap<>();

        TokenBucketLimiter(int capacity, double ratePerSecond, Clock clock) {
            this.capacity = capacity; this.ratePerNano = ratePerSecond / 1e9; this.clock = clock;
        }

        public boolean allow(String key) {
            Bucket b = buckets.computeIfAbsent(key, k -> { Bucket nb = new Bucket(); nb.tokens = capacity; nb.last = clock.nanos(); return nb; });
            synchronized (b) {                                   // per-key lock
                long now = clock.nanos();
                b.tokens = Math.min(capacity, b.tokens + (now - b.last) * ratePerNano);  // lazy refill
                b.last = now;
                if (b.tokens >= 1) { b.tokens -= 1; return true; }
                return false;
            }
        }
    }

    /** At most `limit` requests in any window of `windowMillis`: exact, memory grows with the limit. */
    static final class SlidingWindowLimiter implements RateLimiter {
        private final int limit; private final long windowNanos; private final Clock clock;
        private final ConcurrentHashMap<String, ArrayDeque<Long>> logs = new ConcurrentHashMap<>();

        SlidingWindowLimiter(int limit, long windowMillis, Clock clock) {
            this.limit = limit; this.windowNanos = windowMillis * 1_000_000; this.clock = clock;
        }

        public boolean allow(String key) {
            ArrayDeque<Long> log = logs.computeIfAbsent(key, k -> new ArrayDeque<>());
            synchronized (log) {
                long now = clock.nanos();
                while (!log.isEmpty() && now - log.peekFirst() >= windowNanos) log.pollFirst();
                if (log.size() < limit) { log.addLast(now); return true; }
                return false;
            }
        }
    }

    static String run(RateLimiter rl, String key, int n) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < n; i++) sb.append(rl.allow(key) ? 'Y' : '.');
        return sb.toString();
    }

    public static void main(String[] args) {
        FakeClock clock = new FakeClock();
        RateLimiter bucket = new TokenBucketLimiter(5, 2, clock);     // burst 5, then 2 per second
        System.out.println("token bucket, 8 requests at t=0:      " + run(bucket, "alice", 8));
        clock.advanceMillis(1_000);
        System.out.println("after 1 s, 4 requests:                " + run(bucket, "alice", 4));
        System.out.println("bob is independent, 6 requests:       " + run(bucket, "bob", 6));
        clock.advanceMillis(10_000);
        System.out.println("after 10 s idle (capped at 5), 7 req: " + run(bucket, "alice", 7));

        FakeClock c2 = new FakeClock();
        RateLimiter window = new SlidingWindowLimiter(3, 1_000, c2);  // 3 per second
        StringBuilder timeline = new StringBuilder();
        for (int ms = 0; ms <= 1_500; ms += 250) {
            timeline.append(String.format("t=%4dms %s  ", ms, window.allow("k") ? "Y" : "."));
            c2.advanceMillis(250);
        }
        System.out.println("sliding window, 1 request every 250 ms:");
        System.out.println("  " + timeline.toString().trim());
    }
}
```

```text title="Output"
token bucket, 8 requests at t=0:      YYYYY...
after 1 s, 4 requests:                YY..
bob is independent, 6 requests:       YYYYY.
after 10 s idle (capped at 5), 7 req: YYYYY..
sliding window, 1 request every 250 ms:
  t=   0ms Y  t= 250ms Y  t= 500ms Y  t= 750ms .  t=1000ms Y  t=1250ms Y  t=1500ms Y
```

## Choosing an algorithm

| Algorithm | Memory per key | Bursts | Accuracy |
|---|---|---|---|
| Token bucket | two numbers | allowed up to capacity | exact average rate |
| Fixed window counter | one counter | up to 2x at window edges | approximate |
| Sliding window log | one timestamp per allowed request | none beyond limit | exact |
| Sliding window counter | two counters | smoothed | close approximation |

## Extensions

- **Bounded memory**: expire idle keys (a cache with TTL instead of a plain map).
- **Rules per key class**: a `RuleResolver` maps a request to its limit (plan, endpoint).
- **Distributed**: move the state to Redis with an atomic Lua script; fail open if Redis is unavailable.

## Interview questions

??? question "Why inject a clock?"
    Time-dependent logic tested with `Thread.sleep` is slow and flaky. An injected clock lets tests advance time exactly, as `main` does above. **Follow-up:** "Why nanoTime rather than currentTimeMillis in production?" `System.nanoTime` is monotonic; wall-clock time can jump backwards with NTP corrections and refill a bucket wrongly.

??? question "How do you keep it fast with many keys and threads?"
    Per-key state in a concurrent map and a per-key lock (or a CAS on an immutable state object), so different keys never contend, and lazy refill computed on access instead of a background timer per key.

## Summary

Put algorithms behind one interface, inject the clock, keep per-key state in a concurrent map with per-key locking, compute refills lazily, and bound memory by expiring idle keys.
