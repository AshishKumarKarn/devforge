---
level: Staff
summary: Protecting a server from overload with admission control, priority-based shedding, bounded queues, LIFO under load and end-to-end backpressure.
objectives:
  - Explain why throughput collapses under overload and how shedding prevents it
  - Design priority-aware admission control with bounded queues
  - Apply backpressure across synchronous calls and asynchronous pipelines
related: [hld/00-foundations/01-reliability/04-cascading-failures.md, hld/04-load-balancing/rate-limiting.md, hld/00-foundations/04-building-blocks/03-message-queues.md]
refs: [aws-shed, sre-overload, sre-cascading, reactive-streams]
---
# Load shedding and backpressure

## Why servers collapse

Retries and breakers protect the **caller**. The **server** needs its own protection. Past its capacity, a server does not simply serve its maximum and drop the rest: queues grow, every request waits longer, clients time out, but the server **still does the work** for requests whose callers have already given up. Useful throughput ("goodput") falls towards zero while the server is 100% busy.

```mermaid
xychart-beta
    %% narration: Chart of useful throughput against offered load, both as a percentage of capacity.
    %% narration: Both servers keep up until load reaches capacity, serving about 98 percent at 100 percent load.
    %% narration: Beyond that, the server without load shedding collapses: 60 percent at 125 percent load, 25 at 150, and 5 at 200.
    %% narration: The server that sheds load stays near capacity: 97, 96 and 95 percent at the same loads.
    title "Goodput under overload: with and without shedding"
    x-axis "offered load (% of capacity)" [50, 75, 100, 125, 150, 200]
    y-axis "useful throughput (% of capacity)" 0 --> 110
    line [50, 75, 98, 60, 25, 5]
    line [50, 75, 98, 97, 96, 95]
```

The falling line is a server without shedding; the flat one rejects excess work early and keeps serving at capacity. (Illustrative shape, as described in the Amazon Builders' Library and Google SRE articles.)

## Load shedding

**Reject work you cannot finish in time, as early and as cheaply as possible.**

| Technique | How |
|---|---|
| **Concurrency limit** | cap in-flight requests; reject the rest with 503 or 429 immediately |
| **Bounded queues** | a short queue absorbs bursts; when full, reject rather than grow |
| **Queue-time deadline** | when a request is dequeued, drop it if it has already waited longer than the client's timeout |
| **Priority** | shed background, batch and prefetch traffic before user-facing traffic; health checks and control-plane calls last |
| **Adaptive limits** | adjust the concurrency limit from observed latency (TCP-like algorithms such as AIMD or gradient-based limiters) |
| **Cost-aware** | charge expensive requests more against the limit |

**LIFO under load**: when the queue is long, the oldest requests are the ones most likely to have been abandoned. Serving the newest first (or dropping the oldest) keeps goodput up. Some systems switch from FIFO to LIFO only when the queue exceeds a threshold.

**Fail cheaply**: the rejection itself must cost almost nothing: before parsing a large body, before authentication calls, before touching the database.

## Where to shed

```mermaid
flowchart LR
    C["clients"] --> E["edge: rate limits per client, WAF"]
    E --> LB["load balancer: connection limits"]
    LB --> S["service: concurrency limit, priority, queue deadline"]
    S --> D["dependencies: bulkheads, breakers"]
```

[Rate limiting](../../04-load-balancing/rate-limiting.md) enforces **fairness between clients** (one tenant cannot use everything); load shedding protects the **server's capacity** whoever is sending. Both are needed.

## Backpressure

**Backpressure** is the consumer telling the producer to slow down, instead of silently buffering.

| Setting | Mechanism |
|---|---|
| TCP | receive window shrinks; the sender stops |
| Reactive Streams, Project Reactor, Akka Streams | subscriber requests `n` items; publisher sends at most `n` |
| gRPC and HTTP/2 | per-stream flow-control windows |
| Synchronous services | bounded executors; 429 or 503 with `Retry-After` propagate pressure to callers |
| Queues and logs | bounded queues block or reject producers; with Kafka, consumers lag instead, and lag becomes the signal to scale or throttle |

The alternative to backpressure is an **unbounded buffer**, which converts overload into memory exhaustion and huge latency. Every queue in a system should be bounded, with a defined behaviour when it is full: block, reject, drop oldest, or sample.

## Engineering scenario

A search API had a 10,000-entry request queue in front of a 64-thread pool. During a traffic spike, requests waited 40 seconds in the queue while clients timed out at 2 seconds; the servers were 100% busy answering nobody, and autoscaling added instances that inherited the same backlog. The fix: a queue of 128 entries, rejection of requests that had waited more than 1.5 s, priority for interactive queries over bulk export, and an adaptive concurrency limit. During the next spike, about 15% of requests got fast 503s and the rest completed within the SLO.

## Common mistakes

- Unbounded queues anywhere in the request path.
- Doing expensive work before deciding to reject.
- One priority for health checks, user traffic and batch jobs.
- Relying only on autoscaling, which reacts in minutes.

## Interview questions

??? question "What is the difference between rate limiting and load shedding?"
    Rate limiting enforces per-client quotas for fairness and abuse protection, regardless of server health. Load shedding rejects work based on the server's current capacity, regardless of who sent it. **Follow-up:** "Which do you apply first?" Both: rate limits at the edge, shedding in each service.

??? question "Why can a server's throughput fall when load rises above capacity?"
    Queues grow, latency exceeds client timeouts, and the server spends its capacity on requests whose callers have gone away, while retries add more load. Shedding excess work early keeps useful throughput near capacity.

??? question "What is backpressure?"
    A signal from a slower consumer to a faster producer to slow down, through bounded buffers, flow-control windows, demand requests or explicit rejection, so that overload does not become unbounded queues.

## Exercises

1. Design admission control for an API with interactive, batch and health-check traffic.
2. Your Kafka consumer lags by 2 hours after a spike. List three backpressure or scaling responses and their trade-offs.

## Summary

Overloaded servers collapse because they serve requests that have already been abandoned. Shed load early and cheaply with concurrency limits, bounded queues, queue-time deadlines and priorities; bound every buffer, and propagate backpressure instead of buffering.
