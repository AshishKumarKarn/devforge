---
level: Senior
priority: critical
summary: Snowball effects, positive feedback loops, upstream and downstream, and how to stop failures from spreading.
objectives:
  - Explain how a local failure snowballs through positive feedback loops
  - Use upstream and downstream correctly in both request and data flows
  - Apply a layered set of defences against cascading failures
prereqs: [hld/00-foundations/01-reliability/03-redundancy-and-failover.md]
related: [hld/11-reliability-patterns/index.md, hld/05-caching/failure-modes.md, hld/04-load-balancing/rate-limiting.md]
refs: [sre-cascading, sre-overload, aws-shed, aws-retries, aws-smaller, aws-cell]
---
# Cascading failures and feedback loops

## The snowball effect

A **cascading failure** is a failure that grows by feeding on itself: one component fails, and the way the rest of the system reacts makes the next component fail, and so on, like a snowball rolling downhill. The original fault may be small (one slow node), but the outage becomes total.

The engine of every cascade is a **positive feedback loop**: an effect that amplifies its own cause.

```mermaid
flowchart LR
    A["node 1 is slow"] --> B["requests time out"] --> C["clients retry"] --> D["more load on all nodes"]
    D --> E["more nodes slow"] --> B
    style A stroke:#f5b454
    style E stroke:#ff6b81
```

A **negative feedback loop** does the opposite: the effect dampens its cause (a thermostat, a rate limiter, load shedding). Resilient systems are built so that overload triggers negative feedback (shed load, back off, slow down) rather than positive feedback (retry harder, add work).

## Common positive feedback loops

| Loop | How it amplifies | Breaker |
|---|---|---|
| **Retry storm** | failures cause retries, retries add load, load causes failures | retry budgets, exponential backoff with jitter, retry in one layer only |
| **Failover overload** | node dies, its traffic moves to the survivors, which overload and die (dominoes) | headroom of (N − 1)/N, load shedding, limits per node |
| **Cache stampede** | empty cache sends all traffic to the database, which slows, so the cache never refills | request coalescing, stale-while-revalidate, concurrency limits on loads |
| **Queue buildup** | slow consumers let queues grow; work in the queue is already stale; time is spent on requests whose clients have left | bounded queues, deadlines, drop expired work, LIFO under overload |
| **GC death spiral** | high memory raises GC time, which slows requests, so more are in flight, which raises memory | concurrency limits, memory-aware shedding |
| **Health-check flapping** | overloaded nodes fail health checks and are removed, increasing load on the rest | fail open when most nodes look unhealthy; do not check dependencies in liveness |
| **Autoscaling lag** | new instances start cold, take traffic before they are warm and fail checks | scale early, slow start, warm-up |
| **Thundering herd on recovery** | all clients reconnect at the same instant when a service returns | jittered reconnects, admission control |

These loops can keep a system broken even after the original trigger is gone. This is called a **metastable failure**: the system has two stable states, healthy and overloaded, and a temporary trigger pushed it into the second. Restoring the trigger does not help; you have to reduce load drastically to escape.

## Upstream and downstream

Two conventions exist, and interviews mix them, so state which one you use.

**Data flow (pipelines, events).** Data flows *downstream*, from sources to consumers:

```mermaid
flowchart LR
    S["upstream: sources, raw events"] --> I["ingestion"] --> C["cleaning, enrichment"] --> A["aggregation, joins"] --> D["downstream: reports, ML features, decisions"]
```

**Request flow (services).** The caller is *downstream* of the service it calls, and the called service is *upstream* of the caller. (Proxies such as Envoy use this convention: the "upstream" cluster is the backend.) Everyday speech in many teams uses the opposite ("downstream dependency"), which is exactly why it is worth clarifying.

### Why downstream data is usually the most valuable

In a data pipeline, every stage adds work: validation, deduplication, joins, aggregation, model scoring. The further downstream, the more **processed** the data is, the closer it is to a business decision, and the more expensive it is to rebuild. A revenue dashboard or a fraud score is worth more to the business than a single raw click event.

This has consequences for reliability:

| Consequence | Design response |
|---|---|
| Errors **propagate and amplify** downstream: one bad upstream record can corrupt many aggregates | validate at every boundary, quarantine bad records (dead-letter), data-quality checks |
| Downstream data is **derived**, so it can be rebuilt if the upstream raw data is kept | keep raw data immutable and retained; make pipelines replayable and idempotent |
| A downstream outage hurts most visibly: it is what users and executives see | put the strongest SLOs and freshness monitoring on the final outputs |
| An upstream outage starves everyone below it | buffer with durable queues; show freshness ("data as of 10:42") instead of silently stale numbers |
| A slow downstream pushes back upstream: queues grow, producers block | back-pressure, bounded buffers, priorities |

