---
level: Senior
summary: The MapReduce model, sort-merge and map-side joins, skew, dataflow engines like Spark and Flink, and fault tolerance by recomputation.
objectives:
  - Explain map, shuffle and reduce and how they parallelise across machines
  - Compare reduce-side and map-side joins and handle skewed keys
  - Explain how dataflow engines improve on MapReduce and recover from failures
related: [hld/00-foundations/14-batch-and-stream-processing/02-stream-processing.md, hld/00-foundations/06-storage-engines/07-column-oriented-storage.md]
refs: [ddia, mapreduce, spark-rdd, flink]
---
# Batch processing

## The model

A batch job reads a **bounded** input (yesterday's logs, a database snapshot), runs for minutes to hours, and writes an output. Its key properties: inputs are **immutable**, outputs are written once, and a failed job can simply be **re-run**. Its measure is throughput, not latency.

MapReduce (Google, 2004; Hadoop) is the clearest example of the model, even though newer engines have replaced it.

```mermaid
flowchart LR
    I1["input block 1"] --> M1["map"]
    I2["input block 2"] --> M2["map"]
    I3["input block 3"] --> M3["map"]
    M1 & M2 & M3 -->|"shuffle: partition by key, sort"| R1["reduce: keys a..m"]
    M1 & M2 & M3 --> R2["reduce: keys n..z"]
    R1 --> O1["output part 1"]
    R2 --> O2["output part 2"]
```

1. **Map**: called once per input record; emits key-value pairs. Stateless.
2. **Shuffle**: every mapper partitions its output by key (hash of key → reducer) and sorts it; each reducer fetches its partition from all mappers and merge-sorts it.
3. **Reduce**: called once per key with all its values; emits output.

The scheduler runs mappers **near the data** (on a machine holding a replica of the input block) to save network bandwidth. If a task fails, it is retried and its partial output discarded: safe because the input is immutable and tasks have no side effects.

## Joins in batch

Batch jobs join entire datasets (all activity events with all user profiles), not single records.

| Join | How | Requires |
|---|---|---|
| **Sort-merge (reduce-side)** | mappers emit the join key from both inputs; the shuffle brings matching records to the same reducer; a secondary sort puts the user record first | nothing |
| **Broadcast hash (map-side)** | the small input is loaded into a hash table in every mapper of the large input | one input fits in memory |
| **Partitioned hash (map-side)** | both inputs are partitioned the same way; each partition joins independently | same partitioning |
| **Merge (map-side)** | both inputs partitioned and sorted the same way; merge like a reducer | same partitioning and sort |

**Skew**: a key with huge numbers of records (a celebrity's activity) sends all of them to one reducer, and the whole job waits for that straggler. Fixes: detect hot keys by sampling and spread their records over several reducers while replicating the other side's matching records to each (Pig's skewed join), or aggregate in two stages.

## Dataflow engines

MapReduce writes every intermediate result to the distributed file system, replicated, before the next job can start. **Dataflow engines** (Spark, Flink, Tez) treat a whole workflow as one job:

- operators connected flexibly (repartition and sort only where needed, broadcast, pipelined);
- intermediate data kept in memory or on local disk, not replicated;
- operators start as soon as their input is ready;
- **fault tolerance by recomputation**: Spark records the lineage of each dataset (RDDs) and recomputes lost partitions from their inputs; Flink checkpoints operator state. This requires **deterministic** operators: avoid unseeded randomness, wall-clock time and unordered iteration.

Higher-level declarative APIs (Spark SQL, DataFrames, Flink Table API) let a cost-based optimiser choose join strategies and use columnar, vectorised execution, so batch engines and analytic databases have converged.

## Outputs of batch jobs

Batch jobs typically produce **derived data**: search indexes, recommendation tables, ML features, aggregates. Good practice:

- Write output as **new immutable files** or a new database version, then switch readers atomically, rather than writing row by row into a live production database (which can overload it and leaves partial results on failure).
- Keep inputs, so that a buggy job can be fixed and re-run ("human fault tolerance").

## Engineering scenario

A nightly Spark job computing per-merchant revenue ran for 40 minutes, except on sale days, when it took 5 hours: one marketplace merchant had 30% of all orders, and a single task processed them all. Salting that merchant's key across 50 partitions for the first aggregation stage, followed by a second stage combining the 50 partial sums, brought sale-day runs back under an hour.

## Common mistakes

- Writing batch output directly into a live OLTP database row by row.
- Non-deterministic logic in jobs that rely on recomputation.
- Ignoring skew until a job misses its deadline.

## Interview questions

??? question "Explain MapReduce."
    Map emits key-value pairs from each record; the shuffle partitions by key and sorts; reduce processes all values per key. Tasks run near their data and are retried on failure, which is safe because inputs are immutable. **Follow-up:** "Why did Spark replace it?" It avoids materialising every intermediate step to replicated storage, pipelines operators, keeps data in memory and recovers by recomputing lineage.

??? question "How do you join a 5 TB event dataset with a 2 GB user table?"
    Broadcast hash join: ship the user table to every task as a hash table and stream the events past it. No shuffle of the large side.

## Exercises

1. Write the map and reduce functions that compute the top 10 URLs per day from access logs.
2. Explain why a job that uses `System.currentTimeMillis()` in a transformation can produce different results after a failure.

## Summary

Batch jobs transform immutable bounded inputs into derived outputs, parallelised by partitioning and recovered by re-running tasks. Joins bring matching keys together by sort-merge or avoid the shuffle with map-side joins; skew needs special handling. Dataflow engines pipeline whole workflows in memory and recover by recomputation.
