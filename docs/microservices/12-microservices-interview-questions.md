---
level: Senior
priority: critical
summary: Microservices interview preparation, rapid-fire questions with short answers, predict-the-outcome puzzles based on the observed Resilience4j, Spring Kafka and Spring Boot defaults from this course, an incident debugging scenario, and a design discussion about splitting a monolith.
objectives:
  - Answer core microservices questions concisely
  - Predict how defaults behave under failure
  - Debug a cross-service incident systematically
related: [microservices/index.md, quick-revision/microservices/microservices.md, hld/15-interview-preparation/index.md]
refs: [fowler-microservices, resilience4j, ms-testing]
---
# Microservices interview questions

## Rapid fire

??? question "When should you not use microservices?"
    When one team owns the system, domain boundaries are still moving, or the platform (CI/CD, tracing, on-call) is not ready. A modular monolith gives most of the structure without network failure modes.

??? question "How do you find service boundaries?"
    Business capabilities and bounded contexts with their own data, confirmed by change history showing modules that change independently, and matched to team ownership.

??? question "What is a distributed monolith?"
    Services that must be released together because of shared data, chatty synchronous chains or layer-based splits: network costs without independent deployment.

??? question "Database per service: why?"
    So each service can change its schema and scale its storage without coordinating; sharing tables couples releases and hides dependencies.

??? question "How do you query data owned by several services?"
    API composition for small, fresh reads; a read model built from events (CQRS) for joins and search; never by reading another service's tables.

??? question "Sync or async between services?"
    Synchronous when the caller needs the answer now; commands on queues for work with one owner; events for facts others react to, accepting eventual consistency.

??? question "What makes a retry safe?"
    A transient failure, an idempotent operation (or idempotency key), remaining deadline, backoff with jitter, a retry budget, and retrying at one layer only.

??? question "Circuit breaker states?"
    Closed (record outcomes), open (reject immediately for a wait period), half-open (a few trial calls decide).

??? question "How do you keep data consistent without distributed transactions?"
    Sagas of local transactions with compensations, the outbox for reliable publishing, and idempotent consumers for duplicates.

??? question "What is the outbox pattern?"
    Writing the event to a table in the same local transaction as the business change, and publishing it from there with a relay or change data capture, so the event exists if and only if the change does.

??? question "How do you trace a request across services?"
    Propagate W3C traceparent on every call and message, record spans with OpenTelemetry or Micrometer Tracing, and join logs by trace id.

??? question "Consumer-driven contracts?"
    Consumers publish the interactions they rely on; the provider's build verifies them all, catching breaking changes before release.

??? question "Liveness versus readiness?"
    Liveness decides restarts and must not check dependencies; readiness decides whether the instance gets traffic.

??? question "Why a preStop pause?"
    Endpoint removal propagates after a pod starts terminating; pausing keeps the pod serving until no new traffic arrives, then graceful shutdown drains in-flight requests.

## Predict the outcome

??? question "A Resilience4j breaker with default settings sees 50 failures in a row. What state is it in?"
    CLOSED, with a failure rate of -1 (not enough data): the default minimum number of calls is 100 (observed).

??? question "Default retry, `maxAttempts=3`, the call throws IllegalArgumentException for a 400. How many calls?"
    Three. The default retries every exception (observed); configure retryable or ignored exceptions.

??? question "Retry with 3 attempts inside a breaker that opens after 4 recorded failures. Four user requests against a dead dependency: how many calls reach it?"
    Twelve; the breaker records one failure per request. With the retry outside the breaker, 4 (observed). Spring's annotations put Retry outermost.

??? question "A breaker's wait in the open state has passed, but no call has been made. What does getState() return?"
    OPEN. Automatic transition to half-open is off by default, so it changes on the next call (observed).

??? question "A Spring Kafka listener throws on every attempt for one record, default configuration. What happens?"
    It is redelivered 9 more times with no delay, then logged and skipped, with no dead-letter topic (Spring Kafka 4.2.1 defaults).

??? question "A RestClient on the JDK HTTP client, no timeout properties set, calls a hung service. When does the call return?"
    Not until the connection fails: Spring Boot 4.2.1 sets no default connect or read timeout, and the JDK request factory has no read timeout.

??? question "Spring Boot 4.2 service with tracing added and no sampling property. What share of requests produce traces?"
    10 percent (management.tracing.sampling.probability defaults to 0.1).

??? question "Graceful shutdown on, no preStop hook. Do deploys drop requests?"
    Yes: requests routed during endpoint propagation are refused. In the course's model, 300 refusals per pod replacement.

## Scenario: checkout fails every afternoon

**Symptoms**: between 14:00 and 14:30 checkout error rate rises to 8 percent; all services report healthy; the payments provider status page shows nothing.

A structured walk:

1. **Scope with metrics**: errors are 503 from the gateway on `POST /checkout`, only from the orders service, only during the window.
2. **Traces of failed requests**: the orders span ends at 2 s, its read timeout, waiting for inventory; inventory spans for those traces show 1.9 s waiting for a database connection.
3. **Inventory's pool metrics**: all connections in use; a nightly-turned-afternoon report job (moved by a timezone change) runs heavy queries on the same pool.
4. **Why it cascades**: orders retries inventory three times, tripling load while the pool is exhausted; the breaker never opens (default minimum 100 calls, slow calls not counted below 60 s).
5. **Fix**: separate pool (bulkhead) or replica for reporting, the job moved back; orders retries once with jitter, breaker with a 1 s slow-call threshold and a 20-call minimum; an alert on pool wait time.

## Discussion: splitting the monolith

*"Our monolith is slow to release. Should we move to microservices?"* A strong answer:

- **Find the real bottleneck.** Slow builds, flaky tests or a manual release process are fixed without services.
- **If teams block each other**, enforce modules inside the monolith first, measure change coupling, and give each module an owner.
- **Extract one service** where the payoff is clearest (independent scaling, a separate team), with its own data, a contract, and the platform basics: CI/CD per service, tracing, timeouts and breakers, contract tests, on-call.
- **Strangle incrementally** behind a gateway; never a big-bang rewrite.
- **State the costs**: eventual consistency, operational load, harder debugging.

## Summary

Know the reasons for and against services, the patterns that keep them consistent (sagas, outbox, idempotent consumers), and the defaults that bite: Resilience4j's 100-call minimum and catch-all retry, Spring Kafka's instant retries and silent skip, no default HTTP timeouts, 10 percent trace sampling, and deploys that drop requests without a preStop pause.
