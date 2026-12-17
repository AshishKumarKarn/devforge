---
level: Staff
objectives:
  - Practise concept questions with model answers
  - Run three timed mock interviews end to end
related: [hld/15-interview-preparation/index.md, hld/14-famous-system-designs/index.md]
refs: [sre-nalsd, aws-cell, tail]
---
# Question bank and mock interviews

## Concept questions

??? question "How would you make a service 10 times faster without changing its code?"
    Ask what "faster" means. For latency: cache at the edge or in front, move closer to users, reuse connections, remove sequential calls by aggregating. For throughput: more instances if stateless, bigger database, read replicas. Then point out that the code probably has the largest gains once profiled.

??? question "What is the difference between a queue and a log?"
    A queue deletes messages after a consumer acknowledges and distributes them among competing consumers. A log keeps them for a retention period; each consumer group tracks its own offset and can replay; order is per partition.

??? question "When is eventual consistency unacceptable?"
    When acting on stale data causes harm that cannot be compensated cheaply: double-spending money, selling the last seat twice, granting revoked access. Elsewhere it is usually fine if bounded and visible in the UI.

??? question "How do you migrate a database with zero downtime?"
    Dual-write or CDC into the new store, backfill, verify by comparison, shadow reads, switch reads gradually, switch writes, keep the old one as fallback for a while, then remove. Every step reversible.

??? question "Your system must handle 10 times the traffic next month. What do you do?"
    Load test to find the first bottleneck at 2, 5 and 10 times. Fix in order of cost. Add shedding and limits so that the excess degrades gracefully. Prepare runbooks and capacity. Talk to the business about what can be degraded.

??? question "How do you decide between building and buying?"
    Core differentiator and unusual requirements: build. Commodity with mature offerings: buy. Consider operational cost, lock-in, team skills, time to market, and the exit plan.

??? question "Explain tail latency amplification."
    If a request fans out to many servers, the slowest determines the response. With 100 servers each slow 1% of the time, 63% of requests are slow. Remedies: hedging, partial results, reducing fan-out, tightening each server's tail.

??? question "What makes a good partition key?"
    High cardinality, even load, present in most queries, and keeps together what must change together.

??? question "How would you design for a regional outage?"
    Decide RTO and RPO per data class. Stateless tiers active in several regions. Data replicated asynchronously with a clear owner per record, or synchronously where RPO 0 is required. Practise failover. Make sure surviving regions have capacity.

??? question "What would you monitor first in a new system?"
    SLIs for the critical user journeys (success and latency), saturation of the obvious limits (pools, queues, database), and change events. Then alerts on burn rate.

## Mock interview 1: design a distributed cache (45 minutes)

**Prompt**: "Design a caching layer like Memcached or Redis for our company's services."

| Minute | Expected content |
|---|---|
| 0–6 | clarify: key-value only? size? latency? persistence? 2 TB, 1M ops/s, p99 1 ms, loss acceptable |
| 6–10 | estimates: 2 TB / 64 GB per node with headroom → ~50 nodes; 1M ops/s / 100k per node → 10, so memory decides |
| 10–17 | API: get, set with TTL, delete, multi-get; eviction LRU or LFU |
| 17–27 | design: consistent hashing or slots, client library with the map, replicas for hot keys and availability |
| 27–40 | deep dive: hot keys, resharding without mass misses, failure of a node, stampede protection |
| 40–45 | trade-offs and improvements |

Strong candidates mention: client-side hashing to avoid an extra hop, the cost of a cold node, and that availability of the cache becomes availability of the database.

## Mock interview 2: design a metrics monitoring system (45 minutes)

**Prompt**: "Design a system like Prometheus plus Grafana for 10,000 hosts."

Key points: pull vs push, time-series storage with compression (delta of delta, XOR for floats), label cardinality as the main scaling risk, downsampling for long retention, alert evaluation separated from queries, meta-monitoring ("who monitors the monitor?").

## Mock interview 3: design a collaborative document editor (60 minutes)

**Prompt**: "Design Google Docs editing for up to 50 simultaneous editors."

Key points: one owner server per document, operational transformation or CRDTs, operation log plus snapshots, presence and cursors as ephemeral data, offline edits and conflict resolution, permissions, version history, and what happens when the owner server dies.

## Self-review template

After each mock, write: three decisions you made and why; the moment you were least sure; one thing you would cover earlier next time. Score yourself with the [rubric](index.md#a-rubric-for-practice).
