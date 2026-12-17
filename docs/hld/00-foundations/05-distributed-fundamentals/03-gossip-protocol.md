---
level: Senior
priority: critical
summary: Epidemic dissemination, push, pull and push-pull gossip, membership and failure detection with SWIM and phi accrual, with a simulation.
objectives:
  - Explain how gossip spreads information in O(log n) rounds without a central coordinator
  - Compare push, pull and push-pull gossip and anti-entropy versus rumour mongering
  - Explain gossip-based membership and failure detection, including SWIM and the phi accrual detector
related: [hld/00-foundations/07-replication/05-leaderless-quorums-and-partial-writes.md, hld/00-foundations/06-storage-engines/03-merkle-trees.md, hld/00-foundations/05-distributed-fundamentals/02-consistent-and-rendezvous-hashing.md]
refs: [swim, phi-accrual, cassandra-gossip, dynamo, ddia]
---
# Gossip protocols

## The idea

How do 1,000 nodes learn that node 417 has joined, or that node 92 looks dead, without a central server? **Gossip** (also called epidemic protocols, after the 1987 Xerox PARC work by Demers and others on replicated databases) copies how rumours and infections spread:

- periodically (for example every second), each node picks **a few random peers**;
- it exchanges what it knows with them;
- they do the same in their next round.

Each round roughly doubles the number of informed nodes, so information reaches everyone in **O(log n) rounds**, with each node doing a constant amount of work per round. There is no coordinator to fail and no single bottleneck.

```mermaid
flowchart LR
    subgraph r1["Round 1"]
        A1(("A: knows"))
    end
    subgraph r2["Round 2"]
        A2(("A")) --> B2(("B"))
    end
    subgraph r3["Round 3"]
        A3(("A")) --> C3(("C"))
        B3(("B")) --> D3(("D"))
    end
    r1 --> r2 --> r3
```

## Variants

| Style | Exchange | Behaviour |
|---|---|---|
| **Push** | an informed node sends to random peers | fast at first; slow at the end, because pushes mostly hit nodes that already know |
| **Pull** | every node asks a random peer for news | slow at first; fast at the end, because uninformed nodes actively ask |
| **Push-pull** | both send what they have and take what they lack | fastest overall; common in practice |

| Purpose | Name | Description |
|---|---|---|
| Spread a new update quickly | **rumour mongering** | gossip a "hot" item until it seems that most peers already have it, then stop |
| Repair any difference | **anti-entropy** | periodically compare full state (or [Merkle tree](../06-storage-engines/03-merkle-trees.md) summaries) with a random peer and reconcile |

To merge states correctly, every piece of gossiped information carries a **version** (a counter or a generation plus version), and a node keeps only the newest version it has seen, so delivery order and duplicates do not matter.

## A simulation

The program spreads one update through 10,000 nodes. In each round every node contacts one random peer. It compares push and push-pull.

```java title="GossipSimulation.java"
import java.util.*;

public class GossipSimulation {
    static int rounds(int n, boolean pushPull, long seed, List<Integer> progress) {
        Random random = new Random(seed);
        boolean[] informed = new boolean[n];
        informed[0] = true;
        int count = 1, round = 0;
        while (count < n) {
            round++;
            boolean[] next = informed.clone();
            for (int node = 0; node < n; node++) {
                int peer = random.nextInt(n - 1);
                if (peer >= node) peer++;                          // any node except itself
                if (informed[node]) next[peer] = true;              // push: tell the peer
                if (pushPull && informed[peer]) next[node] = true;  // pull: learn from the peer
            }
            informed = next;
            count = 0;
            for (boolean b : informed) if (b) count++;
            progress.add(count);
        }
        return round;
    }

    public static void main(String[] args) {
        int n = 10_000;
        List<Integer> push = new ArrayList<>(), pushPull = new ArrayList<>();
        int r1 = rounds(n, false, 42, push), r2 = rounds(n, true, 42, pushPull);
        System.out.println("informed nodes after each round, push:      " + push);
        System.out.println("informed nodes after each round, push-pull: " + pushPull);
        System.out.printf("n = %,d: push %d rounds, push-pull %d rounds, log2(n) = %.1f%n", n, r1, r2, Math.log(n) / Math.log(2));
    }
}
```

```text title="Output"
informed nodes after each round, push:      [2, 4, 8, 16, 32, 64, 126, 251, 488, 944, 1768, 3084, 4924, 6872, 8432, 9338, 9755, 9905, 9973, 9988, 9997, 10000]
informed nodes after each round, push-pull: [3, 9, 28, 81, 235, 693, 1923, 4601, 8196, 9818, 10000]
n = 10,000: push 22 rounds, push-pull 11 rounds, log2(n) = 13.3
```

Both finish within a small multiple of log₂ n rounds. Push-only doubles cleanly at first, then needs about ten more rounds to reach the last few hundred nodes, because most pushes land on nodes that already know. Push-pull finishes in half the rounds, because in the late phase the uninformed nodes ask.

## Membership and failure detection

Gossip is most often used to answer "who is in the cluster, and who is alive?".

