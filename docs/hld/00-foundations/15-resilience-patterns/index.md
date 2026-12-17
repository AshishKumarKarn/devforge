---
level: Senior
summary: Timeouts, retries with backoff and jitter, circuit breakers, bulkheads, load shedding, backpressure and idempotency, the patterns that keep partial failures from spreading.
objectives:
  - Navigate the resilience pattern topics
---
# Resilience patterns

[Partial failures](../05-distributed-fundamentals/04-partial-failures-and-system-models.md) are certain; [cascading failures](../01-reliability/04-cascading-failures.md) are what turn them into outages. The patterns in this group limit how far one slow or failing dependency can spread. Each page explains the mechanism, the numbers to configure and the way the pattern itself can cause an incident when misused. The chapter-level overview is [Reliability patterns](../../11-reliability-patterns/index.md).

```mermaid
flowchart LR
    C["caller"] --> T["timeout: bound the wait"]
    T --> R["retry with backoff and jitter: recover from transient faults"]
    R --> CB["circuit breaker: stop calling a broken dependency"]
    CB --> BH["bulkhead: cap resources per dependency"]
    BH --> D["dependency"]
    D -.-> LS["load shedding and backpressure: protect the server"]
    R -.-> ID["idempotency: make retries safe"]
```

<!-- topic-map -->
