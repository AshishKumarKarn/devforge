---
level: Senior
priority: critical
summary: Handling leader failure, detection, choosing and promoting a new leader, hot and warm standby, and what goes wrong.
objectives:
  - Walk through leader failure handling step by step
  - Explain the dangers of failover, from lost writes to split brain
  - Choose between manual and automatic failover and between hot and warm standbys
prereqs: [hld/00-foundations/07-replication/01-replication-overview.md, hld/00-foundations/01-reliability/03-redundancy-and-failover.md]
related: [hld/00-foundations/08-consensus/01-leader-election-and-split-brain.md, hld/00-foundations/08-consensus/02-raft.md]
refs: [pg-standby, fencing, raft, ddia]
---
# Leader failure and failover

## Follower failure is easy

A follower that crashes or disconnects knows, from its log, the last position it applied. On restart it requests everything since then from the leader and catches up. Nothing else is affected (as long as the leader retains the log, which is why abandoned replication slots fill disks).

## Leader failure is hard

When the leader fails, someone must take its place. This is **failover**:

```mermaid
flowchart LR
    D["1. Detect: leader unresponsive for a timeout"] --> E["2. Elect: choose the most up-to-date follower"]
    E --> F["3. Fence: make sure the old leader cannot write"]
    F --> P["4. Promote: new leader, new epoch or term"]
    P --> R["5. Reconfigure: clients and followers use the new leader"]
    R --> O["6. Old leader rejoins as a follower, discarding unreplicated writes"]
```

### Standby strategies for the leader

| | Warm standby | Hot standby |
|---|---|---|
| State | replicates continuously, does not serve | replicates continuously; ready for immediate promotion; often serves read-only queries |
| Replication | usually asynchronous | often synchronous (or quorum) so that promotion loses nothing |
| Promotion | manual or scripted; minutes | automatic; seconds |
| PostgreSQL terminology | a standby that cannot be connected to until promoted | a standby that accepts read-only queries (`hot_standby = on`) |

See [standby strategies](../01-reliability/03-redundancy-and-failover.md#standby-strategies) for cold, warm, hot and active-active in general.

## What goes wrong

| Problem | How it happens | Mitigation |
|---|---|---|
| **Lost writes** | asynchronous follower promoted before receiving the leader's last writes; when the old leader returns, its extra writes conflict and are usually discarded | synchronous or quorum replication for the candidate; promote the follower with the highest log position |
| **Discarded writes used elsewhere** | IDs from discarded writes were already copied to other systems (DDIA describes a GitHub incident in which an out-of-date MySQL follower was promoted, reused auto-increment primary keys and exposed private data through a Redis cache that still used them) | never reuse identifiers; reconcile external systems; avoid async promotion for such data |
| **Split brain** | the old leader is alive but was unreachable; it still accepts writes after a new leader is chosen | fencing tokens, leases that expire before a new election, STONITH, quorum-based election |
| **Wrong timeout** | too short: failovers on transient slowness (a GC pause, a load spike), which make the load spike worse; too long: long outages | tune per environment; require several missed heartbeats; use quorum decisions |
| **Cascading failover** | the new leader is overwhelmed by catch-up and full traffic and also fails | size standbys like the leader; shed load during failover |
| **Clients still writing to the old leader** | cached DNS, stale connection pools | short DNS TTLs, a proxy or service discovery, epoch checks on writes |

## Who decides

| Approach | How | Risk |
|---|---|---|
| Manual | an operator promotes after paging | slow (minutes to hours), but no false failovers |
| External orchestrator | Patroni, Orchestrator, Pacemaker, cloud managed services; decisions coordinated through etcd, Consul or ZooKeeper | correctness depends on the orchestrator using a consensus store and fencing |
| Built-in consensus | Raft or Paxos inside the database (etcd, CockroachDB, MongoDB's replica set protocol, Kafka KRaft for metadata) | correct by design if the implementation is; needs an odd number of voters |

The decision of "who is leader" is itself a **consensus problem**: all nodes must agree, even with failures and delays. See [leader election and split brain](../08-consensus/01-leader-election-and-split-brain.md).

## Engineering scenario

A team's Redis primary paused for 12 s during a fork for persistence on a memory-starved host. Sentinel's 5-second timeout promoted a replica. The old primary resumed, still believed it was primary, and accepted writes from clients with stale connections for 40 s until Sentinel reconfigured it. Those writes were discarded. Fixes: more memory headroom (no long fork pauses), `min-replicas-to-write` so an isolated primary stops accepting writes, and a client library that follows Sentinel's announcements.

## Common mistakes

- Promoting a lagging asynchronous replica for data that must not be lost.
- No fencing: relying on the old leader "noticing" it was demoted.
- Failover never tested under load.
- Automatic failover with a timeout shorter than common pauses (GC, fork, VM migration).

## Interview questions

??? question "What happens when the leader of a single-leader database fails?"
    Followers or an orchestrator detect the failure by timeout, choose the most up-to-date follower through a consensus decision, fence the old leader, promote the new one with a higher epoch, and redirect clients and followers. **Follow-up:** "What can go wrong?" Lost asynchronous writes, split brain, false failovers on pauses, overload of the new leader.

??? question "How do you prevent split brain during failover?"
    Elect through a majority quorum, give leaders time-bounded leases, attach increasing epoch or fencing tokens that storage rejects if outdated, and physically fence the old leader if needed.

??? question "Warm standby or hot standby?"
    Warm: cheaper and simpler, minutes of recovery and possibly some data loss. Hot: up to date, often synchronous, automatic promotion in seconds, and it can serve reads. Pick by RTO and RPO.

## Exercises

1. Write the failover runbook for a PostgreSQL primary with two standbys: detection, decision, fencing, promotion, redirection, verification.
2. Explain how a monotonically increasing epoch prevents an old leader's writes from being applied.

## Summary

Follower failure is solved by catching up from the log. Leader failure requires detection, election, fencing, promotion and redirection, and risks lost writes, split brain and false failovers. Use quorum-based decisions, fencing, sensible timeouts and regularly rehearsed failovers.
