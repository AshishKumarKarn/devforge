---
level: Senior
priority: critical
summary: Event time versus processing time, watermarks and late events, window types, stream joins and exactly-once fault tolerance.
objectives:
  - Explain event time, processing time and how late events are handled
  - Use tumbling, hopping, sliding and session windows
  - Explain stream-stream, stream-table and table-table joins, and how stream processors recover from failures
prereqs: [hld/00-foundations/04-building-blocks/04-kafka-internals.md]
related: [hld/14-famous-system-designs/realtime-analytics.md, hld/08-messaging/delivery-semantics.md, hld/00-foundations/14-batch-and-stream-processing/03-derived-data.md]
refs: [ddia, dataflow-model, flink, kafka-design42, kip-98]
---
# Stream processing

## From batch to streams

A stream is an **unbounded** sequence of events. A stream processor consumes events, keeps state, and emits results continuously: fraud detection within milliseconds, live dashboards, alerts, keeping caches and search indexes up to date. Messages usually come from a log such as Kafka, which preserves order per partition and allows replay.

## Event time versus processing time

| Time | Meaning | Problem |
|---|---|---|
| **Event time** | when the event happened, as recorded in the event | events arrive late and out of order |
| **Processing time** | when the processor handles it | wrong whenever there is lag: a consumer restart replays a backlog and processing-time counts show a false spike |

Use event time for anything that describes the real world. Mobile clients can buffer events for hours offline, and their clocks may be wrong. A robust approach records three timestamps: the event time on the device, the send time on the device, and the receive time on the server; the difference between the last two estimates the device's clock offset.

## Late events and watermarks

With event-time windows, you never know for sure that all events for a window have arrived. A **watermark** is the processor's estimate that "no more events before time T are expected"; when it passes the end of a window, the window's result is emitted. For events that arrive after that:

- **drop them** (and count how many, to tune the watermark), or
- **emit a correction**: an updated result for the window, with downstream consumers prepared to replace values.

Google's Dataflow model formalises these choices (windowing, triggers, accumulation); Apache Flink and Apache Beam implement them.

## Windows

```mermaid
gantt
    title Window types over the same timeline (minutes)
    dateFormat mm
    axisFormat %M
    section Tumbling 5 min
    w1 :00, 5m
    w2 :05, 5m
    w3 :10, 5m
    section Hopping 5 min every 2 min
    h1 :00, 5m
    h2 :02, 5m
    h3 :04, 5m
    section Session gap 3 min
    user session A :01, 4m
    user session B :09, 3m
```

| Window | Definition | Use |
|---|---|---|
| **Tumbling** | fixed size, no overlap; each event in exactly one window | per-minute counts |
| **Hopping** | fixed size, overlapping by a hop | smoothed moving averages |
| **Sliding** | all events within an interval of each other | "more than 5 failed logins within 10 minutes" |
| **Session** | events of one key until a gap of inactivity | user sessions, sessionised analytics |

## Stream joins

| Join | Inputs | State kept | Example |
|---|---|---|---|
| **Stream-stream (window join)** | two event streams | recent events of both, indexed by join key, for the window | match each search with clicks on its results within 1 hour, to compute click-through |
| **Stream-table (enrichment)** | events and a changelog of a table | a local copy of the table, updated from its CDC stream | add the user's country to each click event |
| **Table-table (view maintenance)** | two changelogs | latest state of both | maintain a materialised timeline from tweets and follows |

The order in which a processor sees events from different streams affects the result (a profile updated just before or just after a purchase). Data warehouses solve the same problem with versioned **slowly changing dimensions**: the event references the version of the dimension in effect at the time.

## Fault tolerance and exactly-once

A stream job never finishes, so "discard the output of a failed task" does not apply directly. Techniques:

| Technique | How | Used by |
|---|---|---|
| **Micro-batching** | split the stream into small batches (around a second) and treat each like a batch job | Spark Structured Streaming |
| **Checkpointing** | periodically snapshot all operator state consistently (barriers flow with the data); on failure, restore the snapshot and replay input from the recorded offsets | Flink |
| **Atomic commit** | output messages, state changes and input offsets committed in one transaction | Kafka Streams with Kafka transactions |
| **Idempotent writes** | store the input offset with the output, or use deterministic keys, so replays overwrite instead of duplicating | sinks to databases and key-value stores |

These give **exactly-once effects within the framework** ("effectively once": a record may be processed twice, but its effect appears once). External side effects (sending an email, calling an API) still need idempotency keys or an outbox. Local state stores are rebuilt after failure from a changelog topic (Kafka Streams) or from checkpoints (Flink).

## Engineering scenario

A fraud dashboard counted payments per minute in processing time. After a 20-minute consumer outage, the backlog was processed in two minutes, and the chart showed a tenfold spike that triggered a fraud alert and a page. Switching to event-time tumbling windows with a 2-minute watermark showed the true, steady rate; late events beyond the watermark were counted in a metric instead of silently changing past minutes.

## Common mistakes

- Processing-time windows for business metrics.
- Unbounded state: joins and sessions without TTLs or windows.
- Assuming the framework's exactly-once covers external side effects.
- Watermarks that are too aggressive, silently dropping data.

## Interview questions

??? question "Event time or processing time?"
    Event time for results that describe when things happened; processing time only for operational metrics of the processor itself. Event time requires handling late and out-of-order events with watermarks, allowed lateness and corrections. **Follow-up:** "What is a watermark?" An estimate that no events earlier than a given time are still to come; it triggers window results.

??? question "How does Flink provide exactly-once state?"
    Checkpoint barriers flow through the dataflow; each operator snapshots its state when the barrier passes; on failure, all operators restore the last complete checkpoint and sources rewind to the recorded offsets. Transactional or idempotent sinks extend exactly-once to the output.

??? question "How would you enrich a click stream with user profiles at 1 million events per second?"
    A stream-table join with a local copy of the profiles kept current from the profile table's CDC stream, partitioned by user ID like the click stream, instead of a remote lookup per event.

## Exercises

1. Design a "5 failed logins in 10 minutes per user" detector: window type, key, state size, late-event policy.
2. Compute click-through rate from search and click streams, including searches with no clicks.

## Summary

Stream processing works on unbounded events with state. Use event time with watermarks, and decide how to treat late data. Choose windows by question; joins keep state from one input to match the other. Checkpoints, atomic commits and idempotent sinks give exactly-once effects inside the system; side effects outside still need idempotency.
