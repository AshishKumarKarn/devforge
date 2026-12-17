---
level: Senior
priority: critical
objectives:
  - Compare five limiting algorithms on accuracy, memory and bursts
  - Build a correct distributed limiter
  - Decide where to limit, by what key, and how to answer
prereqs: [hld/04-load-balancing/index.md]
related: [hld/14-famous-system-designs/rate-limiter.md, hld/11-reliability-patterns/index.md, core-java/16-exercises/index.md]
refs: [rfc6585, stripe-rl, cf-rl, redis-lua, sre-overload]
---
# Rate limiting and traffic shaping

## Why limit

Capacity is finite, and demand is not. Without limits, one faulty client consumes everyone's share. Limits provide **fairness** between customers, **protection** of downstream systems, **cost control** and a brake on abuse. They are different from *load shedding*: a rate limit asks "does this client exceed its share?", load shedding asks "am I overloaded?". You need both.

## Algorithms

| Algorithm | State per key | Bursts | Accuracy |
|---|---|---|---|
| Fixed window | one counter | up to **twice** the limit at window edges | coarse |
| Sliding log | one timestamp per request | none | exact, expensive |
| **Sliding window counter** | two counters | smoothed | good approximation |
| **Token bucket** | tokens and time | allowed up to capacity | exact for its definition |
| Leaky bucket | queue or level | smoothed to constant output | exact output rate |

### The flaw of the fixed window

Limit 100 per minute. 100 requests arrive at 12:00:59 and 100 more at 12:01:00. Both windows are satisfied, and 200 requests came in one second.

### Sliding window counter

Weight the previous window by how much of it still overlaps:

```text
estimate = current + previous × (1 - elapsed share of current window)
         = 30 + 80 × (1 - 0.25) = 90      -> below 100, allow
```

It assumes even distribution in the previous window. Cloudflare reported in its blog that in an analysis of 400 million requests, only 0.003% were wrongly allowed or limited.

### Token bucket

Tokens arrive at constant rate up to a maximum; each request takes one. It separates *average rate* from *permitted burst*, which suits real clients: a page load triggers 20 calls and then silence. It is the usual default for APIs. A Java implementation is in the [exercises](../../core-java/16-exercises/index.md#3-token-bucket).

### Leaky bucket

Requests enter a queue and leave at constant rate. This is **shaping** (delaying), as opposed to **policing** (rejecting). Useful in front of a system that tolerates no bursts, such as an external partner with a strict limit.

```mermaid
flowchart LR
    subgraph TB["Token bucket"]
        R1["refill r per second"] --> B1["bucket, capacity b"]
        Q1["request"] --> D1{"token?"}
        B1 --> D1
        D1 -- yes --> P1["pass at once"]
        D1 -- no --> X1["429"]
    end
    subgraph LB["Leaky bucket as queue"]
        Q2["request"] --> B2["queue, capacity b"] --> O2["leaves at constant rate r"]
        Q2 -. "queue full" .-> X2["429"]
    end
```

## Distributed limiting

Ten gateways with local counters allow ten times the limit. Options:

| Approach | Accuracy | Latency | If it fails |
|---|---|---|---|
| Central store (Redis) per request | high | about 1 ms | decide: open or closed |
| Local with share `limit / n` | poor with uneven routing | none | none |
| Local with asynchronous synchronization | approximate | none | continues locally |
| Lease: each node fetches 100 tokens | good | rarely | remaining tokens |

**Atomicity.** `GET`, compare, `INCR` is a race. Use one atomic step, a Lua script in Redis:

```lua
-- KEYS[1] bucket   ARGV: rate per second, capacity, cost
local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2]) / 1e6
local s = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local rate, cap, cost = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
local tokens = math.min(cap, (tonumber(s[1]) or cap) + (now - (tonumber(s[2]) or now)) * rate)
local allowed = tokens >= cost
if allowed then tokens = tokens - cost end
redis.call('HSET', KEYS[1], 'tokens', tokens, 'ts', now)
redis.call('PEXPIRE', KEYS[1], math.ceil(cap / rate * 1000) + 1000)
return { allowed and 1 or 0, tostring(tokens) }
```

The server's clock avoids deviations between gateways, and expiry removes inactive keys.

**Open or closed?** If Redis is down, a general API limiter should *fail open*, with a local emergency limit. For login attempts or expensive operations, *fail closed* or use a strict local limit.

## Where and by what key

- **Edge**: by IP, coarse, against attacks. Beware of carrier NAT, where thousands of users share one address.
- **Gateway**: by API key, user or tenant, according to contract.
- **Service**: by expensive operation.
- **Client**: own outgoing limit, to respect a partner's quota.

Limit **cost, not only count**. A search across 10 years should consume more tokens than a lookup by ID.

## A good answer

```text
HTTP/1.1 429 Too Many Requests
Retry-After: 12
Content-Type: application/problem+json
```

Add random jitter in clients, otherwise all return in the twelfth second.

## Interview questions

??? question "Which algorithm for a public API with plans of 100 requests/min and occasional bursts?"
    Token bucket with a refill of 100/60 per second and capacity about 20 to 50, depending on how much burst the backend tolerates. Two buckets together express "100 per minute and at most 20 per second".

??? question "A key gets 500,000 requests per second, exceeding one Redis shard. What do you do?"
    Reject locally: once a key is over its limit, gateways remember that until the window ends and do not ask Redis. Lease tokens in batches. Split the bucket into sub-buckets over shards. Attack traffic belongs at the edge.

??? question "How do you introduce limits without harming customers?"
    Shadow mode first: count and log, but do not block. Evaluate who would be affected, set limits, notify customers, then activate in steps. Expose the remaining quota in response headers.

## Exercises

1. Compute the maximum number of requests in any 60 s for a token bucket with rate 2/s and capacity 30.
2. Extend the script to check two buckets atomically. What must you consider in Redis Cluster?

??? success "Solutions"
    1\. 30 + 2 × 60 = 150. 2\. Both keys must lie in the same slot; use a hash tag such as `rl:{user42}:sec` and `rl:{user42}:min`. Deduct only if both permit it.

## Summary

Token bucket for APIs, sliding counter for "n per period", leaky bucket for shaping. Make the decision atomic, define failure behaviour, limit by cost and answer with `Retry-After`.