In request flows the same idea applies to **blast radius**: a failure deep in the call graph (a shared database, an authentication service) is upstream of everything, so its failure cascades to every caller. Shared upstream dependencies deserve the most protection and the most isolation.

## How to stop cascades: defence in layers

```mermaid
flowchart LR
    CL["clients: backoff + jitter, retry budget"] --> ED["edge: rate limits, admission control"] --> SV["service: deadlines, bulkheads, circuit breakers, shedding"] --> DP["dependency: concurrency limits, priorities, caches"]
    SV --> FB["fallback: degrade, serve stale"]
```

1. **Bound everything.** Timeouts on every call, deadlines propagated across hops, bounded queues, bounded pools. Unbounded resources are where cascades grow.
2. **Stop amplifying.** Retry only idempotent operations, in one layer, with exponential backoff, jitter and a budget (for example at most 10% extra traffic).
3. **Fail fast.** Circuit breakers stop calling a dependency that is failing, which protects both sides.
4. **Isolate.** Bulkheads (separate pools per dependency), cells and shuffle sharding keep one failure in one compartment.
5. **Shed load early.** Reject excess work cheaply at the edge, by priority, before it consumes resources. Drop work whose deadline has already passed.
6. **Degrade gracefully.** Serve cached or partial results; switch off non-essential features under load.
7. **Keep headroom.** Run at a utilisation where losing a node or a zone does not overload the rest.
8. **Put the smaller service in control.** When a large fleet talks to a small one, let the small one pace the large one (pull instead of push), so the small one cannot be overwhelmed.
9. **Plan the way out.** For metastable states, have a prepared lever: block most traffic, let the system drain, then ramp up gradually.
10. **Test it.** Load tests beyond capacity, fault injection, game days. Watch whether the system recovers on its own when the load drops.

## Engineering scenario

At 09:00 a marketing email doubled traffic. One of eight API nodes was slower because of a noisy neighbour. Its requests timed out at 5 s, clients retried three times, and the other seven nodes now received 1.5 times the doubled load. Their latency rose, their health checks timed out, the load balancer removed two of them, and the remaining five collapsed within four minutes. The emailed traffic ended at 09:30, but the system did not recover, because every client was retrying on a cold, empty cache.

Recovery required blocking 80% of traffic at the edge, letting caches fill, and ramping back up over 20 minutes. The fixes: a retry budget in the client SDK, load shedding by priority at the gateway, health checks that fail open, a 2-second deadline, and capacity planned for N − 1 at peak.

## Common mistakes

- Adding retries everywhere "for resilience", which builds the retry storm.
- Autoscaling as the only defence: it reacts in minutes, cascades happen in seconds.
- Health checks that test shared dependencies, so a database blip removes every node.
- Treating derived downstream data as the source of truth and discarding the raw upstream data.

## Interview questions

??? question "What is a cascading failure? Give a concrete example."
    A failure that spreads because the system's reaction amplifies it. Example: one database replica fails, the others receive its read traffic, become slow, connections pile up in the application, threads run out, the application fails health checks, and the load balancer removes it. **Follow-up:** "Where would you break this chain?" Headroom on replicas, connection and concurrency limits, timeouts, and health checks that do not depend on the database.

??? question "What is a positive feedback loop in a distributed system?"
    An effect that increases its own cause, such as retries on timeouts adding the load that causes the timeouts. Break it with negative feedback: backoff, budgets, shedding, breakers.

??? question "Why is downstream data more valuable than upstream data, and how does that change the design?"
    It has been processed: cleaned, joined, aggregated, and it drives decisions. It is costly to recompute and errors from upstream accumulate in it. So keep raw upstream data immutable and replayable, validate at each stage, and give downstream outputs the strongest freshness and correctness monitoring.

??? question "What is a metastable failure?"
    The system stays broken after the trigger is removed because a feedback loop (retries, cold cache) keeps it overloaded. Recovery needs a large, deliberate load reduction and a gradual ramp-up.

## Exercises

1. Draw the feedback loops in one of your systems. For each, name the component that would provide negative feedback.
2. Find one place where a retry, health check or autoscaling rule could amplify a failure, and fix it.

## Summary

Cascades are positive feedback loops: retries, failover overload, cold caches, flapping. Break them with bounds, budgets, isolation, shedding, graceful degradation and headroom. Know which way upstream and downstream point, and protect the derived downstream data by keeping upstream data replayable.
