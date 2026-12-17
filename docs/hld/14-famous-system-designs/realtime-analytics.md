---
level: Staff
objectives:
  - Process events in event-time windows with late data
  - Combine stream processing with a column store
  - Estimate distinct counts and percentiles with sketches
prereqs: [hld/08-messaging/kafka.md]
related: [hld/12-observability/index.md, hld/14-famous-system-designs/youtube.md]
refs: [flink, clickhouse, kafka, hll, kafka-design]
---
# Real-time analytics platform

## Problem statement

Show product and operations dashboards over billions of events per day with data no more than a minute old: counts, unique users, revenue, percentiles, by any dimension. The difficulties: **late and duplicate events**, high cardinality, and queries that must stay fast as data grows.

## Functional requirements

- Ingest events from apps and services
- Dashboards with filters and group-by over the last minutes to months
- Alerts on metrics
- Ad hoc queries

## Non-functional requirements

- Freshness below 1 minute
- Query p95 below 2 s on 30 days
- No event lost; duplicates removed
- Cost proportional to use

## Assumptions

10 billion events per day, 1 KB each raw, 30 dimensions, peak 3 ×, raw retention 90 days, aggregates 2 years.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Events | 10B / 86,400 | 116,000/s, peak 350,000 |
| Ingest | 350,000 × 1 KB | 350 MB/s |
| Raw per day | 10 TB, ~1 TB compressed in columns | 90 TB for 90 days |
| Minute aggregates | depends on cardinality | design to keep below 1% of raw |

**Conclusion**: columnar compression makes raw retention affordable; the danger is combinatorial explosion in pre-aggregates.

## API design

```text
POST /v1/events     [ { eventId, type, ts, userId, props: {...} } ]      batched by SDK
POST /v1/query      { metric: "revenue", groupBy: ["country"], filters: {...}, from, to, granularity: "1m" }
```

## Data model

- Raw events table: partitioned by day, ordered by `(type, ts)`, columnar
- Rollups: `(minute, type, country, platform) → count, sum, HLL sketch of users, quantile sketch`

## High-level architecture

```mermaid
flowchart LR
    SDK["SDKs, services"] --> COL["collectors: validate, enrich"] --> K["Kafka, partitioned"]
    K --> SP["stream processor: dedupe, windows, rollups"]
    SP --> OL[("column store: rollups and raw")]
    K --> RAW["batch sink"] --> LAKE[("object storage, Parquet")]
    LAKE --> BATCH["daily correction jobs"] --> OL
    OL --> QS["query service, cache"] --> DASH["dashboards, alerts"]
```

## Component details

### Event time and windows

Events carry their own timestamp. A tumbling one-minute window by **event time** groups correctly even if events arrive late. A **watermark** says "no more events older than T are expected"; windows close at the watermark. Events after that go to a correction path (update the closed window, or the daily batch).

### Deduplication

Mobile SDKs retry. Keep event IDs per window in the processor state (with TTL beyond the lateness bound), and drop repeats.

### Sketches

Distinct users cannot be summed across minutes, but **HyperLogLog** sketches can be merged: store per minute, merge for any range, ~1% error in a few KB. Quantile sketches (t-digest, KLL) do the same for percentiles.

### Column store

Stores each column separately, compressed; queries read only needed columns, skip blocks by min/max, and run vectorised. ClickHouse, Druid and Pinot are typical; BigQuery or Redshift for less strict latency.

### Lambda or kappa

Lambda: a stream path for speed and a batch path for correctness, merged. Kappa: one stream path, replay from Kafka for corrections. With retained raw data in the lake, a daily batch reconciliation is cheap insurance.

## Database selection

Column store for queries; object storage as the record (Parquet); Kafka as the buffer and replay source.

## Caching strategy

Query results by query hash and time bucket; completed buckets cache forever, the current minute shortly.

## Messaging strategy

Kafka partitioned by user or session ID for dedup locality; producers idempotent; processors with exactly-once state and output to Kafka, with idempotent upserts in the store.

## Scalability

Partitions for parallelism, processors scale to partitions, the column store shards by time and dimension.

## Consistency

Approximate for live numbers, corrected later; both values must be explained in the UI ("last hour: preliminary").

## Failure scenarios

| Failure | Reaction |
|---|---|
| Processor crash | restore from checkpoint, reprocess from offsets |
| Late burst (phones offline for a day) | correction path updates past windows |
| Column store slow | serve cached rollups; degrade raw queries |
| Schema change breaks parser | schema registry, DLQ for invalid events |

## Security

Personal data minimised and pseudonymised, access control per dataset, row-level filters for tenants, deletion requests applied to raw data.

## Monitoring

End-to-end lag (event time to queryable), late event share, dedup rate, query latency, cost per query, cardinality per dimension.

## Bottlenecks

High-cardinality dimensions (user ID as group-by), joins at query time, hot partitions from one large customer.

## Trade-offs

Pre-aggregation is fast and inflexible; raw queries are flexible and expensive. Waiting longer for late data improves accuracy and worsens freshness.

## Possible improvements

Anomaly detection, tiered storage, materialised views by dashboard usage.

## Interview follow-up questions

??? question "Why not count unique users with a set per minute?"
    Sets grow with users and cannot be stored per minute and dimension at scale. HLL sketches are tiny and mergeable, with known error.

??? question "How late may data be?"
    A business decision with a technical cost: the window stays open as long. Usually minutes for live, with a daily correction for everything else.

??? question "What is the difference between processing time and event time?"
    Processing time is when the system sees the event; event time is when it happened. Only event time gives correct results when events are delayed or replayed.
