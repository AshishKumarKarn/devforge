---
level: Intermediate
priority: critical
summary: Vertical versus horizontal scaling, elasticity and pay-as-you-use, and strategies for using resources efficiently.
objectives:
  - Compare vertical and horizontal scaling with their limits and costs
  - Explain elasticity and pay-as-you-use cloud models
  - Choose a resource strategy: right-sizing, autoscaling, purchase options, scale to zero
related: [hld/02-scalability-reliability/index.md, hld/00-foundations/02-scalability-and-qualities/03-performance-metrics.md, hld/00-foundations/05-distributed-fundamentals/02-consistent-and-rendezvous-hashing.md]
refs: [aws-pricing, aws-wa-rel, ddia, aws-cell]
---
# Scaling and resource strategy

## What scalability means

A system is **scalable** if it can handle growth (more users, more data, more requests, more complex work) by adding resources, with cost growing roughly in proportion. Scalability is always relative to a **load parameter** you name: requests per second, concurrent users, writes per second, data volume, fan-out per write. "Is it scalable?" has no answer; "can it handle 10× the writes per second at the same p99?" does.

## Describing load: load parameters

Before asking "will it scale?", describe today's load with a few **load parameters**: requests per second, the ratio of reads to writes, concurrent users, cache hit rate, or the **distribution** of something (followers per user, items per order). Often a few extreme cases, not the average, decide the design.

*Designing Data-Intensive Applications* uses Twitter's published figures from November 2012 as the standard example: posting a tweet averaged 4.6k requests per second (over 12k at peak), while reading home timelines ran at 300k requests per second. Writes were easy; the hard part was **fan-out**: delivering each tweet to every follower's timeline.

```mermaid
flowchart TB
    subgraph read["Fan-out on read"]
        P1["post: insert into tweets table"] --> T1[("tweets")]
        R1["read timeline: join follows with tweets, merge by time"] --> T1
    end
    subgraph write["Fan-out on write"]
        P2["post"] --> Q["for each follower"] --> C1[("timeline cache of follower 1")]
        Q --> C2[("timeline cache of follower n")]
        R2["read timeline: one cache lookup"] --> C1
    end
```

| Approach | Writes | Reads | Breaks when |
|---|---|---|---|
| Fan-out on read | cheap | expensive join on every timeline load | read volume is high (300k/s) |
| Fan-out on write | one cache write **per follower** | cheap | a user with tens of millions of followers posts |
| Hybrid | fan out on write for most users; fetch celebrities' tweets at read time and merge | cheap | balanced |

The load parameter that mattered was the **distribution of followers per user**, weighted by how often each user posts, not the tweet rate. See the [news feed](../../14-famous-system-designs/news-feed.md) and [Twitter](../../14-famous-system-designs/twitter.md) case studies.

## Vertical scaling (scale up)

Use a bigger machine: more CPU cores, RAM, faster disks.

| Pros | Cons |
|---|---|
| no code or architecture change | hard ceiling: the largest machine available |
| no distribution problems: one memory, one disk, local transactions | price rises faster than capacity at the top end |
| low latency between components | still a single point of failure |
| simple operations | upgrading often needs downtime |

## Horizontal scaling (scale out)

Add more machines and split the work.

| Pros | Cons |
|---|---|
| practically no ceiling, if work can be partitioned | distributed-systems problems: partial failure, consistency, coordination |
| redundancy: losing one node loses a fraction | data must be partitioned and/or replicated |
| commodity machines, linear cost | more components to operate and observe |
| change capacity in small steps | cross-node operations (joins, transactions) become expensive |

```mermaid
flowchart LR
    subgraph up["Vertical"]
        A["4 cores"] --> B["16 cores"] --> C["64 cores"] --> D["ceiling"]
    end
    subgraph out["Horizontal"]
        N1["node"] --> N2["node node"] --> N3["node node node node ..."]
    end
```

**In practice you combine them.** Stateless tiers scale out easily. Databases often scale up first, because distribution is expensive for state, and scale out (replicas, then shards) when a single machine is no longer enough. A shared-nothing architecture, where each node has its own CPU, memory and disk and nodes coordinate only over the network, is what makes horizontal scaling of state possible.

**Scaling limits come from coordination.** Amdahl's law: if 5% of the work is serial (a lock, a single leader, one hot row), the speed-up is capped at 20×, however many nodes you add. Design for scale by removing shared points of contention: partition by key, avoid global locks, make components stateless.

## Elasticity and pay-as-you-use

