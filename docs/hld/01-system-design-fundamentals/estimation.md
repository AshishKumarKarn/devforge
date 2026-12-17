---
level: Intermediate
priority: critical
objectives:
  - Estimate QPS, storage, bandwidth, cache and server count in minutes
  - Use Little's law to size concurrency and pools
  - Recognise which estimate changes the architecture
prereqs: [hld/01-system-design-fundamentals/index.md]
related: [hld/02-scalability-reliability/index.md, hld/14-famous-system-designs/url-shortener.md]
refs: [sre-nalsd, tail]
---
# Capacity estimation

## Why estimate

The goal is the **order of magnitude**, because that is where designs differ. 50 QPS fits a single machine. 50,000 needs caching and replicas. 5 million needs partitioning at every level. Whether it is 48,000 or 53,000 does not matter.

## Numbers to remember

| Quantity | Approximation |
|---|---|
| Seconds per day | 86,400, round to **100,000** |
| 1 million per day | about **12 per second** |
| 2^10, 2^20, 2^30, 2^40 | thousand, million, billion, trillion |
| Availability 99.9% | 43 minutes of downtime per 30 days |
| Availability 99.99% | 4.3 minutes per 30 days |

| Operation | Order of magnitude |
|---|---|
| L1 cache | 1 ns |
| Main memory | 100 ns |
| NVMe SSD random read | 20 to 100 µs |
| Round trip within a data centre zone | 0.1 to 0.5 ms |
| Disk seek (HDD) | 5 to 10 ms |
| Round trip within a continent | 20 to 50 ms |
| Round trip between continents | 100 to 250 ms |

| Component, one ordinary node | Rough capacity, always benchmark |
|---|---|
| Stateless Java service | 1,000 to 10,000 requests/s, depending on work |
| PostgreSQL | 5,000 to 50,000 simple reads/s, some thousand writes/s |
| Redis | 100,000 or more operations/s |
| Kafka broker | hundreds of MB/s |

These capacities are *planning assumptions* to expose bottlenecks. Present them as such.

## The chain

```mermaid
flowchart LR
    U["DAU"] --> A["actions per user"] --> D["per day"] --> Q["average QPS"] --> P["peak QPS, times 2 to 10"]
    D --> S["storage per day"] --> Y["times years, times replicas"]
    P --> B["bandwidth"]
    P --> N["servers"]
    Q --> C["cache size from hot data"]
```

## Worked example: photo sharing

**Assumptions**: 100 million DAU. Each views 50 photos and 20% upload one per day. Photo 1 MB as stored, 200 KB as displayed. Metadata 500 bytes. Peak = 3 × average.

| Quantity | Calculation | Result |
|---|---|---|
| Uploads per day | 100M × 0.2 | 20M |
| Upload QPS | 20M / 86,400 | 231 average, 700 peak |
| Views per day | 100M × 50 | 5B |
| View QPS | 5B / 86,400 | 58,000 average, 174,000 peak |
| Photo storage per day | 20M × 1 MB | 20 TB |
| Five years | 20 TB × 1,825 | 36.5 PB before replication |
| Metadata, five years | 20M × 500 B × 1,825 | 18 TB |
| Egress at peak | 174,000 × 200 KB | 35 GB/s = **278 Gbit/s** |

**What follows from this?**

- 250 views per upload: optimize reads.
- 278 Gbit/s cannot come from application servers, so a **CDN** is mandatory, not an improvement. At 95% hit ratio, the origin still delivers 14 Gbit/s.
- 36 PB belongs in object storage. 18 TB of metadata needs partitioning, or an archiving strategy.

This last step is what interviewers want. Numbers without consequences waste time.

## Little's law

**concurrency = arrival rate × time in system**

- 2,000 requests/s × 0.15 s = 300 concurrent requests. A pool of 200 threads is too small.
- The database takes 5 ms per query and you need 2,000 queries/s: 10 connections *busy* on average. Allow perhaps 20 to 30 for peaks, not 500.
- A dependency slows from 50 ms to 2 s: open requests rise **40 times** at constant traffic. That is how one slow service topples its callers.

## Utilization and queues

For a simple queue (M/M/1), response time is `service time / (1 - utilization)`:

| Utilization | Factor |
|---|---|
| 50% | 2 |
| 80% | 5 |
| 90% | 10 |
| 95% | 20 |

Therefore plan for 50 to 70% at peak, and include the loss of one zone. With three zones, each must be able to carry half the load, so in normal operation it runs at no more than two thirds of its limit.

```text
servers = peak QPS / (QPS per server × target utilization) × zones / (zones - 1)
        = 174,000 / (5,000 × 0.6) × 3/2  = 87 servers
```

## Cache size

If 20% of daily photos receive 80% of the views: metadata for 20% of 5B daily *views* is not the right base. Use **distinct** objects. With 200 million different photos seen per day, 20% are 40 million × 500 B = 20 GB. This fits one node by size, so you shard for throughput and availability, not memory.

## Common mistakes

- Mixing bits and bytes. Networks are measured in bits.
- Forgetting replication (×3), indexes (+30 to 100%) and free space (+30%).
- Using averages for provisioning.
- Spurious precision: "57,870.37 QPS".

## Interview questions

??? question "Estimate the storage for a chat service with 1 billion users."
    Assumption: 500 million daily, 40 messages each: 20 billion per day. 100 bytes of text plus 100 bytes of metadata: 4 TB per day, 1.5 PB per year, 4.4 PB with three replicas. Consequence: partitioned wide-column or key-value storage, tiering or deletion after delivery. Media goes separately to object storage and dominates everything.

??? question "How many connections can one server keep open for WebSockets?"
    The limit is memory and file descriptors, not ports, since the server uses one port and connections differ in the client's address. At 10 KB to 50 KB per connection, 500,000 need about 5 to 25 GB. Plan 100,000 to 500,000 per node, and consider the reconnect storm when a node with 500,000 dies.

??? question "Your estimate was wrong by a factor of 5 in production. What protects you?"
    Autoscaling for stateless parts, partition counts with a reserve, load shedding, and a load test that determines the actual limit. Estimates choose the design; measurements choose the size.

## Exercises

1. Estimate peak location updates per second for 5 million drivers with one update every four seconds. What does this mean for the storage choice?
2. A queue receives 10,000 messages/s, consumers process 8,000. How long is the delay after one hour, and how long does catching up take at 15,000 per second?

??? success "Solution to exercise 2"
    Backlog after one hour: 2,000 × 3,600 = 7.2 million. Delay for a new message: 7.2M / 8,000 = 900 s. At 15,000 per second, the net rate is 5,000, so catching up takes 1,440 s = 24 minutes, if arrivals stay constant.

## Summary

Round generously, state assumptions, and finish every number with "so...". Little's law sizes pools and explains cascades. Utilization above 70% is expensive in latency.
