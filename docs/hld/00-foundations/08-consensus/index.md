---
level: Staff
summary: Getting nodes to agree despite failures, leader election, terms, split brain, Raft and Paxos.
objectives:
  - Navigate the consensus topics
---
# Consensus

Consensus is the problem of getting several nodes to **agree on a value** (who is the leader, which write comes next, whether a transaction commits) even when some nodes crash and messages are delayed. It underlies leader election, replicated logs, distributed locks, configuration stores and atomic commit. Raft and Paxos are the two algorithms every senior engineer should be able to explain.

<!-- topic-map -->
