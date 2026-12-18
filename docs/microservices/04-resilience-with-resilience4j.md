---
level: Senior
priority: critical
summary: Resilience4j in practice, observed on version 2.4.0, the circuit breaker's state changes and its surprising defaults, why the default retry repeats a 400, how decorator order multiplies calls, the annotation order in Spring, bulkheads, time limiters, fallbacks, and a production configuration.
objectives:
  - Configure a circuit breaker that actually opens in your traffic
  - Order retry and circuit breaker deliberately and explain the effect
  - Choose fallbacks that degrade instead of hiding failures
related: [hld/00-foundations/15-resilience-patterns/02-circuit-breakers-and-bulkheads.md, hld/00-foundations/15-resilience-patterns/01-timeouts-and-retries.md, spring-boot/09-production-readiness.md]
refs: [resilience4j, r4j-circuitbreaker, r4j-spring-boot, fowler-cb, framework-resilience]
---
# Resilience in code with Resilience4j

The patterns (circuit breakers, bulkheads, fallbacks) are explained in [the HLD lesson](../hld/00-foundations/15-resilience-patterns/02-circuit-breakers-and-bulkheads.md). This lesson is about the library most Java services use for them, **Resilience4j**, and what it really does. Every block labelled *Observed* comes from running Resilience4j **2.4.0**.

## The defaults

```java
CircuitBreakerConfig c = CircuitBreakerConfig.ofDefaults();
RetryConfig r = RetryConfig.ofDefaults();
```

```text title="Observed (Resilience4j 2.4.0): default configurations"
CB failureRateThreshold=50.0
CB slidingWindowType=COUNT_BASED size=100
CB minimumNumberOfCalls=100
CB permittedInHalfOpen=10
CB slowCallDurationThreshold=PT1M slowCallRate=100.0
CB automaticTransition=false
CB waitInOpen=60000ms
Retry maxAttempts=3 wait=500ms
Retry retries IllegalArgumentException? true
Bulkhead maxConcurrentCalls=25 maxWait=PT0S
TimeLimiter timeout=PT1S cancelRunningFuture=true
RateLimiter limitForPeriod=50 refresh=PT0.0000005S timeout=PT5S
```

Three of these surprise people in production:

- **`minimumNumberOfCalls=100`**: the breaker cannot open before 100 calls are in its window. A service handling 1 request a second to this dependency needs nearly two minutes of failures before it reacts.
- **`slowCallDurationThreshold=60s`**: slow calls effectively never count. A dependency that answers in 20 s instead of 50 ms will not trip the breaker unless you lower this.
- **Retry retries every exception**, including the `IllegalArgumentException` that stands for a bad request.

## A circuit breaker, observed

A count-based window of 10 calls, at least 5 calls, 50 percent failure threshold, 200 ms open, 2 trial calls in half-open. The dependency fails, then recovers:

```java
CircuitBreakerConfig cfg = CircuitBreakerConfig.custom()
        .slidingWindowType(CircuitBreakerConfig.SlidingWindowType.COUNT_BASED)
        .slidingWindowSize(10).minimumNumberOfCalls(5).failureRateThreshold(50)
        .waitDurationInOpenState(Duration.ofMillis(200))
        .permittedNumberOfCallsInHalfOpenState(2)
        .build();
CircuitBreaker cb = CircuitBreaker.of("inventory", cfg);
Supplier<String> guarded = CircuitBreaker.decorateSupplier(cb, () -> inventory.check());
```

```text title="Observed (Resilience4j 2.4.0)"
call 1: failed 503, state=CLOSED, failureRate=-1%
call 2: failed 503, state=CLOSED, failureRate=-1%
call 3: failed 503, state=CLOSED, failureRate=-1%
call 4: failed 503, state=CLOSED, failureRate=-1%
  event: State transition from CLOSED to OPEN
call 5: failed 503, state=OPEN, failureRate=100%
call 6: rejected (CallNotPermittedException), state=OPEN, failureRate=100%
call 7: rejected (CallNotPermittedException), state=OPEN, failureRate=100%
call 8: rejected (CallNotPermittedException), state=OPEN, failureRate=100%
downstream reached 5 times
after wait, state=OPEN
  event: State transition from OPEN to HALF_OPEN
call 9: ok, state=HALF_OPEN
  event: State transition from HALF_OPEN to CLOSED
call 10: ok, state=CLOSED
```

