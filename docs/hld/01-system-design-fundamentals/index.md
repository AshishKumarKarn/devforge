---
level: Intermediate
priority: critical
objectives:
  - Separate HLD from LLD and know what each must answer
  - Turn a vague prompt into functional and measurable non-functional requirements
  - Run a design discussion with a repeatable method and time plan
related: [hld/01-system-design-fundamentals/estimation.md, hld/15-interview-preparation/index.md, hld/14-famous-system-designs/index.md]
refs: [sre-nalsd, sre-slo]
---
# System design methodology

## Why design at all?

Code can be refactored in a day. A partition key, a synchronous dependency between teams or a consistency promise to customers takes quarters to change. High-level design is the practice of identifying those **expensive-to-reverse decisions** and making them deliberately.

## HLD and LLD

| | High-level design | Low-level design |
|---|---|---|
| Question | Which components, which data flows, which guarantees? | How is one component built inside? |
| Output | architecture diagram, data model, APIs, capacity, failure analysis | classes, interfaces, algorithms, locking |
| Changes with | load, availability, organization | code quality, extensibility |
| Example | "Feed is precomputed per user, except for celebrities" | "`FeedMerger` uses a heap over iterators" |

They meet at APIs and data models. Weak designs often look good at one level and fail at the other.

## Requirements

### Functional

What can users do? Express as a short list of verbs, and then **cut**. "Design Twitter" has fifty features; a good 45-minute design has three or four. Say what you leave out.

### Non-functional

These decide the architecture. Each needs a **number**:

| Weak | Useful |
|---|---|
| "highly available" | 99.95% per month for redirects, 99.9% for link creation |
| "fast" | p99 below 100 ms at the server for reads |
| "scalable" | 100 million users, 10:1 peak to average, doubling yearly |
| "consistent" | a user sees their own writes at once, others within 5 seconds |
| "durable" | no acknowledged payment is ever lost (RPO 0) |

Ask which property may be *sacrificed*. "If the link between regions fails, should the cart accept writes or show an error?" tells you more than ten general questions.

## The method

```mermaid
flowchart TD
    A["1. Scope: features, users, exclusions"] --> B["2. Quality targets with numbers"]
    B --> C["3. Estimate: QPS, storage, bandwidth"]
    C --> D["4. API and core data model"]
    D --> E["5. Simplest design that works"]
    E --> F["6. Find the bottleneck, deepen two areas"]
    F --> G["7. Break it: failures, hot keys, growth"]
    G --> H["8. Trade-offs, what you would do next"]
    F -. "new insight" .-> D
```

| Phase | Of 45 minutes | Sign that you do it well |
|---|---|---|
| Scope and targets | 6 | the interviewer adds or removes a requirement |
| Estimation | 4 | a number changes a decision |
| API and data | 7 | access patterns are written down |
| High-level design | 10 | every box has a reason |
| Deep dives | 13 | you compare two options, with costs |
| Failures and wrap-up | 5 | you name the weakest point yourself |

### Start simple

Begin with client, service, database. Then let a *number* force each addition: "40,000 reads per second on 200 GB of hot data exceeds one node comfortably, so I add a cache". Starting with Kafka, Redis and twelve microservices shows vocabulary and not judgement.

### Latency budgets

Divide the target among the hops. For 200 ms at p99:

| Hop | Budget |
|---|---|
| Client to edge, TLS resumed | 40 ms |
| Gateway: authentication, limits | 10 ms |
| Service logic | 20 ms |
| Cache, 3 sequential calls | 6 ms |
| Database on a miss | 40 ms |
| Response to client | 40 ms |
| **Reserve** | 44 ms |

Percentiles do not add up simply, and fan-out makes it worse: if a request waits for 100 servers, each slow in 1% of cases, then 1 - 0.99^100 = **63%** of requests see at least one slow response. This is why tail latency needs explicit design.

## Engineering scenario

Two teams discussed for weeks whether notifications needed Kafka. The estimate: 2 million per day, or 23 per second on average and perhaps 500 at peak. One PostgreSQL table with `SKIP LOCKED` workers covers that with a wide margin, and the team already operated PostgreSQL. They set a trigger: "reconsider at 2,000 per second or when a third consumer appears". The design contained a decision, a reason and a condition for revising it.

## Common mistakes

- Designing before asking.
- Computing numbers that never influence a choice.
- Naming products instead of properties. Say "a durable, partitioned log, for example Kafka".
- Treating the happy path only.
- Defending a choice although the interviewer offered new facts.

## Interview questions

??? question "The interviewer says only: 'Design Instagram.' What are your first sentences?"
    "I'd like to agree on scope. I suggest: upload photos, follow users, home feed. I leave out stories, messages and ads unless you prefer one of them. May I assume 500 million daily users, mostly reading, and that the feed may be some seconds behind, while uploads must never be lost?" In 30 seconds you showed prioritization, the read/write ratio and consistency thinking.

??? question "How do you handle a requirement you consider unreasonable, such as zero downtime and zero data loss worldwide at minimal cost?"
    Translate it into costs. "RPO 0 across regions means synchronous replication, which adds the round trip between regions to every write, perhaps 70 ms or more. For payments I'd accept that; for likes I would not. May I classify data?" Offer choices rather than refusal.

??? question "When is a design finished?"
    When each target is met by an identifiable mechanism, failures have a defined behaviour, and remaining risks are named with triggers. In interviews: when time is nearly over, so plan to have a complete simple design by the middle.

## Exercises

1. Write scope and measurable targets for "design a parking system". Maximum five lines each.
2. Take an architecture from your company. Which number justified each component? Mark those without one.

## Summary

Scope, numbers, API and data, simple design, deepening, failure. Non-functional requirements shape architecture, and they need units. Every component earns its place.
