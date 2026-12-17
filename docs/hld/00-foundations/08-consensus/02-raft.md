---
level: Staff
priority: critical
summary: Raft's roles, terms, randomized elections, log replication, commit rules and safety, step by step.
objectives:
  - Explain Raft's leader election with randomized timeouts and the up-to-date log check
  - Explain log replication, the consistency check and when an entry is committed
  - Explain how Raft handles failures, membership changes and snapshots
prereqs: [hld/00-foundations/08-consensus/01-leader-election-and-split-brain.md]
related: [hld/00-foundations/08-consensus/03-paxos.md, hld/07-distributed-systems/consensus.md]
refs: [raft, raftsite, smr]
---
# Raft

## Purpose

Raft (Ongaro and Ousterhout, 2014) is a consensus algorithm for managing a **replicated log**. Every server applies the same commands in the same order to a deterministic state machine (a key-value store, a configuration), so all servers end up in the same state: the **state machine replication** approach. Raft was designed to be understandable, and splits the problem into leader election, log replication and safety. etcd, Consul, CockroachDB, TiKV, and Kafka's KRaft metadata quorum use it or a variant.

## Roles and terms

```mermaid
stateDiagram-v2
    [*] --> Follower
    Follower --> Candidate: election timeout, no heartbeat
    Candidate --> Leader: votes from a majority
    Candidate --> Follower: sees a leader or a higher term
    Candidate --> Candidate: timeout, split vote, new term
    Leader --> Follower: sees a higher term
```

- **Follower**: passive; responds to the leader and candidates.
- **Candidate**: trying to become leader.
- **Leader**: handles all client requests, replicates the log, sends heartbeats.

Time is divided into **terms**, numbered consecutively. Each term begins with an election; at most one leader wins it.

## Leader election

1. A follower that hears nothing from a leader for its **election timeout** increments its term, becomes a candidate, votes for itself and sends `RequestVote` to all servers.
2. Each server grants **at most one vote per term**, first come first served, and only if the candidate's log is **at least as up to date** as its own: a higher last log term, or the same last term and an equal or longer log.
3. A candidate with votes from a **majority** becomes leader and immediately sends heartbeats (empty `AppendEntries`).
4. If no one wins (a split vote), the term ends and a new election starts after another timeout.

**Randomized timeouts** (the paper's example: 150 to 300 ms) make split votes rare: usually one server times out first and wins before the others start.

The up-to-date check is what guarantees that a new leader already holds every committed entry: a committed entry is on a majority, the voter majority overlaps it, and no overlapping voter will vote for a candidate missing that entry.

## Log replication

```mermaid
sequenceDiagram
    participant C as Client
    participant L as Leader (term 3)
    participant F1 as Follower 1
    participant F2 as Follower 2
    C->>L: SET x = 5
    L->>L: append entry (index 7, term 3)
    L->>F1: AppendEntries(prevIndex 6, prevTerm 3, entry 7)
    L->>F2: AppendEntries(prevIndex 6, prevTerm 3, entry 7)
    F1-->>L: success
    Note over L: majority (leader + F1) has entry 7, so it is committed
    L->>L: apply to state machine, commitIndex = 7
    L-->>C: OK
    F2-->>L: success (later)
    Note over F1,F2: followers apply once the leader tells them commitIndex in the next message
```

- Each log entry has an **index**, the **term** in which the leader received it, and a command.
- `AppendEntries` carries the index and term of the entry **just before** the new ones. A follower rejects the call if its log does not contain that entry. The leader then backs up and retries with earlier entries until the logs match, and the follower deletes conflicting entries after that point. This **consistency check** guarantees the **Log Matching Property**: if two logs contain an entry with the same index and term, the logs are identical up to that index.
- An entry is **committed** once the leader has replicated it to a majority. A leader only counts replicas to commit entries **from its own current term**; earlier entries become committed indirectly. This rule prevents a subtle case in which an entry replicated to a majority could still be overwritten.

## Safety properties

| Property | Guarantee |
|---|---|
| Election safety | at most one leader per term |
| Leader append-only | a leader never overwrites or deletes its own entries |
| Log matching | same index and term means identical prefix |
| Leader completeness | a committed entry is present in the logs of all future leaders |
| State machine safety | no two servers apply different commands at the same index |

## Failures

| Failure | What happens |
|---|---|
| Follower crashes | the leader retries `AppendEntries` until it returns and catches up |
| Leader crashes | followers time out, a new election picks an up-to-date server; uncommitted entries on the old leader may be overwritten |
| Network partition | the majority side elects a leader (if needed) and continues; the minority side cannot commit anything; old leader steps down when it sees a higher term |
| Slow disk or GC pause | may cause spurious elections; tune timeouts relative to broadcast time (Raft requires broadcast time ≪ election timeout ≪ mean time between failures) |

## Reads

A leader cannot simply answer reads from its state: it might have been deposed without knowing. Options: append the read to the log (slow), use a **ReadIndex** (confirm leadership with a round of heartbeats, then serve after applying up to the commit index), or a **lease read** (rely on bounded clock drift). Followers can serve reads if they first ask the leader for the current commit index.

## Membership changes and snapshots

- **Membership changes** must avoid two disjoint majorities during the transition. The paper uses **joint consensus** (a transitional configuration requiring majorities of both old and new); Ongaro's dissertation also describes **single-server changes**, adding or removing one server at a time, which many implementations use.
- **Snapshots**: the log cannot grow forever. Each server periodically snapshots its state machine and discards the log up to that point; a leader sends a snapshot (`InstallSnapshot`) to a follower that is too far behind.

## Engineering scenario

An etcd cluster backing Kubernetes saw repeated leader elections every few minutes. Disk fsync latency on the shared volume reached 500 ms at times, longer than the 1 s election timeout allowed after heartbeats queued behind writes. Moving etcd to dedicated SSDs and monitoring `wal_fsync_duration_seconds` stopped the elections. Raft's timing assumption (broadcast time much smaller than election timeout) includes disk writes.

## Common mistakes

- Serving reads from a leader's local state without confirming leadership.
- Running consensus members on slow or shared disks.
- Changing several members at once without joint consensus.
- Expecting Raft to scale write throughput: every write goes through one leader and a majority. Scale by partitioning into many Raft groups (as CockroachDB and TiKV do).

## Interview questions

??? question "Explain how Raft elects a leader."
    A follower that misses heartbeats for a randomized timeout increments the term, becomes a candidate and requests votes. Servers vote once per term for a candidate whose log is at least as up to date as theirs. A majority wins; split votes lead to a new term. **Follow-up:** "Why randomized timeouts?" To make it likely that one server starts first and wins before others compete.

??? question "When is an entry committed in Raft?"
    When the leader of the current term has replicated it to a majority. Entries from earlier terms are committed only indirectly, when an entry from the current term after them is committed.

??? question "What happens to a Raft leader in the minority side of a partition?"
    It cannot get a majority to acknowledge, so it commits nothing. The majority elects a new leader with a higher term. When the partition heals, the old leader sees the higher term and steps down; its uncommitted entries are overwritten.

## Exercises

1. Simulate a 5-node Raft cluster on paper: the leader replicates entry 10 to one follower and crashes. Who can become the new leader, and what happens to entry 10?
2. Explain why a candidate with a longer log but an older last term must not win.

## Summary

Raft replicates a log through a single leader per term. Elections use randomized timeouts and vote only for up-to-date candidates; replication uses a consistency check so logs match; entries commit at a majority. Safety always holds; progress needs a majority and reasonable timing.
