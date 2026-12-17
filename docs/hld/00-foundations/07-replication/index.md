---
level: Senior
summary: Keeping copies of data on several machines, the three topologies, logs, lag, failover and partial writes.
objectives:
  - Navigate the replication topics in order
---
# Replication

Replication keeps a copy of the same data on several machines. It is the foundation of availability (a replica can take over), read scaling (replicas serve reads), latency (a replica near the user) and durability (data survives a lost disk). Its central difficulty is **change**: every write must reach every replica, while machines crash and networks fail.

The pages follow the usual order: the topologies and their trade-offs, how changes are recorded and shipped, what lag does to readers, what happens when a leader fails, and how leaderless and multi-leader systems handle partial writes and conflicts.

<!-- topic-map -->
