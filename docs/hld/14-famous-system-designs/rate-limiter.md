---
level: Senior
objectives:
  - Design a limiter that adds about a millisecond and survives its own failure
  - Distribute rules and counters
  - Protect against hot keys in the limiter
prereqs: [hld/04-load-balancing/rate-limiting.md]
related: [hld/05-caching/redis.md, hld/11-reliability-patterns/index.md]
refs: [stripe-rl, cf-rl, redis-lua, rfc6585, sre-overload]
---
# Rate limiter

## Problem statement

Design a service that limits requests by client and rule across hundreds of gateways. It lies on the path of **every** request, so its latency and its failures become those of the entire platform. The algorithms are covered in the [chapter](../04-load-balancing/rate-limiting.md); here it is about the *system*.

## Functional requirements

- Limits by user, API key, IP, endpoint and combinations
- Different plans, changeable without deployment
- Response 429 with `Retry-After` and remaining quota
- Shadow mode: evaluate without blocking

## Non-functional requirements

- Additional latency p99 below 2 ms
- Available at 99.99%; **failure must not block legitimate traffic**
- Deviation from the limit below 5%
- Rule changes effective within 30 s

## Assumptions

1 million requests/s at peak, 10 million active keys per hour, 2 rules per request on average, 200 gateway instances.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Checks | 1M × 2 | 2M/s; both in one script: 1M calls/s |
| Redis shards | 1M / 80,000 per shard | 13, with reserve **20** |
| Memory | 10M keys × 2 × 150 B | 3 GB |
| Network | 1M × 300 B | 300 MB/s |

**Conclusion**: memory is irrelevant, throughput decides. Reducing calls (leases, local rejection) is worth more than optimizing memory.

## API design

```text
checkRateLimit(domain="api", descriptors=[{key:"user", value:"42"}, {key:"route", value:"POST /orders"}], cost=1)
-> { decision: ALLOW | DENY, remaining: 17, retryAfterMs: 0, ruleId: "orders-free" }
```

gRPC between gateway and service. Or a library in the gateway that speaks directly to Redis, saving one hop.

## Data model

```yaml
id: orders-free
match: { plan: free, route: "POST /orders" }
key: "user"
algorithm: token_bucket
rate: 10/s
burst: 20
onStoreFailure: allow_with_local_limit
mode: enforce        # or shadow
version: 14
```

Counters: `rl:{user:42}:orders-free` → `tokens`, `ts`, with expiry. The hash tag keeps all rules of one user on one shard, so that a single script checks them atomically.

## High-level architecture

```mermaid
flowchart LR
    C["clients"] --> E["edge: coarse IP limits"] --> G["gateway with limiter library"]
    G --> L["local: rules, denied keys, leases"]
    G --> R["Redis shards, token buckets"]
    G --> S["backend services"]
    A["admin UI"] --> DB[("rules, versioned")] --> P["config distribution"] --> L
    G -. "decisions, sampled" .-> K["Kafka"] --> M["reports, shadow analysis"]
```

## Component details

### Two stages

1. **Local**: if the key is already known to be over its limit, reject without Redis until `retryAfter`. Attack traffic thus costs the store nothing.
2. **Central**: an atomic script. For high-volume customers, the gateway leases tokens in **batches** (e.g. 100) and uses them locally.

Leasing reduces accuracy: 200 gateways × 100 tokens may hold 20,000 tokens unused. So choose batch size in proportion to the limit, and give leases a short expiry.

### Rules

Gateways keep all rules in memory, receive changes by stream, and poll as a safeguard. An invalid rule set is refused, and the last valid one remains.

## Database selection

PostgreSQL for rules (small, relational, versioned, audited). Redis for counters (atomic scripts, expiry). Counters need no durability: after a loss, buckets begin full.

## Caching strategy

Rules and denied keys in process memory. Counters are themselves the fast store; do not cache them further except as leases.

## Messaging strategy

Only outside the request path: decisions for evaluation, sampled; rule changes as events.

## Scalability

Redis Cluster by key, gateways stateless. Separate clusters per region, with limits per region or asynchronously synchronized totals.

## Consistency

Per key, atomic on one shard. Across regions, approximate: global exactness would cost a cross-region round trip per request. A customer with 1,000/s could briefly achieve 2,000/s by using two regions. State this and let the business decide.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Redis shard is slow | timeout 5 ms, then rule's failure policy |
| Redis fails completely | local limit `limit / number of gateways`, alert |
| Wrong rule blocks everyone | shadow mode, staged rollout, emergency switch |
| Clock deviation | use Redis's time |
| Retries after 429 in lockstep | `Retry-After` with scatter |

## Security

Keys only from *verified* identity, never from a freely selectable header. `X-Forwarded-For` only from trusted proxies. Failure policy "deny" for login and password reset.

## Monitoring

Latency added, decisions by rule, rate of failure-policy use, share of locally rejected requests, hottest keys, rule version by gateway.

## Bottlenecks

One extremely hot key on a shard (leases, local rejection, splitting), script duration, connection count from 200 gateways.

## Trade-offs

Accuracy against latency and availability. The limiter protects capacity; a 5% deviation is harmless, 20 ms more on every request is not. Contractual quotas ("1 million per month") are a *billing* matter: count exactly and asynchronously, separately from this limiter.

## Possible improvements

Cost-based limits by measured CPU time, adaptive limits according to backend load, fair queuing between customers.

## Interview follow-up questions

??? question "Why not put everything into the gateway's memory?"
    Possible with consistent routing of a client to the same gateway, or with `limit/n`. Both are inaccurate with changing instance counts and uneven routing. It is good as an emergency mode.

??? question "How do you test that the limiter is correct?"
    Deterministic unit tests with an artificial clock; concurrency tests with many clients on one key (sum of permits ≤ capacity + rate × time); production comparison in shadow mode; fault injection on Redis.

??? question "One tenant has 10,000 users. How do you limit fairly?"
    Hierarchically: a bucket per user and one per tenant, both checked in one script. Deduct only if both permit it. The hash tag must then be the tenant, which makes large tenants hot: use leases for those.
