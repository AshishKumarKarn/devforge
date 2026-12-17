---
level: Senior
priority: critical
objectives:
  - Combine resilience patterns in the right order
  - Recall SLO and burn-rate arithmetic
related: [hld/11-reliability-patterns/index.md, hld/12-observability/slo-incidents.md, hld/02-scalability-reliability/availability-dr.md]
refs: [aws-retries, aws-jitter, sre-slo, sre-alerting, sre-cascading]
---
# Reliability in nine minutes

## Pattern stack

```text
deadline -> retry (budget, backoff + jitter) -> circuit breaker -> bulkhead -> per-attempt timeout -> call
```

| Pattern | Prevents |
|---|---|
| Timeout | threads waiting forever |
| Retry with jitter and budget | transient errors; without budget, retry storms |
| Circuit breaker | hammering a dead dependency, waiting on it |
| Bulkhead | one dependency exhausting all threads |
| Fallback | total failure where degraded is acceptable |
| Load shedding | collapse under overload (goodput zero) |
| Idempotency | duplicates from retries |

Amplification: retries multiply across layers (3 layers × 3 attempts = 27).

## Availability arithmetic

Serial: multiply (5 × 99.9% = 99.5%). Parallel: 1 − (1 − a)^n, only for independent failures. 99.9% = 43 min/month, 99.99% = 4.3 min.

## SLOs

- SLI = good / valid events, measured near the user.
- Error budget = 1 − SLO; spend on change, freeze when exhausted.
- Burn rate = error rate / (1 − SLO). Page at 14.4 over 1 h (with 5-min confirmation) and 6 over 6 h; ticket at 1 over 3 days.

## Incidents

Mitigate first (roll back, switch off, shift traffic). Roles: commander, operations, communications, scribe. Blameless post-mortem with few, owned actions.

## DR

RPO (data loss) and RTO (downtime) choose: backup/restore, pilot light, warm standby, active-active. Replication is not backup. Test restores.

## Rapid-fire questions

??? question "A dependency slowed from 50 ms to 5 s. What breaks first?"
    Your thread or connection pool, by Little's law: in-flight requests grow 100×. Then your callers. Timeouts, bulkheads and breakers stop the cascade.

??? question "Error rate 1% with SLO 99.9%: burn rate?"
    10. The monthly budget would last 3 days.
