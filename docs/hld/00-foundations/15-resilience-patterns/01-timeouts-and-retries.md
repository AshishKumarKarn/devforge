---
level: Senior
priority: critical
summary: Choosing timeouts from latency percentiles, exponential backoff with jitter, retry budgets, and why retries at every layer multiply load.
objectives:
  - Set connect and request timeouts from measured latency and deadlines
  - Explain why backoff needs jitter, using a simulation
  - Prevent retry storms with retry budgets, single-layer retries and deadline propagation
related: [hld/00-foundations/15-resilience-patterns/02-circuit-breakers-and-bulkheads.md, hld/00-foundations/15-resilience-patterns/04-idempotency.md, hld/00-foundations/01-reliability/04-cascading-failures.md]
refs: [aws-retries, aws-jitter, sre-cascading, tail, grpc]
---
# Timeouts and retries

## Why this matters

Every remote call needs an answer to two questions: **how long do I wait**, and **what do I do when the wait ends**. Without a timeout, one stuck dependency holds threads and connections until the caller runs out of them. With careless retries, a brief slowdown turns into a self-inflicted overload that lasts long after the original fault is gone.

## Timeouts

| Timeout | Bounds | Typical value |
|---|---|---|
| **Connect** | establishing the TCP or TLS connection | short: tens to a few hundred ms inside a data centre |
| **Request (read)** | waiting for the response | from the dependency's latency distribution |
| **Overall deadline** | the whole operation, including retries | from the user-facing budget |

**Choose from percentiles, not averages.** A common starting point is the dependency's p99.9 latency plus a margin, reviewed against the caller's own budget. Too low and a normal slow request becomes an error (and a retry); too high and threads pile up during an incident.

**Propagate deadlines.** If a request has 800 ms left when service A calls B, B should know it, and give up when the deadline passes rather than finishing work nobody is waiting for. gRPC propagates deadlines automatically; with HTTP, pass a header with the remaining budget.

```mermaid
sequenceDiagram
    participant U as User (budget 1 s)
    participant A as Service A
    participant B as Service B
    participant C as Service C
    U->>A: request, deadline now + 1000 ms
    A->>B: call, remaining 900 ms
    B->>C: call, remaining 650 ms
    Note over C: deadline passes at 650 ms, C stops working
    C-->>B: deadline exceeded
    B-->>A: deadline exceeded, no retry, budget gone
```

## Which failures to retry

| Retry | Do not retry |
|---|---|
| connection refused or reset, timeouts **if the operation is idempotent** | validation errors (400), authentication failures (401, 403), not found (404) |
| 503 Service Unavailable, 429 Too Many Requests (honour `Retry-After`) | 500 caused by a bug: it will fail again |
| leader changed, throttling exceptions from cloud SDKs | non-idempotent operations without an [idempotency key](04-idempotency.md) |

## Backoff and jitter

Retrying immediately hits the dependency again while it is still struggling. **Exponential backoff** waits `base × 2^attempt`, capped. But when many clients fail at the same moment, as they do in an outage, plain exponential backoff keeps them **synchronised**: they all come back at the same instants. **Jitter** randomises the wait so retries spread out.

| Strategy | Wait before retry n |
|---|---|
| No backoff | 0 |
| Exponential | `min(cap, base × 2^n)` |
| **Full jitter** | `random(0, min(cap, base × 2^n))` |
| Equal jitter | half fixed, half random |

The simulation below has 100 clients failing at the same moment against a server that accepts at most 10 requests per 10 ms slot.

```java title="BackoffSimulation.java"
import java.util.*;

public class BackoffSimulation {
    enum Strategy { IMMEDIATE, EXPONENTIAL, FULL_JITTER, EQUAL_JITTER }

    static final int CLIENTS = 100, CAPACITY_PER_SLOT = 10, SLOT_MS = 10, BASE_MS = 10, CAP_MS = 2_000;

    static long waitMs(Strategy s, int attempt, Random rnd) {
        long exp = Math.min(CAP_MS, (long) BASE_MS << Math.min(attempt, 20));
        return switch (s) {
            case IMMEDIATE -> SLOT_MS;
            case EXPONENTIAL -> exp;
            case FULL_JITTER -> rnd.nextLong(exp + 1);
            case EQUAL_JITTER -> exp / 2 + rnd.nextLong(exp / 2 + 1);
        };
    }

    public static void main(String[] args) {
        System.out.printf("%-13s %11s %13s %16s%n", "strategy", "total calls", "rejected", "all done at ms");
        for (Strategy s : Strategy.values()) {
            Random rnd = new Random(42);
            PriorityQueue<long[]> queue = new PriorityQueue<>(Comparator.comparingLong((long[] a) -> a[0]).thenComparingLong(a -> a[1]));
            for (int c = 0; c < CLIENTS; c++) queue.add(new long[] {0, c, 0}); // time, client, attempt
            Map<Long, Integer> acceptedPerSlot = new HashMap<>();
            int calls = 0, rejected = 0;
            long lastSuccess = 0;
            while (!queue.isEmpty()) {
                long[] call = queue.poll();
                calls++;
                long slot = call[0] / SLOT_MS;
                int used = acceptedPerSlot.getOrDefault(slot, 0);
                if (used < CAPACITY_PER_SLOT) {
                    acceptedPerSlot.put(slot, used + 1);
                    lastSuccess = Math.max(lastSuccess, call[0]);
                } else {
                    rejected++;
                    int attempt = (int) call[2];
                    queue.add(new long[] {call[0] + waitMs(s, attempt, rnd), call[1], attempt + 1});
                }
            }
            System.out.printf("%-13s %11d %13d %16d%n", s, calls, rejected, lastSuccess);
        }
    }
}
```

