---
level: Senior
priority: critical
summary: The circuit breaker state machine with a working implementation, bulkheads by thread pool or semaphore, and fallbacks that do not hide outages.
objectives:
  - Implement and configure a circuit breaker with closed, open and half-open states
  - Isolate dependencies with bulkheads so one slow dependency cannot exhaust shared resources
  - Choose fallbacks that degrade gracefully
prereqs: [hld/00-foundations/15-resilience-patterns/01-timeouts-and-retries.md]
related: [hld/11-reliability-patterns/index.md, hld/00-foundations/15-resilience-patterns/03-load-shedding-and-backpressure.md]
refs: [fowler-cb, resilience4j, azure-patterns, sre-cascading]
---
# Circuit breakers and bulkheads

## Circuit breaker

A dependency that is failing will probably keep failing for a while. Calling it anyway wastes the caller's threads and time, adds load to the struggling service and delays its recovery. A **circuit breaker** wraps the calls, watches the outcomes and, after too many failures, **fails fast** without calling at all.

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: failure rate over threshold in the window
    Open --> HalfOpen: wait duration elapsed
    HalfOpen --> Closed: trial calls succeed
    HalfOpen --> Open: a trial call fails
```

| State | Behaviour |
|---|---|
| **Closed** | calls pass through; outcomes are recorded in a sliding window (last N calls or last N seconds) |
| **Open** | calls fail immediately with a "circuit open" error or a fallback; no load reaches the dependency |
| **Half-open** | a limited number of trial calls pass; their outcome decides whether to close or open again |

**Slow calls count as failures** in good implementations (Resilience4j has a slow-call rate threshold), since a dependency that answers in 20 seconds is as harmful as one that errors.

```java title="CircuitBreakerDemo.java"
import java.util.*;

public class CircuitBreakerDemo {
    enum State { CLOSED, OPEN, HALF_OPEN }

    static final class CircuitBreaker {
        private final int windowSize, minCalls, trialCalls;
        private final double failureThreshold;
        private final long openMillis;
        private final Deque<Boolean> window = new ArrayDeque<>();
        private State state = State.CLOSED;
        private long openedAt;
        private int trialsLeft, trialFailures;

        CircuitBreaker(int windowSize, int minCalls, double failureThreshold, long openMillis, int trialCalls) {
            this.windowSize = windowSize; this.minCalls = minCalls; this.failureThreshold = failureThreshold;
            this.openMillis = openMillis; this.trialCalls = trialCalls;
        }

        /** Returns true if the call may go to the dependency. */
        boolean tryAcquire(long now) {
            if (state == State.OPEN && now - openedAt >= openMillis) transition(State.HALF_OPEN, now);
            if (state == State.OPEN) return false;
            if (state == State.HALF_OPEN) { if (trialsLeft == 0) return false; trialsLeft--; }
            return true;
        }

        void record(boolean success, long now) {
            if (state == State.HALF_OPEN) {
                if (!success) { transition(State.OPEN, now); return; }
                if (trialsLeft == 0 && trialFailures == 0) transition(State.CLOSED, now);
                return;
            }
            window.addLast(success);
            if (window.size() > windowSize) window.removeFirst();
            long failures = window.stream().filter(ok -> !ok).count();
            if (window.size() >= minCalls && failures >= failureThreshold * window.size()) transition(State.OPEN, now);
        }

        private void transition(State to, long now) {
            System.out.printf("t=%4d ms  %s -> %s%n", now, state, to);
            state = to;
            if (to == State.OPEN) openedAt = now;
            if (to == State.HALF_OPEN) { trialsLeft = trialCalls; trialFailures = 0; }
            if (to == State.CLOSED) window.clear();
        }
    }

