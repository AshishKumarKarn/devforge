---
level: Staff
priority: critical
summary: Atomic commit across participants, the prepare and commit phases, the coordinator log, blocking, recovery, XA, and how 2PC relates to consensus.
objectives:
  - Walk through two-phase commit and the role of the coordinator's log
  - Explain why 2PC blocks when the coordinator fails, and what in-doubt transactions cost
  - Compare 2PC with consensus, three-phase commit, Paxos Commit and sagas
prereqs: [hld/00-foundations/08-consensus/01-leader-election-and-split-brain.md, hld/00-foundations/03-data-guarantees/02-durability-and-wal.md]
related: [hld/09-distributed-transactions/index.md, hld/00-foundations/04-building-blocks/04-kafka-internals.md, hld/00-foundations/08-consensus/03-paxos.md]
refs: [pg-2pc, pg-prepare, spanner, kip-98, ddia, sagas]
---
# Two-phase commit (2PC)

## The problem: atomic commit

A transaction touches data on several nodes: two database shards, or a database and a message broker. Either **all** of them commit or **none** do. Each participant can commit or abort on its own; the hard part is making the decision **together**, when any of them, or the network, can fail at any moment.

This is **atomic commit**. It is related to consensus, but stricter in one way: if **any** participant votes no, the outcome must be abort (consensus only needs agreement on *some* proposed value).

## The protocol

