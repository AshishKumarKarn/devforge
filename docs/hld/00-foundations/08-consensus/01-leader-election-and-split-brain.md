---
level: Staff
priority: critical
summary: Why leader election needs consensus, quorums, terms and epochs, split brain, leases and fencing tokens.
objectives:
  - Explain why electing a leader is a consensus problem and why majorities are used
  - Explain terms or epochs and how they prevent stale leaders from doing harm
  - Prevent split brain with quorums, leases and fencing tokens
prereqs: [hld/00-foundations/07-replication/04-leader-failover.md]
related: [hld/00-foundations/08-consensus/02-raft.md, hld/07-distributed-systems/consensus.md]
refs: [raft, fencing, smr, ddia]
---
# Leader election, terms and split brain

## Why consensus

A replicated system often needs exactly one node to act as leader: to order writes, to hold a lock, to schedule jobs. When the leader fails, the others must **agree** on a replacement. "Agree" has precise requirements:

| Property | Meaning |
|---|---|
| **Agreement** | no two nodes decide differently (no two leaders for the same term) |
| **Validity** | the decided value was proposed by some node |
| **Integrity** | a node decides at most once (per instance) |
| **Termination** | every non-crashed node eventually decides |

**FLP impossibility** (Fischer, Lynch and Paterson, 1985): in a fully asynchronous system, where messages can be delayed without bound, no deterministic algorithm can guarantee termination if even one node may crash. Practical algorithms such as Raft and Paxos therefore **always** guarantee safety (agreement) and guarantee progress only when the network behaves reasonably (timeouts work). That is the right trade: a stalled election is an outage; two leaders is corruption.

## Quorums: why a majority

A decision is made when a **majority** (more than half) of the nodes agree. Any two majorities of the same set overlap in at least one node, so two conflicting decisions can never both get a majority: the overlapping node votes for only one.

| Cluster size | Majority | Failures tolerated |
|---|---|---|
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |
| 7 | 4 | 3 |

Use **odd** sizes: 4 nodes tolerate no more failures than 3. Five nodes is the common choice for critical control planes (two failures, or one during maintenance plus one unplanned). Place voters in at least three failure domains, or losing one zone can take out the majority.

## Terms and epochs

Each election starts a new **term** (Raft), **epoch** (ZooKeeper's ZAB) or **ballot number** (Paxos): a monotonically increasing number. Each term has at most one leader. Every message carries its term, and:

- a node that sees a higher term immediately updates its own and steps down if it was leader;
- a node rejects messages with a lower term.

Terms act as a **logical clock** for leadership: they let everyone recognise a stale leader's messages after the fact.

## Split brain

**Split brain** is two nodes acting as leader at the same time, both accepting writes, so the data diverges. It happens when:

- the old leader is alive but cut off, or paused (GC, VM migration, a disk stall) beyond the failure timeout, while the rest elect a new leader;
- the election does not use a quorum (for example two nodes that each decide alone when they lose contact);
- leadership is based on something that is not fenced, such as a lock in a store that expired while the holder was paused.

```mermaid
sequenceDiagram
    participant A as Old leader (paused)
    participant Q as Majority
    participant S as Storage
    Note over A: GC pause 30 s
    Q->>Q: elect B, term 8
    Q->>S: write with token 8
    Note over A: resumes, still thinks it leads (term 7)
    A->>S: write with token 7
    S-->>A: rejected, token 7 < 8
```

### Defences

1. **Majority quorum** for elections: a minority partition can never elect a leader.
2. **Leader leases**: the leader may act only while its lease is valid; a new leader is elected only after the old lease must have expired (depends on bounded clock drift).
3. **Fencing tokens**: every grant of leadership or a lock comes with an increasing number (the term). The **resource** (database, storage) remembers the highest token it has seen and rejects lower ones. This works even if the old leader has no idea it was replaced.
4. **STONITH** ("shoot the other node in the head"): physically power off or isolate the old leader before promoting the new one; common in classic HA clusters.
5. **Self-fencing**: a leader that cannot reach a majority steps down on its own (Raft leaders stop committing because they cannot get acknowledgements; Redis `min-replicas-to-write` stops accepting writes).

## Ways to elect a leader

| Approach | How | Notes |
|---|---|---|
| Built-in consensus (Raft, ZAB, Multi-Paxos) | nodes vote; majority wins | the standard for databases and control planes |
| Lease in a consensus store | candidates race to create a key with a TTL in etcd, ZooKeeper or Consul; the winner renews it | common for application-level leaders (schedulers, controllers); Kubernetes uses Lease objects |
| Bully algorithm | the highest ID that is alive becomes leader | textbook only; unsafe under partitions |
| Database lock | a row lock or advisory lock in a shared database | acceptable if the database is the only resource written to (the lock is implicitly fenced) |

## Engineering scenario

A batch scheduler ran on two instances and used a Redis key with a 30 s TTL as a leader lock. During a 45 s stop-the-world pause, the key expired and the second instance took over. The first resumed and, believing it was still leader, started the same billing run: customers were charged twice. The fix: leadership through etcd leases with a revision number as a fencing token, which the billing database checks on every write (`WHERE fencing_token < :token` on a control row).

## Common mistakes

- Even-sized clusters, or all voters in one zone.
- A lock with a TTL used as mutual exclusion without fencing.
- Election timeouts shorter than normal pauses.
- Assuming "the old leader will notice": a paused process notices nothing.

## Interview questions

??? question "What is split brain, and how do you prevent it?"
    Two nodes both act as leader and accept conflicting writes. Prevent it by electing with a majority, using terms or epochs, leases that expire before a successor is chosen, and fencing tokens checked by the resource being written. **Follow-up:** "Why is a TTL lock not enough?" A paused holder may resume after expiry and still act; only a token checked by the resource stops it.

??? question "Why do consensus clusters have an odd number of nodes?"
    A majority of 2f + 1 nodes tolerates f failures; adding one node to make it even raises the majority size without tolerating more failures.

??? question "What is a term or epoch?"
    A monotonically increasing number per election. At most one leader per term; messages carry the term; lower-term messages are rejected and nodes adopt higher terms. It makes stale leaders detectable and doubles as a fencing token.

## Exercises

1. Draw a 5-node cluster across 3 zones. Which zone failures can it survive?
2. Design leader election for a cron service in Kubernetes, including fencing for the jobs it starts.

## Summary

Leader election is consensus: agree on one leader despite failures, guaranteeing safety always and progress when the network cooperates. Majorities overlap, so two leaders cannot both be elected; terms identify stale leaders; leases and fencing tokens stop a paused old leader from doing damage.
