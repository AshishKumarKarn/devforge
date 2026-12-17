---
level: Senior
priority: critical
objectives:
  - Refresh the whole HLD course in twenty minutes
  - Use the tables as an evening-before checklist
related: [quick-revision/hld/framework.md, quick-revision/hld/cap-consistency.md, quick-revision/hld/famous-designs.md]
refs: [sre-nalsd, cap12, kafka-design]
---
# Course summary sheets

This page condenses the course chapter by chapter. For standalone refreshers with traps and practice questions, use the [Quick Revision Academy](../../quick-revision/index.md).

## Chapter by chapter

| Chapter | Remember |
|---|---|
| 1 Methodology | scope, numbers, API and data, simple design, deep dive, failures, trade-offs |
| 1 Estimation | 1M/day ≈ 12/s; Little's law; plan 50–70% utilisation |
| 2 Scalability | remove coordination; clone, split by function, shard; respect fixed downstream limits |
| 2 Availability | serial multiplies, redundancy helps only independent failures; RPO/RTO pick DR |
| 3 Networking | latency = round trips × distance; reuse connections; terminate TLS near users |
| 3 Protocols | HTTP/2 multiplexes, HTTP/3 removes TCP head-of-line blocking; idempotency keys; SSE vs WebSocket |
| 4 Load balancing | L4 connections, L7 requests; least-requests or two choices; fail open; drain |
| 4 Consistent hashing | ring moves 1/n; virtual nodes; logical partitions with a map |
| 4 Rate limiting | token bucket; atomic script; fail policy; `Retry-After` |
| 5 Caching | cache-aside, delete after commit, TTL with jitter; watch misses/s |
| 5 Failure modes | coalesce, stale-while-revalidate, negative cache, limit DB concurrency |
| 5 Redis | single-threaded, async replication, slots, hash tags, locks are for efficiency |
| 6 Databases | access patterns first; relational default; isolation anomalies |
| 6 Indexes | equality, sort, range; B+ for reads, LSM for writes; read plans with buffers |
| 6 Sharding | key from the most frequent query; logical shards; global IDs |
| 6 DynamoDB | leader per partition, 3 AZ quorum, 1,000 WCU per partition |
| 7 CAP/PACELC | choice only during a partition; latency vs consistency always |
| 7 Consistency | linearizable for money, causal and session for people, R+W>N |
| 7 Consensus | majorities overlap; Raft terms and logs; fencing tokens |
| 7 Clocks | monotonic for durations, logical for causality, UUIDv7/Snowflake IDs |
| 8 Messaging | queues distribute work, logs distribute facts; events are APIs |
| 8 Kafka | partition = order and parallelism; RF 3, min ISR 2, acks all |
| 8 Semantics | at least once + idempotency; dedupe in the same transaction |
| 9 Transactions | 2PC blocks; saga with compensation; pivot last |
| 9 Outbox | one local transaction, relay, idempotent consumer |
| 9 CQRS/ES | separate models in degrees; history when history is the business |
| 10 Microservices | split for teams; bounded contexts; strangler |
| 10 Deployment | canary vs baseline; expand-contract; one retry layer |
| 11 Reliability | timeout, retry budget, breaker, bulkhead, shed, prepared way out |
| 12 Observability | RED/USE, histograms, cardinality, tail sampling |
| 12 SLOs | error budgets; burn-rate alerts; mitigate first |
| 13 Security | code + PKCE; check every object; envelope encryption; rotate secrets |

## Ten numbers

| Number | Meaning |
|---|---|
| 86,400 | seconds per day (≈ 10^5) |
| 43 min | monthly downtime at 99.9% |
| 4.3 min | monthly downtime at 99.99% |
| ~70% | utilisation beyond which queueing delay climbs steeply |
| 62^7 ≈ 3.5 × 10^12 | 7-character base-62 keys |
| 16,384 | Redis Cluster hash slots |
| 1,000 WCU / 3,000 RCU | DynamoDB per-partition limits |
| 14.4 | burn rate for "2% of a 30-day budget in an hour" |
| 1 − 0.99^100 = 63% | requests touched by a 1% tail with fan-out 100 |
| 3, 5 | consensus group sizes tolerating 1 and 2 failures |
