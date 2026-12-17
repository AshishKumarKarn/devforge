---
level: Staff
summary: Basic Paxos's two phases, why it is safe, Multi-Paxos, and a comparison with Raft.
objectives:
  - Walk through Basic Paxos's prepare and accept phases
  - Explain why a chosen value cannot change
  - Compare Paxos and Raft and name systems that use each
prereqs: [hld/00-foundations/08-consensus/01-leader-election-and-split-brain.md]
related: [hld/00-foundations/08-consensus/02-raft.md, hld/14-famous-system-designs/job-scheduler.md]
refs: [paxos-simple, lamport, spanner, raft, sre-cron]
---
# Paxos

## Context

Leslie Lamport described Paxos in "The Part-Time Parliament" (written in 1989, published 1998) and restated it plainly in "Paxos Made Simple" (2001). It was the first widely used consensus algorithm with a proof of safety under crashes and arbitrary message delays. Google's Chubby lock service and Spanner, and Cassandra's lightweight transactions, use Paxos variants.

## Roles

- **Proposers** propose values.
- **Acceptors** vote; a value is **chosen** when a majority of acceptors accept the same proposal.
- **Learners** find out which value was chosen.

One process usually plays all three roles.

## Basic Paxos: deciding one value

Each proposal has a unique, increasing **proposal number** n (for example a counter combined with the server ID).

```mermaid
sequenceDiagram
    participant P as Proposer
    participant A1 as Acceptor 1
    participant A2 as Acceptor 2
    participant A3 as Acceptor 3
    Note over P: Phase 1, prepare
    P->>A1: Prepare(n = 5)
    P->>A2: Prepare(n = 5)
    A1-->>P: Promise(5), accepted nothing
    A2-->>P: Promise(5), accepted (n 3, value X)
    Note over P: majority promised and one reported X, so propose X
    Note over P: Phase 2, accept
    P->>A1: Accept(5, X)
    P->>A2: Accept(5, X)
    P->>A3: Accept(5, X)
    A1-->>P: Accepted(5, X)
    A2-->>P: Accepted(5, X)
    Note over P,A3: X is chosen (majority accepted proposal 5)
```

**Phase 1 (prepare / promise)**

- The proposer picks n and sends `Prepare(n)` to the acceptors.
- An acceptor that has not already promised a higher number **promises** never again to accept a proposal numbered below n, and replies with the highest-numbered proposal it has already **accepted**, if any.

**Phase 2 (accept / accepted)**

- If a majority promised, the proposer sends `Accept(n, v)`, where **v is the value of the highest-numbered proposal reported** by those acceptors, or its own value if none was reported.
- An acceptor accepts unless it has since promised a higher number.
- When a majority has accepted the same proposal, the value is **chosen**.

## Why it is safe

The key rule is in phase 2: a proposer must adopt the highest-numbered value already accepted by any acceptor in its promise majority. If a value v was chosen with number m, a majority accepted it. Any later proposal n > m gathers promises from a majority, which overlaps that majority, so at least one acceptor reports v (or a later proposal that itself carried v). The new proposal therefore proposes v again. **Once chosen, the value never changes.**

**Liveness is not guaranteed**: two proposers can keep pre-empting each other with ever-higher numbers (duelling proposers). Practical systems elect a distinguished proposer (a leader) with timeouts.

## Multi-Paxos

Real systems need a **sequence** of values (a log), not one. Multi-Paxos runs one Paxos instance per log slot, and optimises: a stable leader runs phase 1 **once** for all future slots, then each new value needs only phase 2, a single round trip to a majority. This is structurally close to Raft.

## Paxos versus Raft

| | Paxos (Multi-Paxos) | Raft |
|---|---|---|
| Design goal | minimal, proven core | understandability, complete specification |
| Leader | optimisation (distinguished proposer) | required, central to the design |
| Log | slots can be decided out of order; holes are possible | strictly sequential; no holes |
| Leader election | not specified in the basic algorithm | specified: randomized timeouts, up-to-date check |
| New leader catch-up | must run phase 1 for uncertain slots | the elected leader's log is already complete |
| Membership changes, snapshots | left to implementers | specified |
| Notable users | Chubby, Spanner, Cassandra LWT, Megastore | etcd, Consul, CockroachDB, TiKV, Kafka KRaft |

Under the hood they are close relatives: both use majorities, increasing numbers (ballots or terms) and a two-phase pattern. The difference is mostly in how much is specified. Google's experience implementing Paxos for Chubby ("Paxos Made Live", 2007) is a well-known account of how much engineering lies between the algorithm and a production system.

**ZAB** (ZooKeeper Atomic Broadcast) is a third member of the family, designed for primary-backup ordering in ZooKeeper.

## Common mistakes

- Thinking Paxos needs all acceptors: a majority suffices.
- Letting a proposer choose its own value when an acceptor reported an accepted one.
- Forgetting that acceptors must persist promises and acceptances to disk before replying.

## Interview questions

??? question "Explain Basic Paxos."
    Phase 1: a proposer sends Prepare(n); acceptors promise to ignore lower numbers and report any value they accepted. Phase 2: with a majority of promises, the proposer sends Accept(n, v) using the highest-numbered reported value, or its own; acceptors accept unless they promised higher. A majority of acceptances chooses the value. **Follow-up:** "Why can a chosen value not change?" Every later proposal's promise majority overlaps the accepting majority and must re-propose that value.

??? question "Raft or Paxos?"
    Equivalent in fault tolerance and performance in the normal case. Raft is fully specified and easier to implement correctly; Multi-Paxos allows more flexibility (out-of-order slots, variants such as EPaxos). Use a proven library either way.

## Exercises

1. Two proposers with numbers 5 and 6 interleave their prepare and accept messages. Show a sequence in which neither succeeds, and how a leader fixes it.
2. Show why an acceptor must persist its promise before replying.

## Summary

Paxos chooses a value in two phases with increasing proposal numbers; majorities overlap, so once chosen a value stays chosen. Multi-Paxos with a stable leader commits each value in one round trip. Raft is a more fully specified relative with a strictly sequential log.
