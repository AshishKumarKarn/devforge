---
level: Staff
priority: critical
summary: Why go multi-region, active-passive versus active-active, read-local write-global, home regions per user, conflict handling, global traffic steering and data residency.
objectives:
  - Choose between active-passive, active-active and partitioned multi-region designs
  - Explain the latency and consistency cost of writes that span regions
  - Route users to regions and evacuate a region safely
related: [hld/00-foundations/07-replication/06-multi-leader-and-conflicts.md, hld/00-foundations/17-networking-for-designers/01-dns.md, hld/02-scalability-reliability/availability-dr.md]
refs: [aws-multiregion, spanner, route53-routing, ddia]
---
# Multi-region architectures

## Why go multi-region

| Reason | What it requires |
|---|---|
| Survive a regional outage | a second region that can take the traffic, with the data |
| Lower latency for global users | serving reads, and ideally writes, near users |
| Data residency law (EU, India) | keeping certain users' data in certain regions |

Each reason leads to a different design, and multi-region roughly **doubles** cost and operational complexity. Many systems are better served by a single region across three availability zones plus a tested disaster recovery plan. Ask which reason applies before drawing two regions.

## The physics

Round trips between regions take tens to hundreds of milliseconds (Frankfurt to Virginia about 90 ms, Virginia to Singapore about 220 ms). Any write that must be **acknowledged by another region** pays at least one round trip. That single fact drives every design below.

## Active-passive

One region serves all traffic; data replicates **asynchronously** to a standby region.

```mermaid
flowchart LR
    U["all users"] --> P["primary region: app and leader database"]
    P -.->|"async replication, lag of seconds"| S["standby region: warm app, replica database"]
    S -.->|"promote on regional disaster"| S
```

- Simple; no write conflicts.
- Failover loses the replication lag (**RPO** of seconds) and takes minutes (**RTO**): promote the replica, scale the standby, move traffic.
- The standby is rarely exercised, so it is often broken when needed. Test failover regularly.

## Active-active

Both regions serve traffic. The hard question is **writes**.

### Option 1: read-local, write-global

Reads are served from the local replica; writes go to a single leader region.

- Easy and consistent for writes, fast reads.
- Writes from far away pay the round trip; read-your-writes needs routing a user's reads to the leader for a short time after a write (see [replication lag](../07-replication/03-replication-lag.md)).

### Option 2: partition by home region

Each user (or tenant, or account) has a **home region** that owns their writes. Most users are served entirely in their home region.

```mermaid
flowchart LR
    EU["EU users"] --> R1["eu-central: leader for EU accounts"]
    US["US users"] --> R2["us-east: leader for US accounts"]
    R1 <-.->|"async copies for DR and global reads"| R2
```

- Writes are local and conflict-free for most operations.
- Fits data residency naturally.
- Operations spanning two homes (a transfer from an EU to a US account) need a cross-region protocol such as a [saga](../../09-distributed-transactions/index.md).
- Moving a user's home is a migration.

### Option 3: multi-leader, every region accepts writes

Each region writes locally and replicates asynchronously, so concurrent writes to the same record **conflict**. Resolve with last-writer-wins (loses data), CRDTs (counters, sets), or application merge rules. Good for data that merges naturally (likes, carts, presence); risky for balances and inventory. See [multi-leader replication](../07-replication/06-multi-leader-and-conflicts.md).

### Option 4: globally consistent database

Spanner, CockroachDB and similar systems run consensus across regions. Every write pays a cross-region quorum round trip (tens of ms with nearby regions, more across oceans), but there are no conflicts and failover is automatic. Place the quorum carefully: three regions on one continent give fast commits but no continent-level survival.

## Comparison

| Design | Write latency | Conflicts | RPO on region loss | Complexity |
|---|---|---|---|---|
| Active-passive | local | none | seconds of lag | low |
| Read-local, write-global | remote for far users | none | seconds of lag | medium |
| Home region | local for most | rare, cross-home only | seconds of lag | medium |
| Multi-leader | local | frequent, must be resolved | seconds of lag | high |
| Consensus database | cross-region quorum | none | zero | medium, cost high |

## Steering traffic

- **DNS-based** (latency or geolocation routing, health-checked): simple; clients cache records, so set TTLs of 30 to 60 seconds and expect a long tail.
- **Anycast and global load balancers**: one IP announced from many locations, failover in seconds, no DNS caching problem.
- **Application routing**: the edge looks up the user's home region and forwards.

**Evacuating a region**: shift traffic gradually (10%, 50%, 100%), because the receiving region must absorb it. Pre-scale or keep enough headroom: if two regions each run at 60%, one region cannot absorb the other. Keep **static stability**: the surviving region must not need the failed region's control plane to keep working.

## Data residency

Some data must stay in a jurisdiction. Partition by home region, keep personal data out of global replicas (replicate pseudonymised or aggregated data only), and check backups, logs, analytics pipelines and support tools, which are where residency is usually broken.

## Common mistakes

- Active-active everywhere "for availability" when no one can explain the conflict rules.
- Both regions at 70% utilisation, so failover overloads the survivor.
- Global dependencies (one auth service, one config store) that make the second region useless.
- Never testing failover.

## Interview questions

??? question "Design a payment ledger that survives a regional outage."
    Balances must not conflict, so avoid multi-leader. Either a consensus database across three regions (zero RPO, higher write latency) or home-region ownership per account with synchronous replication to a nearby region and asynchronous to a distant one. Cross-account transfers use a saga with idempotent steps. **Follow-up:** "What is your RPO?" Zero with consensus or synchronous replication; with asynchronous, the lag at the moment of failure, which must be monitored and bounded.

??? question "Active-active or active-passive for a social feed?"
    Active-active with home regions or read-local, write-global: feeds tolerate seconds of staleness, likes and counters merge with CRDTs, and serving reads near users matters more than strict ordering.

## Summary

Decide why you need multiple regions first. Cross-region writes cost a round trip, so designs differ in where writes go: one primary, a home region per user, every region with conflict resolution, or a consensus database. Keep headroom for evacuation, avoid global dependencies, respect residency, and test failover.