One node is the **coordinator** (often the application's transaction manager or one of the databases); the others are **participants** (resource managers).

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant P1 as Participant 1
    participant P2 as Participant 2
    Note over C: phase 1, prepare (voting)
    C->>P1: prepare(tx 42)
    C->>P2: prepare(tx 42)
    P1->>P1: write all changes and a PREPARED record to its log, fsync
    P2->>P2: write PREPARED to its log, fsync
    P1-->>C: yes
    P2-->>C: yes
    Note over C: commit point, write COMMIT(42) to the coordinator log, fsync
    Note over C: phase 2, commit (decision)
    C->>P1: commit(tx 42)
    C->>P2: commit(tx 42)
    P1-->>C: ack
    P2-->>C: ack
    C->>C: write END(42), forget the transaction
```

**Phase 1, prepare.** The coordinator asks each participant whether it can commit. A participant that votes **yes** must first make the transaction's changes durable and record that it is prepared. From that moment it has **given up the right to abort on its own**: it promises to commit if told to, even after a crash. Any **no** vote (constraint violation, deadlock, timeout) means abort.

**Commit point.** If all votes are yes, the coordinator writes **COMMIT** to its own durable log. That single log write is the moment the transaction is committed, even though no participant has committed yet. If any vote is no or missing, it writes (or simply decides) **ABORT**.

**Phase 2, commit or abort.** The coordinator sends the decision to every participant and retries **forever** until each acknowledges. Participants apply it, release locks and acknowledge.

## The two promises that make it work

| Promise | Made by | When |
|---|---|---|
| "I will commit if told to, no matter what" | each participant | when voting yes (after making the changes durable) |
| "The decision is final" | the coordinator | when the decision is written to its log |

These are irrevocable, and they are why recovery is possible: a participant that crashes after voting yes finds the `PREPARED` record in its log on restart and asks the coordinator for the outcome; a coordinator that crashes after deciding finds the decision in its log and resends it.

## Failure cases

| Failure | What happens |
|---|---|
| Participant fails **before** voting | the coordinator times out and aborts |
| Participant votes no | abort |
| Participant fails **after** voting yes | on restart it is **in doubt**: it keeps the locks and asks the coordinator for the decision |
| Coordinator fails **before** deciding | participants that have not voted may abort; participants that voted yes are **in doubt** and must wait |
| Coordinator fails **after** deciding, before all participants hear | participants that voted yes wait; on restart the coordinator reads its log and resends the decision |
| Network partition between coordinator and participants after yes votes | prepared participants wait |

## Why 2PC blocks

A participant that has voted yes cannot decide alone:

- if it commits, maybe the coordinator decided abort (another participant voted no);
- if it aborts, maybe the coordinator decided commit and others have already committed.

It must **wait for the coordinator**, holding its locks. Asking other participants helps only if one of them already heard the decision. If the coordinator's disk is lost, a human must decide. This is why 2PC is called a **blocking** protocol, and why in-doubt transactions are operationally painful:

- locks held by an in-doubt transaction block other transactions on the same rows, possibly for hours;
- databases expose them for manual resolution, for example PostgreSQL's `pg_prepared_xacts` view, resolved with `COMMIT PREPARED` or `ROLLBACK PREPARED`.

## 2PC in practice

| Where | Notes |
|---|---|
| **Inside distributed databases** | Spanner runs 2PC across shards, but each participant and the coordinator are **Paxos groups**, so a single machine failure does not block. CockroachDB and YugabyteDB use similar designs on Raft groups |
| **XA transactions** | the X/Open XA standard lets a transaction manager (for example in Jakarta EE application servers) coordinate several databases and message brokers. Widely supported, rarely loved: slow, and in-doubt transactions need manual care |
| **PostgreSQL** | `PREPARE TRANSACTION 'id'` then `COMMIT PREPARED 'id'`; disabled by default (`max_prepared_transactions = 0`). The documentation notes it is intended for external transaction managers, not applications |
| **Kafka transactions** | a 2PC-shaped protocol: the transaction coordinator logs the decision in a replicated log, then writes commit markers to each partition |

## Making 2PC non-blocking

| Approach | Idea | Status |
|---|---|---|
| **Three-phase commit (3PC)** | adds a "pre-commit" phase so participants can safely decide on a timeout | non-blocking only under a synchronous network with bounded delays; unsafe under partitions; rarely used |
| **Replicate the coordinator** | make the coordinator's decision log a consensus group (Raft or Paxos) | the common modern answer: Spanner, CockroachDB, Kafka |
| **Paxos Commit** (Gray and Lamport, 2006) | run a Paxos instance per participant's vote | non-blocking with 2F + 1 acceptors, same message delays as 2PC in the normal case |

## 2PC versus consensus versus sagas

| | 2PC | Consensus (Raft, Paxos) | Saga |
|---|---|---|---|
| Goal | all participants commit or all abort | replicas agree on a sequence of values | a long business process completes or is compensated |
| Needs | **every** participant (unanimous) | a **majority** | each step's local transaction |
| One node down | blocks (if it is the coordinator or a yes voter) | continues if a majority is up | the step retries or compensates |
| Isolation | yes: locks until commit | n/a | no: intermediate states are visible |
| Typical scope | within one database system, or a few resources | replication of one shard | across microservices |

Across microservices owned by different teams, prefer [sagas, the outbox pattern and idempotency](../../09-distributed-transactions/index.md) over 2PC: it couples availability (any participant down blocks everyone) and holds locks across network calls.

## A simulation of the protocol and its blocking case

```java title="TwoPhaseCommit.java"
import java.util.*;

public class TwoPhaseCommit {
    enum Vote { YES, NO }
    enum State { WORKING, PREPARED, COMMITTED, ABORTED }

    static final class Participant {
        final String name;
        final boolean canCommit;
        State state = State.WORKING;
        final List<String> log = new ArrayList<>();           // stands in for a durable log
        Participant(String name, boolean canCommit) { this.name = name; this.canCommit = canCommit; }

        Vote prepare() {
            if (!canCommit) { state = State.ABORTED; log.add("ABORT"); return Vote.NO; }
            log.add("PREPARED");                               // durable before voting yes
            state = State.PREPARED;
            return Vote.YES;
        }
        void decide(boolean commit) {
            state = commit ? State.COMMITTED : State.ABORTED;
            log.add(commit ? "COMMIT" : "ABORT");
        }
        @Override public String toString() { return name + "=" + state; }
    }

    static final class Coordinator {
        final List<String> log = new ArrayList<>();
        boolean crashAfterDecision;

        String run(List<Participant> participants) {
            boolean allYes = true;
            for (Participant p : participants) if (p.prepare() == Vote.NO) { allYes = false; break; }
            log.add(allYes ? "COMMIT" : "ABORT");             // the commit point
            if (crashAfterDecision) return "coordinator crashed after logging " + log.get(0);
            for (Participant p : participants) if (p.state != State.ABORTED) p.decide(allYes);   // tell everyone
            return allYes ? "committed" : "aborted";
        }

        /** After restart: read the log and resend the decision to every in-doubt participant. */
        void recover(List<Participant> participants) {
            boolean commit = "COMMIT".equals(log.get(log.size() - 1));
            for (Participant p : participants) if (p.state == State.PREPARED) p.decide(commit);
        }
    }

    static List<Participant> cluster(boolean inventoryCanCommit) {
        return List.of(new Participant("payments", true), new Participant("inventory", inventoryCanCommit), new Participant("shipping", true));
    }

    public static void main(String[] args) {
        List<Participant> ok = cluster(true);
        System.out.println("1. all vote yes:      " + new Coordinator().run(ok) + " " + ok);

        List<Participant> no = cluster(false);
        System.out.println("2. inventory says no: " + new Coordinator().run(no) + " " + no);

        List<Participant> blocked = cluster(true);
        Coordinator c = new Coordinator();
        c.crashAfterDecision = true;
        System.out.println("3. " + c.run(blocked) + " " + blocked + "  <- in doubt, holding locks");
        c.recover(blocked);
        System.out.println("   after coordinator recovery: " + blocked);
    }
}
```

```text title="Output"
1. all vote yes:      committed [payments=COMMITTED, inventory=COMMITTED, shipping=COMMITTED]
2. inventory says no: aborted [payments=ABORTED, inventory=ABORTED, shipping=ABORTED]
3. coordinator crashed after logging COMMIT [payments=PREPARED, inventory=PREPARED, shipping=PREPARED]  <- in doubt, holding locks
   after coordinator recovery: [payments=COMMITTED, inventory=COMMITTED, shipping=COMMITTED]
```

In case 2, the coordinator stops asking at the first no vote: `shipping` is never asked to prepare, but still receives the abort, so its work is discarded. In case 3, every participant has promised to commit and none can decide alone; only the coordinator's log resolves them.

## Engineering scenario

An order service used XA to update its database and publish to a message broker atomically. During a broker upgrade, the transaction manager crashed between phases. Thirty transactions stayed prepared in the database, holding row locks on popular products, and checkouts for those products hung until an operator found them in the prepared-transactions view and resolved them by hand, an hour later. The team replaced XA with the transactional outbox: one local transaction writes the order and an event row, and a relay publishes the event.

## Common mistakes

- Treating a timeout during phase 2 as abort: once the decision is logged, it must be completed, however long that takes.
- A participant that votes yes without making its changes durable first.
- 2PC across services owned by different teams, coupling everyone's availability.
- Forgetting to monitor and alert on prepared or in-doubt transactions.

## Interview questions

??? question "Explain two-phase commit."
    The coordinator asks every participant to prepare; each makes its changes durable and votes yes or no. If all vote yes, the coordinator logs COMMIT (the commit point) and tells everyone to commit; otherwise it aborts. Participants that voted yes must follow the coordinator's decision. **Follow-up:** "What makes it durable?" The participants' prepared records and the coordinator's decision record are on disk before anyone acts on them.

??? question "Why is 2PC called blocking?"
    A participant that voted yes cannot decide alone: the coordinator may have decided either way. If the coordinator fails, that participant waits, holding locks, until the coordinator recovers or someone decides manually.

??? question "How do modern distributed databases avoid 2PC's blocking problem?"
    They replicate the coordinator and participants with consensus (Spanner uses Paxos groups, CockroachDB uses Raft groups), so the decision survives node failures and a new leader can complete the protocol.

??? question "2PC or saga for an order across payment, inventory and shipping services?"
    A saga with compensations, outbox events and idempotent handlers: services stay independently available and no locks are held across network calls. 2PC would make every order depend on all three services and a coordinator being up, and needs XA support everywhere.

## Exercises

1. Extend `TwoPhaseCommit` so that a participant crashes after voting yes and asks the coordinator for the outcome on restart.
2. Explain why 3PC is unsafe if the network can partition.

## Summary

2PC makes a group of participants commit or abort together: prepare and vote, log the decision, then deliver it. Participants that vote yes give up the right to decide, so a failed coordinator leaves them blocked and holding locks. Replicating the coordinator with consensus removes the blocking; across independent services, sagas and outboxes are usually the better tool.