```text title="Output"
strategy      total calls      rejected   all done at ms
IMMEDIATE             550           450               90
EXPONENTIAL           550           450             4550
FULL_JITTER           399           299              199
EQUAL_JITTER          378           278              249
```

Read the numbers carefully. Immediate retries finish quickly here only because the model charges nothing for a rejected call; in a real outage each of those 450 rejections costs the struggling server CPU, connections and log lines, and they arrive at the worst moment. Plain exponential backoff wastes exactly as many calls, because the clients stay synchronised, and takes 4.5 seconds. Adding jitter cuts the wasted calls by about a third **and** finishes in 0.2 to 0.25 seconds. This matches the AWS analysis that the simulation is modelled on: full jitter is a good default, and equal jitter performs similarly.

## Retry storms and how to prevent them

Retries multiply. If each of three layers retries three times, one user request can become **3 × 3 × 3 = 27** calls to the bottom service at exactly the moment it is overloaded.

```mermaid
flowchart LR
    U["1 user request"] --> A["service A: 3 attempts"]
    A --> B["service B: 3 attempts each = 9"]
    B --> C["database: 3 attempts each = 27"]
```

Defences:

1. **Retry at one layer**, usually the one closest to the user or the one that owns the idempotency key; lower layers fail fast.
2. **Retry budgets**: allow retries only while they stay under a fraction of normal traffic (for example 10%, as in the Google SRE book and the AWS SDK's token bucket). When the dependency is really down, retries stop by themselves.
3. **Circuit breakers** stop calling a dependency that keeps failing ([next page](02-circuit-breakers-and-bulkheads.md)).
4. **Honour `Retry-After`** and server-side throttling signals.
5. **Cap attempts** (2 or 3), and always within the overall deadline.

## Hedged requests

For read-only calls where tail latency matters, send a second request to another replica if the first has not answered within the p95 latency, and use whichever response arrives first. This cuts tail latency at the cost of a few percent extra load; it must be bounded and used only for idempotent reads (described in *The Tail at Scale*).

## Engineering scenario

A checkout service called a pricing service with a 30-second timeout and three immediate retries; pricing called its database with the same settings. When the database had a 20-second failover, pricing's threads all blocked, checkout's threads all blocked waiting for pricing, and when the database came back, the retried traffic (up to 9 times normal) knocked it over again. The fix: 300 ms timeouts from p99.9, retries only in checkout with full jitter and a 10% retry budget, deadline propagation, and a circuit breaker around pricing.

## Common mistakes

- No timeout, or library defaults (sometimes infinite).
- Retrying non-idempotent operations.
- Retries at every layer.
- Backoff without jitter.
- Retries that outlive the user's deadline.

## Interview questions

??? question "Why add jitter to exponential backoff?"
    Clients that fail together retry together; without randomness they keep arriving in synchronised waves, which overload the recovering service. Jitter spreads retries in time, reducing both wasted calls and recovery time. **Follow-up:** "Which jitter?" Full jitter, `random(0, min(cap, base × 2^n))`, is a good default.

??? question "How do you prevent a retry storm?"
    Retry at a single layer, cap attempts, use backoff with jitter, enforce a retry budget, honour server throttling, use circuit breakers, and propagate deadlines so nothing retries after the user has gone.

??? question "How do you choose a timeout?"
    From the dependency's measured latency distribution (for example p99.9 plus margin) and the caller's remaining deadline, separately for connect and request; review it when latency changes.

## Exercises

1. Add a retry budget to `BackoffSimulation`: retries are allowed only while they are below 20% of all calls so far. How do the numbers change?
2. A request budget is 2 s; the dependency's p99 is 150 ms and p99.9 is 600 ms. Choose a timeout and maximum attempts.

## Summary

Bound every call with connect and request timeouts derived from percentiles and the caller's deadline, and propagate the deadline. Retry only transient failures of idempotent operations, with capped exponential backoff and jitter, at one layer, within a retry budget.
