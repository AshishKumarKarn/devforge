---
level: Senior
priority: critical
summary: One-page revision of microservices, boundaries and data ownership, contracts and compatible changes, timeouts, deadlines and retries, Resilience4j defaults and ordering, events and idempotent consumers, sagas and the outbox, discovery and load balancing, service security, tracing defaults, contract testing and safe deployment.
related: [microservices/index.md, microservices/12-microservices-interview-questions.md]
refs: [fowler-microservices, resilience4j]
---
# Microservices revision sheet

Versions: Spring Boot 4.2.1, Spring Cloud 2026.0.1, Resilience4j 2.4.0, Spring Kafka 4.2.1.

## Boundaries

- Split for a named reason: independent teams, scaling, isolation, compliance.
- Boundaries from capabilities and bounded contexts, confirmed by change coupling in version control; one owning team per service.
- Each service owns its data. Cross-boundary writes in one transaction mean a wrong boundary or a saga.
- Modular monolith first (Spring Modulith `ApplicationModules.of(...).verify()`).

## Contracts

- Safe: add optional response or request fields, widen validation. Breaking: remove, rename, retype, add required input, narrow validation, new enum values without a fallback.
- Tolerant readers; Jackson 3 ignores unknown properties by default; enum fallback needs `READ_UNKNOWN_ENUM_VALUES_USING_DEFAULT_VALUE`.
- Rename by expand and contract. Errors as Problem Details (RFC 9457). Deprecation and Sunset headers.

## Synchronous calls

- Boot 4.2.1: no default connect or read timeout; JDK client has no read timeout. Set `spring.http.clients.*` and per-client values.
- Client order: Apache HttpClient 5, Jetty, Reactor Netty, JDK, simple.
- Timeouts free the caller, not the server: propagate deadlines.
- Retry: transient, idempotent (or idempotency key), deadline left, backoff with jitter, budget, one layer.

## Resilience4j (observed defaults)

- Breaker: 50 percent, window 100 calls, **minimum 100 calls**, slow calls only above **60 s**, open 60 s, 10 half-open trials, no automatic half-open.
- Retry: 3 attempts in total, 500 ms, **every exception**.
- Bulkhead 25 concurrent, no wait. Time limiter 1 s, interrupts.
- Retry outside breaker: 4 calls vs 12. Annotation order: Retry, CircuitBreaker, RateLimiter, TimeLimiter, Bulkhead.

## Events

- At-least-once, so idempotent consumers: processed ids in the same transaction (75 vs 120 credited).
- Key by aggregate id for order per entity.
- Spring Kafka: commit per batch, auto-commit forced off, **9 instant retries then log and skip**, no DLT (suffix `-dlt`) until configured.

## Sagas and outbox

- Local transactions plus compensations in reverse; business failures before the pivot; persist saga state; idempotent steps.
- Dual write loses or invents events; outbox turns that into duplicates; relay by polling (`SKIP LOCKED`) or CDC.

## Discovery and edge

- Kubernetes Service DNS; kube-proxy balances connections (gRPC needs request-level balancing).
- Slow instance: round robin p99 617 ms, least outstanding 61 ms, two choices 129 ms. Spring Cloud LoadBalancer default: round robin.
- Gateway for edge concerns; BFF per client for aggregation.

## Security

- Verify algorithm, signature, exp, iss, **aud**, scopes; Boot checks audience only when `jwt.audiences` is set.
- Token exchange over relaying broad tokens; client credentials for jobs; mTLS for workload identity.

## Observability

- traceparent carries trace id, parent span, sampled flag. Boot 4.2: sampling **0.1**, produce W3C, consume W3C and B3, MDC keys `traceId`/`spanId`.
- RED metrics with histograms, SLO burn-rate alerts, structured logs with trace ids.

## Testing

- Unit, integration with containers, component with stubs, consumer-driven contracts (Pact, Spring Cloud Contract), few end-to-end smoke tests.

## Deployment

- Liveness never checks dependencies; Boot 4.2 enables probe groups by default.
- preStop pause + `server.shutdown=graceful` (default) + grace period above both (Boot phase timeout 30 s).
- Heap about 75 percent of the memory limit, request = limit; canaries with automatic rollback; every release compatible with the previous one.