    public static void main(String[] args) {
        CircuitBreaker cb = new CircuitBreaker(10, 5, 0.5, 1_000, 3);
        Random rnd = new Random(7);
        int sent = 0, rejected = 0, failed = 0;
        for (long t = 0; t < 6_000; t += 50) {                 // one call every 50 ms
            boolean outage = t >= 1_000 && t < 3_200;           // dependency down from 1.0 s to 3.2 s
            if (!cb.tryAcquire(t)) { rejected++; continue; }
            sent++;
            boolean ok = outage ? false : rnd.nextDouble() > 0.05;
            if (!ok) failed++;
            cb.record(ok, t);
        }
        System.out.printf("calls sent %d, failed %d, rejected fast by the breaker %d%n", sent, failed, rejected);
    }
}
```

```text title="Output"
t=1200 ms  CLOSED -> OPEN
t=2200 ms  OPEN -> HALF_OPEN
t=2200 ms  HALF_OPEN -> OPEN
t=3200 ms  OPEN -> HALF_OPEN
t=3300 ms  HALF_OPEN -> CLOSED
calls sent 82, failed 8, rejected fast by the breaker 38
```

During the outage the breaker opens after a handful of failures, probes once a second, and closes soon after the dependency recovers. Most calls during the outage are rejected in microseconds instead of waiting for a timeout.

### Configuration that matters

| Setting | Guidance |
|---|---|
| Window | count-based (last 50 to 100 calls) or time-based (last 10 to 60 s) |
| Minimum calls | avoid opening on 2 failures out of 3 at low traffic |
| Failure and slow-call thresholds | for example 50%; define "slow" from latency targets |
| Open duration | long enough for recovery, typically seconds to a minute |
| What counts as failure | timeouts, 5xx, connection errors; **not** 4xx caused by the caller |
| Scope | per dependency, and per host or endpoint if one bad instance should not open the breaker for all |

## Bulkheads

Ships are divided into watertight compartments so one breach does not sink the whole ship. A **bulkhead** gives each dependency its **own limited pool of resources**, so a slow dependency can only exhaust its own share.

```mermaid
flowchart LR
    subgraph without["Without bulkheads: one shared pool of 200 threads"]
        P1["200 threads"] --> S1["slow recommendations: holds all 200"]
        P1 -.->|"starved"| S2["payments"]
    end
    subgraph with["With bulkheads"]
        R["recommendations: max 30 concurrent"] --> S3["slow recommendations"]
        PY["payments: max 100 concurrent"] --> S4["payments keeps working"]
    end
```

| Kind | How | Notes |
|---|---|---|
| **Semaphore** | limit concurrent calls per dependency; excess calls fail or wait briefly | cheap; works with virtual threads and async code |
| **Thread pool** | separate pool and queue per dependency | isolates blocking code; costs threads and context switches |
| **Connection pools** | separate pools per downstream database or service | a common, often accidental, bulkhead |
| **Process or cell level** | separate deployments for different customers or features | the [cell-based architecture](../01-reliability/03-redundancy-and-failover.md) |

Size bulkheads with Little's law: concurrency ≈ throughput × latency. 200 requests per second at 100 ms needs about 20 concurrent calls; allow headroom, not unlimited growth.

## Fallbacks

When the breaker is open or the bulkhead is full, return something useful **if a meaningful alternative exists**:

- cached or stale data (last known prices, with a flag);
- a default (generic recommendations instead of personalised ones);
- a degraded feature (hide the widget);
- queue the work for later (accept the order, confirm by email).

Do **not** invent answers for things that must be correct (an authorisation decision, a balance), and **alert** on fallback usage: a fallback that silently serves stale data can hide an outage for days.

## Engineering scenario

A product page called six services from one shared pool of 200 threads. When the reviews service started answering in 15 seconds, all 200 threads were soon waiting on reviews, and the page returned 503 for everything, including the price and the buy button. After the fix, each dependency had a semaphore bulkhead and a circuit breaker with a slow-call threshold of 1 s; reviews degraded to "reviews unavailable" while the rest of the page kept working.

## Common mistakes

- One breaker for all endpoints of a dependency, opened by one bad endpoint.
- Counting client errors (4xx) as failures.
- Breakers without slow-call detection, in front of a dependency that hangs.
- Fallbacks without alerts.
- Unbounded queues in front of thread-pool bulkheads.

## Interview questions

??? question "Explain the circuit breaker states."
    Closed: calls pass and outcomes are tracked. Open: calls fail fast for a wait period. Half-open: a few trial calls decide whether to close or reopen. It protects both the caller's resources and the failing dependency. **Follow-up:** "What counts as a failure?" Timeouts, connection errors, 5xx and slow calls; not caller errors.

??? question "Circuit breaker or bulkhead?"
    Both. The bulkhead limits how much of the caller a dependency can consume while it is slow; the breaker stops calling it once it is clearly failing. Bulkheads act immediately; breakers need a window of failures.

## Exercises

1. Change `CircuitBreakerDemo` to count calls slower than a threshold as failures.
2. Size semaphore bulkheads for three dependencies with 300, 50 and 20 requests per second at p99 latencies of 40 ms, 200 ms and 1 s.

## Summary

Circuit breakers stop calls to a failing dependency and probe for recovery; bulkheads cap the resources each dependency can consume; fallbacks keep the product useful but must be visible in monitoring.
