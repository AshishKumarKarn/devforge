---
level: Intermediate
objectives:
  - Use metrics, logs and traces for the questions each answers
  - Instrument services with RED and USE
  - Control cardinality and telemetry cost
related: [hld/12-observability/slo-incidents.md, hld/11-reliability-patterns/index.md]
refs: [sre-monitoring, otel, tracectx, prom, prom-hist, grafana, dapper]
---
# Metrics, logs and traces

## Why observability

**Monitoring** tells you that something known is broken. **Observability** lets you ask new questions without deploying new code: "Why is it slow only for Android customers in Brazil with more than 50 items in the basket?" In distributed systems the second is necessary, since most serious failures are new.

## Three signals

| Signal | Answers | Cost grows with | Weak at |
|---|---|---|---|
| **Metrics** | is something wrong, how much, since when | number of label combinations | individual cases |
| **Traces** | where in the chain | requests × spans | overall picture, if sampled |
| **Logs** | what exactly happened here | volume | aggregation |

The power lies in the **connection**: from an alert (metric) via an *exemplar* to a trace, and from the trace ID to the logs. Put the trace ID in every log line.

```mermaid
flowchart LR
    S["services with OpenTelemetry SDK or agent"] --> C["OTel collector: batch, filter, sample"]
    C --> M["Prometheus or compatible"]
    C --> T["trace store"]
    C --> L["log store"]
    M --> G["Grafana"]
    T --> G
    L --> G
    M --> A["alerting"]
```

**OpenTelemetry** standardizes APIs, protocol (OTLP) and names, so you can change the vendor without touching code.

## What to measure

- **RED** for services: rate, errors, duration.
- **USE** for resources: utilization, saturation, errors. *Saturation* (queue length, waiting time for the pool) warns before utilization does.
- **Golden signals** (Google SRE): latency, traffic, errors, saturation.
- **Business metrics**: orders per minute. Often the best alarm, since it also sees errors that return 200.

Measure the latency of successes and errors separately; fast errors otherwise improve the average.

## Percentiles and their traps

The average hides everything. With 99 requests of 10 ms and one of 10 s, the average is 110 ms, which nobody experienced.

- **Percentiles cannot be averaged.** The mean of ten servers' p99 is not the p99 of the total. Aggregate *histograms*, then calculate.
- Prometheus calculates within bucket limits: choose them around your target.
- The p99 of a service affects more than 1% of *users*: with 50 requests per page, 1 - 0.99^50 = 39% of page views see at least one slow response.
- **Coordinated omission**: a load generator that waits for slow answers sends fewer requests and measures too optimistically. Use tools with constant arrival rate.

## Cardinality

Each label combination is a separate time series. `method × status × route × pod` = 5 × 10 × 50 × 100 = 250,000. Adding `user_id` with a million values breaks the system.

Rule: labels only with limited, known values. High-cardinality details belong in traces and logs. Use the route template `/orders/{id}`, never the real path.

## Distributed tracing

A trace consists of spans with parent, start, duration and attributes. Context travels in the `traceparent` header (W3C), and also in message headers.

**Sampling**

| | Head-based | Tail-based |
|---|---|---|
| Decision | at the start, at random | after the end |
| Cost | low | all spans must be buffered |
| Finds rare errors | by luck | **yes**: keep errors and slow ones |

Typical: 1% of normal and 100% of errors and slow requests through a tail-sampling collector.

## Logs

Structured (JSON), with time, level, service, version, trace ID and business key. No passwords, tokens or card numbers: filter in the library, not through discipline. `ERROR` means someone must act. Logs are also an attack surface, so never build log formats from user input.

## Engineering scenario

p99 rose from 200 ms to 3 s, but only on one service and only sometimes. Metrics showed: no CPU, no errors. Traces showed: the gap lay *between* two spans, so waiting before the database call. The pool metric confirmed: waiting time for connections. The logs of those trace IDs revealed a nightly export holding connections for minutes. Three signals, three steps, nine minutes.

## Interview questions

??? question "You may have only four dashboards. Which?"
    User view: success rate and latency of the critical journeys. Services: RED per service. Resources: saturation of databases, pools, queues. Changes: deployments and flags as markers over everything, since most incidents follow a change.

??? question "Costs for telemetry exceed those for computing. What do you do?"
    Determine the biggest producers; reduce cardinality and unused metrics; sample traces from the tail; logs: lower level, shorter retention, cheap storage for old data; replace log-based metrics by real ones. Check what was never queried.

??? question "Push or pull for metrics?"
    Pull (Prometheus): the server knows the targets and notices when one is missing. Difficult for short-lived jobs and behind firewalls. Push (OTLP): suits these, but missing data is ambiguous. Both work at scale; consistency matters more.

## Exercises

1. Calculate the number of time series for a histogram with 12 buckets, 40 routes, 5 status classes, 60 pods.
2. Follow one request in your system from alert to log line. Where does the chain break?

??? success "Solution to exercise 1"
    About (12 + 2) × 40 × 5 × 60 = 168,000. Aggregate away the pod label by recording rules.

## Summary

Metrics recognise, traces locate, logs explain. Aggregate histograms, limit cardinality, sample from the tail, and link all three by trace ID.