What to notice:

- The failure rate is **-1 until the minimum number of calls** is reached: "not enough data", not zero.
- Once open, calls fail **immediately** with `CallNotPermittedException` and never reach the dependency (5 calls reached it, not 8). That is the point: the struggling service gets room to recover and your threads are not tied up.
- After the wait the state is **still OPEN**: with `automaticTransitionFromOpenToHalfOpenEnabled=false` (the default) the move to half-open happens on the **next call**, not on a timer.
- Two successful trial calls closed it again.

With the defaults the same experiment needs 100 calls before anything happens:

```text title="Observed (Resilience4j 2.4.0): CircuitBreaker.ofDefaults()"
after 99 failures: state=CLOSED failureRate=-1.0
after 100 failures: state=OPEN failureRate=100.0
```

## Retry: decide what is retryable

```text title="Observed (Resilience4j 2.4.0): maxAttempts=3"
  retry #1 after IllegalArgumentException
  retry #2 after IllegalArgumentException
default predicate: 3 calls for a 400, final IllegalArgumentException
ignoreExceptions(IllegalArgumentException): 1 call
```

`maxAttempts=3` means **three calls in total** (one plus two retries), and by default any exception qualifies. Always configure `retryExceptions` (transient: connect errors, timeouts, 503) or `ignoreExceptions` (client errors), and add exponential backoff with jitter (`IntervalFunction.ofExponentialRandomBackoff`).

## Order matters: retry inside or outside the breaker

The same retry (3 attempts) and breaker (opens at 50 percent after 4 calls), four user requests, a dependency that always fails:

```java
Supplier<String> a = Retry.decorateSupplier(retry, CircuitBreaker.decorateSupplier(cb, call));   // retry outside
Supplier<String> b = CircuitBreaker.decorateSupplier(cb, Retry.decorateSupplier(retry, call));   // retry inside
```

```text title="Observed (Resilience4j 2.4.0)"
Retry(CircuitBreaker(call))  4 user requests -> downstream calls=4, CB recorded=4, state=OPEN
CircuitBreaker(Retry(call))  4 user requests -> downstream calls=12, CB recorded=4, state=OPEN
```

- **Retry outside the breaker**: the breaker sees every attempt, opens after 4, and the remaining retries are rejected instantly without load on the dependency.
- **Retry inside the breaker**: the breaker sees one failure per user request while the dependency takes three times the load, and it opens three times later.

Spring Boot's Resilience4j annotations use the first arrangement. The aspect order defaults in `resilience4j-spring6` 2.4.0 (lower runs outside) give:

```mermaid
flowchart LR
    RT["Retry, outermost"] --> CB["CircuitBreaker"] --> RL["RateLimiter"] --> TL["TimeLimiter"] --> BH["Bulkhead, innermost"] --> F["your method"]
```

Change them only with a reason, through `resilience4j.retry.retry-aspect-order`, `resilience4j.circuitbreaker.circuit-breaker-aspect-order` and the matching properties.

## Bulkheads and time limiters

```text title="Observed (Resilience4j 2.4.0)"
5 concurrent calls, maxConcurrentCalls=2: {BulkheadFullException=3, done=2}
TimeLimiter: TimeoutException
worker interrupted (cancelRunningFuture=true): true
```

- A **semaphore bulkhead** with `maxWaitDuration=0` (the default) rejects the excess immediately. Size it per dependency so one slow dependency cannot take every request thread, which matters even with virtual threads: the threads are cheap, the connections and the downstream capacity are not.
- A **time limiter** works on futures and **interrupts** the worker by default. For HTTP calls, prefer the client's own read timeout ([synchronous calls](03-synchronous-communication.md#defaults-you-must-override)); the time limiter is for work that has no timeout of its own.

## In a Spring Boot service

