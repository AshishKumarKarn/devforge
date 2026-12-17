---
level: Intermediate
objectives:
  - Recall balancing layers, algorithms and health check rules
  - Explain consistent hashing and rate limiting in one breath
related: [hld/04-load-balancing/index.md, hld/04-load-balancing/consistent-hashing.md, hld/04-load-balancing/rate-limiting.md]
refs: [envoy-lb, maglev, stripe-rl, k8s-probes]
---
# Load balancing in seven minutes

## Layers

| | L4 | L7 |
|---|---|---|
| balances | connections | requests |
| sees | IP and port | URL, headers, method |
| can | very fast forwarding | routing, retries, TLS, canaries |
| trap | HTTP/2 and gRPC stick to one backend | extra hop, CPU |

## Algorithms

- **Round robin**: equal servers, equal work.
- **Least requests**: variable durations. Beware the fast-failing "black hole" server; add outlier detection.
- **Power of two choices**: pick two at random, use the lighter. Near-optimal, no herding.
- **Consistent hash**: affinity for caches and stateful services.

## Health checks

- Liveness restarts, readiness removes from rotation.
- Never put shared dependencies (database) in liveness.
- Fail open when all backends look unhealthy.
- Drain before shutdown: not ready → wait → finish requests → exit.

## Consistent hashing

Modulo moves ~(n−1)/n of keys on change; a ring moves ~1/n. Virtual nodes even out load and spread a failed node's keys. In practice: fixed logical partitions mapped to nodes (Redis 16,384 slots, Kafka partitions). Hot keys still need local caching or key splitting.

## Rate limiting

| Algorithm | Use |
|---|---|
| Token bucket | APIs: rate plus burst |
| Sliding window counter | "N per minute" with little memory |
| Leaky bucket | shaping to a constant rate |
| Fixed window | simple, allows 2× at the edge |

Distributed: atomic Lua script in Redis keyed by client, local rejection of known offenders, failure policy (open for general APIs, closed for login), `429` with `Retry-After`.

## Rapid-fire questions

??? question "New pods get no traffic after scaling out. Why?"
    Long-lived HTTP/2 connections through an L4 balancer stay on old pods. Use L7 balancing or cap connection age.

??? question "Rate limit vs load shedding?"
    Rate limiting enforces fairness per client regardless of load; shedding protects the server under overload regardless of client.
