---
level: Intermediate
priority: critical
summary: Throughput, latency, response time, bandwidth, percentiles, utilisation and how they relate.
objectives:
  - Define throughput, latency, response time and bandwidth precisely and distinguish them
  - Read percentiles and explain tail latency
  - Relate the metrics through Little's law and queueing
related: [hld/01-system-design-fundamentals/estimation.md, hld/12-observability/index.md, hld/00-foundations/02-scalability-and-qualities/01-scaling.md]
refs: [tail, prom-hist, sre-monitoring, ddia]
---
# Performance metrics

## The vocabulary

| Metric | Definition | Unit | Analogy: a motorway |
|---|---|---|---|
| **Bandwidth** | maximum data a link *can* carry per unit of time | bit/s | number of lanes × speed limit |
| **Throughput** | work actually completed per unit of time | requests/s, MB/s, transactions/s | cars that actually pass per hour |
| **Goodput** | useful throughput: excludes retries, errors, protocol overhead, work for clients that gave up | requests/s | cars that reach their destination in time |
| **Latency** | time a request spends *waiting* before being handled, or the delay of one hop | ms | time stuck at a toll booth |
| **Response time** | what the client sees, from sending to receiving the full response | ms | door-to-door travel time |
| **Service time** | time actually spent processing | ms | time driving |
| **Utilisation** | share of time a resource is busy | % | how full the road is |
| **Saturation** | work waiting because the resource is full | queue length, wait time | the traffic jam |

The two most confused pairs:

- **Latency versus response time.** Response time = network latency (there and back) + queueing + service time. In everyday speech "latency" is used for response time; in a precise discussion, separate them, because the remedies differ (move closer versus add capacity versus optimise code).
- **Bandwidth versus throughput.** Bandwidth is the capacity of the pipe; throughput is what you get. A 1 Gbit/s link may deliver 200 Mbit/s of throughput because of TCP windows, round-trip time or a slow server.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: request (network latency)
    Note over S: waits in queue
    Note over S: service time
    S-->>C: response (network latency)
    Note over C,S: response time = all of the above
```

## Percentiles, not averages

Response times form a distribution with a long tail. The average hides it.

| Statistic | Meaning |
|---|---|
| p50 (median) | half the requests are faster |
| p95, p99, p99.9 | 95%, 99%, 99.9% are faster: the tail |
| max | the worst single request; noisy, but sometimes the only sign of a problem |

**Why the tail matters:**

- The slowest requests often belong to the most valuable users (largest accounts, most data).
- **Fan-out amplifies it.** If a page calls 50 back ends in parallel and each is slow 1% of the time, 1 − 0.99^50 ≈ **39%** of page loads are slow.
- **Aggregating percentiles is wrong.** The average of each server's p99 is not the fleet's p99. Aggregate histograms, then compute.

## How the metrics connect

**Little's law**: `in-flight requests = throughput × response time`. At 2,000 requests/s and 100 ms, 200 requests are in progress at any moment. If response time rises to 1 s at the same throughput, 2,000 are in flight, which exhausts thread pools and connections.

**Queueing**: as utilisation approaches 100%, waiting time grows sharply. For a simple single-server queue, response time ≈ service time / (1 − utilisation): ×2 at 50%, ×5 at 80%, ×10 at 90%. That is why throughput plateaus and response time explodes near saturation:

```mermaid
xychart-beta
    %% narration: Chart of response time against utilisation for one server with a 10 millisecond service time.
    %% narration: Response time is 11 milliseconds at 10 percent utilisation, 20 at 50 percent and 33 at 70 percent.
    %% narration: Then it climbs steeply: 50 at 80 percent, 100 at 90 percent and 200 at 95 percent, so queues explode as utilisation approaches 100 percent.
    title "Response time versus utilisation (single server, service time 10 ms)"
    x-axis "utilisation %" [10, 30, 50, 70, 80, 90, 95]
    y-axis "response time ms" 0 --> 210
    line [11, 14, 20, 33, 50, 100, 200]
```

**Bandwidth-delay product**: the data that must be "in flight" to fill a link is bandwidth × round-trip time. 1 Gbit/s × 100 ms = 12.5 MB. A TCP window smaller than that limits throughput regardless of bandwidth.

**Throughput versus latency trade-off**: batching raises throughput (fewer round trips, better compression, fewer disk syncs) and raises latency for the individual item. Kafka producers (`linger.ms`), group commit in databases and Nagle's algorithm all make this trade.

## Measuring correctly

- Measure **response time from the client side** as well as the server, because queueing before the server is invisible to it.
- Use load generators that send at a **constant arrival rate**. A generator that waits for each response sends less when the system is slow and under-reports the tail (coordinated omission).
- Report **throughput at a latency target** ("4,000 req/s with p99 below 200 ms"), not maximum throughput alone.
- Track **saturation signals** (queue length, pool wait time), which warn before latency rises.

## Engineering scenario

A service reported an average latency of 40 ms and a healthy dashboard, while users complained. Its p99 was 2.1 s. The cause was a synchronised cache refresh every 60 s that blocked about 1% of requests. The average barely moved; the tail was terrible, and with 20 calls per page, 18% of page views were hit. Switching dashboards to p50/p99/p99.9 histograms made the problem visible in minutes.

## Common mistakes

- Reporting averages, or averaging percentiles.
- Saying "bandwidth" for throughput, or "latency" when the bottleneck is queueing.
- Benchmarks with closed-loop generators that hide overload.
- Pushing utilisation to 90% to save money and then wondering why p99 tripled.

## Interview questions

??? question "What is the difference between latency and throughput?"
    Latency is how long one request takes (or waits); throughput is how many complete per unit of time. They are related but independent: a pipeline can have high throughput and high latency (batching), or low latency and low throughput (one fast request at a time). **Follow-up:** "How does batching affect each?" Raises throughput, raises per-item latency.

??? question "Why do we use p99 instead of the average?"
    The distribution has a long tail that the average hides, tail requests often belong to important users, and with fan-out most users experience the tail of some dependency.

??? question "A link is 10 Gbit/s but a single transfer achieves 400 Mbit/s. Why?"
    Throughput is limited by window / RTT, by the sender or receiver, by packet loss or by the application. Bandwidth is only the upper bound. Check the bandwidth-delay product and the TCP window, and use parallel streams if needed.

## Exercises

1. A service handles 800 req/s with p99 250 ms. How many concurrent requests at p99 conditions? What pool size would you set?
2. Explain to a product manager, with one picture, why running servers at 90% CPU makes the app slow.

??? success "Solution to exercise 1"
    800 × 0.25 = 200 in flight in the worst case. A pool of about 250 to 300 gives headroom; more importantly, add a timeout so that a slowdown cannot push it to thousands.

## Summary

Bandwidth is capacity, throughput is achieved work, goodput is useful work. Response time = latency + queueing + service time. Use percentiles and histograms. Little's law and queueing explain why response time explodes near full utilisation.