**Elasticity** is scaling *automatically and quickly in both directions* with demand. The cloud turned it into a billing model: **pay as you use**. You rent capacity by the second or by the request instead of buying servers for the peak.

```mermaid
flowchart LR
    subgraph fixed["Provisioned for peak"]
        F1["capacity flat at peak level: paid all day"]
    end
    subgraph elastic["Elastic"]
        E1["capacity follows demand: paid for what runs"]
    end
```

| Model | You pay for | Good for |
|---|---|---|
| Owned hardware | everything, up front, for years | stable, very large, predictable load |
| On-demand instances | each second or hour of running capacity | variable or unknown load |
| Commitments (reserved capacity, savings plans) | a lower rate in exchange for a 1 to 3 year commitment | the steady baseline |
| Spot or preemptible capacity | deep discounts; can be reclaimed at short notice (AWS gives a two-minute warning) | batch, CI, stateless workers that tolerate interruption |
| Serverless (functions, managed queues and databases) | per request, per GB, per execution time; often zero when idle | spiky or low-volume workloads, glue code |

The AWS pricing whitepaper describes the same three principles that apply to every provider: pay as you go, pay less when you commit, pay less per unit with more volume.

## Strategies for using resources well

1. **Right-size.** Measure utilisation and pick the instance size that fits, not the one that feels safe. Over-provisioned memory is the most common waste.
2. **Cover the baseline with commitments, the peaks with on-demand, interruptible work with spot.**
3. **Autoscale on the right signal.** CPU is easy but often wrong. Scale on request rate, queue age or concurrency, which track the actual bottleneck. Scale out early and in slowly; autoscaling reacts in minutes, so keep headroom for seconds-scale spikes.
4. **Scale to zero** for development environments and rarely used services.
5. **Move work off the peak.** Queue it and process it when capacity is cheap: batch jobs at night, asynchronous processing.
6. **Use the cheapest tier that meets the requirement.** Object storage lifecycle rules move cold data to archival tiers; caches reduce expensive database reads.
7. **Make cost visible.** Tag resources by team and service; report cost per request or per customer. What is not measured is not optimised.
8. **Respect fixed limits.** Elastic front ends can overwhelm non-elastic back ends (databases, licences, partner APIs). Cap autoscaling at what downstream systems can take.

## Engineering scenario

A team moved a reporting service from four large always-on servers (used at 8% on average, 70% during the 9:00 report run) to containers that scale from 1 to 20 on queue depth, with the baseline on a savings plan and burst workers on spot capacity. Monthly compute cost fell by about two thirds. One surprise: the 9:00 burst now opened 20 × 30 database connections and hit the database limit. A connection pooler and a cap of 12 workers fixed it. Elastic compute had moved the bottleneck to a fixed resource.

## Common mistakes

- Scaling out a component whose bottleneck is a shared resource (database, lock, external API).
- Autoscaling on CPU for an I/O-bound service.
- Treating the cloud as cheap by default: pay-as-you-use is cheap only if you stop paying when you stop using.
- Sharding before trying a larger machine, better indexes or a cache.

## Interview questions

??? question "Vertical or horizontal scaling: which and when?"
    Vertical first for stateful components when it is enough, because it avoids distribution. Horizontal for stateless tiers from the start (also for availability), and for state when one machine is not enough or a single point of failure is unacceptable. **Follow-up:** "What stops horizontal scaling from being linear?" Shared contention points and coordination costs (Amdahl, coherence).

??? question "What does pay-as-you-use change in system design?"
    Capacity becomes a variable cost, so designs favour elasticity: stateless services, queues to absorb bursts, autoscaling, managed services that scale to zero. It also adds a new failure mode: runaway cost, so budgets and limits become part of the design.

??? question "How would you cut compute cost by 50% without hurting reliability?"
    Measure utilisation, right-size, commit for the baseline, spot for interruptible work, autoscale on the real bottleneck, scale non-production to zero, and move batch work off-peak. Keep enough headroom for the loss of a zone.

## Exercises

1. Pick one service. What is its load parameter? What breaks first at 10× that load?
2. Design an autoscaling policy for a queue consumer. Which metric, which thresholds, which maximum, and why?

## Summary

Scalability is relative to a named load parameter. Scale up for simplicity, out for capacity and availability, and remove coordination to scale well. The cloud makes capacity elastic and billed by use; combine commitments, on-demand and spot, autoscale on the true bottleneck, and respect fixed downstream limits.
