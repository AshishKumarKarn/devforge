---
level: Staff
summary: Multi-region architectures, disaster recovery and backups, capacity planning, cell-based architecture and shuffle sharding, zero-downtime schema changes, and chaos engineering.
objectives:
  - Navigate the topics about running systems across regions and under change
---
# Operating at scale

!!! tip "Go deeper"
    The [Docker and Kubernetes course](../../../kubernetes/index.md) opens up the platform under these patterns: JVM heap and CPU in containers, rollouts, probes and graceful shutdown, Service networking, scheduling, autoscaling and debugging.

Designing a system that works is half the job; the other half is keeping it working when a region disappears, traffic doubles, a schema must change under live load, or a bug ships to production. Senior and staff interviews probe exactly this: "what happens when us-east-1 goes down?", "how many machines do you need?", "how do you change this table with no downtime?".

```mermaid
flowchart LR
    MR["multi-region: where does data live?"] --> DR["disaster recovery: RPO, RTO, restores"]
    CP["capacity planning: how much, with what headroom?"] --> CE["cells: how big can one failure be?"]
    SC["schema changes without downtime"] --> CH["chaos engineering: prove it works"]
    DR --> CH
    CE --> CH
```

Related pages elsewhere: [redundancy and failover](../01-reliability/03-redundancy-and-failover.md), [leader failover](../07-replication/04-leader-failover.md), [multi-leader replication](../07-replication/06-multi-leader-and-conflicts.md) and [deployment strategies](../18-microservice-data-patterns/05-deployment-strategies.md).

<!-- topic-map -->
