---
level: Staff
priority: critical
summary: Unreliable networks, timeouts, process pauses, truth by majority, Byzantine faults, and the system models used to reason about correctness.
objectives:
  - Explain why a missing response is ambiguous and why timeouts have no correct value
  - Explain process pauses and why a node cannot trust its own view of time and leadership
  - Use system models, safety and liveness to state what an algorithm guarantees
related: [hld/00-foundations/08-consensus/01-leader-election-and-split-brain.md, hld/00-foundations/09-time-and-ordering/01-physical-clocks.md, hld/00-foundations/05-distributed-fundamentals/03-gossip-protocol.md]
refs: [ddia, fencing, phi-accrual, jepsen]
---
# Partial failures and system models

## Partial failure

On one computer, things usually work or fail completely. In a distributed system, **some parts fail while others work**, and the failures are **non-deterministic**: the same operation may succeed, fail or hang. You may not even know whether something failed. This is the defining difficulty of distributed systems.

## Unreliable networks

Nodes in a shared-nothing system talk over an **asynchronous packet network**: a message may be lost, delayed, duplicated or reordered, with no bound on delay. When you send a request and get no response, any of these could be true:

```mermaid
flowchart LR
    C["client sent request, no response"] --> Q{"what happened?"}
    Q --> A["request lost"]
    Q --> B["request queued, will arrive later"]
    Q --> D["remote node crashed"]
    Q --> E["remote node paused (GC), will resume"]
    Q --> F["processed, but the response was lost"]
    Q --> G["processed, response delayed"]
```

**They look the same.** The only general tool is a **timeout**, and after a timeout you still do not know whether the request was executed.

Network faults are not rare. The first edition of *Designing Data-Intensive Applications* cites a study of a medium-sized data centre that found about 12 network faults per month, half disconnecting a single machine and half a whole rack. Human misconfiguration is a major cause, so redundant hardware does not remove them.

### Choosing timeouts

- Too long: users wait, and a dead node is not replaced.
- Too short: a slow but alive node is declared dead; its work is redone (twice, if it was actually running), load moves to other nodes, which may then also slow down: a [cascading failure](../01-reliability/04-cascading-failures.md).

Delays are unbounded because of **queueing**: in switches, in the receiving OS when CPUs are busy, in the hypervisor of a VM, in TCP's retransmission and flow control. There is no "correct" timeout; choose it from measured round-trip distributions, or adapt it automatically, as the [phi accrual detector](03-gossip-protocol.md#membership-and-failure-detection) does.

## Process pauses

A running thread can be **paused at any point for an arbitrary time** and continue without noticing:

| Cause | Typical pause |
|---|---|
| stop-the-world garbage collection | ms to seconds, occasionally minutes |
| VM suspended or live-migrated | seconds |
| OS context switch, hypervisor steal time | ms |
| synchronous disk I/O, paging and swapping | ms to seconds |
| `SIGSTOP`, a laptop lid closed | unbounded |

The classic bug, which DDIA illustrates with a real HBase issue:

```mermaid
sequenceDiagram
    participant N as Node 1
    participant L as Lock service
    participant S as Storage
    N->>L: acquire lease, valid 10 s
    N->>N: check lease valid, yes
    Note over N: GC pause 15 s
    L->>L: lease expired, give it to node 2
    N->>S: write, thinking it still holds the lease
    Note over S: corrupted, two writers
```

Checking the lease and then acting is not atomic with respect to time. The fix is a [fencing token](../08-consensus/01-leader-election-and-split-brain.md#defences) checked by the storage itself.

## Truth is defined by the majority

A node cannot trust its own judgement: it might be the one that is cut off or paused. So decisions such as "node 3 is dead" or "node 1 is the leader" are made by a **quorum**, usually a majority. A node that believes it is the leader must step down if the majority says otherwise. This is the foundation of [consensus](../08-consensus/index.md).

## Byzantine faults

A **Byzantine** fault is a node that sends **arbitrary or deliberately false** messages. Byzantine fault-tolerant protocols exist but need more than two thirds of nodes to be honest and are expensive. They matter in aerospace (radiation-corrupted memory) and in systems without a trusted operator (blockchains). In a company's own data centre, nodes are assumed to be **unreliable but honest**; protection against weak forms of lying comes from checksums, input validation and multiple time sources.

## System models

To prove an algorithm correct, we state the faults it tolerates:

| Dimension | Models | Realistic choice |
|---|---|---|
| **Timing** | synchronous (bounded delays), **partially synchronous** (usually bounded, sometimes not), asynchronous (no timing assumptions) | partially synchronous |
| **Node failures** | crash-stop, **crash-recovery** (memory lost, stable storage kept), Byzantine | crash-recovery |

Raft and Paxos are designed for **partially synchronous, crash-recovery** systems.

### Safety and liveness

| Property | Meaning | Example | Must hold |
|---|---|---|---|
| **Safety** | nothing bad ever happens | never two leaders in one term; fencing tokens strictly increase | always, even if everything fails |
| **Liveness** | something good eventually happens | a request eventually gets a response; replicas eventually converge | may depend on conditions ("if a majority is up and the network eventually recovers") |

A safety violation happens at a specific moment and cannot be undone. A liveness property can fail for a while and recover. Good distributed algorithms never compromise safety to gain liveness.

**Models are maps, not territory**: real disks lose data that the crash-recovery model says is stable, and "impossible" states happen. Testing with fault injection (Jepsen-style) complements proofs.

## Engineering scenario

A payment service called a bank API with a 3-second timeout and retried on timeout. During a slow period at the bank, about 2% of payments were charged twice: the first request had been processed, but the response arrived after the timeout. The team added an idempotency key to every request (the bank supported it), treated timeouts as "unknown" with a status query before retrying, and raised the timeout to the bank's measured p99.9 plus margin.

## Common mistakes

- Treating a timeout as proof that the operation did not happen.
- Leases or locks checked by the holder instead of fenced by the resource.
- Timeouts copied from defaults rather than from measured latency.
- Assuming a node knows when it has been paused.

## Interview questions

??? question "You sent a request and got no response. What do you know?"
    Nothing certain: the request or response may be lost or delayed, the server may have crashed or paused, or it may have processed the request. Retry only idempotent operations or with an idempotency key, and design for "unknown" outcomes. **Follow-up:** "How do you pick the timeout?" From the measured latency distribution, possibly adaptively; there is no correct universal value.

??? question "Why can a node not trust that it is still the leader?"
    It may have been paused or partitioned while the others elected a new leader. Leadership is defined by the majority; actions must be fenced with tokens the resources check.

??? question "What are safety and liveness?"
    Safety: nothing bad happens, must always hold (no two leaders). Liveness: something good eventually happens, may depend on conditions (eventual response, eventual convergence).

## Exercises

1. Write down the system model (timing, failures) of a service you own. Which guarantees break if a node pauses for 30 s?
2. Find a place in your code that checks a lock or lease and then writes. How would a fencing token change it?

## Summary

Distributed systems fail partially and ambiguously: lost and delayed messages are indistinguishable, timeouts have no correct value, and processes can pause at any time. Nodes cannot trust their own view, so a majority decides and resources check fencing tokens. Reason with explicit system models; never trade safety for liveness.