```java
@Service
class StockService {
    private final InventoryClient inventory;

    StockService(InventoryClient inventory) { this.inventory = inventory; }

    @Retry(name = "inventory")
    @CircuitBreaker(name = "inventory", fallbackMethod = "unknownStock")
    public Stock stock(String sku) {
        return inventory.stock(sku);
    }

    private Stock unknownStock(String sku, CallNotPermittedException e) {
        return Stock.unknown(sku);                 // breaker open: show "availability unknown"
    }
}
```

```yaml
resilience4j:
  circuitbreaker:
    instances:
      inventory:
        sliding-window-type: TIME_BASED
        sliding-window-size: 30              # seconds
        minimum-number-of-calls: 20
        failure-rate-threshold: 50
        slow-call-duration-threshold: 1s
        slow-call-rate-threshold: 50
        wait-duration-in-open-state: 10s
        permitted-number-of-calls-in-half-open-state: 5
        automatic-transition-from-open-to-half-open-enabled: true
        ignore-exceptions: [com.shop.inventory.UnknownSkuException]
  retry:
    instances:
      inventory:
        max-attempts: 2
        wait-duration: 100ms
        enable-exponential-backoff: true
        enable-randomized-wait: true
        retry-exceptions: [java.net.ConnectException, org.springframework.web.client.HttpServerErrorException$ServiceUnavailable]
```

The dependency is `io.github.resilience4j:resilience4j-spring-boot4` (version 2.4.0 at the time of writing) plus Spring AOP; Spring Cloud CircuitBreaker offers the same through an abstraction if you may swap implementations. The annotations are proxy-based, so self-invocation skips them ([AOP and proxies](../spring-boot/02-aop-and-proxies.md)).

## Fallbacks that help

| Fallback | Good when |
|---|---|
| cached or stale value, labelled as such | prices on a product page, recommendations |
| a degraded answer ("availability unknown") | the page can still be useful |
| a queued request ("we will confirm by email") | the action can complete later |
| **fail fast with a clear error** | payments, anything where a guess is worse than an error |

A fallback that returns an empty list or a default for *everything* hides outages from users and from your alerts. Catch the specific exceptions, and count fallbacks as a metric.

## Engineering scenario

A breaker on the pricing service never opened during an incident in which pricing answered in 25 s. The defaults explained it: slow calls count only above 60 s, and the low-traffic admin path never reached 100 calls. The team set a 1 s slow-call threshold, a time-based 30 s window with a minimum of 20 calls, retry only on connect errors and 503, and alerts on the breaker's state and on the fallback rate.

## Common mistakes

- Running with `ofDefaults()` and assuming the breaker protects you.
- Retrying inside the breaker, or retrying client errors.
- One breaker for a whole host when only one endpoint is failing (or one per endpoint when they share fate).
- A fallback that silently returns empty data.
- No metrics or alerts on breaker state; Resilience4j publishes them to Micrometer.

## Interview questions

??? question "Explain the states of a circuit breaker."
    Closed: calls pass and outcomes are recorded in a sliding window. Open: when the failure or slow-call rate passes the threshold (after a minimum number of calls), calls are rejected immediately for a wait period. Half-open: a limited number of trial calls decide whether to close again or reopen.

??? question "Should retry be inside or outside the circuit breaker?"
    Usually outside: the breaker records each attempt and, once open, rejects remaining retries instantly. With retry inside, the breaker sees one failure per request while the dependency takes the full retry load. Resilience4j's Spring annotations put Retry outermost by default.

??? question "Why might a configured circuit breaker never open?"
    The minimum number of calls is never reached (default 100), slow calls are not counted (default threshold 60 s), the failing exception is ignored or not recorded, or the breaker is keyed per instance while traffic is spread thin.

## Exercises

1. With the lesson's configuration, how many calls reach a dependency that fails for 60 seconds at 5 requests per second? Assume the breaker reopens after each failed half-open trial.
2. Write a fallback policy for checkout's calls to inventory, payments and recommendations.

## Summary

Resilience4j's defaults are conservative: 100 calls before a breaker can open, slow calls ignored below 60 s, retry on every exception. Configure windows, slow-call thresholds and retryable exceptions per dependency. Keep retry outside the breaker (Spring's default order), use bulkheads per dependency, prefer client timeouts over time limiters for HTTP, and make fallbacks visible.
