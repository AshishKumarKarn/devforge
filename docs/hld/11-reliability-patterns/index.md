---
level: Senior
priority: critical
objectives:
  - Combine timeouts, retries, breakers, bulkheads and shedding correctly
  - Calculate retry amplification and backoff with jitter
  - Recognise metastable failures and design recovery
related: [hld/02-scalability-reliability/availability-dr.md, hld/04-load-balancing/rate-limiting.md, hld/08-messaging/delivery-semantics.md, core-java/10-modern-java/virtual-threads.md]
refs: [aws-retries, aws-jitter, aws-shed, sre-cascading, sre-overload, resilience4j, stripe-idem]
---
# Reliability patterns


!!! tip "Deep dive"
    Timeouts and retries with a jitter simulation, circuit breakers and bulkheads with a working breaker, load shedding and backpressure, and idempotency keys: [Foundations: Resilience patterns](../00-foundations/15-resilience-patterns/index.md).

## Why slowness is worse than failure

A dependency that refuses connections costs you a millisecond. One that takes 30 s holds a thread, a connection and memory for 30 s. At 200 requests per second and 200 threads, your service stops after **one second**, although 95% of your functions do not need that dependency. Then your callers wait for you. That is a **cascading failure**.

```mermaid
flowchart LR
    R["recommendations: slow"] --> P["product page: threads blocked"] --> G["gateway: connections full"] --> X["checkout fails too"]
    style R stroke:#f5b454
    style X stroke:#ff6b81
```

Each pattern below closes one gap in this chain.

## Timeouts

**Every** remote call needs one. Choose it from measurement: somewhat above the dependency's p99.9, and not "30 s because it is the default".

Better is a **deadline budget**: the gateway grants 800 ms in total, every service transmits the remaining time, and nobody works on something the caller has long given up on. gRPC supports this directly.

## Retries

Only meaningful for **temporary** errors and **idempotent** operations.

| Repeat | Do not repeat |
|---|---|
| connection refused, 503, 429 after `Retry-After`, timeout with idempotency | 400, 401, 403, 404, 409, 422 |

### Amplification

Three layers, each with up to 3 attempts: 27 requests at the bottom, exactly when the system is struggling. Rules:

1. Retry in **one** layer.
2. Set a **retry budget**: for instance, retries may make up at most 10% of requests. If everything fails, load increases by 10% rather than 200%.
3. Exponential backoff with **jitter**.

```java title="Backoff.java"
import java.util.random.RandomGenerator;

public class Backoff {
    /** Full jitter: uniform between 0 and min(cap, base * 2^attempt). */
    static long delayMs(int attempt, long baseMs, long capMs, RandomGenerator rnd) {
        long ceiling = Math.min(capMs, baseMs << Math.min(attempt, 30));
        return rnd.nextLong(ceiling + 1);
    }
    public static void main(String[] args) {
        var rnd = RandomGenerator.getDefault();
        for (int a = 0; a < 6; a++) {
            long max = 0;
            for (int i = 0; i < 1000; i++) max = Math.max(max, delayMs(a, 100, 2000, rnd));
            System.out.println("attempt " + a + " within bound: " + (max <= Math.min(2000, 100L << a)));
        }
    }
}
```

```text title="Output"
attempt 0 within bound: true
attempt 1 within bound: true
attempt 2 within bound: true
attempt 3 within bound: true
attempt 4 within bound: true
attempt 5 within bound: true
```

Without jitter, all clients that failed together also return together.

## Circuit breaker

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: failure rate over 50% in the window, minimum 20 calls
    Open --> HalfOpen: after 10 s
    HalfOpen --> Closed: trial calls succeed
    HalfOpen --> Open: trial call fails
```

*Open* means: fail at once, without calling. This protects you (no waiting) and the dependency (a chance to recover).

Details that matter: also count **slow** calls; a minimum number of calls, or one failure out of one means 100%; business errors (404) are not failures; scope per dependency, and where useful per shard, so one bad shard does not close off all.

A breaker needs an answer to "and then?". That is the fallback.

## Bulkhead

Separate resources per dependency: own pool or semaphore, at most 20 of 200 threads for recommendations. If it hangs, 180 remain. With virtual threads, the thread pool is no longer a limit, so an **explicit semaphore** becomes *more* important.

At infrastructure level, cells and separate clusters per customer class do the same.

## Fallback and degradation

Choose by value: last known value from the cache; a static default (bestsellers); hide the component; accept the task and process later; or an honest error. **Never** invent: a payment or stock value must not have a silent default.

Test fallbacks regularly. A path used only in emergencies probably does not work in emergencies. And beware fallbacks that create *more* load, for instance from cache to database.

## Load shedding

Above capacity, a server that accepts everything delivers nothing in time: **throughput** is high, **goodput** is zero. Reject early and cheaply:

- limited queues, with a 503 when full
- concurrency limits, static or adaptive (latency rising → lower limit)
- by **priority**: payment before browsing before batch
- discard what has waited longer than the client's timeout

## Combining

```text
caller -> [deadline] -> [retry, budget] -> [circuit breaker] -> [bulkhead] -> [timeout per attempt] -> call
```

The retry is *outside* the breaker, so every attempt is counted and an open breaker ends it at once. The total of attempts must fit into the deadline: 3 × 300 ms plus pauses does not fit in 800 ms.

## Metastable failures

Sometimes the system stays broken after the trigger is gone, because a **feedback loop** keeps it there: retries create load that creates timeouts that create retries; an empty cache creates database load that prevents filling the cache. Way out: reduce load drastically (block, shed), let it recover, increase gradually. Prepare this lever **beforehand**.

## Chaos engineering

Experiments with a hypothesis: "If one Redis shard fails, p99 stays below 300 ms". Begin in test, small blast radius, stop button, then production. Without monitoring and a steady state you are merely breaking things.

## Engineering scenario

A payment provider became slow (200 ms → 9 s). The shop had timeouts of 10 s and three attempts. All threads waited, and even the home page was down. The post-mortem produced: timeout 2 s, no retry without idempotency key, bulkhead with 30 concurrent calls, breaker for slow calls, and a fallback: accept the order as "payment pending" and collect asynchronously. At the next disruption four months later, 94% of orders went through.

## Interview questions

??? question "Circuit breaker and retry: do they contradict each other?"
    They complement each other at different time scales. Retries bridge individual, random failures. The breaker recognises persistent failure and *stops* retries. Without it, retries aggravate an overload.

??? question "How do you select a timeout?"
    From the latency distribution of the dependency (p99.9 plus a margin) and limited by the remaining user deadline. Check: timeout × request rate = blocked capacity. If this exceeds the bulkhead, it is too long.

??? question "Rate limiting or load shedding?"
    Rate limits are about *fairness* per client, independent of current load. Shedding is about *self-protection*, independent of who asks. One protects from a noisy customer, the other from a busy day.

??? question "Is graceful degradation always right?"
    No. With wrong data the damage can exceed that of an outage: prices, permissions, medical data. Authorization must fail closed. Decide per function with the business.

## Exercises

1. Draw the call tree of an important page in your system, with timeout, attempts and fallback for every edge. What is the maximum duration?
2. Calculate the amplification for gateway 2 attempts, service 3, database driver 2.

??? success "Solution to exercise 2"
    2 × 3 × 2 = 12 requests per user request in the worst case.

## Summary

Bound waiting, limit retries, separate resources, stop hopeless calls, shed excess load. Test each of these paths. Prepare a way out of the loop before it starts.
