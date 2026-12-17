---
level: Intermediate
priority: critical
objectives:
  - Explain layer 4 and layer 7 balancing and where each belongs
  - Choose an algorithm from the request profile
  - Design health checks that do not cause outages
related: [hld/04-load-balancing/consistent-hashing.md, hld/04-load-balancing/rate-limiting.md, hld/03-networking/index.md, hld/11-reliability-patterns/index.md]
refs: [sre-lbfe, sre-lbdc, maglev, envoy-lb, aws-health, k8s-probes]
---
# Load balancing

## Why

Several instances are useful only if something distributes work among them, notices failures, and lets you replace instances without users noticing. The balancer thus provides **scaling, availability and deployability** together.

## Layers

```mermaid
flowchart TB
    U["users"] --> G["global: GeoDNS or anycast picks a region"]
    G --> L4["layer 4: per connection, very fast"]
    L4 --> L7A["layer 7 proxy"]
    L4 --> L7B["layer 7 proxy"]
    L7A --> S1["service"]
    L7A --> S2["service"]
    L7B --> S2
    L7B --> S3["service"]
```

| | Layer 4 | Layer 7 |
|---|---|---|
| Sees | IP, port | URL, headers, cookies, gRPC method |
| Balances | connections | individual requests |
| Can | forward at line rate, preserve any protocol | route, retry, authenticate, terminate TLS, canary |
| Cost | minimal | CPU, buffering, one more hop |

**Who balances the balancers?** Two in active-passive with a floating IP, DNS with several addresses, or ECMP routing over many balancers, as described in Google's Maglev paper.

## Algorithms

| Algorithm | Idea | Good for | Weak when |
|---|---|---|---|
| Round robin | in turn | equal servers, equal requests | durations vary |
| Weighted round robin | in proportion to capacity | mixed hardware, canaries | weights become stale |
| **Least connections / requests** | lowest number open | variable durations | a server that fails *fast* looks idle |
| Least response time | fastest | heterogeneous latency | oscillation |
| **Power of two choices** | pick two at random, take the less loaded | large systems, several balancers | few servers |
| Hash of IP or key | same key, same server | caches, affinity | hot keys |
| Consistent hash | as above, few moves on change | stateful, caches | see [next lesson](consistent-hashing.md) |

**Why two random choices work so well.** With purely random distribution, the fullest of n servers gets about log n / log log n items. With two choices it is about log log n, an exponential improvement for one additional look. It also avoids the *herd effect*, in which all balancers simultaneously send traffic to the server that was least loaded a moment ago.

!!! danger "The black-hole server"
    An instance that answers every request with 500 in 1 ms has the fewest open connections. Least-connections sends it *more* traffic. Combine with **outlier detection**, which ejects instances by error rate.

## Health checks

| Type | Checks | Reaction |
|---|---|---|
| Liveness | is the process stuck? | restart |
| Readiness | can it serve now? | remove from balancing, do not restart |
| Passive | errors in real traffic | temporary ejection |

**Do not check shared dependencies in liveness.** If every pod's liveness test queries the database, a short database problem restarts *all* pods, and a brief disruption becomes a long outage. Even in readiness it is dangerous: all instances disappear at once. Good balancers *fail open*: if all are unhealthy, they send traffic to all, since it is probably the check that is wrong.

## Sticky sessions

A cookie binds a client to an instance. This enables local state at the price of uneven load, lost sessions on failure and slow draining. Better to store sessions externally (Redis) or in signed tokens. Legitimate uses: WebSockets, large local caches with consistent hashing.

## Deployment without errors

1. Mark the instance as not ready.
2. Wait until every balancer has noticed. Pods that terminate immediately cause 502 responses, because endpoints propagate with a delay.
3. Finish open requests, with a limit.
4. Terminate.

New instances get less traffic at first (*slow start*), so JIT compilation and caches can warm up.

## Engineering scenario

After scaling from 10 to 20 instances, the old ones stayed at 90% CPU and the new at 5%. Clients used HTTP/2 through a layer 4 balancer, and the existing connections stayed where they were. Solution: layer 7 balancing, and as an immediate measure a maximum connection age of five minutes on the servers.

## Interview questions

??? question "Round robin or least connections?"
    With similar, short requests round robin is sufficient and simple. With mixed durations, round robin overloads servers that happen to get several slow requests. Then least requests or two random choices, plus outlier detection.

??? question "Client-side or server-side load balancing?"
    Client-side saves a hop and a component, and the client can observe latency itself. But each language needs a library and updates are hard. A sidecar or node proxy is the compromise: local to the client, operated centrally.

??? question "How do you balance between regions?"
    GeoDNS or anycast to the nearest healthy region; capacity limits per region with overflow. Data locality decides: if a user's data has a home region, routing must know that. Beware: failover moves 100% of one region's traffic to others, which must have reserves or shed load.

## Exercises

1. Simulate random, round robin and two choices with 100 servers and variable durations. Compare the maximum queue.
2. Write readiness and liveness checks for a service with database, cache and an optional dependency. Justify each.

## Summary

Layer 4 for connections, layer 7 for requests. Least requests with two choices is a strong default. Health checks must not turn a partial problem into a total one. Drain before you stop.