**Heartbeat gossip** (Cassandra's approach): each node increments its own **heartbeat version** periodically and gossips its view of everyone's heartbeats. Cassandra's documentation describes that every second each node updates its heartbeat, exchanges state with a random peer, may gossip with an unreachable node, and talks to a **seed node** if it has not already done so. State is versioned with **(generation, version)** pairs: the generation changes on restart, so a rebooted node's new state supersedes the old. A node whose heartbeat stops advancing is suspected dead.

**Phi accrual failure detection** (Hayashibara and others, 2004, used by Cassandra and Akka): instead of a fixed timeout, keep a history of heartbeat inter-arrival times and compute **φ**, a suspicion level that grows the longer a heartbeat is overdue relative to the observed distribution. Applications choose a threshold (for example φ = 8). It adapts automatically to slow networks and noisy hosts.

**SWIM** (Das, Gupta and Motivala, 2002) separates failure detection from dissemination and keeps the load per node constant:

```mermaid
sequenceDiagram
    participant A as Node A
    participant B as Node B (target)
    participant C as Node C
    participant D as Node D
    A->>B: ping
    Note over A: no ack within timeout
    A->>C: ping-req(B)
    A->>D: ping-req(B)
    C->>B: ping
    D->>B: ping
    Note over A: still no ack, mark B "suspect", gossip it
    Note over B: B hears it is suspected and refutes with a higher incarnation number
```

1. Each period, ping one random member.
2. If there is no ack, ask k other members to ping it **indirectly** (`ping-req`), which separates "B is down" from "the path from A to B is bad".
3. If still silent, mark it **suspect** (not dead), and spread that by piggybacking on ping messages.
4. A suspected node that is alive **refutes** with a higher incarnation number; otherwise it is declared dead after a timeout.

HashiCorp's `memberlist` library (used by Consul and Serf) implements SWIM with extensions.

## Where gossip is used

| System | Gossips |
|---|---|
| Cassandra, ScyllaDB | membership, liveness, token ownership, schema version |
| Dynamo (paper) | membership changes and failure detection, with seed nodes to avoid split views |
| Consul, Serf, Nomad (via memberlist) | membership and failure detection; events |
| Redis Cluster | node states and slot configuration over the cluster bus |
| Bitcoin and other peer-to-peer networks | transactions and blocks |
| Large-scale databases | anti-entropy repair of replicas |

## Trade-offs

| Strengths | Weaknesses |
|---|---|
| no single point of failure or bottleneck | **eventual** convergence only; different nodes briefly disagree |
| scalable: constant work per node per round, O(log n) rounds | propagation delay grows with cluster size (seconds in large clusters) |
| robust to message loss and node failure (redundant paths) | redundant messages: bandwidth overhead |
| simple to implement | hard to debug; false suspicion under overload |
| | not suitable when all nodes must agree at once (use consensus) |

## Engineering scenario

A 600-node Cassandra cluster suffered repeated "node down" flapping during heavy compaction: GC pauses delayed heartbeats beyond what the failure detector tolerated, nodes were marked down, coordinators rerouted traffic, and load rose further. The team raised the phi threshold slightly, fixed the GC configuration that caused multi-second pauses, and stopped running repairs and compactions on many nodes at once. Gossip itself was fine; the inputs to the failure detector were noisy.

## Common mistakes

- Using gossip for decisions that need agreement (a leader, a lock): gossip gives eventual convergence, not consensus.
- Too few seed nodes, or different seed lists, which can create separate clusters at startup.
- Fixed, tight timeouts for failure detection on noisy networks.
- Gossiping large state every round instead of versions and deltas.

## Interview questions

??? question "What is a gossip protocol, and why does it scale?"
    Nodes periodically exchange state with a few random peers; information spreads like an epidemic and reaches all n nodes in O(log n) rounds, with constant work per node per round and no coordinator. **Follow-up:** "What consistency does it give?" Eventual: nodes converge, but can disagree for a while.

??? question "How does SWIM detect failures, and why the indirect ping?"
    Each node pings a random member each period; if there is no ack, it asks k others to ping the target. That distinguishes a dead node from a bad network path between two nodes. Unresponsive nodes become suspect first, and can refute with a higher incarnation number before being declared dead.

??? question "What is a phi accrual failure detector?"
    Instead of a yes or no timeout, it outputs a suspicion level computed from the distribution of past heartbeat inter-arrival times. The application picks a threshold, and the detector adapts to the network's normal jitter.

??? question "Gossip or consensus for cluster membership?"
    Gossip for large clusters where eventual agreement is fine (Cassandra, Consul's LAN pool); consensus where membership decisions must be agreed exactly (Raft configuration, Kafka controllers). Many systems use both: gossip for liveness, consensus for authoritative decisions.

## Exercises

1. Change `GossipSimulation` so that each node contacts 3 peers per round. How many rounds now?
2. Add 10% message loss to the simulation. How much does it slow convergence?

## Summary

Gossip spreads information by random peer exchanges and reaches everyone in O(log n) rounds with constant per-node work, no coordinator and strong tolerance of failures. Push-pull is fastest; anti-entropy repairs, rumour mongering disseminates. With versioned state, SWIM's indirect probes and phi accrual detection, it powers membership in Cassandra, Consul and many others. It converges eventually; it does not decide.
