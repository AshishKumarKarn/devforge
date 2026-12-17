---
level: Senior
summary: FIFO, causal and total order delivery, how causal delivery is implemented, and why total order broadcast equals consensus.
objectives:
  - Distinguish FIFO, causal and total order delivery
  - Explain how causal delivery buffers messages using vector clocks
  - Explain total order broadcast and its relation to consensus and logs
prereqs: [hld/00-foundations/09-time-and-ordering/03-logical-clocks.md]
related: [hld/08-messaging/kafka.md, hld/00-foundations/08-consensus/02-raft.md, hld/00-foundations/10-consistency-models/03-causal-and-bounded-staleness.md]
refs: [lamport, smr, kafka-design, ddia]
---
# Ordering of events and delivery guarantees

## Why ordering matters

Replicas that apply the same operations in different orders can end in different states: "set x = 1" then "set x = 2" gives 2; the other way round gives 1. Users notice ordering too: a reply shown before the question, a "deleted" notice before the post. **Broadcast protocols** define the order in which messages sent to a group are **delivered** to the application, which can differ from the order in which they are **received** from the network (a protocol may buffer).

## The guarantees

| Guarantee | Promise | Implementation |
|---|---|---|
| **FIFO delivery** | messages from the same sender are delivered in the order sent | per-sender sequence numbers; TCP gives this per connection |
| **Causal delivery** | if sending m1 happened before sending m2, every node delivers m1 before m2 | vector clocks; buffer messages whose dependencies are missing |
| **Total order delivery** | all nodes deliver all messages in the **same** order | a sequencer or leader, or consensus |
| **FIFO-total**, **causal-total** | combinations | total order built to respect FIFO or causal order |

Each is strictly stronger than the one above it in what it constrains: causal order includes FIFO order; total order does not by itself imply causal order, which is why "causal total order" is a separate guarantee.

```mermaid
sequenceDiagram
    participant A as Alice
    participant B as Bob
    participant C as Carol
    A->>B: m1 "Lunch?"
    A->>C: m1 "Lunch?" (delayed)
    B->>C: m2 "Yes!" (reply to m1)
    Note over C: m2 arrives before m1
    Note over C: causal delivery holds m2 until m1 is delivered
```

## Causal delivery

Each message carries the sender's vector clock. A node delivers message m from sender s only when:

1. m is the **next** message from s: `m.V[s] = local.V[s] + 1`; and
2. the node has already delivered everything s had seen: `m.V[k] ≤ local.V[k]` for every other k.

Otherwise m waits in a buffer until the missing messages arrive. Causal delivery does not need consensus and remains available during partitions, which is why it underlies causally consistent stores, collaborative applications and chat ordering.

## Total order broadcast

All nodes deliver the same messages in the same order. Two classic implementations:

| Approach | How | Weakness |
|---|---|---|
| **Single sequencer / leader** | all messages go to one node, which assigns sequence numbers | the sequencer is a single point of failure; replacing it safely requires consensus |
| **Lamport timestamps** | order by (Lamport time, sender ID); deliver a message once a later timestamp has been received from every node | needs messages from all nodes; a silent or crashed node stops delivery |

**Total order broadcast is equivalent to consensus**: if you can deliver messages in the same order everywhere, you can decide values (the first message delivered wins), and with consensus you can decide the next message in the sequence. That is why fault-tolerant total order broadcast is built with Raft, Paxos or ZAB, and why a **replicated log** is the standard building block: the log *is* the total order.

**Practical forms**:

- a Kafka **partition** is a totally ordered log; ordering across partitions is not guaranteed, so related events share a key;
- a database's replication log totally orders its transactions;
- **state machine replication**: replicas that apply the same totally ordered log of deterministic commands stay identical.

### Linearizable operations from a log

Total order broadcast is equivalent to linearizable compare-and-set, which gives a practical recipe. To claim a unique username with only a replicated log:

1. Append a message "claim `asha` for user 42" to the log.
2. Read the log until your own message is delivered back.
3. If the **first** claim for `asha` in the log is yours, you got it; otherwise abort.

Every node reads the log in the same order, so all agree on the winner. Writes made this way are linearizable; for linearizable **reads**, either route the read through the log as well, or wait until the local replica has caught up to the log position at the time of the read (as etcd and ZooKeeper's `sync` do). The reverse also holds: a linearizable increment-and-get counter can assign gap-free sequence numbers that turn ordinary messages into a total order.

## Ordering and scale

Total order requires a single point of sequencing per ordered stream, which limits throughput. Systems scale by **partitioning**: order only what must be ordered (per account, per conversation, per document) and process independent partitions in parallel. Causal order can often replace total order when users only need to see causes before effects.

## Engineering scenario

A group chat delivered messages through several servers and showed them in arrival order. Replies regularly appeared above the message they answered when a server was slow. The team considered a global sequencer, but it would have limited throughput and added latency for every chat. They instead attached each message's causal dependency (the message IDs it replied to or followed, per conversation), ordered messages per conversation with a sequence number assigned by the conversation's owning partition, and buffered replies until their parent arrived.

## Common mistakes

- Expecting a global order from a partitioned log.
- Assuming TCP's FIFO order applies across connections or across servers.
- Building total order with a sequencer and no plan for its failure.
- Requiring total order where causal order would do.

## Interview questions

??? question "What is the difference between causal order and total order?"
    Causal order only requires that causes are delivered before effects; concurrent messages may appear in different orders on different nodes. Total order requires every node to deliver everything in the same order, which needs consensus or a sequencer. **Follow-up:** "Which is available during a partition?" Causal delivery; total order cannot make progress on the minority side.

??? question "Why is total order broadcast equivalent to consensus?"
    With total order broadcast, every node can propose a value as a message and decide the first delivered: consensus. With consensus, nodes can agree on the message for each position in the sequence: total order broadcast.

??? question "How does Kafka order messages?"
    Each partition is a totally ordered log; messages with the same key go to the same partition, so per-key order is preserved. There is no order across partitions.

## Exercises

1. Write the causal delivery check in code, using the vector clock implementation from [logical clocks](03-logical-clocks.md).
2. For a banking system, decide which events need total order, which need causal order, and which need none.

## Summary

FIFO orders each sender's messages, causal order puts causes before effects, total order makes every node agree on one sequence. Causal delivery buffers by vector clock and stays available; total order broadcast equals consensus and is realised as a replicated log. Partition the order to scale.
