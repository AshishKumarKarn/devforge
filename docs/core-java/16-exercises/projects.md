---
level: Staff
objectives:
  - Build three small systems that force contact with JVM, GC and concurrency
  - Produce evidence (logs, profiles, benchmarks) that can be shown in an interview
prereqs: [core-java/16-exercises/index.md]
related: [core-java/11-jvm/troubleshooting.md, core-java/12-garbage-collection/tuning.md, hld/01-system-design-fundamentals/index.md]
refs: [jmh, jcstress, jcmd, vt-guide]
---
# Mini projects

Each project takes a weekend. The result should be a repository with a short design note, measurements and a paragraph "what I would do differently". That paragraph is worth a lot in interviews.

## Project 1: an HTTP load generator with virtual threads

**Goal.** Send N concurrent requests and report throughput and latency percentiles.

```mermaid
flowchart LR
    CLI["config"] --> S["open-model scheduler: constant arrival rate"]
    S --> V["virtual thread per request"]
    V --> H["HttpClient with time-outs"]
    V --> R["latency histogram"]
    R --> O["p50, p95, p99, p99.9, errors"]
```

**Requirements**

1. *Open* model: requests start by schedule even if earlier ones have not returned. Compare with a *closed* model and explain coordinated omission.
2. Limit for open requests with `Semaphore`.
3. Histogram with fixed memory, no list of all samples.
4. Clean shutdown on Ctrl+C with partial results.

**Evidence**: the same test with a 200-thread pool and with virtual threads, plus a JFR recording of both.

## Project 2: an embedded key-value store

**Goal.** `put`, `get`, `delete` that survive a crash.

**Steps**

1. Append-only log with checksum per record. Recover by replay, and cut off a torn last record.
2. In-memory index from key to file offset.
3. Compaction while reads continue.
4. Choice of durability: fsync per write, per batch or by the OS. Measure the difference.

**What you learn**: `FileChannel`, memory mapping, page cache, crash consistency, and why databases have [write-ahead logs](../../hld/06-databases/storage-indexing.md).

**Evidence**: a test that kills the process at random points 1,000 times and verifies that no acknowledged write was lost.

## Project 3: GC laboratory

**Goal.** A program with controllable allocation rate, live set, object size and lifetime distribution.

**Experiments**

| Change | Question |
|---|---|
| Live set 25%, 50%, 75% of heap | When does G1 begin to mark continuously? |
| Arrays just below and above half a region | What do humongous allocations cost? |
| G1, Parallel and ZGC at equal load | Total CPU, maximum pause, throughput? |
| ZGC with decreasing headroom | At which point do allocation stalls begin? |
| Compact headers on and off (JDK 25 or later) | How much does the live set shrink? |

**Evidence**: a table and three charts with an explanation that fits on one page.

## Interview-style assignment

> *Design and implement a thread-safe in-memory cache library with maximum size, TTL per entry, and single loading per key. Four hours.*

Reviewers look at, in this order: a correct concurrency argument, tests with an injected clock, an API that cannot be misused, documented trade-offs (lazy expiry or a timer?), and only then features. A `README` that names what is missing is valued more than a half-finished feature.

## Summary

Reading creates familiarity, building creates understanding. One of these projects, with honest measurements, supplies stories for half of the questions in chapter 14.
