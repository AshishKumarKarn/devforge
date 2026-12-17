---
level: Senior
priority: critical
objectives:
  - State CAP and PACELC precisely
  - Order consistency models and explain quorums and consensus
related: [hld/07-distributed-systems/index.md, hld/07-distributed-systems/consistency-models.md, hld/07-distributed-systems/consensus.md, hld/07-distributed-systems/clocks.md]
refs: [cap12, pacelc, raft, fencing, jepsen]
---
# CAP and consistency in ten minutes

## CAP precisely

During a network **partition**, a replicated system must choose: **consistency** (linearizability: refuse or wait) or **availability** (every live node answers, possibly stale). Without a partition, there is no forced choice. "CA" is not a distributed option.

**PACELC**: if Partition, A or C; Else, Latency or Consistency. The else-branch is what you pay every day.

## Models, strongest first

| Model | Guarantee |
|---|---|
| Strict serializable | transactions in real-time order |
| Linearizable | single object behaves like one copy, real time |
| Serializable | transactions equivalent to some serial order |
| Sequential | one global order, not necessarily real time |
| Causal | causes before effects |
| Read-your-writes, monotonic reads | per session |
| Eventual | converges eventually |

Pick per operation: linearizable for money, uniqueness, locks; causal/session for social features; eventual for counters and analytics.

## Quorums

N replicas, W write acks, R read replies. **R + W > N** ⇒ overlap ⇒ read sees the latest acknowledged write — but sloppy quorums, partial writes and clock-based conflict resolution break linearizability.

## Consensus

- Majority quorums overlap, so decisions are unique. 3 nodes tolerate 1 failure, 5 tolerate 2.
- Raft: terms, randomized election timeouts, one vote per term, leader with the most up-to-date log, commit on majority.
- Use etcd/ZooKeeper, don't write your own.
- Locks with expiry don't guarantee exclusivity (GC pauses): protect resources with **fencing tokens**.

## Time

- Wall clocks drift and jump: never order cross-machine events by timestamps alone.
- Monotonic clock for durations; Lamport clocks for causal order; vector clocks to detect concurrency; HLC/TrueTime for bounded real time.

## Rapid-fire questions

??? question "Is Kafka CP or AP?"
    Depends on configuration: `acks=all` with `min.insync.replicas=2` and no unclean election favours consistency; enabling unclean election favours availability.

??? question "Why odd cluster sizes?"
    Four tolerates no more failures than three and can split 2:2.

??? question "Linearizable vs serializable?"
    Recency of single objects vs isolation of multi-object transactions. Different properties; strict serializability is both.
